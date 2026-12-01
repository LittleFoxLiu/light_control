# Project instructions

## Interface style (user preference)

Keep the PC website concise and focused on controlling the light.

- Use short functional labels and brief status messages.
- Do not add slogans, repeated explanations, long instructions, or implementation details to the interface.
- Keep test/demo panels compact. Show only the controls, current result, and essential feedback; place supported-command lists or advanced details behind collapsed sections.
- Keep technical explanations out of the interface. Do not recreate explanatory documents or console/debug apps unless requested; this project is the background website application. Tooltips may provide optional context.
- Keep all tabs visually consistent with the shared two-panel layout, cream/sage colors, typography, form controls, and button styles. Show all voice commands in one alphabetical list without built-in/custom groups or labels; all commands, including built-ins, can be removed. Custom voice commands store user-selected light settings, including exact colors, motion and chunks.
- Preserve the compact PC layout. Check common laptop viewports, including browser content heights of 600px and 576px, when adding controls so the main interface does not require scrolling or clip controls. Verify controls do not overlap inside panels and the last slider can actually be clicked; checking document overflow alone is insufficient.
- Simplifying text must preserve accessible labels, keyboard operation, errors, and existing behavior.

This preference applies to all future UI changes, including new features and test panels. Serve HTML without caching and reference CSS/JavaScript with content-versioned URLs, so updates cannot pair new markup with stale scripts or styles.

## Light preview

The website simulates non-music selected settings locally, independently of physical power, Bluetooth and server response time. Music previews (including the voice preset editor) follow the active controller's transmitted music level, applied rhythm pattern, power and connection/running state. Stop showing activity if the live data becomes stale; do not substitute a fake beat. RGB appearance is still a simulation, not LED readback. Editing any preview must never send light-control commands; retain the explicit Change settings action and immediate power button.

## Gradient

Gradient (saved motion effect 7) means a stationary spatial blend between the two selected colors. Upload seven interpolated colors with the acknowledged static MULT palette path; never send native SGLS effect 7 for this option, because the APK depicts it as rotating color blocks. Match the preview to the seven uploaded zones, reverse their order when requested, and hide speed for this stationary effect. Preserve saved chunks and other profile settings.

## Music EQ

Music EQ adjusts the light signal only, using seven conventional FFT frequency bands (20-60, 60-250, 250-500, 500-2000, 2000-4000, 4000-6000, 6000-20000 Hz). Default weights emphasize bass and reduce midrange; do not describe frequency weighting as true vocal/instrument separation. EQ edits preview locally and apply only through Change settings, preserving pending edits on other tabs. Music leveling suppresses small fluctuations with anchored per-band dead zones and adaptive filtering: stronger in vocal-range mids/presence, lighter for bass/percussion. Keep this adaptive band filtering, with dead zones of 0.5/0.75/2/3/2.5/2.5/0.75 level units across the seven bands. By default apply a final hard integer cap of +6 rising and -4 falling per transmitted command, including silence, rounding and Bluetooth stalls. Retain 300/200 units per second for faster frames and limit the elapsed interval used by the cap to 20ms. Do not let delayed frames catch up in a bigger jump. Explicit EQ/gain changes must update the accepted band targets even inside a dead zone. Keep graph contributions consistent with the capped output. Frequency bands are not source separation. Band names, edges and defaults live in led_control/audio/bands.py; the page receives generated band metadata from that module. Preserve legacy six-band profiles by copying the former 2-6kHz gain/filter values to both Upper mids (2-4kHz) and Presence (4-6kHz), without resetting saved caps, FFT size or presets. Show one clean frequency-band versus magnitude graph, using the current post-EQ/gain/smoothing band contributions published after a successful Bluetooth write. Keep the seven band-weight controls and a compact current light-level readout. Avoid duplicate mini meters, decorative output cards or invented FFT detail. Label any unapplied curve Preview and keep actual Output independent of drafts; inactive/stale data must flatten to zero.

## Temporary music debug tab

The requested Debug tab edits rise/fall caps, seven band dead zones, seven smoothing times, rounding tolerance and FFT sample count. Edits apply only with Change settings. Store these settings atomically in data/music-tuning.json; load them from the core controller before restoring saved music, independently of the temporary website tab/routes. Removing the editor must leave the storage, validation, and runtime application intact. Default caps remain +6/-4, but explicitly saved tuning may override them. FFT size choices are 512, 1024, 2048, 4096, 8192 and 16384 samples at 48kHz; 4096 is the default. Apply FFT changes inside the existing capture process without restarting Bluetooth/audio. Keep the tab concise, styled like the other two-panel pages and usable at 600px/576px window heights.

## Startup and EQ state

Persist and restore the full light profile including on/off power; never force a loaded profile to off. Startup resumes a saved-on scene/music stream in the background without a redundant power toggle. Saved-off startup stays idle. Failed restoration must retain the saved profile. Music EQ has no enable/disable switch. Music uses the selected band weights; Flat sets equal weights. Present Beat, Flat and saved presets in one styled selector, with New EQ opening a matching compact naming dialog. Match the original Light tab across the entire EQ page: tinted visualization on the left, white settings panel on the right, shared typography, spacing and rounded sage controls. Use custom styled preset options and buttons rather than native system presentation.

Music capture compensates the selected endpoint's actual dB attenuation relative to its reported maximum before RMS/FFT. Use 10^((max_dB-current_dB)/20), never inverse slider percentage. Never alter system volume for compensation. Mute/zero is silent, gain is bounded, and driver-specific loopback placement must not be presented as universally calibrated.

## Production layout

The website and background controller are the only supported application. No console/demo mode or standalone interactive diagnostics. Setup installs voice dependencies/model and registers automatic per-user Windows sign-in startup. Keep saved profiles, voice model data and original reference inputs. Automated regression tests are development tools and may remain.
