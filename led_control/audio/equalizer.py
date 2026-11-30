"""Windowed FFT band energy and configurable weights for the LED rhythm signal."""

import math

BAND_EDGES = (20, 80, 250, 500, 2000, 6000, 24000)
BAND_NAMES = ("Sub bass", "Bass", "Low mids", "Mids", "Presence", "Highs")
DEFAULT_WEIGHTS = (1.8, 1.6, 0.8, 0.35, 0.45, 0.7)
FLAT_WEIGHTS = (1.0,) * 6


def validate_weights(weights):
    if not isinstance(weights, (list, tuple)) or len(weights) != 6:
        raise ValueError("Choose six music EQ weights.")
    if any(type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 3 for value in weights):
        raise ValueError("Music EQ weights must be numbers in 0..3.")
    return tuple(float(value) for value in weights)


def weighted_level(bands, weights=DEFAULT_WEIGHTS):
    """Weighted amplitude/RMS: gains multiply amplitude, energies add in quadrature."""
    if len(bands) != 6:
        raise ValueError("Expected six audio bands.")
    weights = validate_weights(weights)
    return math.sqrt(sum((max(0.0, level) * weight) ** 2 for level, weight in zip(bands, weights)))


class BandAnalyzer:
    """4096-sample Hann analysis, updated every capture block, without phase cancellation."""

    def __init__(self, sample_rate=48000, size=4096):
        import numpy as np
        self.np, self.size = np, size
        self.history = None
        self.window = np.hanning(size)
        self.normalization = size * float(np.sum(self.window ** 2))
        frequencies = np.fft.rfftfreq(size, 1 / sample_rate)
        self.masks = [(frequencies >= lo) & ((frequencies < hi) if i < 5 else (frequencies <= hi)) for i, (lo, hi) in enumerate(zip(BAND_EDGES, BAND_EDGES[1:]))]

    def update(self, samples):
        np = self.np
        data = np.asarray(samples, dtype=np.float64)
        if data.ndim == 1:
            data = data[:, None]
        if data.ndim != 2:
            raise ValueError("Audio must contain samples and channels.")
        if not data.size:
            return (0.0,) * 6
        data = np.nan_to_num(data, nan=0.0, posinf=0.0, neginf=0.0)
        if self.history is None or self.history.shape[1] != data.shape[1]:
            self.history = np.zeros((self.size, data.shape[1]))
        count = min(len(data), self.size)
        self.history = np.concatenate((self.history[count:], data[-count:]), axis=0)
        spectrum = np.fft.rfft(self.history * self.window[:, None], axis=0)
        power = np.mean(np.abs(spectrum) ** 2, axis=1) / self.normalization
        power[1:-1] *= 2  # Real FFT omits mirrored negative-frequency bins.
        return tuple(float(np.sqrt(np.sum(power[mask]))) for mask in self.masks)
