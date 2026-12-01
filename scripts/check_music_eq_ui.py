"""EQ-only writes, local drafts, live output graph and laptop layout checks with fake APIs."""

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
    state['settings'].update(power=True,mode='music',eq_weights=list(DEFAULT_WEIGHTS))
    state.update(connected=True,music_running=True,music_level=65,music_output_bands=[12,60,15,12,6,6,4],music_bands=[.02,.08,.03,.05,.01,.01,.005],music_raw_level=.1,music_weighted_level=weighted_level([.02,.08,.03,.05,.01,.01,.005]),feedback='Ready')
    patches,errors=[],[]
    def api(route):
        path=route.request.url.split('/api/')[-1]
        if route.request.method=='PATCH':
            assert path=='settings'
            patch=route.request.post_data_json
            assert set(patch)=={'eq_weights'},patch
            patches.append(patch)
            state['settings'].update(patch)
        else:
            assert route.request.method=='GET',route.request.url
        if path=='voice':
            data={'listening':False,'ready':False,'test_only':True,'phrases':[],'error':None}
        elif path=='voice/commands':
            data=CommandStore().snapshot()
        elif path=='music/eq-presets':
            data={'presets':[]}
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
        assert page.locator('#eq-bands input[type=range]').count()==7
        assert page.locator('#eq-weight-1').input_value()=='1.6'
        page.wait_for_function("document.querySelectorAll('.eq-graph-point')[1].dataset.value==='60.0%'")
        output_curve=page.locator('#eq-output-curve').get_attribute('d')
        page.locator('#eq-weight-1').fill('0')
        page.wait_for_function("!document.querySelector('#eq-preview-legend').hidden")
        assert page.locator('#eq-output-curve').get_attribute('d')==output_curve
        assert 'L 150 240.00' in page.locator('#eq-preview-curve').get_attribute('d')
        assert page.locator('#eq-preview-curve').get_attribute('d')!=output_curve
        assert not patches
        page.locator('#eq-apply').click()
        page.wait_for_function("document.querySelector('#eq-status').textContent==='Saved.'")
        assert len(patches)==1 and patches[0]['eq_weights'][1]==0
        assert page.evaluate('settings.brightness')==37
        assert page.evaluate('settings.mode')=='color'
        page.locator('#eq-weight-1').fill('2')
        page.locator('#eq-revert').click()
        assert page.locator('#eq-weight-1').input_value()=='0'
        page.get_by_role('combobox',name='Saved EQ',exact=True).click()
        page.get_by_role('option',name='Flat',exact=True).click()
        assert all(page.locator(f'#eq-weight-{i}').input_value()=='1' for i in range(7))
        assert len(patches)==1
        page.get_by_role('combobox',name='Saved EQ',exact=True).click()
        page.get_by_role('option',name='Beat',exact=True).click()
        page.locator('#eq-apply').click()
        page.wait_for_function("document.querySelector('#eq-status').textContent==='Saved.'")
        assert len(patches)==2 and state['settings']['eq_weights']==list(DEFAULT_WEIGHTS)
        page.reload()
        page.get_by_role('tab',name='Music EQ',exact=True).click()
        page.wait_for_function("document.querySelector('#eq-live').textContent==='Live'")
        assert page.locator('#eq-output-value').inner_text()=='65%'
        assert page.locator('#eq-output-area').get_attribute('d')
        assert page.locator('#eq-x-axis strong').all_text_contents()==['Sub','Bass','Low mid','Mid','Upper mid','Presence','Brilliance']
        assert page.locator('.eq-y-axis').inner_text().split()==['100','75','50','25','0']
        assert page.locator('.eq-graph-point').count()==7
        assert page.locator('#eq-graph-empty').is_hidden()
        assert page.locator('#eq-preview-legend').is_hidden()
        state['music_output_bands']=[10,32,8,5,3,3,1]
        page.wait_for_function("document.querySelectorAll('.eq-graph-point')[1].dataset.value==='32.0%'")
        assert 'L 150 163.20' in page.locator('#eq-output-curve').get_attribute('d')
        state['connected']=False
        page.wait_for_function("document.querySelector('#eq-live').textContent==='Idle'")
        assert page.locator('#eq-output-value').inner_text()=='0%'
        assert page.locator('#eq-output-curve').get_attribute('d').startswith('M 0 240.00')
        assert page.locator('#eq-graph-empty').is_visible()
        assert all(value=='0.0%' for value in page.locator('.eq-graph-point').evaluate_all('(points)=>points.map(point=>point.dataset.value)'))
        state['connected']=True
        state['music_output_bands']=[12,60,15,12,6,6,4]
        page.wait_for_function("document.querySelector('#eq-live').textContent==='Live'")
        for width,height in [(1366,768),(1280,720),(1440,900),(1024,768),(1280,600),(1024,576),(1280,480),(900,650)]:
            page.set_viewport_size({'width':width,'height':height})
            assert page.evaluate('document.documentElement.scrollHeight')<=height
            assert page.evaluate('document.documentElement.scrollWidth')<=width
            last_slider=page.locator('#eq-weight-6')
            slider_size=last_slider.bounding_box()
            last_slider.click(position={'x':slider_size['width']*.75,'y':slider_size['height']/2})
            assert float(last_slider.input_value())>2,(width,height,'last slider click blocked')
            assert page.locator('#eq-status').inner_text()=='Preview only.'
            box=page.locator('#eq-apply').bounding_box()
            assert box['y']+box['height']<height-20
            assert page.locator('.eq-plot').bounding_box()['height']>=60
            footer=page.locator('.eq-footer').bounding_box()
            bands_box=page.locator('#eq-bands').bounding_box()
            for i in range(7):
                slider=page.locator(f'#eq-weight-{i}')
                slider_box=slider.bounding_box()
                assert slider_box['y']+slider_box['height']<=footer['y']-2,(width,height,i,slider_box,footer)
                assert slider_box['y']>=bands_box['y'],(width,height,i)
                assert slider.evaluate('el=>{const r=el.getBoundingClientRect();return document.elementFromPoint(r.x+r.width*.5,r.y+r.height*.5)===el;}'),(width,height,i,'slider obscured')
            plot=page.locator('.eq-plot').bounding_box()
            x_axis=page.locator('.eq-x-axis').bounding_box()
            assert plot['y']+plot['height']<=x_axis['y']+1,(width,height,'axis overlaps plot')
            caption=page.locator('.eq-axis-caption').bounding_box()
            summary=page.locator('.eq-output-summary').bounding_box()
            assert x_axis['y']+x_axis['height']<=caption['y']+1,(width,height,'labels overlap caption')
            assert caption['y']+caption['height']<=summary['y']+1,(width,height,'caption overlaps level')
            # Both axes and the controls stay inside the shared two-panel frame.
            assert page.locator('.eq-x-axis').bounding_box()['width']>300
            page.locator('#eq-revert').click()
        page.set_viewport_size({'width':1366,'height':768})
        folder=Path(__file__).resolve().parents[1]/'artifacts'
        folder.mkdir(exist_ok=True)
        page.wait_for_timeout(500)
        page.screenshot(path=str(folder/'music-eq.png'))
        assert page.locator('#eq-enabled').count()==0
        assert page.locator('.eq-meter,.eq-response').count()==0
        page.locator('.eq-graph-point').nth(1).focus()
        assert page.locator('.eq-graph-point').nth(1).get_attribute('aria-label').endswith('60.0% output magnitude')
        # Pending edits show only the preview and are visibly distinct.
        page.locator('#eq-weight-3').fill('2')
        page.wait_for_function("!document.querySelector('#eq-preview-legend').hidden")
        page.screenshot(path=str(folder/'music-eq-preview.png'))
        # Stop receiving fresh telemetry: no stale graph activity is allowed.
        page.evaluate('liveMusic.receivedAt=performance.now()-5000')
        page.route('**/api/state',lambda route:route.abort())
        page.wait_for_function("document.querySelector('#eq-live').textContent==='Idle'")
        assert page.locator('#eq-output-curve').get_attribute('d').startswith('M 0 240.00')
        assert len(patches)==2 and not errors,(patches,errors)
        browser.close()
    print('EQ drafts, EQ-only Apply, pending light edits, presets, persisted reload, live output graph and laptop layouts passed.')


if __name__=='__main__':
    main()
