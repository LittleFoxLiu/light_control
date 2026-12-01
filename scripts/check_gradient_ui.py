"""Click Gradient through the real API/controller with simulated BLE writes."""

from pathlib import Path
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from apps.website.api import create_app
from led_control.controller import LightController
from led_control.models import LightSettings
from led_control.protocol import decode_command
from tests.fakes import FakeLight, FakeMusic
from tests.test_gradient import EXPECTED, uploaded_colors


def main():
    light = FakeLight()
    controller = LightController(AsyncMock(return_value=light), FakeMusic(),
                                 initial=LightSettings(power=True), output_provider=lambda: [])
    errors = []
    with TestClient(create_app(controller)) as api, sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width':1280,'height':600})
        page.on('pageerror', lambda error: errors.append(str(error)))

        def route_api(route):
            request = route.request
            path = '/api/' + request.url.split('/api/')[-1]
            kwargs = {'json':request.post_data_json} if request.method in ('POST','PATCH') else {}
            response = api.request(request.method, path, headers={'X-Light-Control':'1'}, **kwargs)
            route.fulfill(status=response.status_code, content_type='application/json', body=response.text)

        page.route('**/api/**', route_api)
        page.goto('http://127.0.0.1:8765')
        page.wait_for_function('applied.power===true')
        page.get_by_role('tab',name='Motion',exact=True).click()
        page.locator('#effect').select_option(label='Gradient')
        page.locator('#native-color').fill('#ff0000')
        page.get_by_role('button',name='Edit second color',exact=True).click()
        page.locator('#native-color').fill('#0000ff')
        page.locator('#brightness').fill('100')
        assert page.locator('#motion-speed').is_hidden()
        assert page.get_by_role('switch',name='Reverse colors',exact=True).is_visible()
        assert not light.writes
        pixels = page.evaluate('LightPreview.frame(settings,0,0,140)')
        assert pixels == page.evaluate('LightPreview.frame(settings,99,0,140)')
        assert [tuple(pixels[i*20]) for i in range(7)] == list(EXPECTED)
        assert len({tuple(pixel) for pixel in pixels}) == 7
        page.locator('#apply').click()
        page.wait_for_function("applied.mode==='motion' && applied.effect===7 && !sending")
        assert uploaded_colors(light) == EXPECTED
        assert decode_command(light.writes[0][1])[1:5] == b'MULT'
        assert len(light.writes) == 3
        folder = Path(__file__).resolve().parents[1]/'artifacts'
        folder.mkdir(exist_ok=True)
        page.screenshot(path=str(folder/'gradient.png'))
        light.writes.clear()
        page.get_by_role('switch',name='Reverse colors',exact=True).click()
        assert not light.writes
        page.locator('#apply').click()
        page.wait_for_function('applied.reverse===true && !sending')
        assert uploaded_colors(light) == EXPECTED[::-1]
        light.writes.clear()
        page.locator('#effect').select_option(label='Rotate')
        assert page.locator('#motion-speed').is_visible()
        page.locator('#apply').click()
        page.wait_for_function('applied.effect===1 && !sending')
        assert len(light.writes) == 1
        assert decode_command(light.writes[0][1])[1:6] == b'SGLS'+bytes([1])
        page.get_by_role('tab',name='Voice commands',exact=True).click()
        page.locator('#command-kind').select_option('motion')
        page.locator('#command-effect').select_option(label='Gradient')
        assert page.locator('#command-speed-field').is_hidden()
        page.locator('#command-effect').select_option(label='Rotate')
        assert page.locator('#command-speed-field').is_visible()
        assert not errors,errors
        browser.close()
    print('Gradient clicks use MULT and seven blended colors; Rotate uses SGLS/1. Reverse, stationary preview, draft safety and voice editor passed.')


if __name__=='__main__':
    main()
