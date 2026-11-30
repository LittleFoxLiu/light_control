"""Print microphone recognition results at a fixed interval, without dispatching commands."""

import argparse
import asyncio
from datetime import datetime
import math
from multiprocessing import freeze_support
import time

from led_control.voice.commands import evaluate_command
from led_control.voice.custom import CommandStore, DEFAULT_PATH
from led_control.voice.microphone import MicrophoneWorker


class IntervalReport:
    def __init__(self, aliases=None):
        self.aliases = aliases
        self.ready = False
        self.partial = ""
        self.finals = []

    def accept(self, event):
        if event["type"] == "error":
            raise RuntimeError(event["error"])
        if event["type"] == "ready":
            self.ready = True
        elif event["type"] == "partial":
            self.partial = event.get("text", "")
        elif event["type"] == "final":
            text = event.get("text", "").strip()
            if text:
                self.finals.append(text)
            self.partial = ""

    def take(self):
        if not self.ready:
            return "Starting microphone and model..."
        messages = []
        for text in self.finals:
            decision = evaluate_command(text, self.aliases)
            messages.append(
                f"Command detected: {decision['command']}"
                if decision["accepted"] else f'No command detected. Heard: "{text}"'
            )
        self.finals.clear()
        if self.partial:
            messages.append(f'No confirmed command. Hearing: "{self.partial}"')
        return " | ".join(messages) if messages else "Nothing detected."


async def monitor(interval=1.0, duration=None, *, source_factory=MicrophoneWorker, emit=print):
    commands = CommandStore(DEFAULT_PATH)
    source = source_factory(phrases=commands.phrases) if source_factory is MicrophoneWorker else source_factory()
    report = IntervalReport(commands.aliases)
    started = time.monotonic()
    next_report = started + interval
    try:
        await source.start()
        while True:
            # Drain queued events so multiple commands between reports are retained.
            for _ in range(100):
                event = source.read()
                if event is None:
                    break
                report.accept(event)
            now = time.monotonic()
            if now >= next_report:
                emit(f"[{datetime.now():%H:%M:%S}] {report.take()}")
                next_report = now + interval
            if duration is not None and now - started >= duration:
                break
            if not source.alive():
                raise RuntimeError("Microphone listener exited.")
            if not report.ready and now - started > 40:
                raise RuntimeError("Microphone/model startup timed out.")
            await asyncio.sleep(min(.02, interval))
    finally:
        await source.close()


def positive_seconds(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("Use a positive number of seconds.")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval", type=positive_seconds, default=1.0, help="Seconds between reports (default: 1).")
    parser.add_argument("--duration", type=positive_seconds, help="Stop automatically after this many seconds.")
    args = parser.parse_args()
    print(f"Voice test - reports every {args.interval:g}s. Ctrl+C to stop.", flush=True)
    print("This test does not send light commands.", flush=True)
    try:
        asyncio.run(monitor(args.interval, args.duration, emit=lambda line: print(line, flush=True)))
    except KeyboardInterrupt:
        print("Voice test stopped.")
    except Exception as error:
        print(f"Voice test failed: {error}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    freeze_support()
    raise SystemExit(main())
