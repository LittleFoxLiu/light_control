# Analysis artifacts

- captured_commands.json: target-light events extracted from the phone report, including historical failed-key results.
- decoded_commands.json: the same events decrypted with the APK's recovered Pro+ key.
- extracted_controls/: generated command methods, effect previews/defaults and UI-control inventory; rebuild with python -m scripts.extract_controls.

Original inputs are under references/. Automated tests keep their own small packet fixtures under tests/fixtures so they do not depend on the full APK/report or this analysis directory. Analysis files are not imported by the running application.
