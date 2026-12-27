"""浏览器输入边界，枚举和精度与 SQL Server 字段一致。"""

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import HTTPException, Query
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

INT_MAX = 2**31 - 1
Id = Annotated[int, Field(gt=0, le=INT_MAX)]
Number = Annotated[int, Field(strict=True, gt=0, le=INT_MAX)]
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Channel = Literal["CASH", "WECHAT", "ALIPAY"]
Role = Literal["ADMIN", "CASHIER"]


def text(length: int):
    def check(value: str) -> str:
        if not value.isprintable() or len(value.encode("utf-16-le")) > length * 2:
            raise ValueError("文字过长或包含控制字符。")
        return value

    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=length), AfterValidator(check)]


Short = text(32)
Name = text(64)


def normalize_plate(value: str) -> str:
    return re.sub(r"[\s·]", "", value.upper())


def plate_number(value: str) -> str:
    normalized = normalize_plate(value)
    if not re.fullmatch(r"[京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼][A-HJ-NP-Z][A-HJ-NP-Z0-9]{5,6}", normalized):
        raise ValueError("请输入有效的普通或新能源车牌。")
    return normalized


Plate = Annotated[str, Field(max_length=64), AfterValidator(plate_number)]
PlateSearch = Annotated[str, Query(max_length=64)]


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Page:
    def __init__(self, page: Annotated[int, Query(ge=1, le=INT_MAX)] = 1,
                 page_size: Annotated[int, Query(ge=1, le=100)] = 20):
        self.offset = (page - 1) * page_size
        self.size = page_size


def iso_date(value: str) -> str:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("日期应按年、月、日填写。")
    return value


Day = Annotated[date, BeforeValidator(iso_date)]


class DateRange:
    def __init__(self, date_from: Day | None = None, date_to: Day | None = None):
        if date_from and date_to and date_from > date_to:
            raise HTTPException(422, "开始日期不能晚于结束日期。")
        self.start = date_from
        self.end = date_to


def local_time(value: datetime) -> datetime:
    if value.tzinfo or value.microsecond:
        raise ValueError("请使用郑州本地时间，精确至秒。")
    return value
