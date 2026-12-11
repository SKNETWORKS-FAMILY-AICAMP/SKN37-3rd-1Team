"""파이프라인과 다른 역할에 넘기는 부분(화면 요약, RAG 문맥, LangGraph 노드) 테스트."""
import json
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from menuvision.handoff import (
    AIHUB_CAUTION,
    UNVERIFIED_TRANSLATION,
    entry_context,
    make_vision_node,
    search_query,
    summarize_entry,
)
from menuvision.image import ImageError
from menuvision.pipeline import MenuVision
from menuvision.reader import ReaderError
from menuvision.schema import ReadItem
from tests.conftest import FakeReader, write_test_data


def by_text(result):
    return {entry.text: entry for entry in result.entries}


# ── 파이프라인 ───────────────────────────────────────────────
def test_photo_becomes_menu_lines_linked_to_the_data(vision, photo, reader):
    result = vision.read(photo)

    assert (result.engine, result.model) == ("fake", "fake-model")
    assert result.counts() == {"total": 6, "matched": 3, "check": 1, "unknown": 2}
    assert result.image == {"name": "menu.jpg", "original_size": [800, 600], "sent_size": [800, 600],
                            "bytes_in": photo.stat().st_size}  # fmt: skip
    assert result.warnings == [] and result.elapsed_sec >= 0
    assert reader.calls == 1 and reader.last_image.size == (800, 600)

    entries = by_text(result)
    assert (entries["김치찌게"].price, entries["김치찌게"].section, entries["김치찌게"].status) == (8000, "식사", "matched")
    assert entries["닭도리탕 (중)"].options == ["중"] and entries["닭도리탕 (중)"].note == "2인 이상"
    assert entries["삼게탕"].status == "check" and entries["삼게탕"].best.name_ko == "삼계탕"
    assert [p.best.name_ko for p in entries["족발+보쌈"].parts] == ["족발", "보쌈"]
    assert (entries["소주"].kind, entries["소주"].status) == ("drink", "unknown")
    assert entries["모르는요리"].status == "unknown"


def test_result_is_json_serialisable(vision, photo):
    data = json.loads(json.dumps(vision.read(photo).to_dict(), ensure_ascii=False))
    assert data["counts"]["total"] == 6
    first = data["entries"][0]
    assert first["status"] == "matched" and first["price"] == 8000
    assert first["parts"][0]["matches"][0]["relation"] == "alias"
    assert first["parts"][0]["matches"][0]["entry"]["menu800"]["name"]["en"] == "Kimchi Stew"


def test_duplicate_lines_are_merged(catalog, settings, photo):
    reader = FakeReader([ReadItem("김치찌개", "8,000"), ReadItem("김치 찌개", "8000"), ReadItem("김치찌개", "9,000")])
    result = MenuVision(reader, catalog, settings).read(photo)
    assert [(e.text, e.price) for e in result.entries] == [("김치찌개", 8000), ("김치찌개", 9000)]


def test_photo_without_menu_gives_advice(catalog, settings, photo):
    result = MenuVision(FakeReader([], is_menu=False), catalog, settings).read(photo)
    assert result.entries == [] and "다시 찍어" in result.warnings[0]


def test_many_unclear_lines_give_a_warning(catalog, settings, photo):
    reader = FakeReader([ReadItem("김치찌개", unclear=True), ReadItem("비빔밥", unclear=True), ReadItem("보쌈")])
    result = MenuVision(reader, catalog, settings).read(photo)
    assert "3줄 중 2줄이 잘 보이지 않습니다" in result.warnings[0]


def test_missing_data_file_is_mentioned(tmp_path, settings, photo, reader):
    from menuvision.catalog import Catalog

    catalog = Catalog.load(write_test_data(tmp_path / "partial", sources=("menu800",)))
    result = MenuVision(reader, catalog, settings).read(photo)
    assert "AI Hub 관광 음식메뉴판 데이터" in result.warnings[0] and "식약처" in result.warnings[0]
    assert by_text(result)["김치찌게"].best.entry["aihub"] is None  # 있는 자료만으로 동작한다


def test_image_and_reader_problems_are_raised_as_typed_errors(vision, catalog, settings, photo):
    import pytest

    with pytest.raises(ImageError):
        vision.read(b"not an image")
    broken = MenuVision(FakeReader(error=ReaderError("모델을 부르지 못했습니다")), catalog, settings)
    with pytest.raises(ReaderError):
        broken.read(photo)


def test_photo_is_not_written_anywhere(vision, photo, data_dir, tmp_path):
    before = sorted(p.name for p in tmp_path.rglob("*") if p.is_file())
    vision.read(photo.read_bytes())
    assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == before


def test_names_can_be_matched_without_a_photo(vision, reader):
    entries = vision.match_names(["김치찌게", "처음보는요리"])
    assert [e.status for e in entries] == ["matched", "unknown"] and reader.calls == 0


# ── 화면·API 용 요약 ─────────────────────────────────────────
def test_summary_prefers_the_800_list_names_and_descriptions(vision, photo):
    entry = by_text(vision.read(photo))["김치찌게"]
    dish = summarize_entry(entry, "ja")["dishes"][0]
    assert (dish["name_ko"], dish["name"], dish["name_source"]) == ("김치찌개", "JA-Kimchijjigae", "한식진흥원 800선")
    assert dish["description"] == "テスト説明 Kimchijjigae" and dish["roman"] == "Kimchijjigae"
    assert dish["category"] == "찌개 [Jjigae]" and dish["confirmed"] and dish["is_top"]
    assert dish["allergens_observed"] == {"돼지고기": 1, "콩": 1} and dish["observations"] == 3
    assert dish["recipes"][0]["rcp_seq"] == "9001"


def test_summary_marks_unverified_translations(vision):
    entry = vision.match_names(["라면"])[0]  # 800선에 없고 메뉴판 자료에만 있는 이름
    dish = summarize_entry(entry, "en")["dishes"][0]
    assert (dish["name"], dish["name_source"]) == ("Ramyeon", UNVERIFIED_TRANSLATION)
    assert dish["description"] == ""  # 설명은 지어내지 않는다
    assert summarize_entry(entry, "ko")["dishes"][0]["name"] == "라면"


def test_summary_of_unknown_and_combined_lines(vision):
    unknown, combo = vision.match_names(["처음보는요리", "족발+보쌈"])
    assert summarize_entry(unknown)["dishes"] == [] and summarize_entry(unknown)["status"] == "unknown"
    assert [d["board_text"] for d in summarize_entry(combo)["dishes"]] == ["족발", "보쌈"]
    assert summarize_entry(vision.match_names(["소주"])[0])["kind_label"] == "음료·주류"


# ── RAG 로 넘기는 검색어와 문맥 ──────────────────────────────
def test_search_query_uses_data_names_only_when_confirmed(vision):
    confirmed, typo, unknown, combo = vision.match_names(["김치찌게", "삼게탕", "처음보는요리", "족발+보쌈"])
    assert search_query(confirmed) == "김치찌개"  # 자료의 표기로 바꿔서 검색
    assert search_query(typo) == "삼게탕"  # 확인 전에는 메뉴판 글자 그대로
    assert search_query(unknown) == "처음보는요리"
    assert search_query(combo) == "족발 보쌈"


def test_context_states_sources_counts_and_limits(vision, photo):
    entry = by_text(vision.read(photo))["김치찌게"]
    context = entry_context(entry, "en")
    assert "[메뉴판 표기] 김치찌게 / 가격 8,000원" in context
    assert "'김치찌게' → 김치찌개 (표기만 다른 같은 이름" in context
    assert "English 이름: Kimchi Stew (한식진흥원 800선)" in context
    assert "설명(한식진흥원 800선): Test description of Kimchi Stew." in context
    assert "기록된 알레르기 식재료(AI Hub 메뉴판 3건 중): 돼지고기 1건, 콩 1건" in context
    assert "같은 이름의 식약처 레시피: 김치찌개(#9001)" in context
    assert AIHUB_CAUTION in context


def test_context_never_implies_absence_of_allergens(vision):
    context = entry_context(vision.match_names(["공기밥"])[0])
    assert "기록된 알레르기 식재료: 없음" in context and "없다는 보증이 아님" in context


def test_context_for_uncertain_and_unknown_lines(vision, photo):
    entries = by_text(vision.read(photo))
    typo = entry_context(entries["삼게탕"])
    assert "선명하지 않았음" in typo and "확인 필요" in typo
    unknown = entry_context(entries["모르는요리"])
    assert "찾지 못함 (지어내지 말 것)" in unknown and AIHUB_CAUTION not in unknown


# ── LangGraph 노드 ───────────────────────────────────────────
def test_node_reads_the_photo_in_the_state(vision, photo):
    node = make_vision_node(vision)
    update = node({"image": photo, "question": "What is this?"})
    assert update["menu"]["counts"]["total"] == 6 and update["menu_error"] is None
    assert update["menu_queries"] == ["김치찌개", "닭볶음탕", "삼게탕", "족발 보쌈", "모르는요리"]  # 음료는 뺀다


def test_node_does_nothing_without_a_photo(vision, reader):
    assert make_vision_node(vision)({"question": "김치찌개가 뭐야?"}) == {}
    assert reader.calls == 0


def test_node_reports_problems_in_the_state_instead_of_raising(vision, catalog, settings, photo):
    assert "사진으로 읽을 수 없는" in make_vision_node(vision)({"image": b"junk"})["menu_error"]
    broken = MenuVision(FakeReader(error=ReaderError("모델을 부르지 못했습니다")), catalog, settings)
    update = make_vision_node(broken)({"image": photo})
    assert update == {"menu": None, "menu_error": "모델을 부르지 못했습니다"}


def test_node_runs_inside_a_real_langgraph(vision, photo):
    class State(TypedDict, total=False):
        image: object
        menu: dict
        menu_error: str
        menu_queries: list
        answer: str

    def answer(state: State) -> dict:
        return {"answer": f"{len(state.get('menu_queries') or [])}개 메뉴를 찾았습니다"}

    graph = StateGraph(State)
    graph.add_node("vision", make_vision_node(vision))
    graph.add_node("answer", answer)
    graph.add_edge(START, "vision")
    graph.add_edge("vision", "answer")
    graph.add_edge("answer", END)
    app = graph.compile()

    with_photo = app.invoke({"image": photo})
    assert with_photo["answer"] == "5개 메뉴를 찾았습니다" and with_photo["menu"]["engine"] == "fake"
    assert app.invoke({})["answer"] == "0개 메뉴를 찾았습니다"  # 사진 없는 질문도 같은 그래프를 지난다
