"""Check playback loopback for three seconds without connecting to the light."""

import asyncio
from led_control.audio.capture import LoopbackCapture, outputs
from led_control.audio.equalizer import BAND_NAMES
import math


async def main():
    print("Playback outputs:", outputs())
    source = LoopbackCapture()
    try:
        await source.start()
        print("Speaker loopback opened successfully.")
        levels = []
        peaks = [0.0] * 6
        for _ in range(30):
            level, bands = source.spectrum()
            assert len(bands) == 6 and all(math.isfinite(v) and v >= 0 for v in bands)
            levels.append(level)
            peaks = [max(a, b) for a, b in zip(peaks, bands)]
            await asyncio.sleep(0.1)
        print(f"Capture completed. Peak measured RMS: {max(levels):.5f}")
        print("FFT band peaks:", {name: round(value, 6) for name, value in zip(BAND_NAMES, peaks)})
    finally:
        await source.close()
        print("Capture released.")


if __name__ == "__main__":
    asyncio.run(main())
