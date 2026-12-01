"""HTTP request schemas; the core also validates every frontend's settings."""

from led_control.audio.bands import BAND_COUNT

from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

Byte = Annotated[StrictInt, Field(ge=0, le=255)]
Percent = Annotated[StrictInt, Field(ge=0, le=100)]


class SettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    power: StrictBool | None = None
    color: tuple[Byte, Byte, Byte] | None = None
    second: tuple[Byte, Byte, Byte] | None = None
    zones: (
        Annotated[list[tuple[Byte, Byte, Byte]], Field(min_length=2, max_length=7)]
        | None
    ) = None
    brightness: Percent | None = None
    mode: Literal["color", "motion", "chunks", "music"] | None = None
    effect: Annotated[StrictInt, Field(ge=0, le=9)] | None = None
    speed: Percent | None = None
    reverse: StrictBool | None = None
    music_mode: Annotated[StrictInt, Field(ge=0, le=5)] | None = None
    gain: Annotated[float, Field(ge=0.1, le=100, allow_inf_nan=False)] | None = None
    output: str | None = None
    eq_weights: Annotated[list[Annotated[float, Field(strict=True, ge=0, le=3, allow_inf_nan=False)]], Field(min_length=BAND_COUNT, max_length=BAND_COUNT)] | None = None


class PowerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    power: StrictBool
