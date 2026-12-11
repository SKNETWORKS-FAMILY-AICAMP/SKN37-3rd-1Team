"""Vision 확인 화면 (개발자용) — 메뉴판 사진을 올리면 읽은 메뉴와 자료에서 찾은 요리를 그대로 보여 준다.

실행:  streamlit run app_vision.py
관광객이 쓰는 8개 언어 화면은 app.py 다 (streamlit run app.py).

프론트엔드 담당이 화면을 따로 만들 때는 이 파일의 흐름(읽기 → 확인이 필요한 줄 고치기 → 선택한 요리 넘기기)을
참고하고, 실제 연결은 menuvision.handoff 의 함수를 쓰면 된다.
"""
from __future__ import annotations

import logging
from pathlib import Path

import streamlit as st

from menuvision import pipeline
from menuvision.handoff import AIHUB_CAUTION, LANGUAGES, entry_context, search_query, summarize_entry
from menuvision.image import ImageError
from menuvision.reader import ReaderError
from menuvision.schema import MenuEntry, MenuReadResult
from menuvision.settings import ROOT, ConfigError

logger = logging.getLogger("menuvision.app")
SAMPLES = ROOT / "samples"
STATUS = {
    "matched": ("✅", "자료와 연결됨"),
    "check": ("🔎", "확인 필요"),
    "unknown": ("▫️", "자료에 없음"),
}
SOURCE_UPLOAD, SOURCE_CAMERA, SOURCE_SAMPLE = "사진 올리기 · Upload", "카메라 · Camera", "샘플 메뉴판 · Sample"

st.set_page_config(page_title="Menu Vision · 메뉴판 읽기", page_icon="📷", layout="centered")


@st.cache_resource(show_spinner="자료와 인식 엔진을 준비하는 중…")
def load_vision() -> pipeline.MenuVision:
    return pipeline.MenuVision.from_settings()


def entry_title(entry: MenuEntry, lang: str) -> str:
    icon = STATUS[entry.status][0]
    price = f"{entry.price:,}원" if entry.price else (entry.price_text or "")
    best = entry.best
    local = ""
    if best:
        dish = next(d for d in summarize_entry(entry, lang)["dishes"] if d["is_top"])
        local = dish["name"] if lang != "ko" and dish["name"] else dish["name_ko"]
        if not best.confirmed:
            local += " ?"
    parts = [f"{icon} {entry.text}", price, f"→ {local}" if local else ""]
    return "  ·  ".join(p for p in parts if p)


def render_dish(dish: dict, lang: str) -> None:
    name_line = f"**{dish['name_ko']}**"
    if dish["name"] and lang != "ko":
        name_line += f" · {dish['name']}"
    if dish["roman"]:
        name_line += f" · _{dish['roman']}_"
    st.markdown(name_line)
    st.caption(f"{dish['relation_label']} · 메뉴판의 '{dish['board_text']}'" + (f" · {dish['name_source']}" if dish["name_source"] else ""))
    if dish["description"]:
        st.write(dish["description"])
    if dish["observations"]:
        n = dish["observations"]
        if dish["ingredients_observed"]:
            st.markdown("기록된 식재료 · " + ", ".join(f"{k} ({v}/{n})" for k, v in dish["ingredients_observed"].items()))
        if dish["allergens_observed"]:
            st.markdown("기록된 알레르기 식재료 · " + ", ".join(f"**{k}** ({v}/{n})" for k, v in dish["allergens_observed"].items()))
        else:
            st.markdown(f"기록된 알레르기 식재료 · 없음 (메뉴판 {n}건에 기록이 없다는 뜻이며, 없다는 보증이 아님)")
        st.caption(AIHUB_CAUTION)
    if dish["recipes"]:
        st.caption("같은 이름의 식약처 레시피: " + ", ".join(f"{r['name']} (#{r['rcp_seq']})" for r in dish["recipes"][:3]))


def render_entry(index: int, entry: MenuEntry, lang: str, vision: pipeline.MenuVision) -> None:
    summary = summarize_entry(entry, lang)
    with st.expander(entry_title(entry, lang), expanded=entry.status == "check"):
        facts = [STATUS[entry.status][1], summary["kind_label"]]
        if entry.section:
            facts.append(f"구역: {entry.section}")
        if entry.options:
            facts.append("선택: " + "/".join(entry.options))
        if entry.note:
            facts.append(entry.note)
        if entry.unclear:
            facts.append("글자가 선명하지 않음")
        st.caption(" · ".join(facts))

        if entry.status == "unknown":
            st.info("자료에서 이 이름과 이어지는 요리를 찾지 못했습니다. 이름이 잘못 읽혔다면 아래에서 고쳐 주세요.")
        elif entry.status == "check":
            st.warning("아래 요리가 맞는지 확인해 주세요. 글자를 잘못 읽었거나, 이름이 비슷한 다른 요리일 수 있습니다.")
        for dish in summary["dishes"]:
            render_dish(dish, lang)
            st.divider()

        fixed = st.text_input("메뉴 이름 고치기 · Fix the name", value=entry.text, key=f"fix_{index}")
        if st.button("고친 이름으로 다시 찾기", key=f"refind_{index}") and fixed.strip():
            replaced = vision.match_names([fixed.strip()])[0]
            replaced.price, replaced.price_text = entry.price, entry.price_text
            replaced.section, replaced.note = entry.section, entry.note
            st.session_state["result"].entries[index] = replaced
            st.rerun()

        if entry.kind in ("dish", "addon"):
            with st.popover("RAG 에 넘기는 내용 보기"):
                st.caption(f"검색어: {search_query(entry)}")
                st.code(entry_context(entry, lang), language="text")


def pick_source():
    """사진을 고른다. (사진, 화면에 보여 줄 이름)을 돌려준다."""
    choice = st.radio("사진", [SOURCE_UPLOAD, SOURCE_CAMERA, SOURCE_SAMPLE], horizontal=True, label_visibility="collapsed")
    if choice == SOURCE_UPLOAD:
        return st.file_uploader("메뉴판 사진 (JPG·PNG·WEBP)", type=["jpg", "jpeg", "png", "webp"])
    if choice == SOURCE_CAMERA:
        return st.camera_input("메뉴판이 화면에 크게 들어오게, 빛 반사 없이 정면에서 찍어 주세요")
    samples = sorted(p.name for p in SAMPLES.glob("sample_menu_*.*"))
    if not samples:
        st.info("samples 폴더에 샘플 그림이 없습니다. `python tools/make_sample_menus.py` 로 만들 수 있습니다.")
        return None
    name = st.selectbox("샘플 메뉴판 (글자를 그려 만든 그림)", samples)
    return SAMPLES / name


def main() -> None:
    st.title("📷 Menu Vision · 메뉴판 읽기")
    st.caption(
        "Take a photo of a Korean menu. It reads the dish names and links them to the menu data.  \n"
        "메뉴판 사진에서 메뉴 이름과 가격을 읽고, 팀이 준비한 메뉴 자료의 요리와 이어 줍니다."
    )

    try:
        vision = load_vision()
    except ConfigError as exc:
        st.error(f"설정 오류: {exc}")
        st.info("`.env.example` 을 `.env` 로 복사해 값을 채우고, 전처리된 CSV 를 `data/preprocessed` 에 넣은 뒤 다시 실행해 주세요.")
        st.stop()
    except Exception:
        logger.exception("시작 실패")
        st.error("시작하지 못했습니다. 터미널 로그를 확인해 주세요.")
        st.stop()

    with st.sidebar:
        st.header("설정 · Settings")
        lang = st.selectbox("요리 이름·설명 언어", list(LANGUAGES), format_func=LANGUAGES.get, index=1)
        st.caption(f"인식 엔진: {vision.reader.name}  \n모델: {vision.reader.model}")
        stats = vision.catalog.stats()
        st.success(f"메뉴 이름 {stats['unique_names']:,}개")
        with st.expander("자료 · Data"):
            for source, name in stats["files"].items():
                st.markdown(f"- {name}: {stats['rows'][source]:,}행")
        st.divider()
        st.caption(
            "사진은 저장하지 않습니다. LLM 엔진을 쓰면 사진이 모델 제공사로 전송되므로, "
            "사람 얼굴이나 개인정보가 찍히지 않게 메뉴판만 찍어 주세요."
        )
        st.caption("이 화면은 개발자용 확인 화면입니다. 관광객용 8개 언어 화면은 `streamlit run app.py` 로 실행합니다.")

    source = pick_source()
    if source is not None:
        st.image(str(source) if isinstance(source, Path) else source, width=420)
    if st.button("메뉴판 읽기 · Read", type="primary", disabled=source is None):
        try:
            with st.spinner("메뉴판을 읽는 중… · Reading…"):
                st.session_state["result"] = vision.read(source)
        except (ImageError, ReaderError) as exc:
            st.session_state.pop("result", None)
            st.error(str(exc))
        except Exception:
            st.session_state.pop("result", None)
            logger.exception("읽기 실패")
            st.error("메뉴판을 읽는 중 문제가 생겼습니다. 잠시 후 다시 시도해 주세요.")

    result: MenuReadResult | None = st.session_state.get("result")
    if result is None:
        return

    counts = result.counts()
    cols = st.columns(4)
    cols[0].metric("읽은 줄", counts["total"])
    cols[1].metric("자료와 연결", counts["matched"])
    cols[2].metric("확인 필요", counts["check"])
    cols[3].metric("자료에 없음", counts["unknown"])
    st.caption(f"{result.engine} · {result.model} · {result.elapsed_sec}초")
    for warning in result.warnings:
        st.warning(warning)

    for index, entry in enumerate(result.entries):
        render_entry(index, entry, lang, vision)

    if result.entries:
        with st.expander("다른 역할에 넘기는 값 (JSON) · Output"):
            st.json(result.to_dict(), expanded=1)


main()
