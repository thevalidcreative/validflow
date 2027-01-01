import os
import re
from typing import Annotated, Any, Literal

import regex
from pydantic import BaseModel, Field, field_validator, model_validator

from app.engine import naming
from app.engine.conditions import FIELDS, LIST_OPS, NUMBER_OPS
from app.engine.kinds import KINDS


class Condition(BaseModel):
    field: str
    op: str
    value: Any
    case_sensitive: bool = False

    @model_validator(mode="after")
    def _check(self) -> "Condition":
        ops = FIELDS.get(self.field)
        if ops is None:
            raise ValueError(f"“{self.field}” is not something rules can check")
        if self.op not in ops:
            raise ValueError(f"“{self.op}” can't be used with {self.field}")
        if self.op in LIST_OPS:
            values = [self.value] if isinstance(self.value, str) else self.value
            if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
                raise ValueError(f"Choose at least one {self.field}")
            values = [v.strip().lower().lstrip(".") for v in values]
            self.value = list(dict.fromkeys(v for v in values if v))
            if not self.value:
                raise ValueError(f"Choose at least one {self.field}")
            unknown = set(self.value) - {*KINDS, "other"}
            if self.field == "kind" and unknown:
                raise ValueError(f"Unknown kind: {', '.join(sorted(unknown))}")
        elif self.op in NUMBER_OPS:
            if isinstance(self.value, bool) or not isinstance(self.value, int | float):
                raise ValueError(f"Enter a number for {self.field}")
            if not 0 <= self.value < 1e15:
                raise ValueError(f"Enter a number of 0 or more for {self.field}")
        else:
            if not isinstance(self.value, str) or not self.value.strip():
                raise ValueError(f"Enter some text for {self.field}")
            if len(self.value) > 500:
                raise ValueError("That text is too long")
            if self.op == "matches":
                try:
                    regex.compile(self.value)
                except regex.error as e:
                    raise ValueError(f"The pattern isn't valid: {e}") from e
        return self


class Group(BaseModel):
    match: Literal["all", "any"] = "all"
    items: list[Condition] = Field(min_length=1, max_length=50)


class Conditions(BaseModel):
    """All/any of conditions, with one level of groups: A and (B or C)."""

    match: Literal["all", "any"] = "all"
    items: list[Group | Condition] = Field(default_factory=list, max_length=50)


def check_folder(path: str) -> str:
    path = path.strip()
    if not path:
        raise ValueError("Choose a folder")
    if not os.path.isabs(os.path.expanduser(path)):
        raise ValueError("Use a full folder path, such as ~/Documents/Invoices")
    if ".." in re.split(r"[/\\]", path):
        raise ValueError("The folder can't contain “..”")
    return path


class Transfer(BaseModel):
    type: Literal["move", "copy"]
    to: str
    on_conflict: Literal["keep_both", "skip"] = "keep_both"

    @field_validator("to")
    @classmethod
    def _to(cls, v: str) -> str:
        naming.check(v)
        return check_folder(v)


class Rename(BaseModel):
    type: Literal["rename"]
    template: str = Field(max_length=300)

    @field_validator("template")
    @classmethod
    def _template(cls, v: str) -> str:
        naming.check(v)
        if not v.strip():
            raise ValueError("Enter a pattern for the new name")
        if re.search(r"[/\\]", naming.TOKEN.sub("", v)):
            raise ValueError("A name can't contain / or \\. Use “Move to” for folders")
        return v.strip()


class Zip(BaseModel):
    type: Literal["zip"]
    to: str | None = None

    @field_validator("to")
    @classmethod
    def _to(cls, v: str | None) -> str | None:
        if not v or not v.strip():
            return None
        naming.check(v)
        return check_folder(v)


class Final(BaseModel):
    type: Literal["bin", "ignore"]


Action = Annotated[Transfer | Rename | Zip | Final, Field(discriminator="type")]


class RuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    enabled: bool = True
    stop_on_match: bool = True
    folder_ids: list[int] | None = None
    conditions: Conditions
    actions: list[Action] = Field(min_length=1, max_length=10)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Give the rule a name")
        return v.strip()

    @model_validator(mode="after")
    def _order(self) -> "RuleIn":
        types = [a.type for a in self.actions]
        for last in ("zip", "bin", "ignore"):
            if last in types[:-1]:
                raise ValueError(f"“{last}” must be the last step")
        for once in ("move", "rename"):
            if types.count(once) > 1:
                raise ValueError(f"Use “{once}” only once in a rule")
        return self


class FolderIn(BaseModel):
    path: str
    recursive: bool = False
    enabled: bool = True
    sweep_minutes: int = Field(0, ge=0, le=10080)

    @field_validator("path")
    @classmethod
    def _path(cls, v: str) -> str:
        return check_folder(v)


class QuietHours(BaseModel):
    enabled: bool = False
    start: str = Field("22:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    end: str = Field("07:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class Preferences(BaseModel):
    settle_seconds: int = Field(3, ge=1, le=300)
    bin_days: int = Field(30, ge=0, le=3650)  # 0 = keep until emptied
    notifications: bool = True
    keep_in_tray: bool = True
    quiet_hours: QuietHours = Field(default_factory=QuietHours)
