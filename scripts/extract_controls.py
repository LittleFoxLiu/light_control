"""Rebuild the local APK control inventory from decompiled app code."""

from pathlib import Path
import re, json, hashlib

PROJECT = Path(__file__).resolve().parents[1]
root = PROJECT / "references/apk_analysis/sources"
app = root / "cn/com/heaton/istrippro"
out = PROJECT / "analysis/extracted_controls"
out.mkdir(exist_ok=True)
constants = {}
for rel in (
    "com/alibaba/fastjson2/JSONB.java",
    "com/facebook/stetho/dumpapp/Framer.java",
):
    for name, value in re.findall(
        r"public static final byte (\w+) = (-?\d+);", (root / rel).read_text()
    ):
        constants[name] = int(value) & 255


def methods(path):
    text = path.read_text()
    result = []
    for match in re.finditer(
        r"(?:public|private|protected)\s+(?:static\s+)?(?:final\s+)?[\w<>\[\], ?]+\s+(\w+)\(([^)]*)\)\s*\{",
        text,
    ):
        start = match.start()
        depth = 1
        end = match.end()
        while depth and end < len(text):
            depth += (text[end] == "{") - (text[end] == "}")
            end += 1
        body = text[start:end]

        def resolve(m):
            return str(constants.get(m[1], m[0]))

        normalized = re.sub(r"(?:JSONB.Constants|Framer)\.(\w+)", resolve, body)
        result.append(
            {
                "method": match[1],
                "parameters": match[2],
                "source": path.relative_to(PROJECT).as_posix(),
                "line": text[:start].count("\n") + 1,
                "code": normalized,
            }
        )
    return result


inventory = []
for rel in (
    "ble/BleProtocol.java",
    "data/Agreement.java",
    "data/DeviceGroupAgreement.java",
    "data/MutilColorAgreement.java",
    "data/LoopPlayAgreement.java",
    "common/LoopTimeConverter.java",
    "common/ColorConverter.java",
):
    inventory += methods(app / rel)
(out / "commands.json").write_text(
    json.dumps(inventory, indent=2, ensure_ascii=False), encoding="utf-8"
)
preview = methods(app / "ui/view/LightsView.java")
defaults = (app / "vo/LightColorCore.java").read_text()
effects = []
for i in range(25):
    funcs = [m for m in preview if m["method"] in (f"loadAni{i + 1}", f"ani{i + 1}")]
    effects.append(
        {
            "id": i,
            "family": "SGLS" if i < 10 else "MULT upload",
            "wire_effect_id": i if i < 10 else i - 10,
            "preview_methods": funcs,
        }
    )
(out / "effects.json").write_text(
    json.dumps(effects, indent=2, ensure_ascii=False), encoding="utf-8"
)
(out / "effect_defaults.java").write_text(defaults, encoding="utf-8")
settings = []
for path in (PROJECT / "references/apk_resources/resources/res/layout").glob(
    "isp*.xml"
):
    text = path.read_text()
    for tag in re.findall(
        r"<(?:SeekBar|[\w.]*SeekBar|Switch|CheckBox|RadioButton)\b[^>]*>", text
    ):
        settings.append({"source": path.relative_to(PROJECT).as_posix(), "xml": tag})
(out / "ui_controls.json").write_text(
    json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8"
)
(out / "INDEX.md").write_text(
    "# Extracted APK control evidence\n\n- commands.json: "
    + str(len(inventory))
    + " method bodies with source locations; Java byte constants resolved to unsigned decimal.\n- effects.json: all 25 effect IDs and exact app preview routines, with wire IDs and source locations. Preview is not proof of firmware behavior.\n- effect_defaults.java: default palettes for all effects.\n- ui_controls.json: "
    + str(len(settings))
    + " slider/switch/check/radio resource entries.\n\nSource APK SHA256: "
    + hashlib.sha256(
        (PROJECT / "references/istrippro_apk/base.apk").read_bytes()
    ).hexdigest()
    + "\n",
    encoding="utf-8",
)
print(
    f"Extracted {len(inventory)} methods, {len(effects)} effect records, {len(settings)} UI controls."
)
