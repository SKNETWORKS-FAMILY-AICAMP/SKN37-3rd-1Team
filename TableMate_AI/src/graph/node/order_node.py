import re
from src.ordering.templates import generate_order, ALLERGENS, DIETS
from src.ordering.schemas import OrderRequest
from .common import mark, failure, finish

NUMBERS = {'one':1,'two':2,'three':3,'four':4,'five':5,'한':1,'두':2,'세':3,'一':1,'二':2,'两':2,'兩':2}


def quantity(question):
    match = re.search(r'(-?\d+)',question)
    if match:
        return int(match[1])
    for word,num in NUMBERS.items():
        if re.search(r'(?<![a-z])'+re.escape(word)+r'(?![a-z])',question.casefold()):
            return num
    return 1


def order_node(state):
    trace = mark(state,'order')
    items = list(state.get('cart',[]))
    if not items:
        if not state.get('menu_name'):
            return {**failure(state,'need_menu'),'trace':trace}
        # Multiple dishes in prose need explicit quantities per item rather than a guess.
        from src.graph.menu_catalog import find_dishes
        if len(find_dishes(state['question']))>1:
            return {**failure(state,'need_menu'),'trace':trace}
        items = [{'menu_name_ko':state['menu_name'],'quantity':quantity(state['question'])}]
    allergies, diets = list(state.get('allergies',[])), list(state.get('dietary_preferences',[]))
    other_restrictions = []
    for restriction in state.get('restrictions',[]):
        allergy = next((key for key, words in ALLERGENS.items() if restriction.casefold() in {key.casefold(),*(word.casefold() for word in words)}),None)
        diet = next((key for key in DIETS if restriction.casefold()==key.casefold()),None)
        if allergy:
            allergies.append(allergy)
        elif diet:
            diets.append(diet)
        else:
            other_restrictions.append(restriction)
    note = state.get('note','')
    if not note:
        # Preserve additional free-form requests rather than silently losing them.
        chunks = state['question'].split(',',1)
        if len(chunks)>1:
            note = chunks[1].strip()
        elif 'less spicy' in state['question'].casefold():
            note = 'less spicy'
        elif 'sauce on the side' in state['question'].casefold():
            note = 'sauce on the side'
    if other_restrictions:
        note = '\n'.join(filter(None,[note,'Dietary request: '+', '.join(other_restrictions)]))
    try:
        # Existing backend template supports ko/en/ja/zh. Traditional Chinese is explicit unsupported here.
        unsupported_translation = state['language'] not in ('ko', 'en', 'ja', 'zh')
        request = OrderRequest(items=items,language='ko' if unsupported_translation else state['language'],note=note,
                               allergies=list(dict.fromkeys(allergies)),
                               dietary_preferences=list(dict.fromkeys(diets)),
                               spice_preference=state.get('spice_preference','default'))
        result = generate_order(request).model_dump(mode='json')
        if unsupported_translation:
            result.update(language=state['language'], translated_text='', translation_complete=False,
                          untranslated_requests=list(dict.fromkeys(result['untranslated_requests'] + ['order_translation_unavailable'])))
        return {'order':result,'answer':result['korean_text']+'\n\n'+result['translated_text']+'\n\n'+result['safety_notice'],
                'status':'ok','warnings':['order_translation_unavailable'] if unsupported_translation else [], 'trace':trace,**finish(state)}
    except Exception as exc:
        return {**failure(state,'invalid_input',exc),'trace':trace}
