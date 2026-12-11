"""Integration regression: real adapter/Graph/catalog, injected external models only."""
import base64
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document

from menuvision import service
from menuvision.handoff import entry_payload
from menuvision.schema import ReadItem
from rag.pipeline import RAGResult
from src.graph import Services, run_request
from src.integration.chat import ChatAdapter, to_graph_request
from src.integration.safety import allergen_evidence
from src.integration.vision import MenuVisionOCRProvider, graph_item
from tests.conftest import image_bytes
from tests.test_index import local_index


class EvidencePipeline:
    def __init__(self): self.calls = []
    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return RAGResult(question=kwargs['question'], rewritten_query=kwargs['question'], documents=[
            Document(page_content='비빔밥 재료: 쌀, 소고기, 참기름. 식당마다 재료가 다릅니다.',
                     metadata={'menu_name': '비빔밥', 'source_type': 'menu_annotation', 'source': 'aihub',
                               'chunk_id': 'integration_bibimbap', 'rerank_score': 95}),
            Document(page_content='김치찌개 재료: 돼지고기',
                     metadata={'menu_name': '김치찌개', 'source_type': 'menu_annotation', 'rerank_score': 99})])


@pytest.fixture
def chat(vision):
    return ChatAdapter(vision, Services(llm=None, pipeline=EvidencePipeline(), vision=MenuVisionOCRProvider(vision)))


def payload(vision, name='비빔밥', **kwargs):
    row = entry_payload(vision.match_names([name])[0]); row['id'] = 'chosen'
    return {'message': '소고기가 들어가나요?', 'language': 'ko', 'profile': {'allergies': [], 'diet': []},
            'menu': [row], 'selected': 'chosen', **kwargs}


def test_selected_question_reaches_scoped_rag_with_sources(vision, chat):
    result = chat.result(payload(vision))
    call = chat.services.pipeline.calls[0]
    assert call['question'] == '소고기가 들어가나요?' and call['menu_name'] == '비빔밥'
    assert call['use_rewrite'] and call['use_rerank']
    assert result['retrieval_mode'] == 'hybrid_reranked'
    assert all(d['metadata']['menu_name'] == '비빔밥' for d in result['documents'])
    assert any(d['id'] == 'integration_bibimbap' for d in result['documents'])
    assert '소고기' in result['answer'] and result['sources']
    reply = chat(payload(vision))  # 답 글과 근거를 따로 돌려준다. 근거의 파일 이름·조각 번호는 자료에 남고, 답 글에는 섞이지 않는다
    assert any(s.get('chunk_id') == 'integration_bibimbap' for s in reply['sources']) and 'integration_bibimbap' not in reply['text']


def test_profile_and_history_contract(vision):
    p = payload(vision, language='zh-Hant', profile={'allergies': ['peanut'], 'diet': ['noPork', 'vegan']},
                history=[{'role': 'user', 'content': '비빔밥이 뭐예요?'}])
    request = to_graph_request(p, vision)
    assert request['language'] == 'zh_t' and request['allergies'] == ['peanut']
    assert request['dietary_preferences'] == ['pork', 'vegan'] and request['history'] == p['history']


@pytest.mark.parametrize('name', ['삼게탕', '없는행성덮밥'])
def test_unconfirmed_selection_cannot_borrow_ingredients(vision, chat, name):
    result = chat.result(payload(vision, name=name))
    assert result['status'] == 'need_menu' and not result['documents'] and not result['sources']
    assert not chat.services.pipeline.calls


def test_explicit_candidate_pick_unlocks_rag(vision, chat):
    p = payload(vision, name='삼게탕')
    assert p['menu'][0]['status'] == 'check'
    p['menu'][0]['parts'][0]['pick'] = 0
    request = to_graph_request(p, vision)
    assert request['menu_name'] == '삼계탕' and request['menu_items'][0]['rag_eligible']
    result = chat.result(p)
    assert result['menu_name'] == '삼계탕'
    assert all(d['metadata']['menu_name'] == '삼계탕' for d in result['documents'])


def test_forged_old_client_dish_list_is_not_confirmation(vision):
    row = graph_item({'text': '없는행성덮밥', 'dishes': ['비빔밥']}, 0, vision.catalog)
    assert row['status'] == 'unknown' and not row['rag_eligible']


def test_rich_ocr_adapter_reuses_same_pipeline(vision, reader, chat):
    reader.items = [ReadItem('비빔밥', '9,000원', section='식사류', confidence=.92)]
    data_url = 'data:image/png;base64,' + base64.b64encode(image_bytes(fmt='PNG')).decode()
    result = run_request({'image': data_url, 'question': '소고기가 들어가나요?', 'language': 'ko', 'vision_to_rag': True}, services=chat.services)
    assert reader.calls == 1 and chat.services.vision.vision is vision
    row = result['menu_items'][0]
    assert row['board_text'] == '비빔밥' and row['price_krw'] == 9000 and row['section'] == '식사류'
    assert row['confidence'] == .92 and row['parts'][0]['candidates'][0]['sources']
    assert result['menu_name'] == '비빔밥' and result['retrieval_mode'] == 'hybrid_reranked'


def test_upload_match_selection_question_order_service_loop(vision, reader, chat):
    reader.items = [ReadItem('비빔밥', '9,000원')]
    result = service.read_menu(vision, image_bytes())
    row = {**result['entries'][0], 'id': 'scan1'}
    question = {'message': '소고기가 들어가나요?', 'language': 'ko', 'profile': {'allergies': ['peanut'], 'diet': []}, 'menu': [row], 'selected': 'scan1'}
    answer = service.handle_request(vision, {'id': 'chat1', 'kind': 'chat', 'payload': question}, chat=chat)
    assert answer['ok'] and '소고기' in answer['data']['text'] and 'Sources' not in answer['data']['text']
    assert {s['menu_name'] for s in answer['data']['sources']} == {'비빔밥'} and all(s['source_type'] for s in answer['data']['sources'])
    order = {**question, 'request_type': 'order', 'message': '', 'cart': [{'id': 'scan1', 'qty': 2, 'reqs': ['sauceSide']}], 'note': '물도 주세요.'}
    ordered = chat.result(order)
    assert ordered['trace'] == ['route', 'order'] and ordered['order']['korean_text']
    assert '비빔밥 2개' in ordered['answer'] and '땅콩' in ordered['answer'] and '소스' in ordered['answer']


def test_no_selection_named_question_and_ambiguous_reference(chat):
    result = chat.result({'message': '비빔밥에 소고기가 들어가나요?', 'language': 'ko'})
    assert result['menu_name'] == '비빔밥' and result['documents']
    result = chat.result({'message': '이거 소고기가 들어가나요?', 'language': 'ko'})
    assert result['status'] == 'need_menu' and not result['documents']


def test_missing_peanut_record_is_unknown_not_safe(vision, chat):
    result = chat.result(payload(vision, message='땅콩 알레르기가 있는데 먹어도 되나요?', profile={'allergies': ['peanut'], 'diet': []}))
    # [2026-12-11 변경] 이전: allergen_evidence == [{'allergen':'peanut','state':'unknown','source_count':0}].
    # 이유: 판정을 코어 check 하나로 통일했다. 재료 기록이 있는데 땅콩이 안 보이면 'not_in_records'(안전 보장 아님),
    #       재료 기록 자체가 없을 때만 'unknown'. 요리 이름(menu_name)도 함께 남긴다. 어느 쪽이든 '안전'은 아니다.
    ev = result['allergen_evidence']
    assert [e['allergen'] for e in ev] == ['peanut'] and ev[0]['state'] in ('not_in_records', 'unknown')
    assert '안전합니다' not in result['answer'] and '땅콩' in result['answer']
    assert result['answer'].count('땅콩') == 1 or '확인' in result['answer']     # 판정 줄이 두 번(서로 다르게) 나오지 않음


@pytest.mark.parametrize('state,text,meta', [
    ('present', '땅콩 함유', {}), ('unknown', '쌀, 소고기', {}),
    ('explicit_absent', '땅콩 미사용 명시', {'explicit_absent_allergens': ['peanut'], 'source_url': 'https://example.test/verified-menu'})])
def test_three_allergen_evidence_states(state, text, meta):
    assert allergen_evidence([{'text': text, 'metadata': meta}], 'peanut')[0] == state


@pytest.mark.parametrize('lang', ['ko', 'en', 'ja', 'zh-Hans', 'zh-Hant', 'vi', 'th', 'id'])
def test_all_eight_languages_are_accepted(vision, chat, lang):
    result = chat.result(payload(vision, language=lang))
    assert result['language'] == {'zh-Hans': 'zh', 'zh-Hant': 'zh_t'}.get(lang, lang)
    assert result['answer'] and result['status'] == 'ok'
    if lang in ('vi', 'th', 'id'): assert 'qa_translation_unavailable' in result['warnings']


@pytest.mark.parametrize('lang', ['zh-Hant', 'vi', 'th', 'id'])
def test_unsupported_order_translation_is_explicit(vision, chat, lang):
    result = chat.result(payload(vision, language=lang, request_type='order', cart=[{'id': 'chosen', 'qty': 1}]))
    assert result['order']['korean_text'] and not result['order']['translation_complete']
    assert result['order']['translated_text'] == '' and 'order_translation_unavailable' in result['warnings']


def test_http_chat_is_wired_to_shared_vision(vision, monkeypatch):
    from menuvision.server import create_app
    import src.integration.chat as module
    original = module.ChatAdapter
    monkeypatch.setattr(module, 'ChatAdapter', lambda v: original(v, Services(llm=None, use_semantic=False)))
    client = TestClient(create_app(vision))
    assert client.get('/api/health').json()['chat']
    response = client.post('/api/chat', json=payload(vision))
    assert response.status_code == 200 and response.json()['text']


@pytest.mark.parametrize('lang,translated', [('vi', 'Thịt bò'), ('th', 'เนื้อวัว'), ('id', 'Daging sapi')])
def test_additional_languages_use_grounded_translation(vision, lang, translated):
    class Translator:
        def __init__(self): self.systems = []
        def invoke(self, messages):
            system = messages[0][1]; self.systems.append(system)
            if system.startswith('Translate the user question'):
                return SimpleNamespace(content='Does it contain beef?')
            if system.startswith('Translate the following grounded answer'):
                assert 'Preserve Korean dish names' in system
                return SimpleNamespace(content=translated)
            return SimpleNamespace(content='The cited menu record lists beef. Please confirm with the restaurant.')
    model = Translator()
    chat = ChatAdapter(vision, Services(llm=model, pipeline=EvidencePipeline()))
    result = chat.result(payload(vision, language=lang, message='local-language question'))
    assert result['answer'] == translated and result['documents'] and result['language'] == lang
    assert len(model.systems) == 3  # input translation, grounded answer, output translation


def test_backend_chat_failure_never_substitutes_demo_ingredients():
    from tests.test_screen_logic import js
    result = js("""(async () => { API.chat = true; callBackend = async () => { throw Error('offline'); }; return await sendChatMessage('Does this contain beef?'); })()""")
    assert result['intent'] == 'insufficient' and 'ref' not in result


def test_frontend_chat_preserves_picks_selection_and_history():
    from tests.test_screen_logic import js
    result = js("""(async () => {
      API.chat = true; selectedFood = 'x';
      scannedMenu = [{id:'x',ko:'삼게탕',live:true,price:9000,parts:[{text:'삼게탕',pick:0,candidates:[{name_ko:'삼계탕',relation:'typo',confirmed:false}]}]}];
      chatMessages = [{role:'user',text:'삼계탕 설명'}, {role:'ai',text:'이전 답변'}, {role:'user',text:'소고기 들어가요?'}];
      callBackend = async (kind,payload) => ({text:JSON.stringify({kind,...payload})});
      return JSON.parse((await sendChatMessage('소고기 들어가요?')).text);
    })()""")
    assert result['kind'] == 'chat' and result['selected'] == 'x'
    assert result['menu'][0]['parts'][0]['pick'] == 0
    assert result['history'] == [{'role':'user','content':'삼계탕 설명'}, {'role':'assistant','content':'이전 답변'}]


def test_frontend_generate_order_calls_graph_transport():
    from tests.test_screen_logic import js
    result = js("""(async () => {
      API.chat=true; scannedMenu=[{id:'x',ko:'비빔밥',price:9000}]; cartItems=[{id:'x',qty:2}];
      let captured=null; callBackend=async(kind,payload)=>{captured={kind,...payload};return {text:'비빔밥 2개 주세요.'};};
      await prepareOrder(); return {captured,view:currentView,text:orderMessage(cartItems)};
    })()""")
    assert result['captured']['request_type'] == 'order' and result['captured']['kind'] == 'chat'
    assert result['captured']['cart'][0]['qty'] == 2
    assert result['view'] == 'order' and result['text'] == '비빔밥 2개 주세요.'


def test_aihub_alternate_filename_uses_same_catalog(data_dir):
    from menuvision.catalog import Catalog
    original = Catalog.load(data_dir)
    (data_dir / 'aihub_menu_korean_clean.csv').rename(data_dir / 'aihub_preprocessed.csv')
    adapted = Catalog.load(data_dir)
    assert adapted.files['aihub'] == 'aihub_preprocessed.csv'
    assert adapted.row_counts == original.row_counts
    assert adapted.get('비빔밥').aihub == original.get('비빔밥').aihub


def test_conflicting_dataset_directories_fail_explicitly(monkeypatch, tmp_path):
    from src.config.paths import resolve_data_dir
    monkeypatch.setenv('TABLEMATE_DATA_DIR', str(tmp_path / 'a'))
    monkeypatch.setenv('VISION_DATA_DIR', str(tmp_path / 'b'))
    with pytest.raises(ValueError, match='same directory'):
        resolve_data_dir()


def test_shared_aliases_scope_actual_dense_and_sparse_index(local_index):
    from rag import retriever, vectorstore
    chunks, _ = local_index
    chunks[:] = [Document(page_content='김치찌게 재료: 김치', metadata={'chunk_id':'alias1','menu_name':'김치찌게'}),
                 Document(page_content='김치찌개 재료: 돼지고기', metadata={'chunk_id':'alias2','menu_name':'김치찌개'}),
                 Document(page_content='된장찌개 재료: 된장', metadata={'chunk_id':'other','menu_name':'된장찌개'})]
    vectorstore.build_vectorstore(verbose=False)
    for search in ('dense', 'sparse', 'hybrid'):
        result = retriever.retrieve_documents('김치찌개 재료', search_type=search, menu_name='김치찌개')
        assert {d.metadata['chunk_id'] for d in result} == {'alias1','alias2'}
