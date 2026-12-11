"""화면과 Vision 을 잇는 서버, 화면으로 보내는 결과 형식 테스트. (가짜 엔진 사용: API 키·네트워크 불필요)"""
import json

import pytest
from fastapi.testclient import TestClient

from menuvision import server
from menuvision.catalog import Catalog
from menuvision.handoff import entry_payload
from menuvision.matcher import Matcher
from menuvision.pipeline import MenuVision
from menuvision.reader import ReaderError
from menuvision.schema import ReadItem
from menuvision.settings import ROOT, ConfigError
from tests.conftest import AIHUB_COLUMNS, FakeReader, _write_csv, image_bytes, write_test_data


@pytest.fixture
def client(vision) -> TestClient:
    return TestClient(server.create_app(vision))


def upload(client: TestClient, data: bytes | None = None, name: str = "menu.jpg"):
    return client.post("/api/menu/read", files={"file": (name, data if data is not None else image_bytes(), "image/jpeg")})


# ── 화면 파일 ────────────────────────────────────────────────
def test_index_serves_the_built_page(client):
    response = client.get("/")
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/html")
    assert "TableMate AI" in response.text and "const LANGS" in response.text
    assert response.headers["cache-control"] == "no-store"  # 다시 만든 화면이 바로 보이도록


def test_index_explains_how_to_build_when_the_page_is_missing(vision, tmp_path):
    response = TestClient(server.create_app(vision, page=tmp_path / "none.html")).get("/")
    assert response.status_code == 500 and "tools/build_web.py" in response.text


# ── 상태 ─────────────────────────────────────────────────────
def test_health_reports_engine_and_data(client, catalog):
    assert client.get("/api/health").json() == {
        "ok": True, "engine": "fake", "model": "fake-model", "names": len(catalog), "max_image_side": 1600, "chat": True, "photos": 0, "dishes": 27,
    }  # fmt: skip


def test_config_problem_is_reported_not_raised(monkeypatch):
    def broken():
        raise ConfigError("OPENAI_API_KEY 가 없습니다")

    monkeypatch.setattr(MenuVision, "from_settings", staticmethod(broken))
    client = TestClient(server.create_app())
    health = client.get("/api/health").json()
    assert health["ok"] is False and "OPENAI_API_KEY" in health["message"]
    for response in (upload(client), client.post("/api/menu/match", json={"names": ["김치찌개"]}), client.post("/api/dishes", json={})):
        assert response.status_code == 503 and response.json()["error"]["code"] == "config"


# ── 메뉴판 읽기 ──────────────────────────────────────────────
def test_read_returns_entries_with_every_language(client, reader):
    response = upload(client)
    assert response.status_code == 200
    body = response.json()
    assert body["engine"] == "fake" and body["warnings"] == [] and len(body["entries"]) == 6
    assert body["counts"] == {"total": 6, "matched": 3, "check": 1, "unknown": 2}

    first = body["entries"][0]
    assert (first["text"], first["price"], first["status"], first["kind"]) == ("김치찌게", 8000, "matched", "dish")
    candidate = first["parts"][0]["candidates"][0]
    assert candidate["relation"] == "alias" and candidate["confirmed"] is True
    assert candidate["name_ko"] == "김치찌개" and candidate["name_source"] == "menu800"
    assert candidate["names"]["ko"] == "김치찌개" and candidate["names"]["en"] == "Kimchi Stew"
    assert set(candidate["names"]) == {"ko", "en", "ja", "zh_s", "zh_t"}
    assert candidate["category"] == "찌개 [Jjigae]" and candidate["desc"]["ko"]
    assert reader.calls == 1


def test_unclear_and_fuzzy_entries_are_not_confirmed(client):
    entries = upload(client).json()["entries"]
    by_text = {entry["text"]: entry for entry in entries}
    samgye = by_text["삼게탕"]  # 오타 + 글자가 선명하지 않음 → 사용자가 확인해야 한다
    assert samgye["status"] == "check" and samgye["unclear"] is True
    assert samgye["parts"][0]["candidates"][0]["name_ko"] == "삼계탕"
    assert samgye["parts"][0]["candidates"][0]["confirmed"] is False
    combo = by_text["족발+보쌈"]  # 조합 메뉴는 요리마다 따로 잇는다
    assert [part["candidates"][0]["name_ko"] for part in combo["parts"]] == ["족발", "보쌈"]
    assert by_text["소주"]["kind"] == "drink"
    assert by_text["모르는요리"]["status"] == "unknown" and by_text["모르는요리"]["parts"][0]["candidates"] == []
    option = by_text["닭도리탕 (중)"]
    assert option["options"] == ["중"] and option["note"] == "2인 이상"


@pytest.mark.parametrize(
    "items, is_menu, expected",
    [
        ([], False, ["no_menu"]),
        ([], True, ["no_menu"]),
        ([ReadItem("김치찌개", "8,000", unclear=True), ReadItem("불고기", "9,000"), ReadItem("잡채", "7,000")], True, ["unclear"]),
        ([ReadItem("김치찌개", "8,000")], True, []),
    ],
)
def test_warnings_are_codes_the_page_can_translate(catalog, settings, items, is_menu, expected):
    client = TestClient(server.create_app(MenuVision(FakeReader(items, is_menu=is_menu), catalog, settings)))
    assert upload(client).json()["warnings"] == expected


def test_partial_data_is_reported(tmp_path, settings):
    catalog = Catalog.load(write_test_data(tmp_path / "partial", sources=("menu800",)))
    client = TestClient(server.create_app(MenuVision(FakeReader([ReadItem("김치찌개", "8,000")]), catalog, settings)))
    assert upload(client).json()["warnings"] == ["partial_data"]


def test_bad_uploads_get_an_error_code(client, reader, settings, monkeypatch):
    response = upload(client, b"this is not an image", "note.txt")
    assert response.status_code == 400 and response.json()["error"]["code"] == "image"
    assert reader.calls == 0  # 사진이 아니면 엔진을 부르지 않는다

    monkeypatch.setattr(client.app.state, "x", None, raising=False)
    assert client.post("/api/menu/read").status_code == 422  # 파일 없이 부름


def test_oversized_upload_is_rejected_without_reading_it_all(reader, catalog, settings):
    small = settings.__class__(**{**settings.__dict__, "max_image_mb": 0.001})  # 1KB
    client = TestClient(server.create_app(MenuVision(reader, catalog, small)))
    response = upload(client, image_bytes(size=(1200, 900)))
    assert response.status_code == 400 and response.json()["error"]["code"] == "image"
    assert reader.calls == 0


def test_reader_failures_do_not_leak_details(catalog, settings):
    failing = FakeReader(error=ReaderError("모델 응답을 해석하지 못했습니다."))
    response = upload(TestClient(server.create_app(MenuVision(failing, catalog, settings))))
    assert response.status_code == 502 and response.json()["error"]["code"] == "reader"

    crashing = FakeReader(error=RuntimeError("https://api.example.com/v1?key=SECRET-VALUE"))
    client = TestClient(server.create_app(MenuVision(crashing, catalog, settings)), raise_server_exceptions=False)
    response = upload(client)
    assert response.status_code == 500 and response.json()["error"]["code"] == "unknown"
    assert "SECRET-VALUE" not in response.text and "example.com" not in response.text


def test_photo_is_not_written_to_disk(client, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    before = sorted(p.name for p in ROOT.rglob("*.jpg")) + sorted(p.name for p in tmp_path.rglob("*"))
    assert upload(client).status_code == 200
    after = sorted(p.name for p in ROOT.rglob("*.jpg")) + sorted(p.name for p in tmp_path.rglob("*"))
    assert before == after


# ── 이름으로 다시 찾기 (사용자가 이름을 고쳤을 때) ───────────
def test_match_names(client):
    body = client.post("/api/menu/match", json={"names": ["김치찌게", "  ", "모르는요리", "불고기 "]}).json()
    assert [entry["text"] for entry in body["entries"]] == ["김치찌게", "모르는요리", "불고기"]
    assert [entry["status"] for entry in body["entries"]] == ["matched", "unknown", "matched"]
    assert body["entries"][0]["price"] is None


def test_match_limits_the_request(client):
    assert client.post("/api/menu/match", json={"names": ["밥"] * (server.MAX_NAMES + 1)}).status_code == 422
    assert client.post("/api/menu/match", json={"names": "김치찌개"}).status_code == 422
    long_name = "가" * 500
    body = client.post("/api/menu/match", json={"names": [long_name]}).json()
    assert len(body["entries"][0]["text"]) <= 60


# ── 저장된 요리를 분류별로 보기 ──────────────────────────────
def test_dishes_lists_categories_and_filters(client):
    body = client.post("/api/dishes", json={}).json()
    assert body["dishes"] == [] and {c["name"]: c["count"] for c in body["categories"]}["구이 [Gui]"] == 4

    body = client.post("/api/dishes", json={"categories": ["구이 [Gui]"]}).json()
    assert [d["name_ko"] for d in body["dishes"]] == ["불고기", "LA갈비", "조기구이", "조개구이"] and body["total"] == 4
    assert set(body["dishes"][0]) >= {"name_ko", "names", "roman", "category", "desc", "ingredients", "allergens", "observations", "spicy_levels"}

    assert [d["name_ko"] for d in client.post("/api/dishes", json={"query": "noodle"}).json()["dishes"]] == ["막국수", "칼국수", "잡채"]
    assert client.post("/api/dishes", json={"popular": True}).json()["dishes"][0]["name_ko"] == "김치찌개"


def test_dishes_limits_the_request(client):
    assert client.post("/api/dishes", json={"categories": ["밥 [Bap]"] * 41}).status_code == 422
    assert client.post("/api/dishes", json={"query": "가" * 201}).status_code == 422
    assert client.post("/api/dishes", json={"categories": "밥 [Bap]"}).status_code == 422
    assert client.post("/api/dishes", json={"query": "가" * 200}).json()["dishes"] == []  # 긴 말은 앞부분만 본다


# ── 화면으로 보내는 결과 형식 ────────────────────────────────
def test_entry_payload_is_plain_json(matcher):
    entry = matcher.match_item(ReadItem("김치찌개", "8,000", section="식사"))
    payload = entry_payload(entry)
    assert json.loads(json.dumps(payload, ensure_ascii=False)) == payload
    assert set(payload) == {
        "confidence", "text", "price", "price_text", "section", "note", "kind", "status", "unclear", "options", "qualifiers", "parts",
    }  # fmt: skip
    candidate = payload["parts"][0]["candidates"][0]
    assert candidate["allergens"] and all(set(item) == {"ko", "count"} for item in candidate["allergens"])
    assert all(set(item) == {"ko", "count", "names"} for item in candidate["ingredients"])
    assert candidate["observations"] >= max(item["count"] for item in candidate["ingredients"])
    assert len(candidate["recipes"]) <= 3


def test_ingredient_translations_come_from_parallel_lists(tmp_path):
    """AI Hub 자료는 한국어 재료 목록과 다른 언어 목록의 순서가 같다. 같은 자리의 말을 번역으로 쓴다."""
    folder = write_test_data(tmp_path / "translated", sources=("menu800",))

    def row(name, ko, en, ja):
        return {
            "food_type": "한식", "food_subtype": "찌개", "food_name_ko": name, "food_name_en": name + " EN",
            "ingredients_ko": json.dumps(ko, ensure_ascii=False), "ingredients_en": json.dumps(en),
            "ingredients_ja": json.dumps(ja, ensure_ascii=False), "allergens": "", "spicy_level": "",
        }  # fmt: skip

    _write_csv(
        folder / "aihub_menu_korean_clean.csv",
        AIHUB_COLUMNS,
        [
            row("김치찌개", ["김치", "돼지고기"], ["Kimchi", "Pork"], ["キムチ", "豚肉"]),
            row("김치찌개", ["김치", "돼지고기"], ["Kimchi", "Pork"], ["キムチ", "豚肉"]),
            row("김치찌개", ["김치", "두부"], ["Kimchi"], ["キムチ", "豆腐"]),  # 영어는 개수가 달라 쓰지 않는다
            row("부대찌개", ["돼지고기", "햄"], ["Pork meat", "Ham"], ["豚肉", "ハム"]),
        ],
    )
    catalog = Catalog.load(folder)
    assert catalog.ingredient_names["돼지고기"] == {"en": "Pork", "ja": "豚肉"}  # 더 자주 나온 번역
    assert catalog.ingredient_names["두부"] == {"ja": "豆腐"}

    payload = entry_payload(Matcher(catalog).match_item(ReadItem("김치찌개", "8,000")))
    ingredients = {item["ko"]: item for item in payload["parts"][0]["candidates"][0]["ingredients"]}
    assert ingredients["김치"] == {"ko": "김치", "count": 3, "names": {"en": "Kimchi", "ja": "キムチ"}}
    assert ingredients["두부"]["names"] == {"ja": "豆腐"}
