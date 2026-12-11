"""요리 사진을 이름으로 찾아 내려받는다 → web/photos/   (한 장씩 구하지 않아도 되게)

    python tools/fetch_dish_photos.py                  # 800선 전부 시도 (메뉴판에 자주 나오는 요리부터). 멈췄다 다시 돌리면 이어서 받는다
    python tools/fetch_dish_photos.py --limit 50       # 이번에는 50개까지만
    python tools/fetch_dish_photos.py --popular        # 메뉴판 자료에도 나오는 요리만 (추천에 나오는 요리)
    python tools/fetch_dish_photos.py --sources recipe,wikimedia      # 쓸 출처와 순서
    python tools/fetch_dish_photos.py --remove 죽 된장국              # 엉뚱한 사진 지우기 (같은 사진은 다시 받지 않는다)
                                                                     # 탐색기에서 사진 파일을 그냥 지워도 된다. 다음에 이 도구를 돌릴 때 같은 처리를 한다
    python tools/fetch_dish_photos.py --retry          # 지난번에 못 찾은 요리를 다시 시도
    python tools/fetch_dish_photos.py --report         # 내려받지 않고 지금 상태만 보기

출처 (앞에서부터 시도하고, 하나 찾으면 다음 요리로 넘어간다)
  recipe     팀의 레시피 CSV(식약처 조리식품의 레시피 DB)에 들어 있는 사진 주소. 이름이 정확히 같은 요리만
  kto        한국관광공사 포토코리아 사진 (공공누리 제1유형). .env 에 DATA_GO_KR_KEY 가 있을 때만
  wikimedia  위키미디어 공용. 자유 이용 라이선스이고 제목·설명에 그 요리 이름이 있는 사진만

만드는 것
  web/photos/<코드>.jpg     긴 변 640px 로 줄인 사진
  web/photos/index.json     요리 → 사진과 출처 (화면이 읽는다)
  web/photos/credits.csv    출처 목록 (문서·발표 자료에 붙일 수 있다)
  web/photos/review.html    받은 사진을 한눈에 보는 페이지 ← 꼭 열어 보고 엉뚱한 사진은 --remove 로 지운다

직접 구한 사진은 web/photos/my/김치찌개.jpg 처럼 요리 이름으로 넣으면 된다 (이 도구와 무관하게 화면에 나오고, 수집한 사진보다 먼저 쓴다).
키는 .env 에만 둔다. 이 도구는 주소나 키를 화면·기록에 찍지 않는다.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageOps  # noqa: E402

from menuvision.catalog import Catalog  # noqa: E402
from menuvision.handoff import dish_payload  # noqa: E402
from menuvision.normalize import normalize_key  # noqa: E402
from menuvision.photos import IMAGE_SUFFIXES, INDEX_NAME, MY_FOLDER, PHOTO_DIR, photo_key  # noqa: E402
from menuvision.settings import get_settings  # noqa: E402

ALL_SOURCES = ("recipe", "kto", "wikimedia")
WIKIMEDIA_API = "https://commons.wikimedia.org/w/api.php"
KTO_API = "https://apis.data.go.kr/B551011/PhotoGalleryService1/gallerySearchList1"
SOURCE_LABEL = {
    "recipe": "식품의약품안전처 조리식품의 레시피 DB",
    "kto": "한국관광공사 포토코리아",
    "wikimedia": "위키미디어 공용",
    "mine": "팀이 준비한 사진",
}
KTO_LICENSE = "공공누리 제1유형 (출처표시)"
RECIPE_LICENSE = "공공데이터포털 개방 자료 (이용허락범위 제한 없음)"
# 위키미디어 공용에서 받아도 되는 라이선스: 출처만 밝히면 쓸 수 있는 것 (GFDL 단독, 공정 이용 등은 받지 않는다)
FREE_LICENSE = re.compile(r"^(cc0( 1\.0)?|cc by(-sa)? \d\.\d( [a-z-]{2,10})?|public domain|pd[- ].*|kogl type 1)$", re.IGNORECASE)
MAX_SIDE = 640  # 저장하는 사진의 긴 변
MIN_SIDE = 240  # 이보다 작은 사진은 받지 않는다
MAX_RATIO = 2.6  # 너무 길쭉한 그림(띠 모양, 표)은 받지 않는다
MAX_BYTES = 25_000_000
JPEG_QUALITY = 82
TEXT_LIMIT = 120

Http = Callable[[str], bytes]


class SourceStopped(Exception):
    """이 출처를 이번 실행에서 더 쓰지 않는다 (키 문제, 하루 호출량 초과). 메시지는 그대로 보여 줘도 되는 문장."""


class FetchFailed(Exception):
    """요청 하나가 실패했다. 메시지에 주소를 넣지 않는다 (주소에 키가 들어 있을 수 있다)."""


# ── 요리 목록 ────────────────────────────────────────────────
@dataclass
class Dish:
    key: str
    ko: str
    roman: str = ""
    en: str = ""
    seen: int = 0  # 메뉴판 자료에 나온 횟수


def load_dishes(data_dir: Path) -> tuple[list[Dish], dict[str, str]]:
    """800선의 요리(자주 나오는 것부터)와, 레시피 이름 → 사진 주소."""
    catalog = Catalog.load(data_dir)
    dishes = []
    for entry in catalog.entries.values():
        if not entry.menu800:
            continue
        info = dish_payload(entry.to_dict())
        dishes.append(Dish(photo_key(info["name_ko"]), info["name_ko"], info["roman"], info["names"].get("en", ""), info["observations"]))
    dishes.sort(key=lambda d: -d.seen)  # 같은 횟수면 자료의 순서
    recipe_photos: dict[str, str] = {}
    name = catalog.files.get("recipe")
    if name:
        with (data_dir / name).open(encoding="utf-8-sig", newline="") as fp:
            for row in csv.DictReader(fp):
                url = (row.get("ATT_FILE_NO_MAIN") or "").strip()
                if url.startswith(("http://", "https://")):
                    recipe_photos.setdefault(normalize_key(row.get("RCP_NM", "")), url)
    return dishes, recipe_photos


# ── 가져오기 ─────────────────────────────────────────────────
def make_http(user_agent: str, timeout: float = 30.0, retries: int = 2, pause: float = 2.0) -> Http:
    """주소 하나를 받아 오는 함수. 실패해도 주소는 알리지 않는다."""

    def get(url: str) -> bytes:
        last = "연결 실패"
        for attempt in range(retries + 1):
            try:
                request = urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept": "*/*"})
                with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (http/https 만 만든다)
                    data = response.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise FetchFailed("파일이 너무 큽니다")
                return data
            except urllib.error.HTTPError as exc:
                last = f"HTTP {exc.code}"
                if exc.code not in (429, 500, 502, 503, 504):
                    break
                wait = min(60.0, float(exc.headers.get("Retry-After") or 0) if (exc.headers.get("Retry-After") or "").isdigit() else pause * (attempt + 1))
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last = type(exc).__name__
                if attempt >= 1:
                    break  # 연결이 안 되는 곳은 오래 붙잡지 않는다
                wait = 1.0
            if attempt < retries:
                time.sleep(wait)
        raise FetchFailed(last)

    return get


@dataclass
class Candidate:
    source: str
    image_url: str
    page: str = ""
    author: str = ""
    license: str = ""
    license_url: str = ""
    title: str = ""


def _plain(value: object) -> str:
    """출처 글에서 태그를 떼고 한 줄로 만든다 (위키미디어의 저작자 칸은 HTML 이다)."""
    text = re.sub(r"<[^>]+>", " ", str(value or ""))
    return " ".join(html.unescape(text).split())[:TEXT_LIMIT]


def _alnum(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _secure_first(url: str, api: str = "https://") -> list[str]:
    """그림 주소를 https 로 먼저 받아 보고, 안 되면 적힌 주소(http)로 받는다. 시험용 서버(http)를 쓸 때는 적힌 주소만."""
    secure = re.sub(r"^http://", "https://", url)
    return [url] if secure == url or not api.startswith("https://") else [secure, url]


def find_recipe(dish: Dish, recipe_photos: dict[str, str]) -> list[Candidate]:
    url = recipe_photos.get(dish.key)
    if not url:
        return []
    return [Candidate("recipe", u, page="https://www.foodsafetykorea.go.kr/api/openApiInfo.do?svc_no=COOKRCP01", author="식품의약품안전처", license=RECIPE_LICENSE, title=dish.ko) for u in _secure_first(url)]


def find_kto(dish: Dish, http: Http, key: str, api: str = KTO_API) -> list[Candidate]:
    """한국관광공사 포토코리아에서 제목에 요리 이름이 있는 사진을 찾는다."""
    if len(dish.key) < 2:
        return []  # '죽', '밥' 같은 한 글자 이름은 엉뚱한 사진이 걸린다
    service_key = key if "%" in key else urllib.parse.quote(key, safe="")  # 포털이 주는 두 가지 키(인코딩/디코딩)를 모두 받는다
    query = urllib.parse.urlencode({"numOfRows": 10, "pageNo": 1, "MobileOS": "ETC", "MobileApp": "TableMate", "arrange": "A", "keyword": dish.ko, "_type": "json"})
    raw = http(f"{api}?serviceKey={service_key}&{query}")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        text = raw[:2000].decode("utf-8", "replace")  # 키 문제는 JSON 이 아니라 XML 로 온다
        code = re.search(r"<returnReasonCode>(\d+)</returnReasonCode>", text)
        raise SourceStopped(_kto_problem(code.group(1) if code else "")) from None
    header = (data.get("response") or {}).get("header") or {}
    code = str(header.get("resultCode", data.get("resultCode", "")))
    if code not in ("0000", "00"):
        raise SourceStopped(_kto_problem(code))
    items = ((data.get("response") or {}).get("body") or {}).get("items") or {}
    rows = items.get("item") if isinstance(items, dict) else []
    rows = [rows] if isinstance(rows, dict) else (rows or [])
    found = []
    for row in rows:
        title, keywords = str(row.get("galTitle", "")), str(row.get("galSearchKeyword", ""))
        image = str(row.get("galWebImageUrl", ""))
        named = dish.key in normalize_key(title) or dish.key in {normalize_key(k) for k in keywords.split(",")}
        if named and image.startswith(("http://", "https://")):
            for address in _secure_first(image, api):
                found.append(Candidate("kto", address, page="https://phoko.visitkorea.or.kr/", author=_plain(row.get("galPhotographer")) or "한국관광공사", license=KTO_LICENSE, license_url="https://www.kogl.or.kr/info/licenseType1.do", title=_plain(title)))
    return found


def _kto_problem(code: str) -> str:
    known = {
        "22": "한국관광공사 API 의 하루 호출량을 다 썼습니다. 내일 다시 실행하면 이어서 받습니다.",
        "30": "DATA_GO_KR_KEY 가 등록되지 않은 키입니다. 공공데이터포털에서 '한국관광공사_관광사진 정보_GW' 활용신청이 승인됐는지 확인해 주세요.",
        "31": "DATA_GO_KR_KEY 의 사용 기한이 지났습니다.",
        "20": "이 키로는 '한국관광공사_관광사진 정보_GW' 를 쓸 수 없습니다. 활용신청을 확인해 주세요.",
    }
    return known.get(code, f"한국관광공사 API 가 오류를 돌려줬습니다 (코드 {code or '알 수 없음'}).") + " 이번 실행에서는 이 출처를 건너뜁니다."


def find_wikimedia(dish: Dish, http: Http, api: str = WIKIMEDIA_API) -> list[Candidate]:
    """위키미디어 공용에서 자유 이용 라이선스이고 제목·설명에 요리 이름이 있는 사진을 찾는다."""
    roman, english = _alnum(dish.roman), _alnum(dish.en)
    queries = [q for q in (dish.ko if len(dish.key) >= 2 else "", dish.roman if len(roman) >= 5 else "", dish.en if len(english) >= 6 else "") if q]
    found, seen = [], set()
    schemes = ("https://",) if api.startswith("https://") else ("https://", "http://")  # 실제 주소에서는 https 그림만 받는다 (http 는 시험용 서버)
    for query in dict.fromkeys(queries):
        params = urllib.parse.urlencode({
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 8,
            "gsrsearch": f"{query} filetype:bitmap", "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": MAX_SIDE,
            "iiextmetadatafilter": "LicenseShortName|LicenseUrl|Artist|ImageDescription|ObjectName",
        })  # fmt: skip
        try:
            pages = (json.loads(http(f"{api}?{params}").decode("utf-8")).get("query") or {}).get("pages") or {}
        except (ValueError, UnicodeDecodeError):
            raise FetchFailed("응답을 읽지 못했습니다") from None
        for page in sorted(pages.values(), key=lambda p: p.get("index", 0)):
            info = (page.get("imageinfo") or [{}])[0]
            meta = {k: _plain((v or {}).get("value")) for k, v in (info.get("extmetadata") or {}).items()}
            title = re.sub(r"^File:|\.[A-Za-z0-9]+$", "", str(page.get("title", "")))
            page_url, image = str(info.get("descriptionurl", "")), str(info.get("thumburl") or info.get("url") or "")
            if not image.startswith(schemes) or page_url in seen or info.get("mime") not in ("image/jpeg", "image/png"):
                continue
            if min(int(info.get("width") or 0), int(info.get("height") or 0)) < MIN_SIDE or not FREE_LICENSE.match(meta.get("LicenseShortName", "")):
                continue
            text = " ".join([title, meta.get("ImageDescription", ""), meta.get("ObjectName", "")])
            named = (len(dish.key) >= 2 and dish.key in normalize_key(text)) or (len(roman) >= 5 and roman in _alnum(title)) or (len(english) >= 6 and english in _alnum(title))
            if not named:
                continue  # 검색에는 걸렸지만 제목·설명에 요리 이름이 없는 사진 (식당 풍경, 다른 요리)
            seen.add(page_url)
            found.append(Candidate("wikimedia", image, page=page_url, author=meta.get("Artist", ""), license=meta.get("LicenseShortName", ""), license_url=meta.get("LicenseUrl", ""), title=_plain(title)))
    return found


def make_thumbnail(data: bytes) -> bytes:
    """내려받은 그림을 확인하고 긴 변 640px JPEG 로 줄인다. 그림이 아니거나 쓰기 어려운 모양이면 ValueError."""
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except Exception as exc:  # noqa: BLE001 (그림이 아닌 모든 경우)
        raise ValueError("그림 파일이 아닙니다") from exc
    image = ImageOps.exif_transpose(image)
    if min(image.size) < MIN_SIDE:
        raise ValueError("사진이 너무 작습니다")
    if max(image.size) / min(image.size) > MAX_RATIO:
        raise ValueError("사진이 너무 길쭉합니다")
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        canvas = Image.new("RGB", image.size, "white")
        canvas.paste(image, mask=image.split()[-1])
        image = canvas
    else:
        image = image.convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True)  # 촬영 정보(EXIF)는 저장하지 않는다
    return out.getvalue()


# ── 기록 ─────────────────────────────────────────────────────
@dataclass
class Store:
    """web/photos 폴더의 사진과 색인."""

    folder: Path = PHOTO_DIR
    photos: dict = field(default_factory=dict)
    missing: dict = field(default_factory=dict)  # 찾지 못한 요리 (다시 찾지 않게)
    blocked: dict = field(default_factory=dict)  # 사람이 지운 사진 (다시 받지 않게)
    cleared: list = field(default_factory=list)  # 이번에 열면서 알아챈, 폴더에서 직접 지워진 사진의 요리 이름

    @classmethod
    def open(cls, folder: Path = PHOTO_DIR) -> "Store":
        store = cls(folder)
        path = folder / INDEX_NAME
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            store.photos, store.missing, store.blocked = data.get("photos", {}), data.get("missing", {}), data.get("blocked", {})
        # 탐색기에서 사진 파일을 직접 지운 경우: --remove 로 지운 것과 똑같이 처리한다 (기록에서 빼고, 같은 사진은 다시 받지 않는다)
        for key in [k for k, item in store.photos.items() if not (folder / Path(str(item.get("file", ""))).name).is_file()]:
            store.cleared.append(store.photos[key].get("name", key))
            store.remove(key)
        return store

    def mine(self) -> set[str]:
        folder = self.folder / MY_FOLDER
        return {photo_key(p.stem) for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES} if folder.is_dir() else set()

    def save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        data = {"version": 1, "updated": date.today().isoformat(), "photos": self.photos, "missing": self.missing, "blocked": self.blocked}
        temp = self.folder / (INDEX_NAME + ".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        temp.replace(self.folder / INDEX_NAME)  # 쓰는 도중에 멈춰도 색인이 깨지지 않게

    def add(self, dish: Dish, candidate: Candidate, jpeg: bytes) -> None:
        name = hashlib.sha1(dish.key.encode("utf-8")).hexdigest()[:12] + ".jpg"  # noqa: S324 (파일 이름용)
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / name).write_bytes(jpeg)
        self.photos[dish.key] = {
            "name": dish.ko, "file": name, "source": candidate.source, "author": candidate.author, "license": candidate.license,
            "license_url": candidate.license_url, "page": candidate.page, "title": candidate.title, "original": candidate.image_url, "fetched": date.today().isoformat(),
        }  # fmt: skip
        self.missing.pop(dish.key, None)

    def remove(self, name: str) -> bool:
        key = name if name in self.photos else photo_key(name)
        item = self.photos.pop(key, None)
        if not item:
            return False
        (self.folder / Path(item["file"]).name).unlink(missing_ok=True)
        self.blocked.setdefault(key, [])
        for address in (item.get("page"), item.get("original")):
            if address and address not in self.blocked[key]:
                self.blocked[key].append(address)
        return True

    def write_reports(self, dishes: list[Dish]) -> None:
        """credits.csv 와 review.html 을 다시 쓴다."""
        self.folder.mkdir(parents=True, exist_ok=True)
        rows = sorted(self.photos.values(), key=lambda item: item.get("name", ""))
        with (self.folder / "credits.csv").open("w", encoding="utf-8-sig", newline="") as fp:
            writer = csv.writer(fp)
            writer.writerow(["요리", "파일", "출처", "저작자", "이용 조건", "이용 조건 주소", "원본 페이지", "받은 날"])
            for item in rows:
                writer.writerow([item.get("name", ""), item.get("file", ""), SOURCE_LABEL.get(item.get("source"), item.get("source", "")), item.get("author", ""),
                                 item.get("license", ""), item.get("license_url", ""), item.get("page", ""), item.get("fetched", "")])  # fmt: skip
        e = html.escape
        cards = "".join(
            f'<figure><img src="{e(urllib.parse.quote(Path(item.get("file", "")).name))}" alt="" loading="lazy"><figcaption><b>{e(item.get("name", ""))}</b>'
            f'<br>{e(SOURCE_LABEL.get(item.get("source"), ""))}<br><small>{e(item.get("title", ""))}<br>{e(item.get("author", ""))} · {e(item.get("license", ""))}<br>파일: {e(Path(item.get("file", "")).name)}</small></figcaption></figure>'
            for item in rows
        )
        names = {d.key: d.ko for d in dishes}
        without = sorted(names[k] for k in names if k not in self.photos and k not in self.mine())
        page = f"""<!doctype html><html lang="ko"><meta charset="utf-8"><title>요리 사진 확인</title>
<style>body{{font:14px/1.5 system-ui,sans-serif;margin:20px;color:#20232b}}.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:12px}}
figure{{margin:0;border:1px solid #e3dfd3;border-radius:10px;overflow:hidden;background:#fff}}img{{width:100%;height:150px;object-fit:cover;display:block;background:#f3efe4}}
figcaption{{padding:8px}}small{{color:#5d616b;overflow-wrap:anywhere}}code{{background:#f3efe4;padding:2px 5px;border-radius:4px}}</style>
<h1>요리 사진 확인 — {len(rows)}장</h1>
<p>이름과 다른 음식이거나 음식이 아닌 사진이 있으면 지워 주세요. 이 폴더(<code>web/photos</code>)에서 그 사진 파일을 그냥 지워도 되고(파일 이름은 사진 아래에 있습니다),
명령으로 지워도 됩니다: <code>python tools/fetch_dish_photos.py --remove 요리이름 요리이름</code><br>
지운 사진은 다시 받지 않습니다. 직접 구한 사진은 <code>web/photos/my/요리이름.jpg</code> 로 넣으면 됩니다.</p>
<div class="grid">{cards}</div>
<h2>사진이 없는 요리 — {len(without)}개</h2><p>{e(", ".join(without))}</p></html>"""
        (self.folder / "review.html").write_text(page, encoding="utf-8")


# ── 실행 ─────────────────────────────────────────────────────
def collect(dishes: list[Dish], store: Store, sources: list[str], http: Http, recipe_photos: dict[str, str], kto_key: str = "", *,
            retry: bool = False, delay: float = 1.0, say: Callable[[str], None] = print, wikimedia_api: str = WIKIMEDIA_API, kto_api: str = KTO_API) -> dict[str, int]:  # fmt: skip
    """요리마다 출처를 차례로 시도해 사진을 받는다. 받은 수를 출처별로 돌려준다."""
    counts = {source: 0 for source in sources}
    counts.update(skipped=0, missing=0, failed=0)
    active, mine = list(sources), store.mine()
    for number, dish in enumerate(dishes, 1):
        before = set((store.missing.get(dish.key) or {}).get("tried", []))  # 지난번에 찾아본 출처
        if dish.key in store.photos or dish.key in mine or (dish.key in store.missing and not retry and set(active) <= before):
            counts["skipped"] += 1  # 이미 있거나, 같은 출처들에서 못 찾았던 요리 (출처가 늘면 다시 찾아본다)
            continue
        blocked, got, failed, tried = set(store.blocked.get(dish.key, [])), None, False, []
        for source in list(active):
            try:
                if source == "recipe":
                    candidates = find_recipe(dish, recipe_photos)
                elif source == "kto":
                    candidates = find_kto(dish, http, kto_key, kto_api)
                    time.sleep(delay)
                else:
                    candidates = find_wikimedia(dish, http, wikimedia_api)
                    time.sleep(delay)
            except SourceStopped as stop:
                say(f"  ! {stop}")
                active.remove(source)
                failed = True  # 이 출처에서는 찾아보지 못했으므로 '없음'으로 적지 않는다
                continue
            except FetchFailed as problem:
                say(f"  ! {dish.ko}: {SOURCE_LABEL[source]} 에 연결하지 못했습니다 ({problem})")
                failed = True
                continue
            tried.append(source)
            for candidate in candidates:
                if candidate.page in blocked or candidate.image_url in blocked:
                    continue
                try:
                    jpeg = make_thumbnail(http(candidate.image_url))
                except (FetchFailed, ValueError):
                    continue  # 받지 못했거나 쓸 수 없는 그림이면 다음 후보
                store.add(dish, candidate, jpeg)
                got = candidate
                break
            if got:
                break
        if got:
            counts[got.source] += 1
            say(f"[{number}/{len(dishes)}] {dish.ko} ← {SOURCE_LABEL[got.source]}")
        else:
            counts["failed" if failed else "missing"] += 1
            if tried:  # 찾아본 출처만 적는다. 연결하지 못한 출처는 다음 실행에서 다시 시도한다
                store.missing[dish.key] = {"name": dish.ko, "tried": sorted(before | set(tried)), "at": date.today().isoformat()}
        store.save()
        if not active:
            say("쓸 수 있는 출처가 없어 멈춥니다.")
            break
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="요리 사진을 이름으로 찾아 web/photos 에 내려받는다.")
    parser.add_argument("--sources", default=",".join(ALL_SOURCES), help="쓸 출처와 순서 (기본: recipe,kto,wikimedia)")
    parser.add_argument("--limit", type=int, default=0, help="이번에 살펴볼 요리 수 (기본: 전부)")
    parser.add_argument("--popular", action="store_true", help="메뉴판 자료에도 나오는 요리만")
    parser.add_argument("--retry", action="store_true", help="지난번에 찾지 못한 요리도 다시 시도")
    parser.add_argument("--remove", nargs="+", metavar="요리이름", help="이 요리들의 사진을 지운다 (같은 사진은 다시 받지 않는다)")
    parser.add_argument("--report", action="store_true", help="내려받지 않고 지금 상태만 보여 준다")
    parser.add_argument("--delay", type=float, default=1.0, help="검색 사이에 쉬는 시간(초). 기본 1초")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # 터미널이 찍지 못하는 글자가 있어도 멈추지 않게 (Windows)

    store = Store.open()
    try:
        dishes, recipe_photos = load_dishes(get_settings().data_dir)
    except Exception as exc:  # noqa: BLE001 (설정·자료 문제를 문장으로 알린다)
        print(f"자료를 읽지 못했습니다: {exc}")
        return 1
    if args.popular:
        dishes = [d for d in dishes if d.seen]
    if store.cleared:
        print(f"폴더에서 직접 지운 사진 {len(store.cleared)}장을 기록에서도 뺐습니다 (같은 사진은 다시 받지 않습니다): {', '.join(store.cleared[:10])}{' …' if len(store.cleared) > 10 else ''}")
        store.save()

    if args.remove:
        for name in args.remove:
            print(("지움: " if store.remove(name) else "사진이 없습니다: ") + name)
        store.save()
        store.write_reports(dishes)
        return 0

    have = sum(1 for d in dishes if d.key in store.photos or d.key in store.mine())
    print(f"요리 {len(dishes)}개 · 사진 있음 {have}개 · 지난번에 못 찾음 {sum(1 for d in dishes if d.key in store.missing)}개")
    if args.report:
        store.write_reports(dishes)
        print(f"확인 페이지: {store.folder / 'review.html'}")
        return 0

    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    unknown = [s for s in sources if s not in ALL_SOURCES]
    if unknown:
        print(f"모르는 출처입니다: {', '.join(unknown)} (쓸 수 있는 것: {', '.join(ALL_SOURCES)})")
        return 1
    kto_key = (os.getenv("DATA_GO_KR_KEY") or "").strip()
    if "kto" in sources and not kto_key:
        print("· .env 에 DATA_GO_KR_KEY 가 없어 한국관광공사 사진은 건너뜁니다 (공공데이터포털에서 '한국관광공사_관광사진 정보_GW' 활용신청 후 키를 넣으세요).")
        sources.remove("kto")
    contact = (os.getenv("PHOTO_CONTACT") or "").strip()
    if "wikimedia" in sources and not contact:
        print("· .env 에 PHOTO_CONTACT(연락받을 메일 주소)를 적어 두면 위키미디어의 이용 규칙에 맞습니다. 지금은 연락처 없이 요청합니다.")
    agent = f"TableMateDishPhotos/0.5 (student project; contact: {contact or 'not provided'})"
    todo = dishes[: args.limit] if args.limit > 0 else dishes
    started = time.time()
    try:
        counts = collect(todo, store, sources, make_http(agent), recipe_photos, kto_key, retry=args.retry, delay=max(0.2, args.delay),
                         wikimedia_api=os.getenv("PHOTO_WIKIMEDIA_API") or WIKIMEDIA_API, kto_api=os.getenv("PHOTO_KTO_API") or KTO_API)  # fmt: skip
    except KeyboardInterrupt:
        print("\n멈췄습니다. 다시 실행하면 이어서 받습니다.")
        counts = {}
    store.save()
    store.write_reports(dishes)
    got = {SOURCE_LABEL[s]: n for s, n in counts.items() if s in ALL_SOURCES and n}
    print(f"\n받은 사진 {sum(got.values())}장 {got or ''} · 못 찾음 {counts.get('missing', 0)} · 연결 실패 {counts.get('failed', 0)} · 건너뜀 {counts.get('skipped', 0)} · {time.time() - started:.0f}초")
    print(f"확인 페이지를 열어 엉뚱한 사진을 지워 주세요: {store.folder / 'review.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
