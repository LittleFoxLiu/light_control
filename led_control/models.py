"""Frontend-independent settings and validation."""

import math
from dataclasses import dataclass
from .audio.equalizer import DEFAULT_WEIGHTS, validate_weights


@dataclass(frozen=True)
class LightSettings:
    power: bool = False
    color: tuple[int, int, int] = (255, 168, 87)
    second: tuple[int, int, int] = (100, 95, 255)
    zones: tuple[tuple[int, int, int], ...] = (
        (255, 168, 87),
        (255, 93, 108),
        (183, 138, 244),
        (100, 137, 255),
        (115, 212, 186),
    )
    brightness: int = 80
    mode: str = "color"
    effect: int = 1
    speed: int = 50
    reverse: bool = False
    music_mode: int = 0
    gain: float = 5.0
    output: str | None = None
    eq_weights: tuple[float, ...] = DEFAULT_WEIGHTS
    eq_enabled: bool = False

    def __post_init__(self):
        object.__setattr__(self, "eq_weights", validate_weights(self.eq_weights))
        for key in ("power", "reverse", "eq_enabled"):
            if type(getattr(self, key)) is not bool:
                raise ValueError(f"{key} must be true or false.")
        for key, maximum in (
            ("brightness", 100),
            ("speed", 100),
            ("effect", 9),
            ("music_mode", 5),
        ):
            value = getattr(self, key)
            if type(value) is not int or not 0 <= value <= maximum:
                raise ValueError(f"{key} must be an integer in 0..{maximum}.")
        if self.mode not in ("color", "motion", "music", "chunks"):
            raise ValueError("Unknown light mode.")
        if (
            type(self.gain) not in (int, float)
            or not math.isfinite(self.gain)
            or not 0.1 <= self.gain <= 100
        ):
            raise ValueError("Music gain must be 0.1..100.")
        for key in ("color", "second"):
            object.__setattr__(self, key, self._rgb(getattr(self, key)))
        if not isinstance(self.zones, (list, tuple)) or not 2 <= len(self.zones) <= 7:
            raise ValueError("Choose 2 to 7 chunks.")
        object.__setattr__(self, "zones", tuple(self._rgb(rgb) for rgb in self.zones))
        if self.output is not None and not isinstance(self.output, str):
            raise ValueError("Audio output must be an identifier or None.")

    @staticmethod
    def _rgb(rgb):
        if (
            not isinstance(rgb, (list, tuple))
            or len(rgb) != 3
            or any(type(v) is not int or not 0 <= v <= 255 for v in rgb)
        ):
            raise ValueError("RGB values must be three integers in 0..255.")
        return tuple(rgb)
