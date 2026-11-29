"""Download the official English Vosk model once; recognition then works offline."""

from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

NAME = "vosk-model-small-en-us-0.15"
URL = f"https://alphacephei.com/vosk/models/{NAME}.zip"


def main():
    root = Path(__file__).resolve().parents[1] / "data" / "models"
    if (root / NAME / "am" / "final.mdl").is_file():
        print(f"Model already installed: {root / NAME}")
        return
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as temporary:
        archive = Path(temporary) / "model.zip"
        print(f"Downloading {URL}")
        with urlopen(URL, timeout=30) as response, archive.open("wb") as output:
            copyfileobj(response, output)
        with ZipFile(archive) as model:
            for entry in model.infolist():
                target = (root / entry.filename).resolve()
                if not target.is_relative_to(
                    root.resolve()
                ) or not entry.filename.startswith(NAME + "/"):
                    raise ValueError("Unexpected model archive path")
            model.extractall(root)
    print(f"Installed: {root / NAME}")


if __name__ == "__main__":
    main()
