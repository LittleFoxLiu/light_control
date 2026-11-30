"""Music follows transmitted levels; all other previews stay local. No hardware writes."""

import json
import os
import urllib.request
from playwright.sync_api import sync_playwright
from led_control.voice.custom import CommandStore

URL = os.environ.get("LIGHTBAR_TEST_URL", "http://127.0.0.1:8765")


def main():
    with urllib.request.urlopen(URL + "/api/state") as response:
        state = json.load(response)
    state['settings'].update(power=False, mode='color', color=[255, 0, 0], second=[0, 0, 255])
    state.update(connected=False, music_running=False, music_level=0, feedback='Ready')
    errors, writes, pending = [], [], []
    stalled = False

    def reply(route, data):
        route.fulfill(content_type='application/json', body=json.dumps(data))

    def api(route):
        nonlocal stalled
        if route.request.method != 'GET':
            writes.append(route.request.url)
            raise AssertionError('Previews must not send commands')
        path = route.request.url.split('/api/')[-1]
        if path == 'state':
            if stalled:
                pending.append(route)
                return
            data = state
        elif path == 'outputs':
            data = []
        elif path == 'voice/commands':
            data = CommandStore().snapshot()
        else:
            data = {'listening': False, 'ready': False, 'test_only': True, 'phrases': [], 'error': None}
        reply(route, data)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.route('**/api/**', api)
        page.goto(URL)
        page.wait_for_function("document.querySelector('#status').textContent.includes('Edit the preview')")
        page.get_by_role('tab', name='Music', exact=True).click()
        lit = "id=>{const e=document.getElementById(id),d=e.getContext('2d').getImageData(0,0,e.width,1).data;let n=0;for(let i=0;i<d.length;i+=4)if(d[i]+d[i+1]+d[i+2]>0)n++;return n/e.width;}"
        def fraction(canvas='bar-preview'):
            return page.evaluate(lit, canvas)
        page.wait_for_timeout(100)
        assert fraction() == 0
        state['settings'].update(power=True, mode='music', music_mode=0)
        state.update(connected=True, music_running=True, music_level=20)
        page.wait_for_function('musicPreviewState().active && musicPreviewState().level===20')
        page.wait_for_timeout(80)
        assert .18 <= fraction() <= .23
        page.locator('#gain').fill('20')
        page.locator('#music-mode').select_option('2')
        assert page.evaluate('musicPreviewState(settings).settings.music_mode') == 0
        assert page.evaluate('musicPreviewState(settings).level') == 20
        state['music_level'] = 85
        page.wait_for_function('musicPreviewState().level===85')
        page.wait_for_timeout(80)
        assert .83 <= fraction() <= .88
        for key, value in [('music_running', False), ('connected', False)]:
            state[key] = value
            page.wait_for_function('!musicPreviewState().active')
            page.wait_for_timeout(80)
            assert fraction() == 0
            state[key] = True
            page.wait_for_function('musicPreviewState().active')
        state['settings']['power'] = False
        page.wait_for_function('!musicPreviewState().active')
        page.wait_for_timeout(80)
        assert fraction() == 0
        state['settings']['power'] = True
        page.wait_for_function('musicPreviewState().active')
        stalled = True
        page.wait_for_function('!musicPreviewState().active', timeout=4000)
        page.wait_for_timeout(80)
        assert fraction() == 0
        # The voice preset editor uses the same live music source.
        page.get_by_role('tab', name='Voice commands', exact=True).click()
        page.wait_for_function("!document.querySelector('#command-save').disabled")
        page.locator('#command-kind').select_option('music')
        page.wait_for_timeout(80)
        assert fraction('command-preview') == 0
        stalled = False
        for route in pending:
            reply(route, state)
        pending.clear()
        page.wait_for_function('musicPreviewState().active')
        page.wait_for_timeout(100)
        assert .83 <= fraction('command-preview') <= .88
        page.get_by_role('tab', name='Light', exact=True).click()
        state.update(connected=False, music_running=False)
        state['settings']['power'] = False
        page.get_by_role('tab', name='Motion', exact=True).click()
        page.locator('#effect').select_option('1')
        page.wait_for_timeout(100)
        before = page.locator('#bar-preview').evaluate('e=>e.toDataURL()')
        page.wait_for_timeout(350)
        assert before != page.locator('#bar-preview').evaluate('e=>e.toDataURL()')
        assert not writes and not errors, (writes, errors)
        browser.close()
    print('Live music level/pattern, off/disconnected/stopped/stale handling, preset preview, and independent motion passed.')


if __name__ == '__main__':
    main()
