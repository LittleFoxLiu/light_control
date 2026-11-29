"""Loopback-only PCM streaming endpoint for the opt-in browser microphone."""

import asyncio
import json
import logging
from time import perf_counter

from fastapi import WebSocket, WebSocketDisconnect

from led_control.voice.commands import COMMANDS, dispatch
from led_control.voice.recognition import create_recognizer

logger = logging.getLogger(__name__)


def register_voice(app, controller, recognizer_factory=create_recognizer):
    session_lock = asyncio.Lock()

    @app.get("/api/voice")
    async def voice_info():
        return {"model": "vosk-model-small-en-us-0.15", "phrases": list(COMMANDS)}

    @app.websocket("/api/voice/stream")
    async def voice_stream(socket: WebSocket):
        # WebSockets bypass the HTTP command-header middleware. Require same origin.
        expected = f"http://{socket.headers.get('host', '')}"
        if socket.headers.get("origin") != expected or session_lock.locked():
            await socket.close(code=1008)
            return
        async with session_lock:
            await socket.accept()
            try:
                recognizer = await asyncio.to_thread(recognizer_factory)
                await socket.send_json({"type": "ready"})
                while True:
                    pcm = await socket.receive_bytes()
                    if not pcm or len(pcm) > 6400 or len(pcm) % 2:
                        await socket.close(code=1009)
                        return
                    started = perf_counter()
                    final = await asyncio.to_thread(recognizer.AcceptWaveform, pcm)
                    result = json.loads(
                        recognizer.Result() if final else recognizer.PartialResult()
                    )
                    text = result.get("text" if final else "partial", "")
                    decode_ms = round((perf_counter() - started) * 1000, 1)
                    if not final:
                        await socket.send_json({"type": "partial", "text": text})
                        continue
                    await socket.send_json({"type": "transcript", "text": text})
                    if not text:
                        continue
                    try:
                        state = await dispatch(controller, text)
                        await socket.send_json(
                            {
                                "type": "command",
                                "text": text,
                                "matched": state is not None,
                                "state": state,
                                "decode_ms": decode_ms,
                                "dispatch_ms": round(
                                    (perf_counter() - started) * 1000 - decode_ms, 1
                                ),
                            }
                        )
                    except Exception:
                        logger.exception("Voice command failed")
                        await socket.send_json(
                            {
                                "type": "error",
                                "message": "Command failed. Check the light connection and retry.",
                            }
                        )
                    # Discard decoder context after an utterance; never execute partials.
                    recognizer.Reset()
            except WebSocketDisconnect:
                pass
            except RuntimeError as error:
                await socket.send_json({"type": "error", "message": str(error)})
                await socket.close(code=1011)
            except Exception:
                logger.exception("Voice stream failed")
                await socket.send_json(
                    {
                        "type": "error",
                        "message": "Voice input stopped. Check microphone and voice setup.",
                    }
                )
                await socket.close(code=1011)
