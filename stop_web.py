"""Stop the local controller without sending a light power-off command."""

import urllib.request
import urllib.error

request = urllib.request.Request(
    "http://127.0.0.1:8765/api/stop",
    data=b"{}",
    headers={"Content-Type": "application/json", "X-Light-Control": "1"},
    method="POST",
)
try:
    with urllib.request.urlopen(request, timeout=10):
        print("Controller stopping. The light will not be turned off.")
except urllib.error.URLError:
    print("Controller is not running, or could not be reached.")
