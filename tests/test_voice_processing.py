"""Signal and endpoint regression tests; no microphone or lamp required."""

import json
import unittest

import numpy as np

from led_control.voice.processing import (
    BLOCK_FRAMES,
    MicrophoneConditioner,
    UtteranceDecoder,
)


def tone(amplitude, frequency, count=BLOCK_FRAMES, offset=0):
    return amplitude * np.sin(
        2 * np.pi * frequency * (np.arange(count) + offset) / 16000
    )


class ConditioningTests(unittest.TestCase):
    def processor(self, **kwargs):
        return MicrophoneConditioner(np.zeros((6400, 2)), **kwargs)

    def test_antiphase_channels_do_not_cancel_quiet_speech(self):
        processor = self.processor()
        for index in range(30):
            quiet = tone(0.008, 500, offset=index * BLOCK_FRAMES)
            pcm, speech, audio = processor.process(np.column_stack((quiet, -quiet)))
        result = np.frombuffer(pcm, dtype="<i2") / 32767
        self.assertTrue(speech)
        self.assertGreater(audio["gain"], 4)
        self.assertGreater(np.sqrt(np.mean(result**2)), 0.02)

    def test_silence_is_not_amplified_into_speech_and_loud_input_is_limited(self):
        processor = self.processor()
        for _ in range(30):
            pcm, speech, _ = processor.process(np.zeros((BLOCK_FRAMES, 2)))
            self.assertFalse(speech)
            self.assertEqual(max(abs(np.frombuffer(pcm, dtype="<i2"))), 0)
        for index in range(10):
            pcm, _, _ = processor.process(
                np.column_stack(
                    (tone(3, 500, offset=index * BLOCK_FRAMES), np.zeros(BLOCK_FRAMES))
                )
            )
            self.assertLessEqual(
                np.max(abs(np.frombuffer(pcm, dtype="<i2").astype(float))), 31129
            )

    def test_steady_hum_is_reduced_without_erasing_speech(self):
        noise = tone(0.004, 200, 6400)
        processor = MicrophoneConditioner(noise, max_gain=1)
        raw = MicrophoneConditioner(noise, max_gain=1, noise_reduction=False)
        cleaned, reference = [], []
        for index in range(50):
            block = tone(0.004, 200, offset=index * BLOCK_FRAMES) + tone(
                0.02, 1000, offset=index * BLOCK_FRAMES
            )
            for target, output in ((processor, cleaned), (raw, reference)):
                pcm, _, _ = target.process(block)
                output.extend(np.frombuffer(pcm, dtype="<i2").astype(float))

        def amplitude(samples, frequency):
            values = np.asarray(samples)[3200:]
            return abs(
                np.sum(
                    values
                    * np.exp(-2j * np.pi * frequency * np.arange(len(values)) / 16000)
                )
            )

        self.assertLess(amplitude(cleaned, 200), amplitude(reference, 200) * 0.8)
        self.assertGreater(amplitude(cleaned, 1000), amplitude(reference, 1000) * 0.8)


class Decoder:
    def __init__(self):
        self.flushed = 0

    def AcceptWaveform(self, pcm):
        return False

    def FinalResult(self):
        self.flushed += 1
        return json.dumps({"text": "light on"})

    def Reset(self):
        pass


class EndpointTests(unittest.TestCase):
    def setUp(self):
        self.decoder = Decoder()
        self.endpoint = UtteranceDecoder(self.decoder)
        self.pcm = bytes(BLOCK_FRAMES * 2)

    def test_finalizes_after_360ms_silence_and_never_on_speech(self):
        for _ in range(10):
            self.assertIsNone(self.endpoint.feed(self.pcm, True))
        for _ in range(17):
            self.assertIsNone(self.endpoint.feed(self.pcm, False))
        event = self.endpoint.feed(self.pcm, False)
        self.assertEqual(event["endpoint_ms"], 360)
        self.assertEqual(event["text"], "light on")
        for _ in range(50):
            self.assertIsNone(self.endpoint.feed(self.pcm, False))
        self.assertEqual(self.decoder.flushed, 1)

    def test_short_pause_and_noise_click_do_not_finalize(self):
        self.endpoint.feed(self.pcm, True)
        for _ in range(30):
            self.assertIsNone(self.endpoint.feed(self.pcm, False))
        for _ in range(10):
            self.endpoint.feed(self.pcm, True)
        for _ in range(12):
            self.assertIsNone(self.endpoint.feed(self.pcm, False))
        self.assertIsNone(self.endpoint.feed(self.pcm, True))
        self.assertEqual(self.decoder.flushed, 0)
