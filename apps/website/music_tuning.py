"""Temporary editor routes; saved settings belong to the core music engine."""

from dataclasses import asdict
from typing import Annotated
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from led_control.audio.tuning import MusicTuning


class TuningPatch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    rise_step: StrictInt | None = None
    fall_step: StrictInt | None = None
    deadbands: list | None = None
    time_constants_ms: list | None = None
    quantization_margin: Annotated[float, Field(strict=True, ge=0, le=5)] | None = None
    fft_size: StrictInt | None = None


def register_music_tuning(app, controller):
    store = controller.music_tuning

    def snapshot():
        return {'settings':asdict(store.settings),'defaults':asdict(MusicTuning())}

    @app.get('/api/music/tuning')
    async def settings():
        return snapshot()

    @app.patch('/api/music/tuning')
    async def update(request: TuningPatch):
        changes = request.model_dump(exclude_unset=True)
        if any(value is None for value in changes.values()):
            raise HTTPException(422,'Tuning values cannot be empty.')
        try:
            store.update(changes)
        except ValueError as error:
            raise HTTPException(422,str(error)) from error
        except OSError as error:
            raise HTTPException(503,'Could not save music tuning.') from error
        return snapshot()
