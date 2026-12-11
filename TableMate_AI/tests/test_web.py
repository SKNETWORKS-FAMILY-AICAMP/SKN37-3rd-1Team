"""화면(web/) 테스트: 8개 언어 문구가 빠짐없이 맞는지, 묶은 파일이 최신인지, 화면 코드의 표가 서로 맞는지.

브라우저에서 눌러 보는 점검은 tools/check_web.py 가 한다 (Playwright 가 필요해서 자동 테스트에는 넣지 않았다).
"""
import importlib.util
import json
import re
import shutil
import subprocess

import pytest

from menuvision.settings import ROOT

SRC = ROOT / "web" / "src"
LANGUAGES = ["ko", "en", "ja", "zh-Hans", "zh-Hant", "vi", "th", "id"]
HANGUL = re.compile(r"[가-힣]")


def _load_build_tool():
    spec = importlib.util.spec_from_file_location("build_web", ROOT / "tools" / "build_web.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_web = _load_build_tool()
APP_JS = (SRC / "app.js").read_text(encoding="utf-8")
TEXTS = {lang: json.loads((SRC / "i18n" / f"{lang}.json").read_text(encoding="utf-8")) for lang in LANGUAGES}


def js_list(name: str) -> list[str]:
    body = re.search(rf"const {name} = \[(.*?)\];", APP_JS, re.S).group(1)
    return re.findall(r"'([A-Za-z]+)'", body)


def js_keys(name: str) -> set[str]:
    body = re.search(rf"const {name} = \{{(.*?)\}};", APP_JS, re.S).group(1)
    return set(re.findall(r"(?:^|[,{{\s])([A-Za-z]+):", body))


DEMO_ROWS = re.findall(
    r"\['(\w+)', '([^']+)', (\d+), '(\w+)', (\d), \[([^\]]*)\], '(\w+)', '(\w+)', '(\w+)'\]",
    re.search(r"const DEMO = \[(.*?)\n\];", APP_JS, re.S).group(1),
)


# ── 8개 언어 ─────────────────────────────────────────────────
def test_eight_languages_with_korean_as_the_base():
    assert build_web.LANGUAGES == LANGUAGES and build_web.BASE == "ko"
    assert re.findall(r"\['([A-Za-z-]+)', '", re.search(r"const LANGS = \[(.*?)\];", APP_JS).group(1)) == LANGUAGES
    assert "const BASE_LANG = 'ko'" in APP_JS
    assert sorted(p.stem for p in (SRC / "i18n").glob("*.json")) == sorted(LANGUAGES)


def test_sources_pass_the_build_checks():
    assert build_web.validate(build_web.load_languages(), APP_JS) == []


@pytest.mark.parametrize("lang", LANGUAGES[1:])
def test_every_language_has_exactly_the_korean_keys(lang):
    assert set(TEXTS[lang]) == set(TEXTS["ko"])
    assert len(TEXTS["ko"]) > 350


@pytest.mark.parametrize("lang", LANGUAGES[1:])
def test_placeholders_match_korean(lang):
    for key, text in TEXTS["ko"].items():
        expected = sorted(re.findall(r"\{(\w+)\}", text))
        assert sorted(re.findall(r"\{(\w+)\}", TEXTS[lang][key])) == expected, key


@pytest.mark.parametrize("lang", LANGUAGES[1:])
def test_translations_are_not_left_in_korean(lang):
    leftovers = [key for key, text in TEXTS[lang].items() if HANGUL.search(text)]
    assert leftovers == []


@pytest.mark.parametrize("lang", LANGUAGES[2:])
def test_translations_are_not_left_in_english(lang):
    """영어를 복사해 둔 채 번역하지 않은 문구를 찾는다. (어느 언어에서나 같은 낱말은 제외)"""
    same_ok = {"common.ok", "food.kimchi", "side.kimchi", "cat.kimchi", "diet.vegetarian", "diet.vegan", "menu.title", "cart.total", "cat.hotpot", "photo.src.wikimedia"}  # 마지막은 고유 이름
    same = [key for key, text in TEXTS[lang].items() if TEXTS["en"][key] == text and key not in same_ok]
    assert same == []


def test_chinese_files_use_their_own_script():
    simplified_only, traditional_only = "这们为设过还吗没请点时间问题汤饭饺炖烧单语", "這們為設過還嗎沒請點時間問題湯飯餃燉燒單語"
    hans, hant = "".join(TEXTS["zh-Hans"].values()), "".join(TEXTS["zh-Hant"].values())
    assert not set(hans) & set(traditional_only)
    assert not set(hant) & set(simplified_only)
    assert "選單" not in hant  # 식당 메뉴는 菜單 (選單 은 프로그램 메뉴)


# ── 검사 도구가 문제를 잡아내는가 ────────────────────────────
JS_SAMPLE = "const LANGS = [['ko', '한국어'], ['en', 'English'], ['ja', '日本語'], ['zh-Hans', '简体中文'], ['zh-Hant', '繁體中文'], ['vi', 'Tiếng Việt'], ['th', 'ไทย'], ['id', 'Bahasa Indonesia']];\nt('a.title'); t('a.count', { n: 1 }); t('b.' + key);"


def _tables(**changes):
    base = {"a.title": "제목", "a.count": "{n}개", "b.x": "가", "b.y": "나"}
    tables = {lang: dict(base) for lang in LANGUAGES}
    for lang, patch in changes.items():
        for key, value in patch.items():
            if value is None:
                tables[lang.replace("_", "-")].pop(key)
            else:
                tables[lang.replace("_", "-")][key] = value
    return tables


def test_validate_accepts_matching_tables():
    assert build_web.validate(_tables(), JS_SAMPLE) == []


@pytest.mark.parametrize(
    "tables, js, expected",
    [
        (_tables(en={"a.title": None}), JS_SAMPLE, "[en] 빠진 키"),
        (_tables(th={"c.extra": "x"}), JS_SAMPLE, "[th] 한국어에 없는 키"),
        (_tables(vi={"a.count": "{count} món"}), JS_SAMPLE, "[vi] 자리표시가 한국어와 다름: a.count"),
        (_tables(ja={"a.title": "  "}), JS_SAMPLE, "[ja] 빈 문구: a.title"),
        (_tables(), JS_SAMPLE + " t('a.missing');", "ko.json 에 없음: a.missing"),
        (_tables(), JS_SAMPLE + " t('zzz.' + key);", "키 묶음이 ko.json 에 없음: zzz.*"),
        (_tables(), JS_SAMPLE.replace("t('a.title'); ", ""), "쓰이지 않는 키 1개: a.title"),
        ({k: v for k, v in _tables().items() if k != "id"}, JS_SAMPLE, "번역 파일 없음: id"),
        (_tables(), JS_SAMPLE.replace("['id', 'Bahasa Indonesia']", "['fr', 'Français']"), "LANGS"),
    ],
)
def test_validate_reports_each_kind_of_problem(tables, js, expected):
    problems = build_web.validate(tables, js)
    assert any(expected in line for line in problems), problems


# ── 묶은 파일 ────────────────────────────────────────────────
def test_built_page_is_up_to_date():
    html, problems = build_web.build()
    assert problems == []
    assert (ROOT / "web" / "index.html").read_text(encoding="utf-8") == html, "python tools/build_web.py 를 다시 실행해 주세요"


def test_built_page_is_self_contained():
    """파일 하나만 열어도(인터넷 없이도) 돌아가야 한다: 밖에서 불러오는 글꼴·스크립트·그림이 없다."""
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"""(?:src|href)\s*=\s*["']https?://""", html)
    assert not re.search(r"@import|url\(\s*['\"]?https?:", html)
    assert html.count("<script>") == 1 and "</script>" in html
    for lang in LANGUAGES:
        assert f'"{lang}":{{' in html


def test_page_does_not_use_blocking_browser_dialogs():
    assert not re.search(r"(?<![A-Za-z.])(?:confirm|alert|prompt)\(", APP_JS)


@pytest.mark.skipif(shutil.which("node") is None, reason="node 가 없으면 문법 검사를 건너뜀")
def test_app_js_has_no_syntax_error():
    result = subprocess.run(["node", "--check", str(SRC / "app.js")], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_screen_can_talk_to_streamlit_and_to_the_server():
    """같은 화면 파일이 Streamlit 안에서도, 화면 서버에서도 동작한다."""
    for message in ("streamlit:componentReady", "streamlit:render", "streamlit:setComponentValue", "streamlit:setFrameHeight"):
        assert message in APP_JS, message
    for path in ("api/health", "api/menu/read", "api/menu/match", "api/chat"):
        assert f"'{path}'" in APP_JS, path
    kinds = set(re.findall(r"callBackend\('(\w+)'", APP_JS)) | set(re.findall(r"bridgeCall\('(\w+)'", APP_JS))
    from menuvision import service

    assert kinds == set(service.KINDS)  # 화면이 시키는 일과 파이썬이 아는 일이 같다
    assert "location.protocol === 'file:'" in APP_JS  # 파일로 열면 연결을 시도하지 않는다 (데모 모드)


def test_only_the_body_of_the_screen_scrolls():
    """Streamlit 은 화면을 '스크롤이 꺼진 틀'에 넣는다. 문서 전체가 아니라 가운데(main)만 스크롤해야 창보다 긴 화면의 아래쪽에 닿는다.

    (처음에는 문서 전체를 스크롤하게 만들어, Streamlit 에서 '시작하기' 버튼까지 내려갈 수 없었다)
    """
    css = (SRC / "style.css").read_text(encoding="utf-8").replace(" ", "")
    assert "html,body{height:100%;overflow:hidden;}" in css
    assert re.search(r"\.app\{[^}]*height:100dvh[^}]*display:flex[^}]*flex-direction:column", css)
    assert re.search(r"(?<![\w-])main\{[^}]*overflow-y:auto", css)
    for bar in ("header", "nav"):  # 위·아래 줄은 본문 밖의 제자리에 있다 (화면에 띄우지 않는다)
        rule = re.search(rf"(?<![\w.#-]){bar}\{{([^}}]*)\}}", css).group(1)
        assert "flex:none" in rule and "position:" not in rule, bar
    # 아래 여백은 padding 이 아니라 빈 칸으로 둔다. padding 이면 아래 고정 줄(주문 문장 만들기, 질문 입력) 밑으로 내용이 비친다
    assert re.search(r"(?<![\w-])main\{[^}]*padding:\d+px\d+px0[;}]", css) and re.search(r"main::after\{[^}]*height:\d+px", css)
    assert re.search(r"\.composer,\.stickybar\{[^}]*position:sticky;bottom:0", css)
    assert "window.scrollTo" not in APP_JS and "$('main').scrollTop = 0" in APP_JS  # 화면이 바뀌면 본문을 맨 위로
    assert "bottom:79px" not in APP_JS  # 아래 탭 높이만큼 띄우던 값. 탭이 본문 밖으로 나가서 필요 없다

    page_style = re.search(r'PAGE_STYLE = """(.*?)"""', (ROOT / "app.py").read_text(encoding="utf-8"), re.S).group(1)
    frame_rule = re.search(r"iframe\[data-testid=\"stCustomComponentV1\"\][^{]*\{([^}]*)\}", page_style).group(1)
    for declaration in ("position: fixed", "top: 0", "width: 100vw", "height: 100dvh"):  # 틀이 창에 꼭 맞아야 아래 탭이 창 바닥에 온다
        assert declaration in frame_rule, declaration


# ── 꾸밈: 스타일 한 파일, 그림은 화면 파일 안에 ──────────────
def test_style_is_one_file_and_the_art_is_inside_the_page():
    assert (SRC / "style.css").is_file() and not (SRC / "original.css").exists() and not (SRC / "extra.css").exists()
    art = SRC / "hosts.webp"
    assert art.read_bytes()[:4] == b"RIFF" and art.stat().st_size < 80_000  # 화면 파일에 통째로 들어가므로 작아야 한다
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert 'const ART_HOSTS = "data:image/webp;base64,' in html
    assert "setProperty('--hosts'" in APP_JS  # 그림은 스타일 변수로 넣는다 (한 번만 싣는다)
    css = (SRC / "style.css").read_text(encoding="utf-8")
    assert css.count("var(--hosts)") == 2 and "url(" not in css  # 홈의 두 사람, 대화의 얼굴. 밖에서 불러오는 그림은 없다
    assert "scaleX(-1)" not in css  # 그림을 좌우로 뒤집지 않는다 (한복 깃의 방향이 바뀐다)
    assert not re.search(r"text-transform:\s*uppercase", css)
    for key in ("home.eyebrow", "home.heroEyebrow", "settings.eyebrow", "chat.eyebrow", "rec.eyebrow", "guide.eyebrow"):
        assert key not in TEXTS["ko"]  # 제목 위의 꾸밈용 작은 글은 뺐다 (상태나 분류를 알려 주는 것만 남긴다)


def test_tabs_home_button_and_views():
    tabs = re.findall(r"\['(\w+)', '(\w+)'\]", re.search(r"const TABS = \[(.*?)\];", APP_JS).group(1))
    assert [view for view, _ in tabs] == ["explore", "dishes", "chat", "cart", "guide"]
    for view, icon in tabs:
        assert f"nav.{view}" in TEXTS["ko"] and re.search(rf"\b{icon}: '<", APP_JS), view
    assert TEXTS["ko"]["nav.explore"] == "홈" and TEXTS["en"]["nav.explore"] == "Home"
    assert 'class="brand"' in APP_JS and 'onclick="goHome()"' in APP_JS  # 위쪽 이름을 누르면 어느 화면에서든 홈으로
    views = set(re.findall(r"(\w+): \w+View\b|(\w+): home\b", re.search(r"\$\('main'\)\.innerHTML = \(\{(.*?)\}", APP_JS).group(1)))
    assert {a or b for a, b in views} >= {"settings", "explore", "dishes", "dishlist", "menu", "detail", "chat", "cart", "order", "guide"}


def test_chat_presets_and_wish_tables_have_text():
    presets = re.findall(r"\{ intent: '(\w+)'", re.search(r"const QUESTIONS = \[(.*?)\];", APP_JS).group(1))
    assert len(presets) == 8 == len([k for k in TEXTS["ko"] if re.fullmatch(r"chat\.q\d", k)]) and presets[-1] == "suggest"
    foods = re.findall(r"\['(\w+)', wordsRe", re.search(r"const WANT_FOODS = \[(.*?)\n\];", APP_JS, re.S).group(1))
    assert foods == ["chicken", "beef", "pork", "seafood", "tofu"]
    for key in foods:
        assert ("crit.seafood" if key == "seafood" else f"food.{key}") in TEXTS["ko"], key
    kinds = re.findall(r"\[\[([^\]]+)\], wordsRe", re.search(r"const WANT_CATS = \[(.*?)\n\];", APP_JS, re.S).group(1))
    order = js_list("CAT_ORDER")
    for group in kinds:
        for key in re.findall(r"'(\w+)'", group):
            assert key in order and f"cat.{key}" in TEXTS["ko"], key
    assert set(js_keys("TASTE_WORDS")) <= {k.split(".")[1] for k in TEXTS["ko"] if k.startswith("taste.")}
    for key in ("chat.a.suggest", "chat.a.suggestDemo", "chat.a.suggestNone", "chat.a.criteria", "crit.notSpicy", "crit.spicy", "crit.exclude", "crit.spiceSetting"):
        assert key in TEXTS["ko"], key


def test_every_kind_of_dish_has_a_place_in_the_list_and_a_picture():
    kinds = set(re.findall(r"'[^']+': '(\w+)'", re.search(r"const CAT_KO = \{(.*?)\};", APP_JS).group(1))) | {"other", "meat"}
    assert kinds == set(js_list("CAT_ORDER"))  # 분류별 화면에 놓이는 순서
    assert kinds <= js_keys("EMOJI")


# ── 화면 코드 안의 표들이 서로 맞는가 ────────────────────────
def test_profile_choices_have_labels_rules_and_korean_wording():
    choices = js_list("ALLERGIES") + js_list("DIETS")
    assert len(js_list("ALLERGIES")) == 10 and len(js_list("DIETS")) == 5
    for name in ("KO_NAME", "KEY_RULES", "KO_RULES"):
        assert set(choices) <= js_keys(name), name
    for key in js_list("ALLERGIES"):
        assert f"allergy.{key}" in TEXTS["ko"]
    for key in js_list("DIETS"):
        assert f"diet.{key}" in TEXTS["ko"]
    for key in js_list("TASTES"):
        assert f"taste.{key}" in TEXTS["ko"]
    assert set(js_list("QUICK_REQUESTS")) == js_keys("KO_REQUEST") == {k.split(".")[-1] for k in TEXTS["ko"] if k.startswith("cart.quick.")}


def test_sample_dishes_have_text_in_every_language():
    assert len(DEMO_ROWS) == 10
    for dish_id, _, _, category, spice, ingredients, taste, sauce, side in DEMO_ROWS:
        assert 0 <= int(spice) <= 3
        keys = [f"dish.{dish_id}.{part}" for part in ("name", "desc", "cook", "step1", "step2", "step3")]
        keys += [f"cat.{category}", f"taste.{taste}", f"sauce.{sauce}", f"side.{side}"]
        keys += [f"food.{name}" for name in re.findall(r"'(\w+)'", ingredients)]
        for lang in LANGUAGES:
            for key in keys:
                assert TEXTS[lang].get(key), (lang, key)


def test_data_categories_and_food_words_map_to_text_keys():
    for value in set(re.findall(r"'[^']+': '(\w+)'", re.search(r"const CAT_KO = \{(.*?)\};", APP_JS).group(1))) | {"other"}:
        assert f"cat.{value}" in TEXTS["ko"], value
    for value in set(re.findall(r"'[^']+': '(\w+)'", re.search(r"const FOOD_KEY = \{(.*?)\};", APP_JS).group(1))):
        assert f"food.{value}" in TEXTS["ko"], value
    for relation in ("exact", "alias", "set", "addon", "typo", "variant", "related"):
        assert f"detail.relation.{relation}" in TEXTS["ko"]
    for code in ("network", "image", "reader", "config", "unknown"):
        assert f"scan.err.{code}" in TEXTS["ko"]
    for code in ("no_menu", "unclear", "partial_data"):
        assert f"scan.warn.{code}" in TEXTS["ko"]


def test_staff_facing_text_stays_korean_and_is_marked():
    """직원에게 보여 주는 글(주문 문장, 질문)은 언어 설정과 무관하게 한국어이고, lang="ko" 로 표시한다."""
    for name in ("KO_NAME", "KO_REQUEST"):
        body = re.search(rf"const {name} = \{{(.*?)\}};", APP_JS, re.S).group(1)
        assert all(HANGUL.search(value) for value in re.findall(r": '([^']+)'", body))
    assert APP_JS.count('class="staff" lang="ko"') == 3
    assert 'lang="ko"' in re.search(r"const answerHTML = .*", APP_JS).group(0)
