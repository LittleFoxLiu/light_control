"""Opt-in labelled microphone samples for voice accuracy evaluation (no light writes)."""

import argparse
import json
import uuid
import wave
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from led_control.voice.commands import evaluate_command
from led_control.voice.custom import DEFAULT_PATH, CommandStore
from led_control.voice.processing import (
    BLOCK_FRAMES,
    MicrophoneConditioner,
    UtteranceDecoder,
)
from led_control.voice.recognition import create_recognizer


def record(args):
    # This standalone diagnostic never imports/owns a light controller.
    import soundcard as sc

    microphone = sc.default_microphone()
    if microphone is None or microphone.isloopback:
        raise RuntimeError("No physical microphone is available.")
    args.folder.mkdir(parents=True, exist_ok=True)
    with microphone.recorder(
        samplerate=16000, channels=None, blocksize=320
    ) as recorder:
        print("Keep quiet: measuring room noise.", flush=True)
        calibration = recorder.record(numframes=6400)
        print(
            "Recording room noise." if args.noise else "Speak the labelled phrase now.",
            flush=True,
        )
        speech = recorder.record(numframes=int(args.seconds * 16000))
    samples = np.concatenate((calibration, speech))
    filename = (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        + "-"
        + uuid.uuid4().hex[:8]
        + ".wav"
    )
    with wave.open(str(args.folder / filename), "wb") as output:
        output.setnchannels(samples.shape[1])
        output.setsampwidth(2)
        output.setframerate(16000)
        output.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    row = {
        "file": filename,
        "text": "" if args.noise else args.label,
        "split": args.split,
        "calibration_frames": 6400,
    }
    with (args.folder / "manifest.jsonl").open("a", encoding="utf-8") as output:
        output.write(json.dumps(row) + "\n")
    print("Saved:", args.folder / filename)


def evaluate(args):
    commands = CommandStore(DEFAULT_PATH)
    rows = [
        json.loads(line)
        for line in (args.folder / "manifest.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    scores = {"original": [0, 0, 0], "conditioned": [0, 0, 0]}
    for row in rows:
        if row.get("split", "test") != args.split:
            continue
        with wave.open(str(args.folder / row["file"]), "rb") as source:
            if source.getframerate() != 16000 or source.getsampwidth() != 2:
                raise ValueError("Samples must be 16 kHz, signed 16-bit PCM.")
            samples = (
                np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")
                .astype(float)
                .reshape(-1, source.getnchannels())
                / 32767
            )
        count = row.get("calibration_frames", 6400)
        for variant, score in scores.items():
            decoder = create_recognizer(commands.phrases)
            processor = MicrophoneConditioner(samples[:count])
            endpoint = UtteranceDecoder(decoder)
            audio = np.concatenate(
                (samples[count:], np.zeros((32000, samples.shape[1])))
            )
            recognized = []
            for offset in range(0, len(audio) - BLOCK_FRAMES + 1, BLOCK_FRAMES):
                block = audio[offset : offset + BLOCK_FRAMES]
                if variant == "conditioned":
                    pcm, speech, _ = processor.process(block)
                    event = endpoint.feed(pcm, speech)
                else:
                    pcm = (np.mean(block, axis=1) * 32767).astype("<i2").tobytes()
                    event = (
                        {"text": json.loads(decoder.Result()).get("text", "")}
                        if decoder.AcceptWaveform(pcm)
                        else None
                    )
                if event and event["text"]:
                    recognized.append(event["text"])
            tail = json.loads(decoder.FinalResult()).get("text", "")
            if tail:
                recognized.append(tail)
            accepted = [
                evaluate_command(text, commands.aliases)["command"]
                for text in recognized
                if evaluate_command(text, commands.aliases)["accepted"]
            ]
            expected = (
                evaluate_command(row["text"], commands.aliases)["command"]
                if row["text"]
                else None
            )
            if row["text"] and expected is None:
                # Negative speech is expected to produce no accepted command.
                expected = None
            good = accepted == ([expected] if expected else [])
            score[0] += int(good)
            score[1] += 1
            score[2] += int(expected is None and bool(accepted))
            print(
                variant,
                row["file"],
                "PASS" if good else "FAIL",
                repr(recognized),
                flush=True,
            )
    print("Exact command outcome, including negative samples; not a latency benchmark:")
    for variant, (correct, total, false_positives) in scores.items():
        print(
            f"{variant}: {correct}/{total} correct; {false_positives} negative clips triggered commands"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path("data/voice-samples"))
    sub = parser.add_subparsers(dest="action", required=True)
    capture = sub.add_parser("record")
    label = capture.add_mutually_exclusive_group(required=True)
    label.add_argument(
        "--label",
        help="Exact spoken transcript, including unsupported/negative sentences.",
    )
    label.add_argument(
        "--noise", action="store_true", help="Record room noise without speaking."
    )
    capture.add_argument("--seconds", type=float, default=3)
    capture.add_argument("--split", choices=["train", "test"], default="test")
    check = sub.add_parser("evaluate")
    check.add_argument("--split", choices=["train", "test"], default="test")
    args = parser.parse_args()
    if args.action == "record":
        if not 1 <= args.seconds <= 30:
            parser.error("Use 1–30 seconds per clip.")
        record(args)
    else:
        evaluate(args)


if __name__ == "__main__":
    main()
