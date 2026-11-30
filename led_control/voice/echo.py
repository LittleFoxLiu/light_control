"""Playback-reference echo cancellation before microphone gain/noise conditioning.

SoundCard's public capture API lacks hardware timestamps. The reference ring
uses a sample-count clock anchored to the first read, so this remains a
best-effort AEC path, with explicit passthrough on stale/missing reference.
"""

import ctypes
import logging
import math
import os
import sys
import threading
import time

import numpy as np

from .processing import BLOCK_FRAMES, SAMPLE_RATE

logger = logging.getLogger(__name__)


class ReferenceBuffer:
    def __init__(self, seconds=2):
        self.samples = np.zeros(int(seconds * SAMPLE_RATE))
        self.total = 0
        self.end_time = None
        self.updated_at = 0
        self.device = None
        self.error = None
        self.condition = threading.Condition()

    def clear(self, error=None):
        with self.condition:
            self.total = 0
            self.end_time = None
            self.error = error
            self.condition.notify_all()

    def append(self, block, end_time, device):
        mono = np.mean(block, axis=1) if block.ndim == 2 else block
        with self.condition:
            if (
                self.end_time is not None
                and abs(end_time - self.end_time - len(mono) / SAMPLE_RATE) > 0.05
            ):
                self.total = 0
            indices = (np.arange(len(mono)) + self.total) % len(self.samples)
            self.samples[indices] = mono
            self.total += len(mono)
            self.end_time = end_time
            self.updated_at = time.monotonic()
            self.device, self.error = device, None
            self.condition.notify_all()

    def read(self, end_time, *, timeout=0.025):
        deadline = time.monotonic() + timeout
        with self.condition:
            while (
                self.end_time is not None
                and end_time > self.end_time
                and time.monotonic() < deadline
            ):
                self.condition.wait(max(0, deadline - time.monotonic()))
            if self.end_time is None or time.monotonic() - self.updated_at > 0.2:
                return None
            end = self.total + round((end_time - self.end_time) * SAMPLE_RATE)
            start = end - BLOCK_FRAMES
            if end > self.total or start < max(0, self.total - len(self.samples)):
                return None
            return self.samples[np.arange(start, end) % len(self.samples)].copy()


class PlaybackReference:
    def __init__(self):
        self.buffer = ReferenceBuffer()
        self.stopped = threading.Event()
        self.thread = threading.Thread(
            target=self._capture, name="voice-playback-reference", daemon=True
        )

    def start(self):
        self.thread.start()

    def close(self):
        self.stopped.set()
        self.thread.join(timeout=0.4)
        self.buffer.clear("Reference stopped.")

    def _capture(self):
        # Each Windows COM capture thread must initialize its own apartment.
        initialized = False
        try:
            if sys.platform == "win32":
                status = ctypes.windll.ole32.CoInitializeEx(None, 0)
                if status not in (0, 1):
                    raise RuntimeError("Playback capture COM initialization failed.")
                initialized = True
            import soundcard as sc

            while not self.stopped.is_set():
                try:
                    speaker = sc.default_speaker()
                    if speaker is None:
                        raise RuntimeError("No default playback output.")
                    source = sc.get_microphone(speaker.id, include_loopback=True)
                    if not source.isloopback:
                        raise RuntimeError(
                            "Playback reference is not a loopback endpoint."
                        )
                    self.buffer.clear()
                    with source.recorder(
                        samplerate=SAMPLE_RATE, channels=None, blocksize=BLOCK_FRAMES
                    ) as recorder:
                        end_time = None
                        checked = time.monotonic()
                        while not self.stopped.is_set():
                            block = recorder.record(numframes=BLOCK_FRAMES)
                            now = time.monotonic()
                            end_time = (
                                now
                                if end_time is None
                                else end_time + len(block) / SAMPLE_RATE
                            )
                            # Don't quietly reuse a broken clock following a long stall.
                            if abs(now - end_time) > 0.2:
                                self.buffer.clear("Playback timing discontinuity.")
                                end_time = now
                            self.buffer.append(block, end_time, speaker.name)
                            if now - checked > 2:
                                checked = now
                                current = sc.default_speaker()
                                if current is None or current.id != speaker.id:
                                    break
                except Exception as error:
                    logger.debug("Playback reference unavailable", exc_info=True)
                    self.buffer.clear(str(error))
                    self.stopped.wait(1)
        except Exception as error:
            logger.debug("Playback capture failed", exc_info=True)
            self.buffer.clear(str(error))
        finally:
            if initialized:
                ctypes.windll.ole32.CoUninitialize()


class EchoCanceller:
    def __init__(self, *, factory=None):
        if factory is None:
            from pyaec import Aec

            factory = Aec
        self.factory = factory
        self.filters = []

    def reset(self):
        self.filters = []

    def process(self, microphone, reference):
        microphone = np.asarray(microphone, dtype=float)
        reference = np.asarray(reference, dtype=float)
        if microphone.ndim == 1:
            microphone = microphone[:, None]
        if (
            microphone.ndim != 2
            or len(microphone) != BLOCK_FRAMES
            or reference.shape != (BLOCK_FRAMES,)
        ):
            raise ValueError(
                "Echo cancellation needs paired 20 ms microphone/reference blocks."
            )
        if not np.isfinite(microphone).all() or not np.isfinite(reference).all():
            raise ValueError("Invalid echo cancellation audio.")
        if len(self.filters) != microphone.shape[1]:
            self.filters = [
                self.factory(BLOCK_FRAMES, 4096, SAMPLE_RATE, False)
                for _ in range(microphone.shape[1])
            ]
        far = (np.clip(reference, -1, 1) * 32767).astype("<i2").tolist()
        output = np.empty_like(microphone)
        for channel, adaptive_filter in enumerate(self.filters):
            near = (
                (np.clip(microphone[:, channel], -1, 1) * 32767).astype("<i2").tolist()
            )
            output[:, channel] = (
                np.asarray(adaptive_filter.cancel_echo(near, far)) / 32767
            )
        return output


class SpeakerEchoRemoval:
    """Optional native AEC with microphone passthrough if reference is unavailable."""

    def __init__(self, *, enabled=True):
        self.enabled = enabled
        self.reference = None
        self.canceller = None
        self.error = None
        self.was_paired = False
        self.shift = float(os.environ.get("LIGHTBAR_VOICE_ECHO_SHIFT_MS", "0")) / 1000
        if not math.isfinite(self.shift) or not -0.1 <= self.shift <= 0.2:
            raise ValueError("Echo reference shift must be -100 to 200 ms.")

    def start(self):
        if not self.enabled:
            return
        try:
            self.canceller = EchoCanceller()
            self.reference = PlaybackReference()
            self.reference.start()
        except Exception as error:
            logger.debug("Echo cancellation unavailable", exc_info=True)
            self.error = str(error)

    def close(self):
        if self.reference:
            self.reference.close()

    def process(self, block, end_time):
        if not self.enabled:
            return block, {"echo_status": "disabled"}
        if self.error or self.reference is None or self.canceller is None:
            return block, {"echo_status": "unavailable", "echo_error": self.error}
        reference = self.reference.buffer.read(end_time - self.shift)
        if reference is None:
            if self.was_paired:
                self.canceller.reset()
            self.was_paired = False
            return block, {
                "echo_status": "waiting",
                "echo_error": self.reference.buffer.error,
            }
        try:
            output = self.canceller.process(block, reference)
            self.was_paired = True
            return output, {
                "echo_status": "processing",
                "echo_output": self.reference.buffer.device,
                "reference_rms": round(float(np.sqrt(np.mean(reference**2))), 6),
            }
        except Exception as error:
            logger.debug("Echo cancellation unavailable", exc_info=True)
            self.error = str(error)
            return block, {"echo_status": "unavailable", "echo_error": self.error}
