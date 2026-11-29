# Recovered iStrip Pro+ protocol

This supersedes the earlier hypotheses in capture_findings.md. Evidence: the supplied base.apk and analysis/captured_commands.json. JADX recovered the relevant app classes; some unrelated dependency methods failed decompilation. Source locations below are local decompiled analysis output, not vendor source code.

## Why the old key was wrong
App.java:31 explicitly calls aes.keyExpansion with 16 bytes: 32 67 2f 79 74 ad 43 45 1d 9c 6c 89 4a 0e 87 64. Named Java constants resolve via Framer.java and JSONB.java. The native library also contains the old 34 52... default key, but App.onCreate overrides it. Agreement.java calls native cipher/invCipher in place. Standard AES-128 ECB with the replacement key reproduces the recorded packets exactly and decodes every captured command/reply. analysis/decoded_commands.json contains the result.

## Power
BleProtocol.java:30 sendLedOff constructs:
- off plaintext: 05 54 55 52 4e 00 00 00 00 00 00 00 00 00 00 00
- on plaintext:  05 54 55 52 4e 01 00 00 00 00 00 00 00 00 00 00
ASCII TURN is the command marker. Encryption yields captured A and B byte-for-byte. Power uses a dedicated command rather than zero RGB.

## Color
BleProtocol.java:81 sendSingleColor2 constructs:
0e 53 47 4c 53 00 00 64 50 RR GG BB RR GG BB 00
SGLS is the marker. The remaining fields select effect 0, normal direction, brightness 100, speed 80, and two copies of the selected RGB. sendSingleColor uses the same layout with configurable effect, direction, saturation-adjusted colors and speed. UI call sites include ColorFragment. Color packet construction is confirmed by code; visible response from this controller still needs user verification.

## Startup
The varying first capture packets decode to TIME, with weekday, hour, minute, second. They were clock synchronization, not a changing session key or group handshake.
The next two packets are 03 56 45 00... and 03 56 45 01...: PCB and firmware version queries. Their replies decode to V0TR2408R003-2 and V1TR2209H003-1. There is no justification for the original iStrip+ group handshake on this device. The main program now subscribes and issues the version queries; clock synchronization is omitted because basic control does not require changing the device clock. All messages fit the default BLE payload, so the app's larger MTU negotiation is unnecessary for these commands.

BleManager.java:286 confirms ordinary writes use UUID_WRITE1_CHA = d44bc439-abfd-45a2-b575-925416129600, under FFF0. Notifications use ...9601 as shown in the report.

## Feedback
Captured f1ca...c414 decrypts to 06 TURNOK 00 06 SGLSOK 00. The reply contains both status markers, not the requested RGB or an on/off state. The program now decrypts notifications and looks for the relevant OK marker or version tag. A matching marker is application-level feedback, not physical proof or a transaction ID; a delayed notification of the same type could still correspond to an earlier command. No arbitrary notifications are accepted as success.

## Changes and checks
The main console now generates TURN and SGLS packets with the recovered key. debug A/B remain exact capture replays. ping sends the firmware version query. Seven regression tests verify power/query capture equivalence, APK color layout, decryption of all capture events, UUID handling and reply filtering. The separate older debug_light.py retains its original iStrip+ key for legacy experiments.
