"""Named EQ presets persist independently from the active light configuration."""

import tempfile
from pathlib import Path
import unittest
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient
from led_control.audio.presets import EQPresets
from led_control.controller import LightController
from apps.website.api import create_app
from tests.fakes import FakeMusic


class PresetTests(unittest.TestCase):
    def test_round_trip_and_remove(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'eq.json'
            store=EQPresets(path)
            store.add('My bass',[2,3,1,.2,.4,.4,.7])
            restored=EQPresets(path)
            self.assertEqual(restored.presets,store.presets)
            restored.remove(restored.presets[0]['id'])
            self.assertEqual(EQPresets(path).presets,[])

    def test_invalid_duplicate_names_and_bad_weights(self):
        store=EQPresets()
        store.add('Bass',[1]*7)
        for name,weights in [(' bass ',[1]*7),('',[1]*7),('bad\nname',[1]*7),('x',[4]*7),('x',[1]*5)]:
            with self.assertRaises(ValueError):store.add(name,weights)
        self.assertEqual(len(store.presets),1)

    def test_api_never_changes_light_or_eq_enable_state(self):
        connector=AsyncMock()
        controller=LightController(connector,FakeMusic())
        original=controller.settings
        headers={'X-Light-Control':'1'}
        with TestClient(create_app(controller)) as client:
            payload={'name':'Evening','weights':[1,2,1,.3,.4,.4,.5]}
            self.assertEqual(client.post('/api/music/eq-presets',json=payload).status_code,403)
            response=client.post('/api/music/eq-presets',json=payload,headers=headers)
            self.assertEqual(response.status_code,200,response.text)
            row=response.json()['presets'][0]
            self.assertEqual(client.get('/api/music/eq-presets').json()['presets'],[row])
            self.assertEqual(client.post('/api/music/eq-presets',json=payload,headers=headers).status_code,422)
            self.assertEqual(client.post('/api/music/eq-presets/remove',json={'id':row['id']},headers=headers).status_code,200)
            self.assertEqual(client.post('/api/music/eq-presets/remove',json={'id':row['id']},headers=headers).status_code,404)
            self.assertEqual(controller.settings,original)
            connector.assert_not_awaited()
