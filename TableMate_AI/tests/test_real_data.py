"""팀의 실제 CSV 로 하는 검사 — data/preprocessed 에 파일이 있을 때만 실행된다 (없으면 건너뜀).

자료를 새로 전처리했거나 config/menu_aliases.yaml 을 고쳤을 때 `python -m pytest` 로 확인한다.
"""
import pytest

from menuvision.catalog import SOURCES, Catalog, _read_csv
from menuvision.matcher import Matcher
from menuvision.normalize import is_quantity_only
from menuvision.schema import ReadItem
from menuvision.settings import ROOT

DATA = ROOT / "data" / "preprocessed"
HAS_DATA = all(list(DATA.glob(spec["pattern"])) for spec in SOURCES.values()) if DATA.exists() else False
pytestmark = pytest.mark.skipif(not HAS_DATA, reason="data/preprocessed 에 실제 CSV 가 없음")


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load(DATA)


@pytest.fixture(scope="module")
def rows(catalog):
    return {
        source: _read_csv(DATA / catalog.files[source], SOURCES[source]["required"]) for source in catalog.files
    }


def test_alias_rules_do_not_merge_different_dishes_of_the_800_list(catalog, rows):
    """표기 통일 규칙 때문에 800선의 서로 다른 요리가 한 항목으로 합쳐지면 안 된다."""
    names = {row["ko_name"] for row in rows["menu800"]}
    merged = [e.spellings for e in catalog.entries.values() if e.menu800 and len(names & set(e.spellings)) > 1]
    assert merged == []
    assert sum(1 for e in catalog.entries.values() if e.menu800) == len(names)


def test_every_name_in_the_data_is_found_exactly(catalog, rows):
    matcher = Matcher(catalog)
    columns = {"menu800": "ko_name", "aihub": "food_name_ko", "recipe": "RCP_NM"}
    for source, column in columns.items():
        for name in {row[column] for row in rows[source]}:
            if is_quantity_only(name) or not catalog.rules.canon(name):
                continue
            entry = matcher.match_item(ReadItem(name))
            top = entry.parts[0].best
            assert top is not None and top.relation == "exact", (source, name)


def test_canon_is_stable_for_every_name(catalog):
    for key in catalog.entries:
        assert catalog.rules.canon(key) == key


def test_observation_counts_add_up(catalog, rows):
    total = sum(e.aihub["observations"] for e in catalog.entries.values() if e.aihub)
    assert total == len(rows["aihub"]) - catalog.skipped["aihub"]
    for entry in catalog.entries.values():
        if entry.aihub:
            assert all(count <= entry.aihub["observations"] for count in entry.aihub["allergens"].values())
            assert all(count <= entry.aihub["observations"] for count in entry.aihub["ingredients"].values())


def test_every_dish_of_the_800_list_can_be_browsed_by_kind(catalog, rows):
    """분류별 한식 화면: 빠지는 요리가 없고, 자료의 분류 이름이 모두 화면의 종류로 묶인다 ('기타'로 떨어지지 않는다)."""
    import re
    from types import SimpleNamespace

    from menuvision import service

    vision = SimpleNamespace(catalog=catalog)
    listing = service.browse_dishes(vision)
    assert sum(c["count"] for c in listing["categories"]) == len({row["ko_name"] for row in rows["menu800"]})
    assert len(listing["categories"]) <= service.MAX_CATEGORIES  # 한 번에 고를 수 있는 분류 수 안이다

    app_js = (ROOT / "web" / "src" / "app.js").read_text(encoding="utf-8")
    known = set(re.findall(r"'([^']+)': '\w+'", re.search(r"const CAT_KO = \{(.*?)\};", app_js).group(1)))
    assert [c["name"] for c in listing["categories"] if c["name"].split(" [")[0].strip() not in known] == []

    largest = max(listing["categories"], key=lambda c: c["count"])
    assert largest["count"] <= service.MAX_BROWSE  # 분류 하나를 한 화면에 모두 보여 줄 수 있다
    assert service.browse_dishes(vision, [largest["name"]])["total"] == largest["count"]


def test_recommendation_pool_has_records_to_check(catalog):
    """기호에 맞는 추천이 고르는 요리들: 메뉴판 자료에도 나오는 요리이고, 대부분 재료 기록이 있다."""
    from types import SimpleNamespace

    from menuvision import service

    pool = service.browse_dishes(SimpleNamespace(catalog=catalog), popular=True)
    assert 50 <= pool["total"] <= service.MAX_POPULAR and len(pool["dishes"]) == pool["total"]  # 잘리지 않는다
    assert all(d["observations"] > 0 and d["desc"].get("ko") and d["names"].get("en") for d in pool["dishes"])
    with_records = sum(1 for d in pool["dishes"] if d["ingredients"] or d["allergens"])
    assert with_records >= pool["total"] * 0.9


def test_a_dish_plus_extra_uses_the_dish_itself(catalog):
    """실제 자료에는 '된장찌개추가'처럼 '추가'가 붙은 이름이 따로 있다. 메뉴판의 '된장찌개(추가)'는 원래 요리(800선 설명이 있는 된장찌개)로 이어져야 한다."""
    matcher = Matcher(catalog)
    extra = sorted(key for key in catalog.entries if key.endswith("추가") and key[:-2] in catalog.entries)
    assert "된장찌개추가" in extra
    for key in extra:
        base = catalog.entries[key[:-2]].name_ko
        for text in (f"{base}(추가)", f"{base} 추가"):
            entry = matcher.match_item(ReadItem(text))
            assert [part.best.name_ko if part.best else None for part in entry.parts] == [base], text
    best = matcher.match_item(ReadItem("된장찌개(추가)", "2,000")).parts[0].best
    assert best.name_ko == "된장찌개" and "menu800" in best.entry["sources"]
