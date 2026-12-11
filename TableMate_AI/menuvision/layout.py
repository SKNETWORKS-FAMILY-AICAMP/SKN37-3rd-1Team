"""OCR 결과(글자 상자들)를 메뉴 줄로 묶는다.

OCR 엔진은 '글자 조각 + 위치'만 준다. 같은 높이에 있는 조각을 한 줄로 묶고,
줄 안에서 가격처럼 보이는 조각을 만나면 그 앞까지를 메뉴 이름으로 본다.

    [김치찌개] ............ [8,000]         → 김치찌개 / 8,000
    [된장찌개] [7,000]   [비빔밥] [9,000]    → 두 메뉴 (메뉴판이 두 단일 때)
    [식사류]             [안주류]           → 가격이 없고 글자가 큰 줄은 구역 제목 (단마다 따로)
    [닭볶음탕] [2인 이상] ... [30,000]       → 이름보다 작은 글씨는 덧붙임 글
    [원산지: 쌀(국내산)] [02-000-0000]       → 메뉴가 아닌 줄은 버린다

글자 모양과 위치만 보고 묶기 때문에 세로쓰기, 많이 기울어진 사진, 이름과 가격이 다른 줄에 있는
메뉴판에서는 틀릴 수 있다. 이 한계는 평가(evaluation.py)의 재현율·정밀도로 드러난다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from statistics import median
from typing import Any, Iterable

from .normalize import hangul_count, looks_like_price, nfc
from .schema import ReadItem

LOW_CONFIDENCE = 0.5  # 이보다 낮으면 '잘 안 보임'으로 표시
ROW_TOLERANCE = 0.6  # 줄 높이의 이 비율 안에 있으면 같은 줄
HEADER_SCALE = 1.15  # 보통 글자보다 이만큼 크면 제목 후보
NOTE_SCALE = 0.75  # 이름보다 이만큼 작으면 덧붙임 글
HEADER_ENDINGS = ("류", "메뉴", "menu")
MAX_HEADER_CHARS = 10
# 메뉴가 아닌 줄: 원산지 표시, 연락처, 영업 안내
NON_MENU = re.compile(
    r"원산지|국내산|수입산|중국산|미국산|호주산|전화|tel|영업\s*시간|주소|예약|포장|배달|카드|현금|wifi|와이파이"
    r"|\d{2,4}[-)\s]\d{3,4}[-\s]\d{4}",
    re.IGNORECASE,
)


@dataclass
class Box:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    conf: float

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def height(self) -> float:
        return self.y1 - self.y0


def to_boxes(raw: Iterable[Any]) -> list[Box]:
    """EasyOCR 형식 [(네 꼭짓점, 글자, 신뢰도), …] 을 Box 목록으로 바꾼다."""
    boxes: list[Box] = []
    for item in raw:
        try:
            points, text, conf = item[0], item[1], item[2]
            xs = [float(p[0]) for p in points]
            ys = [float(p[1]) for p in points]
            conf = float(conf)
        except (TypeError, ValueError, IndexError):
            continue  # 모양이 다른 항목은 건너뛴다
        text = nfc(text)
        if text:
            boxes.append(Box(min(xs), min(ys), max(xs), max(ys), text, conf))
    return boxes


def group_rows(boxes: list[Box]) -> list[list[Box]]:
    """세로 위치가 비슷한 상자를 한 줄로 묶고, 줄 안에서는 왼쪽부터 정렬한다."""
    rows: list[list[Box]] = []
    for box in sorted(boxes, key=lambda b: b.cy):
        if rows:
            current = rows[-1]
            center = sum(b.cy for b in current) / len(current)
            height = median(b.height for b in current)
            if abs(box.cy - center) <= ROW_TOLERANCE * max(height, box.height, 1.0):
                current.append(box)
                continue
        rows.append([box])
    return [sorted(row, key=lambda b: b.x0) for row in rows]


def _letters(text: str) -> int:
    return hangul_count(text) + sum(c.isascii() and c.isalpha() for c in text)


def _is_header_box(box: Box, body_height: float) -> bool:
    text = box.text.replace(" ", "")
    if len(text) > MAX_HEADER_CHARS or _letters(text) < 2:
        return False
    return box.height >= HEADER_SCALE * body_height or text.lower().endswith(HEADER_ENDINGS)


class _Sections:
    """구역 제목을 단(세로 열)별로 기억한다. 두 단 메뉴판에서 왼쪽·오른쪽 제목이 섞이지 않게 한다."""

    def __init__(self) -> None:
        self.headers: list[tuple[float, str]] = []  # (왼쪽 x, 제목) — 왼쪽부터

    def update(self, row: list[Box]) -> None:
        self.headers = [(box.x0, box.text) for box in row]

    def column(self, x: float, slack: float) -> int:
        """x 위치가 몇 번째 단에 속하는가 (제목이 없으면 0)."""
        index = 0
        for i, (x0, _) in enumerate(self.headers):
            if x0 <= x + slack:
                index = i
        return index

    def for_x(self, x: float, slack: float) -> str:
        if not self.headers or self.headers[0][0] > x + slack:
            return ""
        return self.headers[self.column(x, slack)][1]


def _emit(tokens: list[Box], price: str, sections: _Sections, body_height: float) -> ReadItem | None:
    """이름 조각들(+ 작은 글씨)을 메뉴 한 줄로 만든다."""
    main_height = max(b.height for b in tokens)
    name_tokens = [tokens[0]] + [b for b in tokens[1:] if b.height >= NOTE_SCALE * main_height]
    note_tokens = [b for b in tokens[1:] if b.height < NOTE_SCALE * main_height]
    name = " ".join(b.text for b in name_tokens).strip(" .·-:…")
    if _letters(name) < 2:
        return None  # 점선이나 숫자만 있는 조각
    conf = min(b.conf for b in name_tokens)
    return ReadItem(
        text=name,
        price_text=price,
        section=sections.for_x(tokens[0].x0, slack=body_height),
        note=" ".join(b.text for b in note_tokens),
        unclear=conf < LOW_CONFIDENCE,
        confidence=round(conf, 3),
    )


def boxes_to_items(raw: Iterable[Any]) -> list[ReadItem]:
    """OCR 상자 목록을 메뉴 줄(이름 + 가격) 목록으로 바꾼다."""
    boxes = to_boxes(raw)
    if not boxes:
        return []
    body_height = median(b.height for b in boxes)
    sections = _Sections()
    found: list[tuple[int, int, int, ReadItem]] = []  # (제목 묶음 번호, 단, 나온 순서, 메뉴 줄)
    block = 0

    class _Collector:
        """메뉴 줄을 모으면서 '어느 제목 묶음의 몇 번째 단'인지 함께 적어 둔다."""

        def append(self, item: ReadItem, x: float) -> None:
            found.append((block, sections.column(x, body_height), len(found), item))

    items = _Collector()

    for row in group_rows(boxes):
        row_text = " ".join(b.text for b in row)
        has_price = any(looks_like_price(b.text) for b in row)
        if not has_price:
            if NON_MENU.search(row_text):
                continue
            if all(_is_header_box(b, body_height) for b in row):
                sections.update(row)
                block += 1
                continue
            item = _emit(row, "", sections, body_height)  # 가격이 안 적힌 메뉴판도 있다
            if item:
                items.append(item, row[0].x0)
            continue

        pending: list[Box] = []
        for box in row:
            if looks_like_price(box.text):
                if pending:
                    item = _emit(pending, box.text, sections, body_height)
                    if item:
                        items.append(item, pending[0].x0)
                    pending = []
                # 이름 없이 가격만 이어지면(예: '8,000' 뒤에 또 숫자) 버린다
            elif box.text in ("원", "won", "₩"):
                continue
            else:
                pending.append(box)
        if pending and not NON_MENU.search(" ".join(b.text for b in pending)):
            item = _emit(pending, "", sections, body_height)  # 줄 끝에 가격 없이 남은 이름
            if item:
                items.append(item, pending[0].x0)
    # 두 단 메뉴판은 왼쪽 단을 다 읽은 뒤 오른쪽 단으로 넘어가는 순서로 돌려준다
    return [item for _, _, _, item in sorted(found, key=lambda f: f[:3])]
