import contextlib
import io
import unittest
from unittest.mock import AsyncMock, patch
from Crypto.Cipher import AES
from apps.console_demo import main as console
from led_control import protocol, bluetooth
from led_control.controller import LightController
from led_control.models import LightSettings
from tests.test_light_control import FakeClient


class ConsoleTests(unittest.IsolatedAsyncioTestCase):
    async def run_commands(self, commands):
        client = FakeClient()
        client.is_connected = True
        client.command_feedback = bluetooth.Feedback()
        music = AsyncMock()
        music.mode = 0
        music.gain = 5.0
        music.last_amplitude = 1
        music.running = False

        async def connect():
            return client

        controller = LightController(
            connect,
            music,
            initial=LightSettings(
                color=(255, 255, 255),
                second=(0, 0, 255),
                brightness=100,
                speed=80,
                effect=0,
            ),
        )
        with (
            patch("builtins.input", side_effect=commands),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            await console.main(controller=controller)
        self.assertFalse(client.is_connected)
        music.stop.assert_awaited()
        return client, music

    async def test_settings_and_power_after_reorganization(self):
        client, _ = await self.run_commands(
            [
                "on",
                "colors 255 0 0 0 0 255",
                "effect 1",
                "brightness 50",
                "speed 25",
                "direction reverse",
                "off",
                "quit",
            ]
        )
        self.assertEqual(client.writes[0][1], protocol.power_command(True))
        self.assertEqual(
            AES.new(protocol.KEY, AES.MODE_ECB).decrypt(client.writes[-2][1]).hex(),
            "0e53474c53010164197f000000007f00",
        )
        self.assertEqual(client.writes[-1][1], protocol.power_command(False))

    async def test_invalid_input_does_not_write(self):
        client, _ = await self.run_commands(
            ["debug A", "replay a", "brightness 101", "color 256 0 0", "quit"]
        )
        self.assertEqual(client.writes, [])

    async def test_music_then_off_stops_and_disconnects(self):
        client, music = await self.run_commands(["music on", "off", "quit"])
        music.start.assert_awaited_once_with(client, 0)
        self.assertGreaterEqual(music.stop.await_count, 2)
        self.assertEqual(client.writes[-1][1], protocol.power_command(False))
