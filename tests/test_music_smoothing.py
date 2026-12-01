"""Music-level stability, transient response, frequency selectivity and BLE integration."""

import asyncio
import math
import statistics
import unittest

from led_control.audio.smoothing import MusicSmoother
from led_control.config import RHYTHM_CHAR
from led_control.music import MusicOutput
from led_control.protocol import decode_command, encrypt_command, rhythm_command
from tests.test_music_output import FakeClient

FLAT = (1,) * 6


def band(index, level):
    values = [0.] * 6
    values[index] = level
    return values


def settle(smoother, values, **kwargs):
    for _ in range(50):
        result = smoother.update(values, .02, weights=FLAT, **kwargs)
    return result


class SmoothingTests(unittest.TestCase):
    def test_rise_and_fall_limits_are_one_and_a_half_times_the_old_limits(self):
        for index in range(6):
            with self.subTest(band=index):
                smoother = MusicSmoother()
                rising = [smoother.update(band(index, .2), .02, weights=FLAT) for _ in range(11)]
                self.assertEqual(rising, [10,19,28,37,46,55,64,73,82,91,100])
                self.assertEqual(smoother.update(band(index, .04), .02, weights=FLAT), 94)
                self.assertAlmostEqual(math.hypot(*smoother.bands), smoother.value)

    def test_stalls_do_not_allow_unbounded_jumps(self):
        smoother = MusicSmoother()
        self.assertEqual(smoother.update(band(1, .2), 5, weights=FLAT), 46)
        settle(smoother, band(1, .2))
        self.assertEqual(smoother.update((0,)*6, 5, weights=FLAT), 70)

    def test_rate_limit_uses_time_not_frame_count(self):
        a, b = MusicSmoother(), MusicSmoother()
        for _ in range(5):a.update(band(1, .2), .02, weights=FLAT)
        for _ in range(10):b.update(band(1, .2), .01, weights=FLAT)
        self.assertAlmostEqual(a.value, 46)
        self.assertAlmostEqual(a.value, b.value)

    def test_small_vocal_fluctuations_are_suppressed_more_than_percussion(self):
        deviations = []
        for index in range(6):
            smoother = MusicSmoother()
            settle(smoother, band(index, .1))
            outputs = [smoother.update(band(index, .104 if n % 2 else .096), .02, weights=FLAT)
                       for n in range(160)]
            deviations.append(statistics.pstdev(outputs[20:]))
            self.assertTrue(all(48 <= value <= 52 for value in outputs))
        self.assertTrue(all(deviations[i] < .25 for i in (2, 3, 4)), deviations)
        self.assertTrue(all(deviations[i] >= .75 for i in (0, 1, 5)), deviations)

    def test_beat_passes_even_when_a_vocal_band_is_present(self):
        smoother = MusicSmoother()
        self.assertEqual(settle(smoother, (0, 0, 0, .1, 0, 0)), 50)
        # A new 60-unit bass hit over the unchanged 50-unit midrange.
        self.assertEqual(smoother.update((0, .12, 0, .1, 0, 0), .02, weights=FLAT), 59)
        self.assertEqual(smoother.update((0, 0, 0, .1, 0, 0), .02, weights=FLAT), 53)

    def test_rounding_boundary_does_not_toggle_the_light(self):
        smoother = MusicSmoother()
        settle(smoother, band(1, .1008))
        values = [smoother.update(band(1, .1012 if n % 2 else .1008), .02, weights=FLAT)
                  for n in range(100)]
        self.assertEqual(set(values), {50})

    def test_a_sustained_small_change_eventually_passes(self):
        smoother = MusicSmoother()
        settle(smoother, band(3, .1))
        outputs = [smoother.update(band(3, .104), .02, weights=FLAT) for _ in range(100)]
        self.assertEqual(outputs[0], 50)
        self.assertEqual(outputs[-1], 52)

    def test_filter_uses_elapsed_time_not_update_count(self):
        a, b = MusicSmoother(), MusicSmoother()
        for smoother in (a, b):
            settle(smoother, band(3, .1))
        for _ in range(30):
            a.update(band(3, .104), .02, weights=FLAT)
        for _ in range(60):
            b.update(band(3, .104), .01, weights=FLAT)
        self.assertAlmostEqual(a.value, b.value, places=10)
        # After a pause use the current signal, without replaying old history.
        self.assertEqual(a.update(band(3, .12), 5, weights=FLAT), 60)

    def test_eq_and_gain_keep_the_existing_root_sum_square_mapping(self):
        smoother = MusicSmoother()
        for _ in range(50):
            output = smoother.update((0, .04, 0, .04, 0, 0), .02,
                                 weights=(0, 2, 0, .5, 0, 0), gain=10)
        self.assertEqual(output, round(math.hypot(.08, .02) * 1000))
        self.assertEqual(settle(MusicSmoother(), band(1, 1), gain=100), 100)

    def test_silence_zero_weights_and_invalid_samples_clear_the_tail(self):
        for quiet, weights in [((0,) * 6, FLAT), (band(3, .2), (0,) * 6),
                               ((float('nan'), float('inf'), -1, 0, 0, 0), FLAT),
                               (band(3, .0001), FLAT)]:
            smoother = MusicSmoother()
            settle(smoother, band(3, .1))
            self.assertEqual(smoother.update(quiet, .02, weights=weights), 44)
            for _ in range(10):output=smoother.update(quiet, .02, weights=weights)
            self.assertEqual(output, 1)
            self.assertEqual(smoother.bands, [0.] * 6)


class StreamingSmoothingTests(unittest.IsolatedAsyncioTestCase):
    async def test_frequency_selective_output_reaches_the_ble_packets(self):
        class Source:
            def __init__(self, device):
                self.current = 0
                self.closed = False

            async def start(self):
                pass

            def spectrum(self):
                self.current += 1
                bass = .12 if self.current == 8 else 0
                return math.hypot(bass, .1), (0, bass, 0, .1, 0, 0)

            async def close(self):
                self.closed = True

        class Client(FakeClient):
            def __init__(self):
                super().__init__()
                self.finished = asyncio.Event()

            async def write_gatt_char(self, char, payload, response):
                await super().write_gatt_char(char, payload, response)
                if len([w for w in self.writes if w[1] == RHYTHM_CHAR]) == 10:
                    self.finished.set()

        music = MusicOutput(rhythm_command, encrypt_command(bytes([5]) + b'STOPR'), Source)
        music.eq_weights = FLAT
        client = Client()
        try:
            await music.start(client)
            source = music.source
            await asyncio.wait_for(client.finished.wait(), 2)
            levels = [decode_command(w[2])[2] for w in client.writes if w[1] == RHYTHM_CHAR]
            self.assertEqual(levels[0],1)
            self.assertEqual(levels[7],50)
            self.assertGreater(levels[8],50)
            self.assertGreater(levels[8],levels[9])
            rhythm=[w for w in client.writes if w[1]==RHYTHM_CHAR]
            for previous,current in zip(rhythm,rhythm[1:]):
                delta=decode_command(current[2])[2]-decode_command(previous[2])[2]
                allowed=(450 if delta>0 else 300)*min(.1,current[0]-previous[0])
                self.assertLessEqual(abs(delta),math.ceil(allowed)+1)
        finally:
            await music.stop()
        self.assertTrue(source.closed)
        self.assertAlmostEqual(math.hypot(*music.last_output_bands),music.last_amplitude,delta=.76)
        self.assertEqual([i for i,v in enumerate(music.last_output_bands) if v>0],[3])
        from led_control.controller import LightController
        self.assertEqual(LightController(music=music).snapshot()['music_output_bands'],
                         list(music.last_output_bands))

    async def test_failed_write_does_not_publish_unsent_output(self):
        from tests.test_music_output import FakeSource

        class RejectFrame(FakeClient):
            async def write_gatt_char(self, char, payload, response):
                if char == RHYTHM_CHAR and self.writes:
                    raise RuntimeError("Simulated Bluetooth write failure")
                await super().write_gatt_char(char, payload, response)

        music = MusicOutput(rhythm_command, encrypt_command(bytes([5]) + b'STOPR'), FakeSource)
        try:
            await music.start(RejectFrame())
            await asyncio.wait_for(music.task, 2)
            self.assertEqual(music.last_amplitude, 1)
            self.assertEqual(music.last_output_bands, (0.,) * 6)
            self.assertFalse(music.running)
        finally:
            await music.stop()
