"""Coordinate audio capture and paced BLE music-effect writes."""

import asyncio
from .audio.bands import BAND_COUNT

from .audio.capture import LoopbackCapture
from .audio.smoothing import MusicSmoother
from .audio.equalizer import DEFAULT_WEIGHTS, weighted_level
from .audio.tuning import MusicTuningStore
from .config import CHAR, RHYTHM_CHAR

INTERVAL = 0.02  # 50 Hz target; actual speed depends on BLE and firmware.


class MusicOutput:
    def __init__(self, encode, stop_packet, source_factory=LoopbackCapture, *, tuning_store=None):
        self.encode, self.stop_packet = encode, stop_packet
        self.source_factory = source_factory
        self.tuning_store = tuning_store or MusicTuningStore()
        self.source = self.task = self.client = None
        self.device_id = None
        self.mode, self.gain = 0, 5.0
        self.last_amplitude = 1
        self.max_rise_step = self.max_fall_step = 0
        self.eq_weights = DEFAULT_WEIGHTS
        self.last_bands = (0.0,) * BAND_COUNT
        self.last_output_bands = (0.0,) * BAND_COUNT
        self.last_raw = self.last_weighted = 0.0

    @property
    def running(self):
        return self.task is not None and not self.task.done()

    async def start(self, client, mode=0):
        if not 0 <= mode <= 5:
            raise ValueError("Music mode must be 0..5 (mode 5 depends on firmware).")
        await self.stop()
        char = client.services.get_characteristic(RHYTHM_CHAR)
        if char is None or not any(
            p in char.properties for p in ("write", "write-without-response")
        ):
            raise RuntimeError("Light does not expose the rhythm channel.")
        self.source = self.source_factory(self.device_id)
        if hasattr(self.source, "set_fft_size"):
            self.source.set_fft_size(self.tuning_store.settings.fft_size)
        try:
            await self.source.start()
        except BaseException:
            await self.source.close()
            self.source = None
            raise
        self.client, self.mode = client, mode
        self.last_amplitude = 1
        self.max_rise_step = self.max_fall_step = 0
        self.last_bands = (0.0,) * BAND_COUNT
        self.last_output_bands = (0.0,) * BAND_COUNT
        self.last_raw = self.last_weighted = 0.0
        try:
            await asyncio.wait_for(self.client.write_gatt_char(
                RHYTHM_CHAR, self.encode(mode, 1),
                response="write-without-response" not in char.properties,
            ), 3)
        except BaseException:
            await self.source.close()
            self.source = None
            raise
        self.task = asyncio.create_task(
            self._stream(char), name="speaker-output-rhythm"
        )

    async def _stream(self, char):
        response = "write-without-response" not in char.properties
        smoother = MusicSmoother()
        last_update = asyncio.get_running_loop().time()
        try:
            await asyncio.sleep(INTERVAL)
            while self.client.is_connected:
                started = asyncio.get_running_loop().time()
                if hasattr(self.source, "set_fft_size"):
                    self.source.set_fft_size(self.tuning_store.settings.fft_size)
                if hasattr(self.source, "spectrum"):
                    self.last_raw, self.last_bands = self.source.spectrum()
                    self.last_weighted = weighted_level(self.last_bands, self.eq_weights)
                    bands, weights = self.last_bands, self.eq_weights
                else:  # Compatibility with injected magnitude-only audio sources.
                    self.last_raw = self.last_weighted = self.source.level()
                    self.last_bands = (0.0,) * BAND_COUNT
                    bands, weights = (0, self.last_raw, *([0] * (BAND_COUNT-2))), (1,) * BAND_COUNT
                # Smooth the weighted bands independently, before combining and
                # enforcing the hard +6/-4 step cap on the final integer command.
                level = smoother.update(
                    bands, started - last_update, weights=weights, gain=self.gain,
                    tuning=self.tuning_store.settings
                )
                last_update = started
                await asyncio.wait_for(
                    self.client.write_gatt_char(
                        RHYTHM_CHAR,
                        self.encode(self.mode, level),
                        response=response,
                    ),
                    3,
                )
                # Publish only after this frame was successfully written to BLE.
                self.max_rise_step = max(self.max_rise_step, level - self.last_amplitude)
                self.max_fall_step = max(self.max_fall_step, self.last_amplitude - level)
                self.last_amplitude = level
                self.last_output_bands = tuple(smoother.bands)
                await asyncio.sleep(
                    max(0, INTERVAL - (asyncio.get_running_loop().time() - started))
                )
            raise ConnectionError("Bluetooth disconnected.")
        except asyncio.CancelledError:
            raise
        except Exception as error:
            print(f"\nMusic stopped: {error}")
        finally:
            await self.source.close()
            if self.client.is_connected:
                try:
                    await asyncio.wait_for(
                        self.client.write_gatt_char(
                            CHAR, self.stop_packet, response=True
                        ),
                        3,
                    )
                except Exception:
                    pass

    async def stop(self):
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
            self.task = None
        if self.source:
            await self.source.close()
        self.source = None
