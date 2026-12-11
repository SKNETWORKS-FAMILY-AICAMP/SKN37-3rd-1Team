from typing import Annotated

from pydantic import Field

from src.ordering.common import Meta, Model, ShortText


class MenuItem(Model):
    id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
    menu_name_ko: ShortText
    price_krw: Annotated[int, Field(strict=True, ge=0, le=100_000_000)] | None = None
    confidence: Annotated[float, Field(ge=0, le=1)] | None = None


class OCRResult(Model):
    items: list[MenuItem] = Field(max_length=100)
    warnings: list[str] = Field(default_factory=list, max_length=20)


class OCRResponse(OCRResult):
    meta: Meta
