"""Persistent background listening; the browser only monitors/configures it."""

import asyncio
import json
import time
from pathlib import Path

from .commands import dispatch, evaluate_command
from .custom import CommandStore
from .microphone import MicrophoneWorker
from .recognition import validate_phrases


class BackgroundVoice:
    def __init__(
        self,
        controller,
        *,
        auto_start=False,
        path=None,
        source_factory=MicrophoneWorker,
    ):
        self.controller = controller
        self.auto_start = auto_start
        self.path = Path(path) if path else None
        self.commands = CommandStore(self.path.with_name("voice-commands.json") if self.path else None)
        self.commands_lock = asyncio.Lock()
        self.source_factory = source_factory
        self.source = self.task = self.command_task = None
        self.lock = asyncio.Lock()
        self.enabled = auto_start
        self.test_only = False
        if self.path:
            try:
                saved = json.loads(self.path.read_text())
                if type(saved.get("enabled")) is bool:
                    self.enabled = saved["enabled"]
                if type(saved.get("test_only")) is bool:
                    self.test_only = saved["test_only"]
            except (OSError, ValueError):
                pass
        self.ready = False
        self.error = None
        self.microphone = None
        self.transcript = ""
        self.message = "Listening is paused."
        self.last_decision = None
        self.timing = None
        self.audio = None

    def snapshot(self):
        return {
            "enabled": self.enabled,
            "listening": bool(self.task and not self.task.done()),
            "ready": self.ready,
            "requires_prefix": False,
            "test_only": self.test_only,
            "model": "vosk-model-small-en-us-0.15",
            "phrases": self.commands.phrases,
            "microphone": self.microphone,
            "transcript": self.transcript,
            "message": self.message,
            "decision": self.last_decision,
            "error": self.error,
            "timing": self.timing,
            "audio": self.audio,
            "busy": bool(self.command_task and not self.command_task.done()),
        }

    def save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps({"enabled": self.enabled, "test_only": self.test_only}),
                encoding="utf-8",
            )
            temporary.replace(self.path)

    async def start(self):
        async with self.lock:
            if self.task and not self.task.done():
                return
            self.enabled = True
            self.error = None
            self.ready = False
            self.message = "Loading offline model and microphone…"
            self.source = self.source_factory(phrases=self.commands.phrases)
            try:
                await self.source.start()
            except Exception as error:
                await self.source.close()
                self.source = None
                self.error = str(error)
                self.message = self.error
                raise
            self.task = asyncio.create_task(self._listen(), name="background-voice")

    async def pause(self):
        async with self.lock:
            self.enabled = False
            if self.task:
                self.task.cancel()
                try:
                    await self.task
                except asyncio.CancelledError:
                    pass
                self.task = None
            if self.source:
                await self.source.close()
            self.ready = False
            self.message = "Listening is paused."

    async def handle_final(self, text):
        self.transcript = text
        decision = evaluate_command(text, self.commands.aliases)
        self.last_decision = decision
        if not decision["accepted"]:
            self.message = "Unknown command." if decision["reason"] != "empty" else "Listening."
        elif self.test_only:
            self.message = (
                "Test passed: command recognized. No light command sent."
            )
        elif self.command_task and not self.command_task.done():
            self.message = "Controller is busy. Repeat the command when ready."
        else:
            self.command_task = asyncio.create_task(self._dispatch(decision["action"], decision["command"]))

    async def _dispatch(self, command, spoken=None):
        started = time.monotonic()
        timing = self.timing
        try:
            await dispatch(self.controller, command)
            if timing is not None:
                timing["controller_ms"] = round((time.monotonic() - started) * 1000, 1)
            self.message = "Applied: " + (spoken or command)
        except Exception as error:
            self.message = "Command failed: " + str(error)

    async def update_commands(self, rows, removed_defaults=None):
        async with self.commands_lock:
            aliases = self.commands.validate(rows)
            removed = self.commands.validate_removed(self.commands.removed_defaults if removed_defaults is None else removed_defaults)
            if self.source_factory is MicrophoneWorker:
                await asyncio.to_thread(validate_phrases, aliases)
            was_enabled = self.enabled
            self.commands.save(aliases, removed)
            if was_enabled:
                await self.pause()
                try:
                    await self.start()
                except Exception:
                    self.enabled = was_enabled
                    raise
            self.last_decision = None
            self.transcript = ""
            return self.commands.snapshot()

    async def _listen(self):
        deadline = time.monotonic() + 45
        try:
            while True:
                event = self.source.read()
                if event:
                    self.audio = event.get("audio", self.audio)
                    if event["type"] == "ready":
                        self.ready = True
                        self.microphone = event["microphone"]
                        self.message = "Listening."
                    elif event["type"] == "final":
                        self.timing = {
                            "endpoint_ms": event.get("endpoint_ms"),
                            "processing_ms": event.get("processing_ms"),
                            "queue_ms": round(max(0, time.monotonic() - event["emitted_at"]) * 1000, 1) if "emitted_at" in event else None,
                        }
                        await self.handle_final(event["text"])
                    elif event["type"] == "partial":
                        self.transcript = event.get("text") or self.transcript
                    elif event["type"] == "error":
                        raise RuntimeError(event["error"])
                elif not self.source.alive():
                    raise RuntimeError(
                        "Microphone listener exited. Click Resume listening to retry."
                    )
                if not self.ready and time.monotonic() > deadline:
                    raise RuntimeError("Microphone/model startup timed out.")
                # Drain queued recognition events immediately; only idle polls wait.
                if not event:
                    await asyncio.sleep(0.01)
                else:
                    await asyncio.sleep(0)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self.error = str(error)
            self.message = self.error
        finally:
            self.ready = False
            await self.source.close()

    async def close(self):
        # Pausing for shutdown must not overwrite the saved enabled preference.
        await self.pause()
        if self.command_task and not self.command_task.done():
            try:
                await asyncio.wait_for(self.command_task, 5)
            except (TimeoutError, asyncio.CancelledError):
                pass
