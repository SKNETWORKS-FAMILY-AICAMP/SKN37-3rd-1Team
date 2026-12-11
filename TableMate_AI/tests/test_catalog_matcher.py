"""자료 색인과 이름 잇기 테스트 (테스트용으로 지어낸 작은 자료 사용)."""
import pytest

from menuvision.catalog import Catalog
from menuvision.matcher import Matcher
from menuvision.schema import ReadItem
from menuvision.settings import ConfigError
from tests.conftest import write_test_data


def relations(entry):
    """[(메뉴판 글자, [(관계, 자료의 이름), …]), …]"""
    return [(part.text, [(m.relation, m.name_ko) for m in part.matches]) for part in entry.parts]


# ── 자료 색인 ────────────────────────────────────────────────
def test_three_sources_are_merged_by_dish_name(catalog):
    stats = catalog.stats()
    assert stats["files"] == {
        "menu800": "menu800.csv", "aihub": "aihub_menu_korean_clean.csv", "recipe": "COOKRCP01_preprocessed.csv",
    }  # fmt: skip
    assert stats["rows"] == {"menu800": 23, "aihub": 18, "recipe": 3}

    entry = catalog.get("김치찌개")
    assert entry.sources == ["menu800", "aihub", "recipe"]
    assert entry.menu800["no"] == "001" and entry.menu800["name"]["en"] == "Kimchi Stew"
    assert entry.menu800["desc"]["ko"] == "테스트용 설명: 김치찌개"
    assert entry.recipes == [
        {"rcp_seq": "9001", "name": "김치찌개", "category": "국&찌개"},
        {"rcp_seq": "9003", "name": "김치 찌개", "category": "국&찌개"},  # 띄어쓰기만 다른 이름도 같은 요리로 묶인다
    ]


def test_menu_board_observations_are_counted_not_overwritten(catalog):
    aihub = catalog.get("김치찌개").aihub
    assert aihub["observations"] == 3
    assert aihub["ingredients"] == {"김치": 3, "돼지고기": 1, "두부": 1}
    assert aihub["allergens"] == {"돼지고기": 1, "콩": 1}  # 가게마다 다르게 기록된 것을 합치되 횟수를 남긴다
    assert aihub["allergen_labeled"] == 2  # 3건 중 1건은 알레르기 기록이 비어 있다
    assert aihub["spicy_levels"] == {2: 1}
    assert aihub["name"]["en"] == "Kimchi Jjigae" and aihub["food_subtype"] == "찌개"


def test_spelling_variants_share_one_entry(catalog):
    entry = catalog.get("순대국")
    assert entry is catalog.get("순댓국")
    assert entry.name_ko == "순댓국"  # 보여 줄 이름은 800선 표기
    assert dict(entry.spellings) == {"순댓국": 1, "순대국": 2}
    assert catalog.get("닭도리탕").name_ko == "닭볶음탕"
    assert catalog.get("오뎅탕").name_ko == "오뎅탕"  # 800선에 없으면 메뉴판에서 가장 많이 쓰인 표기


def test_quantity_rows_from_the_labels_are_left_out(catalog):
    assert catalog.get("10개") is None
    assert catalog.stats()["skipped_rows"] == {"aihub": 1}


def test_trusted_names_exclude_one_off_menu_board_names(catalog):
    assert "한번만나온세트" in catalog.entries  # 정확히 같은 이름으로는 찾을 수 있지만
    assert "한번만나온세트" not in catalog.trusted_keys  # 오타 후보나 기본 요리로는 쓰지 않는다
    assert "한번만나온세트" not in catalog.base_keys
    assert "김치찌개" in catalog.base_keys and "라면" in catalog.base_keys
    assert "간장" not in catalog.base_keys  # 양념 이름은 '○○의 한 종류' 판단에 쓰지 않는다
    assert "밥" not in catalog.base_keys  # 한 글자 이름도 쓰지 않는다


def test_catalog_works_with_only_some_files(tmp_path):
    only_menu800 = Catalog.load(write_test_data(tmp_path / "a", sources=("menu800",)))
    assert list(only_menu800.files) == ["menu800"]
    assert only_menu800.get("김치찌개").aihub is None
    only_aihub = Catalog.load(write_test_data(tmp_path / "b", sources=("aihub",)))
    assert only_aihub.get("김치찌개").menu800 is None and only_aihub.get("김치찌개").aihub["observations"] == 3


def test_file_name_variants_are_found(tmp_path):
    folder = write_test_data(tmp_path / "data")
    (folder / "aihub_menu_korean_clean.csv").rename(folder / "aihub_menu_korean_missing_clean.csv")
    assert Catalog.load(folder).files["aihub"] == "aihub_menu_korean_missing_clean.csv"


def test_no_data_tells_where_to_put_files(tmp_path):
    with pytest.raises(ConfigError, match="menu800\\*.csv"):
        Catalog.load(tmp_path / "empty")


def test_wrong_columns_are_reported_by_name(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "menu800.csv").write_text("번호,이름\n1,김치찌개\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="menu800.csv.*ko_name"):
        Catalog.load(folder)


def test_broken_list_cells_do_not_break_loading(tmp_path):
    folder = write_test_data(tmp_path / "data")
    path = folder / "aihub_menu_korean_clean.csv"
    text = path.read_text(encoding="utf-8-sig")
    path.write_text(text + '한식,밥,깨진밥,r,Broken,,,,"[쌀, 보리",,,,,쌀,7,,x\n', encoding="utf-8-sig")
    aihub = Catalog.load(folder).get("깨진밥").aihub
    assert aihub["ingredients"] == {"쌀": 1, "보리": 1} and aihub["allergens"] == {"쌀": 1}
    assert aihub["spicy_levels"] == {}  # 1~3 이 아닌 값은 버린다


# ── 이름 잇기: 확인 없이 써도 되는 관계 ──────────────────────
@pytest.mark.parametrize(
    "text, relation, name",
    [
        ("김치찌개", "exact", "김치찌개"),
        ("김치 찌개", "exact", "김치찌개"),
        ("김치찌게", "alias", "김치찌개"),  # 맞춤법이 다른 표기
        ("순대국", "exact", "순댓국"),  # 자료(메뉴판 관측)에 있는 표기
        ("닭도리탕", "exact", "닭볶음탕"),
        ("만두국", "alias", "만둣국"),  # 사이시옷
        ("어묵탕", "alias", "오뎅탕"),
        ("밥", "exact", "밥"),
        ("LA갈비", "exact", "LA갈비"),
        ("la 갈비", "exact", "LA갈비"),
        ("불고기 정식", "set", "불고기"),
        ("보쌈세트", "set", "보쌈"),
        ("칼국수사리", "addon", "칼국수"),
        ("우삼겹사리", "addon", "우삼겹"),
    ],
)
def test_confirmed_relations(matcher, text, relation, name):
    entry = matcher.match_item(ReadItem(text))
    assert relations(entry) == [(entry.parts[0].text, [(relation, name)])]
    assert entry.status == "matched"


def test_whole_name_in_the_data_is_not_split(matcher):
    entry = matcher.match_item(ReadItem("돼지보쌈+어리굴젓"))
    assert relations(entry) == [("돼지보쌈+어리굴젓", [("exact", "돼지보쌈+어리굴젓")])]
    entry = matcher.match_item(ReadItem("막국수(물/비빔)"))
    assert relations(entry) == [("막국수(물/비빔)", [("exact", "막국수(물/비빔)")])] and entry.options == ["물", "비빔"]


def test_combined_menu_is_matched_part_by_part(matcher):
    entry = matcher.match_item(ReadItem("족발+보쌈", "45,000"))
    assert relations(entry) == [("족발", [("exact", "족발")]), ("보쌈", [("exact", "보쌈")])]
    assert entry.status == "matched" and entry.price == 45000

    mixed = matcher.match_item(ReadItem("족발+처음보는것"))
    assert relations(mixed) == [("족발", [("exact", "족발")]), ("처음보는것", [])]
    assert mixed.status == "check"  # 일부만 이어지면 확인이 필요하다


def test_size_and_quantity_are_set_aside_before_matching(matcher):
    entry = matcher.match_item(ReadItem("닭도리탕 (중) 2인 이상", "30,000"))
    assert relations(entry) == [("닭도리탕", [("exact", "닭볶음탕")])]
    assert entry.options == ["중"] and entry.qualifiers == ["2인 이상"]
    assert relations(matcher.match_item(ReadItem("삼계탕 특"))) == [("삼계탕", [("exact", "삼계탕")])]


# ── 이름 잇기: 확인이 필요한 관계 ────────────────────────────
@pytest.mark.parametrize(
    "text, name",
    [
        ("삼게탕", "삼계탕"),
        ("해물파젼", "해물파전"),
        ("비범밥", "비빔밥"),  # 실제 OCR 이 낸 오독
        ("보쌍", "보쌈"),  # 두 글자 이름: 자모 1개 차이
        ("잡체", "잡채"),
        ("오덩탕", "오뎅탕"),  # 자료의 원래 표기(오뎅탕)와 비교해야 찾을 수 있다
    ],
)
def test_near_names_are_offered_as_candidates_to_confirm(matcher, text, name):
    entry = matcher.match_item(ReadItem(text))
    assert relations(entry)[0][1][0] == ("typo", name)
    assert entry.status == "check" and not entry.best.confirmed


def test_names_one_letter_apart_stay_separate_when_read_correctly(matcher):
    """'조기구이/조개구이', '전주/진주비빔밥'처럼 닮은 요리도 정확히 읽히면 각자 자기 요리로 이어진다."""
    for name in ("조기구이", "조개구이", "전주비빔밥", "진주비빔밥", "곰탕", "콩탕"):
        assert relations(matcher.match_item(ReadItem(name))) == [(name, [("exact", name)])]


def test_misread_name_between_two_dishes_shows_both(matcher):
    entry = matcher.match_item(ReadItem("조게구이"))  # 조개구이? 조기구이?
    names = [m.name_ko for m in entry.parts[0].matches]
    assert names[0] == "조개구이" and "조기구이" in names
    assert entry.status == "check"


def test_short_names_need_a_single_letter_difference(matcher):
    assert relations(matcher.match_item(ReadItem("공탕"))) == [("공탕", [("typo", "곰탕"), ("typo", "콩탕")])]
    assert relations(matcher.match_item(ReadItem("골팅"))) == [("골팅", [])]  # 자모 2개 차이는 후보로 내지 않는다


def test_name_ending_with_a_known_dish_is_a_variant(matcher):
    entry = matcher.match_item(ReadItem("참치김치찌개"))
    assert relations(entry) == [("참치김치찌개", [("variant", "김치찌개")])]
    assert entry.status == "check"
    assert relations(matcher.match_item(ReadItem("치즈라면"))) == [("치즈라면", [("variant", "라면")])]


def test_dish_inside_a_name_is_only_related(matcher):
    entry = matcher.match_item(ReadItem("김치찌개전골"))
    assert relations(entry) == [("김치찌개전골", [("related", "김치찌개")])]
    assert entry.best.score < 0.6


def test_seasoning_names_do_not_create_relations(matcher):
    assert relations(matcher.match_item(ReadItem("마늘간장"))) == [("마늘간장", [])]


def test_candidate_count_and_threshold_are_configurable(catalog):
    strict = Matcher(catalog, typo_threshold=0.95)
    assert relations(strict.match_item(ReadItem("삼게탕"))) == [("삼게탕", [])]
    one = Matcher(catalog, max_candidates=1)
    assert len(one.match_item(ReadItem("공탕")).parts[0].matches) == 1


# ── 요리가 아닌 줄 ───────────────────────────────────────────
@pytest.mark.parametrize(
    "text, kind, status",
    [
        ("소주", "drink", "unknown"),
        ("생맥주 500cc", "drink", "unknown"),
        ("10개", "other", "unknown"),
        ("추가 7개", "other", "unknown"),
        ("Bibimbap", "other", "unknown"),
        ("", "other", "unknown"),
        ("공기밥 추가", "addon", "matched"),
        ("처음보는요리", "dish", "unknown"),
    ],
)
def test_kind_and_status_of_non_dish_lines(matcher, text, kind, status):
    entry = matcher.match_item(ReadItem(text, "5,000"))
    assert (entry.kind, entry.status) == (kind, status)


def test_unclear_reading_is_never_fully_trusted(matcher):
    entry = matcher.match_item(ReadItem("김치찌개", unclear=True))
    assert relations(entry) == [("김치찌개", [("exact", "김치찌개")])]
    assert entry.status == "check"  # 글자가 흐렸다면 같은 이름이어도 확인을 받는다


def test_match_carries_the_data_for_the_next_stage(matcher):
    best = matcher.match_item(ReadItem("김치찌게", "8.0", section="식사", note="공기밥 포함")).best
    assert best.entry["menu800"]["name"]["ja"] == "JA-Kimchijjigae"
    assert best.entry["aihub"]["allergens"] == {"돼지고기": 1, "콩": 1}
    assert best.entry["sources"] == ["menu800", "aihub", "recipe"]
    assert best.matched_text == "김치찌게" and best.score == 0.98


def test_a_dish_plus_extra_goes_to_the_dish_even_when_the_data_lists_the_extra_name(tmp_path, monkeypatch):
    """AI Hub 메뉴판 자료에는 '된장찌개추가' 같은 이름이 따로 있다 (설명·번역 이름 없음). 메뉴판의 '된장찌개(추가)'는 원래 요리로 잇는다."""
    from tests import conftest

    extra = [("찌개", "된장찌개추가", "Extra Soybean Paste Stew", ["된장"], ["대두"], ""), ("기타", "곤드레추가", "Extra Thistle", [], [], "")]
    monkeypatch.setattr(conftest, "AIHUB", [*conftest.AIHUB, *extra])
    catalog = Catalog.load(write_test_data(tmp_path))
    assert "된장찌개추가" in catalog.entries and "된장찌개" in catalog.entries  # 자료에는 두 이름이 다 있다
    matcher = Matcher(catalog)
    for text, options, qualifiers in [("된장찌개(추가)", ["추가"], []), ("된장찌개추가", [], ["추가"]), ("된장찌개 추가", [], ["추가"])]:
        entry = matcher.match_item(ReadItem(text, "2,000"))
        assert relations(entry) == [("된장찌개", [("exact", "된장찌개")])], text
        assert (entry.options, entry.qualifiers, entry.price) == (options, qualifiers, 2000), text  # '추가'라는 사실은 남는다
        assert "menu800" in entry.parts[0].best.entry["sources"], text  # 설명이 있는 자료로 이어졌다
    # 원래 요리가 자료에 없으면('곤드레'는 없다) 자료에 있는 이름 그대로 잇는다
    entry = matcher.match_item(ReadItem("곤드레(추가)"))
    assert [part.best.name_ko for part in entry.parts] == ["곤드레추가"]
