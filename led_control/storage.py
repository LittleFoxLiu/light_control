"""Atomic persistence of the last applied profile; startup never powers the light on."""

from dataclasses import asdict, replace
import json
import logging
import os
from pathlib import Path
import tempfile
from .models import LightSettings


class SettingsStore:
    def __init__(self, path):
        self.path = Path(path)

    def load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if data.get("version") != 1:
                raise ValueError("Unsupported saved-settings version.")
            settings = LightSettings(**data["settings"])
            return replace(settings, power=False)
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
