"""LangGraph 코어(src/langgraph_core)와 RAG 팀 모듈·UI/API JSON 사이의 변환 계층. 판단 로직은 두지 않는다."""
from __future__ import annotations

from src.langgraph_core import data
from src.langgraph_core.i18n import RESTR

# RAG 담당 언어 코드(ko/en/ja/zh/zh_t) -> LangGraph 코어 언어 코드
CORE_LANG = {'ko': 'ko', 'en': 'en', 'ja': 'ja', 'zh': 'zh_s', 'zh_t': 'zh_t'}
# 코어 상태 -> 통합 응답 상태 (프런트·API 가 쓰는 값)
STATUS_MAP = {'ok': 'ok', 'llm_fallback': 'ok', 'verify_fallback': 'ok', 'no_data': 'no_context',
              'out_of_scope': 'out_of_scope', 'need_dish': 'need_menu', 'empty': 'empty_input'}
SOURCE_TYPE = {'menu800': 'menu800', 'aihub': 'aihub', 'recipe': 'recipe', 'cookrcp01': 'recipe', 'menu_annotation': 'aihub', 'menu_description': 'menu800'}


def restriction_keys(*groups) -> list[str]:
    """allergies / dietary_preferences / restrictions 문자열을 코어의 알레르기·식이 키(peanut, pork ...)로 바꾼다.
    알 수 없는 문자열은 버리지 않고 두 번째 값(unknown)으로 돌려준다."""
    keys, unknown = [], []
    for group in groups:
        for raw in group or []:
            low = str(raw).strip().casefold()
            low = {'peanuts':'peanut','eggs':'egg','tree nuts':'treenut','no pork':'pork','no beef':'beef','halal preference':'halal'}.get(low, low)
            hit = next((k for k, (names, words, _) in RESTR.items()
                        if low == k or low in {n.casefold() for n in names} or low in {w.casefold() for w in words}), None)
            if hit:
                if hit not in keys:
                    keys.append(hit)
            else:
                unknown.append(str(raw))
    return keys, unknown


def last_dish_from_history(history: list[dict]) -> str | None:
    """대화 기록(최근 것부터)에서 마지막으로 다룬 메뉴를 찾는다. 후속 질문('그거 매워요?')용."""
    from src.langgraph_core.graph import find_dish
    for msg in reversed(history or []):
        if msg.get('role') == 'user':
            dish = find_dish(msg.get('content', ''))
            if dish:
                return dish
    return None


def doc_json(doc: dict) -> dict:
    meta = dict(doc.get('metadata') or {})
    return {'id': meta.get('chunk_id'), 'page_content': doc['text'],
            'metadata': {**meta, 'source': doc['source'], 'source_type': SOURCE_TYPE.get(doc['source'], doc['source']),
                         'score': doc['score']}}


def source_json(src: dict) -> dict:
    return {'menu_name': src.get('menu_name'), 'source': src.get('source'),
            'source_type': SOURCE_TYPE.get(src.get('source'), src.get('source')),
            'matched': src.get('matched'), 'score': src.get('score'),
            **{k: src[k] for k in ('source_url','file_name','chunk_id') if k in src}}


def make_semantic(services, errors: list | None = None, question='', history=''):
    """RAG 파이프라인(재작성 → 하이브리드 검색 → 재정렬)을 코어 검색기 형식으로 감싼다.
    재정렬 점수(0~100)를 0~1 로 바꿔 score 로 쓰고, 재정렬을 이미 통과했다는 표시(reranked)를 붙인다."""
    if not services.use_semantic:
        return None

    def is_dish_name(query: str) -> bool:
        """검색어가 데이터에 있는 요리 이름 자체인가. 문장('Tell me a spicy chicken recipe.')이면 메뉴 범위를 걸지 않는다."""
        m = data.find(query)
        nq = data.norm(query)
        names = [m.matched_name] if m.kind in ('exact', 'similar') else []
        names += [x for x in ((m.aihub or {}).get('ko'), (m.recipe or {}).get('name')) if x]
        return any(n and len(nq) <= len(data.norm(n)) + 4 for n in names)

    def semantic(query: str, lang: str, k: int, source: str | None) -> list[dict]:
        scoped = is_dish_name(query)
        try:
            result = services.retrieve(question=question or query, menu_name=query if scoped else '', chat_history=history, use_rewrite=True,
                                       use_multi_query=False, use_rerank=True,
                                       final_top_k=max(k, 5), candidate_top_k=max(2 * k, 10))
        except Exception as exc:                             # noqa: BLE001  검색 서비스 오류는 '결과 없음'으로(이름 검색은 계속 동작)
            if errors is not None:
                errors.append(type(exc).__name__)      # 오류 종류만 기록(본문에 키·요청 내용이 있을 수 있음)
            return []
        if getattr(result, 'status', 'ok') not in ('ok',):
            if errors is not None:
                errors.append('rag_' + getattr(result, 'status', 'unknown'))
            return []
        out, seen = [], set()
        for doc in getattr(result, 'documents', []) or []:
            meta = dict(doc.metadata or {})
            name = meta.get('menu_name') or ''
            src = SOURCE_TYPE.get(str(meta.get('source_type', '')), SOURCE_TYPE.get(str(meta.get('source', '')), 'recipe'))
            from menuvision.normalize import load_alias_rules
            same = load_alias_rules().canon
            if not name or (scoped and same(name) != same(query)) or (meta.get('chunk_id') or doc.page_content) in seen:
                continue
            seen.add(meta.get('chunk_id') or doc.page_content)
            score = float(meta.get('rerank_score', 0)) / 100.0
            out.append({'text': doc.page_content, 'score': round(min(1.0, max(0.0, score)), 3), 'source': src,
                        'metadata': {**meta, 'menu_name': name, 'matched': 'semantic', 'reranked': True}})
        return out
    return semantic
