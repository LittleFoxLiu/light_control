import asyncio
import time
import unittest
from types import SimpleNamespace
from Crypto.Cipher import AES
import numpy as np
from led_control import protocol as c
from led_control.music import MusicOutput
from led_control.config import RHYTHM_CHAR
from led_control.audio.levels import audio_level, amplitude, LevelSmoother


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


class SmoothingTests(unittest.TestCase):
    def test_rise_and_fall_are_gradual_and_reach_target(self):
        smoother = LevelSmoother()
        rising = [smoother.update(100, 0.02) for _ in range(60)]
        self.assertEqual(rising, sorted(rising))
        self.assertLessEqual(rising[0] - 1, 6)
        self.assertLessEqual(max(b - a for a, b in zip(rising, rising[1:])), 6)
        self.assertEqual(rising[-1], 100)
        falling = [smoother.update(1, 0.02) for _ in range(100)]
        self.assertEqual(falling, sorted(falling, reverse=True))
        self.assertLessEqual(100 - falling[0], 4)
        self.assertLessEqual(max(a - b for a, b in zip(falling, falling[1:])), 4)
        self.assertEqual(falling[-1], 1)

    def test_long_bluetooth_pause_does_not_jump_to_target(self):
        smoother = LevelSmoother()
        self.assertLessEqual(smoother.update(100, 5), 31)

    def test_smoothing_tracks_time_not_update_count(self):
        a, b = LevelSmoother(), LevelSmoother()
        for _ in range(30):
            a.update(80, 0.02)
        for _ in range(60):
            b.update(80, 0.01)
        self.assertAlmostEqual(a.value, b.value, delta=1.5)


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
