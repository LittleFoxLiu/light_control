"""Open the website, starting one hidden persistent controller if necessary."""

import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8765"


def healthy():
    try:
        with urllib.request.urlopen(URL + "/api/health", timeout=1) as response:
            return json.load(response).get("app") == "light-bar-controller"
    except (OSError, ValueError):
        return False


def launch(*, open_browser=True):
    # Serialize simultaneous double-clicks without leaving a stale lock file.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.ReleaseMutex.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    mutex = kernel.CreateMutexW(None, False, "Local\\LightBarWebLauncher")
    if not mutex:
        raise OSError("Cannot acquire controller launcher lock.")
    acquired = False
    try:
        result = kernel.WaitForSingleObject(mutex, 20000)
        if result not in (0, 0x80):
            raise RuntimeError(
                "Another launch is still starting. Please retry shortly."
            )
        acquired = True
        if not healthy():
            python = ROOT / ".venv/Scripts/pythonw.exe"
            if not python.exists():
                raise RuntimeError("Run setup.bat in the light_control folder first.")
            logs = ROOT / "logs"
            logs.mkdir(exist_ok=True)
            with (logs / "web-server.log").open("ab") as log:
                process = subprocess.Popen(
                    [str(python), str(ROOT / "light_web.py"), "--no-browser"],
                    cwd=ROOT,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=log,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    close_fds=True,
                )
            for _ in range(60):
                if healthy():
                    break
                if process.poll() is not None:
                    raise RuntimeError(
                        "The web controller could not start. See logs/web-server.log."
                    )
                time.sleep(0.25)
            else:
                raise RuntimeError(
                    "The controller is taking too long to start. See logs/web-server.log."
                )
    finally:
        if acquired:
            kernel.ReleaseMutex(mutex)
        kernel.CloseHandle(mutex)
    if open_browser:
        webbrowser.open(URL)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--background", action="store_true", help="Start/reuse the controller without opening a browser.")
    args = parser.parse_args()
    try:
        launch(open_browser=not args.background)
    except Exception as error:
        (ROOT / "logs").mkdir(exist_ok=True)
        with (ROOT / "logs/launcher.log").open("a", encoding="utf-8") as log:
            log.write(str(error) + "\n")
        if not args.background:
            ctypes.windll.user32.MessageBoxW(None, str(error), "Light bar", 0x10)
        sys.exit(1)
