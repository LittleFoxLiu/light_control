"""Atomic persistence of the last applied profile; including the saved power state."""

from dataclasses import asdict
import json
import logging
import os
from pathlib import Path
import tempfile
from .models import LightSettings
from .audio.bands import migrate_legacy_bands


class SettingsStore:
    def __init__(self, path):
        self.path = Path(path)

    def load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("version") != 1:
                raise ValueError("Unsupported saved-settings version.")
            profile = dict(data["settings"])
            profile.pop("eq_enabled", None)  # Retired switch; retain all stored band weights.
            if "eq_weights" in profile:profile["eq_weights"] = migrate_legacy_bands(profile["eq_weights"])
            settings = LightSettings(**profile)
            return settings
        except FileNotFoundError:
            return LightSettings()
        except (OSError, ValueError, TypeError, KeyError) as error:
            logging.getLogger(__name__).warning(
                "Could not load saved light settings: %s", error
            )
            return LightSettings()

    def save(self, settings):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=".light-settings-",
                suffix=".tmp",
                delete=False,
            ) as stream:
                temporary = Path(stream.name)
                json.dump(
                    {"version": 1, "settings": asdict(settings)}, stream, indent=2
                )
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
