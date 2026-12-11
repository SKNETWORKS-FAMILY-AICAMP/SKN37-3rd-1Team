"""글자 정리 테스트 — 비교용 키, 자모, 표기 통일, 이름 나누기, 가격 읽기."""
import unicodedata

import pytest
import yaml

from menuvision.normalize import (
    CONFIG_DIR,
    AliasRules,
    hangul_count,
    is_quantity_only,
    load_alias_rules,
    looks_like_price,
    nfc,
    normalize_key,
    parse_menu_text,
    parse_price,
    to_jamo,
)


@pytest.fixture
def rules():
    return load_alias_rules()


# ── 비교용 키·자모 ───────────────────────────────────────────
def test_key_ignores_spaces_symbols_and_case():
    assert normalize_key("  김치 찌개 ") == "김치찌개"
    assert normalize_key("LA 갈비") == normalize_key("la갈비") == "la갈비"
    assert normalize_key("족발+보쌈 (대)") == "족발보쌈대"
    assert normalize_key(None) == "" and normalize_key("★☆") == ""


def test_decomposed_hangul_from_mac_files_is_recomposed():
    decomposed = unicodedata.normalize("NFD", "김치찌개")
    assert decomposed != "김치찌개" and len(decomposed) > 4
    assert nfc(decomposed) == "김치찌개" and normalize_key(decomposed) == "김치찌개"


def test_jamo_splits_tense_consonants_and_compound_vowels():
    assert to_jamo("김치") == "ㄱㅣㅁㅊㅣ"
    assert to_jamo("까") == "ㄱㄱㅏ"  # 된소리는 기본 자모 두 개로
    assert to_jamo("개") == "ㄱㅏㅣ" and to_jamo("게") == "ㄱㅓㅣ"  # 찌개/찌게 가 자모 하나 차이가 된다
    assert to_jamo("닭") == "ㄷㅏㄹㄱ"  # 겹받침
    assert to_jamo("LA갈비") == "LAㄱㅏㄹㅂㅣ"
    assert hangul_count("LA갈비 2인") == 3


# ── 표기 통일 ────────────────────────────────────────────────
@pytest.mark.parametrize(
    "board, standard",
    [
        ("김치찌게", "김치찌개"),
        ("육계장", "육개장"),
        ("떡볶기", "떡볶이"),
        ("돈까스", "돈가스"),
        ("쭈꾸미볶음", "주꾸미볶음"),
        ("닭도리탕", "닭볶음탕"),
        ("오뎅탕", "어묵탕"),
        ("모듬전", "모둠전"),
        ("아구찜", "아귀찜"),
        ("달걀말이", "계란말이"),
        ("순댓국", "순대국"),  # 사이시옷은 떼는 쪽으로 통일
        ("떡만둣국", "떡만두국"),
        ("북엇국", "북어국"),
    ],
)
def test_board_spelling_and_data_spelling_get_the_same_key(rules, board, standard):
    assert rules.canon(board) == rules.canon(standard)


@pytest.mark.parametrize("name", ["김치찌개", "곰탕", "콩탕", "비빔밥", "잣국수", "LA갈비", "막국수(물/비빔)"])
def test_canon_is_stable_when_applied_twice(rules, name):
    assert rules.canon(rules.canon(name)) == rules.canon(name)


def test_different_dishes_keep_different_keys(rules):
    pairs = [("곰탕", "콩탕"), ("조기구이", "조개구이"), ("전주비빔밥", "진주비빔밥"), ("미역국", "미역죽")]
    for a, b in pairs:
        assert rules.canon(a) != rules.canon(b)


def test_alias_file_quality(rules):
    raw = yaml.safe_load((CONFIG_DIR / "menu_aliases.yaml").read_text(encoding="utf-8"))
    pairs = rules.replacements
    assert len(pairs) == len(raw["replacements"]) >= 15  # 건너뛴 항목이 없어야 한다
    sources = [src for src, _ in pairs]
    assert len(sources) == len(set(sources))
    for src, dst in pairs:
        assert src != dst and hangul_count(src) >= 2 and hangul_count(dst) >= 2
    # 규칙끼리 물고 물리면 결과가 적용 순서에 따라 달라진다: 바꾼 결과에 다른 규칙의 대상이 생기면 안 된다
    for _, dst in pairs:
        assert not any(src in dst for src in sources), dst
    assert "소주" in rules.drink_keywords and "정식" in rules.set_suffixes


def test_missing_or_broken_alias_file_falls_back_to_no_rules(tmp_path):
    assert load_alias_rules(tmp_path / "none.yaml") == AliasRules()
    broken = tmp_path / "broken.yaml"
    broken.write_text("replacements: [unclosed", encoding="utf-8")
    assert load_alias_rules(broken) == AliasRules()
    partial = tmp_path / "partial.yaml"
    partial.write_text("replacements:\n  - {from: 찌게}\n  - {from: 찌게, to: 찌개}\n  - text\n", encoding="utf-8")
    assert load_alias_rules(partial).replacements == (("찌게", "찌개"),)
    assert AliasRules().canon("김치찌게") == "김치찌게"  # 규칙이 없으면 글자만 정리한다


# ── 메뉴 이름 나누기 ─────────────────────────────────────────
@pytest.mark.parametrize(
    "text, parts, options, qualifiers",
    [
        ("김치찌개", ["김치찌개"], [], []),
        ("족발+보쌈", ["족발", "보쌈"], [], []),
        ("골뱅이&소면", ["골뱅이", "소면"], [], []),
        ("물냉면/비빔냉면", ["물냉면", "비빔냉면"], [], []),
        ("후라이드치킨 or 양념치킨", ["후라이드치킨", "양념치킨"], [], []),
        ("막국수(물/비빔)", ["막국수"], ["물", "비빔"], []),
        ("보쌈 (대)", ["보쌈"], ["대"], []),
        ("닭볶음탕（반마리）", ["닭볶음탕"], ["반마리"], []),  # 전각 괄호
        ("순두부찌개 추가", ["순두부찌개"], [], ["추가"]),
        ("공기밥추가", ["공기밥"], [], ["추가"]),
        ("갈비탕 특", ["갈비탕"], [], ["특"]),
        ("한우 불고기 2인분", ["한우 불고기"], [], ["2인분"]),
        ("삼겹살 180g", ["삼겹살"], [], ["180g"]),
        ("닭도리탕 (중) 2인 이상", ["닭도리탕"], ["중"], ["2인 이상"]),
        ("2인 정식세트", ["정식세트"], [], ["2인"]),
        ("순대", ["순대"], [], []),  # '대'로 끝나도 크기 표시로 떼지 않는다
        ("특수부위", ["특수부위"], [], []),
        ("짜장면(곱빼기", ["짜장면"], [], ["곱빼기"]),  # 짝이 안 맞는 괄호는 지우고 읽는다
        ("", [], [], []),
        ("(대)", [], ["대"], []),
    ],
)
def test_parse_menu_text(text, parts, options, qualifiers):
    parsed = parse_menu_text(text)
    assert (parsed.parts, parsed.options, parsed.qualifiers) == (parts, options, qualifiers)


@pytest.mark.parametrize("text", ["10개", "28개", "추가 7개", "추가7개", "2인분", "500ml", "3"])
def test_quantity_only_text(text):
    assert is_quantity_only(text)


@pytest.mark.parametrize("text", ["김치찌개", "공기밥 추가", "LA갈비", "33찌개", "", "추가"])
def test_names_are_not_quantity_only(text):
    assert not is_quantity_only(text)


# ── 가격 ─────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "text, price",
    [
        ("8,000", 8000),
        ("8000", 8000),
        ("8,000원", 8000),
        ("₩ 12,500", 12500),
        ("15000 원", 15000),
        ("8.0", 8000),  # 천 원 단위 줄임 표기
        ("8.5", 8500),
        ("30.0", 30000),
        ("1.0", 1000),
        ("8천원", 8000),
        ("1만원", 10000),
        ("1.5만원", 15000),
        ("1만 5천원", 15000),
        ("12,000~15,000", 12000),  # 범위는 앞의 값
        ("소 25,000", 25000),
        ("500", 500),
        (8000, 8000),
    ],
)
def test_parse_price(text, price):
    assert parse_price(text) == price


@pytest.mark.parametrize("text", ["", None, "시가", "싯가", "문의", "0", "50", "9,999,999", "02-123-4567", "abc"])
def test_uncertain_prices_are_none(text):
    assert parse_price(text) is None


def test_phone_number_is_not_a_price_token():
    assert not looks_like_price("02-123-4567")
    assert not looks_like_price("김치찌개")
    assert not looks_like_price("2인 이상")
    assert looks_like_price("8,000") and looks_like_price("8.0") and looks_like_price("15,000원")
