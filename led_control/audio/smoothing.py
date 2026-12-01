"""Suppress small spectral fluctuations and bound the final LED movement speed."""

import math

from .bands import BAND_COUNT

from .equalizer import DEFAULT_WEIGHTS, validate_weights
from .tuning import MusicTuning


class MusicSmoother:
    """Adaptive band filtering, final rise/fall limiting, and stable quantization.

    Low mids, mids and presence receive stronger small-change filtering. These
    are frequency heuristics, not vocal/instrument separation. Small fluctuations stay inside band-specific dead zones. Larger changes
    enter the adaptive filter, then obey the saved hard limits per sent command
    (default +6/-4),
    including rounding and delayed Bluetooth updates.
    """

    MAX_RATE_INTERVAL = .02  # Never catch up missed frames in a larger jump.
    SILENCE = .0005
    QUANTIZATION_MARGIN = .75

    def __init__(self, tuning=None):
        self.tuning = tuning or MusicTuning()
        self.accepted_targets = [0.0] * BAND_COUNT
        self.profile = None
        self.filtered_bands = [0.0] * BAND_COUNT
        self.bands = [0.0] * BAND_COUNT
        self.value = 1.0
        self.output = 1

    def update(self, bands, elapsed, *, weights=DEFAULT_WEIGHTS, gain=5, tuning=None):
        if tuning is not None:self.tuning = tuning
        if len(bands) != BAND_COUNT:
            raise ValueError("Expected seven audio bands.")
        weights = validate_weights(weights)
        if not math.isfinite(gain) or gain <= 0:
            raise ValueError("Music gain must be positive and finite.")
        if not math.isfinite(elapsed) or elapsed <= 0:
            return self.output
        weighted = [max(0.0, level) * weight if math.isfinite(level) else 0.0
                    for level, weight in zip(bands, weights)]
        profile = (weights, gain, self.tuning)
        profile_changed = profile != self.profile
        self.profile = profile
        magnitude = math.hypot(*weighted)
        # Silence clears filter history, but the final level still decays at
        # the fall-rate cap rather than jumping to minimum in one frame.
        if magnitude < self.SILENCE:
            self.filtered_bands = [0.0] * BAND_COUNT
            self.accepted_targets = [0.0] * BAND_COUNT
            targets = [0.0] * BAND_COUNT
        else:
            # Continuous LED-level units; preserve saturated mixtures' balance.
            scale = min(gain * 100, 100 / magnitude)
            targets = [level * scale for level in weighted]
        for i, (target, tau) in enumerate(zip(targets, self.tuning.time_constants_ms)):
            # Anchor the dead zone to the last accepted input, not the last
            # frame, so small fluctuations cannot creep through over time.
            if profile_changed or abs(target - self.accepted_targets[i]) > self.tuning.deadbands[i]:
                self.accepted_targets[i] = target
            target = self.accepted_targets[i]
            previous = self.filtered_bands[i]
            difference = abs(target - previous)
            reference = max(target, previous)
            small = max(2.0, .06 * reference)
            direct = max(9.0, .24 * reference)
            transition = min(1.0, max(0.0, (difference - small) / (direct - small)))
            transition = transition * transition * (3 - 2 * transition)
            slow_alpha = -math.expm1(-elapsed / (tau/1000)) if tau > 0 else 1.0
            alpha = slow_alpha + (1 - slow_alpha) * transition
            self.filtered_bands[i] = previous + alpha * (target - previous)
        magnitude = math.hypot(*self.filtered_bands)
        target = max(1.0, min(100.0, magnitude))
        dt = min(elapsed, self.MAX_RATE_INTERVAL)
        change = target - self.value
        self.value += max(-(self.tuning.fall_step / .02) * dt, min((self.tuning.rise_step / .02) * dt, change))
        # The continuous rate limit alone can round to a 7-unit jump after
        # a held fractional level. Enforce the cap on the actual wire integer.
        if abs(self.value - self.output) > self.tuning.quantization_margin:
            candidate = max(1, min(100, round(self.value)))
            self.output = max(self.output - self.tuning.fall_step,
                              min(self.output + self.tuning.rise_step, candidate))
        # Publish contributions at the sent integer level, including a silence
        # tail. The graph must not show a different, uncapped amplitude.
        basis = self.filtered_bands if magnitude > 0 else self.bands
        norm = math.hypot(*basis)
        if norm > 0 and (magnitude > 0 or self.output > 1):
            scale = self.output / norm if self.output > 1 else min(1.0, 1 / norm)
            self.bands = [value * scale for value in basis]
        else:
            self.bands = [0.0] * BAND_COUNT
        return self.output
