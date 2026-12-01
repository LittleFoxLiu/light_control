"""A newly loaded page must never reuse incompatible cached CSS or scripts."""

import hashlib
from pathlib import Path
import re
import tempfile
import unittest

from fastapi.testclient import TestClient
from apps.website.api import create_app
from apps.website.assets import render_index
from led_control.controller import LightController
from tests.fakes import FakeMusic


class AssetTests(unittest.TestCase):
    def test_changed_contents_get_new_urls_and_unchanged_assets_keep_theirs(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'index.html').write_text('<link href="/static/style.css"><script src="/static/app.js"></script>')
            (root/'style.css').write_text('body{color:red}')
            (root/'app.js').write_text('window.version=1;')
            first = render_index(root)
            (root/'style.css').write_text('body{color:tan}')
            second = render_index(root)
            self.assertNotEqual(first.split('><')[0], second.split('><')[0])
            self.assertEqual(first.split('><')[1], second.split('><')[1])
            (root/'app.js').write_text('window.version=2;')
            self.assertNotEqual(render_index(root).split('><')[1], second.split('><')[1])

    def test_page_versions_all_scripts_and_css_and_revalidates_static_assets(self):
        controller = LightController(music=FakeMusic())
        with TestClient(create_app(controller)) as client:
            response = client.get('/')
            self.assertEqual(response.headers['cache-control'], 'no-store')
            urls = re.findall(r'(?:src|href)="(/static/[^" ]+\.(?:js|css)\?v=[0-9a-f]{16})"', response.text)
            self.assertGreaterEqual(len(urls), 6)
            for url in urls:
                asset = client.get(url)
                self.assertEqual(asset.status_code, 200)
                self.assertIn('no-cache', asset.headers['cache-control'])
                self.assertEqual(url.split('?v=')[1], hashlib.sha256(asset.content).hexdigest()[:16])
                cached = client.get(url, headers={'If-None-Match':asset.headers['etag']})
                self.assertEqual(cached.status_code, 304)
                self.assertIn('must-revalidate', cached.headers['cache-control'])
