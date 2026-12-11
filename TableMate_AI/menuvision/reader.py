"""메뉴판 읽기 엔진.

엔진은 '사진 → 메뉴 줄(이름·가격) 목록'까지만 한다. 자료와 잇는 일은 matcher 가 한다.
그래서 엔진을 바꿔도(이미지 입력 LLM ↔ OCR 라이브러리) 뒤 단계는 그대로다.

  - LLMMenuReader     : 이미지 입력을 받는 LLM 에 사진을 보내 JSON 으로 받는다 (기본)
  - EasyOCRMenuReader : PC 에서 돌아가는 OCR. API 비용이 없고 사진이 밖으로 나가지 않는다 (선택 설치)
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from .image import PreparedImage
from .layout import boxes_to_items
from .normalize import nfc
from .prompts import RETRY_PROMPT, SYSTEM_PROMPT, USER_PROMPT
from .schema import ReadItem
from .settings import ConfigError, Settings, require_api_key

logger = logging.getLogger(__name__)

MAX_ITEMS = 300  # 한 장에서 이보다 많이 나오면 잘못 읽은 것으로 보고 자른다
MAX_NAME_CHARS = 60  # 이보다 긴 '이름'은 메뉴가 아니라 안내문일 가능성이 높다


class ReaderError(RuntimeError):
    """사진을 읽는 단계의 오류. 메시지는 사용자에게 그대로 보여 줘도 되는 문장으로 쓴다."""


@dataclass
class ReadOutput:
    items: list[ReadItem] = field(default_factory=list)
    is_menu: bool = True


class MenuReader(Protocol):
    name: str
    model: str

    def read(self, image: PreparedImage) -> ReadOutput: ...


# ── LLM 응답 해석 ────────────────────────────────────────────
def content_text(response: Any) -> str:
    """LLM 응답에서 글자만 꺼낸다. (모델에 따라 content 가 문자열이거나 블록 목록이다)"""
    content = getattr(response, "content", response)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        texts = []
        for block in content:
            if isinstance(block, str):
                texts.append(block)
            elif isinstance(block, dict) and block.get("type") in ("text", "output_text"):
                texts.append(str(block.get("text", "")))
        return "".join(texts)
    return str(content or "")


def _as_text(value: Any) -> str:
    if value is None or isinstance(value, (dict, list)):
        return ""
    return nfc(value)


def parse_reader_json(text: str) -> ReadOutput:
    """LLM 이 돌려준 JSON 을 ReadOutput 으로 바꾼다. 형식이 맞지 않으면 ValueError."""
    raw = (text or "").strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE).strip()  # 코드 블록 표시 제거
    start, end = raw.find("{"), raw.rfind("}")
    list_start, list_end = raw.find("["), raw.rfind("]")
    if start != -1 and end > start and (list_start == -1 or start < list_start):
        data = json.loads(raw[start : end + 1], strict=False)
    elif list_start != -1 and list_end > list_start:
        data = {"items": json.loads(raw[list_start : list_end + 1], strict=False)}
    else:
        raise ValueError("JSON 을 찾지 못했습니다")
    if not isinstance(data, dict):
        raise ValueError("JSON 객체가 아닙니다")

    raw_items = data.get("items")
    if raw_items is None:
        raw_items = []
    if not isinstance(raw_items, list):
        raise ValueError("items 가 목록이 아닙니다")

    items: list[ReadItem] = []
    for entry in raw_items[:MAX_ITEMS]:
        if isinstance(entry, str):
            entry = {"name": entry}
        if not isinstance(entry, dict):
            continue
        name = _as_text(entry.get("name") or entry.get("menu") or entry.get("text"))
        if not name or len(name) > MAX_NAME_CHARS:
            continue
        items.append(
            ReadItem(
                text=name,
                price_text=_as_text(entry.get("price")),
                section=_as_text(entry.get("section")),
                note=_as_text(entry.get("note")),
                unclear=entry.get("unclear") is True or str(entry.get("unclear")).lower() == "true",
            )
        )
    is_menu = data.get("is_menu")
    return ReadOutput(items=items, is_menu=bool(items) if is_menu is None else bool(is_menu) and bool(items))


# ── 엔진 1: 이미지 입력 LLM ──────────────────────────────────
class LLMMenuReader:
    name = "llm"

    def __init__(self, llm: Any, model: str = "") -> None:
        self.llm = llm
        self.model = model

    def build_messages(self, image: PreparedImage) -> list[Any]:
        return [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(
                content=[
                    {"type": "text", "text": USER_PROMPT},
                    {"type": "image_url", "image_url": {"url": image.to_data_url()}},
                ]
            ),
        ]

    def _invoke(self, messages: list[Any]) -> str:
        try:
            return content_text(self.llm.invoke(messages))
        except Exception as exc:
            # 예외 원문에는 요청 내용이 섞일 수 있어 종류만 남긴다
            logger.error("메뉴판 읽기 모델 호출 실패: %s", type(exc).__name__)
            raise ReaderError(
                "메뉴판을 읽는 모델을 부르지 못했습니다. API 키와 모델 이름(VISION_MODEL), 네트워크를 확인해 주세요."
            ) from exc

    def read(self, image: PreparedImage) -> ReadOutput:
        messages = self.build_messages(image)
        text = self._invoke(messages)
        try:
            return parse_reader_json(text)
        except ValueError:
            logger.warning("모델 응답이 JSON 이 아니어서 한 번 더 요청합니다")
        retry = messages + [AIMessage(content=text[:2000]), HumanMessage(content=RETRY_PROMPT)]
        try:
            return parse_reader_json(self._invoke(retry))
        except ValueError as exc:
            raise ReaderError("모델의 응답을 해석하지 못했습니다. 잠시 후 다시 시도해 주세요.") from exc


# ── 엔진 2: EasyOCR ──────────────────────────────────────────
class EasyOCRMenuReader:
    name = "easyocr"

    def __init__(self, langs: tuple[str, ...] = ("ko", "en"), reader: Any = None) -> None:
        self.langs = langs
        self.model = "easyocr:" + "+".join(langs)
        self._reader = reader  # 테스트에서 가짜를 끼울 수 있게 한다

    def _ensure_reader(self) -> Any:
        if self._reader is None:
            try:
                import easyocr
            except ImportError as exc:
                raise ConfigError(
                    "VISION_ENGINE=easyocr 를 쓰려면 `pip install easyocr` 로 먼저 설치해 주세요."
                ) from exc
            try:
                self._reader = easyocr.Reader(list(self.langs))  # 처음 한 번 모델을 내려받는다
            except Exception as exc:
                raise ReaderError(
                    f"OCR 모델을 준비하지 못했습니다 ({type(exc).__name__}). 처음 실행할 때는 인터넷 연결이 필요합니다."
                ) from exc
        return self._reader

    def read(self, image: PreparedImage) -> ReadOutput:
        reader = self._ensure_reader()
        try:
            import numpy as np

            raw = reader.readtext(np.asarray(image.image))
        except Exception as exc:
            logger.error("OCR 실패: %s", type(exc).__name__)
            raise ReaderError(f"사진에서 글자를 읽지 못했습니다 ({type(exc).__name__}).") from exc
        items = boxes_to_items(raw)
        return ReadOutput(items=items, is_menu=bool(items))


def get_reader(settings: Settings) -> MenuReader:
    """설정(VISION_ENGINE)에 맞는 엔진을 만든다."""
    if settings.engine == "easyocr":
        return EasyOCRMenuReader()

    require_api_key(settings.vision_model)
    from langchain.chat_models import init_chat_model

    try:
        llm = init_chat_model(settings.vision_model, timeout=settings.request_timeout, max_retries=2)
    except (ValueError, ImportError) as exc:
        raise ConfigError(
            f"VISION_MODEL 을(를) 만들 수 없습니다: {settings.vision_model!r}. "
            "'openai:모델이름' 형식인지, 해당 제공자의 패키지가 설치됐는지 확인해 주세요."
        ) from exc
    return LLMMenuReader(llm, settings.vision_model)
