"""Voice rules and streaming integration without physical audio/Bluetooth."""

import json
import unittest

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from apps.website.api import create_app
from led_control.controller import LightController
from led_control.voice.commands import match_command
from tests.fakes import FakeLight, FakeMusic


class Decoder:
    def AcceptWaveform(self, pcm):
        self.final = pcm != b"\x00\x00"
        return self.final

    def PartialResult(self):
        return json.dumps({"partial": "light on"})

    def Result(self):
        return json.dumps({"text": "light on"})

    def Reset(self):
        pass


class VoiceTests(unittest.TestCase):
    def test_exact_rules_reject_negation_compounds_and_unknowns(self):
        self.assertEqual(match_command(" LIGHT   ON "), {"power": True})
        for phrase in (
            "do not light on",
            "light on light off",
            "[unk]",
            "red",
            "light on please",
        ):
            self.assertIsNone(match_command(phrase))

    def test_stream_partials_do_not_execute_and_final_does(self):
        light = FakeLight()

        async def connect():
            return light

        controller = LightController(connect, FakeMusic())
        from fastapi import FastAPI

        from apps.website.voice import register_voice

        app = FastAPI()
        register_voice(app, controller, Decoder)
        with (
            TestClient(app) as client,
            client.websocket_connect(
                "/api/voice/stream", headers={"Origin": "http://testserver"}
            ) as ws,
        ):
            self.assertEqual(ws.receive_json()["type"], "ready")
            ws.send_bytes(b"\x00\x00")
            self.assertEqual(ws.receive_json()["type"], "partial")
            self.assertEqual(light.writes, [])
            ws.send_bytes(b"\x01\x00")
            self.assertEqual(ws.receive_json()["type"], "transcript")
            result = ws.receive_json()
            self.assertTrue(result["matched"])
            self.assertTrue(result["state"]["settings"]["power"])

    def test_foreign_origin_rejected(self):
        with (
            TestClient(create_app(LightController(music=FakeMusic()))) as client,
            self.assertRaises(WebSocketDisconnect),
            client.websocket_connect(
                "/api/voice/stream", headers={"Origin": "https://example.com"}
            ),
        ):
            pass

    def test_missing_setup_reported_and_invalid_pcm_rejected(self):
        from fastapi import FastAPI

        from apps.website.voice import register_voice

        for factory, expected in (
            (lambda: (_ for _ in ()).throw(RuntimeError("model missing")), "error"),
            (Decoder, "ready"),
        ):
            app = FastAPI()
            register_voice(app, None, factory)
            with (
                TestClient(app) as client,
                client.websocket_connect(
                    "/api/voice/stream", headers={"Origin": "http://testserver"}
                ) as ws,
            ):
                self.assertEqual(ws.receive_json()["type"], expected)
                if expected == "ready":
                    ws.send_bytes(b"x")
                    with self.assertRaises(WebSocketDisconnect):
                        ws.receive_json()
