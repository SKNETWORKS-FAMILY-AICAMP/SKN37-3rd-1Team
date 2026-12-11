from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints

Language = Literal["ko", "en", "ja", "zh"]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, revalidate_instances="always")


class Source(Model):
    id: ShortText
    title: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    kind: Literal["mock", "document"]
    url: HttpUrl | None = None
    excerpt: Annotated[str, StringConstraints(max_length=2000)] | None = None


class Meta(Model):
    mode: Literal["mock", "real", "template"]
    is_mock: bool
    provider: ShortText


class ErrorInfo(Model):
    code: str
    message: str
    details: list[dict] = Field(default_factory=list)


class ErrorResponse(Model):
    error: ErrorInfo
    request_id: str


class HealthResponse(Model):
    status: Literal["ok"] = "ok"
    version: str = "1.0.0"
    providers: dict[str, Literal["mock", "real", "template"]]


WARNINGS: dict[str, str] = {
    "ko": "재료와 조리법은 음식점마다 다릅니다. 알레르기 유발 재료와 교차 접촉 가능성은 직원에게 직접 확인하세요. 이 정보는 음식의 안전성을 보증하지 않습니다.",
    "en": "Ingredients and preparation vary by restaurant. Confirm allergens and cross-contact with staff. This information does not certify food safety.",
    "ja": "材料や調理法は店ごとに異なります。アレルゲンと交差接触の可能性は店員に確認してください。安全性を保証する情報ではありません。",
    "zh": "各餐厅的食材和烹饪方法可能不同。请向店员确认过敏原及交叉接触风险。本信息不保证食品安全。",
}
