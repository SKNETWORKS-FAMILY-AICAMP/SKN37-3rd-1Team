"""화면(web/index.html)을 실제 브라우저에서 처음부터 끝까지 눌러 보며 언어별로 점검한다.

    pip install playwright && playwright install chromium     # 한 번만 (자동 테스트에는 필요 없음)
    python tools/check_web.py                # 8개 언어 모두 (web/index.html 을 바로 연다)
    python tools/check_web.py ja th --shots  # 고른 언어만, 화면 그림을 web/shots/ 에 저장
    python tools/check_web.py --url http://localhost:8501     # 켜 둔 Streamlit 앱(streamlit run app.py) 안의 화면을 점검

첫 화면 → 샘플 메뉴 → 상세 → AI 질문 8개와 기호 추천 → 맞춤 추천 → 분류별 한식(고르기·찾기) → 장바구니 → 주문 → 가이드 → 홈까지 간다. 네 가지를 본다.
  1. 자바스크립트 오류가 없는가
  2. 번역이 없어 한국어로 대신 나온 문구가 없는가
  3. (한국어 외 언어에서) 직원에게 보여 주는 한국어(lang="ko" 표시) 말고는 한글이 섞여 나오지 않는가
  4. 창보다 긴 화면을 마우스 휠로 끝까지 내릴 수 있는가 (Streamlit 은 화면을 스크롤이 꺼진 틀에 넣는다)
크롬이 설치되어 있으면 CHROME_PATH 로 그 경로를 알려 줄 수 있다.
"""
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "web" / "index.html").as_uri()
LANGS = ["ko", "en", "ja", "zh-Hans", "zh-Hant", "vi", "th", "id"]
SHOTS = ROOT / "web" / "shots"
WISH = {  # 기호에 맞는 추천을 그 언어로 물어본다: "맵지 않은 국물 요리"
    "ko": "안 매운 국물 요리 추천해 주세요", "en": "Recommend a soup that is not spicy", "ja": "辛くないスープ料理をおすすめしてください",
    "zh-Hans": "请推荐不辣的汤", "zh-Hant": "請推薦不辣的湯", "vi": "Gợi ý món canh không cay", "th": "แนะนำซุปที่ไม่เผ็ด", "id": "Rekomendasikan sup yang tidak pedas",
}

LEAK_JS = r"""() => {
  const hangul = /[가-힣]/, out = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    if (!hangul.test(n.nodeValue)) continue;
    const el = n.parentElement;
    if (!el || el.closest('[lang="ko"]') || el.closest('script,style')) continue;
    out.push(n.nodeValue.trim().slice(0, 60));
  }
  for (const el of document.querySelectorAll('[placeholder],[aria-label],[alt]')) {
    if (el.closest('[lang="ko"]')) continue;
    for (const a of ['placeholder', 'aria-label', 'alt']) { const v = el.getAttribute(a); if (v && hangul.test(v)) out.push(a + '=' + v.slice(0, 60)); }
  }
  return out;
}"""


def open_screen(page, url: str):
    """화면을 연다. Streamlit 앱이면 그 안의 화면 틀을 찾아 돌려준다."""
    page.goto(url, timeout=60000)
    if url.startswith("file:"):
        return page
    for _ in range(100):  # Streamlit 은 화면을 틀(iframe) 안에 넣는다. 화면 서버는 틀 없이 바로 보여 준다.
        frame = next((f for f in page.frames if "/component/" in f.url), None)
        if frame or page.locator(".langs button").count():
            break
        page.wait_for_timeout(100)
    if frame:
        frame.wait_for_function("BRIDGE.active", timeout=30000)
    return frame or page


def run(lang: str, browser, shots: bool, url: str = PAGE) -> dict:
    width, height = 390, 844
    ctx = browser.new_context(viewport={"width": width, "height": height}, locale="ko-KR", device_scale_factor=2)
    top = ctx.new_page()
    errors, leaks, seen, scroll = [], {}, [], []
    top.on("console", lambda m: errors.append(m.text) if m.type == "error" and "Unrecognized feature" not in m.text else None)
    top.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page = open_screen(top, url)  # 아래에서 page 는 화면이 들어 있는 곳 (Streamlit 이면 틀)
    page.wait_for_selector(".langs button")

    def on_screen(selector: str) -> bool:
        return page.evaluate(
            """([s, h]) => { const e = document.querySelector(s); if (!e) return false; const r = e.getBoundingClientRect(); return r.top >= -1 && r.bottom <= h + 1; }""",
            [selector, height],
        )

    def wheel_down(times: int = 10) -> None:  # 사람이 하듯 휠로 내린다 (locator.click 은 스스로 그 위치로 옮겨 가므로 스크롤 문제를 잡지 못한다)
        top.mouse.move(width // 2, height // 2)
        for _ in range(times):
            top.mouse.wheel(0, 400)
            top.wait_for_timeout(80)

    def check(name: str) -> None:
        seen.append(name)
        if lang != "ko":
            found = page.evaluate(LEAK_JS)
            if found:
                leaks[name] = found
        if shots:
            SHOTS.mkdir(exist_ok=True)
            top.screenshot(path=str(SHOTS / f"{lang}_{len(seen):02d}_{name}.png"))

    def click(selector: str, nth: int = 0) -> None:
        page.locator(selector).nth(nth).click()

    # 1. 첫 화면: 언어, 알레르기, 식이 제한
    click(f'.langs button[lang="{lang}"]')
    assert page.evaluate("document.documentElement.lang") == lang
    for key in ("peanut", "shellfish"):
        click(f"button[onclick=\"togglePref('allergies','{key}')\"]")
    click("button[onclick=\"togglePref('diet','noPork')\"]")
    click("button[onclick=\"togglePref('tastes','savory')\"]")
    check("settings")
    page.evaluate("document.getElementById('main').scrollTop = 0")  # 맨 위에서 시작해, 휠만으로 맨 아래 버튼에 닿는지 본다
    hidden_at_first = not on_screen("button.full")
    wheel_down()
    if not on_screen("button.full"):
        scroll.append("첫 화면: 휠로 내려도 '시작하기'가 보이지 않음")
    elif not hidden_at_first:
        scroll.append("첫 화면이 창보다 짧아 스크롤을 점검하지 못함 (창 높이를 줄여 다시 해 보세요)")
    click("button.full")  # 시작하기
    page.wait_for_selector(".hero")
    check("home")

    # 2. 샘플 메뉴 → 메뉴 목록
    click("button[onclick='analyze(true)']")
    page.wait_for_selector("#foodList article", timeout=10000)
    assert page.locator("#foodList article").count() == 10
    check("menu")
    click("button[onclick='editMenu()']")
    check("menu_edit")
    click("button[onclick='closeModal()']")

    # 3. 상세 (비빔밥, 삼겹살)
    click("button[onclick=\"openFood('bibimbap')\"]")
    check("detail")
    click("button[onclick='staffQuestion()']")
    check("staff")
    click("button[onclick='closeModal()']")
    click("button[onclick=\"add('bibimbap')\"]")
    page.evaluate("back()")
    click("button[onclick=\"openFood('samgyeopsal')\"]")
    check("detail_conflict")

    # 4. AI 에게 묻기: 준비된 질문 8개 + 직접 입력 + 기호에 맞는 추천
    page.evaluate("go('chat')")
    for i in range(8):
        click(f"button[onclick='askQuestion({i})']")
        page.wait_for_function(f"chatMessages.length === {(i + 1) * 2} && !chatBusy", timeout=60000)
    page.fill("#question", "xyzzy?")
    top.keyboard.press("Enter")
    page.wait_for_function("chatMessages.length === 18 && !chatBusy")
    check("chat")
    page.fill("#question", WISH[lang])  # 그 언어로 "맵지 않은 국물 요리"
    top.keyboard.press("Enter")
    page.wait_for_function("chatMessages.length === 20 && !chatBusy", timeout=60000)
    wish = page.evaluate("(a => ({ intent: a.intent, mild: !!(a.wish && a.wish.mild), cats: (a.wish && a.wish.cats) || [] }))(chatMessages[19])")
    if wish["intent"] not in ("suggest", "suggestNone") or not wish["mild"] or "soup" not in wish["cats"]:
        errors.append(f"기호 추천: 질문을 알아듣지 못함 {WISH[lang]!r} → {wish}")
    if page.evaluate("chatMessages.filter(m => m.intent === 'suggest').length") and not page.locator(".bubble .pick").count():
        errors.append("기호 추천: 추천 요리 카드가 보이지 않음")
    check("chat_suggest")

    # 5. 맞춤 추천 → 장바구니 → 주문 → 가이드
    page.evaluate("go('recommend')")
    check("recommend")
    if page.locator("button[onclick='addRec(0)']").count():
        click("button[onclick='addRec(0)']")

    # 6. 분류별 한식: 사진 없이 고르기, 이름으로 찾기
    click("nav button", 1)
    page.wait_for_selector(".tile", timeout=30000)
    check("dishes")
    click(".tile")
    page.wait_for_selector("article.food", timeout=30000)
    check("dish_list")
    page.evaluate("document.querySelectorAll('img.pic').forEach(i => { i.loading = 'eager'; })")  # 요리 사진이 있으면(web/photos) 깨진 것이 없는지 본다
    top.wait_for_timeout(600)
    broken = page.evaluate("[...document.querySelectorAll('img.pic')].filter(i => i.complete && !i.naturalWidth).length")
    if broken:
        errors.append(f"요리 사진 {broken}장을 불러오지 못함")
    click("article.food button[onclick^='add(']")
    click("article.food button[onclick^='openFood(']")
    page.wait_for_selector(".facts")
    check("dish_detail")
    page.evaluate("back()")
    click("nav button", 1)
    page.fill("#dishQuery", "zzzzzz")
    top.keyboard.press("Enter")
    page.wait_for_selector(".empty")
    check("dish_search_empty")

    # 7. 장바구니: 요리마다 매운 정도와 알레르기 관련 재료가 보인다
    page.evaluate("go('cart')")
    if page.locator(".card .facts").count() != page.evaluate("cartItems.filter(x => info(menu(x.id))).length") or not page.locator(".card .facts").count():
        errors.append("장바구니: 요리 정보(매운 정도·알레르기 관련 재료)가 빠진 항목이 있음")
    click("button.chip[onclick*=\"toggleReq\"]")
    check("cart")
    click("button[onclick='clearCart()']")
    check("confirm")
    click("button[onclick='closeModal()']")
    click("button[onclick=\"prepareOrder()\"]")
    if not page.locator(".kv .facts").count():
        errors.append("주문: 요리 정보가 보이지 않음")
    check("order")
    click("button[onclick='showStaff()']")
    check("order_staff")
    click("button[onclick='closeModal()']")
    click("button[onclick='placedOrder()']")
    check("guide")
    wheel_down(14)
    if not page.evaluate("(() => { const m = document.getElementById('main'); return m.scrollTop + m.clientHeight >= m.scrollHeight - 2; })()"):
        scroll.append("식사 가이드: 휠로 끝까지 내려가지 않음")
    nav = page.evaluate("(() => { const r = document.querySelector('nav').getBoundingClientRect(); return Math.round(r.bottom); })()")
    if abs(nav - height) > 2:
        scroll.append(f"아래 탭이 창 바닥에 있지 않음 (바닥 {height}, 탭 {nav})")
    page.evaluate("go('cart')")
    check("cart_empty")
    click("header button.brand")  # 홈 버튼: 어느 화면에서든 처음 화면으로
    page.wait_for_selector(".hero .hosts")
    if page.evaluate("currentView") != "explore":
        errors.append("홈 버튼을 눌러도 홈으로 가지 않음")
    check("home_again")
    page.evaluate("go('settings')")
    check("settings_again")

    missing = page.evaluate("[...window.__i18nMissing]")
    order_text = page.evaluate("orderMessage(orderedItems)")
    ctx.close()
    return {"lang": lang, "views": len(seen), "errors": errors, "missing": missing, "leaks": leaks, "scroll": scroll, "order": order_text}


def main() -> int:
    argv = sys.argv[1:]
    url = PAGE
    if "--url" in argv:
        url = argv[argv.index("--url") + 1]
        del argv[argv.index("--url") : argv.index("--url") + 2]
    args = [a for a in argv if not a.startswith("--")]
    shots = "--shots" in argv
    bad = 0
    with sync_playwright() as p:
        chrome = os.getenv("CHROME_PATH") or next((c for c in ("/usr/bin/google-chrome", "/usr/bin/chromium") if Path(c).exists()), None)
        browser = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
        for lang in args or LANGS:
            r = run(lang, browser, shots, url)
            ok = not (r["errors"] or r["missing"] or r["leaks"] or r["scroll"])
            bad += not ok
            print(f"[{lang}] 화면 {r['views']}개 · 오류 {len(r['errors'])} · 번역 없음 {len(r['missing'])} · 한글 섞임 {sum(map(len, r['leaks'].values()))} · 스크롤 문제 {len(r['scroll'])} → {'통과' if ok else '확인 필요'}")
            for line in r["scroll"]:
                print("   스크롤:", line)
            for e in r["errors"][:5]:
                print("   오류:", e[:200])
            for m in r["missing"][:10]:
                print("   번역 없음:", m)
            for view, items in list(r["leaks"].items())[:6]:
                print(f"   한글 섞임 ({view}):", items[:4])
        browser.close()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
