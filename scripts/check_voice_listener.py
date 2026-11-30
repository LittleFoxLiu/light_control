"""Check native background voice startup without dispatching any commands."""

import asyncio
import time
from led_control.voice.microphone import MicrophoneWorker


async def main():
    source = MicrophoneWorker()
    try:
        await source.start()
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            event = source.read()
            if event:
                if event["type"] == "error":
                    raise RuntimeError(event["error"])
                if event["type"] == "ready":
                    print("Offline background listener ready:", event["microphone"])
                    await asyncio.sleep(1)
                    print("Capture verified. No voice commands dispatched.")
                    return
            if not source.alive():
                raise RuntimeError("Native listener exited.")
            await asyncio.sleep(0.05)
        raise TimeoutError("Listener startup timed out.")
    finally:
        await source.close()


if __name__ == "__main__":
    asyncio.run(main())
