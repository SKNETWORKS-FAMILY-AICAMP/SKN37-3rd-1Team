"""답변 검증: LLM 답변이 검색된 근거(문맥)에 없는 재료를 말하면 코드가 걸러낸다.
한국어 답변은 한글 재료 단어로, 외국어 답변은 번역 단어(영/일/중)로 검사한다."""
import re

from .i18n import RESTR

# 알레르기 키워드 + 자주 언급되는 재료 (한글 표기). 답변에 나온 재료가 문맥에도 있어야 한다.
EXTRA = ["돼지고기", "소고기", "쇠고기", "닭고기", "오리고기", "양고기", "새우", "오징어", "낙지", "문어", "조개", "굴",
         "전복", "게", "멸치", "참치", "연어", "고등어", "명란", "김치", "버섯", "감자", "당근", "양파", "마늘", "생강",
         "두부", "계란", "달걀", "땅콩", "호두", "잣", "깨", "참기름", "들기름", "고추장", "된장", "간장", "미역", "김", "떡"]
# 한 글자 단어(게, 굴, 김, 깨, 콩 ...)는 '하게', '있게' 같은 일반 단어에 걸려 오탐이 나므로 한글 검사에서는 제외한다.
VOCAB = sorted({w for w in ({w for v in RESTR.values() for w in v[1]} | set(EXTRA)) if len(w) >= 2}, key=len, reverse=True)

# 한글 재료 -> 외국어 표기들. 외국어 답변에 이 단어가 나오면 같은 한글 재료가 문맥에 있어야 한다.
TRANS = {
    "돼지고기": ["pork", "豚肉", "猪肉", "豬肉"], "소고기": ["beef", "牛肉"], "쇠고기": ["beef", "牛肉"],
    "닭고기": ["chicken", "鶏肉", "鸡肉", "雞肉"], "오리고기": ["duck", "鴨肉", "鸭肉"], "양고기": ["lamb", "mutton", "羊肉"],
    "새우": ["shrimp", "prawn", "エビ", "海老", "虾", "蝦"], "오징어": ["squid", "イカ", "鱿鱼", "魷魚"],
    "낙지": ["octopus", "タコ"], "문어": ["octopus", "タコ"], "조개": ["clam", "shellfish", "貝", "蛤"], "굴": ["oyster", "牡蠣", "牡蛎"],
    "전복": ["abalone", "アワビ", "鲍鱼"], "멸치": ["anchovy", "anchovies", "カタクチイワシ", "鳀鱼"],
    "참치": ["tuna", "ツナ", "金枪鱼"], "연어": ["salmon", "サーモン", "三文鱼"], "고등어": ["mackerel", "サバ", "青花鱼"],
    "김치": ["kimchi", "キムチ", "泡菜"], "버섯": ["mushroom", "きのこ", "蘑菇"], "감자": ["potato", "じゃがいも", "土豆"],
    "당근": ["carrot", "にんじん", "胡萝卜"], "양파": ["onion", "玉ねぎ", "洋葱"], "마늘": ["garlic", "にんにく", "大蒜"],
    "생강": ["ginger", "しょうが", "姜"], "두부": ["tofu", "豆腐"], "계란": ["egg", "eggs", "卵", "鸡蛋", "雞蛋"],
    "달걀": ["egg", "eggs", "卵", "鸡蛋", "雞蛋"], "땅콩": ["peanut", "peanuts", "ピーナッツ", "花生"], "호두": ["walnut", "くるみ", "核桃"],
    "참기름": ["sesame oil", "ごま油", "香油"], "고추장": ["gochujang", "コチュジャン", "辣椒酱"], "된장": ["doenjang", "味噌", "大酱"],
    "간장": ["soy sauce", "醤油", "酱油"], "미역": ["seaweed", "wakame", "わかめ", "海带"], "우유": ["milk", "牛乳", "牛奶"],
    "치즈": ["cheese", "チーズ", "奶酪"], "밀가루": ["flour", "小麦粉", "面粉"],
}
_LATIN = {w: ko for ko, ws in TRANS.items() for w in ws if re.fullmatch(r"[a-z ]+", w)}
_CJK = {w: ko for ko, ws in TRANS.items() for w in ws if not re.fullmatch(r"[a-z ]+", w)}


ALT = {"닭고기": ["닭"], "돼지고기": ["돼지"], "오리고기": ["오리"], "소고기": ["쇠고기", "한우"], "쇠고기": ["소고기", "한우"],
       "계란": ["달걀"], "달걀": ["계란"]}


def _in_context(ko: str, context: str) -> bool:
    """한글 재료 ko 가(또는 같은 재료의 다른 표기·외국어 번역이) 문맥에 있는지. 문맥은 외국어 문서일 수 있다."""
    low = context.lower()
    return any(w in context for w in [ko] + ALT.get(ko, [])) or any(w in low for w in TRANS.get(ko, []))


def unsupported(answer: str, docs: list[dict], question: str = "") -> list[str]:
    """답변에는 있는데 문맥(근거 문서)과 질문에는 없는 재료 단어 목록. 비어 있으면 통과."""
    context = " ".join(d["text"] + " " + str((d.get("metadata") or {}).get("menu_name", "")) for d in docs) + " " + (question or "")
    low_ctx = context.lower()
    found, rest = [], answer
    for w in VOCAB:                      # 긴 단어부터 지워서 '돼지고기' 안의 '고기' 같은 중복 판정을 막는다
        if w in rest:
            rest = rest.replace(w, " ")
            if not _in_context(w, context):
                found.append(w)
    low = answer.lower()
    for w, ko in _LATIN.items():
        if re.search(rf"(?<![a-z]){re.escape(w)}s?(?![a-z])", low) and not _in_context(ko, context) and w not in low_ctx:
            found.append(w)
    for w, ko in _CJK.items():
        if w in answer and not _in_context(ko, context) and w not in context:
            found.append(w)
    return found
