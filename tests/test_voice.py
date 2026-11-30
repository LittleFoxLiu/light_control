"""Direct command matching and persistent voice lifecycle without physical devices."""

import asyncio
from collections import deque
import unittest
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient
from apps.website.api import create_app
from led_control.controller import LightController
from led_control.voice.background import BackgroundVoice
from led_control.voice.commands import match_command, evaluate_command
from tests.fakes import FakeLight, FakeMusic


class Source:
    events = []

    def __init__(self, **kwargs):
        self.items = deque(self.events)
        self.closed = False

    async def start(self):
        pass

    def read(self):
        return self.items.popleft() if self.items else None

    def alive(self):
        return not self.closed

    async def close(self):
        self.closed = True


class GateTests(unittest.TestCase):
    def test_exact_rules_remain_strict(self):
        self.assertEqual(match_command(" LIGHT ON "), {"power": True})
        self.assertIsNone(match_command("do not light on"))

    def test_commands_work_without_prefix(self):
        for text in ("light on", "red light", "blue light", "brightness high"):
            self.assertTrue(evaluate_command(text)["accepted"])
        result = evaluate_command("LIGHT ON!")
        self.assertEqual(result["command"], "light on")

    def test_unrelated_prefixed_and_compound_speech_is_rejected(self):
        for text in ("please light on", "command light on", "hey yo light on", "command", "do not light on", "light on and light off"):
            self.assertFalse(evaluate_command(text)["accepted"], text)

    def test_unknown_or_empty_speech_does_not_arm_anything(self):
        self.assertEqual(evaluate_command("make a sandwich")["reason"], "unsupported")
        self.assertEqual(evaluate_command("   ")["reason"], "empty")
        self.assertTrue(evaluate_command("light on")["accepted"])


class BackgroundTests(unittest.IsolatedAsyncioTestCase):
    async def test_unknown_command_never_dispatches(self):
        controller = AsyncMock()
        voice = BackgroundVoice(controller)
        await voice.handle_final("please light on")
        controller.set_power.assert_not_awaited()

    async def test_live_direct_command_dispatches(self):
        controller = AsyncMock()
        voice = BackgroundVoice(controller)
        await voice.handle_final("light on")
        await voice.command_task
        controller.set_power.assert_awaited_once_with(True)

    async def test_test_only_detects_without_dispatch(self):
        controller = AsyncMock()
        voice = BackgroundVoice(controller)
        voice.test_only = True
        await voice.handle_final("red light")
        self.assertIn("Test passed", voice.message)
        controller.apply.assert_not_awaited()

    async def test_partials_and_browser_independence(self):
        class PartialSource(Source):
            events = [
                {"type": "ready", "microphone": "fake"},
                {"type": "partial", "text": "light on"},
            ]

        controller = AsyncMock()
        voice = BackgroundVoice(controller, source_factory=PartialSource)
        await voice.start()
        source = voice.source
        await asyncio.sleep(0.12)
        self.assertTrue(voice.snapshot()["listening"])
        controller.set_power.assert_not_awaited()
        await voice.pause()
        self.assertTrue(source.closed)
        self.assertFalse(voice.snapshot()["listening"])

    async def test_queued_partials_do_not_delay_final_command(self):
        class BurstSource(Source):
            events = ([{"type": "ready", "microphone": "fake"}]
                      + [{"type": "partial", "text": "light"}] * 20
                      + [{"type": "final", "text": "light on"}])

        voice = BackgroundVoice(AsyncMock(), source_factory=BurstSource)
        voice.test_only = True
        await voice.start()
        try:
            async with asyncio.timeout(.2):
                while voice.last_decision is None:
                    await asyncio.sleep(.005)
            self.assertTrue(voice.last_decision["accepted"])
        finally:
            await voice.pause()

    async def test_immediate_pause_closes_source(self):
        voice = BackgroundVoice(AsyncMock(), source_factory=Source)
        await voice.start()
        source = voice.source
        await voice.pause()
        self.assertTrue(source.closed)


class VoiceApiTests(unittest.TestCase):
    def test_command_demo_is_safe_and_requires_header(self):
        light = FakeLight()
        controller = LightController(music=FakeMusic())
        app = create_app(controller)
        with TestClient(app) as client:
            self.assertEqual(
                client.post("/api/voice/test", json={"text": "command"}).status_code, 403
            )
            for text, expected in [
                ("command", "unsupported"),
                ("light on", "command"),
                ("command light on", "unsupported"),
                ("red light", "command"),
            ]:
                result = client.post(
                    "/api/voice/test",
                    json={"text": text},
                    headers={"X-Light-Control": "1"},
                )
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json()["reason"], expected)
                self.assertFalse(result.json()["executed"])
            self.assertEqual(light.writes, [])
            self.assertFalse(client.get("/api/voice").json()["listening"])

    def test_opening_or_closing_browser_api_does_not_pause_listener(self):
        controller = LightController(music=FakeMusic())
        voice = BackgroundVoice(controller)
        voice.pause = AsyncMock()
        with TestClient(create_app(controller, voice)) as client:
            client.get("/api/voice")
            client.get("/api/state")
            voice.pause.assert_not_awaited()
        voice.pause.assert_awaited_once()  # server shutdown only


if __name__ == "__main__":
    unittest.main()
