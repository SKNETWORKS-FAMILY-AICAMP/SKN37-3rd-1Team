"""화면의 요청을 처리하는 공용 함수(service.py)와 Streamlit 앱(app.py) 테스트. (가짜 엔진: API 키·네트워크 불필요)"""
import base64
import json

import pytest
import streamlit as st
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from menuvision import pipeline, server, service
from menuvision.pipeline import MenuVision
from menuvision.reader import ReaderError
from menuvision.settings import ROOT
from tests.conftest import FakeReader, image_bytes

APP = str(ROOT / "app.py")


def data_url(data: bytes | None = None, mime: str = "image/jpeg") -> str:
    return f"data:{mime};base64," + base64.b64encode(data if data is not None else image_bytes()).decode()


def ask(vision, kind, payload, request_id="r1", **options):
    return service.handle_request(vision, {"id": request_id, "kind": kind, "payload": payload}, **options)


# ── 상태 ─────────────────────────────────────────────────────
def test_health(vision, catalog):
    assert service.health(vision) == {
        "ok": True, "engine": "fake", "model": "fake-model", "names": len(catalog), "max_image_side": 1600, "chat": False, "photos": 0, "dishes": len(service._searchable(vision)),
    }  # fmt: skip
    assert service.health(vision, chat=True)["chat"] is True
    assert service.health(None, "CSV 가 없습니다") == {"ok": False, "message": "CSV 가 없습니다", "chat": False}


# ── 사진 읽기 ────────────────────────────────────────────────
def test_read_request(vision, reader):
    response = ask(vision, "read", {"image": data_url()}, request_id="abc-1")
    assert (response["id"], response["kind"], response["ok"]) == ("abc-1", "read", True)
    data = response["data"]
    assert data["engine"] == "fake" and len(data["entries"]) == 6 and data["warnings"] == []
    assert data["entries"][0]["parts"][0]["candidates"][0]["name_ko"] == "김치찌개"
    assert reader.calls == 1
    assert json.loads(json.dumps(response, ensure_ascii=False)) == response  # Streamlit 을 거쳐 화면으로 갈 수 있는 모양


def test_streamlit_and_server_return_the_same_result(vision):
    """화면은 어느 쪽에 붙어 있는지 모른다. 두 길의 결과가 같아야 한다."""
    photo = image_bytes()
    via_streamlit = ask(vision, "read", {"image": data_url(photo)})["data"]
    via_server = TestClient(server.create_app(vision)).post("/api/menu/read", files={"file": ("m.jpg", photo, "image/jpeg")}).json()
    for result in (via_streamlit, via_server):
        result.pop("elapsed_sec")
    assert via_streamlit == via_server

    names = {"names": ["김치찌게", "모르는요리"]}
    assert ask(vision, "match", names)["data"] == TestClient(server.create_app(vision)).post("/api/menu/match", json=names).json()


@pytest.mark.parametrize(
    "image",
    [None, "", 123, "김치찌개", "data:text/plain;base64,aGVsbG8=", "data:image/jpeg;base64,@@@not-base64@@@", "data:image/png,rawbytes"],
)
def test_bad_image_payloads(vision, reader, image):
    response = ask(vision, "read", {"image": image})
    assert response["ok"] is False and response["error"]["code"] == "image"
    assert reader.calls == 0


def test_not_an_image_and_oversized(vision, reader, catalog, settings):
    response = ask(vision, "read", {"image": data_url(b"plain text, not a photo")})
    assert response["error"]["code"] == "image" and reader.calls == 0

    small = settings.__class__(**{**settings.__dict__, "max_image_mb": 0.001})
    response = ask(MenuVision(reader, catalog, small), "read", {"image": data_url(image_bytes(size=(1200, 900)))})
    assert response["error"]["code"] == "image" and "너무 큽니다" in response["error"]["message"]
    assert reader.calls == 0


def test_reader_failures_are_reported_without_details(catalog, settings):
    failing = MenuVision(FakeReader(error=ReaderError("모델 응답을 해석하지 못했습니다.")), catalog, settings)
    assert ask(failing, "read", {"image": data_url()})["error"] == {"code": "reader", "message": "모델 응답을 해석하지 못했습니다."}

    crashing = MenuVision(FakeReader(error=RuntimeError("https://api.example.com/v1?key=SECRET-VALUE")), catalog, settings)
    response = ask(crashing, "read", {"image": data_url()})
    assert response["error"]["code"] == "unknown"
    assert "SECRET-VALUE" not in json.dumps(response) and "example.com" not in json.dumps(response)


# ── 이름으로 다시 찾기 ───────────────────────────────────────
def test_match_request(vision):
    data = ask(vision, "match", {"names": ["김치찌게", "  ", None, 7, "불고기 ", "가" * 500]})["data"]
    assert [entry["text"] for entry in data["entries"]] == ["김치찌게", "불고기", "가" * service.MAX_NAME_LENGTH]
    assert [entry["status"] for entry in data["entries"]][:2] == ["matched", "matched"]


@pytest.mark.parametrize("names", [None, "김치찌개", {"a": 1}, ["밥"] * (service.MAX_NAMES + 1)])
def test_match_rejects_bad_lists(vision, names):
    response = ask(vision, "match", {"names": names})
    assert response["ok"] is False and response["error"]["code"] == "unknown"


# ── 질문 (RAG 를 붙이는 자리) ────────────────────────────────
def test_chat_is_unavailable_until_a_function_is_connected(vision):
    response = ask(vision, "chat", {"message": "이 음식 매워요?"})
    assert response["ok"] is False and response["error"]["code"] == "chat_unavailable"


def test_chat_passes_the_question_and_returns_the_answer(vision):
    seen = {}

    def answer(question):
        seen.update(question)
        return f"{question['language']}: 맵지 않습니다."

    payload = {"message": "가" * 900, "language": "ja", "profile": {"allergies": ["peanut"]}, "menu": [{"text": "김치찌게"}], "selected": None}
    response = ask(vision, "chat", payload, chat=answer)
    assert response == {"id": "r1", "kind": "chat", "ok": True, "data": {"text": "ja: 맵지 않습니다."}}
    assert len(seen["message"]) == service.MAX_QUESTION_LENGTH  # 너무 긴 질문은 잘라서 넘긴다
    assert seen["profile"] == {"allergies": ["peanut"]} and seen["menu"] == [{"text": "김치찌게"}]
    assert ask(None, "chat", payload, chat=answer)["ok"] is True  # 질문은 메뉴 자료가 없어도 답할 수 있다


def test_chat_function_may_return_the_grounds_with_the_text(vision):
    """질문 함수는 답 글만 돌려줘도 되고, 근거를 함께 돌려줘도 된다. 근거는 정해진 항목만 화면으로 간다."""
    sources = [
        {"menu_name": "된장찌개", "source_type": "menu800", "file_name": "menu800.csv", "chunk_id": "csv_1", "score": 0.9, "matched": "exact"},
        {"source_type": "aihub"},  # 요리 이름이 없는 근거는 보여 줄 수 없다
        "글자만 있는 근거",
    ]
    data = ask(vision, "chat", {"message": "?"}, chat=lambda _q: {"text": "된장을 풀어 끓입니다.", "sources": sources, "warnings": ["semantic_search_error"]})["data"]
    assert data == {"text": "된장을 풀어 끓입니다.", "sources": [{"menu_name": "된장찌개", "source_type": "menu800", "file_name": "menu800.csv", "chunk_id": "csv_1"}]}
    assert ask(vision, "chat", {"message": "?"}, chat=lambda _q: {"text": "답", "sources": []})["data"] == {"text": "답"}
    many = [{"menu_name": f"요리{i}", "source_type": "aihub"} for i in range(50)]
    assert len(service.chat_data({"text": "답", "sources": many})["sources"]) == service.MAX_CHAT_SOURCES


@pytest.mark.parametrize("result", [None, "", "   ", 42, {"text": ""}, {"text": 5}, {"sources": [{"menu_name": "된장찌개"}]}])
def test_chat_function_must_return_text(vision, result):
    response = ask(vision, "chat", {"message": "?"}, chat=lambda _q: result)
    assert response["ok"] is False and response["error"]["code"] == "chat"


def test_chat_function_errors_do_not_leak(vision):
    def broken(_question):
        raise RuntimeError("OPENAI_API_KEY=sk-should-not-appear")

    response = ask(vision, "chat", {"message": "?"}, chat=broken)
    assert response["error"]["code"] == "chat" and "sk-should-not-appear" not in json.dumps(response)


# ── 저장된 요리를 분류별로 보기 (사진 없이 고를 때) ──────────
def test_browse_lists_categories_and_returns_dishes_only_when_asked(vision):
    data = service.browse_dishes(vision)
    assert data["dishes"] == [] and data["total"] == 0
    counts = {c["name"]: c["count"] for c in data["categories"]}
    assert list(counts)[:3] == ["찌개 [Jjigae]", "탕 [Tang]", "밥 [Bap]"]  # 자료(800선)의 순서
    assert counts["찌개 [Jjigae]"] == 2 and counts["밥 [Bap]"] == 4 and sum(counts.values()) == 23


def test_browse_by_category_returns_everything_the_screen_shows(vision):
    data = service.browse_dishes(vision, ["찌개 [Jjigae]", "국 [Guk]"])
    assert [d["name_ko"] for d in data["dishes"]] == ["김치찌개", "된장찌개", "순댓국", "만둣국"] and data["total"] == 4
    dish = data["dishes"][0]
    assert dish["names"] == {"ko": "김치찌개", "en": "Kimchi Stew", "ja": "JA-Kimchijjigae", "zh_s": "ZHS-Kimchijjigae", "zh_t": "ZHT-Kimchijjigae"}
    assert dish["category"] == "찌개 [Jjigae]" and dish["roman"] == "Kimchijjigae" and dish["desc"]["ko"] == "테스트용 설명: 김치찌개"
    assert dish["observations"] == 3 and dish["spicy_levels"] == {"2": 1}  # 주문할 때 보여 줄 매운 정도
    assert {"ko": "돼지고기", "count": 1} in dish["allergens"] and "김치" in [i["ko"] for i in dish["ingredients"]]
    assert data["dishes"][1]["observations"] == 0 and data["dishes"][1]["ingredients"] == []  # 메뉴판 자료에 없던 요리
    assert json.loads(json.dumps(data, ensure_ascii=False)) == data

    assert service.browse_dishes(vision, ["없는 분류"])["dishes"] == []
    assert service.browse_dishes(vision, "찌개 [Jjigae]")["dishes"] == []  # 목록이 아니면 고르지 않은 것으로 본다
    assert service.browse_dishes(vision, [3, None, "장 [Jang]"])["total"] == 1


@pytest.mark.parametrize(
    "query, expected",
    [
        ("비빔", ["비빔밥", "전주비빔밥", "진주비빔밥"]),
        (" 비빔 밥 ", ["비빔밥", "전주비빔밥", "진주비빔밥"]),  # 띄어쓰기는 보지 않는다
        ("bibimbap", ["비빔밥", "전주비빔밥", "진주비빔밥"]),  # 영어 이름·로마자
        ("Kimchi stew", ["김치찌개"]),
        ("ja-bulgogi", ["불고기"]),  # 다른 언어의 이름
        ("없는요리", []),
        ("   ", []),
        ("!!!", []),
    ],
)
def test_browse_by_name_in_any_language(vision, query, expected):
    data = service.browse_dishes(vision, ["찌개 [Jjigae]"], query) if query.strip() else service.browse_dishes(vision, None, query)
    assert [d["name_ko"] for d in data["dishes"]] == expected  # 찾는 말이 있으면 분류보다 먼저다
    assert data["total"] == len(expected)


def test_browse_popular_is_the_pool_for_recommendations(vision):
    """기호에 맞는 추천은 '실제 메뉴판 자료에도 나오는 요리' 안에서 고른다: 많이 나온 순서."""
    data = service.browse_dishes(vision, popular=True)
    seen = [d["observations"] for d in data["dishes"]]
    assert data["dishes"][0]["name_ko"] == "김치찌개" and seen[0] == 3
    assert all(n > 0 for n in seen) and seen == sorted(seen, reverse=True)
    assert 0 < data["total"] < 23  # 800선에만 있는 요리는 들어가지 않는다
    assert service.browse_dishes(vision, popular="yes")["dishes"] == []  # 참(True)일 때만


def test_browse_limits_the_list_but_reports_the_total(vision, monkeypatch):
    monkeypatch.setattr(service, "MAX_BROWSE", 2)
    data = service.browse_dishes(vision, ["밥 [Bap]"])
    assert len(data["dishes"]) == 2 and data["total"] == 4


def test_catalog_request(vision):
    response = ask(vision, "catalog", {"categories": ["찌개 [Jjigae]"]}, request_id="c1")
    assert (response["id"], response["kind"], response["ok"]) == ("c1", "catalog", True)
    assert response["data"] == service.browse_dishes(vision, ["찌개 [Jjigae]"])
    assert ask(vision, "catalog", {})["data"]["dishes"] == []
    assert ask(vision, "catalog", {"query": "비빔"})["data"]["total"] == 3
    assert ask(vision, "catalog", {"popular": True})["data"]["dishes"][0]["name_ko"] == "김치찌개"
    too_many = ask(vision, "catalog", {"categories": ["밥 [Bap]"] * (service.MAX_CATEGORIES + 1)})
    assert too_many["ok"] is False and too_many["error"]["code"] == "unknown"
    assert ask(vision, "catalog", {"query": 3, "categories": {"a": 1}})["data"]["dishes"] == []  # 모양이 틀려도 예외를 내지 않는다


def test_catalog_is_the_same_through_streamlit_and_the_server(vision):
    client = TestClient(server.create_app(vision))
    for payload in ({}, {"categories": ["구이 [Gui]"]}, {"query": "soup"}, {"popular": True}):
        assert ask(vision, "catalog", payload)["data"] == client.post("/api/dishes", json=payload).json()


# ── 글에서 요리 찾기 ("AI 에게 묻기"가 수집한 전체 자료에서 찾을 때) ──
def found_names(vision, text):
    result = service.find_dishes(vision, text)
    return result["named"], [dish["name_ko"] for dish in result["dishes"]]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("김치찌개", ["김치찌개"]),
        ("김치찌개는 어떤 음식인가요?", ["김치찌개"]),
        ("김치찌게 뭐야", ["김치찌개"]),  # 표기가 달라도 (찌게 → 찌개)
        ("비빔밥", ["비빔밥"]),  # 이름이 더 긴 전주비빔밥·진주비빔밥은 아니다
        ("전주비빔밥 먹고 싶어요", ["전주비빔밥"]),  # 긴 이름이 있으면 그 안의 '비빔밥'은 뺀다
        ("김치찌개랑 된장찌개 차이", ["김치찌개", "된장찌개"]),
        ("what is kimchi stew?", ["김치찌개"]),  # 영어 이름
        ("Tell me about BULGOGI", ["불고기"]),
        ("JA-Samgyetang とは何ですか", ["삼계탕"]),  # 다른 언어의 이름
        ("잡채는 맵나요", ["잡채"]),  # 두 글자 이름은 낱말로 떨어져 있을 때
        ("간장", ["간장"]),
    ],
)
def test_dish_named_in_a_question_is_found_in_the_whole_data(vision, text, expected):
    assert found_names(vision, text) == (True, expected)


def test_words_find_dishes_by_name_ingredient_record_or_description(vision):
    named, names = found_names(vision, "비빔")
    assert named is False and names == ["비빔밥", "전주비빔밥", "진주비빔밥"]  # 이름에 그 낱말이 있는 요리

    result = service.find_dishes(vision, "돼지고기 들어간 음식 알려줘")  # 재료 기록으로 찾는다 (김치찌개의 기록에 돼지고기)
    assert result["named"] is False and result["terms"] == ["돼지고기"] and "김치찌개" in [d["name_ko"] for d in result["dishes"]]

    result = service.find_dishes(vision, "오뎅탕")  # 메뉴판 자료에만 있는 이름: 설명이 없으므로 '찾은 결과'로 보여 준다
    assert (result["named"], result["exact"], result["dishes"][0]["name_ko"], result["dishes"][0]["name_source"]) == (False, True, "오뎅탕", "aihub")

    result = service.find_dishes(vision, "noodle")
    assert [d["name_ko"] for d in result["dishes"]] == ["막국수", "잡채", "칼국수"] and result["total"] == 3 and result["exact"] is False  # 메뉴판에 나온 요리가 먼저, 그다음 이름순
    assert found_names(vision, "설명: 김치") == (False, ["김치찌개"])  # 두 글자 낱말은 이름·재료에서만 찾는다 (설명 글에서는 세 글자부터)
    assert service.find_dishes(vision, "테스트용")["total"] == 23  # 설명 글에 있는 세 글자 이상의 낱말


@pytest.mark.parametrize("text", ["", "   ", "밥", "음식 추천해 주세요", "내 입맛에 맞는 한국 음식을 추천해 주세요.", "xyzzy?", "what do you recommend", "한번만나온세트", "10개", None, 7])
def test_nothing_is_found_for_empty_or_general_words(vision, text):
    assert service.find_dishes(vision, text) == {"dishes": [], "total": 0, "named": False, "exact": False, "terms": []}


def test_addon_and_set_names_are_not_dishes_to_search(vision, catalog):
    names = {entry.name_ko for entry in service._searchable(vision)}
    assert {"김치찌개", "오뎅탕", "라면", "공기밥"} <= names
    assert not names & {"돼지보쌈+어리굴젓", "막국수(물/비빔)", "한번만나온세트", "10개"}  # 묶음·덧붙임 이름
    assert not any(e.recipes and not e.menu800 and not e.aihub for e in service._searchable(vision))  # 레시피에만 있는 이름은 보여 줄 정보가 없다
    assert service.health(vision)["dishes"] == len(names) < len(catalog)


def test_mention_request_is_the_same_through_streamlit_and_the_server(vision):
    client = TestClient(server.create_app(vision))
    for text in ("김치찌개는 어떤 음식인가요?", "비빔", "xyzzy"):
        via_streamlit = ask(vision, "catalog", {"mention": text})["data"]
        assert via_streamlit == client.post("/api/dishes", json={"mention": text}).json() == service.find_dishes(vision, text)
    assert json.loads(json.dumps(via_streamlit, ensure_ascii=False)) == via_streamlit
    assert ask(vision, "catalog", {"mention": "   ", "query": "비빔"})["data"]["total"] == 3  # 빈 글이면 평소의 목록 요청으로 처리한다
    assert client.post("/api/dishes", json={"mention": "가" * 501}).status_code == 422
    assert service.find_dishes(vision, "김치찌개 " + "가" * 400)["named"] is True  # 긴 글은 앞부분만 본다


# ── 잘못된 요청, 설정이 안 된 상태 ───────────────────────────
@pytest.mark.parametrize("request_value", [None, "read", 3, [], {}, {"kind": "delete"}, {"id": 1, "kind": None}, {"id": "x", "kind": "read", "payload": "str"}])
def test_malformed_requests_never_raise(vision, request_value):
    response = service.handle_request(vision, request_value)
    assert response["ok"] is False and response["error"]["code"] in ("unknown", "image")
    assert set(response) == {"id", "kind", "ok", "error"}


@pytest.mark.parametrize("kind, payload", [("read", {"image": "data:image/jpeg;base64,AAAA"}), ("match", {"names": ["밥"]}), ("catalog", {"query": "밥"})])
def test_requests_without_vision_explain_the_setup_problem(kind, payload):
    response = service.handle_request(None, {"id": "r9", "kind": kind, "payload": payload}, error="CSV 를 넣어 주세요")
    assert response == {"id": "r9", "kind": kind, "ok": False, "error": {"code": "config", "message": "CSV 를 넣어 주세요"}}


# ── Streamlit 앱 (app.py) ────────────────────────────────────
@pytest.fixture(autouse=True)
def clear_streamlit_cache():
    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


@pytest.fixture
def fake_engine(settings, monkeypatch):
    reader = FakeReader()
    monkeypatch.setattr(pipeline, "get_reader", lambda _settings: reader)
    return reader


def screen_args(at: AppTest) -> dict:
    """앱이 화면(web/index.html)에 넘긴 값."""
    screens = [element for element in at.main if getattr(element, "type", "") == "component_instance"]
    assert len(screens) == 1 and screens[0].proto.component_name.endswith("tablemate")
    return json.loads(screens[0].proto.json_args)


def test_app_shows_the_screen_connected_to_vision(fake_engine):
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    args = screen_args(at)
    assert args["health"]["ok"] is True and args["health"]["engine"] == "fake" and args["health"]["chat"] is True
    assert args["response"] is None and args["height"] > 0
    assert len(at.error) == 0 and len(at.button) == 0  # Streamlit 의 버튼·입력 없이 화면 하나만 있다


def test_app_still_opens_in_demo_mode_when_data_is_missing(settings, monkeypatch, tmp_path):
    monkeypatch.setenv("VISION_DATA_DIR", str(tmp_path / "nothing"))
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    health = screen_args(at)["health"]
    assert health["ok"] is False and "CSV" in health["message"]


def test_app_handles_each_request_once_and_returns_the_result(fake_engine):
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.session_state["tablemate"] = {"id": "q1", "kind": "read", "payload": {"image": data_url()}}  # 화면이 보낸 요청
    at.run()
    assert not at.exception
    response = screen_args(at)["response"]
    assert response["id"] == "q1" and response["ok"] is True and len(response["data"]["entries"]) == 6
    assert fake_engine.calls == 1

    at.run()  # 다른 이유로 다시 그려져도 같은 요청을 또 처리하지 않는다
    assert fake_engine.calls == 1 and screen_args(at)["response"]["id"] == "q1"

    at.session_state["tablemate"] = {"id": "q2", "kind": "match", "payload": {"names": ["삼게탕"]}}
    at.run()
    response = screen_args(at)["response"]
    assert response["id"] == "q2" and response["data"]["entries"][0]["parts"][0]["candidates"][0]["name_ko"] == "삼계탕"


def test_app_reports_problems_to_the_screen_instead_of_crashing(settings, monkeypatch):
    monkeypatch.setattr(pipeline, "get_reader", lambda _settings: FakeReader(error=ReaderError("읽지 못했습니다.")))
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.session_state["tablemate"] = {"id": "q1", "kind": "read", "payload": {"image": data_url()}}
    at.run()
    assert not at.exception
    assert screen_args(at)["response"] == {"id": "q1", "kind": "read", "ok": False, "error": {"code": "reader", "message": "읽지 못했습니다."}}

    at.session_state["tablemate"] = {"id": "q2", "kind": "chat", "payload": {"message": "?"}}
    at.run()
    assert screen_args(at)["response"]["ok"] is True and screen_args(at)["response"]["data"]["text"]  # 통합 CHAT이 실제 문자열 답변을 반환한다


def test_app_serves_the_built_screen_file():
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    assert 'declare_component("tablemate", path=str(ROOT / "web"))' in source
    assert (ROOT / "web" / "index.html").is_file()
    assert "def CHAT(payload: dict) -> dict:" in source and "ChatAdapter(load_vision())" in source  # 공유 Vision + Graph 연결
