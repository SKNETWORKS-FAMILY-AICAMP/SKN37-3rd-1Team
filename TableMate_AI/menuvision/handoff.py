"""다른 역할에 넘겨주는 부분 — 화면에 보여 줄 요약, RAG 에 넣을 문맥, LangGraph 노드.

Vision 의 결과는 '메뉴판에 이 글자가 있고, 자료의 이 요리와 이런 근거로 이어진다'까지다.
재료·알레르기에 대한 답을 만드는 것은 RAG 의 일이므로, 여기서는 자료에 기록된 내용을
출처·관측 횟수·주의 문구와 함께 그대로 넘긴다.
"""
from __future__ import annotations

from typing import Any, Callable

from .schema import KINDS, RELATIONS, MenuEntry

LANGUAGES = {"ko": "한국어", "en": "English", "ja": "日本語", "zh_s": "简体中文", "zh_t": "繁體中文"}
AIHUB_CAUTION = (
    "특정 식당 메뉴판의 라벨 기록이며 전체 재료나 알레르기 안전을 보장하지 않음. 실제 식당 확인 필요. / "
    "Recorded from specific restaurants' menus; not a full ingredient list and not an allergy guarantee. "
    "Please confirm with the restaurant."
)
UNVERIFIED_TRANSLATION = "AI Hub 원본의 번역으로, 검증되지 않았음"


def localized_name(entry_data: dict[str, Any], lang: str) -> tuple[str, str]:
    """요리 이름을 원하는 언어로. (이름, 출처) — 800선 표기를 우선하고, 없으면 AI Hub 번역을 쓴다."""
    menu800, aihub = entry_data.get("menu800"), entry_data.get("aihub")
    if lang == "ko":
        return entry_data.get("name_ko", ""), "자료 표기"
    if menu800 and menu800["name"].get(lang):
        return menu800["name"][lang], "한식진흥원 800선"
    if aihub and aihub["name"].get(lang):
        return aihub["name"][lang], UNVERIFIED_TRANSLATION
    return "", ""


def summarize_entry(entry: MenuEntry, lang: str = "en") -> dict[str, Any]:
    """메뉴판 한 줄을 화면·API 에서 쓰기 좋은 납작한 모양으로 요약한다."""
    dishes = []
    for part in entry.parts:
        for rank, match in enumerate(part.matches):
            data = match.entry
            menu800, aihub = data.get("menu800"), data.get("aihub")
            name, name_source = localized_name(data, lang)
            dishes.append(
                {
                    "board_text": part.text,
                    "is_top": rank == 0,
                    "relation": match.relation,
                    "relation_label": RELATIONS[match.relation],
                    "confirmed": match.confirmed,
                    "score": match.score,
                    "name_ko": match.name_ko,
                    "name": name,
                    "name_source": name_source,
                    "roman": (menu800 or {}).get("roman") or (aihub or {}).get("roman", ""),
                    "category": (menu800 or {}).get("category") or (aihub or {}).get("food_subtype", ""),
                    "description": (menu800 or {}).get("desc", {}).get(lang, ""),
                    "ingredients_observed": (aihub or {}).get("ingredients", {}),
                    "allergens_observed": (aihub or {}).get("allergens", {}),
                    "observations": (aihub or {}).get("observations", 0),
                    "spicy_levels": (aihub or {}).get("spicy_levels", {}),
                    "recipes": data.get("recipes", []),
                    "sources": data.get("sources", []),
                }
            )
    return {
        "text": entry.text,
        "price": entry.price,
        "price_text": entry.price_text,
        "section": entry.section,
        "note": entry.note,
        "kind": entry.kind,
        "kind_label": KINDS[entry.kind],
        "status": entry.status,
        "unclear": entry.unclear,
        "confidence": entry.confidence,
        "options": entry.options,
        "qualifiers": entry.qualifiers,
        "dishes": dishes,
    }


def dish_payload(data: dict[str, Any]) -> dict[str, Any]:
    """요리 하나의 정보(자료 색인의 한 항목)를 화면으로 보내는 모양으로 바꾼다. 자료에 있는 모든 언어를 함께 담는다."""
    menu800, aihub = data.get("menu800") or {}, data.get("aihub") or {}
    name_ko = data.get("name_ko", "")
    names = {"ko": name_ko}
    for lang in ("en", "ja", "zh_s", "zh_t"):
        value = (menu800.get("name") or {}).get(lang) or (aihub.get("name") or {}).get(lang)
        if value:
            names[lang] = value
    translations = aihub.get("ingredient_names") or {}
    return {
        "name_ko": name_ko,
        "names": names,
        "name_source": "menu800" if menu800 else ("aihub" if aihub else ""),
        "roman": menu800.get("roman") or aihub.get("roman", ""),
        "category": menu800.get("category") or aihub.get("food_subtype", ""),
        "desc": {lang: text for lang, text in (menu800.get("desc") or {}).items() if text},
        "ingredients": [
            {"ko": ko, "count": count, "names": translations.get(ko, {})}
            for ko, count in (aihub.get("ingredients") or {}).items()
        ],
        "allergens": [{"ko": ko, "count": count} for ko, count in (aihub.get("allergens") or {}).items()],
        "observations": aihub.get("observations", 0),
        "spicy_levels": {str(level): count for level, count in (aihub.get("spicy_levels") or {}).items()},
        "recipes": (data.get("recipes") or [])[:3],
        "sources": data.get("sources", []),
        "source_url": aihub.get("source_url", ""),
    }


def entry_payload(entry: MenuEntry) -> dict[str, Any]:
    """웹 화면으로 보내는 결과. 언어를 정하지 않고 자료에 있는 모든 언어를 담아, 화면이 언어를 바꿔도 다시 부르지 않게 한다."""
    parts = []
    for part in entry.parts:
        candidates = [
            {
                "relation": match.relation,
                "confirmed": match.confirmed,
                "score": match.score,
                **dish_payload({**match.entry, "name_ko": match.name_ko}),
            }
            for match in part.matches
        ]
        parts.append({"text": part.text, "candidates": candidates})
    return {
        "text": entry.text,
        "price": entry.price,
        "price_text": entry.price_text,
        "section": entry.section,
        "note": entry.note,
        "kind": entry.kind,
        "status": entry.status,
        "unclear": entry.unclear,
        "confidence": entry.confidence,
        "options": entry.options,
        "qualifiers": entry.qualifiers,
        "parts": parts,
    }


def search_query(entry: MenuEntry) -> str:
    """RAG 검색에 쓸 한국어 검색어. 확실히 이어진 요리는 자료의 이름을, 아니면 메뉴판 글자를 쓴다."""
    names = []
    for part in entry.parts:
        best = part.best
        names.append(best.name_ko if best and best.confirmed else part.text)
    return " ".join(dict.fromkeys(n for n in names if n)) or entry.text


def entry_context(entry: MenuEntry, lang: str = "en") -> str:
    """RAG 프롬프트에 넣을 문맥 글. 근거의 종류와 한계를 함께 적어 LLM 이 단정하지 않게 한다."""
    summary = summarize_entry(entry, lang)
    lines = [f"[메뉴판 표기] {entry.text}" + (f" / 가격 {entry.price:,}원" if entry.price else "")]
    if entry.unclear:
        lines.append("※ 사진에서 이 줄의 글자가 선명하지 않았음 (잘못 읽었을 수 있음)")
    if entry.options:
        lines.append(f"선택 사항: {', '.join(entry.options)}")
    if entry.note:
        lines.append(f"메뉴판의 덧붙임 글: {entry.note}")
    if not summary["dishes"]:
        lines.append("자료에서 이 이름과 이어지는 요리를 찾지 못함 (지어내지 말 것)")
    for dish in summary["dishes"]:
        if not dish["is_top"] and dish["confirmed"] is False and dish["relation"] != "typo":
            continue  # 약한 후보는 대표 하나만 넘긴다
        head = f"- '{dish['board_text']}' → {dish['name_ko']} ({dish['relation_label']})"
        lines.append(head)
        if dish["name"] and lang != "ko":
            lines.append(f"  {LANGUAGES.get(lang, lang)} 이름: {dish['name']} ({dish['name_source']})")
        if dish["description"]:
            lines.append(f"  설명(한식진흥원 800선): {dish['description']}")
        if dish["observations"]:
            n = dish["observations"]
            if dish["ingredients_observed"]:
                found = ", ".join(f"{k} {v}건" for k, v in dish["ingredients_observed"].items())
                lines.append(f"  기록된 식재료(AI Hub 메뉴판 {n}건 중): {found}")
            if dish["allergens_observed"]:
                found = ", ".join(f"{k} {v}건" for k, v in dish["allergens_observed"].items())
                lines.append(f"  기록된 알레르기 식재료(AI Hub 메뉴판 {n}건 중): {found}")
            else:
                lines.append(f"  기록된 알레르기 식재료: 없음 (AI Hub 메뉴판 {n}건에 기록이 없다는 뜻이며, 없다는 보증이 아님)")
        if dish["recipes"]:
            found = ", ".join(f"{r['name']}(#{r['rcp_seq']})" for r in dish["recipes"][:3])
            lines.append(f"  같은 이름의 식약처 레시피: {found}")
    if any(d["observations"] for d in summary["dishes"]):
        lines.append(f"주의: {AIHUB_CAUTION}")
    return "\n".join(lines)


def make_vision_node(vision: Any, image_key: str = "image", out_key: str = "menu") -> Callable[[dict], dict]:
    """LangGraph 노드를 만든다. state[image_key] 의 사진을 읽어 state[out_key] 에 결과를 넣는다.

        graph.add_node("vision", make_vision_node(vision))

    사진이 없으면 아무것도 하지 않으므로, 글자 질문과 사진 질문이 같은 그래프를 지나갈 수 있다.
    오류는 예외로 던지지 않고 state["menu_error"] 에 사용자용 문장으로 담는다.
    """
    from .image import ImageError
    from .reader import ReaderError

    def node(state: dict) -> dict:
        source = state.get(image_key)
        if source is None:
            return {}
        try:
            result = vision.read(source)
        except (ImageError, ReaderError) as exc:
            return {out_key: None, "menu_error": str(exc)}
        return {
            out_key: result.to_dict(),
            "menu_error": None,
            "menu_queries": [search_query(e) for e in result.entries if e.kind in ("dish", "addon")],
        }

    return node
