import asyncio
import time
import unittest
from types import SimpleNamespace
from Crypto.Cipher import AES
import numpy as np
from led_control import protocol as c
from led_control.music import MusicOutput
from led_control.config import RHYTHM_CHAR
from led_control.audio.levels import audio_level, amplitude


class AudioTests(unittest.TestCase):
    def test_signal_and_silence(self):
        self.assertEqual(amplitude(audio_level(np.zeros((2400, 2)))), 1)
        tone = np.sin(np.arange(2400) * 2 * np.pi * 440 / 48000) * 0.1
        stereo = np.column_stack((tone, -tone))
        self.assertAlmostEqual(audio_level(stereo), 0.1 / (2**0.5), places=4)
        self.assertTrue(30 <= amplitude(audio_level(stereo)) <= 40)
        self.assertEqual(amplitude(1, 100), 100)
        self.assertEqual(amplitude(float("nan")), 1)

    def test_apk_wire_format(self):
        self.assertEqual(
            AES.new(c.KEY, AES.MODE_ECB).decrypt(c.rhythm_command(2, 75)).hex(),
            "02024b00000000000000000000000000",
        )


class FakeSource:
    def __init__(self, device):
        self.closed = False

    async def start(self):
        pass

    def level(self):
        return 0.1

    async def close(self):
        self.closed = True


class FakeClient:
    is_connected = True
    services = SimpleNamespace(
        get_characteristic=lambda _: SimpleNamespace(
            properties=["write", "write-without-response"]
        )
    )

    def __init__(self):
        self.writes = []

    async def write_gatt_char(self, char, payload, response):
        self.writes.append((time.monotonic(), char, payload, response))


class StreamingTests(unittest.IsolatedAsyncioTestCase):
    async def test_stream_rate_stop_and_no_microphone_commands(self):
        stop = c.encrypt_command(bytes([5]) + b"STOPR")
        music = MusicOutput(c.rhythm_command, stop, FakeSource)
        client = FakeClient()
        await music.start(client, 2)
        source = music.source
        await asyncio.sleep(0.21)
        await music.stop()
        self.assertTrue(source.closed)
        self.assertFalse(music.running)
        rhythm = [w for w in client.writes if w[1] == RHYTHM_CHAR]
        self.assertGreaterEqual(len(rhythm), 5)
        self.assertTrue(all(b[0] - a[0] >= 0.015 for a, b in zip(rhythm, rhythm[1:])))
        values = [AES.new(c.KEY, AES.MODE_ECB).decrypt(w[2]) for w in rhythm]
        levels = [v[2] for v in values]
        self.assertTrue(all(v[:2] == bytes([2, 2]) for v in values))
        self.assertTrue(all(w[3] is False for w in rhythm))
        self.assertEqual(levels, sorted(levels))
        self.assertLess(levels[0], levels[-1])
        self.assertLessEqual(levels[-1], 50)
        self.assertEqual(client.writes[-1][2], stop)
        count = len(client.writes)
        await asyncio.sleep(0.1)
        self.assertEqual(len(client.writes), count)

    async def test_immediate_stop_releases_capture(self):
        music = MusicOutput(
            c.rhythm_command, c.encrypt_command(bytes([5]) + b"STOPR"), FakeSource
        )
        await music.start(FakeClient())
        source = music.source
        await music.stop()
        self.assertTrue(source.closed)


if __name__ == "__main__":
    unittest.main()
