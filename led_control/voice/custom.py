"""Persistent editable voice presets and removable default commands."""

from dataclasses import asdict
import json
import logging
from pathlib import Path
import re
from .commands import COMMANDS, normalize_phrase
from ..models import LightSettings
from ..audio.bands import migrate_legacy_bands

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data/voice-commands.json"


def validate_settings(settings):
    if isinstance(settings, dict):
        settings = {key: value for key, value in settings.items() if key != "eq_enabled"}
        if "eq_weights" in settings:settings["eq_weights"] = migrate_legacy_bands(settings["eq_weights"])
    allowed = set(asdict(LightSettings())) - {"output"}
    if not isinstance(settings, dict) or not settings or set(settings) - allowed:
        raise ValueError("Choose valid light settings.")
    try:
        normalized = asdict(LightSettings(**settings))
    except (TypeError, ValueError) as error:
        raise ValueError(str(error)) from error
    return json.loads(json.dumps({key: normalized[key] for key in settings}))


class CommandStore:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.custom = {}
        self.removed_defaults = []
        if self.path and self.path.exists():
            try:
                saved = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(saved, list):  # Migrate the previous keyword/action format.
                    self.custom = self.validate(saved)
                else:
                    self.custom = self.validate(saved["commands"])
                    self.removed_defaults = self.validate_removed(saved.get("removed_defaults", []))
            except (OSError, ValueError, TypeError, KeyError):
                self.custom, self.removed_defaults = {}, []
                logging.getLogger(__name__).warning("Custom voice commands could not be loaded.")

    @staticmethod
    def validate(rows):
        if not isinstance(rows, list) or len(rows) > 50:
            raise ValueError("Choose at most 50 custom commands.")
        presets = {}
        for row in rows:
            if not isinstance(row, dict) or set(row) not in ({"keyword", "settings"}, {"keyword", "action"}):
                raise ValueError("Each command needs a keyword and light settings.")
            keyword = row["keyword"]
            if not isinstance(keyword, str) or not re.fullmatch(r"[a-zA-Z ]{1,60}", keyword):
                raise ValueError("Use English words and spaces, up to 60 characters.")
            keyword = normalize_phrase(keyword)
            if not keyword or keyword in presets:
                raise ValueError("Choose a unique keyword.")
            if "settings" in row:
                settings = row["settings"]
            else:
                action = row["action"]
                if not isinstance(action, str) or action not in COMMANDS:
                    raise ValueError("Choose a supported action.")
                settings = COMMANDS[action]
            presets[keyword] = validate_settings(settings)
        return presets

    @staticmethod
    def validate_removed(removed):
        if not isinstance(removed, list) or any(not isinstance(key, str) or key not in COMMANDS for key in removed):
            raise ValueError("Unknown built-in command.")
        return list(dict.fromkeys(removed))

    @property
    def aliases(self):
        return {**{key: dict(value) for key, value in COMMANDS.items() if key not in self.removed_defaults}, **self.custom}

    @property
    def phrases(self):
        return list(self.aliases)

    def rows(self):
        return [{"keyword": key, "settings": value} for key, value in self.custom.items()]

    def snapshot(self):
        return {
            "commands": self.rows(),
            "builtins": [{"keyword": key, "settings": value} for key, value in COMMANDS.items() if key not in self.removed_defaults and key not in self.custom],
            "removed_defaults": self.removed_defaults,
            "actions": list(COMMANDS),
            "version": 2,
        }

    def save(self, presets, removed_defaults=None):
        rows = [{"keyword": key, "settings": value} for key, value in presets.items()]
        presets = self.validate(rows)
        removed = self.validate_removed(self.removed_defaults if removed_defaults is None else removed_defaults)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps({"version": 2, "commands": rows, "removed_defaults": removed}, indent=2), encoding="utf-8")
            temporary.replace(self.path)
        self.custom, self.removed_defaults = presets, removed
