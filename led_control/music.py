"""Coordinate audio capture and paced BLE music-effect writes."""

import asyncio
from .audio.capture import LoopbackCapture
from .audio.levels import amplitude, LevelSmoother
from .audio.equalizer import DEFAULT_WEIGHTS, weighted_level
from .config import CHAR, RHYTHM_CHAR

INTERVAL = 0.02  # 50 Hz target; actual speed depends on BLE and firmware.


class MusicOutput:
    def __init__(self, encode, stop_packet, source_factory=LoopbackCapture):
        self.encode, self.stop_packet = encode, stop_packet
        self.source_factory = source_factory
        self.source = self.task = self.client = None
        self.device_id = None
        self.mode, self.gain = 0, 5.0
        self.last_amplitude = 1
        self.eq_weights = DEFAULT_WEIGHTS
        self.eq_enabled = False
        self.last_bands = (0.0,) * 6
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
        try:
            await self.source.start()
        except BaseException:
            await self.source.close()
            self.source = None
            raise
        self.client, self.mode = client, mode
        self.last_amplitude = 1
        self.last_bands = (0.0,) * 6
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
        smoother = LevelSmoother()
        last_update = asyncio.get_running_loop().time() - INTERVAL
        try:
            await asyncio.sleep(INTERVAL)
            while self.client.is_connected:
                started = asyncio.get_running_loop().time()
                if hasattr(self.source, "spectrum"):
                    self.last_raw, self.last_bands = self.source.spectrum()
                    self.last_weighted = weighted_level(self.last_bands, self.eq_weights) if self.eq_enabled else self.last_raw
                else:  # Compatibility with injected audio sources in console/tests.
                    self.last_raw = self.last_weighted = self.source.level()
                    self.last_bands = (0.0,) * 6
                target = amplitude(self.last_weighted, self.gain)
                self.last_amplitude = smoother.update(target, started - last_update)
                last_update = started
                await asyncio.wait_for(
                    self.client.write_gatt_char(
                        RHYTHM_CHAR,
                        self.encode(self.mode, self.last_amplitude),
                        response=response,
                    ),
                    3,
                )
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
