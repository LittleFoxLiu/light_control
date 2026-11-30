# Background voice commands

Voice input runs in the hidden laptop controller, independently of the browser. It uses the default Windows microphone and the offline Vosk English model. Closing or hiding the webpage does not stop listening. Audio is decoded in memory and is not recorded to files or sent to an external recognition service.

## Direct commands

No prefix or wake window is required. Say one complete supported phrase:

- light on / light off
- red light / green light / blue light / white light
- brightness low / brightness medium / brightness high
- music mode / color mode / motion mode / chunk mode

Unsupported phrases, compound commands and partial transcripts do not dispatch. The old "command" and "hey yo" prefixes are no longer used.

## Test without changing the light

Expand Voice test in the website. Enter "light on" and click Test to see "Recognized: light on."; this text test never executes a command. Unsupported input shows "Unknown command."

To test the microphone, enable Test only and speak a supported phrase. Heard and the result show recognition without changing the light. Uncheck Test only for normal control. Pause/Resume controls the background listener.

Normal recognized commands apply immediately. Color/brightness/mode settings are remembered for the next power-on when the light is off. Browser preview drafts remain separate. Pause listening releases the microphone and persists across launches. Test-only preference also persists. Neither checkbox is tied to browser lifetime.

The desktop Light bar shortcut starts/reopens the background controller. The per-user Startup shortcut automatically launches it silently at Windows sign-in. Signing out or shutting down ends the current session; the next sign-in starts it again. Use enable_startup.bat / disable_startup.bat to manage automatic startup. Stop the controller with stop_web.bat. Listening preferences are stored in data/voice-settings.json; the light profile remains in data/settings.json.

## Custom spoken commands

The Voice commands tab displays all commands in one alphabetical list, with no built-in/custom categories. Every row has Edit and Remove controls. Removal takes effect in both the recognizer grammar and command matching, survives restarts, and cannot fall back to a hidden built-in action. Restore defaults restores removed defaults without deleting custom presets.

Enter a spoken keyword, then customize Mode / action:

- Solid color: choose a color picker or enter an exact six-digit hex code, plus brightness.
- Motion: choose both colors, effect, speed, direction, and brightness.
- Chunks: add 2 to 7 colors and set brightness.
- Music: select rhythm pattern and sensitivity.
- Brightness only, Turn on, or Turn off: change only that setting.

The Turn on checkbox powers the lamp on together with a scene preset; leave it unchecked to preserve the current power state. Use light settings copies the website's current light settings into the preset editor. The small bar previews the preset locally. Save command stores the keyword and selected settings; editing supports changing both a keyword and its settings.

Presets and removed default keywords are saved atomically in data/voice-commands.json. Existing keyword/action mappings migrate automatically. Custom phrases use English words supported by the installed speech model; unknown words are rejected with a short error.

Saving reloads the microphone recognizer if listening is enabled, preserving Test only and the light session. A paused listener stays paused. Saving/removing/testing a command never executes it. Completed speech applies the complete saved preset in one controller operation when Test only is off.

## Console recognition test

Double-click test_voice.bat in the project folder. It prints a timestamped report every second:

```text
[14:20:01] Nothing detected.
[14:20:02] No confirmed command. Hearing: "light"
[14:20:03] Command detected: light on
[14:20:04] No command detected. Heard: "unrelated speech"
```

Only completed speech can count as a detected command. Each report covers newly completed phrases since the last report; a command is not repeated on later idle reports. Partial speech is labelled unconfirmed. Press Ctrl+C to stop and release the microphone.

For a different interval, use `test_voice.bat --interval 1.5`. For a timed run, use `.venv\Scripts\python.exe -m scripts.test_voice_console --interval 1 --duration 15`.

The console test uses its own microphone recognizer and never calls the light controller. An already-running background listener continues its normal behavior; enable Test only on the website if you also want that listener to avoid controlling the light while you speak.

## Architecture

led_control/voice/microphone.py owns a native SoundCard capture + Vosk subprocess. It captures physical microphone channels at 16 kHz in 20 ms blocks and selects the channel with the strongest signal relative to its startup noise estimate. The selected channel is conditioned and decoded locally. Only recognition/status events cross a bounded process queue; no audio is forwarded to the browser. Native audio/decoder work does not block the Bluetooth/HTTP event loop.

background.py owns the continuous listener, direct command matcher and dispatch through the shared LightController. Commands arriving while a voice action is busy are ignored rather than building a delayed action queue. The microphone continues listening while command dispatch waits. commands.py evaluates complete supported phrases. Browser voice.js only polls status/configures the listener and runs the safe text test. The old browser PCM streaming endpoint and AudioWorklet were removed.

The recognizer grammar contains supported command phrases and [unk]. Complete transcripts are checked against the command dictionary before dispatch. Native model/microphone startup was verified on this laptop; live speech accuracy still depends on the speaker, microphone and noise.

## Installation and additional training

Install requirements-voice.txt and run python -m scripts.setup_voice once if dependencies/model are missing. The current laptop already has them installed. Model directory: data/models/vosk-model-small-en-us-0.15. LIGHTBAR_VOICE_MODEL can select another compatible English model before controller startup.

Add supported command phrases in led_control/voice/commands.py and restart the controller; recognizer grammar and the website phrase list are generated automatically. This does not require acoustic retraining. Existing vocabulary words are needed; a phrase list does not teach new pronunciations.

For accent/noise adaptation, first evaluate command accuracy and false activations using held-out recordings. Improve microphone placement, background noise and distinct phrase wording before training. For actual acoustic adaptation, collect labelled audio/transcripts, split evaluation data, prepare the Kaldi data files and use a compatible Vosk/Kaldi adaptation recipe. The inference model alone is not a complete training package. Export a compatible model, set LIGHTBAR_VOICE_MODEL, restart, then compare accuracy/false activations and response time against the original. The programme does not collect a training dataset automatically.

Official references: https://alphacephei.com/vosk/adaptation and https://alphacephei.com/vosk/lm . The direct path is offline speech recognition -> exact command dictionary -> controller; no generative/reasoning model is involved.

## Developer checks

- python -m unittest discover -s tests -v: includes direct commands, unrelated/compound speech rejection, partial rejection, dry-run behavior and browser-independent lifetime.
- python -m scripts.check_voice_listener: briefly checks real native microphone/model startup without dispatching commands.
- python -m scripts.check_voice_ui: mocks voice state and verifies the safe text test and lack of pause requests on browser close.
- python -m apps.website --port 8766 --no-browser --no-voice: isolated web server without native listening, for UI tests.

48 automated tests passed. Native microphone/model startup and the live background listener were verified; the safe command tests return command / unsupported with executed=false. No fabricated recognized speech was dispatched to the light during verification.


## Latency and microphone improvements (2026-11-29)

The previous capture requested a 3,200-frame device buffer (200 ms), decoded 50 ms blocks, relied on the model's 0.5 / 0.75 / 1.0 second trailing-silence rules, and consumed only one queued event every 40 ms. The browser checked status every 600 ms. These are identifiable sources of latency; they are not a measured breakdown of every live command.

The capture now requests 320-frame buffers (20 ms). A local speech/silence endpoint flushes the completed decoder result after 350 ms of silence (360 ms at the 20 ms block boundary), with at least 80 ms of detected speech. Vosk's own endpoint remains a fallback. Partial transcripts never execute commands. Event queues drain immediately with 10 ms idle polling, enqueueing does not wait 200 ms on a full queue, and visible status refreshes every 250 ms. The conditioner adds 20 ms of lookahead. Device/Windows buffering may exceed the requested buffer size.

Natural pauses longer than the selected silence timeout split utterances. If words are cut off or a long custom phrase is split, increase LIGHTBAR_VOICE_SILENCE to 0.5–0.7 before launching. Very noisy or quiet audio can prevent the energy endpoint from helping; Vosk can still complete the phrase. A phrase spoken before a long pause may execute before later corrective words. Use Test only while evaluating phrasing.

Bluetooth is separate: a disconnected lamp must connect/discover services, and connection retries can take many seconds. Keep the lamp connected for the fastest physical response. Each normal controller packet can wait up to 600 ms for a notification after the write; that wait usually affects completion feedback and the next packet, rather than the first physical reaction. Profiles with multiple packets (power-on restoration/chunks) can take longer. Hardware acknowledgments were retained. Recognition/model startup is a one-time cost each time listening starts, not a cost on every command.

GET /api/voice now includes audio input_rms, noise_rms, gain, and channel, plus timing endpoint_ms, processing_ms (final block only), queue_ms and controller_ms. These diagnostics stay out of the compact interface. endpoint_ms is observed energy silence including the endpoint block, not an externally measured word boundary. The other metrics exclude speech duration and device capture buffering; they are not a complete mouth-to-light benchmark. Timings reset with new final utterances.

### App microphone conditioning

At listener startup/resume, the first 400 ms establish an in-memory room-noise estimate. Wait for Listening before speaking and keep quiet during startup. No audio is saved. The conditioner:

- Selects a strong channel relative to the calibration noise instead of averaging channels, avoiding cancellation and dilution by silent channels.
- Uses an 80 Hz high-pass filter to reduce DC/rumble.
- Applies mild spectral suppression to estimated stationary noise, limited to 6 dB attenuation so quiet consonants are not hard-gated away. Noise estimates update slowly during likely non-speech.
- Applies adaptive speech gain up to 6x (about +15.6 dB), with a peak limiter. Noise is not used to drive the gain upward.

This affects recognition audio only, not Windows microphone volume or other applications. Amplification cannot restore missing detail, repair an already clipped microphone, or improve the original acoustic signal-to-noise ratio by itself. Noise suppression helps steady fan/hum more than competing voices or music; it is not echo cancellation. Speak close to the microphone, avoid loudspeaker spill, and use distinct multiword phrases. Restart/resume in quiet if the initial noise sample included speech. No improvement in live command accuracy is claimed without labelled evaluation.

Optional environment variables (set before starting the controller):

```powershell
$env:LIGHTBAR_VOICE_MAX_GAIN = '6'  # 1 disables boost; supported range 1–12
$env:LIGHTBAR_VOICE_DENOISE = '1'   # 0 disables spectral suppression for comparison
$env:LIGHTBAR_VOICE_SILENCE = '0.35' # supported range 0.25–1.5 seconds
```

### Capture your environment and evaluate before training

The normal listener never saves audio. The new opt-in tool saves labelled 16 kHz WAVs and manifest.jsonl under data/voice-samples only when you explicitly run record. It never sends commands to the lamp. Pause the normal listener (or enable Test only) before speaking samples, since the existing listener otherwise continues to control the lamp.

```powershell
.venv\Scripts\python.exe -m scripts.voice_samples record --label "light on" --seconds 3
.venv\Scripts\python.exe -m scripts.voice_samples record --label "do not light on" --seconds 3
.venv\Scripts\python.exe -m scripts.voice_samples record --noise --seconds 5
.venv\Scripts\python.exe -m scripts.voice_samples evaluate
```

Keep quiet for the initial room measurement, then speak when prompted. Record each command 10–20 times as an initial evaluation set, at real distances and voice volumes, with quiet/fan/music conditions. Include unsupported sentences, negations, silence and room noise to check false activations. Listen back to confirm labels and delete/re-record mistakes. Keep other people's speech out of recordings unless they agree. Samples remain local and can be deleted when no longer needed.

Evaluation replays each test clip through the original unconditioned/default-endpoint path and the new conditioned/short-endpoint path, reporting exact command outcomes and false activations. This compares the complete pipelines, not just the acoustic model. It uses current saved commands and default processing settings, so keep the command list fixed between runs. It is an offline accuracy comparison, not a real-time latency benchmark. Prefix samples with --folder PATH (before record/evaluate) to use separate rooms/datasets. Use record --split train for a separate training collection; evaluation defaults to the test split. A separate set of speakers/sessions for held-out testing gives a better measure than evaluating training recordings.

If the new pipeline worsens held-out results, compare with denoising disabled or gain capped at 1 in live testing. If a weak/noisy device remains the problem, improve placement or use a headset before training. For persistent accent/environment errors, adapt the acoustic model using correctly transcribed training data, including representative background conditions; keep evaluation recordings separate. Vosk's official guidance describes adaptation with roughly one hour of labelled data as a starting point, not a guaranteed requirement or accuracy promise. Training needs compatible Kaldi recipes/assets; it is not performed automatically by recording WAVs or editing the phrase list. See [Vosk adaptation](https://alphacephei.com/vosk/adaptation).


Validation of these changes: deterministic tests cover quiet antiphase-channel speech, gain/limiting, steady-hum suppression, 360 ms silence flushing, short-pause handling, immediate draining of queued partials, and labelled WAV creation. Native microphone startup/capture passed without recording audio or dispatching commands. The original/new replayer passed a synthetic-noise smoke check, which does not establish live speech accuracy. Voice, preset and main-site browser checks passed at common laptop sizes. Conditioning alone measured about 0.69 ms median / 0.76 ms p95 per 20 ms block in a local synthetic benchmark; these are CPU timings, not mouth-to-light latency. Restart the controller and reload the page to load the changes; an already-running listener keeps its previously imported code until restart.


## Experimental speaker-output cancellation

An opt-in speaker-reference echo canceller can run before microphone conditioning. It is disabled by default because live reduction on this laptop was modest/inconsistent. See [feasibility results, enabling, diagnostics and limitations](speaker_echo.md). It does not require retraining Vosk.
