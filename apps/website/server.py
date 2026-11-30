"""Start the local light-control website."""

import argparse
from multiprocessing import freeze_support
import threading
import sys
from pathlib import Path
import time
import urllib.request
import webbrowser
import uvicorn
from .api import create_app


def open_when_ready(url):
    for _ in range(40):
        try:
            with urllib.request.urlopen(url + "/api/state", timeout=1):
                pass
            webbrowser.open(url)
            return
        except OSError:
            time.sleep(0.25)


def main():
    if sys.stdout is None or sys.stderr is None:
        folder = Path(__file__).resolve().parents[2] / "logs"
        folder.mkdir(exist_ok=True)
        stream = (folder / "web-server.log").open("a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or stream
        sys.stderr = sys.stderr or stream
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--no-voice",
        action="store_true",
        help="Disable native voice capture in this server (development/tests)",
    )
    args = parser.parse_args()
    if not args.no_browser:
        threading.Thread(
            target=open_when_ready, args=(f"http://127.0.0.1:{args.port}",), daemon=True
        ).start()
    app = create_app(background_voice=not args.no_voice)
    server = uvicorn.Server(
        uvicorn.Config(
            app, host="127.0.0.1", port=args.port, access_log=False, use_colors=False
        )
    )

    def request_stop():
        server.should_exit = True

    app.state.stop_callback = request_stop
    server.run()


if __name__ == "__main__":
    freeze_support()
    main()
