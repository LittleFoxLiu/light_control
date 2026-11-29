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
}


def match_command(text):
    normalized = re.sub(r"\s+", " ", text.strip().lower())
    command = COMMANDS.get(normalized)
    return dict(command) if command is not None else None


async def dispatch(controller, text):
    changes = match_command(text)
    if changes is None:
        return None
    if "power" in changes:
        return await controller.set_power(changes["power"])
    return await controller.apply(changes)
