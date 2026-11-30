"""Draft/apply behavior, effect previews, and PC layout checks using mocked hardware."""

import copy
import os
import json
from pathlib import Path
import urllib.request
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = os.environ.get("LIGHTBAR_TEST_URL", "http://127.0.0.1:8765")


def main():
    with urllib.request.urlopen(URL + "/api/state") as response:
        state = json.load(response)
    state = copy.deepcopy(state)
    state["settings"].update(power=False, mode="color")
    state["connected"] = False
    state["music_running"] = False
    state["feedback"] = "Ready"
    patches = []
    power_requests = []
    errors = []

    def route_api(route):
        request = route.request
        if request.url.endswith("/api/outputs"):
            data = [{"id": "test-speakers", "name": "Laptop speakers"}]
        else:
            if request.url.endswith("/api/power"):
                value = request.post_data_json
                assert set(value) == {"power"}
                power_requests.append(value["power"])
                state["settings"]["power"] = value["power"]
                state["music_running"] = (
                    state["settings"]["power"] and state["settings"]["mode"] == "music"
                )
                state["connected"] = True
                state["feedback"] = "Light replied."
            if request.method == "PATCH":
                patch = request.post_data_json
                assert "power" not in patch
                patches.append(patch)
                state["settings"].update(patch)
                state["connected"] = True
                state["music_running"] = (
                    state["settings"]["power"] and state["settings"]["mode"] == "music"
                )
                state["music_level"] = 42
                state["feedback"] = "Light replied."
            data = state
        route.fulfill(
            status=200, content_type="application/json", body=json.dumps(data)
        )

    folder = ROOT / "artifacts"
    folder.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/api/**", route_api)
        page.goto(URL)
        page.get_by_role("heading", name="Light controls").wait_for()
        page.wait_for_function(
            "document.querySelector('#status').textContent.includes('Edit the preview')"
        )
        assert page.get_by_role(
            "button", name="Change settings", exact=True
        ).is_disabled()
        def assert_animated(target):
            target.wait_for_timeout(100)
            before = target.locator("#bar-preview").evaluate("e=>e.toDataURL()")
            target.wait_for_timeout(350)
            after = target.locator("#bar-preview").evaluate("e=>e.toDataURL()")
            assert before != after, "Selected preview must animate without hardware or audio"
            assert target.locator("#bar-preview").evaluate(
                "e=>Array.from(e.getContext('2d').getImageData(0,0,e.width,1).data).some((v,i)=>i%4!==3&&v>30)"
            ), "Preview must contain visible colors"

        # The physical light is off, disconnected, and has no audio stream.
        page.get_by_role("tab", name="Motion", exact=True).click()
        page.locator("#effect").select_option("1")
        assert_animated(page)
        page.get_by_role("tab", name="Music", exact=True).click()
        page.wait_for_timeout(120)
        assert page.locator('#bar-preview').evaluate("e=>!Array.from(e.getContext('2d').getImageData(0,0,e.width,1).data).some((v,i)=>i%4!==3&&v>0)")
        assert patches == [] and power_requests == []
        page.get_by_role("button", name="Revert", exact=True).click()
        page.get_by_role("switch", name="Light power").click()
        page.wait_for_function("!sending && applied.power")
        assert power_requests == [True]
        original_brightness = state["settings"]["brightness"]
        box = page.locator("#wheel").bounding_box()
        page.mouse.move(box["x"] + box["width"] * 0.7, box["y"] + box["height"] * 0.5)
        page.mouse.down()
        page.mouse.move(
            box["x"] + box["width"] * 0.3, box["y"] + box["height"] * 0.7, steps=6
        )
        page.mouse.up()
        page.locator("#brightness").evaluate(
            "e=>{e.value=35;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));}"
        )
        page.get_by_role("tab", name="Motion", exact=True).click()
        page.get_by_role("button", name="Edit second color").click()
        page.get_by_role("button", name="Lavender", exact=True).click()
        page.locator("#effect").select_option("4")
        page.get_by_role("switch", name="Reverse direction").click()
        page.wait_for_timeout(300)
        assert patches == [], "Editing must never write to the light"
        assert page.get_by_role(
            "button", name="Change settings", exact=True
        ).is_enabled()
        # Test deterministic renderer independently of canvas animation timing.
        page.evaluate("""()=>{
            const s=structuredClone(settings);s.power=false;s.mode='color';s.brightness=50;s.color=[200,100,0];
            const f=LightPreview.frame;
            if(JSON.stringify(f(s,0)[0])!=='[100,50,0]')throw Error('Brightness preview');
            s.brightness=0;if(f(s,0).some(c=>c.some(v=>v!==0)))throw Error('Black preview');
            s.brightness=100;s.mode='chunks';s.zones=[[255,0,0],[0,0,255]];
            if(f(s,0)[0][0]!==255||f(s,0).at(-1)[2]!==255)throw Error('Zone preview');
            s.mode='motion';s.color=[255,0,0];s.second=[0,0,255];
            const signatures=new Set();
            for(let effect=1;effect<=9;effect++){s.effect=effect;signatures.add(JSON.stringify([f(s,.13),f(s,.75)]));}
            if(signatures.size!==9)throw Error('Effects must have distinct previews');
            s.mode='music';if(f(s,0,80).filter(c=>c.some(v=>v>0)).length<=f(s,0,20).filter(c=>c.some(v=>v>0)).length)throw Error('Music length preview');
            if(new Set(f(s,0,80).filter(c=>c.some(v=>v>0)).map(c=>c.join(','))).size<10)throw Error('Music must show RGB spectrum');
            if(JSON.stringify(f(s,0,80))===JSON.stringify(f(s,1,80)))throw Error('Music colors must animate');
        }""")
        assert state["settings"]["brightness"] == original_brightness
        page.get_by_role("switch", name="Light power").click()
        page.wait_for_function("!sending && !applied.power")
        page.get_by_role("switch", name="Light power").click()
        page.wait_for_function("!sending && applied.power")
        assert power_requests == [True, False, True]
        assert state["settings"]["brightness"] == original_brightness
        assert page.locator("#brightness").input_value() == "35"
        assert patches == []
        page.get_by_role("button", name="Change settings", exact=True).click()
        page.wait_for_function(
            "document.querySelector('#status').textContent==='Light replied.'"
        )
        assert len(patches) == 1
        assert (
            state["settings"]["brightness"] == 35 and state["settings"]["effect"] == 4
        )
        assert (
            state["settings"]["second"] == [183, 138, 244]
            and state["settings"]["reverse"]
        )
        page.screenshot(path=str(folder / "web-draft-apply.png"))
        page.get_by_role("tab", name="Chunks", exact=True).click()
        while page.get_by_role("button", name="Add chunk", exact=True).is_enabled():
            page.get_by_role("button", name="Add chunk", exact=True).click()
        page.get_by_role("button", name="Edit chunk 2", exact=True).click()
        page.get_by_role("button", name="Mint", exact=True).click()
        assert len(patches) == 1
        page.get_by_role("button", name="Change settings", exact=True).click()
        page.wait_for_function(
            "document.querySelector('#status').textContent==='Light replied.'"
        )
        assert len(patches) == 2 and len(state["settings"]["zones"]) == 7
        assert state["settings"]["zones"][1] == [115, 212, 186]
        page.get_by_role("button", name="Off / black", exact=True).click()
        page.get_by_role("button", name="Revert", exact=True).click()
        assert page.get_by_role(
            "button", name="Change settings", exact=True
        ).is_disabled()
        page.get_by_role("tab", name="Music", exact=True).click()
        page.wait_for_function(
            "document.querySelector('#audio-output').options.length===2"
        )
        page.locator("#audio-output").select_option("test-speakers")
        assert len(patches) == 2 and not state["music_running"]
        page.get_by_role("button", name="Change settings", exact=True).click()
        page.wait_for_function(
            "document.querySelector('#status').textContent==='Light replied.'"
        )
        assert len(patches) == 3 and state["music_running"]
        page.get_by_role("button", name="Applied", exact=True).click()
        assert page.locator("#view-applied").get_attribute("aria-pressed") == "true"
        # Ensure adding the Apply row did not reintroduce PC scrolling/clipping.
        for width, height in [(1366, 768), (1280, 720), (1440, 900), (1024, 768)]:
            page.set_viewport_size({"width": width, "height": height})
            for mode in ["Color", "Motion", "Chunks", "Music"]:
                page.get_by_role("tab", name=mode, exact=True).click()
                extent = page.evaluate(
                    "({h:document.documentElement.scrollHeight,w:document.documentElement.scrollWidth})"
                )
                panel = page.locator(".control-panel").evaluate(
                    "e=>({h:e.clientHeight,s:e.scrollHeight})"
                )
                assert extent["h"] <= height and extent["w"] <= width, (
                    width,
                    height,
                    mode,
                    extent,
                )
                assert panel["s"] <= panel["h"] + 1, (width, height, mode, panel)
        assert len(patches) == 3, "Layout/tab changes must remain preview-only"
        assert not errors, errors
        # A stalled initial API call must not delay the local animation loop.
        pending = browser.new_page(viewport={"width": 1366, "height": 768})
        pending.on("pageerror", lambda e: errors.append(str(e)))
        pending.route("**/api/**", lambda route: None if route.request.url.endswith("/api/state") else route_api(route))
        pending.goto(URL, wait_until="domcontentloaded")
        pending.get_by_role("tab", name="Motion", exact=True).click()
        pending.locator("#effect").select_option("1")
        assert_animated(pending)
        pending.emulate_media(reduced_motion="reduce")
        assert_animated(pending)
        pending.close()
        assert len(patches) == 3 and power_requests == [True, False, True]
        assert not errors, errors
        browser.close()
    print(
        "Instant power without draft leakage, explicit Apply/Revert, previews and all PC layouts passed."
    )


if __name__ == "__main__":
    main()
