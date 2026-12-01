"""Device-decibel system-volume normalization before RMS, FFT and optional music EQ."""

import unittest
import numpy as np
from led_control.audio.volume import compensation_gain, normalize_playback
from led_control.audio.equalizer import BandAnalyzer, weighted_level
from led_control.audio.levels import audio_level, amplitude


class CompensationTests(unittest.TestCase):
    def test_device_decibel_examples(self):
        for level_db, gain in [(0,1),(-6.020599913,2),(-20,10),(-40,100),(-80,10000)]:
            self.assertAlmostEqual(compensation_gain(level_db),gain,places=6)
        # Maximum need not be 0 dB: 100% means the device's own maximum.
        self.assertAlmostEqual(compensation_gain(6,12),10**(6/20))
        self.assertEqual(compensation_gain(12,12),1)

    def test_muted_zero_slider_invalid_and_extreme_gain(self):
        self.assertEqual(compensation_gain(-10,muted=True),0)
        self.assertEqual(compensation_gain(-96,silent=True),0)
        self.assertEqual(compensation_gain(float('nan')),0)
        self.assertEqual(compensation_gain(-5,float('inf')),0)
        self.assertEqual(compensation_gain(-1000),10000)

    def test_rms_and_all_fft_bands_remain_equal_at_real_amplitude_attenuations(self):
        t=np.arange(4096)/48000
        original=.07*np.sin(2*np.pi*140.625*t)+.03*np.sin(2*np.pi*1007.8125*t)
        stereo=np.column_stack((original,-original))
        expected=BandAnalyzer().update(stereo)
        for maximum_db in (0,6,12):
            for reduction_db in (0,3,6,12,20,40,60):
                with self.subTest(maximum_db=maximum_db,reduction_db=reduction_db):
                    attenuation=10**(-reduction_db/20)
                    captured=stereo*attenuation
                    normalized=normalize_playback(captured,maximum_db-reduction_db,maximum_db)
                    np.testing.assert_allclose(normalized,stereo,atol=1e-12)
                    np.testing.assert_allclose(BandAnalyzer().update(normalized),expected,atol=1e-12)
                    self.assertAlmostEqual(audio_level(normalized),audio_level(stereo))
                    self.assertEqual(amplitude(weighted_level(BandAnalyzer().update(normalized))),amplitude(weighted_level(expected)))
                    np.testing.assert_allclose(captured,stereo*attenuation)

    def test_mute_is_silent_and_analysis_never_clips_recovered_samples(self):
        samples=np.array([[.9,-.9]])
        np.testing.assert_array_equal(normalize_playback(samples,-6,muted=True),np.zeros_like(samples))
        self.assertAlmostEqual(normalize_playback(samples,-6.020599913)[0,0],1.8,places=6)
