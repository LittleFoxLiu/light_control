"""Web API and palette transfer tests; no Bluetooth/audio hardware required."""

import unittest
from fastapi.testclient import TestClient
from tests.fakes import FakeLight, FakeMusic
from led_control.protocol import decode_command, power_command
from led_control.palette import palette_packets, upload_palette
from led_control.controller import LightController
from apps.website.api import create_app


class PaletteTests(unittest.IsolatedAsyncioTestCase):
    async def test_seven_zone_upload_and_cleanup(self):
        client = FakeLight()
        colors = [(i * 20, 0, 255) for i in range(7)]
        header, packets = palette_packets(colors, 50)
        self.assertEqual(
            decode_command(header).hex(), "094d554c540000645007000000000000"
        )
        self.assertEqual(
            [packet[:2] for packet in packets], [bytes([19, 0]), bytes([4, 1])]
        )
        self.assertTrue(all(len(p) == 20 for p in packets))
        self.assertEqual(packets[1][2:5], bytes([60, 0, 127]))
        result = await upload_palette(client, colors, 50)
        self.assertIn("replied", result)
        self.assertEqual(len(client.writes), 3)
        self.assertEqual(client.command_feedback.listeners, set())

    async def test_rejected_palette_does_not_send_data(self):
        client = FakeLight(reject=True)
        with self.assertRaisesRegex(RuntimeError, "rejected"):
            await upload_palette(client, [(255, 0, 0), (0, 0, 255)])
        self.assertEqual(len(client.writes), 1)
        self.assertEqual(client.command_feedback.listeners, set())

    async def test_no_notifications_never_claims_success(self):
        client = FakeLight()
        client.command_feedback.subscribed = False
        with self.assertRaisesRegex(RuntimeError, "notifications"):
            await upload_palette(client, [(255, 0, 0), (0, 0, 255)])
        self.assertEqual(client.writes, [])


class WebTests(unittest.TestCase):
    def setUp(self):
        self.light = FakeLight()

        async def connect():
            return self.light

        self.service = LightController(connect, FakeMusic())
        self.client = TestClient(create_app(self.service))
        self.client.__enter__()
        self.headers = {"X-Light-Control": "1"}

    def tearDown(self):
        self.client.__exit__(None, None, None)

    def patch(self, data):
        return self.client.patch("/api/settings", json=data, headers=self.headers)

    def test_controls_chunks_music_and_off(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertFalse(self.client.get("/api/state").json()["connected"])
        self.assertEqual(
            self.patch({"power": True, "color": [255, 0, 0]}).status_code, 200
        )
        result = self.patch({"mode": "chunks", "zones": [[255, 0, 0], [0, 0, 255]]})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["feedback"], "Chunks applied · light replied")
        result = self.patch({"mode": "music", "gain": 10})
        self.assertTrue(result.json()["music_running"])
        self.assertFalse(self.patch({"power": False}).json()["music_running"])
        self.assertEqual(self.light.writes[-1][1], power_command(False))

    def test_power_route_is_immediate_and_restores_applied_profile(self):
        self.patch({"power": True, "color": [200, 0, 0], "brightness": 27})
        before = self.service.settings
        off = self.client.post(
            "/api/power", json={"power": False}, headers=self.headers
        )
        self.assertEqual(off.status_code, 200)
        self.assertEqual(self.light.writes[-1][1], power_command(False))
        self.assertEqual(off.json()["settings"]["brightness"], 27)
        on = self.client.post("/api/power", json={"power": True}, headers=self.headers)
        self.assertEqual(on.status_code, 200)
        self.assertEqual(self.service.settings, before)
        count = len(self.light.writes)
        invalid = self.client.post(
            "/api/power",
            json={"power": True, "color": [0, 255, 0]},
            headers=self.headers,
        )
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual(len(self.light.writes), count)

    def test_invalid_input_and_missing_header_do_not_write(self):
        self.assertEqual(
            self.client.patch("/api/settings", json={"power": True}).status_code, 403
        )
        for data in (
            {"color": [256, 0, 0]},
            {"zones": [[0, 0, 0]]},
            {"brightness": 101},
            {"mode": "pixels"},
            {"power": None},
        ):
            self.assertEqual(self.patch(data).status_code, 422)
        self.assertEqual(self.light.writes, [])

    def test_offline_editing_does_not_connect(self):
        result = self.patch({"brightness": 25, "mode": "motion", "effect": 3})
        self.assertEqual(result.status_code, 200)
        self.assertFalse(result.json()["connected"])
        self.assertEqual(result.json()["settings"]["brightness"], 25)


if __name__ == "__main__":
    unittest.main()
