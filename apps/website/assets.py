"""Keep each browser page paired with the exact CSS and JavaScript it needs."""

import hashlib
import json
from led_control.audio.bands import band_metadata
from pathlib import Path
import re

ASSET_URL = re.compile(r"/static/[a-zA-Z0-9_./-]+\.(?:css|js)(?=[\"'])")


def render_index(directory: Path):
    html = (directory / "index.html").read_text(encoding="utf-8")
    html = html.replace("__MUSIC_BAND_CONFIG__", json.dumps(band_metadata()))
    versions = {}

    def versioned(match):
        url = match.group()
        if url not in versions:
            asset = directory / url.removeprefix("/static/")
            versions[url] = hashlib.sha256(asset.read_bytes()).hexdigest()[:16]
        return url + "?v=" + versions[url]

    return ASSET_URL.sub(versioned, html)
