"""알레르기·식이 제한 키워드 검사. '없음'을 '안전'으로 말하지 않는다."""
import re

from .data import Match, ingredient_text
from .i18n import RESTR


def check(m: Match, keys: list[str]) -> list[tuple[str, str, list[str]]]:
    """-> [(제한키, 'found' | 'none' | 'unknown', 발견 키워드)]
    unknown = 실제 재료 목록(AI Hub/레시피)이 없어 판단 불가 (설명문에서 발견된 경우만 found)."""
    text, has_list = ingredient_text(m)
    out = []
    for k in keys:
        hits = [w for w in RESTR[k][1] if w in text]
        out.append((k, "found", hits[:4]) if hits else (k, "none" if has_list else "unknown", []))
    return out


SPICY_WORDS = ["맵", "매운", "얼큰", "칼칼", "청양", "고춧가루", "고추장", "고추", "spicy", "hot", "chili"]


def spice(m: Match) -> tuple[str, object]:
    """-> ("level", 1~3) | ("found", [키워드]) | ("unknown", None).
    'unknown' 은 매운맛 언급이 없다는 뜻일 뿐 '맵지 않다'는 뜻이 아니다."""
    if m.aihub and m.aihub.get("spicy"):
        return "level", m.aihub["spicy"]
    text = (ingredient_text(m)[0] + " " + ((m.menu800 or {}).get("en_desc") or "")).lower()
    hits = [w for w in SPICY_WORDS if w in text]
    return ("found", hits[:3]) if hits else ("unknown", None)


# "OO 안 들어간 / 없는 / 빼고 / without OO" 조건 검색용: 질문 속 표현 -> 제외할 재료 키워드(한글)
EXCL = {
    "고기": ["고기", "소고기", "쇠고기", "돼지고기", "닭고기", "오리고기", "양고기", "육"],
    "meat": ["고기", "소고기", "쇠고기", "돼지고기", "닭고기", "오리고기", "양고기"],
    "돼지고기": ["돼지고기", "삼겹", "목살"], "pork": ["돼지고기", "삼겹", "목살"],
    "소고기": ["소고기", "쇠고기"], "beef": ["소고기", "쇠고기"],
    "닭고기": ["닭고기", "닭"], "chicken": ["닭고기", "닭"],
    "해산물": ["새우", "오징어", "낙지", "문어", "조개", "굴", "전복", "멸치", "생선", "게", "어묵"], "seafood": ["새우", "오징어", "낙지", "문어", "조개", "굴", "전복", "멸치", "생선", "게", "어묵"],
    "새우": ["새우"], "shrimp": ["새우"],
    "달걀": ["달걀", "계란"], "계란": ["달걀", "계란"], "egg": ["달걀", "계란"],
    "땅콩": ["땅콩"], "peanut": ["땅콩"],
    "두부": ["두부"], "tofu": ["두부"],
    "우유": ["우유", "치즈", "버터", "크림"], "milk": ["우유", "치즈", "버터", "크림"],
    "밀가루": ["밀가루", "국수", "수제비", "면"], "wheat": ["밀가루", "국수", "수제비", "면"],
}
_EXCL_PAT = re.compile(r"(?P<w>[가-힣a-z]+?)\s*(?:이|가|은|는|을|를)?\s*(?:안\s*들어|안\s*든|안들어|없는|없이|빼고|뺀|들어가지\s*않)|"
                       r"(?:without|no|free of|doesn'?t contain|not contain)\s+(?P<e>[a-z]+)", re.I)


def exclusions(question: str) -> list[str]:
    """질문에서 '이 재료가 없는 메뉴' 조건을 찾는다 -> 제외할 키워드 목록(없으면 [])."""
    out: list[str] = []
    q = (question or "").lower()
    for m in _EXCL_PAT.finditer(q):
        w = (m.group("w") or m.group("e") or "").strip()
        for key, words in EXCL.items():
            if key in w or w.endswith(key):
                out += [x for x in words if x not in out]
    return out


def lacks_all(m: Match, words: list[str]) -> bool:
    """재료 목록이 있고, 그 안에 words 가 하나도 없을 때만 True. 재료 정보가 없으면 False(안전하다고 말하지 않음)."""
    text, has_list = ingredient_text(m)
    return has_list and not any(w in text for w in words)
