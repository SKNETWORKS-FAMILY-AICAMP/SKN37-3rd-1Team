"""통합 워크플로우 테스트(가짜 LLM·가짜 RAG 파이프라인). 실제 모델 답변 품질은 별도 평가(tests/eval_live.py)."""
import asyncio
import base64
import io
import json

import pytest
from PIL import Image

from examples.mock_services import FakeLLM, FakePipeline
from src.graph import Services, ask, build_graph, run_request


def core_trace(out):
    return [t[5:] for t in out['trace'] if t.startswith('core:')]


@pytest.mark.parametrize('question', ['What is bibimbap?', 'Does bibimbap contain beef?', 'Is kimchi jjigae spicy?',
                                      'I have a peanut allergy. Can I eat japchae?'])
def test_food_questions(question, components):
    p, llm, s = components
    out = ask(question, services=s)
    assert out['status'] == 'ok' and out['intent'] == 'rag'
    assert out['trace'][:2] == ['route', 'core'] and 'generate' in core_trace(out)
    assert out['sources'] and out['documents'] and out['elapsed_time'] >= 0
    assert len(p.calls) == 1 and p.calls[0]['menu_name'] == out['menu_name']  # 정확한 메뉴도 RAG 검색 및 필터를 검증한다
    assert len(llm.calls) == 1               # 답변 생성 1회만
    json.dumps(out, allow_nan=False)


def test_compare_each_side_checked(components):
    out = ask('What is the difference between bibimbap and kimchi jjigae?', services=components[2])
    assert out['status'] == 'ok' and 'compare' in core_trace(out)
    assert {d['metadata']['menu_name'] for d in out['documents']} >= {'비빔밥', '김치찌개'}


def test_compare_missing_side_never_generates(components):
    p, llm, s = components
    out = ask('What is the difference between bibimbap and nebula rice?', services=s)
    assert out['status'] == 'no_context' and not llm.calls


def test_semantic_search_used_only_without_exact_name(components):
    p, llm, s = components
    out = ask('a hot rice dish with vegetables', services=s)
    assert len(p.calls) == 1 and p.calls[0]['use_rerank'] is True
    assert out['status'] in ('ok', 'no_context')


def test_semantic_failure_falls_back_to_name_search(components):
    p, llm, s = components
    p.error = RuntimeError('sk-SECRET request body')
    out = ask('What is bibimbap?', services=s)
    assert out['status'] == 'ok' and 'SECRET' not in json.dumps(out)
    out = ask('What is nebula rice?', services=s)
    assert out['status'] == 'no_context' and 'SECRET' not in json.dumps(out)


def test_followup_from_history(components):
    out = ask('Does it contain pork?', history=[{'role': 'user', 'content': 'What is bibimbap?'}], services=components[2])
    assert out['status'] == 'ok' and out['menu_name'] == '비빔밥'


def test_ambiguous_reference_asks_back(components):
    p, llm, s = components
    out = ask('Does it contain meat?', services=s)
    assert out['status'] == 'need_menu' and not llm.calls and not p.calls


def test_selected_menu_is_used(components):
    out = ask('이거 계란 들어가요?', language='ko', menu_name='비빔밥', services=components[2])
    assert out['status'] == 'ok' and out['menu_name'] == '비빔밥'


def test_explicit_question_menu_supersedes_old_selection(components):
    out = ask('Does kimchi jjigae contain beef?', menu_name='비빔밥', services=components[2])
    assert out['menu_name'] == '김치찌개'


def test_free_text_order_multiple_items(components):
    p, llm, s = components
    out = ask('비빔밥 2개랑 김치찌개 1개 주문', language='en', services=s)
    assert out['status'] == 'ok' and '비빔밥 2개 주세요.' in out['answer'] and '김치찌개 1개 주세요.' in out['answer']
    assert not llm.calls and not p.calls


def test_standard_requests_without_menu(components):
    out = ask('물 주세요', language='ja', services=components[2])
    assert out['status'] == 'ok' and 'お水' in out['answer']


def test_name_question_answered_from_data(components):
    p, llm, s = components
    out = ask('비빔밥 영어로 뭐라고 해요', language='ko', services=s)
    assert 'Bibimbap' in out['answer'] and not llm.calls


def test_cart_order_uses_backend_template(components):
    out = run_request({'request_type': 'order', 'language': 'ja', 'menu_items': [{'id': 'a', 'ko': '비빔밥'}],
                       'cart': [{'id': 'a', 'qty': 2, 'note': 'sauce on the side'}],
                       'allergies': ['Peanuts'], 'dietary_preferences': ['Vegetarian']}, services=components[2])
    assert out['status'] == 'ok' and out['intent'] == 'order' and out['trace'] == ['route', 'order']
    assert '소스는 따로' in out['answer'] and '땅콩' in out['answer'] and '交差接触' in out['order']['translated_text']


def test_negative_cart_quantity_rejected(components):
    out = run_request({'request_type': 'order', 'items': [{'menu_name_ko': '불고기', 'quantity': 0}]}, services=components[2])
    assert out['status'] == 'invalid_input' and out['trace'][-1] == 'fallback'


@pytest.mark.parametrize('payload,status', [
    ({'question': ''}, 'empty_input'), ({'question': 'What is the weather in Seoul?'}, 'no_context'),
    ({'question': '근처 맛집 알려줘', 'language': 'ko'}, 'out_of_scope'),
    ({'question': '김밥 칼로리', 'language': 'ko'}, 'no_context'),
    ({'question': 42}, 'invalid_input'), ({'question': 'food', 'language': 'xx'}, 'invalid_input'),
    ({'question': 'food', 'history': 'bad'}, 'invalid_input')])
def test_status_categories(payload, status, components):
    out = run_request(payload, services=components[2])
    assert out['status'] == status
    if status != 'ok':
        assert out['sources'] == [] or status == 'no_context'


def test_llm_failure_returns_source_text_not_error(components):
    s = Services(pipeline=FakePipeline(), llm=FakeLLM(fail=True))
    out = ask('What is bibimbap?', services=s)
    assert out['status'] == 'ok' and 'SECRET' not in json.dumps(out) and out['answer']


def test_invented_ingredient_blocked(components):
    s = Services(pipeline=FakePipeline(), llm=FakeLLM(text='It contains shrimp and squid.'))
    out = ask('What is bibimbap?', services=s)
    assert 'shrimp' not in out['answer'].lower().split('(llm')[0] and any('verify_fail' in t for t in out['trace'])


@pytest.mark.parametrize('lang', ['ko', 'en', 'ja', 'zh', 'zh_s', 'zh_t', 'English', '日本語'])
def test_languages(lang, components):
    out = ask('What is bibimbap?', language=lang, services=components[2])
    assert out['status'] == 'ok' and out['language'] in ('ko', 'en', 'ja', 'zh', 'zh_t')


def test_state_does_not_leak_between_calls(components):
    graph = build_graph(components[2])
    first = graph.invoke({'question': 'What is bibimbap?', 'language': 'en'})
    out = graph.invoke({'question': '', 'language': 'en', 'documents': first['documents'], 'sources': first['sources'],
                        'answer': first['answer'], 'retries': 99, 'trace': ['old']})
    assert out['documents'] == [] and out['sources'] == [] and out['retries'] == 0 and out['status'] == 'empty_input'


def test_async_graph(components):
    out = asyncio.run(build_graph(components[2]).ainvoke({'question': 'What is bibimbap?', 'language': 'en'}))
    assert out['status'] == 'ok'


def test_existing_invoke_style_needs_no_thread_id(components):
    assert build_graph(components[2]).invoke({'question': 'What is bibimbap?', 'language': 'en'})['status'] == 'ok'


def test_unknown_restriction_is_reported_not_dropped(components):
    out = ask('Can I eat bibimbap?', restrictions=['no onion'], services=components[2])
    assert any('no onion' in w for w in out['warnings'])


def test_known_restriction_checked_by_code(components):
    out = ask('Can I eat bibimbap?', allergies=['Peanuts'], services=components[2])
    assert 'peanut' in out['answer'].lower() or '땅콩' in out['answer'] or 'Peanut' in out['answer'] or 'peanuts' in out['answer']


def png_url():
    b = io.BytesIO(); Image.new('RGB', (2, 2)).save(b, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()


class OCR:
    async def recognize_menu(self, image_bytes):
        assert image_bytes.startswith(b'\x89PNG')
        return {'items': [{'id': 'm1', 'menu_name_ko': '비빔밥', 'confidence': 0.9}], 'warnings': []}


def test_vision_and_vision_to_rag(components):
    p, llm, _ = components
    s = Services(pipeline=p, llm=llm, vision=OCR())
    out = run_request({'image': png_url(), 'language': 'en'}, services=s)
    assert out['trace'] == ['route', 'vision'] and out['menu_items']
    out = run_request({'image': png_url(), 'question': 'What is this food?', 'vision_to_rag': True}, services=s)
    assert out['trace'][:3] == ['route', 'vision', 'core'] and out['status'] == 'ok' and out['menu_name'] == '비빔밥'


def test_unconfigured_and_invalid_vision(components):
    assert run_request({'image': png_url()}, services=components[2])['status'] == 'vision_unavailable'
    assert run_request({'image': 'data:image/png;base64,bad'}, services=Services(vision=OCR(), llm=None))['status'] == 'vision_error'


def test_english_orders_with_quantity_words(components):
    out = ask('I would like two servings of bulgogi.', services=components[2])
    assert out['intent'] == 'order' and '불고기 2개 주세요.' in out['answer']
    out = ask('Two bibimbap and 3 bowls of bulgogi please', language='ko', services=components[2])
    assert '비빔밥 2개 주세요.' in out['answer'] and '불고기 3개 주세요.' in out['answer']


def test_temperature_hot_is_not_spice_question(components):
    out = ask('a hot rice dish with vegetables', services=components[2])
    assert 'spice_list' not in ' '.join(out['trace'])


def test_named_dish_missing_in_data_is_not_answered_with_neighbor():
    from langchain_core.documents import Document
    from rag.pipeline import RAGResult

    class Extract(FakeLLM):
        def invoke(self, messages):
            if 'NONE 이라고만' in messages[0][1]:
                from types import SimpleNamespace
                return SimpleNamespace(content='스페이스샌드위치|스페이스샌드위치')
            return super().invoke(messages)

    neighbor = Document(page_content='치킨샐러드 샌드위치', metadata={'menu_name': '치킨샐러드샌드위치', 'source_type': 'menu_annotation', 'rerank_score': 90})
    s = Services(pipeline=lambda **k: RAGResult(question=k['question'], rewritten_query='q', documents=[neighbor]), llm=Extract())
    out = ask('스페이스샌드위치 설명해줘', language='ko', services=s)
    assert out['status'] == 'no_context' and out['documents'] == []


def test_ingredient_word_does_not_override_real_dish(components):
    out = ask('잡채에 돼지고기가 들어감?', language='ko', services=components[2])
    assert out['menu_name'] == '잡채' and out['status'] == 'ok'
    out = ask('Does japchae have pork?', language='en', services=components[2])
    assert out['menu_name'] == '잡채'
