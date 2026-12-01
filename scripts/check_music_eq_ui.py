"""EQ-only writes, local drafts, live meters and laptop layout checks with fake APIs."""

import json
import os
from pathlib import Path
import urllib.request
from playwright.sync_api import sync_playwright
from led_control.audio.equalizer import DEFAULT_WEIGHTS, weighted_level
from led_control.voice.custom import CommandStore

URL=os.environ.get('LIGHTBAR_TEST_URL','http://127.0.0.1:8765')


def main():
    with urllib.request.urlopen(URL+'/api/state') as response:
        state=json.load(response)
    state['settings'].update(power=True,mode='music',eq_enabled=True,eq_weights=list(DEFAULT_WEIGHTS))
    state.update(connected=True,music_running=True,music_level=65,music_bands=[.02,.08,.03,.05,.01,.005],music_raw_level=.1,music_weighted_level=weighted_level([.02,.08,.03,.05,.01,.005]),feedback='Ready')
    patches,errors=[],[]
    def api(route):
        path=route.request.url.split('/api/')[-1]
        if route.request.method=='PATCH':
            assert path=='settings'
            patch=route.request.post_data_json
            assert set(patch)=={'eq_weights','eq_enabled'},patch
            patches.append(patch)
            state['settings'].update(patch)
        else:
            assert route.request.method=='GET',route.request.url
        if path=='voice':
            data={'listening':False,'ready':False,'test_only':True,'phrases':[],'error':None}
        elif path=='voice/commands':
            data=CommandStore().snapshot()
        elif path=='outputs':
            data=[]
        else:
            data=state
        route.fulfill(content_type='application/json',body=json.dumps(data))
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(viewport={'width':1366,'height':768})
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.route('**/api/**',api)
        page.goto(URL)
        page.wait_for_function("document.querySelector('#status').textContent.includes('Edit the preview')")
        # Leave unrelated light edits unapplied, then save only the EQ.
        page.get_by_role('tab',name='Color',exact=True).click()
        page.locator('#brightness').fill('37')
        page.get_by_role('tab',name='Music EQ',exact=True).click()
        page.wait_for_function("document.querySelector('#eq-live').textContent==='Live'")
        assert page.locator('#eq-bands input[type=range]').count()==6
        assert page.locator('#eq-weight-1').input_value()=='1.6'
        page.locator('#eq-weight-1').fill('0')
        page.wait_for_function("document.querySelectorAll('.eq-weighted-bar')[1].style.transform==='scaleY(0)'")
        assert not patches
        page.locator('#eq-apply').click()
        page.wait_for_function("document.querySelector('#eq-status').textContent==='Saved.'")
        assert len(patches)==1 and patches[0]['eq_weights'][1]==0
        assert page.evaluate('settings.brightness')==37
        assert page.evaluate('settings.mode')=='color'
        page.locator('#eq-weight-1').fill('2')
        page.locator('#eq-revert').click()
        assert page.locator('#eq-weight-1').input_value()=='0'
        page.get_by_role('button',name='Flat weights',exact=True).click()
        assert all(page.locator(f'#eq-weight-{i}').input_value()=='1' for i in range(6))
        assert len(patches)==1
        page.get_by_role('button',name='Beat emphasis',exact=True).click()
        page.locator('#eq-apply').click()
        page.wait_for_function("document.querySelector('#eq-status').textContent==='Saved.'")
        assert len(patches)==2 and state['settings']['eq_weights']==list(DEFAULT_WEIGHTS)
        page.reload()
        page.get_by_role('tab',name='Music EQ',exact=True).click()
        page.wait_for_function("document.querySelector('#eq-live').textContent==='Live'")
        assert page.locator('#eq-output-value').inner_text()=='65%'
        assert page.locator('#eq-weighted-area').get_attribute('d')
        assert page.locator('#eq-spectrum .eq-meter-label strong').all_text_contents()==['Sub','Bass','Low mid','Mid','Presence','High']
        state['connected']=False
        page.wait_for_function("document.querySelector('#eq-live').textContent==='Idle'")
        assert page.locator('#eq-output-value').inner_text()=='0%'
        assert page.locator('#eq-weighted-curve').get_attribute('d').startswith('M 0 180.00')
        state['connected']=True
        page.wait_for_function("document.querySelector('#eq-live').textContent==='Live'")
        for width,height in [(1366,768),(1280,720),(1440,900),(1024,768)]:
            page.set_viewport_size({'width':width,'height':height})
            assert page.evaluate('document.documentElement.scrollHeight')<=height
            assert page.evaluate('document.documentElement.scrollWidth')<=width
            assert page.locator('#eq-apply').bounding_box()['y']<height-20
        page.set_viewport_size({'width':1366,'height':768})
        folder=Path(__file__).resolve().parents[1]/'artifacts'
        folder.mkdir(exist_ok=True)
        page.wait_for_timeout(500)
        page.screenshot(path=str(folder/'music-eq.png'))
        page.get_by_role('switch',name='Enable music EQ',exact=True).uncheck()
        assert len(patches)==2
        page.locator('#eq-apply').click()
        page.wait_for_function("document.querySelector('#eq-status').textContent==='Saved.'")
        assert not patches[-1]['eq_enabled']
        assert patches[-1]['eq_weights']==list(DEFAULT_WEIGHTS)
        page.reload()
        page.get_by_role('tab',name='Music EQ',exact=True).click()
        page.wait_for_timeout(150)
        assert not page.get_by_role('switch',name='Enable music EQ',exact=True).is_checked()
        assert len(patches)==3 and not errors,(patches,errors)
        browser.close()
    print('EQ drafts, EQ-only Apply, pending light edits, presets, persisted reload, live meters and laptop layouts passed.')


if __name__=='__main__':
    main()
