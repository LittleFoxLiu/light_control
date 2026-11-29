"""Remembered profiles and immediate power behavior."""

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock
from led_control import LightController, LightSettings
from led_control.protocol import color_command, power_command
from led_control.storage import SettingsStore
from tests.fakes import FakeLight, FakeMusic


class StorageTests(unittest.TestCase):
    def test_profile_round_trip_does_not_power_on_at_startup(self):
        with tempfile.TemporaryDirectory() as folder:
            store = SettingsStore(Path(folder) / "settings.json")
            expected = LightSettings(
                power=True,
                mode="motion",
                effect=4,
                brightness=37,
                speed=66,
                reverse=True,
                color=(2, 3, 4),
                gain=9,
            )
            store.save(expected)
            self.assertEqual(store.load(), replace(expected, power=False))
            self.assertEqual(list(Path(folder).glob("*.tmp")), [])

    def test_missing_or_corrupt_profile_uses_defaults(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            store = SettingsStore(path)
            self.assertEqual(store.load(), LightSettings())
            path.write_text("incomplete json")
            with self.assertLogs("led_control.storage", level="WARNING"):
                self.assertEqual(store.load(), LightSettings())


class PowerTests(unittest.IsolatedAsyncioTestCase):
    async def test_power_cycle_and_restart_restore_last_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            store = SettingsStore(Path(folder) / "settings.json")
            light = FakeLight()
            controller = LightController(
                AsyncMock(return_value=light), FakeMusic(), store=store
            )
            await controller.apply(
                {
                    "power": True,
                    "color": (255, 0, 0),
                    "mode": "motion",
                    "effect": 3,
                    "brightness": 25,
                    "speed": 60,
                    "reverse": True,
                }
            )
            expected = controller.settings
            await controller.set_power(False)
            self.assertEqual(light.writes[-1][1], power_command(False))
            await controller.set_power(True)
            self.assertEqual(controller.settings, expected)
            self.assertEqual(
                light.writes[-1][1],
                color_command((255, 0, 0), 3, True, 25, 60, expected.second),
            )
            await controller.close()
            new_light = FakeLight()
            restarted = LightController(
                AsyncMock(return_value=new_light), FakeMusic(), store=store
            )
            self.assertFalse(restarted.settings.power)
            self.assertEqual(new_light.writes, [])
            await restarted.set_power(True)
            self.assertEqual(restarted.settings, expected)
            self.assertEqual(new_light.writes[-1][1], light.writes[-1][1])
            await restarted.close()

    async def test_music_resumes_with_saved_mode_and_gain(self):
        light = FakeLight()
        music = FakeMusic()
        controller = LightController(AsyncMock(return_value=light), music)
        await controller.apply(
            {"power": True, "mode": "music", "music_mode": 2, "gain": 8}
        )
        await controller.set_power(False)
        self.assertFalse(music.running)
        await controller.set_power(True)
        self.assertTrue(music.running)
        self.assertEqual((music.mode, music.gain), (2, 8))
        await controller.close()

    async def test_power_rejects_non_boolean_before_hardware(self):
        connect = AsyncMock()
        controller = LightController(connect, FakeMusic())
        with self.assertRaises(ValueError):
            await controller.set_power(1)
        connect.assert_not_awaited()
