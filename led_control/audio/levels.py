"""Pure audio magnitude and LED-level conversion."""

import math


def audio_level(samples):
    """RMS across channels, never a mono sum that could cancel opposite phases."""
    import numpy as np

    data = np.asarray(samples, dtype=np.float32)
    if not data.size:
        return 0.0
    return float(np.sqrt(np.mean(np.square(np.nan_to_num(data)), dtype=np.float64)))


def amplitude(level, gain=5):
    if not math.isfinite(level) or level < 0.0005:
        return 1
    return max(1, min(100, int(level * gain * 100)))
