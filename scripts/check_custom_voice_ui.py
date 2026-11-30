"""Browser regression checks for editable voice presets and removable defaults."""

import json
import os
from pathlib import Path
import urllib.request
from playwright.sync_api import sync_playwright
from led_control.voice.commands import COMMANDS, evaluate_command
from led_control.voice.custom import CommandStore

URL = os.environ.get("LIGHTBAR_TEST_URL", "http://127.0.0.1:8765")


def main():
    with urllib.request.urlopen(URL + "/api/state") as response:
        state = json.load(response)
    store, errors, writes = CommandStore(), [], []

    def route_api(route):
        path = route.request.url.split("/api/")[-1]
        if route.request.method == "POST":
            writes.append(path)
            assert path in ("voice/commands", "voice/test"), path
        if path == "voice/commands":
            if route.request.method == "POST":
                body = route.request.post_data_json
                store.save(store.validate(body["commands"]), body["removed_defaults"])
            data = store.snapshot()
        elif path == "voice/test":
            data = {**evaluate_command(route.request.post_data_json["text"], store.aliases), "executed": False}
        elif path == "voice":
            data = {"listening": False, "ready": False, "test_only": True, "phrases": store.phrases, "transcript": "", "error": None}
        elif path == "outputs":
            data = []
        else:
            data = state
        route.fulfill(content_type="application/json", body=json.dumps(data))

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/api/**", route_api)
        page.goto(URL)
        page.get_by_role("tab", name="Voice commands", exact=True).click()
        page.wait_for_function("!document.querySelector('#command-save').disabled")
        assert page.locator('#command-list .command-row').count() == len(COMMANDS)
        assert page.locator('.command-library h3').count() == 0
        keywords = page.locator('#command-list .command-keyword').all_text_contents()
        assert keywords == sorted(keywords)

        page.get_by_role('button', name='Remove light on', exact=True).click()
        page.wait_for_function("!document.querySelector('[aria-label=\"Remove light on\"]')")
        assert not evaluate_command('light on', store.aliases)['accepted']
        page.reload()
        page.get_by_role("tab", name="Voice commands", exact=True).click()
        page.get_by_role('button', name='Restore defaults', exact=True).click()
        page.get_by_role('button', name='Remove light on', exact=True).wait_for()
        assert evaluate_command('light on', store.aliases)['accepted']

        def save(keyword):
            page.locator('#command-keyword').fill(keyword)
            page.locator('#command-save').click()
            page.wait_for_function("document.querySelector('#command-status').textContent==='Saved.'")

        page.locator('#command-color-hex').fill('#123ABC')
        page.locator('#command-brightness').fill('37')
        save('evening')
        assert store.custom['evening'] == {'mode': 'color', 'power': True, 'brightness': 37, 'color': [18, 58, 188]}
        page.locator('#command-kind').select_option('motion')
        page.locator('#command-effect').select_option('4')
        page.locator('#command-speed').fill('65')
        page.locator('#command-reverse').check()
        page.locator('#command-second-hex').fill('#FF2200')
        save('party')
        assert store.custom['party']['mode'] == 'motion' and store.custom['party']['speed'] == 65 and store.custom['party']['reverse']
        assert store.custom['party']['second'] == [255, 34, 0]
        page.locator('#command-kind').select_option('chunks')
        page.get_by_role('button', name='Add preset chunk', exact=True).click()
        for index, color in enumerate(['#ff0000', '#00ff00', '#0000ff'], 1):
            page.get_by_label(f'Preset chunk {index} color', exact=True).fill(color)
        save('work')
        assert store.custom['work']['zones'] == [[255, 0, 0], [0, 255, 0], [0, 0, 255]]
        page.locator('#command-kind').select_option('off')
        save('sleep')
        assert store.custom['sleep'] == {'power': False}
        page.get_by_role('button', name='Remove sleep', exact=True).click()
        page.wait_for_function("!document.querySelector('[aria-label=\"Remove sleep\"]')")
        assert 'sleep' not in store.aliases
        page.get_by_role('button', name='Edit evening', exact=True).click()
        page.locator('#command-brightness').fill('60')
        page.locator('#command-save').click()
        page.wait_for_function("document.querySelector('#command-status').textContent==='Saved.'")
        assert store.custom['evening']['brightness'] == 60
        page.reload()
        page.get_by_role("tab", name="Voice commands", exact=True).click()
        page.get_by_role('button', name='Edit party', exact=True).click()
        assert page.locator('#command-speed').input_value() == '65'
        page.locator('.voice-panel > summary').click()
        page.locator('#voice-test-input').fill('party')
        page.get_by_role('button', name='Test command', exact=True).click()
        page.wait_for_function("document.querySelector('#voice-test-result').textContent==='Recognized: party.'")
        page.locator('.voice-panel > summary').click()
        for width, height in [(1366, 768), (1280, 720), (1440, 900), (1024, 768)]:
            page.set_viewport_size({'width': width, 'height': height})
            for mode in ['color', 'motion', 'chunks', 'music', 'brightness', 'on', 'off']:
                page.locator('#command-kind').select_option(mode)
                assert page.evaluate('document.documentElement.scrollHeight') <= height
                assert page.evaluate('document.documentElement.scrollWidth') <= width
                assert page.locator('#command-save').bounding_box()['y'] < height - 20
        page.set_viewport_size({'width': 1366, 'height': 768})
        page.locator('#command-kind').select_option('motion')
        folder = Path(__file__).resolve().parents[1] / 'artifacts'
        folder.mkdir(exist_ok=True)
        page.screenshot(path=str(folder / 'voice-preset-editor.png'))
        page.get_by_role('button', name='Cancel', exact=True).click()
        page.get_by_role('tab', name='Voice commands', exact=True).focus()
        page.keyboard.press('ArrowLeft')
        assert page.locator('#light-page').is_visible()
        assert not errors, errors
        browser.close()
    print('Voice preset colors, motion, chunks, editing, deletion/restoration, reload, safe testing and laptop layouts passed.')


if __name__ == '__main__':
    main()
