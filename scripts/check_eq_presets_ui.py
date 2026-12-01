"""Named EQ creation/selection/removal without hardware writes."""

import json
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from led_control.audio.presets import EQPresets

URL='http://127.0.0.1:8765'


def main():
    with urllib.request.urlopen(URL+'/api/state') as r:state=json.load(r)
    store=EQPresets();errors=[];writes=[]
    def api(route):
        path=route.request.url.split('/api/')[-1]
        if route.request.method=='POST':
            writes.append(path);body=route.request.post_data_json
            if path=='music/eq-presets':store.add(body['name'],body['weights'])
            elif path=='music/eq-presets/remove':store.remove(body['id'])
            else:raise AssertionError(path)
        else:assert route.request.method=='GET'
        if path.startswith('music/eq-presets'):data={'presets':store.presets}
        elif path=='voice':data={'listening':False,'ready':False,'test_only':True,'phrases':[],'error':None}
        elif path=='outputs':data=[]
        else:data=state
        route.fulfill(content_type='application/json',body=json.dumps(data))
    with sync_playwright() as p:
        browser=p.chromium.launch();page=browser.new_page(viewport={'width':1366,'height':768})
        page.on('pageerror',lambda e:errors.append(str(e)));page.route('**/api/**',api)
        page.goto(URL);page.get_by_role('tab',name='Music EQ',exact=True).click()
        page.wait_for_timeout(250)
        page.locator('#eq-weight-1').fill('2.5')
        page.get_by_role('button',name='New EQ',exact=True).click()
        page.get_by_role('textbox',name='EQ name',exact=True).fill('My bass')
        page.get_by_role('button',name='Save EQ',exact=True).click()
        page.wait_for_function("document.querySelector('#eq-status').textContent==='EQ saved.'")
        assert store.presets[0]['weights'][1]==2.5
        assert page.locator('#eq-enabled').count()==0
        page.reload();page.get_by_role('tab',name='Music EQ',exact=True).click()
        page.wait_for_function("document.querySelector('#eq-saved').options.length===4")
        page.get_by_role('combobox',name='Saved EQ',exact=True).select_option(label='My bass')
        assert page.locator('#eq-weight-1').input_value()=='2.5'
        assert page.locator('#eq-enabled').count()==0
        page.get_by_role('button',name='New EQ',exact=True).click()
        for width,height in [(1366,768),(1280,720),(1024,768)]:
            page.set_viewport_size({'width':width,'height':height})
            assert page.evaluate('document.documentElement.scrollHeight')<=height
            assert page.evaluate('document.documentElement.scrollWidth')<=width
            assert page.locator('#eq-apply').bounding_box()['y']<height-20
        folder=Path(__file__).resolve().parents[1]/'artifacts';folder.mkdir(exist_ok=True)
        page.set_viewport_size({'width':1366,'height':768});page.screenshot(path=str(folder/'eq-preset-dialog.png'))
        page.get_by_role('button',name='Cancel',exact=True).click()
        page.screenshot(path=str(folder/'eq-presets.png'))
        page.get_by_role('button',name='Remove selected EQ',exact=True).click()
        page.wait_for_function("document.querySelector('#eq-saved').options.length===3")
        assert not store.presets and not errors,(store.presets,errors)
        assert writes==['music/eq-presets','music/eq-presets/remove']
        browser.close()
    print('Named EQ create/select/delete/reload, no enable switch, no light writes, laptop layouts passed.')


if __name__=='__main__':main()
