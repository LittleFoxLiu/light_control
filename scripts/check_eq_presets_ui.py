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
        page.get_by_role('button',name='Beat emphasis',exact=True).click()
        assert [float(page.locator(f'#eq-weight-{i}').input_value()) for i in range(7)]==[1.8,1.6,.8,.35,.45,.45,.7]
        assert page.locator('#eq-saved').get_attribute('value')=='beat'
        assert page.get_by_role('button',name='Remove selected EQ',exact=True).is_disabled()
        assert writes==[]
        picker=page.get_by_role('combobox',name='Saved EQ',exact=True)
        picker.focus();picker.press('ArrowDown')
        assert picker.get_attribute('aria-expanded')=='true'
        page.keyboard.press('End');page.keyboard.press('Enter')
        assert picker.get_attribute('value')=='flat'
        assert all(page.locator(f'#eq-weight-{i}').input_value()=='1' for i in range(7))
        picker.press('ArrowDown');page.keyboard.press('Home');page.keyboard.press('ArrowDown');page.keyboard.press('Enter')
        assert picker.get_attribute('value')=='beat'
        picker.press('ArrowDown');page.keyboard.press('Escape')
        assert picker.get_attribute('aria-expanded')=='false' and picker.evaluate('(el)=>el===document.activeElement')
        picker.press('ArrowDown');page.keyboard.press('Tab')
        assert picker.get_attribute('aria-expanded')=='false'
        assert page.locator('#eq-weight-0').evaluate('(el)=>el===document.activeElement')
        picker.click();page.locator('.eq-editor .eq-heading h2').click()
        assert picker.get_attribute('aria-expanded')=='false'
        assert page.locator('#eq-page select').count()==0
        assert page.locator('#eq-new').evaluate('(el)=>getComputedStyle(el).appearance')=='none'
        page.locator('#eq-weight-1').fill('2.5')
        assert page.locator('#eq-apply').evaluate('(el)=>getComputedStyle(el).backgroundColor')=='rgb(52, 67, 49)'
        page.get_by_role('button',name='New EQ',exact=True).click()
        page.get_by_role('textbox',name='EQ name',exact=True).fill('My bass')
        page.get_by_role('button',name='Save EQ',exact=True).click()
        page.wait_for_function("document.querySelector('#eq-status').textContent==='EQ saved.'")
        assert store.presets[0]['weights'][1]==2.5
        assert page.locator('#eq-enabled').count()==0
        page.reload();page.get_by_role('tab',name='Music EQ',exact=True).click()
        page.wait_for_function("document.querySelectorAll('#eq-preset-options [role=option]').length===4")
        page.get_by_role('combobox',name='Saved EQ',exact=True).click()
        page.get_by_role('option',name='My bass',exact=True).click()
        assert page.locator('#eq-weight-1').input_value()=='2.5'
        assert page.locator('#eq-enabled').count()==0
        page.get_by_role('button',name='New EQ',exact=True).click()
        for width,height in [(1366,768),(1280,720),(1024,768)]:
            page.set_viewport_size({'width':width,'height':height})
            assert page.evaluate('document.documentElement.scrollHeight')<=height
            assert page.evaluate('document.documentElement.scrollWidth')<=width
            apply_box=page.locator('#eq-apply').bounding_box()
            assert apply_box['y']+apply_box['height']<height-20
            assert page.locator('.eq-analyzer').bounding_box()['x']<page.locator('.eq-editor').bounding_box()['x']
        folder=Path(__file__).resolve().parents[1]/'artifacts';folder.mkdir(exist_ok=True)
        page.set_viewport_size({'width':1366,'height':768});page.screenshot(path=str(folder/'eq-preset-dialog.png'))
        page.get_by_role('button',name='Cancel',exact=True).click()
        page.screenshot(path=str(folder/'eq-presets.png'))
        picker.click()
        page.screenshot(path=str(folder/'eq-preset-picker.png'))
        page.keyboard.press('Escape')
        page.get_by_role('button',name='Remove selected EQ',exact=True).click()
        page.wait_for_function("document.querySelectorAll('#eq-preset-options [role=option]').length===3")
        assert not store.presets and not errors,(store.presets,errors)
        assert writes==['music/eq-presets','music/eq-presets/remove']
        browser.close()
    print('Named EQ create/select/delete/reload, no enable switch, no light writes, laptop layouts passed.')


if __name__=='__main__':main()
