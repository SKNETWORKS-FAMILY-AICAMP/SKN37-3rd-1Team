"""web/src 의 조각들을 한 파일(web/index.html)로 묶는다.

    python tools/build_web.py            # web/index.html 을 새로 만든다
    python tools/build_web.py --check    # 만들지 않고, 지금 파일이 최신인지와 번역 누락만 검사한다 (테스트에서 사용)

묶기 전에 번역 파일을 검사한다. 하나라도 어긋나면 만들지 않고 무엇이 틀렸는지 알려 준다.
  1. 모든 언어 파일이 한국어(ko.json)와 똑같은 문구 키를 갖는다.
  2. 문구 안의 {자리표시}가 한국어와 같다.
  3. 화면 코드(app.js)가 쓰는 키가 모두 ko.json 에 있다.
문구를 고치려면 web/src/i18n/<언어>.json 을 고치고 이 스크립트를 다시 실행한다.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "web" / "src"
OUT = ROOT / "web" / "index.html"
BASE = "ko"
LANGUAGES = ["ko", "en", "ja", "zh-Hans", "zh-Hant", "vi", "th", "id"]  # app.js 의 LANGS 와 같아야 한다

PLACEHOLDER = re.compile(r"\{(\w+)\}")
STATIC_KEY = re.compile(r"""\bt\(\s*'([A-Za-z0-9_.]+)'\s*[,)]""")
KEY_LITERAL = re.compile(r"""'([a-z][A-Za-z0-9]*(?:\.[A-Za-z0-9_]+)*\.?)'(\s*\+)?""")

TEMPLATE = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>TableMate AI</title>
<link rel="icon" href="data:,">
<!-- 이 파일은 tools/build_web.py 가 web/src 에서 만든다. 직접 고치지 말고 web/src 를 고친 뒤 다시 만든다. -->
<style>
{css}
</style>
</head><body><div class="app"><header id="header"></header><main id="main"></main><nav id="nav"></nav></div><div id="layer"></div>
<script>
const I18N = {i18n};
const PHOTO_BIBIMBAP = {photo};
const ART_HOSTS = {hosts};
{js}
</script>
</body></html>
"""


def load_languages() -> dict[str, dict[str, str]]:
    return {
        lang: json.loads((SRC / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGUAGES
        if (SRC / "i18n" / f"{lang}.json").is_file()
    }


def used_keys(js: str) -> tuple[set[str], set[str]]:
    """app.js 가 쓰는 문구 키: (그대로 적힌 키, 뒤에 값이 붙는 키의 앞부분).

    'menu.title' 처럼 점이 들어간 글자열을 키로 본다. 'dish.' 처럼 점으로 끝나거나 바로 뒤에 + 가 오면 앞부분이다.
    """
    static, prefixes = set(STATIC_KEY.findall(js)), set()
    for literal, plus in KEY_LITERAL.findall(js):
        if "." not in literal:
            continue
        if literal.endswith(".") or plus:
            prefixes.add(literal)
        else:
            static.add(literal)
    return static, prefixes


def validate(languages: dict[str, dict[str, str]], js: str) -> list[str]:
    problems: list[str] = []
    missing_files = [lang for lang in LANGUAGES if lang not in languages]
    if missing_files:
        problems.append(f"번역 파일 없음: {', '.join(missing_files)}")
    if BASE not in languages:
        return problems
    base = languages[BASE]

    declared = re.search(r"const LANGS = \[(.*?)\];", js, re.S)
    in_js = re.findall(r"\['([A-Za-z-]+)',", declared.group(1)) if declared else []
    if in_js != LANGUAGES:
        problems.append(f"app.js 의 LANGS {in_js} 가 build_web.py 의 LANGUAGES 와 다름")

    for lang, table in languages.items():
        extra, lacking = sorted(set(table) - set(base)), sorted(set(base) - set(table))
        if lacking:
            problems.append(f"[{lang}] 빠진 키 {len(lacking)}개: {', '.join(lacking[:8])}")
        if extra:
            problems.append(f"[{lang}] 한국어에 없는 키 {len(extra)}개: {', '.join(extra[:8])}")
        for key, text in table.items():
            if not isinstance(text, str) or not text.strip():
                problems.append(f"[{lang}] 빈 문구: {key}")
            elif key in base and sorted(PLACEHOLDER.findall(text)) != sorted(PLACEHOLDER.findall(base[key])):
                problems.append(f"[{lang}] 자리표시가 한국어와 다름: {key}")

    static, prefixes = used_keys(js)
    for key in sorted(static - set(base)):
        problems.append(f"app.js 가 쓰는 키가 ko.json 에 없음: {key}")
    for prefix in sorted(prefixes):
        if not any(key.startswith(prefix) for key in base):
            problems.append(f"app.js 가 쓰는 키 묶음이 ko.json 에 없음: {prefix}*")
    unused = [k for k in base if k not in static and not any(k.startswith(p) for p in prefixes)]
    if unused:
        problems.append(f"쓰이지 않는 키 {len(unused)}개: {', '.join(unused[:8])}")
    return problems


def build() -> tuple[str, list[str]]:
    js = (SRC / "app.js").read_text(encoding="utf-8")
    languages = load_languages()
    problems = validate(languages, js)
    css = (SRC / "style.css").read_text(encoding="utf-8").strip()
    photo = (SRC / "photo_bibimbap.txt").read_text(encoding="utf-8").strip()
    hosts = "data:image/webp;base64," + base64.b64encode((SRC / "hosts.webp").read_bytes()).decode("ascii")  # 맞이하는 두 사람 그림

    def embed(value: object) -> str:  # <script> 안에 안전하게 넣기
        return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    ordered = {lang: languages[lang] for lang in LANGUAGES if lang in languages}
    html = TEMPLATE.format(css=css, i18n=embed(ordered), photo=embed(photo), hosts=embed(hosts), js=js.replace("</script", "<\\/script").strip())
    return html, problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="만들지 않고 검사만 한다")
    args = parser.parse_args()
    html, problems = build()
    for line in problems:
        print("문제:", line, file=sys.stderr)
    if args.check:
        if not problems and (not OUT.is_file() or OUT.read_text(encoding="utf-8") != html):
            print("문제: web/index.html 이 최신이 아닙니다. python tools/build_web.py 를 실행해 주세요.", file=sys.stderr)
            return 1
        return 1 if problems else 0
    if problems:
        print("web/index.html 을 만들지 않았습니다.", file=sys.stderr)
        return 1
    OUT.write_text(html, encoding="utf-8")
    table = load_languages()[BASE]
    print(f"web/index.html 생성: {len(html):,}자, 언어 {len(LANGUAGES)}개 × 문구 {len(table)}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
