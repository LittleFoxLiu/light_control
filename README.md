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

The controller atomically saves successful applied profiles in data/settings.json. Turning off preserves the other fields. Restarting the program loads the stored on/off state and all settings exactly. If saved on, the controller reconnects and resumes the saved scene or music stream without toggling power; if saved off, it remains idle. Reconnection failure preserves the saved state and reports a retry message. Closing the browser leaves the live background controller and its music stream running as before. Draft browser edits are not saved as applied settings.

The power/persistence update was activated in the background controller, and the previously active music profile was restored successfully. 37 automated tests and browser interaction checks passed, including power changes while dirty drafts exist and restoration after a controller restart.

### RGB music preview

Music previews use the controller's live transmitted rhythm level and applied pattern, with fast status polling. They go dark when the light is off, disconnected, not in active music mode, or status becomes stale. Unapplied gain/pattern edits do not change the live preview. This applies to the voice preset editor's music preview as well. RGB appearance remains simulated because the lamp does not report per-LED colors. Color, motion and chunk previews remain local simulations independent of physical light state.

## Voice command demo

The website includes an optional offline English speech-to-text + rules demo using Vosk. See [voice setup, supported commands, latency and training guidance](docs/voice_input.md). Install requirements-voice.txt and run python -m scripts.setup_voice, then restart the controller and select Start microphone.

## Continuous background voice

Voice capture runs in the laptop controller and continues with the browser closed. Say a supported command directly, such as "light on", "red light", or "brightness high"; no prefix is required. Pause/Resume and Test only are in the expandable Voice test panel. Its text Test button checks a command without controlling the light. Enable Test only to try microphone recognition without changing the light. See [voice input](docs/voice_input.md) for setup and supported commands.

## Start automatically with Windows

Automatic startup is installed for this Windows user. At sign-in, Light bar starts the hidden light controller and microphone voice listener without opening the website. The launcher reuses an existing controller, so opening the desktop shortcut does not create another instance. The controller uses the saved on/off state at startup and resumes the saved scene if it was on. Voice listening and Test only continue to follow the saved preferences.

Double-click enable_startup.bat to install/update the Startup shortcut, or disable_startup.bat to remove automatic startup without stopping the current session. Re-enable after moving the project. The shortcut is named Light bar background in the current user's Windows Startup folder. The program starts after sign-in, rather than before Windows login. Use the desktop Light bar shortcut whenever you want to open the webpage. Startup failures are logged in logs/launcher.log and logs/web-server.log.

## Custom voice commands

The Voice commands tab lets you create and edit spoken keywords with complete light settings: exact hex colors, motion effects and direction/speed, chunk colors, brightness, and music settings. Choose whether a scene also turns the light on, or create power-only and brightness-only commands. Use light settings copies the website settings into the editor. All commands, including defaults, can be removed; Restore built-ins brings defaults back. Presets and removals persist across restarts and Windows sign-ins, and existing mappings migrate automatically. Saving or testing never executes the preset. See docs/voice_input.md.

Power-on now prepares the saved scene before sending TURN on. Music capture and an initial low-level rhythm packet are prepared first, avoiding a wait for audio startup while the lamp shows its previous color. The change applies to voice, website, and console power commands.

## Music EQ

The Music EQ tab provides six adjustable frequency-band weights and live input/weighted meters. Beat defaults emphasize bass and reduce vocal-range mid frequencies; Flat restores equal weighting. Change settings applies and saves only the EQ, preserving other unfinished light edits. The light's music signal uses FFT band energy, then existing sensitivity and smoothing; speaker playback is unchanged. Frequency EQ does not separate vocals from instruments. See [music EQ](docs/music_eq.md).

Music EQ is optional: enable or bypass it with Enable EQ, then Change settings. Bypass uses unweighted playback RMS and keeps all saved band weights. The EQ switch is remembered with the light profile; profiles without this setting default to bypass.
