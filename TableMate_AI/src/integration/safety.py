"""알레르기 판정: 판정은 한 곳(LangGraph 코어의 재료 목록 검사 check)에서만 한다.

이전에는 코어와 이 모듈이 따로 판정해 한 답변에 '확인된 정보에는 없음'과 '재료 정보가 없어 확인할 수 없어요'가
함께 나왔고, 알레르기 질문이면 코어의 답(요리 설명·주문 문장)을 지우고 판정 한 줄로 바꿨다.
이제는
  1. 질문에 적힌 알레르기('땅콩 알레르기가 있는데…')도 코어에 넘겨 코어가 답에 판정 줄을 붙인다.
  2. 코어가 판정 줄을 붙이지 않는 의도(맵기·먹는 법 등)일 때만 여기서 같은 check 로 줄을 덧붙인다. 답을 바꾸지 않는다.
  3. 응답 JSON 의 allergen_evidence 도 같은 check 결과로 만든다.
상태: present(재료 기록에 보임) / not_in_records(재료 기록은 있는데 보이지 않음, 안전 보장 아님) /
      unknown(재료 기록 자체가 없음) / explicit_absent(출처가 '없음'을 명시, 현재 CSV 에는 없음).
"""
import re

from src.langgraph_core import data
from src.langgraph_core.check import check
from src.langgraph_core.i18n import RESTR, t, restr_name

ALLERGY_Q = re.compile(r'allerg|알레르|알러|アレル|过敏|過敏', re.I)
STATE = {'found': 'present', 'none': 'not_in_records', 'unknown': 'unknown'}


def question_allergens(question: str) -> list[str]:
    """질문에 적힌 알레르기 항목('땅콩 알레르기가 있어요', 'peanut allergy') -> 코어 키 목록."""
    q = question or ''
    if not ALLERGY_Q.search(q):
        return []
    spans = []
    for k, (names, words, kind) in RESTR.items():
        if kind != 'allergy':
            continue
        for word in {*names, *words}:
            w = word[:-1] if word.isascii() and word.endswith('s') else word      # 'peanuts' -> 'peanut'
            for match in re.finditer(re.escape(w), q, re.I):
                spans.append((match.start(), match.end(), k))
    # '땅콩' 안의 '콩'(대두) 처럼 더 긴 말에 포함된 짧은 말은 뺀다
    keys = [k for a, b, k in spans if not any(c <= a and b <= d and d - c > b - a for c, d, _ in spans)]
    return list(dict.fromkeys(keys))


def allergen_evidence(documents, key):
    """문서가 출처 URL 과 함께 '없음'을 명시했는지(explicit_absent), 문서 글에 보이는지(present)만 본다(하위 호환용)."""
    words = RESTR[key][1]
    positives, negatives = [], []
    for doc in documents:
        text, meta = doc.get('text', ''), doc.get('metadata') or {}
        explicit = key in meta.get('explicit_absent_allergens', []) and bool(meta.get('source_url'))
        if explicit:
            negatives.append(doc)
        elif any(word in text for word in words):
            positives.append(doc)
    if positives: return 'present', positives
    if negatives: return 'explicit_absent', negatives
    return 'unknown', []


def _allergy_keys(keys):
    return [k for k in keys if k in RESTR and RESTR[k][2] == 'allergy']


def evidence(dishes: list, keys: list, docs: list) -> list[dict]:
    """요리별·알레르기별 판정(코어 check 와 같은 기준)."""
    out = []
    for dish in dishes:
        m = data.find(dish)
        for k, st, _ in check(m, _allergy_keys(keys)):
            state = STATE[st]
            doc_state, sources = allergen_evidence(docs, k)
            if doc_state == 'explicit_absent' and state != 'present':
                state = 'explicit_absent'
            out.append({'allergen': k, 'state': state, 'source_count': len(sources), 'menu_name': m.matched_name or dish})
    return out


def extra_lines(dish, keys: list, lang: str, core_added: bool) -> str:
    """코어가 판정 줄을 붙이지 않은 경우에만 같은 기준의 줄을 만든다(답을 바꾸지 않고 덧붙일 글)."""
    keys = _allergy_keys(keys)
    if core_added or not dish or not keys:
        return ''
    lines = []
    for k, st, hits in check(data.find(dish), keys):
        x = restr_name(k, lang)
        lines.append(t('restr_found', lang, x=x, w=', '.join(hits)) if st == 'found'
                     else t('restr_none', lang, x=x) if st == 'none' else t('restr_unknown', lang, x=x))
    return '\n'.join(lines)
