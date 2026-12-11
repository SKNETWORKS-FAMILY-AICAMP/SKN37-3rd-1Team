"""TableMate AI — 관광객용 화면 (8개 언어).

실행:  streamlit run app.py

화면은 web/index.html 그대로다. (문구·화면을 고치려면 web/src 를 고치고 `python tools/build_web.py`)
Streamlit 은 그 화면을 띄우고, 화면이 보내는 요청을 파이썬에서 처리해 돌려준다.

    화면 (web/index.html)  ──요청 {id, kind, payload}──▶  이 파일  ──▶  menuvision.service
                           ◀──결과 {id, ok, data}──────

    kind = read   메뉴판 사진 읽기         → Vision (menuvision)
           match  고친 이름으로 다시 찾기  → Vision
           chat   "AI 에게 묻기"의 질문    → 아래 CHAT 에 연결한 함수 (RAG·LangGraph 담당)

전처리된 CSV 나 API 키가 없어도 화면은 뜬다. 그때는 샘플 메뉴로 동작하고(데모 모드) 화면에 이유가 표시된다.
개발자용 확인 화면(읽은 결과를 그대로 보는 화면)은 `streamlit run app_vision.py` 다.
"""
from __future__ import annotations

import logging
from typing import Any

import streamlit as st
import streamlit.components.v1 as components

from menuvision import service
from menuvision.pipeline import MenuVision
from menuvision.settings import ROOT, ConfigError

logger = logging.getLogger("menuvision.app")

# ── RAG·LangGraph 를 붙이는 자리 ─────────────────────────────
# 질문을 받아 답 글을 돌려주는 함수를 CHAT 에 넣으면, 화면의 "AI 에게 묻기"가 그 답을 쓴다.
# None 이면 화면이 정해진 종류의 질문에만 답하는 데모 답변을 보여 준다.
#
#   def answer(question: dict) -> str:
#       question["message"]   사용자가 쓴 질문
#       question["language"]  답할 언어: ko, en, ja, zh-Hans, zh-Hant, vi, th, id
#       question["profile"]   {"allergies": [...], "diet": [...], "tastes": [...], "spice": 0~3, ...}
#       question["menu"]      스캔한 메뉴 [{"text": "김치찌게", "price": 8000, "dishes": ["김치찌개"]}, ...]
#       question["selected"]  보고 있는 메뉴의 메뉴판 표기 (없으면 None)
#       return graph.invoke({...})["answer"]
#
#   CHAT = answer
def CHAT(payload: dict) -> dict:
    return load_chat()(payload)


@st.cache_resource(show_spinner=False)
def load_chat():
    from src.integration.chat import ChatAdapter
    return ChatAdapter(load_vision())


FRAME_HEIGHT = 860  # 화면 틀의 기본 높이(px). 아래 스타일이 브라우저 창 높이에 맞춰 다시 잡는다.
PAGE_STYLE = """
<style>
/* Streamlit 의 머리말·여백을 걷어 내고, 화면(web/index.html)이 창을 가득 채우게 한다 */
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"], #MainMenu, footer { display: none !important; }
[data-testid="stAppViewContainer"], [data-testid="stMain"] { background: #e9e7df; }
[data-testid="stMainBlockContainer"], .block-container { padding: 0 !important; max-width: 100% !important; }
[data-testid="stVerticalBlock"] { gap: 0 !important; }
/* 화면 틀을 브라우저 창에 꼭 맞춘다. 틀 안에서는 화면이 스스로 본문만 스크롤한다 (Streamlit 은 틀의 스크롤을 꺼 둔다) */
iframe[data-testid="stCustomComponentV1"], iframe[title$="tablemate"] {
  position: fixed !important; top: 0; left: 0; width: 100vw !important; height: 100vh !important; height: 100dvh !important; border: 0; display: block;
}
[data-testid="stMain"], [data-testid="stAppViewContainer"] { overflow: hidden !important; }
</style>
"""

st.set_page_config(page_title="TableMate AI", page_icon="🍚", layout="wide", initial_sidebar_state="collapsed")
tablemate = components.declare_component("tablemate", path=str(ROOT / "web"))


@st.cache_resource(show_spinner=False)
def load_vision() -> MenuVision:
    """자료 색인과 인식 엔진을 한 번만 만든다. (설정 오류는 기억해 두지 않으므로, 고친 뒤 새로 고치면 다시 시도한다)"""
    return MenuVision.from_settings()


def main() -> None:
    st.html(PAGE_STYLE)

    vision: MenuVision | None = None
    problem = ""
    try:
        vision = load_vision()
    except ConfigError as exc:
        problem = str(exc)
        logger.warning("설정 오류로 데모 모드로 동작합니다: %s", problem)
    except Exception:
        problem = "시작하지 못했습니다. 터미널 로그를 확인해 주세요."
        logger.exception("시작 실패")

    request: Any = tablemate(
        health=service.health(vision, problem, chat=CHAT is not None),
        response=st.session_state.get("response"),
        height=FRAME_HEIGHT,
        key="tablemate",
        default=None,
    )
    # 화면이 새 요청을 보냈으면 한 번만 처리하고, 결과를 담아 다시 그린다.
    if isinstance(request, dict) and request.get("id") != st.session_state.get("handled_id"):
        st.session_state["handled_id"] = request.get("id")
        st.session_state["response"] = service.handle_request(vision, request, chat=CHAT, error=problem)
        st.rerun()


main()
