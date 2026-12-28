"""浏览器输入边界，枚举和精度与 SQL Server 字段一致。"""

import re
from datetime import date
from typing import Annotated, Literal

from fastapi import Query
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

INT_MAX = 2**31 - 1
Id = Annotated[int, Field(gt=0, le=INT_MAX)]
Number = Annotated[int, Field(strict=True, gt=0, le=INT_MAX)]
Role = Literal["ADMIN", "REGISTRAR"]


def text(length: int, *, multiline: bool = False):
    def check(value: str) -> str:
        if multiline:
            value = value.replace("\r\n", "\n").replace("\r", "\n")
        visible = value.replace("\n", "") if multiline else value
        if not visible.isprintable() or len(value.encode("utf-16-le")) > length * 2:
            raise ValueError("文字过长或包含控制字符。")
        return value

    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=length), AfterValidator(check)]


Short = text(32)
Name = text(64)


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Page:
    def __init__(self, page: Annotated[int, Query(ge=1, le=INT_MAX)] = 1,
                 page_size: Annotated[int, Query(ge=1, le=100)] = 20):
        self.offset = (page - 1) * page_size
        self.size = page_size


def iso_date(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("日期应按年、月、日填写。")
    return value


Day = Annotated[date, BeforeValidator(iso_date)]
