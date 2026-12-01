"""Warm an obsolete browser cache, then verify normal reload loads a complete EQ."""

from pathlib import Path
import socket
import re
import threading
import time

from fastapi.responses import HTMLResponse, Response
from playwright.sync_api import sync_playwright
import uvicorn

from apps.website.api import create_app
from apps.website.assets import render_index
from led_control.controller import LightController
from led_control.models import LightSettings
from tests.fakes import FakeLight, FakeMusic

ROOT = Path(__file__).resolve().parents[1]


def main():
    music = FakeMusic()
    music.running, music.last_amplitude = True, 65
    music.last_output_bands = (12,60,15,12,6,6,4)
    controller = LightController(music=music, initial=LightSettings(power=True,mode='music'),
                                 output_provider=lambda: [])
    controller.client = FakeLight()
    app = create_app(controller)
    old_page = [True]
    old_css = (ROOT/'web/style.css').read_text().split('/* Music EQ follows')[0]
    old_css += '.eq-new-button svg,.eq-preset-icon{width:100px;height:100px}'
    old_js = """(()=>{const row=document.createElement('input');row.type='range';
        document.getElementById('eq-bands').append(row);
        document.getElementById('eq-spectrum').append(document.createElement('div'));})();"""

    @app.middleware('http')
    async def legacy_cache(request, call_next):
        path = request.url.path
        if path=='/' and old_page[0]:
            return HTMLResponse(re.sub(r'\?v=[0-9a-f]{16}', '', render_index(ROOT/'web')),headers={'Cache-Control':'no-store'})
        if not request.url.query and path in ('/static/style.css','/static/music/eq.js'):
            return Response(old_css if path.endswith('.css') else old_js,
                            media_type='text/css' if path.endswith('.css') else 'text/javascript',
                            headers={'Cache-Control':'public, max-age=31536000'})
        return await call_next(request)

    sock = socket.socket()
    sock.bind(('127.0.0.1',0))
    port = sock.getsockname()[1]
    config = uvicorn.Config(app,log_level='error',access_log=False)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
    thread.start()
    try:
        deadline = time.monotonic()+5
        while not server.started:
            if time.monotonic()>deadline:raise RuntimeError('Test server did not start')
            time.sleep(.01)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(viewport={'width':1003,'height':677},device_scale_factor=1.25)
            page = context.new_page()
            errors = []
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{port}')
            page.get_by_role('tab',name='Music EQ',exact=True).click()
            assert page.locator('#eq-bands input').count()==1
            assert any('append' in error for error in errors),errors
            # Ordinary reload; keep the same browser context and cached assets.
            errors.clear()
            old_page[0] = False
            page.reload()
            page.get_by_role('tab',name='Music EQ',exact=True).click()
            page.wait_for_function("document.querySelectorAll('#eq-bands input').length===7")
            assert not errors,errors
            assert page.locator('.eq-preset-icon').bounding_box()['width']==17
            assert page.locator('#eq-new svg').bounding_box()['width']==14
            assert page.locator('.eq-plot').bounding_box()['height']>100
            assert page.locator('#eq-output-curve').get_attribute('d')
            assert page.evaluate('document.documentElement.scrollHeight')<=677
            last = page.locator('#eq-weight-6')
            last.click()
            assert page.locator('#eq-apply').is_enabled()
            folder = ROOT/'artifacts'
            folder.mkdir(exist_ok=True)
            page.screenshot(path=str(folder/'eq-cache-fixed.png'))
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        sock.close()
    print('Obsolete cached CSS/JS reproduced; ordinary reload fetched versioned assets and restored all seven EQ controls at 125% scaling.')


if __name__=='__main__':
    main()
