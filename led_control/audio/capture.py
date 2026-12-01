"""Windows playback loopback capture in an isolated process; no audio files."""

import asyncio
import json
import multiprocessing as mp
import os
import queue
import subprocess
import sys
import time

from .bands import BAND_COUNT

from .levels import audio_level
from .equalizer import BandAnalyzer
from .tuning import validate_fft_size
from .volume import SpeakerVolume, normalize_playback


def outputs():
    # Keep native SoundCard/COM enumeration out of the controller process too.
    # On some Windows/Python builds it corrupts the heap during cleanup.
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import json, soundcard as sc; print(json.dumps([(s.id, s.name) for s in sc.all_speakers()]))",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=10,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        check=False,
    )
    if result.returncode:
        raise RuntimeError("Audio output enumeration failed.")
    return [tuple(item) for item in json.loads(result.stdout)]


def _capture_worker(device_id, shared, ready, stop, errors, fft_size, applied_fft_size):
    try:
        import soundcard as sc

        speaker = sc.get_speaker(device_id) if device_id else sc.default_speaker()
        if speaker is None:
            raise RuntimeError("No Windows playback output is available.")
        # SoundCard calls loopback endpoints Microphone objects. The check below
        # prevents accidentally opening any physical microphone endpoint.
        source = sc.get_microphone(speaker.id, include_loopback=True)
        if not source.isloopback:
            raise RuntimeError("Selected endpoint is not playback loopback.")
        if speaker.channels < 2:
            raise RuntimeError("Select a stereo playback output for Windows loopback.")
        analyzer = BandAnalyzer(size=fft_size.value)
        with SpeakerVolume(speaker.id) as volume, source.recorder(
            samplerate=48000, channels=None, blocksize=2048
        ) as recorder:
            ready.set()
            while not stop.is_set():
                data = recorder.record(numframes=960)
                level_db, maximum_db, muted, silent = volume.read()
                data = normalize_playback(data, level_db, maximum_db, muted=muted, silent=silent)
                if analyzer.size != fft_size.value:
                    analyzer = BandAnalyzer(size=fft_size.value)
                bands = analyzer.update(data)
                with shared.get_lock():
                    shared[:] = [audio_level(data), time.monotonic(), *bands]
                applied_fft_size.value = analyzer.size
    except Exception as error:
        errors.put(str(error))
        ready.set()


class LoopbackCapture:
    def __init__(self, device_id=None):
        ctx = mp.get_context("spawn")
        self.fft_size = ctx.Value("i", 4096)
        self.applied_fft_size = ctx.Value("i", 0)
        self.shared = ctx.Array("d", [0.0] * (BAND_COUNT+2))
        self.ready, self.stopped = ctx.Event(), ctx.Event()
        self.errors = ctx.Queue()
        self.closed = False
        self.process = ctx.Process(
            target=_capture_worker,
            args=(device_id, self.shared, self.ready, self.stopped, self.errors, self.fft_size, self.applied_fft_size),
            daemon=True,
        )

    @property
    def current_fft_size(self):
        return self.applied_fft_size.value

    def set_fft_size(self, size):
        validate_fft_size(size)
        if self.fft_size.value != size:self.fft_size.value = size

    def error(self):
        try:
            return self.errors.get_nowait()
        except queue.Empty:
            return None

    async def start(self):
        self.process.start()
        deadline = asyncio.get_running_loop().time() + 12
        while not self.ready.is_set():
            if not self.process.is_alive():
                raise RuntimeError(self.error() or "Playback capture exited.")
            if asyncio.get_running_loop().time() >= deadline:
                raise TimeoutError("Playback capture did not start.")
            await asyncio.sleep(0.05)
        error = self.error()
        if error:
            raise RuntimeError(error)
        if not self.process.is_alive():
            raise RuntimeError("Playback capture exited.")

    def spectrum(self):
        error = self.error()
        if error:
            raise RuntimeError(error)
        if not self.process.is_alive():
            raise RuntimeError("Playback capture stopped.")
        with self.shared.get_lock():
            raw, timestamp, *bands = self.shared[:]
        if time.monotonic() - timestamp >= 0.3:
            return 0.0, (0.0,) * BAND_COUNT
        return raw, tuple(bands)

    def level(self):
        return self.spectrum()[0]

    async def close(self):
        if self.closed:
            return
        self.closed = True
        self.stopped.set()
        if self.process.pid:
            await asyncio.to_thread(self.process.join, 0.5)
            if self.process.is_alive():
                self.process.terminate()
                await asyncio.to_thread(self.process.join, 2)
        self.errors.close()
