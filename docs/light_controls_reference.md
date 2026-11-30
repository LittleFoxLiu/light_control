# APK light-control reference

For the current laptop implementation compared against the APK, see [Laptop-to-light BLE output reference](laptop_ble_output_reference.md).

Extracted from the supplied iStrip Pro+ 1.3.9 APK. The exact methods and source locations are exported under extracted_controls; this document describes their meaning. These are app capabilities, not a claim that every feature is supported by ISP-38D039 firmware. No configuration, timer, microphone, palette upload, or hardware-setting commands were sent during extraction.

## Available in the console

```
on
colors 255 0 0 0 0 255
effect 1
speed 50
brightness 40
direction reverse
effect 0
color 255 255 255
off
```

- brightness 0..100: scales both selected RGB colors, matching the ColorFragment brightness slider (called saturation internally). Zero produces black; it is separate from power off.
- speed 0..100: sets the byte used by the effect engine, default 80. Its relationship to physical revolutions per second is not specified by the app.
- effect 0..9: selects a built-in two-color effect, retaining console color/speed/brightness/direction settings.
- colors R G B R G B: supplies the two colors used by an effect. It preserves the selected effect. Use distinct colors to see movement.
- direction normal/reverse: flips the effect direction flag. Clockwise versus counterclockwise depends on the light's physical layout; these labels are not asserted.
- color R G B: selects static effect 0, retaining brightness/speed/direction. Only color 1 is visible in effect 0.

Settings are remembered only for this running console. They are not read back from the lamp. The first brightness/effect command sends the console's current colors, which can replace the lamp's previous scene.

## Effects

The app previews IDs 0 through 24 in LightsView.startAnim, mapped to loadAni1 through loadAni25. These are animated graphical tiles rather than named effects; descriptive names below are inferred from the app preview and are not vendor labels or verified physical results.

| ID | App preview behavior | Transport |
|---|---|---|
| 0 | Static color 1 | SGLS |
| 1 | Two blocks of color moving around the preview (rotation/chase) | SGLS |
| 2 | Moving dot progressively fills the preview with color 1 over color 2 | SGLS |
| 3 | Moving ramp/tail in color 1 over color 2 | SGLS |
| 4 | Moving rise-and-fall intensity wave over color 2 | SGLS |
| 5 | Repeating one color-1 element and two color-2 elements moving | SGLS |
| 6 | Moving single color-1 element over color 2 | SGLS |
| 7 | Moving gradient between colors 1 and 2 | SGLS |
| 8 | Whole preview fades back and forth between colors 1 and 2 | SGLS |
| 9 | Whole preview alternates color 1, black, color 2, black | SGLS |
| 10–24 | Fifteen palette-based effects; exact loadAni11..25 and ani routines exported in effects.json | MULT header + palette upload |

All 25 effect IDs and their implementation details are extracted, including palettes/defaults. The console currently exposes 0–9. Multi-color effects are documented but not implemented in the console. The APK does not show a separate motor command in the inspected control methods: rotation here means an animated LED pattern, not a verified physical motor feature.

## Wire format

Ordinary control frames are 16 bytes, zero-filled, AES-128 ECB encrypted with key 32672f7974ad43451d9c6c894a0e8764. Write channel: FFF0 / d44bc439-abfd-45a2-b575-925416129600. Notifications: ...9601. The first byte is part of the command layout, commonly a content-length value, not a universal opcode.

SGLS plaintext:
```
0e 'SGLS' effect reverse 100 speed R1 G1 B1 R2 G2 B2 00
```
Brightness slider processing: each RGB channel is multiplied by percentage/100 and truncated. The literal brightness field remains 100 in sendSingleColor. Defaults: speed 80, reverse false, slider 100. See BleProtocol.sendSingleColor, ColorConverter, ColorFragment listener 6/7. There is also a standalone LIGHT command; this is separate from the UI's RGB scaling behavior.

## Full discovered command families

Unless stated otherwise, pad to 16 bytes and encrypt. Symbolic values below are bytes unless marked BE16.

| Function | Plaintext layout / handling |
|---|---|
| RGB power | 05 'TURN' enabled |
| All-channel power | 05 'TUAL' enabled |
| Warm/cool channel power | 05 'TUWC' enabled |
| Warm/cool levels | 06 'WCLT' value1 value2; parameter semantics/ranges require hardware/UI verification |
| Two-color effect | 0e 'SGLS' effect reverse 100 speed RGB1 RGB2 00 |
| Older two-color MULT variant | 0e 'MULT' model reverse 100 speed RGB1 RGB2 00 (distinct from the palette-upload header) |
| Standalone speed | 06 'SPEED' speed |
| Standalone light level | 06 'LIGHT' light |
| Palette upload start | 09 'MULT' (UI_effect-10) reverse 100 speed color_count |
| Palette data | Raw RGB triplets scaled by slider, sent in packets [length,index,payload] on ...960a; no AES call on these data packets |
| Palette replies | MULTOK starts transfer; MULTREOK advances; MULTCPOK completes; ERROR aborts. Decompiled final-chunk branch only logs DATCP, so do not assume an undocumented finalization write |
| Scene playlist start | 05 'PLAY' scene_count |
| Scene record | family(0=SGLS/1=MULT), wire_effect, reverse, saturation, speed, color_count, duration_BE16, RGB triplets |
| Scene upload data | Chunked indexed data on ...960a; PLAYOK/PLAREOK/PLACPOK/ERROR drive the state machine |
| Scene completion | 05 'PLACP' (sendPlayCompleteCommand) |
| DIY entry | 06 'SMVEW' 01 (literal recovered bytes; caller not identified) |
| PCB query | 03 'VE' 00 |
| Firmware query | 03 'VE' 01 |
| Microphone start | 06 'MIC' enabled duration mode |
| Microphone stop | 04 'MIC' 00 |
| Rhythm stop | 05 'STOPR' |
| Phone/audio rhythm stream | 02 mode amplitude; amplitude derived from input/2.55 with a floor of 1, throttled at >50 ms; written on ...960b |
| Sensitivity/rhythm variant | 02 parameter fft_value |
| Clock sync | 08 'TIME' weekday hour minute second; Monday=1 through Sunday=7 |
| Current on/off scheduler | 0c 'SCHD' on_enabled on_weekmask on_hour on_minute off_enabled off_weekmask off_hour off_minute |
| Older scheduler variant | 'SCHD' 00 group flags/current_day current_h current_m current_s on_week on_h on_m off_week off_h off_m |
| Device group setting | 07 'SECSET' group; reply SECOK |
| RGB wiring calibration entry | 0a 'CHECKLINE' 01 |
| RGB calibration steps | 09 'CONFIRM' step R/G/B, step=1 or 2 |
| LED chipset type | 06 'LAMPT' type |
| LED counts/configuration | 09 'LAMPN' parameter1_BE16 parameter2_BE16 |
| Legacy RGB/effect message | 54 52 00 57 02 group mode R G B light speed 00 00 00 00 |
| Legacy RGB line sequence | 54 52 00 57 05 group sequence followed by zeros |

Source signatures, exact initializers and constant resolutions for every method are in commands.json. Hardware setup functions can change how the strip renders; they are documented rather than added to ordinary console commands. Parameter names alone do not establish supported firmware ranges, so unknown enum values are left unguessed.

## Palette and playlist details

MutilColorAgreement uses 18 payload bytes at the smaller MTU and 96 at the larger setting. LoopPlayAgreement instead selects up to 18 or 98 payload bytes per record, reducing the size for shorter records. Arrays include two prefix bytes: actual payload length + 1, then a zero-based packet index. Last frames are allocated at the full packet size with unused zeros. Palette effect IDs 10–24 become wire IDs 0–14. The default palette contains red, orange (#ffa200), yellow, green, blue, magenta, white, with effect-specific differences; effect_defaults.java preserves the complete assignments.

Playlist record duration choices from LoopTimeConverter: index 0=10s, 1=20s, 2=40s, 3=60s, 4=120s, 5=300s. Note the app's getTimeStrByIndex lacks a specific index-1 branch and displays its fallback 10s although getTimeByIndex sends 20; the extraction preserves this discrepancy.

Timers use week masks built by convertWeekByte/ByteUtils. Exact bit ordering and all nested call sites should be verified before implementing scheduling. This is on-device scheduling, not a laptop automation.

Music/camera/scene UI also select colors or effects and call these same protocol builders; local music playback and graphical preview are phone-side functions, not additional BLE control opcodes.

## Evidence and limitations

analysis/extracted_controls/commands.json contains 61 protocol/support method bodies with source path and line; effects.json contains all 25 effect records and exact preview routines; effect_defaults.java contains every default palette; ui_controls.json contains 40 slider/switch/radio/check resource entries. scripts/extract_controls.py regenerates these files. apk_findings.md documents the key recovery and packet equivalence. Some unrelated Java dependency methods failed JADX decompilation; relevant inspected protocol methods were recovered. Protocol availability in this APK does not prove every feature is present in your specific light. Nine regression tests pass; new effects/brightness have not been visually verified on hardware.
