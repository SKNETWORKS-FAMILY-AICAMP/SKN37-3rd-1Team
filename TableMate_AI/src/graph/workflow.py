"""통합 워크플로우: 질문 처리는 LangGraph 코어(src/langgraph_core)가 맡고, 이미지(OCR)와 장바구니 주문은 기존 노드를 쓴다.

START → route ─┬ vision(OCR) ─┬ core(질문 처리) → END     (vision_to_rag 요청일 때만)
               │              └ END / fallback
               ├ order(장바구니 주문, 기존 backend 템플릿) → END / fallback
               └ core(의도 분류·검색·근거 판정·답변·검증) → END
"""
import time

from langgraph.graph import START, END, StateGraph

from src.langgraph_core import graph as core
from src.langgraph_core.llm import get_llm
from src.langgraph_core.retriever import retrieve as name_retrieve
from .adapters import CORE_LANG, STATUS_MAP, doc_json, last_dish_from_history, make_semantic, restriction_keys, source_json
from .interface import InvalidInput, normalize_request, response_from_state
from .node.common import finish, mark
from .node.fallback_node import fallback_node
from .node.order_node import order_node
from .node.vision_node import make_vision_node
from .services import Services
from .state import GraphState


def make_core_node(services: Services):
    llm = get_llm() if services.llm == 'default' else services.llm
    def core_node(state):
        from src.integration.languages import input_question, output_answer, NEED_MENU
        from src.integration.safety import evidence as allergy_evidence, extra_lines, question_allergens
        from menuvision.normalize import load_alias_rules
        same = load_alias_rules().canon
        selected = state.get('menu_name', '')
        menus = state.get('menu_items', [])
        selected_items = [m for m in menus if selected and selected in (m.get('menu_name_ko'), m.get('board_text'), m.get('id'))]
        if selected_items and not all(m.get('rag_eligible', m.get('status', 'matched') == 'matched') for m in selected_items):
            return {'intent': 'fallback', 'status': 'need_menu', 'answer': NEED_MENU[state['language']],
                    'documents': [], 'sources': [], 'trace': mark(state, 'selection_check'), **finish(state)}
        question = state.get('question', '')
        warnings = []
        try:
            translated_question = input_question(question, state['language'], llm)
        except Exception:
            translated_question = question
            warnings.append('question_translation_unavailable')
        search_errors = []
        semantic = make_semantic(services, search_errors, question=translated_question,
                                 history=str(state.get('history', [])))
        def retrieve(q, lang, k, source):
            docs = name_retrieve(q, lang, k, source, semantic=semantic)
            # A named dish is an exact scope: do not borrow ingredients from a similar dish.
            from src.langgraph_core import data
            target = data.find(q)
            named = target.kind in ('exact', 'similar') or bool(selected)
            return [d for d in docs if not named or same(d['metadata'].get('menu_name', '')) == same(q)]
        compiled = core.build_graph(llm, retrieve)
        keys, unknown = restriction_keys(state.get('allergies'), state.get('dietary_preferences'), state.get('restrictions'))
        # 질문에 적힌 알레르기('땅콩 알레르기가 있는데…')도 코어에 넘긴다: 코어가 같은 기준으로 판정 줄을 답에 덧붙인다.
        keys += [k for k in question_allergens(translated_question) if k not in keys]
        names = [m.get('menu_name_ko') or m.get('ko') or '' for m in menus if m.get('rag_eligible', m.get('status', 'matched') == 'matched')]
        out = core.run(compiled, translated_question, CORE_LANG.get(state['language'], 'en'),
                       menu_name=state.get('menu_name') or None, restrictions=keys, menu_items=[n for n in names if n],
                       last_dish=last_dish_from_history(state.get('history', [])), history=state.get('history', []))
        docs = out.get('docs') or []
        from src.config.paths import DATA_DIR, aihub_path
        import hashlib
        source_files = {'menu800': DATA_DIR / 'menu800.csv', 'aihub': aihub_path(), 'recipe': DATA_DIR / 'COOKRCP01_preprocessed.csv'}
        for doc in docs:
            meta = doc['metadata']
            meta.setdefault('file_name', source_files.get(doc['source'], DATA_DIR).name)
            meta.setdefault('chunk_id', 'csv_' + hashlib.sha256((doc['source'] + doc['text']).encode()).hexdigest()[:16])
            meta.setdefault('evidence_scope', 'general_recipe' if doc['source'] == 'recipe' else 'restaurant_observations' if doc['source'] == 'aihub' else 'general_description')
        out['sources'] = [{**d['metadata'], 'source': d['source'], 'score': d['score']} for d in docs]

        intent = {'order': 'order', 'out_of_scope': 'fallback', 'empty': 'fallback', 'unsupported': 'fallback'}.get(out.get('intent'), 'rag')
        status = STATUS_MAP.get(out.get('status'), 'ok')
        update = {'intent': intent, 'status': status, 'answer': out.get('answer', ''), 'menu_name': out.get('dish') or state.get('menu_name', ''),
                  'documents': [doc_json(d) for d in docs], 'context': '\n\n'.join(d['text'] for d in docs),
                  'sources': [source_json(s) for s in out.get('sources') or []], 'query': state.get('question', ''),
                  'trace': mark(state, 'core') + [f'core:{t}' for t in out.get('trace') or []], **finish(state)}
        core_lang = CORE_LANG.get(state['language'], 'en')
        # 알레르기: 답을 바꾸지 않는다. 코어가 판정 줄을 붙이지 않은 의도일 때만 같은 기준의 줄을 덧붙인다.
        core_intent = out.get('intent')
        dishes = (out.get('dishes') if len(out.get('dishes') or []) >= 2 else [out.get('dish')]) if out.get('dish') else []
        core_added = core_intent in ('ingredients', 'describe', 'order', 'find')
        more = extra_lines(out.get('dish'), keys, core_lang, core_added)
        if more:
            update['answer'] = update['answer'] + '\n\n' + more
        if dishes and core_intent not in ('order', 'find') and any(e for e in allergy_evidence(dishes, keys, [])):
            from src.langgraph_core.i18n import t as say
            reminder = say('reminder', core_lang)
            if reminder not in update['answer']:                  # 안내 문구는 한 번만
                update['answer'] = update['answer'] + '\n' + reminder
        found = allergy_evidence(dishes, keys, docs)
        if found:
            update['allergen_evidence'] = found
        update['answer'] = output_answer(update['answer'], state['language'], llm)
        if warnings:
            update['warnings'] = warnings
        if state['language'] in ('vi', 'th', 'id') and llm is None:
            update['warnings'] = ['qa_translation_unavailable']
        if search_errors:                                    # 의미 검색 오류는 조용히 넘기지 않고 응답에 남긴다
            update['warnings'] = list(update.get('warnings', state.get('warnings', []))) + [f'semantic_search_error: {", ".join(sorted(set(search_errors)))}']
            update['error'] = search_errors[-1]
            search_errors.clear()
        if unknown:
            update['warnings'] = list(update.get('warnings', state.get('warnings', []))) + [f'확인하지 못한 제한 항목(코드가 검사하지 못함): {", ".join(unknown)}']
        update['retrieval_mode'] = 'hybrid_reranked' if any(d['metadata'].get('reranked') for d in docs) else 'direct_csv' if docs else 'none'
        return update
    return core_node


def route_node(state):
    """입력의 종류만 보고 갈래를 정한다(질문 의도 분류는 코어가 한다)."""
    kind = (state.get('request_type') or '').lower()
    update = {'trace': mark(state, 'route'), 'started_at': time.perf_counter(), 'retries': 0, 'documents': [], 'context': '',
              'sources': [], 'answer': '', 'error': '', 'attempts': [], 'order': {}, 'warnings': [], 'status': 'pending'}
    if kind == 'invalid':
        return {**update, 'intent': 'fallback', 'status': 'invalid_input'}
    if state.get('image') or kind in ('vision', 'ocr', 'menu_scan'):
        return {**update, 'intent': 'vision'}
    if state.get('cart') or (kind == 'order' and state.get('cart')):
        return {**update, 'intent': 'order'}
    if kind == 'fallback':
        return {**update, 'intent': 'fallback', 'status': 'out_of_scope'}
    return {**update, 'intent': 'rag'}


def build_graph(services: Services | None = None):
    services = services or Services()
    graph = StateGraph(GraphState)
    for name, node in [('route', route_node), ('vision', make_vision_node(services)), ('core', make_core_node(services)),
                       ('order', order_node), ('fallback', fallback_node)]:
        graph.add_node(name, node)
    graph.add_edge(START, 'route')
    graph.add_conditional_edges('route', lambda s: {'vision': 'vision', 'order': 'order', 'rag': 'core'}.get(s['intent'], 'fallback'),
                                {n: n for n in ('vision', 'order', 'core', 'fallback')})
    graph.add_conditional_edges('vision', lambda s: 'core' if s['status'] == 'vision_ready' else ('end' if s['status'] == 'ok' else 'fallback'),
                                {'core': 'core', 'end': END, 'fallback': 'fallback'})
    graph.add_conditional_edges('order', lambda s: 'end' if s['status'] == 'ok' else 'fallback', {'end': END, 'fallback': 'fallback'})
    graph.add_edge('core', END)
    graph.add_edge('fallback', END)
    return graph.compile()


def run_request(payload: dict, *, services: Services | None = None, graph=None) -> dict:
    # LangGraph 상태 투영 전에 정규화해야 기존 lang/context/items 키가 보존된다.
    try:
        request = normalize_request(payload)
    except InvalidInput:
        request = {'question': '', 'language': 'en', 'request_type': 'invalid'}
    result = (graph or build_graph(services)).invoke(request)
    return response_from_state(result)


def ask(question: str, language: str = 'en', *, services=None, **kwargs):
    return run_request({'question': question, 'language': language, **kwargs}, services=services)


def mermaid():
    return build_graph(Services(llm=None, use_semantic=False)).get_graph().draw_mermaid()
