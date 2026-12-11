from src.vision.adapter import recognize, VisionUnavailable
from src.graph.menu_catalog import canonical, find_dishes
from .common import mark, finish, failure


def make_vision_node(services):
    def vision_node(state):
        trace = mark(state,'vision')
        try:
            result = recognize(services.vision,state.get('image',''))
            items = result['items']
            if not items:
                return {**failure(state,'vision_error'),'trace':trace,'menu_items':[]}
            update = {'menu_items':items,'warnings':result.get('warnings',[]),'trace':trace,
                      'status':'ok','answer':'\n'.join(m['menu_name_ko'] for m in items),**finish(state)}
            if state.get('vision_to_rag'):
                menu = state.get('menu_name','')
                confirmed = [m for m in items if m.get('status', 'matched') == 'matched' and m.get('menu_name_ko')]
                if not menu and len(confirmed)==1:
                    menu = confirmed[0]['menu_name_ko']
                if menu and not any(m['menu_name_ko'] == menu for m in confirmed):
                    return {**update, **failure(state, 'need_menu')}
                if not menu and not state.get('comparison'):
                    return {**update,**failure(state,'need_menu')}
                if not menu and not state.get('target_menus'):
                    return {**update,**failure(state,'need_menu')}
                update.update(menu_name=menu,target_menus=state.get('target_menus') or [menu],status='vision_ready',answer='')
            return update
        except Exception as exc:
            return {**failure(state,'vision_unavailable' if isinstance(exc,VisionUnavailable) else 'vision_error',exc),
                    'menu_items':[],'trace':trace}
    return vision_node
