# Voice input demo

The website has an opt-in **Start microphone** button. Use current Chrome or Edge at http://127.0.0.1:8765, allow microphone access, say a supported English phrase, then pause. Stop microphone releases the microphone and decoder session. Hiding/leaving the page also stops capture. No recordings are saved or sent to an external service.

## Installation

From the project folder:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-voice.txt
.venv\Scripts\python.exe -m scripts.setup_voice
```

Restart the local controller using stop_web.bat and start_web.bat, then reload the browser. Restarting interrupts any current music session. Model files live in data/models, outside source control. LIGHTBAR_VOICE_MODEL can select another compatible English model directory before server startup. The optional dependencies let the normal app run without voice setup; Start microphone reports missing setup.

## Commands

- light on / light off
- red light / green light / blue light / white light
- brightness low / brightness medium / brightness high (20 / 50 / 100 percent)
- music mode / color mode

Each final transcript must exactly match one phrase after case/whitespace normalization. Unknown and compound transcripts do nothing. Recognition errors can still turn other speech into supported words; this is an explicitly enabled demo, not speaker authentication. The grammar includes [unk] to allow unknown speech. Partial transcripts only update the display. Color/brightness/mode use the last applied profile and apply immediately when on, or save for next power-on when off. Pending manual preview edits are preserved.

## Model choice and latency

Use **vosk-model-small-en-us-0.15** (40 MB download, Apache 2.0). Vosk provides offline streaming and configurable vocabulary; the small model is intended for lightweight usage. See the [official model list](https://alphacephei.com/vosk/models) and [streaming API overview](https://alphacephei.com/vosk/).

Here “System 1” means a direct path: local speech model -> exact dictionary match -> shared controller. No generative/reasoning model or network round-trip runs during recognition. This does not use an OpenAI model named System 1.

Browser audio is mono 16 kHz PCM in 50 ms blocks via AudioWorklet/WebSocket. The model is loaded on first use and retained for later sessions; each session has its own decoder. Decoding runs off the HTTP event loop. Only one voice session may listen at a time. Same-origin WebSocket checks protect the local command route.

The timing display measures decoding of the final audio block and rule/controller dispatch. It excludes microphone buffering, earlier decoding, speech duration and end-of-speech silence. It is not mouth-to-light latency. Vosk endpointing waits for a pause, and controller acknowledgments or a fresh Bluetooth connection add delay. Connect the light first for consistent response. No instant-response claim or physical latency benchmark has been established. Commands arriving during a hardware operation can queue behind it; say one command at a time.

## Adding phrases and training

**No additional training is needed to start.** The acoustic model is pretrained. Edit COMMANDS in led_control/voice/commands.py to add exact phrases mapped to existing supported controller settings, then restart the server. The UI phrase list and recognition grammar both come from that dictionary. Use words already present in the model's dictionary; adding a phrase cannot teach it new pronunciations or out-of-vocabulary words.

Before training, collect a small evaluation set: every command spoken several times by intended speakers, plus silence, music and unrelated/negative sentences. Check command accuracy, false activations and end-of-speech-to-action latency with held-out recordings. Improve microphone position, background noise and distinct phrase wording first. The app does not collect this dataset automatically.

If recognition remains poor for the intended accent or environment:

1. Collect consented recordings with exact transcripts from the target microphones and conditions; split speakers/sessions into training and held-out validation/test sets.
2. Follow Vosk/Kaldi acoustic adaptation: prepare Kaldi data files (wav.scp, text, utt2spk, spk2utt), then use the upstream adaptation recipe compatible with the base model. Vosk mentions roughly one hour of data for adaptation, but this is a starting point, not an accuracy guarantee. Model training assets/recipes must be available; downloading an inference model alone is not a complete training setup.
3. Export the adapted model into a Vosk-compatible directory, set LIGHTBAR_VOICE_MODEL, restart, and evaluate held-out command accuracy, false activations, memory and response time against the original.
4. For genuinely new vocabulary, update the pronunciation dictionary and decoding graph using the model-specific Kaldi graph workflow. Runtime phrase lists alone do not add new words.

See [official adaptation guidance](https://alphacephei.com/vosk/adaptation) and [dictionary/graph adaptation](https://alphacephei.com/vosk/lm). Training from scratch is usually unnecessary. Fine-tuning is a separate offline workflow, not a button provided by this demo.

## Code

- led_control/voice/: command rules and model/decoder construction
- apps/website/voice.py: streaming transport and controller dispatch
- web/voice/: microphone capture, PCM worklet and status UI
- scripts/setup_voice.py: one-time official model download
- tests/test_voice.py: exact matching, partial/final dispatch, origin and malformed audio checks
