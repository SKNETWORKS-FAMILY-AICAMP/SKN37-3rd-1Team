"""2026-12-11 수정의 회귀 테스트 (docs/PATCH_2026-12-11.md).

1. 대화(LangGraph)가 연결돼 있어도, 요리 이름 없이 낱말로 찾는 말("가리비")은 수집한 전체 자료에서 찾아 카드로 보여 준다.
   문장으로 된 질문과 요리 이름이 있는 질문은 그대로 LangGraph 가 답한다.
2. 주문문은 장바구니·설정이 달라지면 다시 받는다. 직원에게 보여 주는 글에는 손님에게 하는 안내를 붙이지 않는다.
"""
import shutil

import pytest

from tests.test_integration import chat, payload  # noqa: F401  (chat 은 pytest 픽스처)
from tests.test_screen_logic import js

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node 가 없으면 화면 코드 시험을 건너뜀")

# 서버(전체 자료 찾기)와 LangGraph 를 흉내 낸다. calls 에 어디에 물었는지 남긴다.
BACKEND = """
  API.live = true; API.chat = true; const calls = [];
  const raw = name => ({ name_ko: name, names: { ko: name, en: '' }, name_source: 'menu800', roman: '', category: '구이 [Gui]', desc: { ko: '', en: '' },
    ingredients: [], allergens: [], observations: 1, spicy_levels: {}, recipes: [] }); // 서버가 주는 요리 한 개의 모양
  const lookup = { '가리비': { names: ['가리비구이', '가리비관자'], named: false, terms: ['가리비'] },
                   '가리비구이가 뭐예요?': { names: ['가리비구이'], named: true, exact: true, terms: ['가리비구이'] },
                   '반찬은 리필 되나요?': { names: ['숯불양념구이무한리필'], named: false, terms: ['리필'] } };
  callBackend = async (kind, p) => {
    calls.push(kind === 'catalog' && p.mention ? 'lookup' : kind);
    if (kind === 'chat') return { text: 'LangGraph 가 쓴 답' };
    const hit = lookup[p.mention] || { names: [], terms: [] };
    return { dishes: hit.names.map(raw), total: hit.names.length, named: !!hit.named, exact: !!hit.exact, terms: hit.terms };
  };
"""


@needs_node
def test_a_word_search_shows_dishes_from_the_collected_data_even_when_chat_is_connected():
    result = js(f"""(async () => {{ {BACKEND}
      const a = await sendChatMessage('가리비'); return {{ intent: a.intent, names: (a.ids || []).map(id => menu(id).ko), total: a.total, calls, html: answerHTML(a) }}; }})()""")
    assert result["intent"] == "search" and result["names"] == ["가리비구이", "가리비관자"] and result["total"] == 2
    assert result["calls"] == ["lookup"]  # LangGraph 에는 묻지 않았다
    assert "가리비구이" in result["html"] and "add(" in result["html"]  # 카드와 담기 단추


@needs_node
def test_a_sentence_question_still_goes_to_langgraph_even_if_a_word_matches_a_dish():
    result = js(f"""(async () => {{ {BACKEND}
      const a = await sendChatMessage('반찬은 리필 되나요?'); return {{ text: a.text, ref: a.ref || null, calls }}; }})()""")
    assert result == {"text": "LangGraph 가 쓴 답", "ref": None, "calls": ["lookup", "chat"]}


@needs_node
def test_a_question_naming_a_dish_goes_to_langgraph_and_gets_buttons_for_that_dish():
    result = js(f"""(async () => {{ {BACKEND}
      const a = await sendChatMessage('가리비구이가 뭐예요?'); return {{ text: a.text, dish: a.ref && menu(a.ref.menu).ko, calls, html: answerHTML(a) }}; }})()""")
    assert result["text"] == "LangGraph 가 쓴 답" and result["dish"] == "가리비구이" and result["calls"] == ["lookup", "chat"]
    assert "openFood(" in result["html"] and "add(" in result["html"]


@needs_node
def test_scanned_menu_questions_and_typed_intents_are_not_looked_up_first():
    result = js(f"""(async () => {{ {BACKEND}
      scannedMenu = [{{ id: 'x', ko: '비빔밥', price: 9000 }}];
      await sendChatMessage('비빔밥 매워요?'); await sendChatMessage('Does it contain peanuts?'); return calls; }})()""")
    assert result == ["chat", "chat"]


@needs_node
def test_asking_about_the_open_dish_goes_to_langgraph_with_that_dish_selected():
    """요리 상세의 "이 요리에 대해 AI에게 묻기": 전체 자료를 먼저 찾아보지 않고, 그 요리를 고른 채로 LangGraph 에 묻는다."""
    result = js(f"""(async () => {{ {BACKEND}
      let sent = null; const real = callBackend; callBackend = async (kind, p) => {{ if (kind === 'chat') sent = p; return real(kind, p); }};
      userProfile.language = 'ko'; scrollChat = () => {{}}; const id = dish('된장찌개'); selectedFood = id; askAboutDish(); await new Promise(r => setTimeout(r, 100));
      const a = chatMessages[chatMessages.length - 1];
      return {{ calls, message: sent.message, selected: sent.selected === id, text: a.text, buttons: answerHTML(a).includes('add(') }}; }})()""")
    assert result == {"calls": ["chat"], "message": "된장찌개에 대해 알려 주세요.", "selected": True, "text": "LangGraph 가 쓴 답", "buttons": True}


@needs_node
def test_asking_from_the_dining_guide_goes_to_langgraph_with_the_ordered_dish_selected():
    """식사 가이드(주문한 뒤)의 "이 요리에 대해 AI에게 묻기": 주문한 그 요리를 고른 채로 LangGraph 에 묻는다."""
    result = js(f"""(async () => {{ {BACKEND}
      let sent = null; const real = callBackend; callBackend = async (kind, p) => {{ if (kind === 'chat') sent = p; return real(kind, p); }};
      userProfile.language = 'ko'; scrollChat = () => {{}}; const a = dish('삼겹살'), b = dish('된장찌개');
      cartItems = [{{ id: a, qty: 1 }}, {{ id: b, qty: 1 }}]; API.chat = false; placedOrder(); API.chat = true; selectedFood = null;
      askAboutDish(b); await new Promise(r => setTimeout(r, 100));
      return {{ calls, message: sent.message, selected: sent.selected === b, text: chatMessages[chatMessages.length - 1].text }}; }})()""")
    assert result == {"calls": ["chat"], "message": "된장찌개에 대해 알려 주세요.", "selected": True, "text": "LangGraph 가 쓴 답"}


@needs_node
def test_chat_failure_is_still_reported_as_insufficient():
    result = js(f"""(async () => {{ {BACKEND}
      const real = callBackend; callBackend = async (kind, p) => {{ if (kind === 'chat') throw Error('down'); return real(kind, p); }};
      const a = await sendChatMessage('가리비구이가 뭐예요?'); return {{ intent: a.intent, ref: a.ref || null }}; }})()""")
    assert result == {"intent": "insufficient", "ref": None}


@needs_node
@pytest.mark.parametrize(
    "message, terms, expected",
    [
        ("가리비", ["가리비"], True),
        ("가리비 들어간 음식", ["가리비"], True),
        ("가리비가 들어간 요리는 뭐가 있어요?", ["가리비"], True),
        ("두부 들어간 찌개", ["두부", "찌개"], True),
        ("seafood dishes", ["seafood"], True),
        ("Do you have any chicken dishes?", ["chicken"], True),
        ("ホタテ料理はありますか", ["ホタテ"], True),
        ("扇贝的菜有哪些", ["扇贝"], True),
        ("món có sò điệp", ["sò điệp"], True),
        ("อาหารที่มีหอยเชลล์", ["หอยเชลล์"], True),
        ("makanan dengan kerang", ["kerang"], True),
        ("이 음식에 가리비가 들어가나요?", ["가리비"], False),
        ("가리비 알레르기가 있어요", ["가리비"], False),
        ("반찬은 리필 되나요?", ["리필"], False),
        ("Does it contain peanuts?", ["peanuts"], False),
        ("Is the scallop dish spicy?", ["scallop"], False),
        ("このホタテは生ですか", ["ホタテ"], False),
    ],
)
def test_only_plain_searches_count_as_a_search(message, terms, expected):
    assert js(f"isDishSearch({message!r}, {terms!r})") is expected


ORDER = """
  API.chat = true; scannedMenu = [{ id: 'x', ko: '비빔밥', price: 9000 }]; cartItems = [{ id: 'x', qty: 2 }]; userProfile.allergies = [];
  let asked = 0, fail = false;
  callBackend = async (kind, p) => { if (fail) throw Error('down'); asked++; return { text: `비빔밥 ${p.cart[0].qty}개 주세요.` + (p.profile.allergies.length ? ' 알레르기: ' + p.profile.allergies.join() : '') }; };
  const settle = () => new Promise(r => setTimeout(r, 30));
"""


@needs_node
def test_order_text_is_fetched_again_when_the_profile_or_cart_changed():
    result = js(f"""(async () => {{ {ORDER}
      await prepareOrder(); const first = orderMessage(cartItems);
      await prepareOrder(); const askedForSameCart = asked;                   // 달라진 것이 없으면 다시 묻지 않는다
      userProfile.allergies = ['peanut']; const pending = orderView();        // 설정에서 알레르기를 추가하고 주문 화면으로 돌아옴
      await settle(); const second = orderMessage(cartItems);
      cartItems[0].qty = 5; orderView(); await settle();
      return {{ first, askedForSameCart, pending: !pending.includes('주세요'), second, third: orderMessage(cartItems), asked, view: currentView }}; }})()""")
    assert result["first"] == "비빔밥 2개 주세요." and result["askedForSameCart"] == 1
    assert result["pending"] is True  # 옛 주문문을 보여 주지 않고 준비 중으로 둔다
    assert result["second"] == "비빔밥 2개 주세요. 알레르기: peanut"
    assert result["third"] == "비빔밥 5개 주세요. 알레르기: peanut" and result["asked"] == 3 and result["view"] == "order"


@needs_node
def test_when_the_order_text_cannot_be_fetched_again_the_screen_returns_to_the_cart():
    result = js(f"""(async () => {{ {ORDER}
      await prepareOrder(); fail = true; cartItems[0].qty = 3; orderView(); await settle();
      const afterFailure = {{ view: currentView, text: orderMessage(cartItems) }};
      await prepareOrder(); return {{ afterFailure, stillInCart: currentView }}; }})()""")
    assert result == {"afterFailure": {"view": "cart", "text": ""}, "stillInCart": "cart"}


@needs_node
def test_without_chat_the_order_text_is_made_on_the_screen_as_before():
    result = js("""(async () => { API.chat = false; scannedMenu = [{ id: 'x', ko: '비빔밥', price: 9000 }]; cartItems = [{ id: 'x', qty: 2 }]; userProfile.allergies = [];
      await prepareOrder(); return { view: currentView, text: orderMessage(cartItems), shown: orderView().includes('비빔밥 두 개 주세요.') }; })()""")
    assert result == {"view": "order", "text": "비빔밥 두 개 주세요.", "shown": True}


@needs_node
def test_the_note_for_the_guest_is_on_the_order_screen_in_the_guests_language():
    html = js("""(() => { API.chat = false; userProfile.language = 'en'; scannedMenu = [{ id: 'x', ko: '비빔밥', price: 9000 }]; cartItems = [{ id: 'x', qty: 1 }]; return orderView(); })()""")
    assert "confirm with the staff before ordering" in html


def test_order_text_for_staff_carries_no_note_for_the_guest(vision, chat):  # noqa: F811
    request = payload(vision, request_type="order", cart=[{"id": "chosen", "qty": 2}])
    text = chat(request)["text"]
    assert text == chat.result(request)["order"]["korean_text"] and "sources" not in chat(request)
    assert text.startswith("비빔밥 2개") and "식당에 확인해" not in text


def test_an_order_that_cannot_be_made_is_a_failure_not_a_sentence(vision, chat):  # noqa: F811
    with pytest.raises(ValueError):
        chat(payload(vision, request_type="order", cart=[{"id": "chosen", "qty": 0}]))


def test_http_order_failure_is_not_returned_as_text(vision, monkeypatch):
    from fastapi.testclient import TestClient

    import src.integration.chat as module
    from menuvision.server import create_app
    from src.graph import Services

    original = module.ChatAdapter
    monkeypatch.setattr(module, "ChatAdapter", lambda v: original(v, Services(llm=None, use_semantic=False)))
    client = TestClient(create_app(vision))
    good = client.post("/api/chat", json=payload(vision, request_type="order", cart=[{"id": "chosen", "qty": 2}]))
    assert good.status_code == 200 and good.json()["text"].startswith("비빔밥 2개") and "식당에 확인해" not in good.json()["text"]
    bad = client.post("/api/chat", json=payload(vision, request_type="order", cart=[{"id": "chosen", "qty": 0}]))
    assert bad.status_code == 500 and "text" not in bad.json()


def test_the_answer_text_carries_no_file_names_or_error_names(vision, chat, caplog):  # noqa: F811
    """말풍선에 `[Sources] … menu800.csv · csv_…` 나 `[semantic_search_error: …]` 가 나오지 않게: 답 글에는 답만, 근거는 따로, 경고는 서버 기록으로."""
    import logging

    with caplog.at_level(logging.WARNING, logger="src.integration.chat"):
        reply = chat(payload(vision, language="vi", message="Món này có thịt bò không?"))  # 번역 모델이 없어 경고가 생기는 경우
    assert set(reply) == {"text", "sources"} and reply["sources"]
    for inside in ("[Sources]", ".csv", "csv_", "integration_bibimbap", "_unavailable", "Error"):
        assert inside not in reply["text"], inside
    assert set(reply["sources"][0]) <= {"menu_name", "source_type", "source_url", "file_name", "chunk_id"}
    assert "translation_unavailable" in caplog.text  # 경고는 사라지지 않고 서버 기록에 남는다


@needs_node
def test_the_screen_shows_the_grounds_in_a_folded_sources_block():
    result = js(f"""(async () => {{ {BACKEND}
      const real = callBackend; callBackend = async (kind, p) => kind === 'chat' ? {{ text: '된장을 풀어 끓인 찌개입니다.', sources: [
        {{ menu_name: '된장찌개', source_type: 'menu800', file_name: 'menu800.csv', chunk_id: 'csv_532320c73eac5253' }},
        {{ menu_name: '된장찌개', source_type: 'aihub', file_name: 'aihub_menu_korean_clean.csv', chunk_id: 'csv_c7f398733b5bb0b9' }},
        {{ menu_name: '된장찌개', source_type: 'aihub', chunk_id: 'csv_other' }}, {{ menu_name: '된장찌개', source_type: 'unknown_kind' }} ] }} : real(kind, p);
      userProfile.language = 'en'; const a = await sendChatMessage('반찬은 리필 되나요?'); const html = answerHTML(a);
      return {{ text: a.text, kept: a.sources.length, html, lines: (html.match(/<div>/g) || []).length, plain: answerHTML({{ text: '답' }}) }}; }})()""")
    assert result["text"] == "된장을 풀어 끓인 찌개입니다." and result["kept"] == 4
    assert "<details><summary>Sources</summary>" in result["html"] and result["lines"] == 2  # 같은 요리·같은 자료는 한 줄로
    assert "Korean Food Promotion Institute" in result["html"] and "AI Hub food menu dataset" in result["html"]
    assert ".csv" not in result["html"] and "csv_" not in result["html"]  # 파일 이름·조각 번호는 화면에 쓰지 않는다
    assert "<details>" not in result["plain"]  # 근거가 없는 답에는 출처 칸이 없다


def test_an_answer_that_found_no_grounds_lists_no_sources(vision):
    """"제공된 데이터에서 확인할 수 없습니다" 라는 답 아래에 출처가 붙으면 앞뒤가 맞지 않는다."""
    from src.graph import Services
    from src.integration.chat import ChatAdapter
    from src.integration.vision import MenuVisionOCRProvider

    adapter = ChatAdapter(vision, Services(llm=None, use_semantic=False, vision=MenuVisionOCRProvider(vision)))
    # [2026-12-11 변경] 이전: 질문 "찌개" (근거를 못 찾는 질문으로 썼다).
    # 이유: LangGraph 가 '찌개'를 음식 종류 검색으로 보고 찌개 목록(김치찌개·된장찌개…)을 근거와 함께 답하게 됐다.
    #       근거를 못 찾는 질문으로는 자료에 요리 이름 없이 재료 낱말만 있는 "가리비" 를 쓴다(LangGraph 답: 확인할 수 없습니다).
    result = adapter.result({"message": "가리비", "language": "ko"})
    reply = adapter({"message": "가리비", "language": "ko"})
    assert result["status"] != "ok" and "sources" in reply and reply["sources"] == [] and reply["text"]

