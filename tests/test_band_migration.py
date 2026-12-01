"""Seven conventional bands preserve legacy profiles, presets and music tuning."""

from dataclasses import asdict
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from apps.website.assets import render_index
from led_control.audio.bands import BAND_COUNT, BAND_EDGES, band_metadata, migrate_legacy_bands
from led_control.audio.equalizer import BandAnalyzer, weighted_level
from led_control.audio.presets import EQPresets
from led_control.audio.tuning import MusicTuningStore
from led_control.models import LightSettings
from led_control.storage import SettingsStore
from led_control.voice.custom import CommandStore


class BandMigrationTests(unittest.TestCase):
    def test_legacy_settings_keep_power_gain_and_band_preferences(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'settings.json'
            profile=asdict(LightSettings(power=True,mode='music',gain=3.5))
            profile['eq_weights']=[1,2,.8,.3,.4,.6]
            path.write_text(json.dumps({'version':1,'settings':profile}))
            store=SettingsStore(path)
            loaded=store.load()
            self.assertEqual(loaded.eq_weights,(1,2,.8,.3,.4,.4,.6))
            self.assertTrue(loaded.power)
            self.assertEqual((loaded.mode,loaded.gain),('music',3.5))
            store.save(loaded)
            self.assertEqual(store.load(),loaded)

    def test_legacy_tuning_keeps_user_caps_fft_and_split_band_values(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'music-tuning.json'
            path.write_text(json.dumps({'version':1,'settings':{
                'rise_step':5,'fall_step':6,'fft_size':8192,'quantization_margin':1.25,
                'deadbands':[.5,.8,2,3,4,.7],'time_constants_ms':[10,20,100,200,300,40]}}))
            store=MusicTuningStore(path)
            self.assertEqual(store.settings.deadbands,(.5,.8,2,3,4,4,.7))
            self.assertEqual(store.settings.time_constants_ms,(10,20,100,200,300,300,40))
            self.assertEqual((store.settings.rise_step,store.settings.fall_step,store.settings.fft_size),(5,6,8192))
            store.update({})
            self.assertEqual(MusicTuningStore(path).settings,store.settings)

    def test_legacy_named_presets_and_voice_presets_survive(self):
        with tempfile.TemporaryDirectory() as folder:
            eq_path=Path(folder)/'eq-presets.json'
            old=[1,2,.8,.3,.4,.6]
            eq_path.write_text(json.dumps([{'id':'0'*32,'name':'My beat','weights':old}]))
            presets=EQPresets(eq_path)
            self.assertEqual(presets.presets[0]['name'],'My beat')
            self.assertEqual(presets.presets[0]['weights'],[1,2,.8,.3,.4,.4,.6])
            voice_path=Path(folder)/'voice.json'
            voice_path.write_text(json.dumps({'version':2,'commands':[{'keyword':'bass time','settings':{'mode':'music','eq_weights':old}}],'removed_defaults':[]}))
            commands=CommandStore(voice_path)
            self.assertEqual(commands.custom['bass time']['eq_weights'],[1,2,.8,.3,.4,.4,.6])
            self.assertEqual(migrate_legacy_bands(migrate_legacy_bands(old)),migrate_legacy_bands(old))

    def test_split_gains_preserve_root_sum_square_energy(self):
        old_gain=[1.8,1.6,.8,.35,.45,.7]
        gains=migrate_legacy_bands(old_gain)
        lower,upper=.06,.08
        expected=.45*np.hypot(lower,upper)
        self.assertAlmostEqual(weighted_level((0,0,0,0,lower,upper,0),gains),expected)

    def test_frequency_mask_partition_has_correct_edges_and_no_overlap(self):
        analyzer=BandAnalyzer(size=48000)
        self.assertEqual(BAND_EDGES,(20,60,250,500,2000,4000,6000,20000))
        coverage=np.sum(analyzer.masks,axis=0)
        self.assertTrue(np.all(coverage[20:20001]==1))
        self.assertTrue(np.all(coverage[:20]==0))
        self.assertTrue(np.all(coverage[20001:]==0))
        for i,edge in enumerate(BAND_EDGES[:-1]):self.assertTrue(analyzer.masks[i][edge])

    def test_tones_land_in_new_bands_and_ultrasonic_content_is_excluded(self):
        n=48000
        for index,frequency in enumerate([40,70,375,1000,3000,5000,18000]):
            samples=.2*np.sin(2*np.pi*frequency*np.arange(n)/48000)
            bands=BandAnalyzer(size=n).update(samples)
            self.assertEqual(len(bands),BAND_COUNT)
            self.assertEqual(int(np.argmax(bands)),index)
            self.assertAlmostEqual(bands[index],.2/np.sqrt(2),places=5)
        excluded=.2*np.sin(2*np.pi*21000*np.arange(n)/48000)
        self.assertLess(np.linalg.norm(BandAnalyzer(size=n).update(excluded)),1e-7)

    def test_browser_band_definition_is_generated_from_core(self):
        root=Path(__file__).resolve().parents[1]
        html=render_index(root/'web')
        marker='<script id="music-band-config" type="application/json">'
        configuration=json.loads(html.split(marker)[1].split('</script>')[0])
        self.assertEqual(configuration,json.loads(json.dumps(band_metadata())))
        self.assertEqual(configuration['count'],7)
