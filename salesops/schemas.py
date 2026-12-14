from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .fixtures import MANAGERS, SOURCES

Source = Literal["site", "phone", "telegram", "webhook"]
Key = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,50}$")]
Label = Annotated[str, Field(min_length=1, max_length=72, pattern=r"^[^\x00-\x1F\x7F]+$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SignIn(Strict):
    role: Literal["admin", "operator", "manager", "viewer"]
    password: str = Field(min_length=1, max_length=128)


class Capture(Strict):
    source: Literal["bitrix", "csv"] = "bitrix"
    destination: Literal["amo"] = "amo"
    csv: str = Field(default="", max_length=250000)


class Preview(Strict):
    snapshot_id: Key
    field_mapping: dict[str, str] = Field(default_factory=lambda: {"uf_segment": "segment"})
    stage_mapping: dict[str, str] = Field(default_factory=dict)
    user_mapping: dict[str, str] = Field(default_factory=dict)
    policy: Literal["skip", "update", "manual"] = "skip"
    fault: Literal["none", "half", "401", "429", "partial", "edit"] = "none"


class Approval(Strict):
    confirm: Literal[True]

    @field_validator("confirm", mode="before")
    @classmethod
    def explicit_boolean(cls, value: object):
        if value is not True:
            raise ValueError("Explicit confirmation required")
        return value


class Resolve(Strict):
    decision: Literal["separate", "keep_target", "update_segment"]


class Intake(Strict):
    external_id: Key
    title: Label
    source: Source
    consent: bool = Field(strict=True)
    telegram_start: bool = Field(default=False, strict=True)


class Rules(Strict):
    minutes: int = Field(ge=5, le=480)
    start: int = Field(ge=0, le=22)
    end: int = Field(ge=1, le=23)
    days: list[int] = Field(min_length=1, max_length=7)
    holidays: list[date] = Field(max_length=31)
    available: list[str] = Field(max_length=10)
    routes: dict[str, list[str]]

    @model_validator(mode="after")
    def check_all(self):
        if (
            self.start >= self.end
            or not set(self.days) <= set(range(7))
            or len(set(self.days)) != len(self.days)
        ):
            raise ValueError("schedule")
        if not set(self.routes) <= set(SOURCES):
            raise ValueError("source")
        for pool in [self.available, *self.routes.values()]:
            if not set(pool) <= set(MANAGERS) or len(set(pool)) != len(pool):
                raise ValueError("manager")
        return self


class Move(Strict):
    stage: Literal["new", "review", "offer", "won", "lost"]
    loss: Literal["Цена", "Нет ответа", "Сроки", "Выбран другой"] | None = None


class Line(Strict):
    title: Label
    qty: int = Field(ge=1, le=999, strict=True)
    price: int = Field(ge=1, le=1000000000, strict=True)

    @field_validator("title")
    @classmethod
    def line_length(cls, value: str):
        if len(value) > 46:
            raise ValueError("title")
        return value


class DocInput(Strict):
    buyer: Label
    lead: Key
    lines: list[Line] = Field(min_length=1, max_length=10)


class Advance(Strict):
    minutes: Literal[10, 60, 1440]


class TelegramChat(Strict):
    type: Literal["private"]


class TelegramMessage(Strict):
    chat: TelegramChat
    text: Literal["/start"]


class TelegramEvent(Strict):
    update_id: int = Field(ge=1, le=999999999, strict=True)
    message: TelegramMessage
    consent: bool = Field(strict=True)
