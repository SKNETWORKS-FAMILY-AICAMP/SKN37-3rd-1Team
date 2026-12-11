"""Explicit opt-in: uses credentials and an already reconciled production index."""
import os
import pytest
from src.graph import ask

pytestmark = [pytest.mark.live,pytest.mark.skipif(os.getenv('TABLEMATE_RUN_LIVE')!='1',
                                               reason='Set TABLEMATE_RUN_LIVE=1 to enable paid external API tests')]


def test_real_pipeline_and_answer():
    assert os.getenv('OPENAI_API_KEY'), 'Configure OPENAI_API_KEY or project .env first'
    result=ask('What is bibimbap?',menu_name='비빔밥')
    assert result['status']=='ok', result['status']
    assert result['documents'] and result['sources'] and result['answer']
    assert result['retrieval_mode'] == 'hybrid_reranked' and not result.get('warnings')


def test_real_vision_then_selected_menu_qa():
    from menuvision.pipeline import MenuVision
    from menuvision.settings import ROOT
    from src.integration.chat import ChatAdapter
    from menuvision.handoff import entry_payload
    vision = MenuVision.from_settings()
    result = vision.read(ROOT / 'samples/sample_menu_1.png')
    confirmed = [entry for entry in result.entries if entry.status == 'matched' and len(entry.parts) == 1]
    assert confirmed, 'No confirmed dishes in sample OCR; inspect result before continuing'
    rows = [{**entry_payload(entry), 'id': f'live_{i}'} for i, entry in enumerate(confirmed)]
    chat = ChatAdapter(vision)
    answer = chat.result({'message': '어떤 재료가 들어가나요?', 'language': 'ko', 'menu': rows, 'selected': rows[0]['id']})
    assert answer['status'] == 'ok' and answer['retrieval_mode'] == 'hybrid_reranked'
    assert answer['sources'] and answer['documents']
