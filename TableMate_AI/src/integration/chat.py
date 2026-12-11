"""The callable installed in app.CHAT. Returns {"text", "sources"} (menuvision.service.chat_data)."""
import logging

from src.graph import Services, build_graph, run_request
from src.config.settings import LANGUAGE_ALIASES
from .vision import MenuVisionOCRProvider, graph_item

PROFILE = {'noPork': 'pork', 'noBeef': 'beef', 'vegan': 'vegan', 'halal': 'halal'}
ORDER_ALLERGIES = {'peanut': 'Peanuts', 'milk': 'Milk', 'egg': 'Eggs', 'soy': 'Soy', 'wheat': 'Wheat',
                   'shellfish': 'Shellfish', 'fish': 'Fish', 'treenut': 'Tree Nuts', 'sesame': 'Sesame'}
ORDER_DIETS = {'vegetarian': 'Vegetarian', 'vegan': 'Vegan', 'noPork': 'No Pork', 'noBeef': 'No Beef', 'halal': 'Halal Preference'}
logger = logging.getLogger(__name__)
SOURCE_FIELDS = ('menu_name', 'source_type', 'source_url', 'file_name', 'chunk_id')
QUICK = {'sauceSide': '소스 따로', 'noPeanut': '땅콩은 빼 주세요.', 'takeout': '포장해 주세요.', 'sauce': '소스 따로', 'noPork': 'no pork', 'notSpicy': 'not spicy', 'lessSpicy': 'less spicy'}


def to_graph_request(payload, vision):
    profile = payload.get('profile') or {}
    menus = [graph_item(m, i, vision.catalog) for i, m in enumerate(payload.get('menu') or [])]
    selected = payload.get('selected')
    item = next((m for m in menus if selected and selected in (m['id'], m['board_text'], m['menu_name_ko'])), None)
    menu_name = item['menu_name_ko'] if item else (str(selected) if selected else '')
    question = {'question': str(payload.get('message') or ''),
                'language': LANGUAGE_ALIASES.get(payload.get('language'), payload.get('language', 'en')),
                'allergies': profile.get('allergies') or [],
                'dietary_preferences': [PROFILE.get(d, d) for d in profile.get('diet') or []],
                'menu_name': menu_name, 'menu_items': menus, 'history': (payload.get('history') or [])[-20:]}
    if payload.get('request_type') == 'order':
        by_id = {m['id']: m for m in menus}
        cart = []
        for line in payload.get('cart') or []:
            m = by_id.get(line.get('id'))
            if m is None:
                raise ValueError('Order item must exist in menu context')
            # Board text is the restaurant's order name, never substitute a fuzzy candidate.
            notes = [QUICK.get(k, k) for k in line.get('reqs', [])] + [line.get('note', '')]
            cart.append({'menu_name_ko': m['board_text'], 'quantity': line.get('qty', 1), 'note': '\n'.join(filter(None, notes))})
        question.update(request_type='order', cart=cart, note=payload.get('note', ''),
                        allergies=[ORDER_ALLERGIES[k] for k in profile.get('allergies', []) if k in ORDER_ALLERGIES],
                        dietary_preferences=[ORDER_DIETS[k] for k in profile.get('diet', []) if k in ORDER_DIETS],
                        restrictions=[k for k in profile.get('allergies', []) if k not in ORDER_ALLERGIES])
    return question


class ChatAdapter:
    def __init__(self, vision, services=None):
        self.vision = vision
        self.services = services or Services(vision=MenuVisionOCRProvider(vision))
        self.graph = build_graph(self.services)

    def result(self, payload):
        return run_request(to_graph_request(payload, self.vision), graph=self.graph)

    def __call__(self, payload):
        result = self.result(payload)
        if payload.get('request_type') == 'order':
            # 이 글은 직원에게 보여 주고 읽어 주는 한국어 주문문이다. 손님에게 하는 안내(식당에 확인하세요)는 화면이 손님의 언어로 따로 보여 준다.
            # 주문문을 만들지 못했으면(수량 오류 등) 오류 글을 주문문 자리에 내보내지 않고 실패로 알린다.
            if not (result.get('order') or {}).get('korean_text'):
                raise ValueError('Order text could not be generated')
            return {'text': result['order']['korean_text']}
        # 답 글에는 답만 둔다. 근거는 sources 로 따로 보내 화면이 '출처' 칸에 손님의 언어로 보여 준다 (파일 이름·조각 번호는 자료에만 남는다).
        # 검색 오류 같은 경고는 손님에게 보여 줄 말이 아니므로 서버 기록에 남긴다 (경고 글은 오류 종류 이름뿐이다).
        if result.get('warnings'):
            logger.warning('chat warnings: %s', '; '.join(map(str, result['warnings'])))
        # 근거를 찾지 못했다는 답(no_context 등)에는 출처를 붙이지 않는다: 낮은 점수로 걸린 문서가 그 답의 근거는 아니다.
        found = result.get('sources', []) if result.get('status') == 'ok' else []
        sources = [{k: s[k] for k in SOURCE_FIELDS if s.get(k)} for s in found if s.get('menu_name')]
        return {'text': result.get('answer', ''), 'sources': sources}
