"""Small, exact English command vocabulary; no fuzzy or generative dispatch."""

import re

COMMANDS = {
    "light on": {"power": True},
    "light off": {"power": False},
    "red light": {"mode": "color", "color": [255, 0, 0]},
    "green light": {"mode": "color", "color": [0, 255, 0]},
    "blue light": {"mode": "color", "color": [0, 0, 255]},
    "white light": {"mode": "color", "color": [255, 255, 255]},
    "brightness low": {"brightness": 20},
    "brightness medium": {"brightness": 50},
    "brightness high": {"brightness": 100},
    "music mode": {"mode": "music"},
    "color mode": {"mode": "color"},
    "motion mode": {"mode": "motion"},
    "chunk mode": {"mode": "chunks"},
}


def match_command(text):
    normalized = re.sub(r"\s+", " ", text.strip().lower())
    command = COMMANDS.get(normalized)
    return dict(command) if command is not None else None


def normalize_phrase(text):
    return " ".join(re.sub(r"[^a-z0-9\s]", " ", text.lower()).split())


def evaluate_command(text, aliases=None):
    """Accept one complete supported phrase, without a wake prefix."""
    text = normalize_phrase(text)
    action = aliases.get(text) if aliases is not None else text
    changes = action if isinstance(action, dict) else match_command(action) if isinstance(action, str) else None
    accepted = changes is not None
    return {
        "accepted": accepted,
        "reason": "command" if accepted else "unsupported" if text else "empty",
        "command": text if accepted else None,
        "action": action if accepted else None,
    }


async def dispatch(controller, text):
    changes = dict(text) if isinstance(text, dict) else match_command(text)
    if changes is None:
        return None
    if set(changes) == {"power"}:
        return await controller.set_power(changes["power"])
    return await controller.apply(changes)
