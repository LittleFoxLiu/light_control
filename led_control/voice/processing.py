"""Bounded microphone conditioning and silence endpointing for short commands.

Noise estimates stay in RAM. This is conservative stationary-noise reduction,
not speech separation or acoustic echo cancellation.
"""

import json
import math

import numpy as np

SAMPLE_RATE = 16000
BLOCK_FRAMES = 320  # 20 ms; also the STFT hop, with 20 ms lookahead.


class MicrophoneConditioner:
    def __init__(self, calibration, *, max_gain=6.0, noise_reduction=True):
        calibration = np.asarray(calibration, dtype=np.float64)
        if calibration.ndim == 1:
            calibration = calibration[:, None]
        if (
            calibration.ndim != 2
            or len(calibration) < 2 * BLOCK_FRAMES
            or not calibration.shape[1]
            or not np.isfinite(calibration).all()
        ):
            raise ValueError(
                "Noise calibration needs at least 40 ms of finite microphone audio."
            )
        centered = calibration - np.mean(calibration, axis=0)
        # A percentile is less sensitive than a mean to clicks during startup.
        frames = centered[: len(centered) // BLOCK_FRAMES * BLOCK_FRAMES]
        frames = frames.reshape(-1, BLOCK_FRAMES, calibration.shape[1])
        self.channel_noise = np.maximum(
            np.percentile(np.sqrt(np.mean(frames**2, axis=1)), 25, axis=0), 1e-5
        )
        self.max_gain = max_gain
        self.noise_reduction = noise_reduction
        self.gain = 1.0
        self.channel = None
        self.quiet_blocks = 20
        self.previous_input = np.zeros(calibration.shape[1])
        self.previous_output = np.zeros(calibration.shape[1])
        self.previous_frame = np.zeros(BLOCK_FRAMES)
        self.overlap = np.zeros(BLOCK_FRAMES)
        self.window = np.sin(
            np.pi * (np.arange(BLOCK_FRAMES * 2) + 0.5) / (BLOCK_FRAMES * 2)
        )
        spectra = []
        for offset in range(0, len(centered) - 2 * BLOCK_FRAMES + 1, BLOCK_FRAMES):
            spectra.append(
                abs(
                    np.fft.rfft(
                        centered[offset : offset + 2 * BLOCK_FRAMES]
                        * self.window[:, None],
                        axis=0,
                    )
                )
                ** 2
            )
        self.noise_power = np.percentile(spectra, 25, axis=0)
        self.spectral_gain = np.ones(self.noise_power.shape[0])
        self.noise_rms = np.minimum(self.channel_noise.copy(), 0.01)

    def process(self, block):
        block = np.nan_to_num(
            np.asarray(block, dtype=np.float64), nan=0, posinf=0, neginf=0
        )
        if block.ndim == 1:
            block = block[:, None]
        if block.shape != (BLOCK_FRAMES, len(self.channel_noise)):
            raise ValueError("Microphone audio channel count or block size changed.")
        # Avoid cancelling antiphase channels or halving an active channel with
        # a silent channel. Prefer the strongest signal relative to its noise.
        levels = np.sqrt(np.mean((block - block.mean(axis=0)) ** 2, axis=0))
        if self.channel is None or self.quiet_blocks >= 20:
            self.channel = int(np.argmax(levels / self.channel_noise))
        channel = self.channel
        filtered_channels = np.empty_like(block)
        pole = math.exp(-2 * math.pi * 80 / SAMPLE_RATE)
        for index, sample in enumerate(block):
            value = sample - self.previous_input + pole * self.previous_output
            self.previous_input, self.previous_output = sample, value
            filtered_channels[index] = value
        filtered = filtered_channels[:, channel]
        rms = float(np.sqrt(np.mean(filtered**2)))
        # VAD uses the original level, never amplified noise. Cap the threshold
        # so a noisy calibration cannot permanently make normal speech inaudible.
        threshold = max(0.0006, min(0.012, self.noise_rms[channel] * 2.8))
        speech = rms > threshold
        self.quiet_blocks = 0 if speech else self.quiet_blocks + 1
        frame = np.concatenate((self.previous_frame, filtered))
        self.previous_frame = filtered.copy()
        spectrum = np.fft.rfft(frame * self.window)
        power = abs(spectrum) ** 2
        if not speech:
            self.noise_power[:, channel] = (
                0.995 * self.noise_power[:, channel] + 0.005 * power
            )
            self.noise_rms[channel] = 0.995 * self.noise_rms[channel] + 0.005 * rms
        if self.noise_reduction:
            # Limit suppression to 6 dB; a hard gate can erase quiet consonants.
            mask = np.clip(
                1 - self.noise_power[:, channel] / np.maximum(power, 1e-12), 0.5, 1
            )
            self.spectral_gain = 0.6 * self.spectral_gain + 0.4 * mask
            spectrum *= self.spectral_gain
        reconstructed = np.fft.irfft(spectrum, n=2 * BLOCK_FRAMES) * self.window
        cleaned = reconstructed[:BLOCK_FRAMES] + self.overlap
        self.overlap = reconstructed[BLOCK_FRAMES:]
        if speech:
            target = min(self.max_gain, max(1.0, 0.08 / max(rms, 1e-6)))
            self.gain += 0.15 * (target - self.gain)
        else:
            self.gain += 0.01 * (1.0 - self.gain)
        # Fast peak limiter prevents loud voices/transients clipping after gain.
        gain = min(self.gain, 0.95 / max(float(np.max(abs(cleaned))), 1e-6))
        pcm = (np.clip(cleaned * gain, -0.95, 0.95) * 32767).astype("<i2").tobytes()
        return (
            pcm,
            speech,
            {
                "input_rms": round(rms, 6),
                "noise_rms": round(float(self.noise_rms[channel]), 6),
                "gain": round(gain, 2),
                "channel": channel,
            },
        )


class UtteranceDecoder:
    def __init__(self, decoder, *, silence_seconds=0.35):
        self.decoder = decoder
        self.silence_seconds = silence_seconds
        self.silence = self.voiced = 0.0

    def feed(self, pcm, speech):
        duration = len(pcm) / (2 * SAMPLE_RATE)
        if speech:
            self.voiced += duration
            self.silence = 0.0
        else:
            self.silence += duration
        natural_end = self.decoder.AcceptWaveform(pcm)
        # FinalResult flushes the decoder; no action ever comes from a partial.
        forced_end = (
            not natural_end
            and self.voiced >= 0.08
            and self.silence >= self.silence_seconds
        )
        if natural_end or forced_end:
            result = json.loads(
                self.decoder.Result() if natural_end else self.decoder.FinalResult()
            )
            wait_ms = round(self.silence * 1000)
            self.decoder.Reset()
            self.silence = self.voiced = 0.0
            return {
                "type": "final",
                "text": result.get("text", ""),
                "endpoint_ms": wait_ms,
            }
        return None
