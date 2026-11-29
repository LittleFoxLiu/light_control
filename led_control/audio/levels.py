"""Pure audio magnitude conversion and gradual LED-level smoothing."""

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


class LevelSmoother:
    """Time-based attack/release envelope with a bounded change in LED length."""

    def __init__(self):
        self.value = 1.0

    def update(self, target, elapsed):
        # Do not jump across a long pause in the event loop/Bluetooth writes.
        dt = max(0.0, min(0.1, elapsed))
        rising = target > self.value
        tau = 0.10 if rising else 0.22
        candidate = self.value + (target - self.value) * (-math.expm1(-dt / tau))
        limit = (300 if rising else 200) * dt
        change = max(-limit, min(limit, candidate - self.value))
        self.value = max(1.0, min(100.0, self.value + change))
        return max(1, min(100, round(self.value)))
