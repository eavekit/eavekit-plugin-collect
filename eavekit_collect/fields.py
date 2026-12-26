"""能收哪几种字段，每种怎么查。没有传文件，也没有「随便什么都行」的一种。"""

import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import shape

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
            raise ValueError(f"{self.key} 要写 most")
        if self.kind == "text" and self.most > 200:
            raise ValueError(f"{self.key} 最多 200 个字")
        if (self.kind == "choice") != bool(self.choices):
            raise ValueError(f"{self.key}：choice 要写 choices，别的不写")
        if (self.kind in ("group", "rows")) != bool(self.fields):
            raise ValueError(f"{self.key}：group 和 rows 要写 fields，别的不写")
        if any(p.fields or p.kind == "shape" for p in self.fields):
            raise ValueError(f"{self.key} 里面不能再套一层")
        if any(not re.fullmatch(r"[\u3400-\u9fffA-Za-z]{1,10}", n) for n in self.names):
            raise ValueError(f"{self.key} 的 names 只能是一到十个汉字或字母")
        apart([p.key for p in self.fields])
        return self


def apart(keys: list[str]) -> None:
    if len({*keys}) < len(keys):
        raise ValueError("字段重名了")


def check(parts: list[Part], data: Any, build: str = "") -> None:
    """整份查一遍，有一处不对就抛 Bad。build 是签名里写的那一版，和内容里写的要一样。"""
    _group(parts, data, "", build)


def _group(parts: list[Part], data: Any, where: str, build: str) -> None:
    if not isinstance(data, dict):
        raise Bad(where, "写法不对")
    known = {p.key for p in parts}
    if data.keys() - known:
        raise Bad(where, "多了没定过的字段")
    for p in parts:
        here = f"{where}.{p.key}" if where else p.key
        if data.get(p.key) is not None:
            _one(p, data[p.key], here, build)
        elif p.must:
            raise Bad(here, "没有填")


def _one(p: Part, value: Any, here: str, build: str) -> None:
    def ok(fine: Any, why: str = "写法不对") -> None:
        if not fine:
            raise Bad(here, why)

    text = isinstance(value, str)
    match p.kind:
        case "text":
            ok(text and value.strip() and len(value) <= p.most, f"最多 {p.most} 个字")
            ok(value.isprintable() and not ODD.search(value), "里面有不收的内容")
        case "choice":
            ok(text and value in p.choices, "不在能选的里面")
        case "number":
            ok(type(value) is int and p.least <= value <= p.most, f"要在 {p.least} 到 {p.most} 之间")
        case "host":
            ok(text and HOST.fullmatch(value), "只写协议和域名")
        case "path":
            short = text and len(value) <= 200 and all(len(x) <= 40 for x in value.split("/"))
            ok(short and PATH.fullmatch(value) and not re.search("[0-9]{5}", value), "只写路径，不带参数和长串")
        case "clock":
            ok(text and CLOCK.fullmatch(value), "写成 08:00")
        case "build":
            ok(isinstance(value, dict) and value.keys() == {"version", "platform"} and all(isinstance(x, str) for x in value.values()))
            mine = f"{value['version']}/{value['platform']}"
            ok(BUILD.fullmatch(mine) and (not build or mine == build), "和签名里的版本不一样")
        case "shape":
            ok(text and value.strip() and len(value) <= p.most, f"最多 {p.most} 个字符")
            try:
                shape.check(value, p.names, p.keep, p.times)
            except shape.Bad as e:
                raise Bad(here, str(e)) from None
        case "group":
            _group(p.fields, value, here, build)
        case "rows":
            ok(isinstance(value, list) and len(value) <= p.most, f"最多 {p.most} 行")
            for row in value:
                _group(p.fields, row, here, build)
