"""Vision 파이프라인: 사진 → 메뉴 줄 읽기 → 자료와 잇기.

다른 역할에서 쓰는 방법은 한 가지다.

    from menuvision import MenuVision
    vision = MenuVision.from_settings()      # 한 번만 만든다 (자료 색인과 엔진 준비)
    result = vision.read("menu.jpg")         # 경로·바이트·업로드 파일 객체 모두 가능
    result.to_dict()                         # JSON 으로 넘길 때
"""
from __future__ import annotations

import logging
import time
from typing import Any

from .catalog import SOURCES, Catalog
from .image import load_image
from .matcher import Matcher
from .normalize import normalize_key
from .reader import MenuReader, get_reader
from .schema import MenuEntry, MenuReadResult, ReadItem
from .settings import Settings, get_settings

logger = logging.getLogger(__name__)

UNCLEAR_WARNING_RATIO = 1 / 3


def _dedupe(items: list[ReadItem]) -> list[ReadItem]:
    """같은 이름·가격이 두 번 읽힌 줄은 한 번만 남긴다 (사진 두 쪽에 같은 메뉴가 있는 경우 등)."""
    seen: set[tuple[str, str]] = set()
    unique = []
    for item in items:
        key = (normalize_key(item.text), normalize_key(item.price_text))
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


class MenuVision:
    def __init__(self, reader: MenuReader, catalog: Catalog, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.reader = reader
        self.catalog = catalog
        self.matcher = Matcher(catalog, self.settings.typo_threshold, self.settings.max_candidates)

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> "MenuVision":
        """.env 설정대로 엔진과 자료 색인을 만든다. 설정 문제는 ConfigError 로 알린다."""
        settings = settings or get_settings()
        catalog = Catalog.load(settings.data_dir)
        return cls(get_reader(settings), catalog, settings)

    def _catalog_warnings(self) -> list[str]:
        missing = [spec["label"] for source, spec in SOURCES.items() if source not in self.catalog.files]
        return [f"자료가 없어 일부 정보가 빠집니다: {', '.join(missing)}"] if missing else []

    def read(self, source: Any) -> MenuReadResult:
        """사진 한 장을 읽는다. 사진 문제는 ImageError, 읽기 실패는 ReaderError 로 알린다."""
        started = time.perf_counter()
        image = load_image(source, self.settings)
        output = self.reader.read(image)
        entries = self.matcher.match_items(_dedupe(output.items))

        warnings = self._catalog_warnings()
        if not entries:
            warnings.append(
                "사진에서 메뉴를 찾지 못했습니다. 메뉴판이 화면에 크게 들어오도록, 빛 반사 없이 정면에서 다시 찍어 주세요."
            )
        else:
            unclear = sum(entry.unclear for entry in entries)
            if unclear / len(entries) >= UNCLEAR_WARNING_RATIO:
                warnings.append(
                    f"{len(entries)}줄 중 {unclear}줄이 잘 보이지 않습니다. 더 가까이서 다시 찍으면 정확해집니다."
                )
        return MenuReadResult(
            entries=entries,
            engine=self.reader.name,
            model=self.reader.model,
            elapsed_sec=round(time.perf_counter() - started, 2),
            image=image.info(),
            warnings=warnings,
        )

    def match_names(self, names: list[str]) -> list[MenuEntry]:
        """사진 없이 이름만 자료와 이어 본다 (사용자가 인식 결과를 고쳤을 때, 테스트할 때)."""
        return self.matcher.match_items([ReadItem(text=name) for name in names])
