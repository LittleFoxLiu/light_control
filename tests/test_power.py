"""Remembered profiles and immediate power behavior."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch
from led_control import LightController, LightSettings
from led_control.protocol import color_command, power_command, rhythm_command, encrypt_command
from led_control.config import RHYTHM_CHAR
from led_control.music import MusicOutput
from led_control.storage import SettingsStore
from tests.fakes import FakeLight, FakeMusic


class StorageTests(unittest.TestCase):
    def test_profile_round_trip_preserves_saved_power(self):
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
            self.assertEqual(store.load(), expected)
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
                light.writes[-2][1],
                color_command((255, 0, 0), 3, True, 25, 60, expected.second),
            )
            await controller.close()
            new_light = FakeLight()
            restarted = LightController(
                AsyncMock(return_value=new_light), FakeMusic(), store=store
            )
            self.assertTrue(restarted.settings.power)
            self.assertEqual(new_light.writes, [])
            await restarted.restore_saved_state()
            self.assertEqual(restarted.settings, expected)
            self.assertEqual(new_light.writes[-1][1], light.writes[-2][1])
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

    async def test_scene_is_prepared_before_power_on_in_every_mode(self):
        class Source:
            def __init__(self, device): pass
            async def start(self): pass
            def level(self): return 0.1
            async def close(self): pass
        for mode in ("color", "motion", "chunks", "music"):
            with self.subTest(mode=mode):
                light = FakeLight()
                music = MusicOutput(rhythm_command, encrypt_command(bytes([5]) + b"STOPR"), Source)
                controller = LightController(AsyncMock(return_value=light), music, initial=LightSettings(mode=mode))
                await controller.set_power(True)
                on = next(i for i, w in enumerate(light.writes) if w[1] == power_command(True))
                self.assertGreater(on, 0)
                if mode == "music":
                    self.assertEqual(light.writes[on-1], (RHYTHM_CHAR, rhythm_command(0, 1)))
                elif mode in ("color", "motion"):
                    self.assertEqual(light.writes[on-1][1], color_command(controller.settings.color, controller.settings.effect if mode == "motion" else 0, controller.settings.reverse, controller.settings.brightness, controller.settings.speed, controller.settings.second))
                else:
                    self.assertEqual(on, len(light.writes)-1)
                await controller.close()

    async def test_failed_scene_preparation_does_not_power_on(self):
        light = FakeLight()
        controller = LightController(AsyncMock(return_value=light), FakeMusic())
        with patch.object(controller, "send", AsyncMock(side_effect=RuntimeError("Scene failed"))):
            with self.assertRaisesRegex(RuntimeError, "Scene failed"):
                await controller.set_power(True)
        self.assertFalse(controller.settings.power)
        self.assertNotIn(power_command(True), [w[1] for w in light.writes])

    async def test_stored_music_resumes_without_toggling_power(self):
        with tempfile.TemporaryDirectory() as folder:
            store = SettingsStore(Path(folder)/"settings.json")
            expected = LightSettings(power=True, mode="music", music_mode=2, gain=8, eq_enabled=True)
            store.save(expected)
            light, music = FakeLight(), FakeMusic()
            controller = LightController(AsyncMock(return_value=light), music, store=store)
            await controller.restore_saved_state()
            self.assertEqual(controller.settings, expected)
            self.assertTrue(music.running)
            self.assertEqual((music.mode, music.gain, music.eq_enabled), (2, 8, True))
            self.assertNotIn(power_command(True), [w[1] for w in light.writes])
            self.assertEqual(store.load(), expected)
            await controller.close()

    async def test_off_startup_is_idle_and_failed_restore_preserves_saved_on(self):
        with tempfile.TemporaryDirectory() as folder:
            store = SettingsStore(Path(folder)/"settings.json")
            connector = AsyncMock(side_effect=RuntimeError("Unavailable"))
            controller = LightController(connector, FakeMusic(), store=store)
            await controller.restore_saved_state()
            connector.assert_not_awaited()
            expected = LightSettings(power=True, mode="motion", effect=4)
            store.save(expected)
            controller = LightController(connector, FakeMusic(), store=store)
            result = await controller.restore_saved_state()
            self.assertTrue(result["settings"]["power"])
            self.assertIn("reconnect", result["feedback"])
            self.assertEqual(store.load(), expected)

    async def test_power_rejects_non_boolean_before_hardware(self):
        connect = AsyncMock()
        controller = LightController(connect, FakeMusic())
        with self.assertRaises(ValueError):
            await controller.set_power(1)
        connect.assert_not_awaited()
