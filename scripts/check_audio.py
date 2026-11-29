"""Check playback loopback for three seconds without connecting to the light."""

import asyncio
from led_control.audio.capture import LoopbackCapture, outputs


async def main():
    print("Playback outputs:", outputs())
    source = LoopbackCapture()
    try:
        await source.start()
        print("Speaker loopback opened successfully.")
        levels = []
        for _ in range(30):
            levels.append(source.level())
            await asyncio.sleep(0.1)
        print(f"Capture completed. Peak measured RMS: {max(levels):.5f}")
    finally:
        await source.close()
        print("Capture released.")


if __name__ == "__main__":
    asyncio.run(main())
