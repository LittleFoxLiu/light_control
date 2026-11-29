# Light bar

The primary application is the local PC website. The console is an optional demo of the same reusable controller API.

## Open the website

Open the **Light bar** shortcut on the Windows Desktop, or run start_web.bat. The page is at http://127.0.0.1:8765. For a fresh installation, install Python 3.11+ and run setup.bat once.

The shortcut starts one hidden background controller and reuses it on subsequent launches. Closing the browser leaves the controller, light settings, and music sync running. stop_web.bat explicitly stops the controller without sending a power-off command. Windows sign-out/shutdown ends the session; automatic startup is not registered. The last applied profile is stored on disk and restored when you turn the light on again.

The power button acts immediately. Other website edits remain previews until **Change settings** is clicked. **Revert** restores the last applied values. Preview and Applied views visualize the draft and server settings respectively; neither is physical LED readback. The page supports color, brightness, motion effects/speed/direction, 2–7 color chunks, and laptop-output music sync. The color-zone mapping and optional rhythm modes depend on firmware.

Music uses speaker-output loopback, not a physical microphone, and saves no audio. Updates target 20 ms with attack/release smoothing. The preview uses the active transmitted music level when available, with simulated appearance/timing for effects. No individual physical-LED addressing is exposed by the recovered APK protocol.

## Structure

```
apps/
  website/
    api.py                 HTTP routes and application lifecycle
    schemas.py             HTTP input schemas
    server.py              Local server startup
  console_demo/
    main.py                Interactive demo using LightController
web/                       Website HTML, CSS, preview renderer and icons
led_control/               Reusable backend; no frontend imports
  controller.py            Single API for settings, connection and music lifecycle
  models.py                Immutable settings and frontend-independent validation
  protocol.py              AES encoding and command builders
  bluetooth.py             BLE transport and feedback
  palette.py               Acknowledged chunk/palette upload
  music.py                 Paced audio-to-Bluetooth streaming
  audio/                   Playback capture, magnitude conversion and smoothing
light_web.py               Stable website entry point used by the desktop launcher
light_control.py           Stable console-demo entry point
launch_web.py               Hidden-server reuse and browser opening
scripts/                   Development checks, extraction, shortcut/icon generation
tests/                     Unit/integration tests and capture fixtures
docs/                      Architecture and recovered protocol reference
analysis/                  Decoded traffic and extracted control inventory
references/                Original APK/report, decompiled output and upstream sources
logs/                      Background server and launcher diagnostics
```

Both frontends call **led_control.LightController**. The website does not call the console, parse console commands, or access hardware helpers directly. Settings validation, serial access to hardware, color/effect commands, chunk upload and music lifecycle are handled by the shared backend. web/ stays at its stable location so existing shortcut icon and static-asset paths continue working.

Core-only dependencies are in requirements-core.txt. requirements.txt includes those plus the website's FastAPI/Uvicorn dependencies. The reference materials are not application dependencies.

## Controller API

```python
from led_control import LightController

controller = LightController()
try:
    await controller.apply({"power": True, "color": [255, 0, 0], "mode": "color"})
    await controller.apply({"brightness": 40})
    snapshot = controller.snapshot()
finally:
    await controller.close()
```

Use apply for changes, snapshot for current session status, reconnect/ping for connection checks, audio_outputs for playback-device choices, stop_music to end the stream, and close to release resources. close does not send light power-off. Settings are immutable; update them through apply. Validation happens before hardware/music changes. For web use, edits stay in the browser until its Apply action calls this API.

## Optional console demo

Run start.bat or:

```
.venv\Scripts\python.exe -m apps.console_demo
```

Stop the website controller with stop_web.bat first; closing the browser is insufficient. The console owns its own controller instance and applies each valid command immediately. Commands include on/off, color/colors, brightness, speed, effect, direction, music, ping, reconnect, help and quit. Both light_control.py and the older python -m led_control invocation remain thin console-entry shims. The website's desktop shortcut is unchanged.

For foreground website development:

```
.venv\Scripts\python.exe -m apps.website --no-browser
```

## Checks

```
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe -m scripts.check_audio
.venv\Scripts\python.exe -m scripts.check_web_ui
.venv\Scripts\python.exe -m scripts.extract_controls
```

The browser check requires a running server plus the development-only Playwright package/Chromium, and mocks hardware writes. To check a temporary server, set LIGHTBAR_TEST_URL to its URL. Audio checks only capture output; extraction reads references and writes analysis.

After this separation, 37 tests passed, both app entry points passed their help checks, and the website passed draft/apply, preview and PC-layout checks against a new test server on a separate port. The existing background music session was not restarted. Updated Python backend code loads on the next controller start.

See docs/code_structure.md, docs/apk_findings.md, and docs/light_controls_reference.md for further details. Recreate the desktop shortcut after moving the project with scripts/create_desktop_shortcut.ps1.

## Windows Search

The shortcut installer now creates both the Desktop shortcut and a per-user Start menu Programs shortcut, with the hue-wheel icon and the same background launcher. Press the Windows key and search for Light bar. Windows may take a moment to discover a newly installed shortcut. Run scripts/create_desktop_shortcut.ps1 again after moving the project to refresh both locations.


## Instant power and remembered profiles

Turn on/off sends only the immediate power action. It does not apply any unfinished color, brightness, effect, chunk, or music edits. Change settings sends only those non-power settings. Turning on restores the controller's last applied profile, including its effect/colors, brightness, speed/direction, chunks, and music mode/gain/output when applicable.

The controller atomically saves successful applied profiles in data/settings.json. Turning off preserves the other fields. Restarting the program reloads those fields without automatically powering the light on; the next Turn on restores them. Closing the browser leaves the live background controller and its music stream running as before. Draft browser edits are not saved as applied settings.

The power/persistence update was activated in the background controller, and the previously active music profile was restored successfully. 37 automated tests and browser interaction checks passed, including power changes while dirty drafts exist and restoration after a controller restart.

### RGB music preview
The webpage's music bar now renders a moving RGB spectrum rather than holding the chosen static color. Its lit length still follows the active transmitted audio level. This is a browser visualization change; physical music colors continue to be selected by the lamp's native rhythm mode because its rhythm packets contain mode and level, not an RGB field. Static colors and motion/chunk previews are unaffected. Browser checks verify multiple simultaneous hues, color movement over time, and audio-length response.

## Voice command demo

The website includes an optional offline English speech-to-text + rules demo using Vosk. See [voice setup, supported commands, latency and training guidance](docs/voice_input.md). Install requirements-voice.txt and run python -m scripts.setup_voice, then restart the controller and select Start microphone.
