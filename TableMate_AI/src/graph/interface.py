"""Transport-free input normalization and JSON response contract."""
import json
from src.config.settings import LANGUAGE_ALIASES, LANGUAGE_NAMES


class InvalidInput(ValueError):
    pass


def normalize_request(payload):
    if not isinstance(payload, dict):
        raise InvalidInput('request must be an object')
    context = payload.get('context') or {}
    if not isinstance(context, dict):
        raise InvalidInput('context must be an object')
    language = payload.get('language', payload.get('lang', 'en'))
    if not isinstance(language, str):
        raise InvalidInput('language must be a string')
    language = LANGUAGE_ALIASES.get(language, language)
    if language not in LANGUAGE_NAMES:
        raise InvalidInput('unsupported language')
    out = {'language': language}
    for key, default in [('question',''), ('menu_name', context.get('selected_menu') or ''),
                         ('image',''), ('request_type',''), ('note',''), ('spice_preference','default')]:
        value = payload.get(key, default)
        if value is None and key == 'menu_name':
            value = ''
        if not isinstance(value, str):
            raise InvalidInput(f'{key} must be a string')
        out[key] = value.strip()
    for key, default in [('history',context.get('history', [])),
                         ('menu_items',context.get('recognized_menu', [])),
                         ('allergies',context.get('allergies', [])),
                         ('dietary_preferences',context.get('dietary_preferences', [])),
                         ('restrictions', []), ('cart',payload.get('items', []))]:
        value = payload.get(key, default)
        if not isinstance(value, list):
            raise InvalidInput(f'{key} must be a list')
        out[key] = value
    if len(out['question']) > 4000 or len(out['history']) > 20 or len(out['cart']) > 50:
        raise InvalidInput('request size exceeded')
    for msg in out['history']:
        if not isinstance(msg, dict) or msg.get('role') not in ('user','assistant','ai') or not isinstance(msg.get('content',msg.get('text')),str):
            raise InvalidInput('invalid history message')
    out['history'] = [{'role':'assistant' if m['role']=='ai' else m['role'],
                       'content':m.get('content',m.get('text'))[:4000]} for m in out['history']]
    for key in ('allergies','dietary_preferences','restrictions'):
        if not all(isinstance(x,str) and len(x)<=100 for x in out[key]):
            raise InvalidInput(f'invalid {key}')
    if not all(isinstance(m,dict) and isinstance(m.get('menu_name_ko',m.get('ko','')),str) for m in out['menu_items']):
        raise InvalidInput('invalid menu_items')
    # Accept the UI cart shape only with a matching scanned-menu ID.
    menus = {m.get('id'):m for m in out['menu_items'] if m.get('id')}
    cart = []
    for item in out['cart']:
        if not isinstance(item,dict):
            raise InvalidInput('invalid cart item')
        item = dict(item)
        if 'menu_name_ko' not in item and item.get('id') in menus:
            menu = menus[item['id']]
            item['menu_name_ko'] = menu.get('menu_name_ko',menu.get('ko'))
        item['quantity'] = item.get('quantity',item.get('qty',1))
        item.pop('qty',None); item.pop('id',None)
        cart.append(item)
    out['cart'] = cart
    flag = payload.get('vision_to_rag',False)
    if not isinstance(flag,bool):
        raise InvalidInput('vision_to_rag must be boolean')
    out['vision_to_rag'] = flag
    return out


RESPONSE_FIELDS = ('question','language','menu_name','intent','query','queries','retries','documents','context',
                   'sources','menu_items','answer','status','error','trace','attempts','missing_menus',
                   'order','warnings','elapsed_time','allergen_evidence','retrieval_mode')


def response_from_state(state):
    result = {key: state[key] for key in RESPONSE_FIELDS if key in state}
    # Fail during development instead of leaking LangChain objects into a future API.
    json.dumps(result, ensure_ascii=False, allow_nan=False)
    return result
