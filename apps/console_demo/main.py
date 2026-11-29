"""Optional console frontend demonstrating the shared LightController API."""

import argparse
import asyncio
import shlex
from led_control.config import CHAR
from led_control.controller import LightController
from led_control.models import LightSettings

HELP = """Commands: on | off | color R G B | colors R G B R G B
brightness 0-100 | speed 0-100 | effect 0-9 | direction normal/reverse
music on [0-5] | music off | music gain 0.1-100 | music outputs
music output NUMBER | music status | ping | reconnect | help | quit"""


async def execute(args, controller):
    """Parse one console command; hardware behavior belongs to the controller."""
    command = args[0].lower()
    values = args[1:]
    state = controller.settings
    if command in ("help", "?") and not values:
        return HELP
    if command == "ping" and not values:
        return (await controller.ping())["feedback"]
    if command == "reconnect" and not values:
        return (await controller.reconnect())["feedback"]
    if command == "music":
        if not values:
            raise ValueError("Usage: music on/off/gain/outputs/output/status")
        action = values[0].lower()
        if action == "status" and len(values) == 1:
            snapshot = controller.snapshot()
            return f"Music {'on' if snapshot['music_running'] else 'off'}; mode {state.music_mode}, gain {state.gain:g}, level {snapshot['music_level']}."
        if action == "outputs" and len(values) == 1:
            return (
                "\n".join(
                    f"{i}: {name}"
                    for i, (_, name) in enumerate(controller.audio_outputs(), 1)
                )
                or "No playback outputs."
            )
        if action == "off" and len(values) == 1:
            return (await controller.stop_music())["feedback"]
        if action == "on" and len(values) in (1, 2):
            changes = {
                "power": True,
                "mode": "music",
                "music_mode": int(values[1]) if len(values) == 2 else state.music_mode,
            }
        elif action == "gain" and len(values) == 2:
            changes = {"gain": float(values[1])}
        elif action == "output" and len(values) == 2:
            choices = controller.audio_outputs()
            index = int(values[1]) - 1
            if not 0 <= index < len(choices):
                raise ValueError("Choose a number from music outputs.")
            changes = {"output": choices[index][0]}
        else:
            raise ValueError("Unknown music command. Type help.")
    elif command in ("on", "off") and not values:
        changes = {"power": command == "on"}
    else:
        # A console setting acts immediately and replaces an active music effect.
        changes = {"mode": "motion" if state.effect else "color"}
        if command == "color" and len(values) == 3:
            changes.update(color=tuple(map(int, values)), mode="color", effect=0)
        elif command == "colors" and len(values) == 6:
            rgb = tuple(map(int, values))
            changes.update(color=rgb[:3], second=rgb[3:])
        elif command in ("brightness", "speed", "effect") and len(values) == 1:
            changes[command] = int(values[0])
            if command == "effect":
                changes["mode"] = "motion" if changes["effect"] else "color"
        elif (
            command == "direction"
            and len(values) == 1
            and values[0].lower() in ("normal", "reverse")
        ):
            changes["reverse"] = values[0].lower() == "reverse"
        else:
            raise ValueError("Unknown command or arguments. Type help.")
    # Unlike the website's draft UI, this demo applies each valid command.
    # Ordinary setting commands explicitly power on so their result is visible.
    if command in ("color", "colors", "brightness", "speed", "effect", "direction"):
        changes["power"] = True
    return (await controller.apply(changes))["feedback"]


async def main(characteristic=CHAR, response=None, controller=None):
    controller = controller or LightController(
        characteristic=characteristic,
        response=response,
        initial=LightSettings(
            color=(255, 255, 255),
            second=(0, 0, 255),
            brightness=100,
            speed=80,
            effect=0,
        ),
    )
    print("LED console demo")
    print("Run stop_web.bat and close the phone app before using this demo.")
    print(HELP)
    try:
        try:
            await controller.reconnect()
        except Exception:
            print("Could not connect. Check the light, then enter reconnect.")
        while True:
            try:
                args = shlex.split(await asyncio.to_thread(input, "led> "))
                if not args:
                    continue
                if args[0].lower() in ("quit", "exit") and len(args) == 1:
                    break
                print(await execute(args, controller))
            except (EOFError, KeyboardInterrupt):
                break
            except Exception as error:
                print(f"Error: {error}")
    finally:
        await controller.close()


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", choices=["600", "60a", "60b"], default="600")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--response", action="store_const", const=True, dest="response", default=None
    )
    modes.add_argument(
        "--no-response", action="store_const", const=False, dest="response"
    )
    options = parser.parse_args()
    try:
        asyncio.run(
            main(
                "d44bc439-abfd-45a2-b575-925416129" + options.channel, options.response
            )
        )
    except KeyboardInterrupt:
        pass
