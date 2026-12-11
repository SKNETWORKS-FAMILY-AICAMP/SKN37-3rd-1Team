"""탐색형 질문: '국물 요리 뭐 있어요?', '닭 들어간 안 매운 거', '고기 안 들어간 거'.

요리 하나가 아니라 '조건에 맞는 요리 목록'을 묻는 질문을 다룬다.
  1. 질문에서 조건(음식 종류·넣을 재료·뺄 재료·맵기)을 규칙으로 읽는다(LLM 미사용).
  2. 800선의 요리 분류 칸과 재료 목록으로 코드가 요리를 고른다. 메뉴판을 스캔했으면 그 메뉴 안에서 먼저 고른다.
  3. '없음'은 재료 목록으로 확인된 요리만 인정하고, 맵기는 '매운 재료 기록이 없음'으로만 말한다(안전 단정 금지).
규칙으로 조건을 읽지 못한 질문(예: '해장에 좋은 거')은 그래프가 RAG 의미 검색으로 넘긴다.
"""
from __future__ import annotations

import re
from functools import lru_cache

from . import data, verify
from .check import check, spice
from .i18n import t

# 음식 종류: 질문 낱말 -> 800선 분류(category 앞부분)
CATS = {
    "soup": (re.compile(r"국물|찌개|전골|국밥|탕\s*(요리|종류|류)|국\s*(요리|종류|류)|\bsoups?\b|\bstews?\b|broth|hot\s*pot|スープ|汁物|鍋|チゲ|汤|湯|锅", re.I),
             ("국", "탕", "찌개", "전골")),
    "noodle": (re.compile(r"국수|냉면|라면|면\s*(요리|종류|류)|면류|noodles?|麺|ラーメン|面条|面食|麵", re.I), ("면",)),
    "rice": (re.compile(r"밥\s*(요리|종류|류)|덮밥|볶음밥|rice\s*(dish|bowl)e?s?|ご飯|丼|米饭|飯類|饭", re.I), ("밥",)),
    "grill": (re.compile(r"구이|바비큐|\bbbq\b|barbecue|grill|焼肉|焼き|烤", re.I), ("구이", "적·산적")),
    "pancake": (re.compile(r"부침|파전|전\s*(요리|종류|류)|pancakes?|チヂミ|煎饼|煎餅", re.I), ("전",)),
    "dumpling": (re.compile(r"만두|dumplings?|餃子|饺子", re.I), ("만두",)),
    "porridge": (re.compile(r"죽\s*(요리|종류|류)|porridge|お粥|粥", re.I), ("죽",)),
    "braised": (re.compile(r"찜\s*(요리|종류|류)|braised|蒸し|炖|燉", re.I), ("찜", "조림")),
    "stirfry": (re.compile(r"볶음\s*(요리|종류|류)|stir[- ]?fr|炒め|炒菜", re.I), ("볶음",)),
}

# 재료: 질문 낱말 -> 요리 이름·재료 목록에서 찾을 한국어 낱말
MEAT = ["고기", "소고기", "쇠고기", "돼지", "닭", "오리", "양고기", "갈비", "삼겹", "목살", "베이컨", "햄", "소시지",
        "차돌", "사골", "곱창", "순대", "족발", "보쌈", "불고기", "육포"]
# 한 글자 '게'·'굴' 은 설명문의 '얇게', '맛있게', '굴려' 에 걸리므로 구체적인 낱말만 쓴다
SEAFOOD = ["해물", "해산물", "새우", "오징어", "낙지", "문어", "조개", "전복", "생선", "홍합", "바지락", "꽃게", "대게", "게장", "게살",
           "생굴", "굴국", "굴전", "굴밥", "굴회", "굴젓", "굴무침", "굴보쌈", "석굴", "굴소스",
           "명태", "동태", "황태", "고등어", "갈치", "연어", "참치", "멸치", "어묵", "장어", "대구", "가자미", "꼬막", "주꾸미"]
FOODS = {
    "chicken": (re.compile(r"닭|치킨|chicken|鶏|チキン|鸡|雞", re.I), ["닭"]),
    "beef": (re.compile(r"소고기|쇠고기|한우|\bbeef|牛肉", re.I), ["소고기", "쇠고기", "한우", "차돌", "사골", "불고기"]),
    "pork": (re.compile(r"돼지|삼겹|\bpork|豚|猪肉|豬肉", re.I), ["돼지", "삼겹", "목살", "족발", "보쌈"]),
    "meat": (re.compile(r"(?<![물])고기|\bmeat\b|肉(?!汁)", re.I), MEAT),
    "seafood": (re.compile(r"해물|해산물|생선|물고기|seafood|\bfish\b|海鮮|海鲜|魚|鱼", re.I), SEAFOOD),
    "tofu": (re.compile(r"두부|tofu|豆腐", re.I), ["두부"]),
    "kimchi": (re.compile(r"김치|kimchi|キムチ|泡菜|辛奇", re.I), ["김치"]),
    "tteok": (re.compile(r"떡(?!볶)|rice\s*cakes?|tteok|餅|年糕", re.I), ["떡"]),
    "egg": (re.compile(r"계란|달걀|\beggs?\b|卵|鸡蛋|雞蛋", re.I), ["계란", "달걀"]),
    "mushroom": (re.compile(r"버섯|mushrooms?|きのこ|蘑菇", re.I), ["버섯"]),
}
ING_WORDS = set(w for w in verify.EXTRA if len(w) >= 2) | {
    "고구마", "콩나물", "숙주", "시금치", "가지", "애호박", "호박", "배추", "오이", "부추", "연근", "우엉", "당면", "순두부", "어묵",
    "옥수수", "고사리", "도라지", "더덕", "인삼", "대추", "밤", "잣", "깻잎", "미나리", "쑥", "냉이", "달래", "메밀", "녹두", "팥", "콩"}
ING_WORDS = {w for w in ING_WORDS if len(w) >= 2}
SYN = {"계란": ("계란", "달걀"), "달걀": ("계란", "달걀"), "소고기": ("소고기", "쇠고기"), "쇠고기": ("소고기", "쇠고기")}
_ING_KO = re.compile(r"([가-힣]{2,6}?)\s*(?:이|가|을|를|은|는|도)?\s*(?:들어간|들어가는|들어\s*간|넣은|든|있는|빼고|뺀|없는|안\s*들어|안\s*넣|들어가지|넣지|말고|요리|음식|메뉴)")
GENERIC_MEAT = re.compile(r"(?<![소쇠닭지리양물])고기")
VEG = re.compile(r"채식|비건|vegetarian|vegan|ベジタリアン|素食", re.I)
MILD = re.compile(r"안\s*매운|안\s*맵|맵지\s*않|not\s*spicy|non[- ]?spicy|\bmild\b|辛くない|不辣", re.I)
SPICY = re.compile(r"매운|매콤|얼큰|칼칼|spicy|\bhot\b(?!\s*pot)|\bred\b|빨간|辛い|辣", re.I)
KIDS = re.compile(r"아이|아기|어린이|애들|\bkids?\b|child|子供|子ども|孩子|小孩", re.I)
# 뺄 재료 표시: '빼고·없는·못 먹어요·알레르기' 가 있으면 앞에서 찾은 재료를 '빼는 것'으로 본다
# 부정 표현 [2026-12-11 보강]. 재료 '뒤'에 오는 말(한국어·일본어·'pork-free')과 '앞'에 오는 말(영어·중국어)을 나눠
# 부정 표현이 붙은 재료만 뺀다: '돼지고기 빼고 고기 요리' -> 돼지고기만 빼고 고기는 넣을 조건으로 남긴다.
NEG_AFTER = re.compile(r"빼고|빼\s*주|빼\s*줘|뺀|없는|없이|말고|제외|안\s*들어|안\s*든|안\s*넣|들어가지\s*않|들어\s*있지\s*않|넣지\s*않|"
                       r"쓰지\s*않|못\s*먹|안\s*먹|먹으면\s*안|알레르기|알러지|"
                       r"抜き|抜いた|抜いて|なし|無し|入っていない|入ってない|入っていません|入ってません|使っていない|使ってない|使わない|"
                       r"以外|食べられない|食べません|アレルギー|过敏|過敏|"
                       r"-?\s*free\b|\ballerg", re.I)
NEG_BEFORE = re.compile(r"\bwithout\b|\bno\b|\bexcept\b|\bnot\s+contain|\bnot\s+have|n'?t\s+(?:contain|have|include|use|eat|want)|"
                        r"\bcannot\s+eat|\bfree\s+of|\ballergic\s+to|\bother\s+than|\bexcluding|\bavoid|"
                        r"不含|不加|不放|不要|没有|沒有|除了|不能吃|不吃|别放|別放|无|無", re.I)
WITHOUT = re.compile(NEG_AFTER.pattern + "|" + NEG_BEFORE.pattern, re.I)
# 재료와 부정 표현 사이에 올 수 있는 말(조사·관사)과, 같이 묶이는 재료 사이의 말(랑·와·and·、)
_GAP_AFTER = re.compile(r"^[\s,]*(?:이|가|은|는|을|를|도|만|が|を|の|は|も|이랑|랑)?[\s]*$")
_GAP_BEFORE = re.compile(r"^[\s\-]*(?:any|the|a|an|eating|使用|加)?[\s]*$", re.I)
_JOIN = re.compile(r"^[\s,、/]*(?:이랑|랑|와|과|하고|및|이나|나|と|や|和|跟|与|與|及|and|or)?[\s,、/]*$", re.I)
# 목록을 묻는 말
LIST = re.compile(r"뭐\s*(가\s*)?있|뭐뭐|어떤\s*(게|것|거|요리|음식|메뉴)|(요리|음식|메뉴|거|것|게)\s*(는|가|좀|들)?\s*(뭐\s*)?(있|없)|"
                  r"종류|목록|(요리|음식|메뉴)\s*(좀\s*)?(알려|추천|보여)|추천|뭐\s*먹|먹을\s*만한|먹을만한|"
                  r"what\s+(dishes|food|foods|kinds?|options)|\bany\b.*\b(dishes|food)|\bdishes\b|\boptions\b|something|anything|"
                  r"recommend|suggest|what should (i|we) (eat|order|get|have)|what\s+\w+(\s+\w+)?\s+(do you have|are there|is there|can i (eat|get|order))|"
                  r"(do you have|are there|is there) any|\b(what|which)\b[^?]*\b(soups?|stews?|noodles?|dishes|foods?|meals?|menus?)\b|\bavailable\b|おすすめ|何がある|何が?ありますか|ありますか|どんな|有什么|有什麼|有甚麼|有哪些|什么菜|什麼菜|推荐|推薦|吃什么|吃什麼|"
                  r"有.{0,12}(菜|料理|饭|飯|汤|湯|面|麵)\s*(吗|嗎|么|麼)|(菜|料理)\s*(吗|嗎)", re.I)   # '有不加猪肉的菜吗？' [2026-12-11]
VAGUE = re.compile(r"뭐\s*먹|뭘\s*먹|추천|배고|what should (i|we) (eat|order|get|have)|recommend|suggest|おすすめ|何を食べ|推荐|推薦|吃什么", re.I)
SKIP_CATS = ("장아찌", "젓갈", "장", "상차림", "음청류", "한과", "김치", "생채", "숙채")   # 반찬·양념·음료는 기본 목록에서 뺀다

LABEL = {  # 조건 표시용 (ko, en, ja, zh_s, zh_t)
    "soup": ("국물 요리", "soups & stews", "スープ・鍋", "汤类", "湯類"),
    "noodle": ("면 요리", "noodles", "麺料理", "面食", "麵食"),
    "rice": ("밥 요리", "rice dishes", "ご飯もの", "饭类", "飯類"),
    "grill": ("구이", "grilled dishes", "焼き物", "烤菜", "烤菜"),
    "pancake": ("전", "Korean pancakes", "チヂミ", "煎饼", "煎餅"),
    "dumpling": ("만두", "dumplings", "餃子", "饺子", "餃子"),
    "porridge": ("죽", "porridge", "お粥", "粥", "粥"),
    "braised": ("찜·조림", "braised dishes", "蒸し・煮物", "炖菜", "燉菜"),
    "stirfry": ("볶음", "stir-fried dishes", "炒め物", "炒菜", "炒菜"),
    "chicken": ("닭", "chicken", "鶏肉", "鸡肉", "雞肉"),
    "beef": ("소고기", "beef", "牛肉", "牛肉", "牛肉"),
    "pork": ("돼지고기", "pork", "豚肉", "猪肉", "豬肉"),
    "meat": ("고기", "meat", "肉", "肉", "肉"),
    "seafood": ("해산물", "seafood", "海鮮", "海鲜", "海鮮"),
    "tofu": ("두부", "tofu", "豆腐", "豆腐", "豆腐"),
    "kimchi": ("김치", "kimchi", "キムチ", "泡菜", "泡菜"),
    "tteok": ("떡", "rice cake", "餅", "年糕", "年糕"),
    "egg": ("계란", "egg", "卵", "鸡蛋", "雞蛋"),
    "mushroom": ("버섯", "mushroom", "きのこ", "蘑菇", "蘑菇"),
    "mild": ("안 매운", "not spicy", "辛くない", "不辣", "不辣"),
    "spicy": ("매운", "spicy", "辛い", "辣", "辣"),
    "veg": ("고기·해산물 없음", "no meat or seafood", "肉・魚介なし", "无肉无海鲜", "無肉無海鮮"),
    "without": ("{x} 없음", "no {x}", "{x}なし", "不含{x}", "不含{x}"),
    "with": ("{x} 들어간", "with {x}", "{x}入り", "含{x}", "含{x}"),
}
_LI = ("ko", "en", "ja", "zh_s", "zh_t")


def _lab(key: str, lang: str, **kw) -> str:
    s = LABEL[key][_LI.index(lang)]
    return s.format(**kw) if kw else s


@lru_cache(maxsize=1)
def dish_words() -> frozenset:
    """재료 낱말 목록에도 있는 요리 이름(칼국수·만두·순대·족발·보쌈·수제비·육회). 양념(간장·된장)은 뺀다.
    '칼국수 있어요?'에는 이름에 칼국수가 들어간 요리(칼국수·바지락칼국수…)를 보여 준다 [2026-12-11]."""
    vocab = {data.norm(w) for w in verify.VOCAB}
    return frozenset(r["ko_name"] for r in data.load_menu800().values()
                     if data.norm(r["ko_name"]) in vocab and (r.get("category") or "").split(" ")[0] not in SKIP_CATS)


def _mentions(q: str) -> list:
    """질문 속 재료 언급 [(시작, 끝, ('food'|'extra', 키))] 위치 순."""
    out = []
    for k, (p, _) in FOODS.items():
        for m in p.finditer(q):
            end = m.end()
            if k in ("chicken", "beef", "pork"):                # '돼지'+'고기', '豚'+'肉'은 한 낱말로 본다
                tail = re.match(r"\s?고기|肉", q[end:])
                end += tail.end() if tail else 0
            out.append((m.start(), end, ("food", k)))
    # '돼지고기'의 '고기', '豚肉'의 '肉'처럼 다른 고기 낱말의 일부인 '고기'는 따로 세지 않는다
    others = [(a, b) for a, b, (_, k) in out if k in ("chicken", "beef", "pork")]
    out = [x for x in out if not (x[2][1] == "meat" and (any(a <= x[0] < b or a < x[1] <= b for a, b in others)
                                                       or (q[x[0]:x[1]] == "고기" and not GENERIC_MEAT.match(q, x[0]))))]
    covered = lambda w: any(FOODS[k][0].search(w) for k in FOODS)       # 이미 FOODS 로 읽힌 재료는 다시 세지 않는다
    for w in dict.fromkeys(_ING_KO.findall(q)):
        if w in ING_WORDS and not covered(w):
            out += [(m.start(), m.end(), ("extra", w)) for m in re.finditer(re.escape(w), q)]
    for lat, ko in verify._LATIN.items():
        if ko in ING_WORDS and not covered(ko):
            out += [(m.start(), m.end(), ("extra", ko)) for m in re.finditer(rf"\b{re.escape(lat)}(e?s)?\b", q, re.I)]
    return sorted(out)


def _negated(q: str, ms: list) -> set:
    """부정 표현이 붙은 재료 언급의 번호. '돼지고기랑 소고기 빼고'처럼 이어진 재료는 같이 뺀다."""
    groups, cur = [], []
    for i, (a, b, _) in enumerate(ms):
        if cur and _JOIN.match(q[ms[cur[-1]][1]:a]):
            cur.append(i)
        else:
            if cur:
                groups.append(cur)
            cur = [i]
    if cur:
        groups.append(cur)
    neg = set()
    for g in groups:
        start, end = ms[g[0]][0], ms[g[-1]][1]
        after = next((m for m in NEG_AFTER.finditer(q, end) if _GAP_AFTER.match(q[end:m.start()])), None)
        before = any(_GAP_BEFORE.match(q[m.end():start]) for m in NEG_BEFORE.finditer(q, 0, start))
        if after or before:
            neg.update(g)
    return neg


def parse_wish(question: str) -> dict:
    """질문 -> 조건. {'cats': [...], 'foods': [...], 'avoid': [...], 'mild': bool, 'spicy': bool, 'veg': bool, 'kids': bool}
    [2026-12-11] 부정 표현은 그 표현이 붙은 재료에만 적용한다. 붙은 재료를 못 찾았는데 부정 표현이 있으면
    (예전처럼) 언급된 재료를 모두 뺀다: 잘못 알아들을 때 '들어간 요리'를 보여 주는 것보다 안전하다."""
    q = question or ""
    cats = [k for k, (p, _) in CATS.items() if p.search(q)]
    ms = _mentions(q)
    neg = _negated(q, ms)
    if not neg and WITHOUT.search(q):
        neg = set(range(len(ms)))
    keep = lambda kind, idx: list(dict.fromkeys(ms[i][2][1] for i in range(len(ms)) if ms[i][2][0] == kind and (i in neg) == idx))
    avoid, extra_avoid = keep("food", True), keep("extra", True)
    foods = [k for k in keep("food", False) if k not in avoid]
    extra = [k for k in keep("extra", False) if k not in extra_avoid]
    kids = bool(KIDS.search(q))
    mild = bool(MILD.search(q)) or kids
    names = [n for n in dish_words() if n in data.norm(q)]
    return {"cats": cats, "foods": foods, "avoid": avoid, "extra": extra, "extra_avoid": extra_avoid, "names": names,
            "mild": mild, "spicy": bool(SPICY.search(q)) and not mild, "veg": bool(VEG.search(q)), "kids": kids}


def has_conditions(w: dict) -> bool:
    return bool(w.get("names") or w["cats"] or w["foods"] or w["avoid"] or w.get("extra") or w.get("extra_avoid") or w["mild"] or w["spicy"] or w["veg"])


def wants_list(question: str) -> bool:
    return bool(LIST.search(question or ""))


def is_vague(question: str) -> bool:
    return bool(VAGUE.search(question or ""))


def _text(m: data.Match) -> tuple[str, bool]:
    text, has_list = data.ingredient_text(m)
    return f"{m.matched_name or m.query} {text}", has_list


def _ing_text(m: data.Match) -> str:
    """요리 이름을 뺀 재료 근거: AI Hub 재료 목록, 레시피 재료, 800선 설명문(설명 속 요리 이름은 지운다).
    '떡갈비'(떡 없음), '김치빈대떡'(녹두전)처럼 이름에만 재료 낱말이 있는 요리가 걸리지 않게 한다."""
    name = m.matched_name or m.query
    parts = []
    if m.aihub and m.aihub["has_ingredients"]:
        parts += m.aihub["ingredients"]["ko"]
    if m.recipe and m.recipe["parts"]:
        parts.append(m.recipe["parts"])
    if m.menu800:
        parts.append((m.menu800.get("ko_desc") or "").replace(name, " "))
    return " ".join(parts)


# --- 주재료 판정 [2026-12-11] -------------------------------------------------------------
# '고구마 요리'를 물으면 고구마가 주인공인 요리(고구마맛탕)를 보여 주고, 곁들여 들어갈 뿐인 요리(닭갈비)는 보여 주지 않는다.
# 등급: 0 이름(이름에 있고 재료 근거에도 있음: 감자탕·떡국) / 1 분류(800선 분류가 그 재료: 감자떡·송편은 '떡')
#       2 설명 첫머리(설명이 그 재료로 시작: 보쌈·수육·삼계탕) / 3 곁들임(재료 근거에만 있음) / 4 없음
CAT_WORD = {"떡": "떡"}                                       # 재료 낱말 -> 800선 분류 이름
LEAD = 12                                                    # 설명 첫머리로 보는 글자 수
DERIV = re.compile(r"\s*(?:물|녹말|가루|전분|즙|기름)")       # '달걀물'·'고구마 녹말'처럼 가공해 조금 쓰는 경우는 주재료 아님


def _cat(m: data.Match) -> str:
    return (m.category() or "").split(" ")[0]


def _group_tier(m: data.Match, group: list) -> int:
    name = m.matched_name or m.query
    in_ing = any(x in _ing_text(m) for x in group)
    by_cat = any(CAT_WORD.get(x) == _cat(m) for x in group)
    if any(x in name for x in group) and (in_ing or by_cat):
        return 0
    if by_cat:
        return 1
    desc = ((m.menu800 or {}).get("ko_desc") or "").replace(name, " ").strip()
    for x in group:
        i = desc.find(x)
        if 0 <= i < LEAD and not DERIV.match(desc[i + len(x):]):
            return 2
    return 3 if in_ing else 4


def _tier(m: data.Match, w: dict) -> int:
    """넣을 재료가 모두 있어야 하고(4 가 하나라도 있으면 4), 그중 하나라도 주재료면 그 등급."""
    groups = _include_words(w)
    if not groups:
        return 0
    tiers = [_group_tier(m, g) for g in groups]
    return 4 if max(tiers) == 4 else min(tiers)


def _include_words(w: dict) -> list:
    """넣을 재료별 찾을 낱말 묶음 [[...], [...]] (묶음마다 하나 이상 있어야 한다)."""
    return [FOODS[k][1] for k in w["foods"]] + [list(SYN.get(x, (x,))) for x in w.get("extra", [])]


def _fits(m: data.Match, w: dict, restrictions: list) -> bool:
    if w.get("names") and not any(n in (m.matched_name or m.query) for n in w["names"]):
        return False                                           # '칼국수 있어요?' -> 이름에 칼국수가 든 요리만
    cat = (m.category() or "").split(" ")[0]
    if w["cats"]:
        allowed = {c for k in w["cats"] for c in CATS[k][1]}
        if cat not in allowed:
            return False
    elif cat in SKIP_CATS:
        return False
    text, has_list = _text(m)
    if (w["foods"] or w.get("extra")) and _tier(m, w) == 4:
        return False                                           # 재료 근거(또는 분류)에 없으면 이름에 있어도 고르지 않는다(떡갈비)
    avoid = ([x for k in w["avoid"] for x in FOODS[k][1]] + [y for x in w.get("extra_avoid", []) for y in SYN.get(x, (x,))]
             + (MEAT + SEAFOOD if w["veg"] else []))
    if avoid and (not has_list or any(x in text for x in avoid)):
        return False                                           # '없음'은 재료 목록으로 확인된 요리만
    if set(w["avoid"]) & {"pork", "beef", "chicken"} and GENERIC_MEAT.search(text):
        return False                                           # '고기'라고만 적힌 요리는 어떤 고기인지 몰라 뺀다(보수적으로)
    if w["mild"] or w["spicy"]:
        kind, val = spice(m)
        if w["mild"] and (kind != "unknown" or "김치" in text):
            return False                                       # 김치 요리는 매운 기록이 없어도 '안 매운' 목록에서 뺀다
        if w["spicy"] and kind == "unknown":
            return False
    if restrictions and any(st == "found" for _, st, _ in check(m, restrictions)):
        return False                                           # 사용자가 설정한 알레르기·식이 제한과 겹치는 기록이 있으면 뺀다
    return True


@lru_cache(maxsize=1)
def _pool() -> tuple:
    """800선 전체를 한 번만 조회해 둔다(질문마다 800번 다시 찾지 않도록)."""
    return tuple(data.find(r["ko_name"]) for r in data.load_menu800().values())


def _rank(m: data.Match, w: dict) -> tuple:
    a = m.aihub or {}
    exact = (m.matched_name or m.query) in (w.get("names") or [])
    return (0 if exact else 1, _tier(m, w), -(a.get("n") or 0), 0 if m.kind == "exact" else 1)   # 주재료 등급 다음은 실제 메뉴판에 자주 나온 요리


def _main_only(picked: list, w: dict) -> list:
    """주재료인 요리가 있으면 그것만. 하나도 없을 때만 곁들임 요리를 보여 준다(답에 그렇다고 적는다)."""
    main = [m for m in picked if _tier(m, w) < 3]
    return main or picked


def candidates(w: dict, restrictions: list | None = None, menu_items: list | None = None, n: int = 5) -> tuple[list, bool]:
    """-> (고른 요리 Match 목록, 스캔한 메뉴 안에서 골랐는지)."""
    restrictions = restrictions or []
    if menu_items:
        seen, picked = set(), []
        for name in menu_items:
            m = data.find(name)
            key = m.matched_name or name
            if key not in seen and (m.menu800 or m.aihub or m.recipe) and _fits(m, w, restrictions):
                seen.add(key)
                picked.append(m)
        if picked:
            return _main_only(sorted(picked, key=lambda m: _tier(m, w)), w)[:n], True
    picked = sorted((m for m in _pool() if _fits(m, w, restrictions)), key=lambda m: _rank(m, w))
    return _main_only(picked, w)[:n], False


def condition_label(w: dict, lang: str) -> str:
    if w.get("names"):                                         # '칼국수' 처럼 이름으로 찾았으면 종류(면)는 다시 적지 않는다
        w = {**w, "cats": []}
    parts = list(w.get("names") or []) + [_lab(c, lang) for c in w["cats"]]
    parts += [_lab("with", lang, x=_lab(f, lang)) for f in w["foods"]]
    parts += [_lab("with", lang, x=x) for x in w.get("extra", [])]
    parts += [_lab("without", lang, x=_lab(f, lang)) for f in w["avoid"]]
    parts += [_lab("without", lang, x=x) for x in w.get("extra_avoid", [])]
    if w["veg"]:
        parts.append(_lab("veg", lang))
    if w["mild"]:
        parts.append(_lab("mild", lang))
    if w["spicy"]:
        parts.append(_lab("spicy", lang))
    return " · ".join(parts)


def _short(desc: str, limit: int = 60) -> str:
    s = re.split(r"(?<=[.。!?])\s", (desc or "").strip())[0]
    return s if len(s) <= limit else s[:limit].rstrip() + "…"


def answer(w: dict, picked: list, from_scan: bool, scanned: bool, lang: str) -> str:
    lines = [t("find_head", lang, x=condition_label(w, lang))]
    for m in picked:
        name = m.display_name(lang)
        ko = m.matched_name or m.query
        label = name if lang == "ko" or name == ko else f"{name} ({ko})"
        desc = _short((m.menu800 or {}).get(f"{lang}_desc", "")) if m.menu800 else ""
        lines.append(f"- {label}" + (f" — {desc}" if desc else ""))
    notes = []
    if picked and _include_words(w) and all(_tier(m, w) == 3 for m in picked):
        notes.append(t("find_side_note", lang))
    if scanned and not from_scan:
        notes.append(t("find_not_in_scan", lang))
    if w["avoid"] or w.get("extra_avoid") or w["veg"]:
        notes.append(t("find_without_note", lang))
    if w["mild"]:
        notes.append(t("find_mild_note", lang))
    notes.append(t("reminder", lang))
    return "\n".join(lines) + "\n\n" + "\n".join(notes)


def clarify(lang: str, menu_items: list | None = None) -> str:
    """조건이 하나도 없는 질문('뭐 먹을까요?'): 한 번 되묻는다. 스캔한 메뉴가 있으면 종류별 개수를 보여 준다."""
    if menu_items:
        groups: dict[str, int] = {}
        for name in menu_items:
            cat = (data.find(name).category() or "").split(" ")[0]
            key = next((k for k, (_, cs) in CATS.items() if cat in cs), None)
            if key:
                groups[key] = groups.get(key, 0) + 1
        if groups:
            summary = ", ".join(f"{_lab(k, lang)} {v}" for k, v in sorted(groups.items(), key=lambda kv: -kv[1]))
            return t("clarify_scan", lang, x=summary)
    return t("clarify", lang)
