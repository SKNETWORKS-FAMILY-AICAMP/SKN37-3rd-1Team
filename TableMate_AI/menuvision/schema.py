"""결과 자료형 — Vision 이 다른 역할(RAG·LangGraph·화면)에 넘겨주는 모양."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

# 메뉴판 이름과 자료의 이름이 어떤 관계로 이어졌는가
RELATIONS = {
    "exact": "자료에 같은 이름이 있음",
    "alias": "표기만 다른 같은 이름 (예: 찌게→찌개, 오뎅→어묵)",
    "set": "이 요리를 중심으로 한 정식·세트",
    "addon": "이 요리의 추가 사리",
    "typo": "글자가 조금 다른 이름 — 잘못 읽었거나 오타일 수 있어 확인 필요",
    "variant": "이름 끝이 같은 요리 — 이 요리의 한 종류로 추정",
    "related": "이름에 이 요리가 들어 있음 — 관련만 있을 수 있음",
}
CONFIRMED_RELATIONS = ("exact", "alias", "set", "addon")  # 사용자 확인 없이 써도 되는 관계
KINDS = {"dish": "요리", "addon": "추가 메뉴", "drink": "음료·주류", "other": "요리 아님"}


@dataclass
class ReadItem:
    """인식 엔진이 메뉴판에서 읽은 한 줄."""

    text: str  # 메뉴판에 적힌 그대로의 이름
    price_text: str = ""  # 메뉴판에 적힌 그대로의 가격
    section: str = ""  # 메뉴판의 구역 제목 (식사류, 안주류 …)
    note: str = ""  # 곁에 적힌 작은 글씨 (2인 이상, 원산지 …)
    unclear: bool = False  # 엔진이 '잘 안 보인다'고 표시한 줄
    confidence: float | None = None  # OCR 엔진의 글자 신뢰도 (0~1)


@dataclass
class DishMatch:
    """자료에서 찾은 요리 하나."""

    relation: str  # RELATIONS 의 키
    score: float  # 0~1, 후보 정렬용
    name_ko: str  # 자료에 있는 이름
    matched_text: str  # 메뉴판 글자 중 이 요리에 해당하는 부분
    entry: dict[str, Any]  # 자료 내용 (CatalogEntry.to_dict)

    @property
    def confirmed(self) -> bool:
        return self.relation in CONFIRMED_RELATIONS


@dataclass
class PartResult:
    """조합 메뉴의 한 부분 ('족발+보쌈' 의 '족발')."""

    text: str
    matches: list[DishMatch] = field(default_factory=list)

    @property
    def best(self) -> DishMatch | None:
        return self.matches[0] if self.matches else None


@dataclass
class MenuEntry:
    """메뉴판 한 줄에 대한 최종 결과."""

    text: str
    price: int | None = None
    price_text: str = ""
    section: str = ""
    note: str = ""
    kind: str = "dish"  # KINDS 의 키
    unclear: bool = False
    confidence: float | None = None
    options: list[str] = field(default_factory=list)
    qualifiers: list[str] = field(default_factory=list)
    parts: list[PartResult] = field(default_factory=list)

    @property
    def status(self) -> str:
        """matched: 자료와 확실히 이어짐 / check: 후보는 있으나 확인 필요 / unknown: 자료에 없음"""
        tops = [part.best for part in self.parts]
        if not tops or all(top is None for top in tops):
            return "unknown"
        if all(top is not None and top.confirmed for top in tops) and not self.unclear:
            return "matched"
        return "check"

    @property
    def best(self) -> DishMatch | None:
        """대표 후보 (조합 메뉴면 첫 부분의 후보)."""
        return next((part.best for part in self.parts if part.best), None)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status
        return data


@dataclass
class MenuReadResult:
    """사진 한 장을 읽은 결과."""

    entries: list[MenuEntry] = field(default_factory=list)
    engine: str = ""
    model: str = ""
    elapsed_sec: float = 0.0
    image: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        counts = {"total": len(self.entries), "matched": 0, "check": 0, "unknown": 0}
        for entry in self.entries:
            counts[entry.status] += 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": self.engine,
            "model": self.model,
            "elapsed_sec": self.elapsed_sec,
            "image": self.image,
            "warnings": self.warnings,
            "counts": self.counts(),
            "entries": [entry.to_dict() for entry in self.entries],
        }
