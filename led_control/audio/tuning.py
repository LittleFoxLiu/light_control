"""Durable music processing settings, independent of the temporary tuning UI."""

from dataclasses import asdict, dataclass, replace
import json
import logging
import math
import os
from pathlib import Path
import tempfile
from .bands import BAND_COUNT, migrate_legacy_bands

FFT_SIZES = (512, 1024, 2048, 4096, 8192, 16384)


def validate_fft_size(value):
    if type(value) is not int or value not in FFT_SIZES:
        raise ValueError("FFT samples must be 512, 1024, 2048, 4096, 8192 or 16384.")
    return value


def numbers(values, name, maximum):
    if not isinstance(values, (list, tuple)) or len(values) != BAND_COUNT:
        raise ValueError(f"Choose seven {name} values.")
    if any(type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= maximum for v in values):
        raise ValueError(f"{name} values must be numbers in 0..{maximum}.")
    return tuple(float(v) for v in values)


@dataclass(frozen=True)
class MusicTuning:
    rise_step: int = 6
    fall_step: int = 4
    deadbands: tuple[float, ...] = (.5, .75, 2, 3, 2.5, 2.5, .75)
    time_constants_ms: tuple[float, ...] = (12, 18, 150, 260, 200, 200, 18)
    quantization_margin: float = .75
    fft_size: int = 4096

    def __post_init__(self):
        for name in ('rise_step', 'fall_step'):
            if type(getattr(self, name)) is not int or not 1 <= getattr(self, name) <= 100:
                raise ValueError("Rise and fall caps must be integers in 1..100.")
        object.__setattr__(self, 'deadbands', numbers(self.deadbands, 'dead zone', 25))
        object.__setattr__(self, 'time_constants_ms', numbers(self.time_constants_ms, 'smoothing time', 2000))
        value = self.quantization_margin
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 5:
            raise ValueError("Rounding dead zone must be in 0..5.")
        validate_fft_size(self.fft_size)


class MusicTuningStore:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.settings = MusicTuning()
        if self.path:
            try:
                data = json.loads(self.path.read_text(encoding='utf-8'))
                if data['version'] != 1:raise ValueError("Unknown music tuning version.")
                settings = dict(data['settings'])
                for key in ('deadbands', 'time_constants_ms'):
                    if key in settings:settings[key] = migrate_legacy_bands(settings[key])
                self.settings = MusicTuning(**settings)
            except FileNotFoundError:
                pass
            except (OSError, ValueError, TypeError, KeyError):
                logging.getLogger(__name__).warning("Could not load saved music tuning; using defaults.")

    def update(self, changes):
        unknown = set(changes)-set(asdict(self.settings))
        if unknown:raise ValueError("Unknown music tuning setting: "+', '.join(sorted(unknown)))
        updated = replace(self.settings, **changes)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.path.parent,
                                                 prefix='.music-tuning-',suffix='.tmp',delete=False) as stream:
                    temporary = Path(stream.name)
                    json.dump({'version':1,'settings':asdict(updated)},stream,indent=2)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary,self.path)
            finally:
                if temporary:temporary.unlink(missing_ok=True)
        self.settings = updated
        return updated
