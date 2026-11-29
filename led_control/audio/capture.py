"""Windows playback loopback capture in an isolated process; no audio files."""

import asyncio
import multiprocessing as mp
import queue
import time
from .levels import audio_level


def outputs():
    import soundcard as sc

    return [(speaker.id, speaker.name) for speaker in sc.all_speakers()]


def _capture_worker(device_id, shared, ready, stop, errors):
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
        with source.recorder(
            samplerate=48000, channels=None, blocksize=2048
        ) as recorder:
            ready.set()
            while not stop.is_set():
                data = recorder.record(numframes=960)
                with shared.get_lock():
                    shared[0], shared[1] = audio_level(data), time.monotonic()
    except Exception as error:
        errors.put(str(error))
        ready.set()


class LoopbackCapture:
    def __init__(self, device_id=None):
        ctx = mp.get_context("spawn")
        self.shared = ctx.Array("d", [0, 0])
        self.ready, self.stopped = ctx.Event(), ctx.Event()
        self.errors = ctx.Queue()
        self.closed = False
        self.process = ctx.Process(
            target=_capture_worker,
            args=(device_id, self.shared, self.ready, self.stopped, self.errors),
            daemon=True,
        )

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

    def level(self):
        error = self.error()
        if error:
            raise RuntimeError(error)
        if not self.process.is_alive():
            raise RuntimeError("Playback capture stopped.")
        with self.shared.get_lock():
            value, timestamp = self.shared[:]
        # Never repeat an old loud level if playback pauses or capture stalls.
        return value if time.monotonic() - timestamp < 0.3 else 0.0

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
