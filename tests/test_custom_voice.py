"""Custom vocabulary persistence, live reload, dispatch and safe HTTP edits."""

import tempfile
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from apps.website.api import create_app
from led_control.controller import LightController
from led_control.voice.background import BackgroundVoice
from led_control.voice.commands import evaluate_command
from led_control.voice.custom import CommandStore
from led_control.voice.recognition import validate_phrases
from tests.fakes import FakeMusic
from tests.test_voice import Source


class StoreTests(unittest.TestCase):
    def test_persist_normalized_keywords_and_canonical_actions(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "commands.json"
            store = CommandStore(path)
            aliases = store.validate([{"keyword": "  Lights   Out ", "action": "light off"}])
            store.save(aliases)
            loaded = CommandStore(path)
            self.assertEqual(loaded.custom, {"lights out": {"power": False}})
            decision = evaluate_command("Lights out!", loaded.aliases)
            self.assertTrue(decision["accepted"])
            self.assertEqual(decision["action"], {"power": False})
            self.assertIn("lights out", loaded.phrases)
            self.assertEqual(list(Path(folder).glob("*.tmp")), [])

    def test_invalid_or_ambiguous_keywords(self):
        for rows in (
            [{"keyword": "hello", "action": "arbitrary action"}],
            [{"keyword": "hello", "action": "light on"}, {"keyword": "HELLO", "action": "light off"}],
            [{"keyword": "   ", "action": "light on"}],
            [{"keyword": "123", "action": "light on"}],
        ):
            with self.assertRaises(ValueError):
                CommandStore.validate(rows)

    def test_old_saved_mappings_migrate_without_losing_keywords(self):
        import json
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "commands.json"
            path.write_text(json.dumps([{"keyword": "party", "action": "music mode"}]))
            store = CommandStore(path)
            self.assertEqual(store.custom, {"party": {"mode": "music"}})
            store.save(store.custom, ["light on"])
            restored = CommandStore(path)
            self.assertNotIn("light on", restored.phrases)
            self.assertFalse(evaluate_command("light on", restored.aliases)["accepted"])
            self.assertEqual(evaluate_command("party", restored.aliases)["action"], {"mode": "music"})
            restored.save(restored.custom, [])
            self.assertIn("light on", restored.phrases)

    def test_invalid_scene_settings_are_rejected(self):
        for settings in ({}, {"mode": "invalid"}, {"brightness": 101}, {"power": 1}, {"color": [256, 0, 0]}, {"zones": [[1, 2, 3]]}, {"output": "unknown"}, {"arbitrary": True}):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                CommandStore.validate([{"keyword": "party", "settings": settings}])

    def test_default_can_be_overridden_and_removed_without_fallback(self):
        store = CommandStore()
        store.save(store.validate([{"keyword": "red light", "settings": {"power": True, "color": [10, 20, 30], "mode": "color"}}]))
        self.assertEqual(evaluate_command("red light", store.aliases)["action"]["color"], [10, 20, 30])
        store.save({}, ["red light"])
        self.assertFalse(evaluate_command("red light", store.aliases)["accepted"])

    def test_unknown_model_words_are_reported(self):
        model = type("Model", (), {"vosk_model_find_word": lambda self, word: -1 if word == "gibberishword" else 1})()
        with patch("led_control.voice.recognition.get_model", return_value=model):
            validate_phrases(["lights out"])
            with self.assertRaisesRegex(ValueError, "gibberishword"):
                validate_phrases(["gibberishword"])


class LiveTests(unittest.IsolatedAsyncioTestCase):
    async def test_save_reloads_listening_and_alias_dispatches_selected_action(self):
        class TrackingSource(Source):
            def __init__(self, **kwargs):
                super().__init__(**kwargs)
                self.phrases = kwargs["phrases"]
        controller = AsyncMock()
        voice = BackgroundVoice(controller, source_factory=TrackingSource)
        await voice.start()
        old = voice.source
        await voice.update_commands([{"keyword": "lights out", "action": "light off"}])
        self.assertTrue(old.closed)
        self.assertIn("lights out", voice.source.phrases)
        self.assertTrue(voice.snapshot()["listening"])
        controller.set_power.assert_not_awaited()
        await voice.handle_final("lights out")
        await voice.command_task
        controller.set_power.assert_awaited_once_with(False)
        await voice.close()

    async def test_full_color_motion_and_chunk_presets_dispatch_atomically(self):
        scenes = [
            {"power": True, "mode": "color", "color": [18, 52, 86], "brightness": 37},
            {"power": True, "mode": "motion", "effect": 4, "speed": 65, "reverse": True, "color": [1, 2, 3], "second": [4, 5, 6]},
            {"power": True, "mode": "chunks", "zones": [[1, 2, 3], [4, 5, 6], [7, 8, 9]], "brightness": 70},
        ]
        for scene in scenes:
            with self.subTest(scene=scene):
                controller = AsyncMock()
                voice = BackgroundVoice(controller, source_factory=Source)
                await voice.update_commands([{"keyword": "party", "settings": scene}])
                await voice.handle_final("party")
                await voice.command_task
                controller.apply.assert_awaited_once_with(scene)
                controller.set_power.assert_not_awaited()

    async def test_removed_default_does_not_dispatch(self):
        controller = AsyncMock()
        voice = BackgroundVoice(controller, source_factory=Source)
        await voice.update_commands([], ["light on"])
        await voice.handle_final("light on")
        self.assertIsNone(voice.command_task)
        controller.set_power.assert_not_awaited()

    async def test_saving_while_paused_does_not_start_microphone(self):
        voice = BackgroundVoice(AsyncMock(), source_factory=Source)
        await voice.update_commands([{"keyword": "party", "action": "music mode"}])
        self.assertIsNone(voice.source)
        self.assertFalse(voice.enabled)


class ApiTests(unittest.TestCase):
    def test_save_test_and_delete_never_control_the_light(self):
        controller = LightController(music=FakeMusic())
        voice = BackgroundVoice(controller, source_factory=Source)
        with TestClient(create_app(controller, voice)) as client:
            body = {"commands": [{"keyword": "lights out", "settings": {"power": False}}]}
            self.assertEqual(client.post("/api/voice/commands", json=body).status_code, 403)
            headers = {"X-Light-Control": "1"}
            response = client.post("/api/voice/commands", json=body, headers=headers)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(client.get("/api/voice/commands").json()["commands"], body["commands"])
            result = client.post("/api/voice/test", json={"text": "lights out"}, headers=headers).json()
            self.assertEqual((result["accepted"], result["action"], result["executed"]), (True, {"power": False}, False))
            invalid = client.post("/api/voice/commands", json={"commands": [{"keyword": "lights out", "settings": {"mode": "invalid"}}]}, headers=headers)
            self.assertEqual(invalid.status_code, 422)
            self.assertEqual(voice.commands.rows(), body["commands"])
            self.assertEqual(client.post("/api/voice/commands", json={"commands": []}, headers=headers).status_code, 200)
            self.assertFalse(evaluate_command("lights out", voice.commands.aliases)["accepted"])
            self.assertIsNone(controller.client)
