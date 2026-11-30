"""Native microphone and Vosk decoding isolated from the main controller process."""

import asyncio
import json
import multiprocessing as mp
import os
import queue
import time


def _worker(events, stop, phrases):
    def emit(event):
        try:
            events.put_nowait(event)
        except queue.Full:
            try:
                events.get_nowait()
            except queue.Empty:
                pass
            try:
                events.put_nowait(event)
            except queue.Full:
                pass

    echo = None
    try:
        import soundcard as sc

        from .processing import BLOCK_FRAMES, MicrophoneConditioner, UtteranceDecoder
        from .recognition import create_recognizer
        from .echo import SpeakerEchoRemoval

        decoder = create_recognizer(phrases)
        endpoint = float(os.environ.get("LIGHTBAR_VOICE_SILENCE", ".35"))
        max_gain = float(os.environ.get("LIGHTBAR_VOICE_MAX_GAIN", "6"))
        if not 0.25 <= endpoint <= 1.5 or not 1 <= max_gain <= 12:
            raise ValueError(
                "Voice silence must be 0.25–1.5 seconds; maximum gain must be 1–12."
            )
        utterance = UtteranceDecoder(decoder, silence_seconds=endpoint)
        microphone = sc.default_microphone()
        if microphone is None or microphone.isloopback:
            raise RuntimeError("No physical microphone is available.")
        echo = SpeakerEchoRemoval(
            enabled=os.environ.get("LIGHTBAR_VOICE_ECHO", "0") != "0"
        )
        echo.start()
        with microphone.recorder(
            samplerate=16000, channels=None, blocksize=BLOCK_FRAMES
        ) as recorder:
            calibration = recorder.record(numframes=6400)
            calibration_end = time.monotonic()
            for offset in range(0, len(calibration), BLOCK_FRAMES):
                end = calibration_end - (len(calibration)-offset-BLOCK_FRAMES)/16000
                calibration[offset:offset+BLOCK_FRAMES], _ = echo.process(calibration[offset:offset+BLOCK_FRAMES], end)
            processor = MicrophoneConditioner(
                calibration,
                max_gain=max_gain,
                noise_reduction=os.environ.get("LIGHTBAR_VOICE_DENOISE", "1") != "0",
            )
            emit({"type": "ready", "microphone": microphone.name})
            last_partial = 0
            capture_end = calibration_end
            while not stop.is_set():
                block = recorder.record(numframes=BLOCK_FRAMES)
                started = time.monotonic()
                capture_end = (
                    started
                    if capture_end is None
                    else capture_end + BLOCK_FRAMES / 16000
                )
                if abs(started - capture_end) > 0.2:
                    capture_end = started
                    if echo.canceller:
                        echo.canceller.reset()
                block, echo_info = echo.process(block, capture_end)
                pcm, speech, levels = processor.process(block)
                levels.update(echo_info)
                event = utterance.feed(pcm, speech)
                if event:
                    if event["text"]:
                        emit(
                            {
                                **event,
                                "emitted_at": time.monotonic(),
                                "processing_ms": round(
                                    (time.monotonic() - started) * 1000, 2
                                ),
                                "audio": levels,
                            }
                        )
                elif time.monotonic() - last_partial > 0.1:
                    emit(
                        {
                            "type": "partial",
                            "text": json.loads(decoder.PartialResult()).get(
                                "partial", ""
                            ),
                            "audio": levels,
                        }
                    )
                    last_partial = time.monotonic()
    except Exception as error:
        emit({"type": "error", "error": str(error)})
    finally:
        if echo:
            echo.close()


class MicrophoneWorker:
    def __init__(self, phrases=None):
        ctx = mp.get_context("spawn")
        self.events = ctx.Queue(maxsize=32)
        self.stopped = ctx.Event()
        self.process = ctx.Process(
            target=_worker, args=(self.events, self.stopped, phrases), daemon=True
        )
        self.closed = False

    async def start(self):
        self.process.start()

    def read(self):
        try:
            return self.events.get_nowait()
        except queue.Empty:
            return None

    def alive(self):
        return self.process.is_alive()

    async def close(self):
        if self.closed:
            return
        self.closed = True
        self.stopped.set()
        if self.process.pid:
            await asyncio.to_thread(self.process.join, 0.7)
            if self.process.is_alive():
                self.process.terminate()
                await asyncio.to_thread(self.process.join, 2)
        self.events.close()
