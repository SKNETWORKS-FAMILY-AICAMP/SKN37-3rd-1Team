"""설정 — 모든 값은 .env(환경 변수)에서 읽는다. API 키는 코드에 적지 않는다."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

ENGINES = ("llm", "easyocr")
DEFAULT_VISION_MODEL = "openai:gpt-6-luna"  # 이미지 입력을 받는 모델이어야 한다
PROVIDER_KEY_ENV = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "google_genai": "GOOGLE_API_KEY",
}


class ConfigError(RuntimeError):
    """설정이 잘못됐거나 빠졌을 때. 메시지는 사용자에게 그대로 보여 줘도 되는 문장으로 쓴다."""


@dataclass(frozen=True)
class Settings:
    engine: str  # llm | easyocr
    vision_model: str  # provider:model
    data_dir: Path  # 전처리된 CSV 가 있는 폴더
    max_image_side: int  # 긴 변이 이보다 크면 줄여서 보낸다 (px)
    max_image_mb: float  # 이보다 큰 파일은 받지 않는다
    typo_threshold: float  # 자모 유사도가 이 값 이상이면 '오타 후보'로 본다
    max_candidates: int  # 메뉴 하나에 보여 줄 후보 수
    request_timeout: float


def _number(name: str, default: str, cast, low, high):
    raw = os.getenv(name) or default
    try:
        value = cast(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} 값이 숫자가 아닙니다: {raw!r}") from exc
    if not low <= value <= high:
        raise ConfigError(f"{name} 값은 {low} 이상 {high} 이하여야 합니다: {raw!r}")
    return value


def get_settings() -> Settings:
    engine = (os.getenv("VISION_ENGINE") or "llm").strip().lower()
    if engine not in ENGINES:
        raise ConfigError(f"VISION_ENGINE 은 {', '.join(ENGINES)} 중 하나여야 합니다: {engine!r}")
    from src.config.paths import resolve_data_dir
    return Settings(
        engine=engine,
        vision_model=(os.getenv("VISION_MODEL") or DEFAULT_VISION_MODEL).strip(),
        data_dir=resolve_data_dir(),
        max_image_side=_number("VISION_MAX_IMAGE_SIDE", "1600", int, 256, 4096),
        max_image_mb=_number("VISION_MAX_IMAGE_MB", "15", float, 0.1, 50),
        typo_threshold=_number("VISION_TYPO_THRESHOLD", "0.85", float, 0.5, 1.0),
        max_candidates=_number("VISION_MAX_CANDIDATES", "3", int, 1, 10),
        request_timeout=_number("VISION_REQUEST_TIMEOUT", "60", float, 1, 600),
    )


def require_api_key(model: str) -> None:
    """모델 제공자에 맞는 API 키가 환경 변수에 있는지 확인한다."""
    provider = model.split(":", 1)[0] if ":" in model else "openai"
    env_name = PROVIDER_KEY_ENV.get(provider)
    if env_name and not os.getenv(env_name):
        raise ConfigError(
            f"{env_name} 가 설정되지 않았습니다. .env.example 을 .env 로 복사한 뒤 키를 입력해 주세요."
        )
