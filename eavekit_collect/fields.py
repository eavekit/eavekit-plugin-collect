"""能收哪几种字段，每种怎么查。没有传文件，也没有「随便什么都行」的一种。"""

import re
from typing import Annotated, Any, Literal

from eavekit import i18n
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import shape
from .text import T

KEY = r"^[a-z][A-Za-z0-9]{0,39}$"
BUILD = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+-]{0,39}/[a-z0-9]{1,20}")
HOST = re.compile(r"https?://(?=.{1,120}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*(?::[0-9]{1,5})?")
PATH = re.compile(r"/[A-Za-z0-9._~/-]*")
CLOCK = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
ODD = re.compile(r"[0-9]{5}|[<>@\x00-\x1f\x7f\u2028\u2029]|://")  # 像学号、手机号、邮箱、网址的，换行也不行

Kinds = Literal["text", "choice", "number", "host", "path", "clock", "build", "shape", "group", "rows"]


class Bad(ValueError):
    """哪个字段不合格。不带内容，免得进日志。"""

    def __init__(self, field: str, why: str) -> None:
        super().__init__(why)
        self.field, self.why = field, why


class Part(BaseModel):
    """一个字段。most 按种类算：文字是几个字，数字是最大，结构是几个字符，rows 是几行。"""

    model_config = ConfigDict(extra="forbid")
    key: str = Field(pattern=KEY)
    name: str = Field(min_length=1, max_length=40)
    kind: Kinds
    must: bool = True
    same: bool = False  # 这些字段都一样，就合成一条
    least: int = Field(0, ge=-1_000_000, le=1_000_000)
    most: int = Field(0, ge=0, le=1_000_000)
    choices: list[str] = Field([], max_length=60)
    said: dict[str, Annotated[str, Field(max_length=40)]] = Field({}, max_length=60)  # 选项写成给人看的，只在后台用
    names: list[str] = Field([], max_length=20)
    keep: list[str] = Field([], max_length=60)
    times: bool = False
    fields: list["Part"] = Field([], max_length=20)

    @model_validator(mode="after")
    def fits(self) -> "Part":
        if self.kind in ("text", "number", "shape", "rows") and not self.most:
            raise ValueError(i18n.local(T("part.most", key=self.key)))
        if self.kind == "text" and self.most > 200:
            raise ValueError(i18n.local(T("part.long", key=self.key)))
        if (self.kind == "choice") != bool(self.choices):
            raise ValueError(i18n.local(T("part.choices", key=self.key)))
        if (self.kind in ("group", "rows")) != bool(self.fields):
            raise ValueError(i18n.local(T("part.fields", key=self.key)))
        if any(p.fields or p.kind == "shape" for p in self.fields):
            raise ValueError(i18n.local(T("part.deep", key=self.key)))
        if any(not re.fullmatch(r"[\u3400-\u9fffA-Za-z]{1,10}", n) for n in self.names):
            raise ValueError(i18n.local(T("part.names", key=self.key)))
        apart([p.key for p in self.fields])
        return self


def apart(keys: list[str]) -> None:
    if len({*keys}) < len(keys):
        raise ValueError(i18n.local(T("part.twice")))


def check(parts: list[Part], data: Any, build: str = "") -> None:
    """整份查一遍，有一处不对就抛 Bad。build 是签名里写的那一版，和内容里写的要一样。"""
    _group(parts, data, "", build)


def _group(parts: list[Part], data: Any, where: str, build: str) -> None:
    if not isinstance(data, dict):
        raise Bad(where, T("bad.format"))
    known = {p.key for p in parts}
    if data.keys() - known:
        raise Bad(where, T("bad.extra"))
    for p in parts:
        here = f"{where}.{p.key}" if where else p.key
        if data.get(p.key) is not None:
            _one(p, data[p.key], here, build)
        elif p.must:
            raise Bad(here, T("bad.must"))


def _one(p: Part, value: Any, here: str, build: str) -> None:
    def ok(fine: Any, why: str = T("bad.format")) -> None:
        if not fine:
            raise Bad(here, why)

    text = isinstance(value, str)
    match p.kind:
        case "text":
            ok(text and value.strip() and len(value) <= p.most, T("bad.long", most=p.most))
            ok(value.isprintable() and not ODD.search(value), T("bad.text"))
        case "choice":
            ok(text and value in p.choices, T("bad.choice"))
        case "number":
            ok(type(value) is int and p.least <= value <= p.most, T("bad.range", least=p.least, most=p.most))
        case "host":
            ok(text and HOST.fullmatch(value), T("bad.host"))
        case "path":
            short = text and len(value) <= 200 and all(len(x) <= 40 for x in value.split("/"))
            ok(short and PATH.fullmatch(value) and not re.search("[0-9]{5}", value), T("bad.path"))
        case "clock":
            ok(text and CLOCK.fullmatch(value), T("bad.clock"))
        case "build":
            ok(isinstance(value, dict) and value.keys() == {"version", "platform"} and all(isinstance(x, str) for x in value.values()))
            mine = f"{value['version']}/{value['platform']}"
            ok(BUILD.fullmatch(mine) and (not build or mine == build), T("bad.build"))
        case "shape":
            ok(text and value.strip() and len(value) <= p.most, T("bad.size", most=p.most))
            try:
                shape.check(value, p.names, p.keep, p.times)
            except shape.Bad as e:
                raise Bad(here, e.args[0]) from None
        case "group":
            _group(p.fields, value, here, build)
        case "rows":
            ok(isinstance(value, list) and len(value) <= p.most, T("bad.rows", most=p.most))
            for row in value:
                _group(p.fields, row, here, build)
