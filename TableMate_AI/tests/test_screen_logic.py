"""화면 코드(web/src/app.js)의 계산 부분을 실제 코드 그대로 시험한다. (node 로 실행. 브라우저·네트워크 불필요)

매운 정도 판단, 알레르기 관련 재료, 기호에 맞는 추천, 분류 묶기처럼 틀리면 사용자가 잘못된 안내를 받는 부분이다.
요리 자료는 모두 테스트용으로 지어낸 것이다.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node 가 없으면 화면 코드 시험을 건너뜀")

# 지어낸 요리를 화면에 등록하는 도우미. dish(이름, {desc, ing, alg, cat, seen, spicy}) → 메뉴 id
PRELUDE = """
const dish = (name, o = {}) => registerDish({ name_ko: name, names: { ko: name, en: o.en || '' }, name_source: 'menu800', roman: '', category: o.cat || '찌개 [Jjigae]',
  desc: { ko: o.desc || '', en: o.descEn || '' }, ingredients: (o.ing || []).map(ko => ({ ko, count: 1, names: {} })), allergens: (o.alg || []).map(ko => ({ ko, count: 1 })),
  observations: o.seen == null ? 1 : o.seen, spicy_levels: o.spicy || {}, recipes: [] });
const names = ids => ids.map(id => menu(id).ko);
const POOL = () => [
  dish('김치찌개', { seen: 13, ing: ['김치', '돼지고기'], alg: ['돼지고기'] }),
  dish('된장찌개', { seen: 12, ing: ['된장', '두부'], alg: ['대두'] }),
  dish('물냉면', { seen: 11, cat: '면 [Myeon]', ing: ['메밀면', '계란'], alg: ['메밀', '계란'] }),
  dish('순두부찌개', { seen: 9, ing: ['두부', '계란'], desc: '순두부를 넣어 얼큰하게 끓인 찌개이다.' }),
  dish('부대찌개', { seen: 8, ing: ['햄', '소시지', '라면'] }),
  dish('삼계탕', { seen: 8, cat: '탕 [Tang]', ing: ['닭', '인삼'], alg: ['닭고기'] }),
  dish('치즈김밥', { seen: 6, cat: '밥 [Bap]', ing: ['치즈', '김', '쌀'], alg: ['우유'], desc: '김밥의 기본 재료에 치즈를 넣어 싼다.' }),
  dish('백반', { seen: 5, cat: '상차림 [Sangcharim]', desc: '밥과 국, 반찬으로 차린 한 상이다.' }),
  dish('떡국', { seen: 4, cat: '면 [Myeon]', ing: ['소고기', '계란', '가래떡'], desc: '가래떡을 육수에 끓인다. 닭고기나 해물을 넣기도 한다.' }),
  dish('닭곰탕', { seen: 3, cat: '탕 [Tang]', ing: ['닭'] }),
  dish('해물파전', { seen: 3, cat: '전 [Jeon]', ing: ['밀가루', '오징어'], alg: ['밀'] }),
  dish('김밥', { seen: 2, cat: '밥 [Bap]', ing: ['김', '쌀'], desc: '단무지, 시금치, 달걀지단, 햄 등을 넣어 만다.' }),
];
const who = (o = {}) => ({ allergies: [], diet: [], tastes: [], spice: 2, ...o });
const wish = (o = {}) => ({ mild: false, spicy: false, cats: [], foods: [], avoid: [], veg: false, ...o });
"""


def js(expression: str):
    """화면 코드 안에서 식을 계산해 그 값을 돌려준다."""
    result = subprocess.run(
        ["node", str(ROOT / "tests" / "js" / "run_screen.js")], input=f"(() => {{ {PRELUDE}\nreturn ({expression}); }})()",
        capture_output=True, text=True, encoding="utf-8", timeout=60,
    )  # fmt: skip
    assert result.returncode == 0, result.stderr[-2000:]
    return json.loads(result.stdout)


# ── 매운 정도 ────────────────────────────────────────────────
def test_spice_uses_the_record_first_and_words_only_as_a_hint():
    got = js("""Object.fromEntries([
      ['기록', dish('아무찌개', { spicy: { '2': 1, '1': 3 } })],
      ['이름', dish('김치볶음밥', {})],
      ['설명', dish('동태탕', { desc: '고춧가루 등을 넣어 얼큰하게 끓인 탕이다. 고춧가루를 넣지 않고 맑게 끓이기도 한다.' })],
      ['재료', dish('비빔국수', { ing: ['소면', '고추장'] })],
      ['안매움', dish('백김치', { desc: '고춧가루를 넣지 않아 맵지 않고 청량한 맛이다.' })],
      ['뺀요리', dish('맑은탕', { desc: '고춧가루 없이 맑게 끓인다.' })],
      ['모름', dish('삼계탕', { desc: '닭에 인삼을 넣고 푹 끓인다.' })],
    ].map(([k, id]) => [k, spiceOf(menu(id))]))""")
    assert got["기록"] == {"level": 2, "may": False}  # 기록이 여러 개면 가장 매운 쪽
    for key in ("이름", "설명", "재료"):
        assert got[key] == {"level": None, "may": True}, key
    for key in ("안매움", "뺀요리", "모름"):  # 기록이 없으면 '안 맵다'고 하지 않고 '기록 없음'으로 둔다
        assert got[key] == {"level": None, "may": False}, key


def test_too_spicy_follows_the_setting():
    got = js("""(() => { const may = menu(dish('김치찌개')), two = menu(dish('매운탕', { spicy: { '2': 1 } })), plain = menu(dish('곰탕'));
      return [0, 1, 2, 3].map(spice => [overSpice(may, who({ spice })), overSpice(two, who({ spice })), overSpice(plain, who({ spice }))]); })()""")
    assert got == [[True, True, False], [True, True, False], [False, False, False], [False, False, False]]


def test_spice_is_shown_without_claiming_a_dish_is_mild():
    got = js("""(() => { userProfile.language = 'en'; userProfile.spice = 1;
      return [spiceHTML(menu(dish('매운탕', { spicy: { '3': 1 } }))), spiceHTML(menu(dish('김치찌개'))), spiceHTML(menu(dish('곰탕')))]; })()""")
    assert "3/3" in got[0] and "Spicier than your setting" in got[0]
    assert "May be spicy" in got[1] and "/3" not in got[1]
    assert "No record" in got[2] and "0/3" not in got[2]


# ── 알레르기·식이 제한 ───────────────────────────────────────
def test_allergen_related_ingredients_are_listed_and_mine_are_marked():
    got = js("""(() => { userProfile.language = 'en'; userProfile.allergies = ['egg']; userProfile.diet = [];
      const m = menu(dish('부추전', { cat: '전 [Jeon]', ing: ['부추', '계란', '밀가루'], alg: ['계란', '밀'] }));
      return { keys: allergenKeys(m), mine: conflicts(m), html: dishFacts(m), none: dishFacts(menu(dish('공기밥', { ing: ['쌀'] }))) }; })()""")
    assert sorted(got["keys"]) == ["egg", "wheat"] and got["mine"] == ["egg"]
    assert "Allergen-related ingredients" in got["html"] and "Spice level" in got["html"]
    assert '<span class="chip warn">Eggs</span>' in got["html"] and '<span class="chip plain">Wheat</span>' in got["html"]
    assert "safe" not in got["none"].lower() and "chip warn" in got["none"]  # 기록이 없어도 '안전'이라고 하지 않고 직원 확인을 권한다


def test_short_words_do_not_match_inside_other_words():
    got = js("""(() => { const roll = menu(dish('계란말이', { ing: ['계란'], desc: '곱게 다진 채소를 넣고 둥글게 만다.' })), gimbap = menu(dish('김치김밥', { ing: ['김', '쌀'], desc: '달걀지단, 햄 등을 넣는다.' }));
      const crab = menu(dish('게장', { ing: ['게'] })), pancake = menu(dish('해물파전', { ing: ['밀가루'] }));
      return { roll: conflicts(roll, who({ allergies: ['shellfish'] })), ham: conflicts(gimbap, who({ diet: ['noPork'] })), egg: conflicts(gimbap, who({ allergies: ['egg'] })),
        hits: [foodHit(roll, 'seafood'), foodHit(crab, 'seafood'), foodHit(pancake, 'seafood'), foodHit(gimbap, 'pork')] }; })()""")
    assert got["roll"] == []  # '곱게'·'둥글게'의 '게'를 게(갑각류)로 보지 않는다
    assert got["ham"] == ["noPork"] and got["egg"] == ["egg"]  # 재료 기록에 없어도 설명에 드러나면 알린다
    assert got["hits"] == [0, 1, 2, 1]  # 0 없음 · 1 재료나 설명에 있음 · 2 이름에 있음


# ── 기호에 맞는 추천 ─────────────────────────────────────────
@pytest.mark.parametrize(
    "text, expected",
    [
        ("안 매운 국물 요리 추천해 주세요", {"mild": True, "cats": ["soup"]}),
        ("매운 면 요리 먹고 싶어요", {"spicy": True, "cats": ["noodles"]}),
        ("돼지고기 빼고 구이 추천", {"cats": ["grilled"], "avoid": ["pork"], "foods": []}),
        ("something with chicken, not spicy", {"mild": True, "foods": ["chicken"]}),
        ("a spicy noodle dish", {"spicy": True, "cats": ["noodles"]}),
        ("vegetarian dishes please", {"veg": True}),
        ("seafood pancake without pork", {"cats": ["pancake"], "avoid": ["pork", "seafood"]}),
        ("辛くない鍋料理のおすすめは？", {"mild": True, "cats": ["soup"]}),
        ("牛肉の焼き肉が食べたい", {"foods": ["beef"], "cats": ["grilled"]}),
        ("推荐不辣的牛肉菜", {"mild": True, "foods": ["beef"]}),
        ("想吃辣的麵", {"spicy": True, "cats": ["noodles"]}),
        ("Gợi ý món cơm không cay", {"mild": True, "cats": ["rice"]}),
        ("แนะนำอาหารเผ็ด", {"spicy": True}),
        ("แนะนำซุปที่ไม่เผ็ด", {"mild": True, "cats": ["soup"]}),
        ("Rekomendasi makanan tanpa babi", {"avoid": ["pork"], "foods": []}),
        ("Rekomendasikan sup ayam yang tidak pedas", {"mild": True, "cats": ["soup"], "foods": ["chicken"]}),
        ("món gà không cay", {"mild": True, "foods": ["chicken"]}),
        ("What is the price?", {"cats": [], "foods": []}),  # price 의 rice 에 걸리지 않는다
        ("Menu tahun ini apa?", {"foods": []}),  # tahun(해)의 tahu(두부)에 걸리지 않는다
        ("我想喝牛奶", {"foods": []}),
        ("hello", {"mild": False, "spicy": False, "cats": [], "foods": [], "avoid": [], "veg": False}),
    ],
)
def test_wishes_are_read_in_eight_languages(text, expected):
    got = js(f"readWishes({json.dumps(text, ensure_ascii=False)})")
    assert {key: got[key] for key in expected} == expected


def test_suggestions_put_often_seen_dishes_first_and_mix_the_kinds():
    assert js("names(suggestDishes(POOL(), wish(), who()))") == ["김치찌개", "된장찌개", "물냉면", "삼계탕", "치즈김밥"]  # 찌개는 둘까지만


def test_suggestions_leave_out_what_may_be_too_spicy_for_the_setting():
    assert js("names(suggestDishes(POOL(), wish(), who({ spice: 1 })))") == ["된장찌개", "물냉면", "부대찌개", "삼계탕", "치즈김밥"]
    assert js("names(suggestDishes(POOL(), wish({ mild: true }), who({ spice: 3 })))")[:2] == ["된장찌개", "물냉면"]
    assert js("names(suggestDishes(POOL(), wish({ spicy: true, cats: ['soup'] }), who({ spice: 0 })))") == ["김치찌개", "순두부찌개"]  # 물어본 것이 설정보다 먼저다


def test_suggestions_respect_allergies_and_diet_conservatively():
    egg = js("names(suggestDishes(POOL(), wish(), who({ allergies: ['egg'] })))")
    assert egg == ["김치찌개", "된장찌개", "삼계탕", "닭곰탕", "해물파전"]
    # 물냉면·순두부찌개·떡국: 재료 기록에 계란 / 김밥: 설명에 달걀 / 치즈김밥: 바탕 요리(김밥)의 기록 / 백반: 재료 기록이 없어 권하지 않음
    pork = js("names(suggestDishes(POOL(), wish(), who({ diet: ['noPork'] })))")
    assert pork == ["된장찌개", "물냉면", "순두부찌개", "삼계탕", "떡국"]
    assert js("names(suggestDishes(POOL(), wish({ veg: true }), who()))") == ["된장찌개", "물냉면", "순두부찌개"]  # 고기·생선이 기록에 보이는 요리는 뺀다
    unknown = js("(() => { const pool = [dish('백반', { desc: '밥과 국, 반찬으로 차린 한 상이다.' })]; return [names(suggestDishes(pool, wish(), who())), names(suggestDishes(pool, wish(), who({ allergies: ['egg'] })))]; })()")
    assert unknown == [["백반"], []]  # 재료 기록이 없는 요리: 제한이 없으면 후보, 제한이 있으면 권하지 않는다


def test_suggestions_follow_the_ingredient_and_kind_asked_for():
    assert js("names(suggestDishes(POOL(), wish({ mild: true, foods: ['chicken'] }), who()))") == ["닭곰탕", "삼계탕", "떡국"]  # 이름에 닭이 있는 요리가 먼저
    assert js("names(suggestDishes(POOL(), wish({ cats: ['noodles'] }), who()))") == ["물냉면", "떡국"]
    assert "해물파전" not in js("names(suggestDishes(POOL(), wish({ avoid: ['seafood'] }), who()))")
    assert js("names(suggestDishes(POOL(), wish({ cats: ['porridge'] }), who()))") == []


def test_liked_tastes_raise_a_dish():
    got = js("""(() => { const pool = [dish('가', { seen: 9, cat: '밥 [Bap]' }), dish('나', { seen: 4, cat: '탕 [Tang]', desc: '달콤한 양념에 재운다.' })];
      return [names(suggestDishes(pool, wish(), who())), names(suggestDishes(pool, wish(), who({ tastes: ['sweet'] })))]; })()""")
    assert got == [["가", "나"], ["나", "가"]]


def test_chat_answers_a_preference_question_with_dishes_from_the_data():
    got = js("""(async () => { userProfile.language = 'en'; userProfile.allergies = ['peanut']; userProfile.spice = 1;
      const typed = await sendChatMessage('Recommend a noodle dish, not spicy'), preset = await sendChatMessage('', QUESTIONS[7]);
      return { typed, preset, lines: answerLines(typed).map(l => l.s), html: answerHTML(typed), status: [answerStatus(typed), answerStatus({ intent: 'suggestNone' })], labels: wishLabels(preset) }; })()""")
    typed = got["typed"]
    assert typed["intent"] == "suggest" and typed["pool"] == 10 and 1 <= len(typed["ids"]) <= 5  # 데모: 샘플 요리 10개 안에서
    assert typed["wish"]["mild"] is True and typed["wish"]["cats"] == ["noodles"]
    assert got["lines"][0].startswith("Chosen from the 10 sample dishes")
    assert got["lines"][1] == "Conditions applied: Not spicy, Noodles, Left out when recorded: Peanuts"
    assert "confirm with the staff" in got["lines"][-1]  # 추천에도 직원 확인 안내가 붙는다
    assert got["html"].count('class="pick"') == len(typed["ids"]) and "add(" in got["html"] and "openFood(" in got["html"]
    assert got["preset"]["intent"] == "suggest" and got["labels"][0] == "Your spice setting"
    assert got["status"] == ["demo", "insufficient"]


def test_chat_keeps_the_other_kinds_of_questions():
    got = js("""(async () => { userProfile.language = 'ko'; const ask = async (text, preset) => (await sendChatMessage(text, preset)).intent;
      return [await ask('두 명이 30000원 안에서 추천해줘'), await ask('비빔밥에는 뭐가 들어가나요?'), await ask('xyzzy'), await ask('', QUESTIONS[4]), await ask('', QUESTIONS[6]), await ask('매콤한 거 뭐 있어요?')]; })()""")
    assert got == ["recommendNone", "describe", "insufficient", "recommendNone", "peanut", "suggest"]  # 금액이 있으면 스캔한 메뉴 안에서 조합을 찾는다


# ── 분류별 한식 ──────────────────────────────────────────────
RAW_CATEGORIES = [
    ("상차림 [Sangcharim]", 6), ("밥 [Bap]", 71), ("죽 [Juk]", 22), ("면 [Myeon]", 54), ("국 [Guk]", 49), ("탕 [Tang]", 55), ("찌개 [Jjigae]", 25),
    ("찜 [Jjim]", 55), ("볶음 [Bokkeum]", 51), ("조림 [Jorim]", 26), ("숙채 [Sukchae]", 28), ("생채 [Saengchae]", 38), ("전골 [Jeongol]", 17),
    ("적·산적 [Jeok And Sanjeok]", 2), ("구이 [Gui]", 78), ("장 [Jang]", 14), ("장아찌 [Jangajji]", 23), ("전 [Jeon]", 54), ("젓갈 [Jeotgal]", 15),
    ("회 [Hoe]", 24), ("김치 [Kimchi]", 22), ("만두 [Mandu]", 12), ("떡 [Tteok]", 21), ("한과 [Hangwa]", 18), ("음청류 [Eumcheongryu]", 20),
]  # 800선의 분류 이름과 요리 수  # fmt: skip


def test_data_categories_are_grouped_into_kinds_with_names_and_pictures():
    raw = [{"name": name, "count": count} for name, count in RAW_CATEGORIES]
    got = js(f"""(() => {{ userProfile.language = 'en'; const groups = groupCategories({json.dumps(raw, ensure_ascii=False)});
      return groups.map(g => [g.key, g.count, g.raw.length, t('cat.' + g.key), !!EMOJI[g.key]]); }})()""")
    by_key = {key: (count, parts) for key, count, parts, _, _ in got}
    assert sum(count for count, _ in by_key.values()) == 800 and "other" not in by_key  # 빠지는 요리도, '기타'로 떨어지는 분류도 없다
    assert by_key["soup"] == (104, 2) and by_key["grilled"] == (80, 2) and by_key["vegetable"] == (66, 2) and by_key["stew"] == (25, 1)
    assert [key for key, *_ in got][:4] == ["rice", "noodles", "soup", "stew"]  # 식사가 되는 종류가 먼저
    assert all(label and picture for *_, label, picture in got)
    assert js("[...window.__i18nMissing]") == []


def test_a_dish_chosen_from_the_list_can_be_ordered_without_a_price():
    got = js("""(() => { userProfile.language = 'en'; userProfile.allergies = ['soy']; userProfile.done = true;
      const a = dish('된장찌개', { en: 'Soybean Paste Stew', ing: ['된장', '두부'], alg: ['대두'] }), again = dish('된장찌개', { en: 'Soybean Paste Stew', ing: ['된장', '두부'], alg: ['대두'] }), b = dish('잡채', { cat: '숙채 [Sukchae]' });
      add(a, 2, false);
      return { same: a === again, id: a, title: title(menu(a)), priced: cartPriced(), kept: Object.keys(keptCatalogItems()), all: Object.keys(catalogItems).length,
        order: orderMessage(cartItems), cart: cartView(), page: orderView() }; })()""")
    assert got["same"] and got["id"].startswith("c") and got["title"] == "Soybean Paste Stew"
    assert got["priced"] is False and got["kept"] == [got["id"]] and got["all"] == 2  # 담은 요리만 저장한다
    assert got["order"].startswith("된장찌개 두 개 주세요.") and "대두(콩) 알레르기가 있습니다" in got["order"]
    for html in (got["cart"], got["page"]):
        assert 'class="facts"' in html and "Allergen-related ingredients" in html and '<span class="chip warn">Soy</span>' in html
        assert "₩0" not in html and "Price unknown" in html  # 가격을 모르면 0원이라고 하지 않는다
    assert "Check the spice level and allergen-related ingredients before you order." in got["page"]


# ── 요리 사진 ────────────────────────────────────────────────
def test_photo_is_used_only_from_the_photos_folder():
    got = js("""[
      usablePhoto({ url: 'photos/ab12.jpg', source: 'kto', author: '이범수', license: '공공누리 제1유형', page: 'https://phoko.visitkorea.or.kr/' }),
      usablePhoto({ url: 'photos/my/%EA%B9%80%EC%B9%98.PNG', source: '어딘가', page: 'javascript:alert(1)' }),
      usablePhoto({ url: 'https://example.com/a.jpg' }), usablePhoto({ url: 'photos/../index.html' }), usablePhoto({ url: 'photos/a.svg' }),
      usablePhoto({ url: 'photos/a.jpg?x=1' }), usablePhoto({ url: 7 }), usablePhoto(null), usablePhoto('photos/a.jpg'),
    ]""")
    assert got[0] == {"url": "photos/ab12.jpg", "source": "kto", "author": "이범수", "license": "공공누리 제1유형", "page": "https://phoko.visitkorea.or.kr/"}
    assert got[1] == {"url": "photos/my/%EA%B9%80%EC%B9%98.PNG", "source": "wikimedia", "author": "", "license": "", "page": ""}  # 모르는 출처, 링크가 아닌 주소는 버린다
    assert got[2:] == [None] * 7  # 밖의 주소, 폴더를 벗어나는 주소, 그림이 아닌 파일은 쓰지 않는다


def test_dish_with_a_photo_shows_it_with_its_source():
    got = js("""(() => { userProfile.language = 'en';
      const withPhoto = (name, photo) => { const id = dish(name, { en: name }); catalogItems[id].parts[0].candidates[0].photo = photo; return dishesOf(menu(id))[0]; };
      const kto = withPhoto('콩국수', { url: 'photos/ab12.jpg', source: 'kto', author: '한국관광공사 이범수', license: '공공누리 제1유형 (출처표시)', page: 'https://phoko.visitkorea.or.kr/' });
      const wiki = withPhoto('잡채', { url: 'photos/cd34.jpg', source: 'wikimedia', author: '<b>A & B</b>', license: 'CC BY-SA 4.0', page: 'https://commons.wikimedia.org/wiki/File:J.jpg' });
      const mine = withPhoto('김밥', { url: 'photos/my/%EA%B9%80%EB%B0%A5.jpg', source: 'mine', author: '', license: '', page: '' });
      const none = dishesOf(menu(dish('곰탕')))[0];
      return { pics: [pic(kto), pic(none)], credits: [photoCredit(kto), photoCredit(wiki), photoCredit(mine), photoCredit(none)], missing: [...window.__i18nMissing] }; })()""")
    photo, bowl = got["pics"]
    assert photo.startswith('<img class="pic" src="photos/ab12.jpg"') and 'loading="lazy"' in photo and 'onerror="picFailed(this)"' in photo
    assert bowl.startswith('<div class="pic fallback"')
    kto, wiki, mine, none = got["credits"]
    assert "Photo: Korea Tourism Organization (PhotoKorea)" in kto and '<span lang="ko">한국관광공사 이범수</span>' in kto and '<span lang="ko">공공누리 제1유형 (출처표시)</span>' in kto
    assert '<a href="https://phoko.visitkorea.or.kr/" target="_blank" rel="noopener noreferrer">View source</a>' in kto
    assert "The photo is for reference." in kto  # 사진과 실제 음식이 다를 수 있음을 함께 알린다
    assert "Wikimedia Commons · &lt;b&gt;A &amp; B&lt;/b&gt; · CC BY-SA 4.0" in wiki and "<b>A" not in wiki  # 받은 글은 글자로만 넣는다
    assert "Provided by the project team" in mine and "<a " not in mine
    assert none == "" and got["missing"] == []


# ── "AI 에게 묻기": 수집한 전체 자료에서 찾아 답하기 ───────────
# 서버(파이썬)의 응답을 정해 두고, 화면이 그 응답으로 무슨 답을 만드는지 본다. 서버 쪽 찾기는 test_service.py 가 확인한다.
CHAT_PRELUDE = """
const raw = (name, o = {}) => ({ name_ko: name, names: { ko: name, en: o.en || '' }, name_source: o.source || 'menu800', roman: '', category: o.cat || '구이 [Gui]', desc: { ko: o.desc || '' },
  ingredients: (o.ing || []).map(ko => ({ ko, count: 1, names: {} })), allergens: [], observations: 1, spicy_levels: {}, recipes: [] });
const calls = [];
const connect = answers => { API.live = true; API.dishes = 1873; callBackend = async (kind, payload) => { calls.push(payload);
  if (payload.mention != null) { const a = answers[payload.mention]; if (a instanceof Error) throw a; return a || { dishes: [], total: 0, named: false, exact: false, terms: [] }; }
  return payload.popular ? { dishes: [raw('된장찌개', { cat: '찌개 [Jjigae]' }), raw('잔치국수', { cat: '면 [Myeon]' }), raw('닭곰탕', { cat: '탕 [Tang]', ing: ['닭'] })] } : {}; }; };
const SCALLOP = raw('가리비구이', { desc: '가리비를 불판에 구워 초고추장에 찍어 먹는다.', ing: ['가리비'] });
const reply = async text => { const a = await sendChatMessage(text); return { intent: a.intent, status: a.status, named: a.named, total: a.total, terms: a.terms, picks: (a.ids || []).map(id => menu(id).ko),
  dish: a.ref && a.ref.menu ? menu(a.ref.menu).ko : a.ref ? 'demo:' + a.ref.demo : null, lines: answerLines(a).map(l => l.s), html: answerHTML(a) }; };
"""


def chat(expression: str):
    return js(f"(async () => {{ userProfile.language = 'ko'; {CHAT_PRELUDE}\nreturn ({expression}); }})()")


def test_a_word_is_searched_in_the_whole_collected_data():
    """'가리비'처럼 요리 이름의 일부만 써도 수집한 자료에서 찾은 요리를 보여 준다. (전에는 스캔한 메뉴와 샘플에서만 찾아 '정보 부족'이 나왔다)"""
    got = chat("""(connect({ '가리비': { dishes: [SCALLOP, raw('가리비관자', { source: 'aihub', ing: ['가리비'] }), raw('해물낙지전골', { desc: '가리비 등을 넣고 끓인다.' })], total: 3, named: false, exact: false, terms: ['가리비'] } }),
      await reply('가리비'))""")
    assert (got["intent"], got["status"], got["total"], got["picks"]) == ("search", "live", 3, ["가리비구이", "가리비관자", "해물낙지전골"])
    assert got["lines"][0] == "수집한 자료에서 ‘가리비’(으)로 찾은 요리는 3개입니다." and "직원에게 꼭 확인하세요" in got["lines"][-1]
    assert got["html"].count('class="pick"') == 3 and "주요 재료: 가리비." in got["html"]  # 설명이 없는 요리는 기록된 재료를 보여 준다


def test_a_dish_named_in_the_question_is_described_from_the_data():
    got = chat("""(connect({ '가리비구이는 어떤 음식인가요?': { dishes: [SCALLOP], total: 1, named: true, exact: true, terms: ['가리비구이'] } }),
      userProfile.allergies = ['shellfish'], await reply('가리비구이는 어떤 음식인가요?'))""")
    assert (got["intent"], got["status"], got["dish"]) == ("describe", "live", "가리비구이")
    assert got["lines"][0] == "가리비를 불판에 구워 초고추장에 찍어 먹는다."
    assert "매운 정도: 매울 수 있음" in got["lines"] and any(line.startswith("알레르기 관련 재료:") and "갑각류·조개류" in line for line in got["lines"])  # 주문 전에 볼 정보도 함께
    assert "주의할 수 있음: 갑각류·조개류" in got["lines"]
    assert "openFood(" in got["html"] and "add(" in got["html"]  # 답에서 바로 자세히 보기·담기


def test_search_and_recommendation_do_not_take_each_others_questions():
    got = chat("""(connect({
        '라면': { dishes: [raw('라면', { source: 'aihub', cat: '분식' }), raw('떡라면', { source: 'aihub', cat: '분식' })], total: 24, named: false, exact: true, terms: ['라면'] },
        '가리비 요리 추천해줘': { dishes: [SCALLOP], total: 1, named: false, exact: false, terms: ['가리비'] },
        '안 매운 국물 요리 추천해 주세요': { dishes: [raw('국물떡볶이', { source: 'aihub' })], total: 5, named: false, exact: false, terms: ['국물'] },
        '삼계탕과 닭곰탕은 뭐가 달라요?': { dishes: [raw('삼계탕'), raw('닭곰탕')], total: 2, named: true, exact: true, terms: ['삼계탕', '닭곰탕'] },
        '전복죽에 돼지고기 들어가나요?': { dishes: [raw('전복죽', { ing: ['전복', '쌀'] })], total: 1, named: true, exact: true, terms: ['전복죽'] },
      }), [await reply('라면'), await reply('가리비 요리 추천해줘'), await reply('안 매운 국물 요리 추천해 주세요'), await reply('삼계탕과 닭곰탕은 뭐가 달라요?'), await reply('전복죽에 돼지고기 들어가나요?'), await reply('닭'), await reply('xyzzy?')])""")
    ramen, scallop, soup, compare, pork, chicken, nothing = got
    assert (ramen["intent"], ramen["picks"]) == ("search", ["라면", "떡라면"]) and "24개" in ramen["lines"][0] and "그중 2개를 보여 드립니다" in ramen["lines"][1]  # 이름 그대로면 '면 요리 추천'이 아니라 그 이름으로 찾은 결과
    assert (scallop["intent"], scallop["picks"]) == ("search", ["가리비구이"])  # 추천을 부탁했지만 조건 낱말이 없으면 찾은 요리
    assert soup["intent"] == "suggest"  # 조건(맵지 않게, 국물)이 있으면 기호 추천
    assert (compare["intent"], compare["named"], compare["picks"]) == ("search", True, ["삼계탕", "닭곰탕"]) and compare["lines"][0] == "질문에 나온 요리의 자료입니다."
    assert (pork["intent"], pork["dish"]) == ("pork", "전복죽") and "돼지고기 기록이 없습니다" in pork["lines"][0]
    assert chicken["intent"] == "suggest"  # 찾은 요리가 없고 '닭'은 재료 조건이다
    assert nothing["intent"] == "insufficient" and "요리 이름이나 재료 이름" in nothing["lines"][0]


def test_scanned_menu_comes_first_and_the_data_is_not_asked_when_not_needed():
    got = chat("""(connect({}), scannedMenu = [{ id: 'm1', foodId: 'kimchi', ko: '김치찌개', price: 8000 }],
      [await reply('김치찌개는 어떤 음식인가요?'), calls.filter(c => c.mention != null).length, await reply('두 명이 30000원 안에서 추천해줘'), await reply('땅콩 들어갔는지 어떻게 물어봐요?'), calls.filter(c => c.mention != null).length])""")
    scanned, before, budget, peanut, after = got
    assert (scanned["intent"], scanned["dish"], scanned.get("status")) == ("describe", "김치찌개", None) and before == 0  # 스캔한 메뉴에 있는 요리는 그 메뉴로 답한다
    assert budget["intent"] in ("recommend", "recommendNone") and peanut["intent"] == "peanut" and after == 0  # 예산 추천·정해진 답에는 자료를 찾지 않는다


def test_chat_still_answers_when_the_lookup_fails_or_there_is_no_server():
    got = chat("""(connect({ '가리비': new Error('network') }), [await reply('가리비'),
      (API.live = false, await reply('비빔밥은 어떤 음식인가요?')), await reply('가리비')])""")
    failed, demo, offline = got
    assert failed["intent"] == "insufficient"  # 찾기가 실패해도 멈추지 않는다
    assert (demo["intent"], demo["dish"]) == ("describe", "demo:bibimbap")  # 서버가 없으면 샘플 요리로 답한다
    assert offline["intent"] == "insufficient"


def test_chat_header_says_what_the_answers_are_based_on_and_found_dishes_are_kept():
    got = chat("""(connect({ '가리비구이': { dishes: [SCALLOP], total: 1, named: true, exact: true, terms: ['가리비구이'] } }), scannedMenu = DEMO.map(r => ({ id: r[0], foodId: r[0], ko: r[1], price: r[2] })),
      await (async () => { const live = chatView(); const a = await sendChatMessage('가리비구이'); chatMessages = [{ role: 'user', text: '가리비구이' }, { role: 'assistant', ...a }];
        const kept = Object.values(keptCatalogItems()).map(m => m.ko); scannedMenu = []; const noMenu = chatView(); API.live = false; return { live, noMenu, demo: chatView(), kept }; })())""")
    assert "수집한 한식 자료에서 요리를 찾아 답합니다" in got["live"] and "수집한 요리 1873개에서 찾습니다" in got["live"] and "스캔한 메뉴 10개" in got["live"]
    assert "참고 중" not in got["live"]  # '메뉴 10개 참고 중'은 그 10개만 본다는 뜻으로 읽혔다
    assert "수집한 요리 1873개에서 찾습니다" in got["noMenu"] and "스캔한 메뉴" not in got["noMenu"]
    assert "데모: 준비된 종류의 질문에만 답합니다" in got["demo"] and "스캔한 메뉴 없음" in got["demo"] and "수집한 요리" not in got["demo"]
    assert got["kept"] == ["가리비구이"]  # 답에 나온 요리는 새로 고쳐도 남게 저장한다


def test_the_longest_matching_name_on_the_scanned_menu_is_chosen():
    got = js("""(() => { userProfile.language = 'zh-Hans'; scannedMenu = DEMO.map(r => ({ id: r[0], foodId: r[0], ko: r[1], price: r[2] }));
      return [findScanned('石锅拌饭是什么'), findScanned('돌솥비빔밥 주세요'), findScanned('비빔밥은요?'), findScanned('없는 요리')].map(r => r && menu(r.menu).ko); })()""")
    assert got == ["돌솥비빔밥", "돌솥비빔밥", "비빔밥", None]  # '돌솥비빔밥'을 물었는데 먼저 걸리는 '비빔밥'을 고르지 않는다


# ── 요리 상세의 "이 요리에 대해 AI에게 묻기" ──────────────────────────


def test_asking_about_the_open_dish_sends_the_question_and_answers_about_that_dish():
    result = js("""(async () => {
      API.live = true; API.chat = false; userProfile.language = 'ko'; scrollChat = () => {}; // 시험 환경에는 화면을 움직이는 기능이 없다
      selectedFood = dish('된장찌개', { en: 'Soybean Paste Stew', desc: '된장을 풀어 끓인 찌개이다.', ing: ['된장', '두부'] });
      askAboutDish(); await new Promise(r => setTimeout(r, 700));
      const [q, a] = chatMessages.slice(-2);
      userProfile.language = 'en'; const english = t('chat.askDish', { name: title(menu(selectedFood)) });
      return { view: currentView, question: q.text, asked: q.role, intent: a.intent, dish: a.ref && menu(a.ref.menu).ko, status: a.status, english };
    })()""")
    assert result["view"] == "chat" and result["asked"] == "user" and result["question"] == "된장찌개에 대해 알려 주세요."
    assert (result["intent"], result["dish"], result["status"]) == ("describe", "된장찌개", "live")
    assert result["english"] == "Tell me about Soybean Paste Stew."


def test_asking_without_an_open_dish_only_opens_the_chat():
    result = js("""(() => { selectedFood = null; const before = chatMessages.length; askAboutDish(); return { view: currentView, sent: chatMessages.length - before }; })()""")
    assert result == {"view": "chat", "sent": 0}


def test_the_detail_button_asks_about_the_dish():
    html = js("""(() => { selectedFood = dish('된장찌개'); go('detail'); return document.querySelector ? detailView() : ''; })()""")
    assert 'askAboutDish()' in html


def test_grounds_sent_with_an_answer_are_shown_in_a_folded_sources_block():
    """질문 함수(RAG·LangGraph)가 답과 함께 보낸 근거: 요리 이름과 자료 이름만 접는 칸에 보여 준다. 파일 이름·조각 번호는 쓰지 않는다."""
    html = js("""(() => { userProfile.language = 'ko'; return answerHTML({ text: '된장을 풀어 끓입니다.', status: 'live', sources: [
      { menu_name: '된장찌개', source_type: 'menu800', file_name: 'menu800.csv', chunk_id: 'csv_1' }, { menu_name: '된장찌개', source_type: 'recipe' },
      { menu_name: '된장찌개', source_type: 'menu800', chunk_id: 'csv_2' }, { source_type: 'aihub' }] }); })()""")
    assert "<details><summary>출처</summary>" in html and html.count("<div>") == 2
    assert "800선" in html and "레시피" in html and "csv" not in html
    assert "<details>" not in js("answerHTML({ text: '답', status: 'live' })")


# ── 식사 가이드(주문한 뒤)의 "이 요리에 대해 AI에게 묻기" ──────────────────────


def test_each_ordered_dish_in_the_dining_guide_has_its_own_ask_button():
    result = js("""(() => {
      API.live = true; userProfile.language = 'ko';
      const a = dish('삼겹살'), b = dish('된장찌개');
      cartItems = [{ id: a, qty: 1 }, { id: b, qty: 2 }]; placedOrder();
      const html = guideView();
      return { view: currentView, asks: html.split("askAboutDish('").length - 1, forFirst: html.includes(`askAboutDish('${a}')`), generic: html.includes(`onclick="go('chat')"`) };
    })()""")
    assert result == {"view": "guide", "asks": 2, "forFirst": True, "generic": False}  # 요리를 정하지 않은 단추는 없다


def test_asking_from_the_dining_guide_asks_about_that_ordered_dish():
    result = js("""(async () => {
      API.live = true; API.chat = false; userProfile.language = 'ko'; scrollChat = () => {};
      const a = dish('삼겹살', { desc: '돼지의 뱃살을 구워 먹는다.' }), b = dish('된장찌개');
      cartItems = [{ id: a, qty: 1 }, { id: b, qty: 1 }]; placedOrder(); selectedFood = b;
      askAboutDish(a); await new Promise(r => setTimeout(r, 700));
      const [q, answer] = chatMessages.slice(-2);
      return { view: currentView, selected: selectedFood === a, question: q.text, intent: answer.intent, dish: answer.ref && menu(answer.ref.menu).ko };
    })()""")
    assert result == {"view": "chat", "selected": True, "question": "삼겹살에 대해 알려 주세요.", "intent": "describe", "dish": "삼겹살"}


def test_an_ordered_dish_that_left_the_menu_is_asked_by_name():
    """주문한 뒤 메뉴판을 다시 스캔하면 그 줄이 목록에 없다. 그래도 주문할 때의 이름으로 묻는다."""
    result = js("""(async () => {
      API.live = true; API.chat = false; userProfile.language = 'ko'; scrollChat = () => {};
      let lookedUp = null; callBackend = async (kind, p) => { if (p.mention) lookedUp = p.mention; return { dishes: [], total: 0 }; };
      orderedItems = [{ id: 'gone', qty: 1, menu: { id: 'gone', ko: '삼겹살', live: true, parts: [] } }]; selectedFood = null;
      askAboutDish('gone'); await new Promise(r => setTimeout(r, 700));
      return { view: currentView, question: chatMessages[chatMessages.length - 2].text, lookedUp, selected: selectedFood };
    })()""")
    assert result == {"view": "chat", "question": "삼겹살에 대해 알려 주세요.", "lookedUp": "삼겹살에 대해 알려 주세요.", "selected": None}
