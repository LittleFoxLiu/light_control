"""Explicit dataset capture retains calibration/labels without a controller."""

import io
import json
import unittest
import wave
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from scripts.voice_samples import record


class SampleTests(unittest.TestCase):
    def test_explicit_record_writes_labelled_wav_with_noise_prefix(self):
        class Recorder:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def record(self, numframes):
                return np.full((numframes, 2), 0.01)

        microphone = SimpleNamespace(
            isloopback=False, recorder=lambda **kwargs: Recorder()
        )
        soundcard = SimpleNamespace(default_microphone=lambda: microphone)
        with (
            TemporaryDirectory() as folder,
            patch.dict("sys.modules", {"soundcard": soundcard}),
            redirect_stdout(io.StringIO()),
        ):
            args = SimpleNamespace(
                folder=Path(folder),
                noise=False,
                label="light on",
                seconds=1,
                split="test",
            )
            record(args)
            row = json.loads((Path(folder) / "manifest.jsonl").read_text())
            self.assertEqual(row["text"], "light on")
            self.assertEqual(row["calibration_frames"], 6400)
            with wave.open(str(Path(folder) / row["file"])) as sample:
                self.assertEqual(sample.getnframes(), 22400)
                self.assertEqual(sample.getnchannels(), 2)
                self.assertEqual(sample.getframerate(), 16000)
