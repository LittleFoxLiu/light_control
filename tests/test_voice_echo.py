"""Echo reference pairing, fallbacks and native echo/near-end preservation."""

import importlib.util
import time
import unittest
from types import SimpleNamespace

import numpy as np

from led_control.voice.echo import EchoCanceller, ReferenceBuffer, SpeakerEchoRemoval
from led_control.voice.processing import BLOCK_FRAMES


class ReferenceTests(unittest.TestCase):
    def test_sample_clock_alignment_wrap_and_missing_frames(self):
        ring = ReferenceBuffer(seconds=0.04)
        end = time.monotonic()
        for index in range(3):
            ring.append(
                np.full((BLOCK_FRAMES, 2), index / 10), end + index * 0.02, "Speakers"
            )
        self.assertTrue(np.allclose(ring.read(end + 0.02, timeout=0), 0.1))
        self.assertTrue(np.allclose(ring.read(end + 0.04, timeout=0), 0.2))
        self.assertIsNone(ring.read(end, timeout=0))
        self.assertIsNone(ring.read(end + 0.06, timeout=0))
        ring.updated_at -= 1
        self.assertIsNone(ring.read(end + 0.04, timeout=0))

    def test_disabled_and_missing_reference_preserve_microphone(self):
        block = np.random.default_rng(1).normal(0, 0.01, (320, 2))
        disabled = SpeakerEchoRemoval(enabled=False)
        result, info = disabled.process(block, time.monotonic())
        np.testing.assert_array_equal(result, block)
        self.assertEqual(info["echo_status"], "disabled")
        missing = SpeakerEchoRemoval()
        missing.canceller = SimpleNamespace(reset=lambda: None)
        missing.reference = SimpleNamespace(buffer=ReferenceBuffer())
        result, info = missing.process(block, time.monotonic())
        np.testing.assert_array_equal(result, block)
        self.assertEqual(info["echo_status"], "waiting")

    def test_reference_failure_resets_filter_before_recovery(self):
        calls = []
        echo = SpeakerEchoRemoval()
        echo.canceller = SimpleNamespace(reset=lambda: calls.append("reset"))
        echo.reference = SimpleNamespace(buffer=ReferenceBuffer())
        echo.was_paired = True
        echo.process(np.zeros((320, 1)), time.monotonic())
        self.assertEqual(calls, ["reset"])
        self.assertFalse(echo.was_paired)


@unittest.skipUnless(
    importlib.util.find_spec("pyaec"), "Optional native pyaec is not installed"
)
class NativeEchoTests(unittest.TestCase):
    def test_delayed_echo_reduced_and_unrelated_near_end_preserved(self):
        rng = np.random.default_rng(41)
        count = 16000 * 6
        reference = rng.normal(0, 0.05, count)
        echo = np.concatenate((np.zeros(640), reference[:-640] * 0.4))
        near = np.zeros(count)
        near[-16000:] = rng.normal(0, 0.02, 16000)
        microphone = (echo + near)[:, None]
        canceller = EchoCanceller()
        output = []
        for offset in range(0, count, 320):
            output.extend(
                canceller.process(
                    microphone[offset : offset + 320], reference[offset : offset + 320]
                )[:, 0]
            )
        output = np.array(output)
        # Far-end-only after convergence: require at least 10 dB reduction.
        far = slice(16000 * 3, 16000 * 4)
        self.assertLess(np.mean(output[far] ** 2), np.mean(echo[far] ** 2) * 0.1)
        # Double talk: preserve independent near-end waveform/amplitude.
        local = near[-16000:]
        clean = output[-16000:]
        self.assertGreater(np.corrcoef(local, clean)[0, 1], 0.9)
        gain = float(np.dot(local, clean) / np.dot(local, local))
        self.assertGreater(gain, 0.8)
        self.assertLess(gain, 1.2)

    def test_silent_reference_does_not_mute_near_end(self):
        near = np.random.default_rng(4).normal(0, 0.02, (320, 1))
        result = EchoCanceller().process(near, np.zeros(320))
        self.assertGreater(float(np.std(result)), float(np.std(near)) * 0.8)
