"""화면이 Vision 에 시키는 일 — 사진 읽기, 이름으로 다시 찾기, 분류별로 요리 보기, (연결되어 있으면) 질문에 답하기.

화면(web/index.html)이 어느 길로 오든 같은 함수를 쓴다.

  · Streamlit 앱 (app.py)        화면이 보낸 요청을 handle_request 로 처리한다
  · 화면 서버 (server.py)        주소마다 read_menu / match_names 를 부른다

결과와 오류의 모양이 두 길에서 같아서, 화면 코드는 어디에 붙어 있는지 몰라도 된다.
오류는 화면이 사용자의 언어로 안내할 수 있도록 종류(code)로 알린다.
"""
from __future__ import annotations

import base64
import binascii
import logging
import re
from typing import Any, Callable

from .handoff import dish_payload, entry_payload
from .image import ImageError
from .pipeline import UNCLEAR_WARNING_RATIO, MenuVision
from .normalize import normalize_key
from .photos import PhotoIndex, attach_photos
from .reader import ReaderError

logger = logging.getLogger("menuvision.service")

MAX_NAMES = 100  # 한 번에 다시 찾을 수 있는 이름 수
MAX_NAME_LENGTH = 60
MAX_QUESTION_LENGTH = 500
MAX_BROWSE = 120  # 한 번에 보내는 요리 수 (가장 큰 분류가 78개)
MAX_POPULAR = 250  # 추천에 쓰는 '메뉴판에도 나오는 요리'의 최대 수 (지금 자료에서는 198개)
MAX_CATEGORIES = 40
SOURCE_COUNT = 3  # 자료 종류 수 (800선, AI Hub, 레시피)
KINDS = ("read", "match", "catalog", "chat")
PHOTOS = PhotoIndex()  # web/photos 의 요리 사진 (없으면 화면이 그릇 그림을 보여 준다)

ChatFunction = Callable[[dict[str, Any]], "str | dict[str, Any]"]
"""질문을 받아 답 글을 돌려주는 함수. 받는 값은 docs/web.md 5장의 /api/chat 요청과 같다."""


def health(vision: MenuVision | None, error: str = "", chat: bool = False) -> dict[str, Any]:
    """화면이 '연결 모드'인지 '데모 모드'인지 정하는 데 쓰는 상태."""
    if vision is None:
        return {"ok": False, "message": error, "chat": False}
    return {
        "ok": True,
        "engine": vision.reader.name,
        "model": vision.reader.model,
        "names": len(vision.catalog),
        "max_image_side": vision.settings.max_image_side,
        "chat": chat,
        "photos": len(PHOTOS),  # 사진이 있는 요리 수
        "dishes": len(_searchable(vision)),  # 화면의 "AI 에게 묻기"가 찾아볼 수 있는 요리 수
    }


def _entries_with_photos(entries: list[Any]) -> list[dict[str, Any]]:
    """메뉴 줄을 화면용으로 바꾸고, 후보 요리마다 사진(있으면)을 붙인다."""
    payloads = [entry_payload(entry) for entry in entries]
    for payload in payloads:
        for part in payload["parts"]:
            for candidate in part["candidates"]:
                attach_photos(candidate, PHOTOS)
    return payloads


def read_menu(vision: MenuVision, data: bytes) -> dict[str, Any]:
    """메뉴판 사진 → 메뉴 줄과 자료에서 찾은 요리. 사진 문제는 ImageError, 읽기 실패는 ReaderError."""
    result = vision.read(data)
    warnings = []  # 화면이 번역해 보여 줄 수 있게 문장이 아니라 종류로 보낸다
    if not result.entries:
        warnings.append("no_menu")
    elif sum(entry.unclear for entry in result.entries) / len(result.entries) >= UNCLEAR_WARNING_RATIO:
        warnings.append("unclear")
    if len(vision.catalog.files) < SOURCE_COUNT:
        warnings.append("partial_data")
    return {
        "engine": result.engine,
        "model": result.model,
        "elapsed_sec": result.elapsed_sec,
        "counts": result.counts(),
        "warnings": warnings,
        "entries": _entries_with_photos(result.entries),
    }


def match_names(vision: MenuVision, names: list[Any]) -> dict[str, Any]:
    """이름 목록 → 자료에서 다시 찾기 (사용자가 화면에서 이름을 고쳤을 때)."""
    cleaned = [name.strip()[:MAX_NAME_LENGTH] for name in names if isinstance(name, str) and name.strip()]
    return {"entries": _entries_with_photos(vision.match_names(cleaned))}


def browse_dishes(vision: MenuVision, categories: Any = None, query: Any = "", popular: Any = False) -> dict[str, Any]:
    """저장된 요리를 분류별로(또는 이름으로 찾아) 보여 준다. 사진 없이 요리를 골라 주문할 때 쓴다.

    이름과 설명이 5개 언어로 정리된 800선의 요리만 보여 준다. (메뉴판에서 모은 이름에는 "F세트" 같은 것이 섞여 있다)
    분류 목록은 언제나 함께 돌려주고, 요리는 분류나 찾는 말을 줬을 때만 돌려준다.
    popular 를 주면 실제 메뉴판 자료(AI Hub)에도 나오는 요리를 많이 나온 순서로 돌려준다. 화면의 "기호에 맞는 음식 추천"이
    이 목록 안에서 고른다: 메뉴판에 자주 나오는 요리이고, 재료·알레르기 기록이 있어 조건을 따져 볼 수 있다.
    """
    entries = sorted((e for e in vision.catalog.entries.values() if e.menu800), key=lambda e: e.menu800.get("no", ""))
    counts: dict[str, int] = {}
    for entry in entries:
        counts[entry.menu800["category"]] = counts.get(entry.menu800["category"], 0) + 1

    limit = MAX_BROWSE
    wanted = {c for c in categories if isinstance(c, str)} if isinstance(categories, list) else set()
    text = query.strip()[:MAX_NAME_LENGTH] if isinstance(query, str) else ""
    if text:
        key, plain = normalize_key(text), "".join(ch for ch in text.lower() if ch.isalnum())

        def found(entry: Any) -> bool:
            if key and key in entry.key:
                return True
            others = [entry.menu800.get("roman", ""), *(entry.menu800.get("name") or {}).values()]
            return bool(plain) and any(plain in "".join(ch for ch in other.lower() if ch.isalnum()) for other in others)

        selected = [entry for entry in entries if found(entry)]
    elif wanted:
        selected = [entry for entry in entries if entry.menu800["category"] in wanted]
    elif popular is True:
        seen = [entry for entry in entries if (entry.aihub or {}).get("observations")]
        selected = sorted(seen, key=lambda e: -e.aihub["observations"])  # 같은 횟수면 800선의 순서
        limit = MAX_POPULAR
    else:
        selected = []
    return {
        "categories": [{"name": name, "count": count} for name, count in counts.items()],
        "dishes": [attach_photos(dish_payload(entry.to_dict()), PHOTOS) for entry in selected[:limit]],
        "total": len(selected),
    }


# ── 글에서 요리 찾기 ("AI 에게 묻기"가 수집한 전체 자료에서 찾을 때) ──────────
MAX_MENTION = 8  # 한 번에 돌려주는 요리 수
MAX_MESSAGE = 300
_ADDON_NAME = re.compile(r"추가|세트|사리|인분|포장|곱빼기|[+,(/]|\d")  # 메뉴판 자료에 섞여 있는 덧붙임·묶음 이름 ("치즈추가", "A세트")
_PARTICLES = ("으로는", "에서는", "이라는", "으로", "에서", "에게", "한테", "이랑", "하고", "이나", "이란", "은", "는", "이", "가", "을", "를", "에", "의", "도", "로", "와", "과", "랑", "요", "만")
_ENDINGS = re.compile(r"(해줘|해주세요|주세요|인가요|일까요|나요|가요|까요|어요|아요|에요|예요|습니다|입니다|할까|있어|없어|싶어|싶다|줘|죠|해|야)$")  # 말끝: 요리 이름이 아니다
_STOP_KO = frozenset(
    "음식 요리 메뉴 한식 한국 추천 무엇 무슨 어떤 어떻게 어디 언제 설명 소개 알려 대해 관련 종류 가격 얼마 사람 정도 그리고 또는 같은 이거 그거 저거 입맛 맞는 재료 "
    "들어간 들어가 들어가는 들어있는 넣은 만든 먹고 먹는 먹을 있는 없는 좋은 맛있는 유명한 대표 대표적인 인기 제일 가장 조금 많이 매운 안매운 맵지 않은 검색 찾아 뭐가 뭔지 식당 주문 "
    "안에서 이내 이하 예산 명이 명이서 두명 혼자 같이".split()
)
_STOP_EN = frozenset(
    "what which about tell show give find search dish dishes food foods korean korea menu please recommend something anything with without have does contain contains "
    "made from like want need some that this there good best popular famous spicy mild kind type know more than into your mine very much many restaurant order".split()
)
_CONTAINING = re.compile(r"들어간|들어가는|들어 ?있는|넣은|로 만든|\bwith\b|\bcontaining\b|入り|入った")  # "○○ 들어간 음식": 이름이 아니라 재료로 찾는 말
_GENERIC_EN = frozenset("rice soup noodles noodle kimchi porridge dumplings dumpling pancake pancakes stew salad tofu chicken beef pork fish bread cake".split())


def _searchable(vision: MenuVision) -> list[Any]:
    """찾아볼 수 있는 요리: 800선의 요리와, 메뉴판 자료(AI Hub)에 나온 요리. 레시피에만 있는 이름은 보여 줄 정보가 없어 뺀다."""
    return [e for e in vision.catalog.entries.values() if e.menu800 or (e.aihub and not _ADDON_NAME.search(e.name_ko))]


def _plain(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def _other_names(entry: Any) -> dict[str, str]:
    names = dict((entry.aihub or {}).get("name") or {})
    names.update((entry.menu800 or {}).get("name") or {})
    names.pop("ko", None)
    return {lang: _plain(name) for lang, name in names.items() if name}


def find_dishes(vision: MenuVision, text: Any) -> dict[str, Any]:
    """자유롭게 쓴 글("가리비", "김치찌개는 어떤 음식인가요?", "what is bibimbap")에서 수집한 자료의 요리를 찾는다.

    1. 글 안에 요리 이름이 그대로 있으면 그 요리 (named=True). 두 글자 이름은 낱말로 떨어져 있을 때만 인정한다.
    2. 없으면 글의 낱말이 이름·재료 기록·설명에 들어 있는 요리 (찾기). 이름에 있는 것, 800선의 요리, 메뉴판에 자주 나온 요리가 먼저다.
    """
    text = text.strip()[:MAX_MESSAGE] if isinstance(text, str) else ""
    empty = {"dishes": [], "total": 0, "named": False, "exact": False, "terms": []}
    if not text:
        return empty
    canon, entries = vision.catalog.rules.canon, _searchable(vision)
    message, plain = canon(text), _plain(text)

    stems = []  # 글의 한국어 낱말에서 조사를 뗀 것
    for token in re.findall(r"[가-힣]+", text):
        for particle in _PARTICLES:
            if token.endswith(particle) and len(token) - len(particle) >= 2:
                token = token[: -len(particle)]
                break
        stems.append(token)
    stem_keys = {canon(stem) for stem in stems}

    # 1. 글 안에 이름이 있는 요리. 설명이 있는 요리(800선)가 하나라도 있을 때만 '그 요리를 물었다'고 본다
    by_korean: dict[str, Any] = {}
    by_other: list[tuple[int, Any]] = []
    for entry in entries if not _CONTAINING.search(text.lower()) else ():
        key = entry.key
        if len(key) >= 3 and key in message or len(key) == 2 and key in stem_keys:
            by_korean[key] = entry
            continue
        lengths = [len(name) for lang, name in _other_names(entry).items() if name in plain and (len(name) >= 5 and name not in _GENERIC_EN if lang == "en" else len(name) >= 2)]
        if lengths:
            by_other.append((max(lengths), entry))
    kept = [(len(key), entry) for key, entry in by_korean.items() if not any(key != other and key in other for other in by_korean)]  # '김치찌개'가 있으면 그 안의 '김치'는 뺀다
    kept += by_other
    kept.sort(key=lambda item: (0 if item[1].menu800 else 1, -item[0], -(item[1].aihub or {}).get("observations", 0)))  # 설명이 있는 요리, 긴 이름이 먼저
    if kept and kept[0][1].menu800:
        found = [entry for _, entry in kept]
        return {"dishes": [attach_photos(dish_payload(e.to_dict()), PHOTOS) for e in found[:MAX_MENTION]], "total": len(found), "named": True, "exact": True, "terms": [e.name_ko for e in found[:MAX_MENTION]]}

    # 2. 낱말로 찾기
    korean = [stem for stem in dict.fromkeys(stems) if len(stem) >= 2 and stem not in _STOP_KO and not _ENDINGS.search(stem)]
    english = [word for word in dict.fromkeys(re.findall(r"[a-z]{4,}", text.lower())) if word not in _STOP_EN]
    foreign = [plain] if 2 <= len(plain) <= 12 and not re.search(r"[가-힣a-z0-9]", plain) else []  # 일본어·중국어는 띄어 쓰지 않으므로 짧은 글 전체를 낱말로 본다
    scores: dict[str, list] = {}
    used: list[str] = []

    def add(entry: Any, points: int, term: str) -> None:
        scores.setdefault(entry.key, [0, entry])[0] += points
        if term not in used:
            used.append(term)

    for entry in entries:
        aihub, menu800 = entry.aihub or {}, entry.menu800 or {}
        ingredients = [canon(name) for name in (aihub.get("ingredients") or {})]
        description = (menu800.get("desc") or {}).get("ko", "")
        others = _other_names(entry)
        for term in korean:
            key = canon(term)
            if key in entry.key:
                add(entry, 8 if key == entry.key else 3, term)  # 이름이 그 낱말 그대로인 요리가 맨 앞
            elif any(key in ingredient for ingredient in ingredients):
                add(entry, 2, term)
            elif len(term) >= 3 and term in description:
                add(entry, 1, term)
        for term in english:
            if term in others.get("en", ""):
                add(entry, 8 if term == others["en"] else 3, term)
        for term in foreign:
            if any(term in name for lang, name in others.items() if lang != "en"):
                add(entry, 8 if term in others.values() else 3, term)
    ranked = sorted(scores.values(), key=lambda item: (-item[0], 0 if item[1].menu800 else 1, -(item[1].aihub or {}).get("observations", 0), item[1].name_ko))
    exact = bool(ranked) and ranked[0][0] >= 8  # 낱말이 어떤 요리의 이름 그대로인가 ("라면": 설명은 없지만 메뉴판 자료에 있는 이름)
    return {"dishes": [attach_photos(dish_payload(e.to_dict()), PHOTOS) for _, e in ranked[:MAX_MENTION]], "total": len(ranked), "named": False, "exact": exact, "terms": used}


def decode_image(data_url: Any, max_mb: float) -> bytes:
    """화면이 글자로 바꿔 보낸 사진("data:image/jpeg;base64,…")을 원래 바이트로 되돌린다."""
    if not isinstance(data_url, str) or not data_url.startswith("data:image/") or ";base64," not in data_url[:64]:
        raise ImageError("사진을 받지 못했습니다. 사진을 다시 골라 주세요.")
    encoded = data_url.split(";base64,", 1)[1]
    if len(encoded) > max_mb * 1_000_000 * 4 / 3 + 4:  # 풀기 전에 크기부터 본다
        raise ImageError(f"사진 파일이 너무 큽니다 ({max_mb:g}MB 까지).")
    try:
        return base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise ImageError("사진이 깨져서 도착했습니다. 다시 시도해 주세요.") from None


CHAT_SOURCE_FIELDS = ("menu_name", "source_type", "source_url", "file_name", "chunk_id")
MAX_CHAT_SOURCES = 20


def chat_data(answer: Any) -> dict[str, Any] | None:
    """질문 함수가 돌려준 값을 화면에 보낼 모양으로 바꾼다. 답이 없으면 None.

    질문 함수는 답 글만 돌려줘도 되고, 근거를 함께 돌려줘도 된다.
        "답 글"   또는   {"text": "답 글", "sources": [{"menu_name": "된장찌개", "source_type": "menu800", …}, …]}
    근거는 화면이 답 아래의 '출처' 칸에 요리 이름과 자료 이름으로 보여 준다. 답 글에 파일 이름이나 오류 이름을 섞어 넣지 않아도 된다.
    """
    text = answer.get("text") if isinstance(answer, dict) else answer
    if not isinstance(text, str) or not text.strip():
        return None
    data: dict[str, Any] = {"text": text}
    sources = answer.get("sources") if isinstance(answer, dict) else None
    if isinstance(sources, list):
        kept = []
        for source in sources[:MAX_CHAT_SOURCES]:
            if isinstance(source, dict) and source.get("menu_name"):
                kept.append({key: str(source[key])[:300] for key in CHAT_SOURCE_FIELDS if source.get(key)})
        if kept:
            data["sources"] = kept
    return data


def _failure(request_id: Any, kind: Any, code: str, message: str) -> dict[str, Any]:
    return {"id": request_id, "kind": kind, "ok": False, "error": {"code": code, "message": message}}


def handle_request(
    vision: MenuVision | None,
    request: Any,
    *,
    chat: ChatFunction | None = None,
    error: str = "",
) -> dict[str, Any]:
    """화면이 보낸 요청 하나를 처리한다. 어떤 경우에도 예외를 내지 않고 결과나 오류 종류를 돌려준다.

    요청  {"id": "…", "kind": "read" | "match" | "catalog" | "chat", "payload": {…}}
    결과  {"id": "…", "kind": "…", "ok": True,  "data": {…}}
          {"id": "…", "kind": "…", "ok": False, "error": {"code": "…", "message": "…"}}
    """
    if not isinstance(request, dict):
        return _failure(None, None, "unknown", "요청의 모양이 잘못되었습니다.")
    request_id, kind = request.get("id"), request.get("kind")
    payload = request.get("payload") if isinstance(request.get("payload"), dict) else {}
    if kind not in KINDS:
        return _failure(request_id, kind, "unknown", "알 수 없는 요청입니다.")

    try:
        if kind == "chat":
            if chat is None:
                return _failure(request_id, kind, "chat_unavailable", "질문에 답하는 기능이 아직 연결되지 않았습니다.")
            question = {**payload, "message": str(payload.get("message") or "")[:MAX_QUESTION_LENGTH]}
            data = chat_data(chat(question))
            if data is None:
                return _failure(request_id, kind, "chat", "답을 만들지 못했습니다.")
            return {"id": request_id, "kind": kind, "ok": True, "data": data}

        if vision is None:
            return _failure(request_id, kind, "config", error or "설정이 끝나지 않았습니다.")
        if kind == "read":
            data = read_menu(vision, decode_image(payload.get("image"), vision.settings.max_image_mb))
        elif kind == "catalog":
            categories = payload.get("categories")
            if isinstance(categories, list) and len(categories) > MAX_CATEGORIES:
                return _failure(request_id, kind, "unknown", f"분류는 한 번에 {MAX_CATEGORIES}개까지 고를 수 있습니다.")
            mention = payload.get("mention")
            data = find_dishes(vision, mention) if isinstance(mention, str) and mention.strip() else browse_dishes(vision, categories, payload.get("query"), payload.get("popular"))
        else:
            names = payload.get("names")
            if not isinstance(names, list) or len(names) > MAX_NAMES:
                return _failure(request_id, kind, "unknown", f"이름은 목록으로, 한 번에 {MAX_NAMES}개까지 보낼 수 있습니다.")
            data = match_names(vision, names)
        return {"id": request_id, "kind": kind, "ok": True, "data": data}
    except ImageError as exc:
        return _failure(request_id, kind, "image", str(exc))
    except ReaderError as exc:
        return _failure(request_id, kind, "reader", str(exc))
    except Exception:  # 예외 글에는 주소나 키가 들어 있을 수 있어 기록에만 남긴다
        logger.exception("요청 처리 중 예상하지 못한 오류 (kind=%s)", kind)
        return _failure(request_id, kind, "chat" if kind == "chat" else "unknown", "처리하는 중 문제가 생겼습니다.")
