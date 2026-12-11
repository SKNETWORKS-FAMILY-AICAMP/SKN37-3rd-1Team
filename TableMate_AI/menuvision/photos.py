"""요리 사진 색인 — `web/photos/` 에 있는 사진을 요리 이름으로 찾아 준다.

사진은 두 가지 길로 들어온다.
  1. 자동 수집: `python tools/fetch_dish_photos.py` 가 내려받아 `web/photos/*.jpg` 와 `index.json`(출처 기록)을 만든다.
  2. 직접 넣기: `web/photos/my/김치찌개.jpg` 처럼 파일 이름을 요리 이름으로 넣는다. 같은 요리에 둘 다 있으면 직접 넣은 것을 쓴다.

화면은 사진을 `photos/…` 주소로 불러온다. Streamlit 은 `web/` 폴더를 통째로 내주고, 화면 서버는 `/photos/…` 로 내준다.
사진마다 출처(어디에서, 누가, 어떤 조건으로)를 함께 넘겨 화면이 사진 아래에 적는다.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .normalize import normalize_key
from .settings import ROOT

logger = logging.getLogger(__name__)

PHOTO_DIR = ROOT / "web" / "photos"
INDEX_NAME = "index.json"
MY_FOLDER = "my"  # 직접 넣는 사진
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")
SOURCES = ("mine", "recipe", "kto", "wikimedia")  # 화면이 이름을 번역해 보여 주는 출처 종류
TEXT_LIMIT = 120  # 출처 글(저작자, 라이선스)의 최대 길이


def photo_key(name_ko: object) -> str:
    """사진을 찾는 키. 띄어쓰기·기호 차이를 없앤 요리 이름."""
    return normalize_key(name_ko)


def _text(value: object) -> str:
    return " ".join(str(value).split())[:TEXT_LIMIT] if isinstance(value, (str, int, float)) else ""


def _link(value: object) -> str:
    """출처 주소. http(s) 로 시작하는 것만 넘긴다 (화면에서 링크가 되므로 다른 형식은 버린다)."""
    text = value.strip() if isinstance(value, str) else ""
    return text if text.startswith(("https://", "http://")) and len(text) <= 500 and " " not in text else ""


class PhotoIndex:
    """폴더의 사진 목록. 파일이 바뀌면(새로 수집, 직접 추가) 다음 조회 때 다시 읽는다."""

    def __init__(self, folder: Path | str = PHOTO_DIR):
        self.folder = Path(folder)
        self._stamp: tuple | None = None
        self._photos: dict[str, dict[str, Any]] = {}

    # ── 읽기 ──
    def _current_stamp(self) -> tuple:
        def mtime(path: Path) -> float:
            try:
                return path.stat().st_mtime
            except OSError:
                return 0.0

        return (mtime(self.folder / INDEX_NAME), mtime(self.folder / MY_FOLDER))

    def _load(self) -> None:
        photos: dict[str, dict[str, Any]] = {}
        index = self.folder / INDEX_NAME
        if index.is_file():
            try:
                raw = json.loads(index.read_text(encoding="utf-8")).get("photos", {})
            except (OSError, ValueError, AttributeError) as exc:
                logger.warning("사진 색인을 읽지 못했습니다 (%s): %s", index.name, type(exc).__name__)
                raw = {}
            for key, item in raw.items() if isinstance(raw, dict) else ():
                if not isinstance(item, dict) or not isinstance(item.get("file"), str):
                    continue
                name = Path(item["file"]).name  # 폴더 밖을 가리키는 값은 파일 이름만 남긴다
                if Path(name).suffix.lower() not in IMAGE_SUFFIXES or not (self.folder / name).is_file():
                    continue
                source = item.get("source") if item.get("source") in SOURCES else "wikimedia"
                photos[str(key)] = {
                    "url": "photos/" + quote(name),
                    "source": source,
                    "author": _text(item.get("author")),
                    "license": _text(item.get("license")),
                    "page": _link(item.get("page")),
                }
        mine = self.folder / MY_FOLDER
        if mine.is_dir():
            for path in sorted(mine.iterdir()):
                key = photo_key(path.stem)
                if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES and key:
                    photos[key] = {"url": f"photos/{MY_FOLDER}/" + quote(path.name), "source": "mine", "author": "", "license": "", "page": ""}
        self._photos = photos

    def _fresh(self) -> dict[str, dict[str, Any]]:
        stamp = self._current_stamp()
        if stamp != self._stamp:
            self._load()
            self._stamp = stamp
        return self._photos

    # ── 쓰기 ──
    def lookup(self, name_ko: object) -> dict[str, Any] | None:
        """요리 이름 → 사진 정보(없으면 None). {"url", "source", "author", "license", "page"}"""
        found = self._fresh().get(photo_key(name_ko))
        return dict(found) if found else None

    def __len__(self) -> int:
        return len(self._fresh())

    def path_for(self, relative: str) -> Path | None:
        """`photos/` 아래의 주소 → 실제 파일. 폴더 밖이거나 그림이 아니면 None (화면 서버가 파일을 내줄 때 쓴다)."""
        try:
            target = (self.folder / relative).resolve()
            target.relative_to(self.folder.resolve())
        except (ValueError, OSError):
            return None
        return target if target.is_file() and target.suffix.lower() in IMAGE_SUFFIXES else None


def attach_photos(dish: dict[str, Any], photos: PhotoIndex | None) -> dict[str, Any]:
    """요리 하나의 화면용 정보에 사진을 붙인다 (있을 때만)."""
    photo = photos.lookup(dish.get("name_ko")) if photos is not None else None
    if photo:
        dish["photo"] = photo
    return dish
