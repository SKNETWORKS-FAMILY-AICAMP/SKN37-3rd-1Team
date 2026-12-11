"""메뉴판 글자 정리 — 이름 비교용 키, 자모 분해, 조합 메뉴 나누기, 가격 읽기."""
from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
ALIAS_FILE = "menu_aliases.yaml"

# ── 한글 자모 ────────────────────────────────────────────────
_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JONG = [""] + list("ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ")
_JONG_SIOT = _JONG.index("ㅅ")
# 된소리·겹받침·이중모음은 기본 자모로 한 번 더 푼다.
# "돈까스/돈가스", "찌개/찌게"처럼 메뉴판에서 흔한 차이가 자모 한 개 차이로 계산되게 하기 위해서다.
_SPLIT = {
    "ㄲ": "ㄱㄱ", "ㄸ": "ㄷㄷ", "ㅃ": "ㅂㅂ", "ㅆ": "ㅅㅅ", "ㅉ": "ㅈㅈ",
    "ㄳ": "ㄱㅅ", "ㄵ": "ㄴㅈ", "ㄶ": "ㄴㅎ", "ㄺ": "ㄹㄱ", "ㄻ": "ㄹㅁ", "ㄼ": "ㄹㅂ",
    "ㄽ": "ㄹㅅ", "ㄾ": "ㄹㅌ", "ㄿ": "ㄹㅍ", "ㅀ": "ㄹㅎ", "ㅄ": "ㅂㅅ",
    "ㅐ": "ㅏㅣ", "ㅒ": "ㅑㅣ", "ㅔ": "ㅓㅣ", "ㅖ": "ㅕㅣ", "ㅘ": "ㅗㅏ", "ㅙ": "ㅗㅏㅣ",
    "ㅚ": "ㅗㅣ", "ㅝ": "ㅜㅓ", "ㅞ": "ㅜㅓㅣ", "ㅟ": "ㅜㅣ", "ㅢ": "ㅡㅣ",
}  # fmt: skip
_HANGUL_BASE, _HANGUL_END = 0xAC00, 0xD7A3


def nfc(text: object) -> str:
    """유니코드 정규화 + 공백 정리. (맥에서 만든 파일의 풀어쓴 한글도 한 글자로 합친다)"""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(text or ""))).strip()


def normalize_key(text: object) -> str:
    """비교용 키: 한글·영문 소문자·숫자만 남긴다. 띄어쓰기와 기호 차이를 없앤다."""
    return re.sub(r"[^가-힣a-z0-9]", "", nfc(text).lower())


def to_jamo(text: str) -> str:
    """한글을 자모로 푼다. '김치' → 'ㄱㅣㅁㅊㅣ'"""
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if _HANGUL_BASE <= code <= _HANGUL_END:
            offset = code - _HANGUL_BASE
            for jamo in (_CHO[offset // 588], _JUNG[(offset % 588) // 28], _JONG[offset % 28]):
                out.append(_SPLIT.get(jamo, jamo))
        else:
            out.append(ch)
    return "".join(out)


def hangul_count(text: str) -> int:
    return sum(1 for ch in text if _HANGUL_BASE <= ord(ch) <= _HANGUL_END)


def _drop_sai_siot(key: str) -> str:
    """'국' 앞 글자의 사이시옷을 뗀다: 순댓국 → 순대국, 만둣국 → 만두국.

    메뉴판은 '순대국', 자료는 '순댓국'처럼 엇갈려 쓰는 일이 많아 한쪽으로 맞춘다.
    """
    chars = list(key)
    for i in range(len(chars) - 1):
        code = ord(chars[i])
        if chars[i + 1] == "국" and _HANGUL_BASE <= code <= _HANGUL_END:
            if (code - _HANGUL_BASE) % 28 == _JONG_SIOT:
                chars[i] = chr(code - _JONG_SIOT)
    return "".join(chars)


# ── 표기 사전 ────────────────────────────────────────────────
@dataclass(frozen=True)
class AliasRules:
    replacements: tuple[tuple[str, str], ...] = ()
    drink_keywords: tuple[str, ...] = ()
    set_suffixes: tuple[str, ...] = ()

    def canon(self, text: object) -> str:
        """표기를 통일한 비교용 키. 사진에서 읽은 이름과 자료의 이름에 똑같이 적용한다."""
        key = normalize_key(text)
        for src, dst in self.replacements:
            if src in key:
                key = key.replace(src, dst)
        return _drop_sai_siot(key)


@lru_cache(maxsize=4)
def _load_rules(path_str: str, mtime: float) -> AliasRules:
    data = yaml.safe_load(Path(path_str).read_text(encoding="utf-8")) or {}
    pairs: list[tuple[str, str]] = []
    for entry in data.get("replacements") or []:
        if not isinstance(entry, dict) or not entry.get("from") or not entry.get("to"):
            logger.warning("표기 사전 항목을 건너뜁니다 (from/to 없음): %r", entry)
            continue
        pairs.append((normalize_key(entry["from"]), normalize_key(entry["to"])))
    return AliasRules(
        replacements=tuple(pairs),
        drink_keywords=tuple(normalize_key(w) for w in data.get("drink_keywords") or [] if w),
        set_suffixes=tuple(normalize_key(w) for w in data.get("set_suffixes") or [] if w),
    )


def load_alias_rules(path: Path | None = None) -> AliasRules:
    """표기 사전을 읽는다. 파일이 없거나 깨져도 빈 규칙으로 계속 동작한다."""
    path = Path(path or CONFIG_DIR / ALIAS_FILE)
    try:
        return _load_rules(str(path), path.stat().st_mtime)
    except FileNotFoundError:
        logger.warning("표기 사전 파일이 없습니다: %s (규칙 없이 진행)", path)
    except (yaml.YAMLError, OSError, TypeError, ValueError, AttributeError) as exc:
        logger.warning("표기 사전을 읽지 못했습니다: %s (%s)", path, type(exc).__name__)
    return AliasRules()


# ── 메뉴 이름 나누기 ─────────────────────────────────────────
_PAREN = re.compile(r"[(\[{（【]([^()\[\]{}（）【】]*)[)\]}）】]")
_COMBO_SPLIT = re.compile(r"\s*(?:\+|&|/|,|·|\bor\b|또는)\s*", re.IGNORECASE)
_QTY_UNIT = r"(?:인분|인|개|마리|줄|판|접시|조각|장|알|kg|g|ml|l|pcs|pc|p|ea)"
# 이름 끝에 붙은 '추가', 수량, (띄어 쓴) 크기 표시
_TRAILING = re.compile(
    rf"(?:\s*추가|\s*\d+\s*(?:인분|인)\s*(?:이상|부터)|\s*\d+(?:\.\d+)?\s*{_QTY_UNIT}|\s+(?:대|중|소|특|특대|곱빼기))$",
    re.IGNORECASE,
)
_LEADING_QTY = re.compile(rf"^\d+(?:\.\d+)?\s*{_QTY_UNIT}\s*", re.IGNORECASE)


_QUANTITY_ONLY = re.compile(rf"(?:추가)?\s*\d+(?:\.\d+)?\s*{_QTY_UNIT}?\s*(?:추가)?", re.IGNORECASE)


def is_quantity_only(text: object) -> bool:
    """'10개', '추가 7개', '2인분'처럼 요리 이름 없이 수량만 적힌 글자인가."""
    return bool(_QUANTITY_ONLY.fullmatch(nfc(text)))


@dataclass
class ParsedName:
    """메뉴판 한 줄의 이름을 뜯어 본 결과."""

    text: str  # 정리한 원래 글자
    parts: list[str] = field(default_factory=list)  # 조합 메뉴의 각 요리 ("족발+보쌈" → 족발, 보쌈)
    options: list[str] = field(default_factory=list)  # 괄호 안의 선택 사항 ("(물/비빔)" → 물, 비빔)
    qualifiers: list[str] = field(default_factory=list)  # 떼어 낸 꼬리말 ("추가", "2인분", "대")


def _strip_trailing(text: str, qualifiers: list[str]) -> str:
    while True:
        match = _TRAILING.search(text)
        if not match or match.start() == 0:
            return text.strip()
        qualifiers.append(match.group(0).strip())
        text = text[: match.start()]


def parse_menu_text(text: object) -> ParsedName:
    """'막국수(물/비빔)', '족발+보쌈 세트', '순두부찌개 추가' 같은 이름을 요리 단위로 나눈다."""
    clean = nfc(text)
    parsed = ParsedName(text=clean)

    def take_option(match: re.Match) -> str:
        inner = match.group(1).strip()
        if inner:
            parsed.options.extend(p for p in _COMBO_SPLIT.split(inner) if p)
        return " "

    body = clean
    for _ in range(3):  # 겹친 괄호까지 처리
        body, count = _PAREN.subn(take_option, body)
        if not count:
            break
    body = re.sub(r"[()\[\]{}（）【】]", " ", body)  # 짝이 안 맞는 괄호는 지운다

    for raw in _COMBO_SPLIT.split(body):
        part = _strip_trailing(nfc(raw), parsed.qualifiers)
        leading = _LEADING_QTY.match(part)
        if leading and leading.end() < len(part):
            parsed.qualifiers.append(leading.group(0).strip())
            part = part[leading.end() :].strip()
        if part:
            parsed.parts.append(part)
    return parsed


# ── 가격 ─────────────────────────────────────────────────────
_PRICE_MAN = re.compile(r"(\d+(?:\.\d+)?)\s*만\s*(\d{1,4})?\s*(?:천)?\s*원?")
_PRICE_CHEON = re.compile(r"(\d+(?:\.\d+)?)\s*천\s*원?")
_PRICE_PLAIN = re.compile(r"(?<![\d.])(\d{1,3}(?:,\d{3})+|\d{3,7})(?![\d.])")
_PRICE_SHORT = re.compile(r"(?<![\d.,])(\d{1,3}\.\d)(?![\d.,])")  # "8.0", "12.5" = 천 원 단위 줄임 표기
_PHONE = re.compile(r"\d{2,4}[-)\s.]\d{3,4}[-\s.]\d{4}")
_PRICE_CHARS = re.compile(r"[\d,.\s~₩원만천\-]+")
MIN_PRICE, MAX_PRICE = 100, 3_000_000


def parse_price(text: object) -> int | None:
    """가격 글자를 원 단위 정수로 바꾼다. 확실하지 않으면 None.

    '8,000' '8000원' '₩8,000' → 8000 / '8.0' '8.5' → 8000, 8500 (메뉴판의 천 원 단위 줄임 표기)
    '1만 5천원' '1.5만원' → 15000 / '8천원' → 8000 / 범위('12,000~15,000')는 앞의 값
    """
    raw = nfc(text)
    if not raw or _PHONE.search(raw):  # 전화번호는 가격이 아니다
        return None
    value: float | None = None

    match = _PRICE_MAN.search(raw)
    if match and "만" in match.group(0):
        value = float(match.group(1)) * 10_000
        tail = match.group(2)
        if tail:
            value += int(tail) * (1000 if "천" in match.group(0) and len(tail) <= 2 else 1)
    if value is None:
        match = _PRICE_CHEON.search(raw)
        if match:
            value = float(match.group(1)) * 1000
    if value is None:
        match = _PRICE_PLAIN.search(raw)
        if match:
            value = float(match.group(1).replace(",", ""))
    if value is None:
        match = _PRICE_SHORT.search(raw)
        if match:
            value = float(match.group(1)) * 1000

    if value is None:
        return None
    price = int(round(value))
    return price if MIN_PRICE <= price <= MAX_PRICE else None


def looks_like_price(text: str) -> bool:
    """글자 조각이 가격처럼 보이는가 (OCR 결과에서 이름과 가격을 가를 때 쓴다)."""
    raw = nfc(text)
    return bool(raw) and _PRICE_CHARS.fullmatch(raw) is not None and parse_price(raw) is not None
