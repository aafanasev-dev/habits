import re
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app import pictograms

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _check_color(v: str | None) -> str | None:
    if v in (None, ""):
        return None
    if not HEX_RE.match(v):
        raise ValueError("glow_color must look like #RRGGBB")
    return v.lower()


MAX_TAGS = 20
MAX_TAG_LEN = 50


def _clean_tags(v: list[str] | None) -> list[str] | None:
    """Trim, drop empty, collapse inner spaces, dedupe ignoring case (first spelling wins)."""
    if v is None:
        return None
    out: list[str] = []
    seen: set[str] = set()
    for raw in v:
        name = " ".join(str(raw).split())
        if not name:
            continue
        if len(name) > MAX_TAG_LEN:
            raise ValueError(f"a tag can be at most {MAX_TAG_LEN} characters")
        if name.casefold() in seen:
            continue
        seen.add(name.casefold())
        out.append(name)
    if len(out) > MAX_TAGS:
        raise ValueError(f"a habit can have at most {MAX_TAGS} tags")
    return out


class LevelSpec(BaseModel):
    """One level of a habit, as sent by the habit editor. Without id: a new level."""

    id: int | None = None
    alias: str | None = Field(default=None, max_length=100)
    glow_color: str | None = None
    points: int | None = Field(default=None, ge=-1000, le=1000)
    description: str | None = Field(default=None, max_length=2000)
    tags: list[str] = []  # extra tags on top of the habit's tags

    _color = field_validator("glow_color")(_check_color)
    _tags = field_validator("tags")(_clean_tags)

    @field_validator("description")
    @classmethod
    def _desc(cls, v: str | None) -> str | None:
        v = v.strip() if v else ""
        return v or None

    @field_validator("alias")
    @classmethod
    def _alias(cls, v: str | None) -> str | None:
        v = " ".join(v.split()) if v else ""
        return v or None


class LevelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    alias: str | None
    glow_color: str | None
    points: int | None
    description: str | None
    tags: list[str] = Field(validation_alias="tag_names")


LevelList = Annotated[list[LevelSpec], Field(min_length=1, max_length=10)]


def _check_picto(v: str | None) -> str | None:
    if v is not None and not pictograms.is_valid(v):
        raise ValueError("unknown pictogram")
    return v


class HabitIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    pictogram: str = pictograms.DEFAULT_KEY
    levels: LevelList = Field(default_factory=lambda: [LevelSpec()])
    tags: list[str] = []

    _picto = field_validator("pictogram")(_check_picto)
    _tags = field_validator("tags")(_clean_tags)


class HabitPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    pictogram: str | None = None
    levels: LevelList | None = None
    archived: bool | None = None
    tags: list[str] | None = None

    _picto = field_validator("pictogram")(_check_picto)
    _tags = field_validator("tags")(_clean_tags)


class HabitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str
    pictogram: str
    levels: list[LevelOut]
    archived: bool
    tags: list[str] = Field(validation_alias="tag_names")


class EntryIn(BaseModel):
    habit_id: int
    level_id: int | None = None  # default: the habit's first level
    date: date
    status: Literal["planned", "done"] | None = None
    note: str | None = None


class EntryLevel(BaseModel):
    level_id: int


class EntryOut(BaseModel):
    id: int
    habit_id: int
    level_id: int
    date: date
    status: str
    state: str  # planned | pending | done | missed
    note: str | None
