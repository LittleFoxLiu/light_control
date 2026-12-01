"""Persist temporary debug edits, exercise controls and check laptop layouts."""

import json
from pathlib import Path
import tempfile
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from apps.website.api import create_app
from led_control.audio.tuning import MusicTuningStore
from led_control.controller import LightController
from led_control.storage import SettingsStore
from tests.fakes import FakeMusic

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as folder:
        settings_file=Path(folder)/'settings.json'
        connector=AsyncMock()
        controller=LightController(connector,FakeMusic(),store=SettingsStore(settings_file),output_provider=lambda: [])
        writes,errors=[],[]
        with TestClient(create_app(controller)) as api,sync_playwright() as p:
            browser=p.chromium.launch()
            page=browser.new_page(viewport={'width':1366,'height':768})
            page.on('pageerror',lambda error:errors.append(str(error)))
            def route_api(route):
                request=route.request
                if request.method in ('POST','PATCH'):writes.append(request.url.split('/api/')[-1])
                kwargs={'json':request.post_data_json} if request.method in ('POST','PATCH') else {}
                response=api.request(request.method,'/api/'+request.url.split('/api/')[-1],headers={'X-Light-Control':'1'},**kwargs)
                route.fulfill(status=response.status_code,content_type='application/json',body=response.text)
            page.route('**/api/**',route_api)
            page.goto('http://127.0.0.1:8765')
            page.get_by_role('tab',name='Debug',exact=True).click()
            page.wait_for_function("!document.querySelector('#tuning-deadbands-6').disabled")
            assert page.locator('#tuning-band-rows tr').count()==7
            assert page.locator('#tuning-rise').input_value()=='6'
            page.get_by_role('spinbutton',name='Mids dead zone',exact=True).fill('4.5')
            page.get_by_role('spinbutton',name='Mids smoothing time',exact=True).fill('350')
            page.locator('#tuning-rise').fill('9');page.locator('#tuning-fall').fill('6')
            page.locator('#tuning-fft').fill('11')
            page.locator('#tuning-rounding').fill('1.1')
            assert page.locator('#tuning-fft-value').inner_text()=='2048'
            assert not writes
            path=Path(folder)/'music-tuning.json'
            assert not path.exists()
            # Unrelated unapplied light edits must survive a tuning save.
            page.get_by_role('tab',name='Light',exact=True).click()
            page.locator('#brightness').fill('37')
            page.get_by_role('tab',name='Debug',exact=True).click()
            assert page.locator('#tuning-rise').input_value()=='9'
            page.locator('#tuning-apply').click()
            page.wait_for_function("document.querySelector('#tuning-status').textContent==='Saved.'")
            assert writes==['music/tuning']
            assert page.evaluate('settings.brightness')==37
            loaded=MusicTuningStore(path).settings
            assert loaded.rise_step==9 and loaded.fall_step==6 and loaded.fft_size==2048
            assert loaded.deadbands[3]==4.5 and loaded.time_constants_ms[3]==350
            assert loaded.quantization_margin==1.1
            page.reload();page.get_by_role('tab',name='Debug',exact=True).click()
            page.wait_for_function("!document.querySelector('#tuning-deadbands-6').disabled")
            assert page.locator('#tuning-rise').input_value()=='9'
            assert page.locator('#tuning-fft-value').inner_text()=='2048'
            page.get_by_role('button',name='Defaults',exact=True).click()
            assert page.locator('#tuning-rise').input_value()=='6'
            assert page.locator('#tuning-fft-value').inner_text()=='4096'
            assert MusicTuningStore(path).settings==loaded
            page.locator('#tuning-revert').click()
            page.locator('#tuning-fft').focus();page.locator('#tuning-fft').press('ArrowRight')
            assert page.locator('#tuning-fft-value').inner_text()=='4096'
            page.locator('#tuning-revert').click()
            folder_out=ROOT/'artifacts';folder_out.mkdir(exist_ok=True)
            for width,height in [(1366,768),(1280,720),(1003,677),(1280,600),(1024,576),(1280,480)]:
                page.set_viewport_size({'width':width,'height':height})
                page.locator('#tuning-rise').fill('10')
                assert page.evaluate('document.documentElement.scrollHeight')<=height,(width,height)
                assert page.evaluate('document.documentElement.scrollWidth')<=width,(width,height)
                frame=page.locator('#tuning-page').bounding_box()
                for field in page.locator('#tuning-form input').all():
                    box=field.bounding_box()
                    assert box['y']>=frame['y'] and box['y']+box['height']<=frame['y']+frame['height'],(width,height,field.get_attribute('id'),box,frame)
                    assert field.evaluate('el=>{const r=el.getBoundingClientRect();return document.elementFromPoint(r.x+r.width*.5,r.y+r.height*.5)===el;}'),(width,height,field.get_attribute('id'))
                apply_box=page.locator('#tuning-apply').bounding_box()
                assert apply_box['y']+apply_box['height']<height-15
                rounding=page.locator('#tuning-rounding').bounding_box()
                live=page.locator('.tuning-live').bounding_box()
                assert rounding['y']+rounding['height']<=live['y'],(width,height,'overlap')
                if height in (768,576,480):page.screenshot(path=str(folder_out/f'tuning-{width}-{height}.png'))
                page.locator('#tuning-revert').click()
            assert writes==['music/tuning'] and not errors,(writes,errors)
            assert not settings_file.exists()
            connector.assert_not_awaited()
            assert json.loads(path.read_text())['version']==1
            browser.close()
    print('Debug caps, band filters, FFT samples, persistence/reload, draft safety, defaults/revert, keyboard access and short laptop layouts passed.')


if __name__=='__main__':main()
