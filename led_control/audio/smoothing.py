"""Suppress small spectral fluctuations and bound the final LED movement speed."""

import math

from .equalizer import DEFAULT_WEIGHTS, validate_weights


class MusicSmoother:
    """Adaptive band filtering, final rise/fall limiting, and stable quantization.

    Low mids, mids and presence receive stronger small-change filtering. These
    are frequency heuristics, not vocal/instrument separation. Large innovations
    bypass the band filter. A separate final cap allows 450 units/s rising and
    300 units/s falling, 1.5 times the original 300/200 limits.
    """

    # 20-80, 80-250, 250-500, 500-2000, 2000-6000, 6000-24000 Hz.
    # Bass and high-frequency percussion retain a fast response.
    TIME_CONSTANTS = (.012, .018, .150, .260, .200, .018)
    RISE_RATE = 450.0
    FALL_RATE = 300.0
    MAX_RATE_INTERVAL = .1  # Do not jump across a Bluetooth/event-loop stall.
    SILENCE = .0005
    QUANTIZATION_MARGIN = .75

    def __init__(self):
        self.filtered_bands = [0.0] * 6
        self.bands = [0.0] * 6
        self.value = 1.0
        self.output = 1

    def update(self, bands, elapsed, *, weights=DEFAULT_WEIGHTS, gain=5):
        if len(bands) != 6:
            raise ValueError("Expected six audio bands.")
        weights = validate_weights(weights)
        if not math.isfinite(gain) or gain <= 0:
            raise ValueError("Music gain must be positive and finite.")
        if not math.isfinite(elapsed) or elapsed <= 0:
            return self.output
        weighted = [max(0.0, level) * weight if math.isfinite(level) else 0.0
                    for level, weight in zip(bands, weights)]
        magnitude = math.hypot(*weighted)
        # Silence clears filter history, but the final level still decays at
        # the fall-rate cap rather than jumping to minimum in one frame.
        if magnitude < self.SILENCE:
            self.filtered_bands = [0.0] * 6
            targets = [0.0] * 6
        else:
            # Continuous LED-level units; preserve saturated mixtures' balance.
            scale = min(gain * 100, 100 / magnitude)
            targets = [level * scale for level in weighted]
        for i, (target, tau) in enumerate(zip(targets, self.TIME_CONSTANTS)):
            previous = self.filtered_bands[i]
            difference = abs(target - previous)
            reference = max(target, previous)
            small = max(2.0, .06 * reference)
            direct = max(9.0, .24 * reference)
            transition = min(1.0, max(0.0, (difference - small) / (direct - small)))
            transition = transition * transition * (3 - 2 * transition)
            slow_alpha = -math.expm1(-elapsed / tau)
            alpha = slow_alpha + (1 - slow_alpha) * transition
            self.filtered_bands[i] = previous + alpha * (target - previous)
        magnitude = math.hypot(*self.filtered_bands)
        target = max(1.0, min(100.0, magnitude))
        dt = min(elapsed, self.MAX_RATE_INTERVAL)
        change = target - self.value
        self.value += max(-self.FALL_RATE * dt, min(self.RISE_RATE * dt, change))
        # Publish contributions at the capped output level. Keep the previous
        # spectral proportions during a silence tail; reset at minimum level.
        basis = self.filtered_bands if magnitude > 0 else self.bands
        norm = math.hypot(*basis)
        if norm > 0 and (magnitude > 0 or self.value > 1):
            scale = self.value / norm if self.value > 1 else min(1.0, 1 / norm)
            self.bands = [value * scale for value in basis]
        else:
            self.bands = [0.0] * 6
        # Schmitt-style rounding prevents adjacent integer flicker. The limiter
        # retains fractional progress; wire levels necessarily round to integers.
        if abs(self.value - self.output) > self.QUANTIZATION_MARGIN:
            self.output = max(1, min(100, round(self.value)))
        return self.output
