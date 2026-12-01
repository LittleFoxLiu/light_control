"""Atomic local storage for named seven-band EQ presets, independent of live settings."""

import json
import logging
from pathlib import Path
import uuid
from .equalizer import validate_weights
from .bands import migrate_legacy_bands


class EQPresets:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.presets = []
        if self.path and self.path.exists():
            try:
                rows = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(rows, list) or len(rows) > 30:
                    raise ValueError("Invalid EQ preset file.")
                seen = set()
                for row in rows:
                    name = self.name(row["name"])
                    identifier = str(uuid.UUID(hex=row["id"])).replace("-", "")
                    if name.casefold() in seen:
                        raise ValueError("Duplicate EQ preset.")
                    seen.add(name.casefold())
                    self.presets.append({"id": identifier, "name": name, "weights": list(validate_weights(migrate_legacy_bands(row["weights"])))})
            except (OSError, ValueError, TypeError, KeyError):
                self.presets = []
                logging.getLogger(__name__).warning("Could not load saved EQ presets.")

    @staticmethod
    def name(value):
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 40 or any(ord(c) < 32 for c in value):
            raise ValueError("Use an EQ name of 1 to 40 characters.")
        return value.strip()

    def commit(self, rows):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
            temporary.replace(self.path)
        self.presets = rows

    def add(self, name, weights):
        name = self.name(name)
        weights = list(validate_weights(weights))
        if len(self.presets) >= 30:
            raise ValueError("Save at most 30 EQ presets.")
        if any(row["name"].casefold() == name.casefold() for row in self.presets):
            raise ValueError("That EQ name already exists.")
        self.commit([*self.presets, {"id": uuid.uuid4().hex, "name": name, "weights": weights}])

    def remove(self, identifier):
        rows = [row for row in self.presets if row["id"] != identifier]
        if len(rows) == len(self.presets):
            raise KeyError("EQ preset not found.")
        self.commit(rows)
