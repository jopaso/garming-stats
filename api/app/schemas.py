from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
TEXT_LIMIT = 1000
SportName = Literal["swim", "bike", "run", "strength", "other"]
MealType = Literal["meal", "pre_session", "recovery", "intra_session", "snack"]


def _limit_text(value: str | None, field: str) -> str | None:
    if value is None:
        return None
    text = value.strip()
    if len(text) > TEXT_LIMIT:
        raise ValueError(f"{field} supera {TEXT_LIMIT} caracteres")
    return text


class Totals(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kcal: int = Field(ge=0)
    cho_g: float = Field(ge=0)
    cho_g_per_kg: float = Field(ge=0)
    protein_g: float = Field(ge=0)
    fat_g: float = Field(ge=0)


class Meal(BaseModel):
    model_config = ConfigDict(extra="ignore")
    time: str
    type: MealType
    name: str = ""
    cho_g: float = Field(ge=0)
    protein_g: float = Field(ge=0)
    fat_g: float = Field(ge=0)
    foods: str | None = None
    notes: str | None = None

    @field_validator("time")
    @classmethod
    def _time(cls, value: str) -> str:
        if not TIME_RE.match(value):
            raise ValueError("la hora debe tener el formato HH:MM")
        return value

    @field_validator("name", "foods", "notes")
    @classmethod
    def _texts(cls, value: str | None) -> str | None:
        return _limit_text(value, "texto")


class Gels(BaseModel):
    model_config = ConfigDict(extra="ignore")
    count: int = Field(ge=0)
    cho_g_each: float = Field(ge=0)


class Bottle(BaseModel):
    model_config = ConfigDict(extra="ignore")
    count: int = Field(ge=0)
    ml: int = Field(ge=0)
    cho_g: float = Field(default=0, ge=0)


class SessionIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str = ""
    sport: SportName
    start: str | None = None
    duration_min: int = Field(ge=1, le=900)
    cho_per_hour_g: float = Field(ge=0, le=120)
    gels: Gels | None = None
    bottles: list[Bottle] = Field(default_factory=list)
    water_ml: int | None = Field(default=None, ge=0)
    sodium_mg: int | None = Field(default=None, ge=0)
    notes: str | None = None

    @field_validator("start")
    @classmethod
    def _start(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if not TIME_RE.match(value):
            raise ValueError("start debe tener el formato HH:MM")
        return value

    @field_validator("title", "notes")
    @classmethod
    def _texts(cls, value: str | None) -> str | None:
        return _limit_text(value, "texto")


class Hydration(BaseModel):
    model_config = ConfigDict(extra="ignore")
    daily_target_l: float | None = Field(default=None, ge=0)
    sodium_mg: int | None = Field(default=None, ge=0)
    notes: str | None = None

    @field_validator("notes")
    @classmethod
    def _notes(cls, value: str | None) -> str | None:
        return _limit_text(value, "hydration.notes")


class NutritionPlanIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    date: str | None = None
    body_weight_kg: float = Field(ge=30, le=200)
    totals: Totals
    meals: list[Meal] = Field(min_length=1)
    sessions: list[SessionIn] = Field(default_factory=list)
    hydration: Hydration | None = None
    notes: str | None = None
    source: str = Field(min_length=1, max_length=TEXT_LIMIT)
    schema_version: str = Field(min_length=1, max_length=20)
    generated_at: str | None = None

    @field_validator("source")
    @classmethod
    def _source(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("source es obligatorio")
        return text

    @field_validator("notes")
    @classmethod
    def _notes(cls, value: str | None) -> str | None:
        return _limit_text(value, "notes")


class HrZoneIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    zone: int = Field(ge=1, le=5)
    name: str = ""
    min_bpm: int = Field(ge=0, le=250)
    max_bpm: int = Field(ge=0, le=250)


class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    ftp_w: int | None = Field(default=None, ge=50, le=600)
    hr_max: int | None = Field(default=None, ge=100, le=230)
    lthr: int | None = Field(default=None, ge=80, le=220)
    run_threshold_pace_s: int | None = Field(default=None, ge=120, le=900)
    swim_threshold_pace_s: int | None = Field(default=None, ge=40, le=300)
    weight_kg: float | None = Field(default=None, ge=30, le=200)
    hr_zones: list[HrZoneIn] | None = None


class PhaseIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str = Field(min_length=1, max_length=80)
    start: str
    end: str
    color: str = "#38bdf8"


class TargetsIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    weekly_hours_low: float | None = Field(default=None, ge=0, le=40)
    weekly_hours_high: float | None = Field(default=None, ge=0, le=40)
    ctl: float | None = Field(default=None, ge=0, le=300)
    ftp_w: int | None = Field(default=None, ge=50, le=600)
    key_sessions_per_week: int | None = Field(default=None, ge=0, le=14)


class GoalIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    race_name: str = Field(min_length=1, max_length=120)
    race_date: str
    location: str = ""
    phases: list[PhaseIn] = Field(default_factory=list)
    targets: TargetsIn = Field(default_factory=TargetsIn)
