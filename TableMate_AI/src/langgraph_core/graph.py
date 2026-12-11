"""LangGraph 파이프라인: 의도 분류 -> 메뉴명 추출 -> 검색 -> 관련성 판단 -> 답변 -> 마무리

환각 방지 설계
  1. 검색 점수가 기준(THRESH) 미만이면 LLM을 부르지 않고 '데이터에서 확인할 수 없음'으로 답한다.
  2. 재료·알레르기 확인(식이 제한 검사)과 주문 문장은 LLM이 아니라 코드/템플릿이 만든다.
  3. 비슷한 메뉴로 답할 때는 어느 메뉴 기준인지 코드가 덧붙인다.
  4. LLM 호출 실패/미연결 시에도 데이터 원문으로 답한다(서비스가 죽지 않음).
  5. 지원하지 않는 요청(지도·맞춤 추천)은 범위 밖으로 안내한다.

흐름
  START -> classify -+-> out_of_scope -> END
                     +-> extract_dish -+-> order -> finalize -> END           (주문 문장)
                                       +-> spice_list -> END (메뉴 이름 없는 맵기 질문: 코드가 목록 정리)
                                       +-> compare -+-> generate / no_data / END (두 메뉴 비교)
                                       +-> retrieve -> grade -+-> generate -> finalize -> END
                                                              +-> rewrite -> retrieve (1회 재시도)
                                                              +-> no_data -> END
"""
from __future__ import annotations

import re
import uuid
from functools import lru_cache
from typing import Callable, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from . import data, prompts, verify
from . import retriever as default_retriever
from .check import check, exclusions, lacks_all, spice
from .i18n import LANG_LABEL, LANGS, REQUESTS, build_order, restr_name, t
from .llm import ask_llm, get_llm

THRESH = 0.6          # 이 점수 미만의 검색 결과는 '관련 없음'으로 본다
SEM_STRICT = 0.8      # LLM 없이 의미 검색 결과만 쓸 때의 더 엄격한 기준
MAX_RETRY = 1


class State(TypedDict, total=False):
    question: str
    menu_name: str | None        # 화면에서 메뉴를 이미 골랐을 때
    lang: str
    restrictions: list
    intent: str
    dish: str | None             # 추출된 한국어 메뉴명
    ask_dish: bool               # '이거 뭐예요' 처럼 어느 메뉴인지 알 수 없을 때
    excl: list                   # '재료 X 없는 메뉴' 조건의 제외 키워드
    last_dish: str | None        # 직전 대화에서 다룬 메뉴(후속 질문 '그거 매워요?' 용, 체크포인터가 보관)
    dishes: list                 # 비교 질문에서 찾은 메뉴들
    extract_tried: bool          # LLM 이름 추출을 이미 시도했는지
    menu_items: list             # 화면에 스캔된 메뉴 이름들(맵기 목록 등)
    query: str
    docs: list
    relevant: bool
    retries: int
    answer: str
    status: str                  # ok | no_data | out_of_scope | need_dish | empty | llm_fallback
    sources: list
    trace: list


# ------------------------------------------------------------------ 의도 분류 (규칙 기반: 빠르고 결정적)
PAT_REF = re.compile(r"그거|이거|저거|그것|이것|그 메뉴|이 메뉴|그 음식|\b(it|that|this|that dish|this dish)\b|それ|これ|その料理|这个|那个|這個|那個", re.I)
PAT_OUT = re.compile(r"근처|주변|가까운|맛집|식당\s*(추천|찾|검색)|지도|길찾|예산|추천|nearby|near me|\bmap\b|directions|restaurant|"
                     r"recommend|おすすめ|近く|地図|推荐|推薦|附近|地图|地圖", re.I)
PAT_NAME = re.compile(r"영어로|일본어로|중국어로|뭐라고\s*(해|불러|써)|어떻게\s*(부르|불러|써|표기)|in (english|japanese|chinese|korean)|\bcalled\b|how (do you|to) (say|write)|"
                      r"英語で|日本語で|中国語で|韩语怎么|用英[语文]|叫什么|何と言|なんて言", re.I)
PAT_REQ = {
    "water": re.compile(r"물\s*(좀\s*)?주|\bwater\b|お水|请给我水|請給我水", re.I),
    "takeout": re.compile(r"포장|to go|take ?out|持ち帰り|打包", re.I),
    "side": re.compile(r"반찬|side dish|おかず|小菜", re.I),
    "plate": re.compile(r"앞접시|small plate|取り皿|小碟", re.I),
    "not_spicy": re.compile(r"맵지\s*않|안\s*맵|not spicy|辛くない|辛くしない|不要.?辣", re.I),
    "less_spicy": re.compile(r"덜\s*맵|less spicy|辛さ控えめ|少放辣|少辣", re.I),
    "bill": re.compile(r"계산|bill|check,? please|お会計|结账|結帳|买单", re.I),
    "no_cilantro": re.compile(r"고수|cilantro|coriander|パクチー|香菜", re.I),
}
PAT_UNSUP = re.compile(r"칼로리|열량|가격|얼마예요|얼마에요|얼마입니까|calorie|kcal|price|how much (is|does|are)|할랄|halal|코셔|kosher|カロリー|値段|価格|热量|卡路里|价格|價格", re.I)
PAT_MULTI = re.compile(r"[와과랑]\s|하고|그리고|및|또|이나|거나|또는|둘\s*다|\bor\b|\band\b|\bboth\b|\bvs\.?\b|と|和|与|與|、|,")
PAT_ORDER = re.compile(r"\b(i'?d like|i would like|we would like|we'?d like|i'?ll have|can i (have|get)|may i have|give me|i want to (order|have))\b|ください|下さい|点一|點一|来一|來一|给我|給我|주문|시킬|시키|(?<!알려)(?<!설명해)(?<!말해)(?<!가르쳐)(?<!보여)(?<!알려 )주세요|\border|ordering|注文|頼|点餐|點餐|点菜|點菜|怎么说|怎麼說|어떻게 말", re.I)
PAT_ING = re.compile(r"재료|들어\s*(있|가|감|갔|간)|성분|알레르기|알러지|채식|allerg|ingredient|contain|made (of|with)|vegetarian|vegan|"
                     r"\b(does|do|is there|are there)\b.*\b(have|has|contain|include)\b|材料|入って|アレルギ|食材|成分|过敏|過敏|含有|有.{0,6}[吗嗎]", re.I)


PAT_CMP = re.compile(r"차이|비교|뭐가\s*달라|다른\s*점|difference|differ|compare|comparison|\bvs\.?\b|versus|違い|比較|区别|區別|差别|差別|不同", re.I)


PAT_SPICY = re.compile(r"맵|매워|매운|맵기|spicy|spice|\b(is|are)\b[^?.]*\bhot\b|how hot|too hot|辛い|辛さ|辣|からい", re.I)
PAT_HOWTO = re.compile(r"먹는\s*(법|방법)|어떻게\s*(싸\s*)?먹|how\s+(do|to|should|can)\b.*\beat|\beat\b.*\bhow\b|食べ方|吃法|怎么吃|怎麼吃", re.I)
PAT_AND = re.compile(r"[와과랑]\s|하고|\band\b|\bvs\.?\b|と|和|与|與", re.I)


def classify_intent(question: str) -> str:
    q = question or ""
    if PAT_OUT.search(q):
        return "out_of_scope"
    if PAT_CMP.search(q):
        return "compare"
    if PAT_ORDER.search(q) or re.search(r"\b(one|two|three|four|five|\d+)\b.*\bplease\b", q, re.I) or (any(p.search(q) for p in PAT_REQ.values()) and re.search(r"please|주세요|해\s*줘|부탁|ください|请|請", q, re.I)):
        return "order"          # "물 주세요", "Water please" 같은 요청도 주문 문장으로
    if PAT_HOWTO.search(q):
        return "howto"
    if PAT_NAME.search(q) and not PAT_ING.search(q):
        return "name"
    if PAT_SPICY.search(q):
        return "spicy"
    if PAT_ING.search(q):
        return "ingredients"
    if PAT_UNSUP.search(q):
        return "unsupported"      # 칼로리·가격·할랄 인증: 우리 데이터에 없는 정보라 처음부터 안내
    return "describe"


PAT_FOODCUE = re.compile(r"닭|돼지|소고기|쇠고기|오리|해물|해산물|생선|새우|오징어|국물|찌개|전골|튀김|볶음|구이|찜|"
                         r"chicken|beef|pork|duck|seafood|fish|shrimp|squid|noodle|soup|stew|rice|pancake|fried|"
                         r"鶏|チキン|牛|豚|魚|海鮮|鸡|牛肉|猪|鱼|海鲜|雞|豬|魚", re.I)
PAT_RECIPE = re.compile(r"레시피|조리법|만드는\s*(법|방법)|\brecipe\b|how to (make|cook)|レシピ|作り方|食谱|食譜|做法", re.I)


def has_food_cue(question: str) -> bool:
    """'매운 닭 요리', 'spicy chicken' 처럼 재료·음식 종류가 있는 질문인가(메뉴 이름은 없음)."""
    q = question or ""
    return bool(PAT_FOODCUE.search(q)) or any(a in data.norm(q) for a in INGREDIENT_ALIASES if len(a) >= 2 and not a.isascii())


INTENTS = {"describe", "ingredients", "spicy", "howto", "compare", "order", "name", "unsupported", "out_of_scope"}
PAT_DESC = re.compile(r"뭐예요|뭐에요|뭔가요|뭐야|뭔지|무엇|설명|알려|소개|이란|what('?s| is)|tell me about|explain|describe|\babout\b|は何|とは|について|是什么|是什麼|介绍|介紹|什么|什麼", re.I)


def is_plain_describe(question: str) -> bool:
    """'비빔밥이 뭐예요?', '비빔밥' 처럼 규칙이 확신할 수 있는 평범한 설명 질문인가."""
    q = question or ""
    if PAT_DESC.search(q):
        return True
    dish = find_dish(q)
    return bool(dish) and len(data.norm(q)) <= len(data.norm(dish)) + 4


# ------------------------------------------------------------------ 메뉴명 추출 (데이터의 이름/외국어 표기 사전)
_CJK = re.compile(r"[가-힣぀-ヿ一-鿿]")


# 영어로 너무 일반적인 이름: 특정 메뉴 하나로 단정하면 틀린다("fried rice" → 라이스, "salad" → 나물). 별칭에서 뺀다.
GENERIC_EN = {"fried rice", "salad", "noodle soup", "cold noodles", "chicken soup", "rice cake", "grilled fish", "braised chicken",
              "dumplings", "steamed rice", "noodles", "soup", "beef noodles", "pork noodles", "spicy noodles", "grilled beef"}


@lru_cache(maxsize=1)
def _alias_index() -> tuple[dict, dict]:
    cjk: dict[str, str] = {}
    latin: dict[str, str] = {}

    def add(alias: str, ko: str):
        if not alias or not ko:
            return
        n = data.norm(alias)
        if _CJK.search(n):
            if len(n) >= 2:
                cjk.setdefault(n, ko)
        else:
            low = re.sub(r"\s+", " ", alias.lower()).strip(" .")
            if len(low) >= 5 and low not in GENERIC_EN:
                latin.setdefault(low, ko)

    for r in data.load_menu800().values():
        for c in ("ko_name", "roman", "en_name", "ja_name", "zh_s_name", "zh_t_name"):
            add(r[c], r["ko_name"])
    for e in data.load_aihub().values():
        add(e["ko"], e["ko"])
        for nm in e["names"].values():
            add(nm, e["ko"])
    for e in data.load_recipes().values():
        add(e["name"], e["name"])
    return cjk, latin


# 재료 이름(돼지고기, 땅콩, 새우 ...)이 메뉴 이름으로도 존재한다. "잡채에 돼지고기가 들어감?" 에서 더 긴 '돼지고기'가
# 진짜 메뉴 '잡채'를 이기지 않도록, 다른 메뉴 후보가 있으면 재료 이름은 뒤로 미룬다.
INGREDIENT_ALIASES = {data.norm(w) for w in verify.VOCAB} | {w for w in verify._LATIN}


def _find_in(nq: str, ql: str) -> tuple[str | None, str, bool]:
    """정규화된 질문에서 가장 긴 별칭을 찾는다 -> (한국어 메뉴명, 별칭, CJK 여부). 재료 이름은 다른 후보가 없을 때만 고른다."""
    cjk, latin = _alias_index()
    found = [(len(a), a, ko, True) for a, ko in cjk.items() if a in nq]
    found += [(len(a), a, ko, False) for a, ko in latin.items()
              if a in ql and re.search(rf"(?<![a-z]){re.escape(a)}(?![a-z])", ql)]
    if not found:
        return None, "", True
    dishes = [f for f in found if f[1] not in INGREDIENT_ALIASES]
    _, alias, ko, is_cjk = max(dishes or found, key=lambda f: f[0])
    return ko, alias, is_cjk


def find_dish(question: str) -> str | None:
    return _find_in(data.norm(question), re.sub(r"\s+", " ", (question or "").lower()))[0]


def parse_extraction(out: str, question: str) -> str | None:
    """LLM 이 돌려준 '표준이름|원문표현' 을 검증한다. 원문표현이 실제 질문에 없으면(=LLM 이 지어낸 것) 버린다."""
    line = (out or "").strip().splitlines()[0].strip() if (out or "").strip() else ""
    if not line or line.upper().startswith("NONE") or "|" not in line:
        return None
    name, span = (x.strip() for x in line.split("|", 1))
    if len(data.norm(span)) < 2 or data.norm(span) not in data.norm(question) or not name:
        return None
    return name


def find_dishes(question: str, n: int = 2) -> list[str]:
    """질문 속 서로 다른 메뉴를 최대 n개 찾는다(비교 질문용). 찾은 별칭은 지우고 다시 찾는다."""
    nq, ql, out = data.norm(question), re.sub(r"\s+", " ", (question or "").lower()), []
    for _ in range(n + 2):
        ko, alias, is_cjk = _find_in(nq, ql)
        if not ko:
            break
        if is_cjk:
            nq = nq.replace(alias, " ", 1)
        else:
            ql = ql.replace(alias, " ", 1)
        if ko not in out:
            out.append(ko)
        if len(out) >= n:
            break
    return out


NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_QTY = re.compile(r"\s*(\d{1,2})\s*(개|인분|명|份|つ|個|x|×)?")


def find_orders(question: str, limit: int = 6) -> list[tuple[str, int]]:
    """주문 문장에서 (메뉴, 수량) 목록을 찾는다. 수량은 메뉴 이름 바로 뒤의 숫자(없으면 1)."""
    nq, ql, out = data.norm(question), re.sub(r"\s+", " ", (question or "").lower()), []
    for _ in range(limit):
        ko, alias, is_cjk = _find_in(nq, ql)
        if not ko:
            break
        text = nq if is_cjk else ql
        i = text.index(alias)
        m = _QTY.match(text[i + len(alias):])
        qty = max(1, min(20, int(m.group(1)))) if m else 1
        if not m and not is_cjk:                                         # 영어: "two bibimbap", "2 bibimbap"
            pre = re.search(r"(\d{1,2}|one|two|three|four|five)\s*(x|×)?\s*((servings?|portions?|orders?|plates?|bowls?)\s*(of\s*)?)?$", text[:i])
            if pre:
                qty = int(pre.group(1)) if pre.group(1).isdigit() else NUMW[pre.group(1)]
        text = text[:i] + " " * len(alias) + text[i + len(alias):]      # 위치가 어긋나지 않게 공백으로 덮는다
        nq, ql = (text, ql) if is_cjk else (nq, text)
        if ko not in [o[0] for o in out]:
            out.append((ko, qty, i))
    return [(k, q) for k, q, _ in sorted(out, key=lambda o: o[2])]


# ------------------------------------------------------------------ 그래프 구성
def _requests(question: str) -> list[str]:
    """주문 문장에 들어갈 표준 요청(물, 포장, 덜 맵게, 계산 ...)을 질문에서 찾는다."""
    found = [k for k, p in PAT_REQ.items() if p.search(question or "")]
    if "not_spicy" in found and "less_spicy" in found:
        found.remove("less_spicy")
    return [k for k in found if k in REQUESTS]


def _qty(question: str) -> int:
    m = re.search(r"(\d{1,2})\s*(개|인분|명|份|つ|個|x|×)?", question or "")
    return max(1, min(20, int(m.group(1)))) if m else 1


def _extractive_answer(state: State, docs: list[dict]) -> str:
    """LLM 없이 데이터 원문으로 답한다."""
    lang = state["lang"]
    parts = [d["text"] for d in docs[: 6 if state.get("intent") == "compare" else 3]]
    return "\n\n".join(parts) + "\n\n" + t("llm_off_note", lang)


def build_graph(llm=None, retriever_fn: Callable | None = None, memory: bool = False):
    """llm: LangChain 채팅 모델(invoke 가능) 또는 None(미연결 모드). retriever_fn: RAG 담당 검색 함수."""
    retrieve_fn = retriever_fn or default_retriever.retrieve

    def mark(state: State, name: str) -> list:
        return (state.get("trace") or []) + [name]

    # --- 노드 ---
    def n_classify(state: State):
        q = (state.get("question") or "").strip()
        if not q and not state.get("menu_name"):
            return {"intent": "empty", "trace": mark(state, "classify")}
        intent, name = classify_intent(q), "classify"
        if intent == "describe" and llm is not None and not is_plain_describe(q):
            # 규칙이 'describe' 로 떨어졌지만 평범한 설명 질문이 아니면(예: '이거 땅콩 못 먹어요') LLM 이 의도를 고른다.
            try:
                words = re.findall(r"[a-z_]+", ask_llm(llm, prompts.CLASSIFY_INTENT, q).lower())
                picked = words[0] if words else ""
            except Exception:                                  # noqa: BLE001
                picked = ""
            if picked in INTENTS:                              # 허용된 값만 받는다. 그 밖의 출력은 무시하고 규칙 결과를 쓴다
                intent, name = picked, "classify(llm)"
        return {"intent": intent, "retries": 0, "trace": mark(state, name)}

    def n_reply(state: State):
        """코드가 정해진 문구로 답하는 경우를 한 노드로 모은다: 빈 입력, 범위 밖, 미지원, 메뉴 불명, 근거 없음."""
        intent = state.get("intent")
        if intent == "empty":
            key, status = "empty_q", "empty"
        elif intent == "out_of_scope":
            key, status = "out_of_scope", "out_of_scope"
        elif intent == "unsupported":
            key, status = "unsupported", "no_data"
        elif state.get("ask_dish"):
            key, status = "which_dish", "need_dish"
        else:
            key, status = "no_data", "no_data"
        return {"answer": t(key, state["lang"]), "status": status, "sources": [], "trace": mark(state, "reply:" + key)}

    def n_extract(state: State):
        if state.get("intent") == "compare":
            dishes = find_dishes(state.get("question", ""))
            sel = state.get("menu_name")
            if sel and sel not in dishes:                      # "이거랑 비빔밥 차이" 처럼 선택한 메뉴가 한쪽일 때
                dishes = ([sel] + dishes)[:2]
            return {"dishes": dishes, "dish": dishes[0] if dishes else None, "trace": mark(state, "extract_dish")}
        mentioned = find_dish(state.get("question", ""))
        # Ingredient names can also be catalog dishes. They cannot replace a selected dish in an ingredient question.
        ingredient_only = bool(mentioned and data.norm(mentioned) in INGREDIENT_ALIASES and
                               (PAT_ING.search(state.get('question', '')) or PAT_REF.search(state.get('question', ''))))
        dish = (None if ingredient_only else mentioned) or state.get('menu_name')   # 질문에 메뉴 이름이 있으면 화면에서 고른 메뉴보다 우선
        excl = [] if dish else exclusions(state.get("question", ""))
        if excl:                                               # 조건 검색: 메뉴 이름 없이 '고기가 안 들어간 국물 요리'
            return {"dish": None, "excl": excl, "query": state.get("question", ""), "extract_tried": True,
                    "trace": mark(state, "extract_dish(excl)")}
        if not dish and state.get("last_dish") and PAT_REF.search(state.get("question", "")):
            dish = state["last_dish"]                          # 대화 기억: "그거 땅콩 들어갔어요?" → 직전 메뉴
            return {"dish": dish, "last_dish": dish, "query": dish, "trace": mark(state, "extract_dish(memory)")}
        if not dish and (ingredient_only or PAT_REF.search(state.get("question", ""))) and state.get("intent") != "order":
            return {"dish": None, "ask_dish": True, "trace": mark(state, "extract_dish(ask)")}   # "이거 뭐예요?" → 어느 메뉴인지 되묻기
        if state.get("intent") == "order" and not dish and _requests(state.get("question", "")):
            return {"dish": None, "query": "", "trace": mark(state, "extract_dish")}             # "물 주세요" 같은 요청만 있는 주문 문장
        if dish and state.get("intent") in ("ingredients", "describe", "spicy", "howto") and PAT_MULTI.search(state.get("question", "")):
            many = find_dishes(state.get("question", ""), 3)                                    # "비빔밥이랑 불고기 땅콩 들어가요?"
            if len(many) >= 2:
                return {"dishes": many, "dish": many[0], "last_dish": many[0], "trace": mark(state, "extract_dish(multi)")}
        if not dish and llm is not None:                      # 사전에 없으면 LLM이 표준 이름 추출 시도
            try:
                dish = parse_extraction(ask_llm(llm, prompts.EXTRACT_DISH, state["question"]), state["question"])
            except Exception:                                  # noqa: BLE001
                dish = None
            out = {"dish": dish, "query": dish or state.get("question", ""), "extract_tried": True,
                   "trace": mark(state, "extract_dish")}
            if dish:
                out["last_dish"] = dish
            return out
        out = {"dish": dish, "query": dish or state.get("question", ""), "trace": mark(state, "extract_dish")}
        if dish:
            out["last_dish"] = dish
        return out

    def n_name(state: State):
        """'영어로 뭐라고 해요?' — 800선·AI Hub 에 있는 5개 언어 표기를 코드가 그대로 보여 준다(LLM 미사용)."""
        lang, dish = state["lang"], state.get("dish")
        if not dish:
            return {"answer": t("which_dish", lang), "status": "need_dish", "sources": [], "trace": mark(state, "name")}
        m = data.find(dish)
        if m.kind == "none":
            return {"answer": t("no_data", lang), "status": "no_data", "sources": [], "trace": mark(state, "name")}
        lines = [t("name_head", lang, x=m.matched_name if m.kind == "exact" else dish)]
        for lg in LANGS:
            lines.append(f"- {LANG_LABEL[lg]}: {m.display_name(lg)}")
        return {"answer": "\n".join(lines), "status": "ok", "docs": [], "sources": [], "trace": mark(state, "name")}

    def n_order(state: State):
        lang = state["lang"]
        reqs = _requests(state.get("question", ""))
        if not state.get("dish") and not reqs:
            return {"answer": t("need_dish", lang), "status": "need_dish", "sources": [], "trace": mark(state, "order")}
        picked = (find_orders(state.get("question", "")) or [(state["dish"], _qty(state.get("question", "")))]) if state.get("dish") else []
        items = []
        for name, qty in picked:
            m = data.find(name)
            items.append({"ko": m.matched_name if m.kind == "exact" else name, "name": m.display_name(lang), "qty": qty, "note": ""})
        ko, tr = build_order(items, lang, state.get("restrictions") or [], reqs)
        ans = ko if lang == "ko" else f"{ko}\n\n— {tr.replace(chr(10), chr(10))}"
        return {"answer": ans, "status": "ok", "docs": [], "sources": [], "trace": mark(state, "order")}

    def n_spice_list(state: State):
        """메뉴 이름이 없는 맵기 질문: 스캔된 메뉴 전체의 맵기 정보를 코드가 정리한다(LLM 미사용)."""
        lang, items = state["lang"], state.get("menu_items") or []
        if not items:
            return {"answer": t("need_menu", lang), "status": "need_dish", "sources": [], "trace": mark(state, "spice_list")}
        found, unknown = [], []
        for name in items[:60]:
            m = data.find(name)
            kind, val = spice(m)
            label = m.display_name(lang)
            (found if kind != "unknown" else unknown).append(f"{label}" + (f" ({val}/3)" if kind == "level" else ""))
        lines = [t("spice_head", lang)]
        if found:
            lines.append(t("spice_li_found", lang, x=", ".join(found)))
        if unknown:
            lines.append(t("spice_li_unknown", lang, x=", ".join(unknown)))
        return {"answer": "\n".join(lines), "status": "ok", "sources": [], "trace": mark(state, "spice_list")}

    def n_compare(state: State):
        """비교: 두 메뉴를 각각 검색해 둘 다 근거가 있을 때만 답한다."""
        dishes = state.get("dishes") or []
        if len(dishes) == 1 and PAT_AND.search(state.get("question", "")):   # 한쪽은 데이터에 없는 이름 -> 비교 불가
            return {"answer": t("no_data", state["lang"]), "status": "no_data", "docs": [], "sources": [],
                    "relevant": False, "trace": mark(state, "compare")}
        if len(dishes) < 2:
            return {"answer": t("need_two", state["lang"]), "status": "need_dish", "docs": [], "sources": [],
                    "relevant": False, "trace": mark(state, "compare")}
        docs, ok = [], True
        for d in dishes[:2]:
            try:
                got = retrieve_fn(d, state["lang"], 3, None) or []
            except Exception:                                  # noqa: BLE001
                got = []
            if max((x["score"] for x in got), default=0.0) < THRESH:
                ok = False
            docs += [x for x in got if x["metadata"].get("matched") != "semantic" or data.norm(x["metadata"].get("menu_name", "")) == data.norm(d)]
        return {"docs": docs, "relevant": ok, "trace": mark(state, "compare")}

    def route_compare(state: State) -> str:
        if state.get("status") in ("need_dish", "no_data"):
            return "end"
        return "generate" if state.get("relevant") else "reply"

    def filter_semantic(state: State, docs: list) -> list:
        """의미 검색(벡터)으로만 찾은 문서를 정리한다.
        1) 이름이 정확히 같은 문서가 있으면 이웃 메뉴(다른 메뉴)는 문맥에서 뺀다.
        2) 나머지 의미 검색 문서는 LLM 이 질문과 관련 있는지 판단한다(LLM 이 없거나 실패하면 더 엄격한 점수 기준)."""
        sem = [d for d in docs if d["metadata"].get("matched") == "semantic"]
        if not sem:
            return docs
        base = [d for d in docs if d not in sem]
        dish = data.norm(state.get("dish") or "")
        if any(d["metadata"].get("matched") == "exact" for d in base):
            return base + [d for d in sem if dish and data.norm(d["metadata"].get("menu_name", "")) == dish]
        if dish and not any(d["metadata"].get("matched") in ("exact", "similar") for d in base):
            # 이름을 특정했는데 데이터에 그 이름이 없다: 이름이 같은 의미 검색 결과만 쓰고, 비슷한 다른 메뉴로 대신 답하지 않는다.
            sem = [d for d in sem if data.norm(d["metadata"].get("menu_name", "")) == dish]
            if not sem:
                return base
        # RAG 파이프라인의 재정렬(rerank, 0~100)을 이미 통과한 문서는 같은 판정을 LLM 으로 반복하지 않는다.
        ranked = [d for d in sem if d["metadata"].get("reranked")]
        rest = [d for d in sem if not d["metadata"].get("reranked")]
        keep = [d for d in rest if d["score"] >= SEM_STRICT]
        if llm is not None and rest:
            try:
                out = ask_llm(llm, prompts.GRADE_SYSTEM, prompts.grade_prompt(state.get("question", ""), rest[:5]))
                nums = {int(x) for x in re.findall(r"\d+", out)} if "NONE" not in out.upper() else set()
                # LLM 이 관련 있다고 확인한 문서는 벡터 거리 점수가 낮아도(0.4 이상) 기준 점수로 인정한다
                keep = [{**d, "score": max(d["score"], THRESH)}
                        for i, d in enumerate(rest[:5], 1) if i in nums and d["score"] >= 0.4]
            except Exception:                                  # noqa: BLE001
                pass
        return base + ranked + keep

    def n_search(state: State):
        """검색 + 점수 판정. 근거가 부족하고 LLM 이름 추출을 아직 안 했다면 한 번 다시 추출해 재검색한다."""
        trace, query, retries = list(state.get("trace") or []), state["query"], state.get("retries", 0)
        while True:
            try:
                docs = retrieve_fn(query, state["lang"], 40 if state.get("excl") else 5, None) or []  # 조건 검색은 후보를 넉넉히
            except Exception:                                  # noqa: BLE001  검색 실패는 '결과 없음'으로 처리
                docs = []
            trace.append("retrieve")
            if state.get("excl"):                              # 재료 목록으로 '없음'이 확인된 메뉴만 남긴다(코드 판정)
                docs = [d for d in docs if lacks_all(data.find(d["metadata"].get("menu_name", "")), state["excl"])]
            docs = filter_semantic(state, docs)
            top = max((d["score"] for d in docs), default=0.0)
            trace.append(f"grade({top:.2f})")
            relevant = top >= THRESH
            # 이름 추출을 이미 LLM 으로 시도했다면 같은 호출을 반복하지 않는다
            if relevant or llm is None or retries >= MAX_RETRY or state.get("extract_tried"):
                return {"docs": docs, "relevant": relevant, "query": query, "retries": retries, "trace": trace}
            try:
                query = parse_extraction(ask_llm(llm, prompts.EXTRACT_DISH, state["question"]), state["question"]) or query
            except Exception:                                  # noqa: BLE001
                pass
            retries += 1
            trace.append("rewrite")

    def route_search(state: State) -> str:
        return "generate" if state.get("relevant") else "reply"

    def n_generate(state: State):
        docs = [d for d in state["docs"] if d["score"] >= THRESH]
        status = "ok"
        if state.get("excl"):                                  # 조건 검색 답변은 코드가 만든다(LLM 이 '없음'을 단정하지 못하게)
            names = []
            for d in docs:
                n = data.find(d["metadata"].get("menu_name", "")).display_name(state["lang"])
                if n not in names:
                    names.append(n)
            return {"answer": t("excl_list", state["lang"], x=", ".join(names[:6])), "status": "ok", "docs": docs,
                    "trace": mark(state, "generate(excl)")}
        if llm is None:
            answer, status = _extractive_answer(state, docs), "llm_fallback"
        else:
            try:
                answer = ask_llm(llm, prompts.system_prompt(state["intent"], state["lang"]),
                                 prompts.user_prompt(state.get("question") or state.get("dish", ""), docs))
                if not answer:
                    raise ValueError("empty")
                bad = verify.unsupported(answer, docs, state.get("question", ""))
                if bad:                                        # 근거에 없는 재료를 말하면 원문 기반 답으로 대체
                    return {"answer": _extractive_answer(state, docs), "status": "verify_fallback", "docs": docs,
                            "trace": mark(state, "generate") + [f"verify_fail({','.join(bad[:3])})"]}
            except Exception:                                # noqa: BLE001
                answer, status = _extractive_answer(state, docs), "llm_fallback"
        return {"answer": answer, "status": status, "docs": docs, "trace": mark(state, "generate")}

    def n_finalize(state: State):
        lang, answer = state["lang"], state.get("answer", "")
        docs = state.get("docs") or []
        sources = [{"source": d["source"], "menu_name": d["metadata"].get("menu_name"),
                    "matched": d["metadata"].get("matched"), "score": d["score"]} for d in docs]
        notes = []
        sim = next((d for d in docs if d["metadata"].get("matched") == "similar"), None)
        if not sim and state.get("dish"):                       # 의미 검색으로만 찾은 경우도 어느 메뉴 기준인지 표시
            sim = next((d for d in docs if d["metadata"].get("matched") == "semantic"
                        and data.norm(d["metadata"].get("menu_name", "")) != data.norm(state["dish"])), None)
        if sim:                                                # 비슷한 메뉴 기준임을 코드가 항상 표시
            notes.append(t("similar_note", lang, x=sim["metadata"].get("menu_name", "")))
        dish = state.get("dish")
        many = state.get("dishes") or []
        if state["intent"] in ("ingredients", "describe") and dish and state.get("restrictions"):
            for dn in (many if len(many) >= 2 else [dish]):    # 메뉴가 여럿이면 메뉴마다 검사 결과를 붙인다
                m = data.find(dn)
                lines = [f"[{m.display_name(lang)}]"] if len(many) >= 2 else []
                for k, st_, hits in check(m, state["restrictions"]):
                    x = restr_name(k, lang)
                    lines.append(t("restr_found", lang, x=x, w=", ".join(hits)) if st_ == "found"
                                 else t("restr_none", lang, x=x) if st_ == "none" else t("restr_unknown", lang, x=x))
                notes.append("\n".join(lines))
        if state["intent"] == "spicy" and dish:
            kind, val = spice(data.find(dish))
            notes.append(t("spice_level", lang, n=val) if kind == "level" else
                         t("spice_found", lang, w=", ".join(val)) if kind == "found" else t("spice_unknown", lang))
        if state.get("excl") and docs:
            notes.append(t("excl_note", lang, x="/".join(state["excl"][:2])))
        if state["intent"] == "howto":
            notes.append(t("howto_note", lang))
        if PAT_RECIPE.search(state.get("question", "")):
            notes.append(t("recipe_note", lang))
        if state["intent"] == "ingredients":
            notes.append(t("reminder", lang))
        if notes:
            answer = answer + "\n\n" + "\n".join(notes)
        return {"answer": answer, "sources": sources, "trace": mark(state, "finalize")}

    def n_code(state: State):
        """LLM 없이 코드가 답을 만드는 질문을 한 노드로 모은다: 주문(order), 이름 표기(name), 맵기 목록(spice_list)."""
        if state.get("intent") == "order":
            return n_order(state)
        if state.get("intent") == "name":
            return n_name(state)
        return n_spice_list(state)

    def route_code(state: State) -> str:
        return "finalize" if state.get("intent") == "order" else "end"   # 주문만 식이 제한 안내 후처리를 거친다

    # --- 연결 ---
    g = StateGraph(State)
    for name, fn in [("classify", n_classify), ("extract_dish", n_extract), ("reply", n_reply), ("code", n_code),
                     ("compare", n_compare), ("search", n_search), ("generate", n_generate),
                     ("finalize", n_finalize)]:
        g.add_node(name, fn)
    g.add_edge(START, "classify")
    g.add_conditional_edges("classify", lambda s: "reply" if s["intent"] in ("out_of_scope", "empty", "unsupported") else "extract_dish",
                            {"reply": "reply", "extract_dish": "extract_dish"})

    def route_extract(s: State) -> str:
        if s.get("ask_dish"):
            return "reply"                                     # 메뉴를 알 수 없음 -> 되묻기
        if s["intent"] == "spicy" and not s.get("dish"):
            # '매운 닭 요리 알려줘' 처럼 재료·음식 종류가 있으면 스캔 메뉴의 맵기 목록이 아니라 검색(조건 검색)으로 보낸다
            return "search" if has_food_cue(s.get("question", "")) else "code"
        if len(s.get("dishes") or []) >= 2 and s["intent"] != "order":
            return "compare"                                   # 한 질문에 메뉴가 여럿이면 메뉴별로 따로 검색
        return {"order": "code", "compare": "compare", "name": "code"}.get(s["intent"], "search")

    g.add_conditional_edges("extract_dish", route_extract,
                            {"code": "code", "compare": "compare", "search": "search", "reply": "reply"})
    g.add_conditional_edges("code", route_code, {"finalize": "finalize", "end": END})
    g.add_conditional_edges("compare", route_compare, {"generate": "generate", "reply": "reply", "end": END})
    g.add_conditional_edges("search", route_search, {"generate": "generate", "reply": "reply"})
    g.add_edge("generate", "finalize")
    for end_node in ("reply", "finalize"):
        g.add_edge(end_node, END)
    return g.compile(checkpointer=MemorySaver() if memory else None)   # memory=True 일 때만 대화 기억(thread_id 필요)


_cache: dict = {}


def run(graph, question: str, lang: str = "ko", menu_name: str | None = None, restrictions: list | None = None,
        menu_items: list | None = None, thread_id: str | None = None, last_dish: str | None = None) -> dict:
    """컴파일된 그래프를 한 번 실행하고 최종 상태 전체를 돌려준다. last_dish 는 직전 대화에서 다룬 메뉴(이미 알 때만 넘긴다)."""
    if lang not in LANGS:
        lang = "en"
    question = (question or "")[:500]                          # 너무 긴 입력은 잘라 비용·지연을 막는다
    # 턴마다 초기화할 값(체크포인터가 이전 턴 값을 들고 있으므로). last_dish 만 대화 사이에 유지한다.
    fresh = {"question": question, "menu_name": menu_name, "lang": lang, "restrictions": restrictions or [],
             "menu_items": menu_items or [], "trace": [], "dish": None, "dishes": [], "docs": [], "query": "",
             "relevant": False, "excl": [], "ask_dish": False, "retries": 0, "extract_tried": False, "answer": "", "status": "", "sources": []}
    if last_dish:
        fresh["last_dish"] = last_dish
    return graph.invoke(fresh, {"configurable": {"thread_id": thread_id or uuid.uuid4().hex}})


def ask(question: str, lang: str = "ko", menu_name: str | None = None, restrictions: list | None = None,
        llm="default", retriever_fn: Callable | None = None, menu_items: list | None = None,
        thread_id: str | None = None, last_dish: str | None = None) -> dict:
    """화면/테스트에서 부르는 진입점. llm='default'면 .env 설정으로 만들고, None이면 LLM 미연결 모드.
    thread_id 를 같은 값으로 계속 넘기면 직전 메뉴를 기억해 "그거 매워요?" 같은 후속 질문을 이해한다."""
    key = ("default", id(retriever_fn)) if llm == "default" else (id(llm), id(retriever_fn))
    if key not in _cache:
        _cache[key] = (build_graph(get_llm() if llm == "default" else llm, retriever_fn, memory=True), llm, retriever_fn)  # llm 참조 유지(id 재사용 방지)
    out = run(_cache[key][0], question, lang, menu_name, restrictions, menu_items, thread_id, last_dish)
    return {k: out.get(k) for k in ("answer", "status", "intent", "dish", "sources", "trace", "docs")}


def mermaid() -> str:
    """워크플로우 다이어그램(Mermaid) — 문서/발표용."""
    return build_graph(None).get_graph().draw_mermaid()
