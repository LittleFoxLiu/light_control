"""Named EQ preset management. Saving/removing presets never controls the light."""

from led_control.audio.bands import BAND_COUNT

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from led_control.audio.presets import EQPresets


class NewEQ(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=40)
    weights: list = Field(min_length=BAND_COUNT, max_length=BAND_COUNT)


class RemoveEQ(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=32, max_length=32)


def register_eq_presets(app, path=None):
    store = EQPresets(path)

    @app.get("/api/music/eq-presets")
    async def presets():
        return {"presets": store.presets}

    @app.post("/api/music/eq-presets")
    async def add(request: NewEQ):
        try:
            store.add(request.name, request.weights)
            return {"presets": store.presets}
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except OSError as error:
            raise HTTPException(503, "Could not save the EQ preset.") from error

    @app.post("/api/music/eq-presets/remove")
    async def remove(request: RemoveEQ):
        try:
            store.remove(request.id)
            return {"presets": store.presets}
        except KeyError as error:
            raise HTTPException(404, "EQ preset not found.") from error
        except OSError as error:
            raise HTTPException(503, "Could not remove the EQ preset.") from error
