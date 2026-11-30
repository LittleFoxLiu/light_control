# Architecture

## Dependency direction

```
PC browser (web/) -> apps.website API -> led_control.LightController
Console demo     -> apps.console_demo -> led_control.LightController
                                           |
                       settings / protocol / Bluetooth / palette / music
                                                                      |
                                                          capture + level smoothing
```

The website is the primary application. Its HTTP routes, schemas and startup live in apps/website; its static browser assets live in web. apps/console_demo is an example frontend rather than a backend dependency. Neither frontend imports the other. Only the shared controller coordinates hardware operations; the website and console do not duplicate command-building or music lifecycle logic.

## Reusable library

The public imports are LightController and LightSettings from led_control. LightSettings is immutable and validates RGB values, modes, ranges and output types. LightController.apply builds a validated replacement first, then serializes hardware operations under an async lock. Invalid input never stops music or touches Bluetooth. Backend validation applies to every caller, independent of the website's HTTP schemas.

controller.py owns session settings, connection orchestration and selection between static/motion, palette and music operations. protocol.py owns pure AES packet generation and reply identifiers. bluetooth.py owns BLE connections and notification feedback. palette.py owns the notification-driven MULT upload to the secondary channel. audio/capture.py owns a stoppable Windows loopback subprocess; audio/levels.py owns RMS magnitude mapping and smoothing; music.py streams only the latest smoothed level to the rhythm channel at a 20 ms target interval.

The library has no FastAPI, Uvicorn, Pydantic, website or console imports. led_control/__main__.py is solely a documented compatibility shim for the old console launch command; importing led_control never invokes it. Core dependencies can be installed separately through requirements-core.txt.

## Frontends and lifetime

The web API creates one controller per server process, closes resources through server lifespan cleanup, and exposes validated snapshots/settings requests. Browser-side setting drafts do not change the controller until Change settings; a separate power request acts immediately using the last applied profile. web/preview.js renders draft or last-applied state without hardware writes. Applied state is session state and protocol acknowledgements, not physical display readback.

The optional console demo parses text and calls the same apply/reconnect/ping/music/status API. It owns no Bleak client, AES code, or capture process directly. It applies valid commands immediately, and closes its controller in finally. It cannot share ownership of the physical light with a separately running website process.

launch_web.py keeps the desktop shortcut compatible and reuses the hidden server. Closing a browser has no controller lifecycle effect. Explicit server cleanup stops music and disconnects Bluetooth but does not send power-off. Changes to Python modules on disk do not reload a running server; the refactor intentionally leaves the active music session running.

## Evidence and validation

API schemas and HTTP dependencies are confined to apps/website. Recovered packet fixtures live in tests/fixtures. Shared test doubles live in tests/fakes.py so backend tests do not depend on HTTP tests. Dependency-boundary tests guard against core imports of frontends/web frameworks and website imports of the console or hardware helpers.

The 31 tests cover packet equivalence, validated immutable settings, configurable transport options, connection feedback, palette uploads, music smoothing/lifecycle, console commands, web routes, and cleanup without power-off. The browser checks verify explicit Apply/Revert, no writes during editing, preview rendering, and compact PC layouts. Reference inputs in references and generated analysis in analysis are not runtime dependencies.


Power and persistence: LightController.set_power accepts only a boolean and delegates to the existing profile application path; it cannot receive browser draft fields. The website exposes it as POST /api/power with a dedicated strict schema. The website's SettingsPatch request excludes power in the browser, preventing a stale draft from toggling it. storage.SettingsStore validates and normalizes saved profiles through LightSettings, writes with fsync plus atomic replacement, and loads with power false so application startup never turns on the lamp by itself. Only the default website controller gets a disk store; injected test controllers and the console demo do not write production state files.

Custom speech mappings: led_control/voice/custom.py validates and persists keyword/action pairs; web/voice/custom.js manages the Voice commands page. The background listener reloads recognition grammar after mapping changes.
