"""Durable music tuning, validation, live application and FFT-size selection."""

import asyncio
from dataclasses import asdict
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import numpy as np
from fastapi.testclient import TestClient

from apps.website.api import create_app
from led_control.audio.capture import LoopbackCapture
from led_control.audio.equalizer import BandAnalyzer
from led_control.audio.smoothing import MusicSmoother
from led_control.audio.tuning import FFT_SIZES, MusicTuning, MusicTuningStore
from led_control.controller import LightController
from led_control.music import MusicOutput
from led_control.protocol import decode_command, encrypt_command, rhythm_command
from led_control.config import RHYTHM_CHAR
from led_control.storage import SettingsStore
from tests.fakes import FakeMusic
from tests.test_music_output import FakeClient, FakeSource


class TuningTests(unittest.TestCase):
    def test_saved_tuning_loads_in_core_without_any_website(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'music-tuning.json'
            store = MusicTuningStore(path)
            expected = store.update({'rise_step':3,'fall_step':2,'deadbands':[1]*7,
                                     'time_constants_ms':[0,10,20,30,40,40,50],'fft_size':1024})
            self.assertEqual(MusicTuningStore(path).settings,expected)
            # Persistence is wired into the core controller, not the debug routes.
            core = LightController(store=SettingsStore(Path(folder)/'settings.json'))
            self.assertEqual(core.music.tuning_store.settings,expected)
            self.assertEqual(json.loads(path.read_text())['settings']['fft_size'],1024)

    def test_failed_save_preserves_previous_file_and_live_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            store = MusicTuningStore(Path(folder)/'music-tuning.json')
            before = store.update({'rise_step':3})
            with patch('led_control.audio.tuning.os.replace',side_effect=OSError('Disk error')):
                with self.assertRaises(OSError):store.update({'rise_step':8})
            self.assertEqual(store.settings,before)
            self.assertEqual(MusicTuningStore(store.path).settings,before)
            self.assertEqual(list(Path(folder).glob('*.tmp')),[])

    def test_invalid_tuning_is_rejected(self):
        for change in [{'rise_step':0},{'fall_step':True},{'rise_step':2.5},
                       {'deadbands':[1]*5},{'deadbands':[float('nan')]*7},
                       {'time_constants_ms':[-1]*7},{'time_constants_ms':[True]*7},
                       {'fft_size':3000},{'fft_size':True},{'quantization_margin':6}]:
            with self.subTest(change=change),self.assertRaises(ValueError):MusicTuning(**change)

    def test_custom_caps_and_dead_zones_affect_signal(self):
        tuning = MusicTuning(rise_step=2,fall_step=1,deadbands=(0,)*7,time_constants_ms=(0,)*7)
        smoother = MusicSmoother(tuning)
        levels = [smoother.update((0,.2,0,0,0,0,0),.1,weights=(1,)*7) for _ in range(6)]
        self.assertEqual(levels,[3,5,7,9,11,13])
        self.assertEqual(smoother.update((0,)*7,.1),12)

    def test_all_fft_sizes_preserve_rms_and_frequency_band(self):
        for size in FFT_SIZES:
            frequency = round(1000*size/48000)*48000/size
            audio = .15*np.sin(2*np.pi*frequency*np.arange(size)/48000)
            bands = BandAnalyzer(size=size).update(audio)
            self.assertEqual(int(np.argmax(bands)),3)
            self.assertAlmostEqual(float(np.linalg.norm(bands)),.15/np.sqrt(2),places=5)

    def test_api_saves_without_connecting_or_changing_light_profile(self):
        connect = AsyncMock()
        controller = LightController(connect,FakeMusic())
        before = controller.settings
        with TestClient(create_app(controller)) as client:
            self.assertEqual(client.patch('/api/music/tuning',json={'rise_step':3}).status_code,403)
            for change in [{'rise_step':0},{'fft_size':3000},{'deadbands':[True]*7},
                           {'fft_size':None},{'quantization_margin':True},{'surprise':1}]:
                self.assertEqual(client.patch('/api/music/tuning',json=change,
                                 headers={'X-Light-Control':'1'}).status_code,422,change)
            result = client.patch('/api/music/tuning',json={'rise_step':3,'fft_size':1024},
                                  headers={'X-Light-Control':'1'})
            self.assertEqual(result.status_code,200)
            self.assertEqual(result.json()['settings']['rise_step'],3)
            self.assertEqual(result.json()['settings']['fft_size'],1024)
            self.assertEqual(controller.settings,before)
            connect.assert_not_awaited()
            self.assertEqual(result.json()['defaults'],json.loads(json.dumps(asdict(MusicTuning()))))


class LiveTuningTests(unittest.IsolatedAsyncioTestCase):
    async def test_tuning_changes_without_restarting_capture_or_bluetooth(self):
        class Source(FakeSource):
            def __init__(self,device):
                super().__init__(device)
                self.sizes=[]
                self.starts=0
            def set_fft_size(self,size):
                if not self.sizes or self.sizes[-1]!=size:self.sizes.append(size)
            async def start(self):self.starts+=1
            def level(self):return .2

        store = MusicTuningStore()
        store.update({'rise_step':1})
        music = MusicOutput(rhythm_command,encrypt_command(bytes([5])+b'STOPR'),Source,tuning_store=store)
        client = FakeClient()
        try:
            await music.start(client)
            source = music.source
            await asyncio.sleep(.12)
            split = len(client.writes)
            store.update({'rise_step':3,'fft_size':1024})
            await asyncio.sleep(.15)
            levels = [decode_command(w[2])[2] for w in client.writes[split:] if w[1]==RHYTHM_CHAR]
            self.assertTrue(any(b-a==3 for a,b in zip(levels,levels[1:])))
            self.assertEqual(source.sizes,[4096,1024])
            self.assertEqual(source.starts,1)
            self.assertIs(music.source,source)
        finally:await music.stop()

    async def test_fft_selector_updates_shared_capture_control_without_starting_it(self):
        capture = LoopbackCapture()
        try:
            capture.set_fft_size(8192)
            self.assertEqual(capture.fft_size.value,8192)
            self.assertIsNone(capture.process.pid)
            with self.assertRaises(ValueError):capture.set_fft_size(6000)
            self.assertEqual(capture.fft_size.value,8192)
        finally:await capture.close()
