"""Lazy, process-cached Vosk model; one streaming decoder per microphone session."""

import json
import os
from pathlib import Path
from threading import Lock

from .commands import COMMANDS

MODEL_PATH = Path(
    os.environ.get(
        "LIGHTBAR_VOICE_MODEL",
        str(
            Path(__file__).resolve().parents[2]
            / "data"
            / "models"
            / "vosk-model-small-en-us-0.15"
        ),
    )
)
_model = None
_lock = Lock()


def create_recognizer():
    global _model
    try:
        from vosk import KaldiRecognizer, Model
    except ImportError as error:
        raise RuntimeError(
            "Install requirements-voice.txt, then restart the server."
        ) from error
    with _lock:
        if _model is None:
            if not (MODEL_PATH / "am" / "final.mdl").is_file():
                raise RuntimeError(
                    "Voice model missing. Run python -m scripts.setup_voice first."
                )
            _model = Model(str(MODEL_PATH))
    # [unk] gives unrelated speech an alternative to the supported commands.
    recognizer = KaldiRecognizer(_model, 16000, json.dumps([*COMMANDS, "[unk]"]))
    recognizer.SetWords(True)
    return recognizer
