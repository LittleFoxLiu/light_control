import json
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID
from Crypto.Cipher import AES
from led_control import protocol as c
from led_control import bluetooth as bt
from led_control.config import CHAR

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PACKET_DATA = json.loads((FIXTURES / "packets.json").read_text())
PACKETS = {name: bytes.fromhex(value) for name, value in PACKET_DATA["packets"].items()}


class FakeServices:
    def get_characteristic(self, uuid):
        UUID(str(uuid))
        return SimpleNamespace(
            uuid=uuid, properties=["write", "write-without-response", "notify"]
        )


class FakeClient:
    def __init__(self, *args, **kwargs):
        self.services = FakeServices()
        self.is_connected = False
        self.writes = []
        self.callback = None

    async def connect(self):
        self.is_connected = True

    async def disconnect(self):
        self.is_connected = False

    async def start_notify(self, char, callback):
        self.callback = callback

    async def write_gatt_char(self, uuid, payload, response):
        UUID(str(uuid))
        self.writes.append((uuid, payload, response))
        if self.callback:
            tag = c.reply_tag(payload)
            if tag in (b"V0", b"V1"):
                self.callback(None, c.encrypt_command(bytes([15]) + tag + b"TEST"))
            elif tag:
                self.callback(None, c.encrypt_command(bytes([len(tag)]) + tag))


class ProtocolTests(unittest.TestCase):
    def test_power_matches_real_phone_packets(self):
        self.assertEqual(c.power_command(False), PACKETS["a"])
        self.assertEqual(c.power_command(True), PACKETS["b"])

    def test_versions_match_phone_packets(self):
        self.assertEqual(c.version_command(False), PACKETS["init2"])
        self.assertEqual(c.version_command(True), PACKETS["init3"])

    def test_color_matches_apk_layout(self):
        plain = AES.new(c.KEY, AES.MODE_ECB).decrypt(c.color_command((255, 0, 128)))
        self.assertEqual(plain.hex(), "0e53474c5300006450ff0080ff008000")
        with self.assertRaises(ValueError):
            c.color_command((256, 0, 0))

    def test_report_packets_decrypt(self):
        for event in json.loads((FIXTURES / "captured_commands.json").read_text()):
            plain = AES.new(c.KEY, AES.MODE_ECB).decrypt(bytes.fromhex(event["hex"]))
            self.assertIn(plain[1:3], (b"TI", b"VE", b"V0", b"V1", b"TU"))


class ConnectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_connect_and_protocol_reply(self):
        with patch.object(bt, "BleakClient", FakeClient):
            client = await bt.connect()
            self.assertEqual(
                [w[1] for w in client.writes],
                [c.version_command(False), c.version_command(True)],
            )
            await client.command_feedback.send(client, CHAR, c.power_command(True))
            self.assertEqual(client.command_feedback.reply_kind, "protocol")
            self.assertIsNone(client.command_feedback.pending)

    async def test_unrelated_reply_not_accepted(self):
        f = bt.Feedback()
        f.pending = c.power_command(True)
        f.received(None, c.encrypt_command(bytes([6]) + b"SGLSOK"))
        self.assertFalse(f.echo.is_set())
        f.received(None, bytes.fromhex(PACKET_DATA["power_reply"]))
        self.assertTrue(f.echo.is_set())

    async def test_noresponse_mode(self):
        with patch.object(bt, "BleakClient", FakeClient):
            client = await bt.connect(response=False)
            self.assertTrue(all(w[2] is False for w in client.writes))


class EffectTests(unittest.TestCase):
    def test_effect_fields_and_brightness_scaling(self):
        plain = AES.new(c.KEY, AES.MODE_ECB).decrypt(
            c.color_command(
                (255, 100, 0),
                effect=1,
                reverse=True,
                brightness=50,
                speed=25,
                second=(0, 0, 255),
            )
        )
        self.assertEqual(plain.hex(), "0e53474c53010164197f320000007f00")

    def test_effect_ranges(self):
        for kwargs in ({"effect": 10}, {"brightness": 101}, {"speed": -1}):
            with self.assertRaises(ValueError):
                c.color_command((255, 0, 0), **kwargs)


if __name__ == "__main__":
    unittest.main()
