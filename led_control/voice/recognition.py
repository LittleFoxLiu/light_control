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


def get_model():
    global _model
    try:
        from vosk import Model
    except ImportError as error:
        raise RuntimeError("Install requirements-voice.txt, then restart the server.") from error
    with _lock:
        if _model is None:
            if not (MODEL_PATH / "am" / "final.mdl").is_file():
                raise RuntimeError("Voice model missing. Run python -m scripts.setup_voice first.")
            _model = Model(str(MODEL_PATH))
    return _model


def validate_phrases(phrases):
    model = get_model()
    missing = sorted({word for phrase in phrases for word in phrase.split() if model.vosk_model_find_word(word) < 0})
    if missing:
        raise ValueError("Speech model does not know: " + ", ".join(missing) + ". Choose different words.")


def create_recognizer(phrases=None):
    from vosk import KaldiRecognizer
    recognizer = KaldiRecognizer(get_model(), 16000, json.dumps([*(phrases if phrases is not None else COMMANDS), "[unk]"]))
    recognizer.SetWords(True)
    return recognizer
