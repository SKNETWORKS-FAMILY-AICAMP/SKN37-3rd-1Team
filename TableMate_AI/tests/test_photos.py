"""요리 사진: 사진 색인(menuvision/photos.py), 화면으로 넘기는 값, 수집 도구(tools/fetch_dish_photos.py).

네트워크를 쓰지 않는다. 수집 도구에는 정해진 응답을 돌려주는 가짜 연결을 끼운다. 응답의 모양은 위키미디어 공용 API 와
한국관광공사 관광사진 API 의 문서에 맞춘 것이고, 실제 서비스에서 받은 것은 아니다.
"""
import importlib.util
import io
import json
import sys
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from menuvision import server, service
from menuvision.photos import SOURCES, PhotoIndex, attach_photos, photo_key
from menuvision.settings import ROOT


def _load_tool():
    spec = importlib.util.spec_from_file_location("fetch_dish_photos", ROOT / "tools" / "fetch_dish_photos.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # 자료형(dataclass)을 만들 때 모듈을 이름으로 찾는다
    spec.loader.exec_module(module)
    return module


tool = _load_tool()
KEY = "SECRET+KEY/=="  # 시험용으로 지어낸 값


def picture(size=(1000, 800), mode="RGB", fmt="JPEG", color=(180, 80, 60)) -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, color if mode == "RGB" else color + (255,)).save(out, fmt)
    return out.getvalue()


def write_index(folder, photos: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.json").write_text(json.dumps({"version": 1, "photos": photos}, ensure_ascii=False), encoding="utf-8")


# ── 사진 색인 ────────────────────────────────────────────────
def test_index_finds_photos_by_dish_name(tmp_path):
    folder = tmp_path / "photos"
    write_index(folder, {
        photo_key("김치찌개"): {"name": "김치찌개", "file": "aa.jpg", "source": "wikimedia", "author": "Kim  <b>A</b>", "license": "CC BY-SA 4.0", "page": "https://commons.wikimedia.org/wiki/File:A.jpg"},
        photo_key("된장찌개"): {"name": "된장찌개", "file": "missing.jpg", "source": "kto"},  # 파일이 없음
        photo_key("불고기"): {"name": "불고기", "file": "../../secret.jpg", "source": "kto"},  # 폴더 밖
        photo_key("잡채"): {"name": "잡채", "file": "note.txt", "source": "kto"},  # 그림이 아님
        photo_key("비빔밥"): {"name": "비빔밥", "file": "bb.jpg", "source": "어딘가", "page": "javascript:alert(1)"},
    })  # fmt: skip
    for name in ("aa.jpg", "bb.jpg", "note.txt"):
        (folder / name).write_bytes(picture())
    index = PhotoIndex(folder)
    assert len(index) == 2
    assert index.lookup("김치 찌개") == {"url": "photos/aa.jpg", "source": "wikimedia", "author": "Kim <b>A</b>", "license": "CC BY-SA 4.0", "page": "https://commons.wikimedia.org/wiki/File:A.jpg"}
    assert index.lookup("비빔밥") == {"url": "photos/bb.jpg", "source": "wikimedia", "author": "", "license": "", "page": ""}  # 모르는 출처·링크가 아닌 주소는 버린다
    for name in ("된장찌개", "불고기", "잡채", "없는요리", "", None):
        assert index.lookup(name) is None


def test_my_folder_wins_and_new_files_are_noticed(tmp_path):
    folder = tmp_path / "photos"
    index = PhotoIndex(folder)
    assert len(index) == 0 and index.lookup("김치찌개") is None  # 폴더가 없어도 된다

    write_index(folder, {photo_key("김치찌개"): {"file": "aa.jpg", "source": "kto", "author": "한국관광공사"}})
    (folder / "aa.jpg").write_bytes(picture())
    assert index.lookup("김치찌개")["source"] == "kto"  # 앱을 다시 켜지 않아도 새 사진이 보인다

    mine = folder / "my"
    mine.mkdir()
    (mine / "김치 찌개.PNG").write_bytes(picture(fmt="PNG"))
    (mine / "메모.txt").write_text("사진 아님", encoding="utf-8")
    assert index.lookup("김치찌개") == {"url": "photos/my/%EA%B9%80%EC%B9%98%20%EC%B0%8C%EA%B0%9C.PNG", "source": "mine", "author": "", "license": "", "page": ""}
    assert len(index) == 1 and index.lookup("메모") is None


def test_broken_index_file_does_not_stop_the_app(tmp_path):
    folder = tmp_path / "photos"
    folder.mkdir()
    (folder / "index.json").write_text("{not json", encoding="utf-8")
    assert len(PhotoIndex(folder)) == 0
    (folder / "index.json").write_text('["list"]', encoding="utf-8")
    assert PhotoIndex(folder).lookup("김치찌개") is None


def test_only_picture_files_inside_the_folder_are_served(tmp_path):
    folder = tmp_path / "photos"
    folder.mkdir()
    (folder / "aa.jpg").write_bytes(picture())
    (folder / "index.json").write_text("{}", encoding="utf-8")
    (tmp_path / "secret.jpg").write_bytes(picture())
    index = PhotoIndex(folder)
    assert index.path_for("aa.jpg") == (folder / "aa.jpg").resolve()
    for name in ("index.json", "../secret.jpg", "nothing.jpg", "", "my/../../secret.jpg", "/etc/passwd"):
        assert index.path_for(name) is None, name


# ── 화면으로 넘기는 값 ───────────────────────────────────────
@pytest.fixture
def photos(no_photos):
    """김치찌개와 비빔밥의 사진이 있는 색인 (테스트용 빈 폴더에 만든다)."""
    write_index(no_photos.folder, {
        photo_key("김치찌개"): {"file": "aa.jpg", "source": "wikimedia", "author": "Kim", "license": "CC BY 4.0", "page": "https://commons.wikimedia.org/wiki/File:A.jpg"},
        photo_key("비빔밥"): {"file": "bb.jpg", "source": "kto", "author": "한국관광공사", "license": "공공누리 제1유형"},
    })  # fmt: skip
    for name in ("aa.jpg", "bb.jpg"):
        (no_photos.folder / name).write_bytes(picture())
    return no_photos


def test_dishes_carry_their_photo_everywhere(vision, photos):
    stew = service.browse_dishes(vision, ["찌개 [Jjigae]"])["dishes"]
    assert stew[0]["photo"] == {"url": "photos/aa.jpg", "source": "wikimedia", "author": "Kim", "license": "CC BY 4.0", "page": "https://commons.wikimedia.org/wiki/File:A.jpg"}
    assert "photo" not in stew[1]  # 사진이 없는 요리에는 칸을 만들지 않는다 (화면이 그릇 그림을 보여 준다)

    read = service.handle_request(vision, {"id": "1", "kind": "read", "payload": {"image": "data:image/jpeg;base64," + __import__("base64").b64encode(picture()).decode()}})
    first = read["data"]["entries"][0]["parts"][0]["candidates"][0]
    assert first["name_ko"] == "김치찌개" and first["photo"]["url"] == "photos/aa.jpg"  # 메뉴판에서 읽은 요리에도

    matched = service.match_names(vision, ["비빔밥"])["entries"][0]["parts"][0]["candidates"][0]
    assert matched["photo"]["source"] == "kto"
    assert service.health(vision)["photos"] == 2
    assert json.loads(json.dumps(read, ensure_ascii=False)) == read
    assert attach_photos({"name_ko": "김치찌개"}, None) == {"name_ko": "김치찌개"}


def test_server_gives_the_same_photos_and_serves_the_files(vision, photos):
    client = TestClient(server.create_app(vision))
    body = client.post("/api/dishes", json={"query": "비빔밥"}).json()
    assert body == service.browse_dishes(vision, None, "비빔밥") and body["dishes"][0]["photo"]["url"] == "photos/bb.jpg"
    assert client.get("/api/health").json()["photos"] == 2

    response = client.get("/photos/bb.jpg")
    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg" and response.content[:2] == b"\xff\xd8"
    for path in ("/photos/index.json", "/photos/none.jpg", "/photos/..%2F..%2F.env.example", "/photos/%2e%2e/index.html"):
        assert client.get(path).status_code == 404, path


def test_screen_and_python_know_the_same_sources():
    app_js = (ROOT / "web" / "src" / "app.js").read_text(encoding="utf-8")
    texts = json.loads((ROOT / "web" / "src" / "i18n" / "ko.json").read_text(encoding="utf-8"))
    assert "['mine', 'recipe', 'kto', 'wikimedia']" in app_js and set(SOURCES) == {"mine", "recipe", "kto", "wikimedia"}
    for source in SOURCES:
        assert f"photo.src.{source}" in texts and source in tool.SOURCE_LABEL
    assert set(tool.ALL_SOURCES) == set(SOURCES) - {"mine"}


# ── 수집 도구: 찾기 ──────────────────────────────────────────
def wiki_page(index, title, license_name="CC BY-SA 4.0", width=1600, height=1200, mime="image/jpeg", description="", artist='<a href="//x">Tester <b>Kim</b></a>'):
    name = title.replace(" ", "_")
    return {
        "title": f"File:{title}.jpg", "index": index,
        "imageinfo": [{"thumburl": f"https://upload.example.org/thumb/{name}.jpg", "url": f"https://upload.example.org/{name}.jpg", "descriptionurl": f"https://commons.example.org/wiki/File:{name}.jpg",
                       "width": width, "height": height, "mime": mime,
                       "extmetadata": {"LicenseShortName": {"value": license_name}, "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"}, "Artist": {"value": artist}, "ImageDescription": {"value": description}}}],
    }  # fmt: skip


def wiki_http(pages_by_query: dict, calls: list | None = None):
    def get(url: str) -> bytes:
        query = parse_qs(urlsplit(url).query)
        term = query["gsrsearch"][0].replace(" filetype:bitmap", "")
        if calls is not None:
            calls.append((term, query))
        pages = pages_by_query.get(term, [])
        return json.dumps({"query": {"pages": {str(i): p for i, p in enumerate(pages)}}} if pages else {"batchcomplete": ""}).encode()

    return get


STEW = tool.Dish(photo_key("김치찌개"), "김치찌개", "Kimchijjigae", "Kimchi Stew", 13)


def test_wikimedia_takes_only_free_photos_named_after_the_dish():
    calls = []
    http = wiki_http({
        "김치찌개": [
            wiki_page(1, "Restaurant in Seoul"),  # 제목·설명에 요리 이름이 없다
            wiki_page(2, "Kimchi-jjigae at a market", license_name="GFDL"),  # 받지 않는 라이선스
            wiki_page(3, "Kimchi-jjigae tiny", width=200, height=150),  # 너무 작다
            wiki_page(4, "Kimchi-jjigae drawing", mime="image/svg+xml"),  # 사진 형식이 아니다
            wiki_page(5, "Kimchi-jjigae 2"),
            wiki_page(6, "Korean stew", description="김치 찌개 한 그릇", license_name="CC0", artist=""),
        ],
        "Kimchi Stew": [wiki_page(1, "Kimchi stew (4)", license_name="Public domain"), wiki_page(2, "Kimchi-jjigae 2")],
    }, calls)  # fmt: skip
    found = tool.find_wikimedia(STEW, http, "https://commons.example.org/w/api.php")
    assert [c.title for c in found] == ["Kimchi-jjigae 2", "Korean stew", "Kimchi stew (4)"]  # 검색 순서대로, 같은 사진은 한 번만
    first = found[0]
    assert (first.source, first.author, first.license) == ("wikimedia", "Tester Kim", "CC BY-SA 4.0")  # 저작자 칸의 태그는 뗀다
    assert first.image_url == "https://upload.example.org/thumb/Kimchi-jjigae_2.jpg" and first.page.endswith("/File:Kimchi-jjigae_2.jpg")
    assert [term for term, _ in calls] == ["김치찌개", "Kimchijjigae", "Kimchi Stew"]  # 한국어 이름, 로마자, 영어 이름
    assert calls[0][1]["gsrnamespace"] == ["6"] and calls[0][1]["iiurlwidth"] == [str(tool.MAX_SIDE)]


@pytest.mark.parametrize("name", ["CC BY-SA 4.0", "CC BY 2.0", "CC BY-SA 2.0 kr", "CC0", "CC0 1.0", "Public domain", "PD-self", "KOGL Type 1"])
def test_free_licenses(name):
    assert tool.FREE_LICENSE.match(name)


@pytest.mark.parametrize("name", ["GFDL", "CC BY-NC 4.0", "CC BY-NC-SA 3.0", "CC BY-ND 2.0", "Fair use", "", "Copyrighted", "KOGL Type 4"])
def test_licenses_that_are_not_taken(name):
    assert not tool.FREE_LICENSE.match(name)


def test_short_names_are_not_searched():
    """'죽'·'밥' 같은 한 글자 이름은 어떤 사진에도 걸리므로 찾지 않는다 (직접 넣는다)."""
    calls = []
    porridge = tool.Dish(photo_key("죽"), "죽", "Juk", "Porridge", 5)
    assert tool.find_wikimedia(porridge, wiki_http({}, calls), "https://commons.example.org/w/api.php") == []
    assert [term for term, _ in calls] == ["Porridge"]  # 영어 이름이 충분히 길 때만 그 이름으로
    assert tool.find_kto(porridge, lambda url: pytest.fail("부르면 안 된다"), KEY) == []


def kto_body(items) -> bytes:
    return json.dumps({"response": {"header": {"resultCode": "0000", "resultMsg": "OK"}, "body": {"items": items, "totalCount": 2}}}, ensure_ascii=False).encode()


def test_kto_matches_by_title_or_keyword_and_sends_the_key_encoded():
    seen = []

    def http(url: str) -> bytes:
        seen.append(url)
        return kto_body({"item": [
            {"galTitle": "서울 야경", "galWebImageUrl": "http://tong.example.kr/night.jpg", "galPhotographer": "김지호", "galSearchKeyword": "서울, 야경"},
            {"galTitle": "김치찌개 한 상", "galWebImageUrl": "http://tong.example.kr/stew.jpg", "galPhotographer": "한국관광공사 이범수", "galSearchKeyword": "음식"},
            {"galTitle": "전통시장 음식", "galWebImageUrl": "https://tong.example.kr/market.jpg", "galPhotographer": "", "galSearchKeyword": "시장, 김치찌개"},
        ]})  # fmt: skip

    found = tool.find_kto(STEW, http, KEY)
    assert [c.image_url for c in found] == ["https://tong.example.kr/stew.jpg", "http://tong.example.kr/stew.jpg", "https://tong.example.kr/market.jpg"]  # https 로 먼저 받아 본다
    assert (found[0].author, found[0].license, found[-1].author) == ("한국관광공사 이범수", tool.KTO_LICENSE, "한국관광공사")
    query = parse_qs(urlsplit(seen[0]).query)
    assert query["serviceKey"] == [KEY] and query["keyword"] == ["김치찌개"] and query["_type"] == ["json"]
    assert "SECRET%2BKEY%2F%3D%3D" in seen[0]  # 특수문자가 든 키는 인코딩해서 보낸다

    tool.find_kto(STEW, http, "SECRET%2BKEY%2F%3D%3D")  # 포털의 '인코딩된 키'를 넣은 경우: 한 번 더 인코딩하지 않는다
    assert parse_qs(urlsplit(seen[1]).query)["serviceKey"] == [KEY]
    assert tool.find_kto(STEW, lambda url: kto_body(""), KEY) == []  # 결과가 없을 때 items 가 빈 글자로 온다
    assert len(tool.find_kto(STEW, lambda url: kto_body({"item": {"galTitle": "김치찌개", "galWebImageUrl": "https://t.example.kr/a.jpg"}}), KEY)) == 1  # 한 건이면 목록이 아니다


@pytest.mark.parametrize(
    "response, expected",
    [
        (b"<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>", "등록되지 않은 키"),
        (b"<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>22</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>", "하루 호출량"),
        (json.dumps({"response": {"header": {"resultCode": "22", "resultMsg": "LIMITED"}}}).encode(), "하루 호출량"),
        (b"<html>gateway error</html>", "오류를 돌려줬습니다"),
    ],
)
def test_kto_problems_stop_the_source_without_showing_the_key(response, expected):
    with pytest.raises(tool.SourceStopped) as stopped:
        tool.find_kto(STEW, lambda url: response, KEY)
    assert expected in str(stopped.value) and "SECRET" not in str(stopped.value)


def test_recipe_photo_only_for_the_same_name():
    recipes = {photo_key("김치찌개"): "http://www.foodsafetykorea.go.kr/uploadimg/cook/10_1.png"}
    found = tool.find_recipe(STEW, recipes)
    assert [c.image_url for c in found] == ["https://www.foodsafetykorea.go.kr/uploadimg/cook/10_1.png", "http://www.foodsafetykorea.go.kr/uploadimg/cook/10_1.png"]
    assert found[0].source == "recipe" and found[0].author == "식품의약품안전처"
    assert tool.find_recipe(tool.Dish(photo_key("부대찌개"), "부대찌개"), recipes) == []  # '부대된장찌개' 같은 변형 요리의 사진은 쓰지 않는다


def test_dishes_and_recipe_photos_come_from_the_team_data(tmp_path):
    from tests.conftest import RECIPE_COLUMNS, _write_csv, write_test_data

    folder = write_test_data(tmp_path / "data")
    _write_csv(folder / "COOKRCP01_preprocessed.csv", RECIPE_COLUMNS, [
        {"RCP_SEQ": "1", "RCP_NM": "김치 찌개", "RCP_PAT2": "국&찌개", "ATT_FILE_NO_MAIN": "http://www.foodsafetykorea.go.kr/a.png"},
        {"RCP_SEQ": "2", "RCP_NM": "사진 없는 요리", "RCP_PAT2": "반찬", "ATT_FILE_NO_MAIN": ""},
        {"RCP_SEQ": "3", "RCP_NM": "이상한 주소", "RCP_PAT2": "반찬", "ATT_FILE_NO_MAIN": "javascript:alert(1)"},
    ])  # fmt: skip
    dishes, recipes = tool.load_dishes(folder)
    assert len(dishes) == 23 and dishes[0].ko == "김치찌개" and dishes[0].seen == 3  # 메뉴판에 자주 나오는 요리부터
    assert (dishes[0].roman, dishes[0].en, dishes[0].key) == ("Kimchijjigae", "Kimchi Stew", photo_key("김치찌개"))
    assert recipes == {photo_key("김치찌개"): "http://www.foodsafetykorea.go.kr/a.png"}


# ── 수집 도구: 그림 다듬기 ───────────────────────────────────
def test_thumbnail_is_a_small_jpeg_without_camera_data():
    big = Image.new("RGB", (3000, 2000), (10, 120, 200))
    exif = Image.Exif()
    exif[0x010F] = "CameraMaker"
    out = io.BytesIO()
    big.save(out, "JPEG", exif=exif)
    result = Image.open(io.BytesIO(tool.make_thumbnail(out.getvalue())))
    assert result.format == "JPEG" and result.size == (640, 427) and not result.getexif()

    clear = Image.open(io.BytesIO(tool.make_thumbnail(picture((800, 800), "RGBA", "PNG"))))
    assert clear.mode == "RGB" and clear.size == (640, 640)
    assert Image.open(io.BytesIO(tool.make_thumbnail(picture((400, 300))))).size == (400, 300)  # 작은 사진은 키우지 않는다


@pytest.mark.parametrize("data", [b"", b"<html>not found</html>", picture((200, 150)), picture((1600, 300))])
def test_unusable_pictures_are_rejected(data):
    with pytest.raises(ValueError):
        tool.make_thumbnail(data)


# ── 수집 도구: 받아서 기록하기 ───────────────────────────────
def run(tmp_path, dishes, responses: dict, sources=("recipe", "kto", "wikimedia"), recipes=None, key=KEY, **options):
    """가짜 연결로 collect 를 돌린다. responses: 주소에 들어 있는 글 → 응답(bytes) 또는 예외."""
    lines, requested = [], []

    def http(url: str) -> bytes:
        requested.append(url)
        for part, value in responses.items():
            if part in url:
                if isinstance(value, Exception):
                    raise value
                return value(url) if callable(value) else value
        raise tool.FetchFailed("HTTP 404")

    store = tool.Store.open(tmp_path / "photos")
    counts = tool.collect(dishes, store, list(sources), http, recipes or {}, key, delay=0, say=lines.append,
                          wikimedia_api="https://commons.example.org/w/api.php", kto_api="https://apis.example.kr/kto", **options)  # fmt: skip
    return store, counts, lines, requested


NOODLE = tool.Dish(photo_key("막국수"), "막국수", "Makguksu", "Buckwheat Noodles", 2)
PANCAKE = tool.Dish(photo_key("해물파전"), "해물파전", "Haemulpajeon", "Seafood and Green Onion Pancake", 0)


def test_collect_tries_sources_in_order_and_records_where_each_photo_came_from(tmp_path):
    responses = {
        "foodsafetykorea": picture(),
        "apis.example.kr/kto": lambda url: kto_body({"item": [{"galTitle": "막국수", "galWebImageUrl": "https://tong.example.kr/noodle.jpg", "galPhotographer": "이범수"}]}) if "%EB%A7%89" in url else kto_body(""),
        "tong.example.kr": picture(),
        "commons.example.org": wiki_http({"해물파전": [wiki_page(1, "Haemul-pajeon")]}),
        "upload.example.org": picture(),
    }  # fmt: skip
    store, counts, lines, requested = run(tmp_path, [STEW, NOODLE, PANCAKE], responses, recipes={STEW.key: "https://www.foodsafetykorea.go.kr/a.png"})
    assert (counts["recipe"], counts["kto"], counts["wikimedia"], counts["missing"]) == (1, 1, 1, 0)
    assert [store.photos[d.key]["source"] for d in (STEW, NOODLE, PANCAKE)] == ["recipe", "kto", "wikimedia"]
    assert not any("apis.example.kr" in url for url in requested[:1]) and sum("commons.example.org" in u for u in requested) == 3  # 찾으면 다음 출처는 부르지 않는다

    saved = json.loads((tmp_path / "photos" / "index.json").read_text(encoding="utf-8"))
    item = saved["photos"][PANCAKE.key]
    assert item["name"] == "해물파전" and item["license"] == "CC BY-SA 4.0" and item["author"] == "Tester Kim" and item["page"].startswith("https://commons.example.org/wiki/")
    assert Image.open(tmp_path / "photos" / item["file"]).format == "JPEG"
    assert PhotoIndex(tmp_path / "photos").lookup("해물 파전")["source"] == "wikimedia"  # 앱이 읽는 색인과 같은 파일이다
    assert all(KEY not in line and "serviceKey" not in line for line in lines)


def test_collect_resumes_and_looks_again_when_a_source_is_added(tmp_path):
    wiki_only = {"commons.example.org": wiki_http({"김치찌개": [wiki_page(1, "Kimchi-jjigae")]}), "upload.example.org": picture()}
    store, counts, _, _ = run(tmp_path, [STEW, NOODLE], wiki_only, sources=("wikimedia",))
    assert (counts["wikimedia"], counts["missing"]) == (1, 1) and store.missing[NOODLE.key]["tried"] == ["wikimedia"]

    _, counts, _, requested = run(tmp_path, [STEW, NOODLE], wiki_only, sources=("wikimedia",))
    assert counts["skipped"] == 2 and requested == []  # 다시 돌리면 이미 본 요리는 건너뛴다

    with_kto = {**wiki_only, "apis.example.kr/kto": kto_body({"item": [{"galTitle": "막국수", "galWebImageUrl": "https://tong.example.kr/n.jpg"}]}), "tong.example.kr": picture()}
    store, counts, _, _ = run(tmp_path, [STEW, NOODLE], with_kto, sources=("kto", "wikimedia"))
    assert counts["kto"] == 1 and counts["skipped"] == 1 and NOODLE.key not in store.missing  # 출처가 늘면 못 찾았던 요리를 다시 찾아본다

    _, counts, _, _ = run(tmp_path, [PANCAKE], {"commons.example.org": wiki_http({})}, sources=("wikimedia",))
    _, again, _, requested = run(tmp_path, [PANCAKE], {"commons.example.org": wiki_http({})}, sources=("wikimedia",), retry=True)
    assert counts["missing"] == 1 and again["missing"] == 1 and len(requested) == 3  # --retry 는 다시 찾아본다


def test_a_stopped_source_is_skipped_for_the_rest_of_the_run_and_not_recorded_as_missing(tmp_path):
    responses = {
        "apis.example.kr/kto": b"<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>",
        "commons.example.org": wiki_http({"김치찌개": [wiki_page(1, "Kimchi-jjigae")]}), "upload.example.org": picture(),
    }  # fmt: skip
    store, counts, lines, requested = run(tmp_path, [STEW, NOODLE], responses, sources=("kto", "wikimedia"))
    assert sum("apis.example.kr" in url for url in requested) == 1  # 키 문제를 알고 나면 더 부르지 않는다
    assert counts["wikimedia"] == 1 and store.missing[NOODLE.key]["tried"] == ["wikimedia"]  # 관광공사에서는 찾아보지 못했다고 적는다
    assert any("등록되지 않은 키" in line for line in lines) and all(KEY not in line for line in lines)

    store, counts, lines, _ = run(tmp_path / "b", [STEW], {"commons.example.org": tool.FetchFailed("HTTP 503")}, sources=("wikimedia",))
    assert counts["failed"] == 1 and store.missing == {}  # 연결 실패는 '없음'이 아니다. 다음 실행에서 다시 시도한다
    assert "연결하지 못했습니다" in lines[0] and "http" not in lines[0].lower().replace("http 503", "")  # 주소는 보여 주지 않는다


def test_bad_pictures_fall_through_to_the_next_candidate(tmp_path):
    pages = {"김치찌개": [wiki_page(1, "Kimchi-jjigae broken"), wiki_page(2, "Kimchi-jjigae small"), wiki_page(3, "Kimchi-jjigae good")]}
    responses = {"commons.example.org": wiki_http(pages), "broken": b"<html>error</html>", "small": picture((200, 200)), "good": picture()}
    store, counts, _, _ = run(tmp_path, [STEW], responses, sources=("wikimedia",))
    assert counts["wikimedia"] == 1 and store.photos[STEW.key]["title"] == "Kimchi-jjigae good"


def test_removed_photos_are_not_downloaded_again(tmp_path):
    pages = {"김치찌개": [wiki_page(1, "Kimchi-jjigae wrong"), wiki_page(2, "Kimchi-jjigae right")]}
    responses = {"commons.example.org": wiki_http(pages), "upload.example.org": picture()}
    store, _, _, _ = run(tmp_path, [STEW], responses, sources=("wikimedia",))
    first = store.photos[STEW.key]
    assert first["title"] == "Kimchi-jjigae wrong"

    assert store.remove("김치 찌개") is True and store.remove("없는요리") is False
    store.save()
    assert not (tmp_path / "photos" / first["file"]).exists() and first["page"] in store.blocked[STEW.key]
    store, counts, _, _ = run(tmp_path, [STEW], responses, sources=("wikimedia",))
    assert counts["wikimedia"] == 1 and store.photos[STEW.key]["title"] == "Kimchi-jjigae right"  # 지운 사진 다음 것을 받는다


def test_deleting_a_photo_file_by_hand_works_like_remove(tmp_path):
    """탐색기에서 사진 파일을 그냥 지워도 된다: 화면은 바로 그릇 그림으로 돌아가고, 도구는 다음에 돌릴 때 기록을 정리한다."""
    pages = {"김치찌개": [wiki_page(1, "Kimchi-jjigae wrong"), wiki_page(2, "Kimchi-jjigae right")], "막국수": [wiki_page(1, "Makguksu")]}
    responses = {"commons.example.org": wiki_http(pages), "upload.example.org": picture()}
    store, _, _, _ = run(tmp_path, [STEW, NOODLE], responses, sources=("wikimedia",))
    wrong = store.photos[STEW.key]
    (tmp_path / "photos" / wrong["file"]).unlink()  # 사람이 파일을 직접 지움

    index = PhotoIndex(tmp_path / "photos")
    assert index.lookup("김치찌개") is None and index.lookup("막국수") is not None  # 화면: 지운 요리만 그릇 그림으로

    reopened = tool.Store.open(tmp_path / "photos")
    assert reopened.cleared == ["김치찌개"] and STEW.key not in reopened.photos and NOODLE.key in reopened.photos
    assert wrong["page"] in reopened.blocked[STEW.key]  # 같은 사진은 다시 받지 않는다
    reopened.save()
    store, counts, _, _ = run(tmp_path, [STEW, NOODLE], responses, sources=("wikimedia",))
    assert counts["wikimedia"] == 1 and store.photos[STEW.key]["title"] == "Kimchi-jjigae right" and store.cleared == []
    store.write_reports([STEW, NOODLE])
    assert "Kimchi-jjigae wrong" not in (tmp_path / "photos" / "credits.csv").read_text(encoding="utf-8-sig")  # 출처 목록에도 남지 않는다
    assert f"파일: {store.photos[STEW.key]['file']}" in (tmp_path / "photos" / "review.html").read_text(encoding="utf-8")  # 확인 페이지에 파일 이름이 보인다


def test_my_own_photos_are_left_alone(tmp_path):
    mine = tmp_path / "photos" / "my"
    mine.mkdir(parents=True)
    (mine / "김치찌개.jpg").write_bytes(picture())
    (mine / "읽어주세요.txt").write_text("사진 아님", encoding="utf-8")
    store, counts, _, requested = run(tmp_path, [STEW], {}, sources=("wikimedia",))
    assert counts["skipped"] == 1 and requested == [] and store.photos == {}


def test_reports_list_sources_and_escape_text_from_the_internet(tmp_path):
    pages = {"김치찌개": [wiki_page(1, "Kimchi-jjigae <script>alert(1)</script>", artist="<b>A & B</b>")]}
    store, _, _, _ = run(tmp_path, [STEW], {"commons.example.org": wiki_http(pages), "upload.example.org": picture()}, sources=("wikimedia",))
    assert store.photos[STEW.key]["title"] == "Kimchi-jjigae alert(1)" and store.photos[STEW.key]["author"] == "A & B"  # 받은 글에서 태그는 뗀다
    store.photos["x"] = {"name": '<img src=x onerror="alert(2)">', "file": "x.jpg", "source": "kto", "author": "<i>who</i>", "license": "L", "title": "t"}  # 색인을 손으로 고친 경우
    store.write_reports([STEW, NOODLE])
    folder = tmp_path / "photos"
    review = (folder / "review.html").read_text(encoding="utf-8")
    assert "<script>" not in review and "<img src=x" not in review and "&lt;img src=x onerror=" in review and "&lt;i&gt;who" in review and "A &amp; B" in review
    assert "막국수" in review and "사진이 없는 요리 — 1개" in review and "--remove" in review
    rows = (folder / "credits.csv").read_text(encoding="utf-8-sig").splitlines()
    assert rows[0].startswith("요리,파일,출처,저작자,이용 조건") and rows[2].startswith("김치찌개,") and "위키미디어 공용" in rows[2] and "CC BY-SA 4.0" in rows[2]


def test_tool_reads_keys_only_from_the_environment():
    source = (ROOT / "tools" / "fetch_dish_photos.py").read_text(encoding="utf-8")
    assert 'os.getenv("DATA_GO_KR_KEY")' in source and "serviceKey={service_key}" in source
    assert "print(url" not in source and "say(url" not in source  # 주소(키가 들어 있다)를 찍지 않는다
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "\nDATA_GO_KR_KEY=\n" in example and "\nPHOTO_CONTACT=\n" in example  # 예시 파일에는 값을 적지 않는다
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "web/photos/*" in ignore
