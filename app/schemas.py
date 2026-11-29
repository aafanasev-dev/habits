import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app import pictograms

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _check_color(v: str | None) -> str | None:
    if v in (None, ""):
        return None
    if not HEX_RE.match(v):
        raise ValueError("glow_color must look like #RRGGBB")
    return v.lower()


class LevelIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    glow_color: str | None = None
    sort_order: int = 0

    _color = field_validator("glow_color")(_check_color)


class LevelPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    glow_color: str | None = None
    sort_order: int | None = None

    _color = field_validator("glow_color")(_check_color)


class LevelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    glow_color: str | None
    sort_order: int


def _check_picto(v: str | None) -> str | None:
    if v is not None and not pictograms.is_valid(v):
        raise ValueError("unknown pictogram")
    return v


class HabitIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    pictogram: str = pictograms.DEFAULT_KEY
    level_id: int | None = None

    _picto = field_validator("pictogram")(_check_picto)


class HabitPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    pictogram: str | None = None
    level_id: int | None = None
    archived: bool | None = None

    _picto = field_validator("pictogram")(_check_picto)


class HabitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str
    pictogram: str
    level_id: int | None
    archived: bool


class EntryIn(BaseModel):
    habit_id: int
    date: date
    status: Literal["planned", "done"] | None = None
    note: str | None = None


class EntryOut(BaseModel):
    id: int
    habit_id: int
    date: date
    status: str
    state: str  # planned | pending | done | missed
    note: str | None
