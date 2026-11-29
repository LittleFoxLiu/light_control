"""Shared-controller validation, lifecycle, and dependency-boundary checks."""

import ast
from dataclasses import FrozenInstanceError
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, patch
from led_control import LightController, LightSettings
from led_control import controller as module
from tests.fakes import FakeLight, FakeMusic


class ControllerTests(unittest.IsolatedAsyncioTestCase):
    async def test_invalid_settings_never_touch_hardware_or_music(self):
        connector = AsyncMock()
        music = FakeMusic()
        music.stop = AsyncMock()
        controller = LightController(connector, music)
        before = controller.settings
        for values in (
            {"brightness": 101},
            {"color": [True, 0, 0]},
            {"mode": "invalid"},
            {"gain": float("nan")},
            {"power": None},
            {"unknown": 1},
        ):
            with self.assertRaises(ValueError):
                await controller.apply(values)
        connector.assert_not_awaited()
        music.stop.assert_not_awaited()
        self.assertEqual(controller.settings, before)

    async def test_custom_transport_options_are_shared(self):
        light = FakeLight()
        with patch.object(module, "connect", AsyncMock(return_value=light)) as connect:
            controller = LightController(
                characteristic="custom-channel", response=False
            )
            await controller.reconnect()
            connect.assert_awaited_once_with(
                characteristic="custom-channel", response=False
            )
            await controller.apply({"power": True})
            self.assertEqual(light.writes[-1][0], "custom-channel")
            await controller.close()

    async def test_close_does_not_turn_off_the_light(self):
        light = FakeLight()
        controller = LightController(AsyncMock(return_value=light), FakeMusic())
        await controller.reconnect()
        await controller.close()
        self.assertEqual(light.writes, [])
        self.assertFalse(light.is_connected)

    async def test_settings_are_immutable_and_normalized(self):
        settings = LightSettings(color=[255, 0, 0], zones=[[255, 0, 0], [0, 0, 255]])
        self.assertEqual(settings.color, (255, 0, 0))
        self.assertIsInstance(settings.zones, tuple)
        with self.assertRaises(FrozenInstanceError):
            settings.brightness = 10


class DependencyTests(unittest.TestCase):
    def test_core_has_no_frontend_dependencies(self):
        root = Path(__file__).resolve().parents[1]
        forbidden = ("apps", "fastapi", "uvicorn", "pydantic")
        for file in (root / "led_control").rglob("*.py"):
            if file.name == "__main__.py":
                continue  # Documented old console-entry shim.
            for node in ast.walk(ast.parse(file.read_text(encoding="utf-8-sig"))):
                names = (
                    [alias.name for alias in node.names]
                    if isinstance(node, ast.Import)
                    else [node.module or ""]
                    if isinstance(node, ast.ImportFrom)
                    else []
                )
                self.assertFalse(
                    any(name.split(".")[0] in forbidden for name in names), str(file)
                )

    def test_website_does_not_import_console_or_hardware_helpers(self):
        root = Path(__file__).resolve().parents[1]
        for file in (root / "apps/website").glob("*.py"):
            for node in ast.walk(ast.parse(file.read_text(encoding="utf-8-sig"))):
                if isinstance(node, ast.ImportFrom):
                    self.assertNotIn("console_demo", node.module or "")
                    self.assertNotIn(
                        node.module,
                        (
                            "led_control.bluetooth",
                            "led_control.protocol",
                            "led_control.music",
                            "led_control.audio.capture",
                        ),
                    )


if __name__ == "__main__":
    unittest.main()
