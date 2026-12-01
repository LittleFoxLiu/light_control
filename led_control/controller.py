"""Reusable light controller shared by every frontend; no HTTP or console input."""

import asyncio
from .audio.bands import BAND_COUNT

from dataclasses import asdict, replace
from functools import partial
from .bluetooth import connect
from .config import CHAR
from .models import LightSettings
from .protocol import (
    color_command,
    encrypt_command,
    power_command,
    rhythm_command,
    version_command,
)
from .music import MusicOutput
from .audio.capture import outputs
from .audio.tuning import MusicTuningStore
from .palette import gradient_colors, upload_palette


class LightController:
    def __init__(
        self,
        connector=None,
        music=None,
        *,
        characteristic=CHAR,
        response=None,
        initial=None,
        output_provider=outputs,
        store=None,
    ):
        self.characteristic = characteristic
        self.response = response
        self.output_provider = output_provider
        self.store = store
        self.settings = initial or (store.load() if store else LightSettings())
        self.client = None
        self.connector = connector or partial(
            connect, characteristic=characteristic, response=response
        )
        self.music_tuning = getattr(music, "tuning_store", None) or MusicTuningStore(
            store.path.with_name("music-tuning.json") if store else None
        )
        self.music = music or MusicOutput(
            rhythm_command, encrypt_command(bytes([5]) + b"STOPR"), tuning_store=self.music_tuning
        )
        self.lock = asyncio.Lock()
        self.feedback = "Ready"

    def snapshot(self):
        return {
            "settings": asdict(self.settings),
            "connected": bool(self.client and self.client.is_connected),
            "music_running": self.music.running,
            "music_fft_size": getattr(getattr(self.music, "source", None), "current_fft_size", None),
            "music_level": self.music.last_amplitude,
            "music_max_rise_step": getattr(self.music, "max_rise_step", 0),
            "music_max_fall_step": getattr(self.music, "max_fall_step", 0),
            "music_bands": list(getattr(self.music, "last_bands", (0.0,) * BAND_COUNT)),
            "music_output_bands": list(getattr(self.music, "last_output_bands", (0.0,) * BAND_COUNT)),
            "music_raw_level": getattr(self.music, "last_raw", 0.0),
            "music_weighted_level": getattr(self.music, "last_weighted", 0.0),
            "feedback": self.feedback,
        }

    async def restore_saved_state(self):
        """Trust persisted power; resume its scene/stream without toggling power."""
        if not self.settings.power:
            return self.snapshot()
        try:
            return await self.apply({})
        except Exception as error:
            # Failed reconnection must not overwrite the last saved power/profile.
            self.feedback = "Saved state loaded; reconnect to resume: " + str(error)
            return self.snapshot()

    async def ensure_connected(self):
        if not self.client or not self.client.is_connected:
            await self.music.stop()
            self.client = await self.connector()

    async def reconnect(self):
        async with self.lock:
            await self.close()
            await self.ensure_connected()
            self.feedback = "Connected"
            return self.snapshot()

    async def send(self, payload):
        self.feedback = await self.client.command_feedback.send(
            self.client,
            self.characteristic,
            payload,
            response=self.response,
            feedback_timeout=0.6,
            report=False,
        )

    async def apply(self, changes):
        async with self.lock:
            before = self.settings
            unknown = set(changes) - set(asdict(before))
            if unknown:
                raise ValueError("Unknown settings: " + ", ".join(sorted(unknown)))
            desired = replace(before, **changes)
            if desired.output != before.output and desired.output is not None:
                if desired.output not in {item[0] for item in self.output_provider()}:
                    raise ValueError("That audio output is no longer available.")
            if changes and set(changes) <= {"eq_weights"}:
                if self.store:
                    self.store.save(desired)
                self.music.eq_weights = desired.eq_weights
                self.settings = desired
                self.feedback = "Music EQ saved."
                return self.snapshot()
            if not desired.power:
                await self.music.stop()
                if changes.get("power") is False:
                    await self.ensure_connected()
                    await self.send(power_command(False))
                else:
                    self.feedback = "Saved · turn on to apply"
            else:
                await self.ensure_connected()
                if desired.mode == "music":
                    restart = (
                        not self.music.running
                        or desired.music_mode != before.music_mode
                        or desired.output != before.output
                    )
                    self.music.gain = desired.gain
                    self.music.eq_weights = desired.eq_weights
                    if restart:
                        await self.music.stop()
                        self.music.device_id = desired.output
                        await self.music.start(self.client, desired.music_mode)
                    self.feedback = "Following laptop audio"
                else:
                    await self.music.stop()
                    if desired.mode == "chunks":
                        self.feedback = await upload_palette(
                            self.client, desired.zones, desired.brightness
                        )
                    elif desired.mode == "motion" and desired.effect == 7:
                        # APK SGLS/7 rotates solid blocks. Our Gradient means a
                        # spatial blend, so upload interpolated colors instead.
                        await upload_palette(
                            self.client,
                            gradient_colors(desired.color, desired.second, desired.reverse),
                            desired.brightness,
                        )
                        self.feedback = "Gradient applied; light replied."
                    else:
                        await self.send(
                            color_command(
                                desired.color,
                                desired.effect if desired.mode == "motion" else 0,
                                desired.reverse,
                                desired.brightness,
                                desired.speed,
                                desired.second,
                            )
                        )
                if not before.power:
                    try:
                        await self.send(power_command(True))
                    except BaseException:
                        await self.music.stop()
                        raise
            self.settings = desired
            if self.store:
                try:
                    self.store.save(desired)
                except OSError:
                    self.feedback = "Light changed; settings could not be saved."
            return self.snapshot()

    async def set_power(self, enabled):
        """Switch immediately using the last applied profile, never browser drafts."""
        if type(enabled) is not bool:
            raise ValueError("Power must be true or false.")
        return await self.apply({"power": enabled})

    def audio_outputs(self):
        return self.output_provider()

    async def ping(self):
        async with self.lock:
            await self.ensure_connected()
            await self.send(version_command(True))
            return self.snapshot()

    async def stop_music(self):
        async with self.lock:
            await self.music.stop()
            self.feedback = "Music off."
            return self.snapshot()

    async def close(self):
        await self.music.stop()
        if self.client:
            try:
                await self.client.disconnect()
            finally:
                self.client = None
