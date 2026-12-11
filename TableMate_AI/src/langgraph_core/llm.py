"""LLM 생성 모듈: 모델명·키는 .env 에서만 읽는다 (OPENAI_API_KEY, LLM_MODEL, 기본 gpt-6-luna).

키가 없으면 None 을 돌려주고, 그래프는 'LLM 미연결' 모드(데이터 원문 표시)로 동작한다.
"""
from __future__ import annotations

import os

DEFAULT_MODEL = "gpt-6-luna"


def _load_env() -> None:
    """프로젝트 루트의 .env 를 읽는다(이미 설정된 환경변수는 덮어쓰지 않음)."""
    try:
        from pathlib import Path
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    except Exception:
        pass


def get_llm():
    _load_env()
    if not os.getenv("OPENAI_API_KEY", "").strip():
        return None
    from langchain_openai import ChatOpenAI
    # temperature 등 모델별 제약이 있는 옵션은 건드리지 않는다.
    return ChatOpenAI(model=os.getenv("LLM_MODEL", DEFAULT_MODEL), timeout=60, max_retries=1)


def ask_llm(llm, system: str, user: str) -> str:
    resp = llm.invoke([("system", system), ("human", user)])
    c = getattr(resp, "content", resp)
    if isinstance(c, list):
        c = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in c)
    return (c or "").strip()
