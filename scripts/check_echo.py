"""Check speaker-reference AEC in RAM, without recognition or light commands."""

import argparse
import math
import subprocess
import sys
import time

import numpy as np

from led_control.voice.echo import SpeakerEchoRemoval
from led_control.voice.processing import BLOCK_FRAMES, SAMPLE_RATE


def play_signal(seconds):
    import soundcard as sc

    time.sleep(1)
    # Low-level speech-band noise, with no command words or file recordings.
    rng = np.random.default_rng(482)
    noise = rng.normal(size=int(seconds * SAMPLE_RATE))
    frequencies = np.fft.rfftfreq(len(noise), 1 / SAMPLE_RATE)
    spectrum = np.fft.rfft(noise)
    spectrum[(frequencies < 200) | (frequencies > 4000)] = 0
    signal = np.fft.irfft(spectrum, n=len(noise))
    signal *= 0.025 / max(float(np.std(signal)), 1e-6)
    signal = np.clip(signal, -0.1, 0.1)
    sc.default_speaker().play(signal.astype("float32"), samplerate=SAMPLE_RATE)


def check(seconds, play_test):
    import soundcard as sc

    echo = SpeakerEchoRemoval()
    echo.start()
    player = None
    raw, cleaned, refs, statuses, processing = [], [], [], [], []
    reference_blocks = []
    microphone = sc.default_microphone()
    if microphone is None or microphone.isloopback:
        raise RuntimeError("No physical microphone.")
    try:
        with microphone.recorder(
            samplerate=SAMPLE_RATE, channels=None, blocksize=BLOCK_FRAMES
        ) as recorder:
            if play_test:
                player = subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "scripts.check_echo",
                        "--play-signal",
                        str(seconds - 1),
                    ],
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            print("Microphone:", microphone.name, flush=True)
            print("Checking in memory; no recordings or light commands.", flush=True)
            end_time = None
            started = time.monotonic()
            while time.monotonic() - started < seconds:
                block = recorder.record(numframes=BLOCK_FRAMES)
                now = time.monotonic()
                end_time = (
                    now if end_time is None else end_time + BLOCK_FRAMES / SAMPLE_RATE
                )
                if abs(now - end_time) > 0.2:
                    end_time = now
                    if echo.canceller:
                        echo.canceller.reset()
                begin = time.perf_counter()
                result, info = echo.process(block, end_time)
                processing.append((time.perf_counter() - begin) * 1000)
                statuses.append(info["echo_status"])
                if info["echo_status"] == "processing":
                    raw.append(block[:, 0].copy())
                    cleaned.append(result[:, 0].copy())
                    refs.append(info.get("reference_rms", 0))
                    reference_blocks.append(
                        echo.reference.buffer.read(end_time - echo.shift, timeout=0)
                    )
            if raw:
                # Last half avoids startup adaptation. Human speech invalidates
                # interpreting this descriptive level difference as echo reduction.
                a = np.concatenate(raw[len(raw) // 2 :])
                b = np.concatenate(cleaned[len(cleaned) // 2 :])
                raw_rms = float(np.sqrt(np.mean(a * a)))
                clean_rms = float(np.sqrt(np.mean(b * b)))
                print("Output:", echo.reference.buffer.device)
                print(
                    f"Paired blocks: {len(raw)}/{len(statuses)}; active reference blocks: {sum(x > 0.001 for x in refs)}"
                )
                print(
                    f"Late-window microphone RMS: raw={raw_rms:.6f}, cleaned={clean_rms:.6f}"
                )
                print(
                    f"Level reduction: {20 * math.log10(max(raw_rms, 1e-10) / max(clean_rms, 1e-10)):.2f} dB"
                )
            else:
                print(
                    "No paired reference:",
                    echo.error
                    or (echo.reference.buffer.error if echo.reference else None),
                )
            if reference_blocks and all(x is not None for x in reference_blocks):
                x = np.concatenate(reference_blocks[len(reference_blocks) // 2 :])
                x = x - x.mean()
                y = np.concatenate(raw[len(raw) // 2 :])
                y = y - y.mean()
                size = 1 << (2 * len(x) - 1).bit_length()
                cross = np.fft.irfft(
                    np.fft.rfft(y, size) * np.conj(np.fft.rfft(x, size)), n=size
                )
                lags = np.arange(-3200, 3201)
                values = cross[lags % size]
                peak = int(np.argmax(abs(values)))
                correlation = float(
                    abs(values[peak])
                    / max(np.linalg.norm(x) * np.linalg.norm(y), 1e-10)
                )
                print(
                    f"Estimated microphone/reference lag: {lags[peak] / 16:.2f} ms; peak correlation: {correlation:.3f}"
                )
            print("States:", {state: statuses.count(state) for state in set(statuses)})
            print(
                f"Processing + reference wait: median={np.median(processing):.2f} ms; p95={np.percentile(processing, 95):.2f} ms"
            )
            if not raw:
                raise RuntimeError(
                    "No reference frames were processed; cancellation not verified."
                )
    finally:
        echo.close()
        if player:
            try:
                player.wait(timeout=2)
            except subprocess.TimeoutExpired:
                player.terminate()
                player.wait(timeout=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=8)
    parser.add_argument(
        "--play-test",
        action="store_true",
        help="Play a quiet generated test sound through the default output.",
    )
    parser.add_argument("--play-signal", type=float, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.play_signal is not None:
        play_signal(args.play_signal)
    else:
        if not 3 <= args.seconds <= 30:
            parser.error("Use 3–30 seconds.")
        check(args.seconds, args.play_test)


if __name__ == "__main__":
    main()
