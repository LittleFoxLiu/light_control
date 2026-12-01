"""FFT calibration, frequency isolation, weighting and live music integration."""

import asyncio
import tempfile
from pathlib import Path
import unittest
from unittest.mock import AsyncMock
import numpy as np
from fastapi.testclient import TestClient
from apps.website.api import create_app
from led_control.audio.equalizer import BandAnalyzer, DEFAULT_WEIGHTS, weighted_level
from led_control.controller import LightController
from led_control.models import LightSettings
from led_control.music import MusicOutput
from led_control.protocol import rhythm_command, encrypt_command, decode_command
from led_control.config import RHYTHM_CHAR
from led_control.storage import SettingsStore
from tests.fakes import FakeMusic
from tests.test_music_output import FakeClient


class FFTTests(unittest.TestCase):
    def tone(self, frequency, amplitude=.2):
        return amplitude*np.sin(2*np.pi*frequency*np.arange(4096)/48000)

    def test_each_tone_lands_in_its_band_with_correct_rms(self):
        for index, frequency in enumerate([46.875, 140.625, 375, 1007.8125, 3000, 5003.90625, 9996.09375]):
            with self.subTest(frequency=frequency):
                bands = BandAnalyzer().update(self.tone(frequency))
                self.assertEqual(int(np.argmax(bands)), index)
                self.assertAlmostEqual(bands[index], .2/np.sqrt(2), places=5)
                self.assertAlmostEqual(weighted_level(bands, [1]*7), .2/np.sqrt(2), places=5)

    def test_stereo_opposite_phase_does_not_cancel(self):
        tone = self.tone(140.625)
        mono = BandAnalyzer().update(tone)
        stereo = BandAnalyzer().update(np.column_stack((tone, -tone)))
        np.testing.assert_allclose(mono, stereo, atol=1e-12)

    def test_beat_default_emphasizes_bass_and_reduces_midrange(self):
        bass = weighted_level(BandAnalyzer().update(self.tone(140.625)))
        mid = weighted_level(BandAnalyzer().update(self.tone(1007.8125)))
        self.assertGreater(bass, mid*4)
        self.assertAlmostEqual(mid/(.2/np.sqrt(2)), DEFAULT_WEIGHTS[3], places=5)

    def test_weighted_mix_matches_root_sum_square_and_zero_weights(self):
        audio = self.tone(140.625, .1)+self.tone(1007.8125, .1)
        bands = BandAnalyzer().update(audio)
        self.assertAlmostEqual(weighted_level(bands), np.sqrt((.1/np.sqrt(2)*1.6)**2+(.1/np.sqrt(2)*.35)**2), places=5)
        self.assertEqual(weighted_level(bands, [0]*7), 0)
        self.assertEqual(weighted_level(BandAnalyzer().update(np.zeros((960, 2)))), 0)

    def test_rolling_blocks_match_one_full_window(self):
        audio = self.tone(1007.8125)
        analyzer = BandAnalyzer()
        for offset in range(0, len(audio), 960):
            result = analyzer.update(audio[offset:offset+960])
        np.testing.assert_allclose(result, BandAnalyzer().update(audio), atol=1e-12)

    def test_weights_validation_and_profile_persistence(self):
        for weights in ([1]*5, [True]*7, [float('nan')]*7, [-1]*7, [4]*7):
            with self.assertRaises(ValueError):
                LightSettings(eq_weights=weights)
        with tempfile.TemporaryDirectory() as folder:
            store = SettingsStore(Path(folder)/'settings.json')
            expected = LightSettings(power=True, eq_weights=[0,.5,1,1.5,2,2,3])
            store.save(expected)
            self.assertEqual(store.load(), expected)

    def test_legacy_enable_switch_is_migrated_without_losing_weights(self):
        import json
        from dataclasses import asdict
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'settings.json'
            expected = LightSettings(power=True, eq_weights=[1,2,1,.3,.4,.4,.5])
            profile = asdict(expected)
            profile['eq_enabled'] = False
            path.write_text(json.dumps({'version':1,'settings':profile}))
            self.assertEqual(SettingsStore(path).load(), expected)


class MusicEQTests(unittest.IsolatedAsyncioTestCase):
    async def test_weights_change_live_output_without_restarting_capture(self):
        class Source:
            def __init__(self, device): self.starts=0; self.closed=False
            async def start(self): self.starts+=1
            def spectrum(self): return .1, (0,.1,0,0,0,0,0)
            async def close(self): self.closed=True
        client=FakeClient()
        music=MusicOutput(rhythm_command, encrypt_command(bytes([5])+b'STOPR'), Source)
        music.eq_weights=(0,)*7
        await music.start(client)
        source=music.source
        await asyncio.sleep(.10)
        first=[decode_command(w[2])[2] for w in client.writes if w[1]==RHYTHM_CHAR]
        self.assertTrue(all(value==1 for value in first))
        music.eq_weights=(0,2,0,0,0,0,0)
        await asyncio.sleep(.18)
        self.assertGreater(music.last_amplitude, 10)
        self.assertAlmostEqual(music.last_weighted, .2)
        music.eq_weights=(1,)*7
        await asyncio.sleep(.06)
        self.assertAlmostEqual(music.last_weighted,.1)
        self.assertEqual(music.eq_weights,(1,)*7)
        self.assertEqual(source.starts, 1)
        self.assertIs(music.source, source)
        await music.stop()
        self.assertTrue(source.closed)


class EqApiTests(unittest.TestCase):
    def test_eq_only_patch_saves_without_connecting_or_restarting_music(self):
        connector=AsyncMock()
        music=FakeMusic()
        music.stop=AsyncMock()
        controller=LightController(connector, music)
        with TestClient(create_app(controller)) as client:
            response=client.patch('/api/settings',json={'eq_weights':[0,1,2,3,1,1,0]},headers={'X-Light-Control':'1'})
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['settings']['eq_weights'],[0,1,2,3,1,1,0])
            connector.assert_not_awaited()
            music.stop.assert_not_awaited()
            for weights in ([1]*5,[True]*7,[4]*7,[-1]*7):
                bad=client.patch('/api/settings',json={'eq_weights':weights},headers={'X-Light-Control':'1'})
                self.assertEqual(bad.status_code,422,bad.text)
