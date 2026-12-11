# TableMate AI 통합 서비스

실제 첨부 `tablemate_ai-2.zip`과 `menu-vision-4.zip`의 코드를 통합한 프로젝트입니다. Vision과 기존 모바일 SPA, RAG의 Dense/BM25/RRF·재정렬, LangGraph 코어와 주문 템플릿을 재사용합니다. 원본 `.env`는 추출하지 않았습니다.

## 실행

Python 3.11 이상이 필요합니다. 이번 검증은 Python 3.13.18에서 수행했습니다.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
cp .env.example .env
# .env의 OPENAI_API_KEY 및 계정에서 접근 가능한 LLM_MODEL/VISION_MODEL 설정
python -m rag.vectorstore
streamlit run app.py
```

최초 설치에는 네트워크가 필요합니다. `.env` 값은 직접 입력하며 소스/Git/ZIP에 포함하지 마세요. `VISION_MODEL`은 이미지 입력을 지원해야 합니다. 기본 모델명은 원 프로젝트 설정을 유지했으며 실제 접근 가능 여부는 검증하지 않았습니다.

키가 없으면 화면은 명시적인 데모 모드로 열립니다. Graph CLI는 실제 CSV 원문을 조회하는 대체 답변을 제공합니다. **데모와 CSV 대체 경로는 실제 OCR/임베딩/LLM 호출 검증이 아닙니다.** 벡터 DB가 없거나 API가 실패하면 응답의 `warnings`와 `retrieval_mode`에 검색 경로가 표시됩니다.

전처리 CSV는 `data/preprocessed/` 한 곳에만 있습니다. 실제 첨부의 AI Hub 파일명 `aihub_menu_korean_clean.csv`를 그대로 유지했으며 `aihub_preprocessed.csv`도 지원합니다. 두 파일을 함께 복제하지 마세요. 경로 변경은 `TABLEMATE_DATA_DIR` 하나로 설정합니다. `VISION_DATA_DIR`는 이전 환경과의 호환용이며 두 경로가 다르면 오류로 처리합니다. 기존 Chroma DB는 삭제하지 않으며 `python -m rag.vectorstore`로 검증·동기화합니다. 재현 가능한 DB는 배포 ZIP/Git에서 제외합니다.

## 확인

```bash
python -m pip check
python -m pytest -q                    # 외부 API 호출은 기본 skip
python -m src.main --question "비빔밥에 소고기가 들어가나요?" --language ko
python -m src.main --question "Does bibimbap contain beef?" --language en
```

실제 모델 확인은 키와 인덱스를 준비한 뒤 명시적으로 실행합니다(유료 API 호출).

```bash
TABLEMATE_RUN_LIVE=1 python -m pytest -m live -v
```

추가 브라우저 점검은 `python -m pip install -r requirements-dev.txt`, `python -m playwright install chromium` 후 `python tools/check_web.py`로 실행합니다. EasyOCR는 선택 사항이며 `requirements-ocr.txt`를 별도 설치합니다. EasyOCR와 실제 OCR 모델의 실행은 이번에 검증하지 않았습니다.

## 문서

- [구조와 워크플로우](docs/ARCHITECTURE.md)
- [변경 파일, 데이터 계약, 의존성과 한계](docs/INTEGRATION.md)
- [실제로 수행한 테스트](docs/TEST_RESULTS.md)
- [2026-12-11 수정: 대화 검색 순서, 주문문 다시 받기, 사진 직접 삭제, 화면 점검 도구](docs/PATCH_2026-12-11.md)
- [전체 데이터 컬럼·행 수·SHA-256](docs/datasets.json)
- [원본 대비 파일 변경 목록](docs/file-changes.json)

8개 언어 UI를 유지했습니다. 베트남어·태국어·인도네시아어 QA는 질문 번역 → 기존 근거 검증 → 답변 번역 경로를 추가했습니다. 모델 미연결 시 해당 언어로 번역 불가 안내와 원문 근거를 표시합니다. 주문 템플릿의 자체 번역은 ko/en/ja/zh만 지원합니다. 그 밖의 언어는 한국어 직원용 문장을 제공하고 `translation_complete=false`로 표시합니다. 실제 식당에 주문을 전송하지 않습니다.

---

# 원 프로젝트 Vision 사용 안내 (보존본)

아래는 기존 Vision 프로젝트의 사용 안내입니다. 독립 프로젝트 기준의 `data/processed` 및 미연결 CHAT 설명보다 위 통합 설정과 `docs/INTEGRATION.md`를 우선 참고하세요.

# Menu Vision — 메뉴판 사진 읽기 (Vision 역할)

메뉴판 사진에서 **메뉴 이름과 가격을 읽고**, 팀이 전처리한 메뉴 자료의 **어느 요리인지 근거와 함께 이어서** RAG·LangGraph·화면에 넘겨 주는 모듈입니다.

```
사진  →  "김치찌게  8.0"  →  김치찌개 (표기만 다른 같은 이름) · 8,000원
                              ├ 800선: Kimchi Stew / キムチチゲ / 辛奇汤 + 설명
                              ├ AI Hub 메뉴판 13건: 기록된 식재료·알레르기 식재료
                              └ RAG 검색어: "김치찌개"
```

Vision 이 하는 일은 여기까지입니다. 재료·알레르기에 대한 **답을 만드는 것은 RAG** 의 일이고, Vision 은 자료에 기록된 내용을 출처·관측 횟수·주의 문구와 함께 넘깁니다.

여기에 **관광객이 쓰는 화면**("TableMate AI")이 붙어 있습니다. 팀의 화면 시안을 그대로 따르면서 모든 화면을 **8개 언어**(한국어 기준 + English · 日本語 · 简体中文 · 繁體中文 · Tiếng Việt · ไทย · Bahasa Indonesia)로 옮겼고, 첫 화면에서 언어와 알레르기·식이 제한을 고릅니다. **`streamlit run app.py`** 로 실행하면 이 화면이 뜨고, 올린 메뉴판 사진은 파이썬의 Vision 이 읽습니다. 사진이 없어도 "한식" 탭에서 요리를 종류별로 골라 주문할 수 있고, 주문할 때 요리마다 매운 정도와 알레르기 관련 재료가 나오며, "AI 에게 묻기"에서 기호를 말하면 수집한 자료 안에서 요리를 추천합니다. 요리 사진은 `python tools/fetch_dish_photos.py` 로 이름을 따라 한꺼번에 내려받아 붙일 수 있습니다. 자세한 내용은 [docs/web.md](docs/web.md).

## 구조

```mermaid
flowchart LR
  P["메뉴판 사진"] --> I["사진 준비<br/>image.py"]
  I --> R{"읽기 엔진<br/>reader.py"}
  R -->|"llm (기본)"| L["이미지 입력 LLM<br/>원샷 프롬프트 → JSON"]
  R -->|"easyocr (선택)"| O["OCR + 줄 묶기<br/>layout.py"]
  L --> M["이름 잇기<br/>matcher.py"]
  O --> M
  D[("전처리된 CSV 3종<br/>800선 · AI Hub · 레시피")] --> C["자료 색인<br/>catalog.py"]
  A["표기 사전<br/>config/menu_aliases.yaml"] --> C
  C --> M
  M --> H["결과 전달<br/>handoff.py"]
  H --> G["LangGraph 노드 · RAG 문맥"]
  H --> S["화면의 요청 처리<br/>service.py"]
  S --> W["앱 화면 (8개 언어)<br/>app.py · web/index.html"]
```

엔진은 "사진 → 메뉴 줄"까지만 하고 자료와 잇는 일은 엔진과 무관하게 같은 코드가 합니다. 그래서 엔진을 바꿔 가며 같은 사진으로 비교할 수 있습니다.

## 빠른 시작

```bash
# 1. 설치
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. 설정 (.env 는 Git 에 올라가지 않습니다)
cp .env.example .env                 # Windows: copy .env.example .env
#    → .env 를 열어 OPENAI_API_KEY 입력

# 3. 전처리된 CSV 세 개를 data/processed 폴더에 넣기
#    menu800.csv / aihub_menu_korean_clean.csv / COOKRCP01_preprocessed.csv
#    (파일 이름은 menu800*.csv, aihub_menu_korean*.csv, COOKRCP01_preprocessed*.csv 형태면 됩니다)

# 4. 설치 확인 (API 키 없이 돌아갑니다)
python -m pytest
python -m menuvision.cli catalog
python -m menuvision.cli match 김치찌게 "오뎅김치찌개" 삼게탕

# 5. 앱 실행 — 관광객용 화면 (8개 언어)
streamlit run app.py
#    CSV 나 API 키가 아직 없어도 화면은 뜹니다 (샘플 메뉴로 동작하고, 홈 화면에 이유가 표시됩니다)

# 6. 개발자용 확인
python -m menuvision.cli read samples/sample_menu_2.png   # 터미널에서 읽기
streamlit run app_vision.py                               # 읽은 줄·후보·JSON 을 그대로 보는 화면
```

화면을 띄우는 다른 방법: `python -m menuvision.server` (Streamlit 없이, http://127.0.0.1:8000), 또는 `web/index.html` 을 브라우저로 바로 열기 (샘플 메뉴로 동작하는 데모).

`match` 가 잘 되면 이렇게 나옵니다.

```
✔ 김치찌게
    → 김치찌개 = Kimchi Stew  [표기만 다른 같은 이름 (예: 찌게→찌개, 오뎅→어묵)]
✔ 오뎅김치찌개
    → 오뎅김치찌개 = Fish cake kimchi stew  [자료에 같은 이름이 있음]
? 삼게탕
    → 삼계탕 = Ginseng Chicken Soup  [글자가 조금 다른 이름 — 잘못 읽었거나 오타일 수 있어 확인 필요]
```

그 밖의 명령:

```bash
python -m menuvision.cli read 사진.jpg --lang ja          # 요리 이름을 일본어로 (ko / en / ja / zh_s / zh_t)
python -m menuvision.cli read 사진.jpg --json             # 다른 프로그램에 넘길 JSON
python -m menuvision.cli read 사진.jpg --engine easyocr   # PC 에서 돌아가는 OCR 로 읽기
python -m menuvision.cli eval                            # 샘플 3장으로 평가 (samples/labels.yaml)
python -m menuvision.cli eval --labels eval/labels.yaml  # 팀이 찍은 사진으로 평가
python tools/holdout_check.py --show 10                  # 처음 보는 메뉴판 이름을 자료와 얼마나 잇는지
python tools/build_web.py                                # 화면 문구·코드를 고친 뒤 web/index.html 다시 묶기
python tools/check_web.py                                # 브라우저에서 8개 언어 화면을 끝까지 눌러 보기 (Playwright 필요)
python tools/check_web.py --url http://localhost:8501    # 같은 점검을 켜 둔 Streamlit 앱 안에서
```

## 다른 역할에서 쓰는 방법

```python
from menuvision import MenuVision
from menuvision.handoff import entry_context, make_vision_node, search_query, summarize_entry

vision = MenuVision.from_settings()        # 한 번만 만듭니다 (자료 색인 + 엔진)
result = vision.read(uploaded_file)        # 경로, bytes, 업로드된 파일 객체, PIL 이미지 모두 가능
```

| 역할 | 쓰는 것 | 내용 |
|---|---|---|
| LangGraph | `make_vision_node(vision)` | 그래프 노드. `state["image"]` 가 있으면 읽어서 `state["menu"]`(결과), `state["menu_queries"]`(검색어 목록), `state["menu_error"]` 를 채웁니다. 사진이 없으면 아무것도 하지 않으므로 글자 질문과 같은 그래프를 쓸 수 있습니다 |
| RAG | `search_query(entry)`, `entry_context(entry, lang)` | 요리 하나에 대한 한국어 검색어와, 프롬프트에 넣을 문맥 글 (출처·관측 횟수·주의 문구 포함) |
| 백엔드 | `result.to_dict()` | JSON 으로 바로 내보낼 수 있는 결과 |
| 프론트엔드 | `app.py` + `web/index.html` | 8개 언어 화면. 문구는 `web/src/i18n/*.json`, 화면 코드는 `web/src/app.js` 이고 고친 뒤 `python tools/build_web.py` ([docs/web.md](docs/web.md)) |
| RAG·LangGraph (화면 연결) | `app.py` 의 `CHAT` | 질문(dict)을 받아 답 글을 돌려주는 함수를 넣으면 화면의 "AI 에게 묻기"가 그 답을 씁니다 ([docs/web.md](docs/web.md) 5.2) |
| 백엔드 | `menuvision/service.py`, `menuvision/server.py` | 화면의 요청(사진 읽기·다시 찾기·저장된 요리 보기·질문)을 처리하는 함수와, Streamlit 없이 띄울 때의 주소(`/api/menu/read`, `/api/menu/match`, `/api/dishes`) |
| (파이썬 화면) | `summarize_entry(entry, lang)`, `vision.match_names([...])` | 화면에 그리기 좋은 납작한 요약, 사용자가 이름을 고쳤을 때 사진 없이 다시 찾기. `app_vision.py` 가 사용 예입니다 |

```python
graph.add_node("vision", make_vision_node(vision))   # LangGraph 에 끼우기
```

### 결과의 모양

메뉴판 한 줄(`entry`)마다:

| 값 | 뜻 |
|---|---|
| `text`, `price`, `section`, `note` | 메뉴판에 적힌 이름, 가격(원), 구역 제목, 덧붙임 글 |
| `options`, `qualifiers` | 괄호 안 선택 사항(`물`, `비빔`), 떼어 낸 꼬리말(`추가`, `2인분`, `특`) |
| `kind` | `dish` 요리 / `addon` 추가 메뉴 / `drink` 음료·주류 / `other` 요리 아님 |
| `unclear` | 엔진이 글자가 잘 안 보인다고 표시한 줄 |
| `status` | `matched` 자료와 확실히 연결 / `check` 후보는 있으나 **사용자 확인 필요** / `unknown` 자료에 없음 |
| `parts[].matches[]` | 자료에서 찾은 요리 후보. 조합 메뉴(`족발+보쌈`)는 부분마다 따로 |

후보마다 **어떤 근거로 이었는지**(`relation`)가 붙습니다.

| relation | 뜻 | 예 | 확인 필요 |
|---|---|---|---|
| `exact` | 자료에 같은 이름이 있음 | 김치찌개 → 김치찌개 | |
| `alias` | 표기만 다른 같은 이름 | 김치찌게 → 김치찌개, 오뎅탕 → 어묵탕 | |
| `set` | 이 요리를 중심으로 한 정식·세트 | 불고기 정식 → 불고기 | |
| `addon` | 이 요리의 추가 사리 | 칼국수사리 → 칼국수 | |
| `typo` | 자모 몇 개만 다른 이름 | 삼게탕 → 삼계탕 | ✔ |
| `variant` | 이름 끝이 같은 요리 (그 요리의 한 종류로 추정) | 참치김치찌개 → 김치찌개 | ✔ |
| `related` | 이름 안에 들어 있는 요리 (약한 관련) | 떡갈비반상 → 떡갈비 | ✔ |

`typo`·`variant`·`related` 는 틀릴 수 있습니다. 실제 자료에도 조기구이/조개구이, 전주비빔밥/진주비빔밥처럼 자모 하나만 다른 서로 다른 요리가 있습니다. 알레르기 안내로 이어지는 기능이므로 **`status` 가 `check` 인 줄은 화면에서 사용자에게 확인받은 뒤에 쓰세요.**

## 읽기 엔진 고르기

| | `llm` (기본) | `easyocr` (선택) |
|---|---|---|
| 방식 | 이미지 입력 LLM 에 사진을 보내 JSON 으로 받음 | PC 에서 OCR → 글자 위치로 줄 묶기 |
| 설치 | 추가 설치 없음 | `pip install -r requirements-ocr.txt` (PyTorch 포함, 수 GB) |
| 비용 | 사진마다 API 요금 | 없음 |
| 사진의 이동 | 모델 제공사로 전송됨 | PC 밖으로 나가지 않음 |
| 가격·구역 묶기 | 모델이 판단 | 글자 위치 규칙 (세로쓰기·많이 기운 사진에 약함) |

어느 쪽이 나은지는 추측하지 말고 **같은 사진으로 재서** 정하세요. 그 결과가 "모델 선정 근거"가 됩니다.

```bash
python -m menuvision.cli eval --labels eval/labels.yaml --engine llm
python -m menuvision.cli eval --labels eval/labels.yaml --engine easyocr
# VISION_MODEL 을 바꿔 가며 llm 을 여러 번 돌리면 모델끼리도 비교됩니다
```

보고서(`eval/results/*.md`)에 이름 재현율·정밀도, 가격 정확도, 자료 연결률, 사진별로 틀린 내용이 나옵니다.
실제 사진으로 평가하는 방법은 [docs/vision.md](docs/vision.md) 5장에 있습니다.

## 폴더 구조

```
menu-vision/
├── app.py                    앱: 관광객용 8개 언어 화면 (streamlit run app.py) — RAG 를 붙이는 자리(CHAT)가 여기 있음
├── app_vision.py             개발자용 확인 화면 (streamlit run app_vision.py)
├── web/
│   ├── index.html            화면 파일. app.py 가 이 파일을 띄운다 (tools/build_web.py 가 만듦 — 직접 고치지 않음)
│   └── src/
│       ├── app.js            화면 코드
│       ├── style.css         스타일 (색 이름은 맨 위에: 쪽빛·놋쇠·백자·옥색·고추)
│       ├── hosts.webp        맞이하는 두 사람 그림 (묶을 때 화면 파일 안에 들어감)
│       └── i18n/*.json       언어별 문구 8개 (ko 가 기준)
│   └── photos/               요리 사진 (Git 제외). 자동 수집한 사진 + index.json(출처), my/ 에는 직접 넣는 사진
├── config/menu_aliases.yaml  표기 사전 (찌게→찌개, 오뎅→어묵 …) — 팀이 관리
├── menuvision/
│   ├── settings.py           .env 설정
│   ├── image.py              사진 열기·방향 보정·축소 (저장하지 않음)
│   ├── prompts.py            메뉴판 읽기 프롬프트 (원샷)
│   ├── reader.py             읽기 엔진: LLM / EasyOCR
│   ├── layout.py             OCR 글자 상자 → 메뉴 줄
│   ├── normalize.py          비교용 키, 자모 분해, 이름 나누기, 가격 읽기
│   ├── catalog.py            CSV 세 개 → 메뉴 이름 색인
│   ├── matcher.py            메뉴판 이름 ↔ 자료의 요리
│   ├── schema.py             결과 자료형
│   ├── pipeline.py           MenuVision (사진 → 결과)
│   ├── handoff.py            화면 요약, RAG 문맥, LangGraph 노드, 화면용 결과
│   ├── photos.py             요리 사진 색인 (web/photos 의 사진을 이름으로 찾아 출처와 함께 넘김)
│   ├── service.py            화면의 요청 처리 (사진 읽기·다시 찾기·저장된 요리 보기·질문) — Streamlit 과 서버가 함께 씀
│   ├── server.py             화면 서버 (FastAPI, Streamlit 없이 띄울 때)
│   ├── evaluation.py         인식 평가
│   └── cli.py                명령줄 도구
├── samples/                  설치 확인용 샘플 메뉴판 3장 + 정답 (글자를 그려 만든 그림)
├── tools/
│   ├── make_sample_menus.py  샘플 그림 만들기
│   ├── holdout_check.py      처음 보는 메뉴판 이름의 자료 연결 비율 재기
│   ├── build_web.py          web/src → web/index.html (번역 누락 검사 포함)
│   ├── check_web.py          브라우저로 8개 언어 화면 점검 (선택)
│   └── fetch_dish_photos.py  요리 사진을 이름으로 찾아 내려받기 (위키미디어 공용, 한국관광공사, 레시피 자료)
├── tests/                    자동 테스트 (API 키·네트워크·실제 자료 불필요. tests/js 는 화면 코드를 node 로 돌리는 도구)
├── docs/vision.md            Vision 역할 문서 (설계·평가·한계) — 산출물 초안
├── docs/web.md               화면 문서 (8개 언어, 서버 주소, 검증, 한계)
├── docs/hosts-image.md       맞이 그림의 출처 기록 (PixAI 생성: 모델·프롬프트 전문·가공 내용)
└── data/processed/           전처리된 CSV 를 넣는 곳 (Git 제외)
```

## 확인된 것과 아직 확인하지 못한 것

| 항목 | 상태 |
|---|---|
| 팀의 CSV 세 개 읽기 | **확인됨.** 받은 파일 그대로 색인을 만들었습니다 (고유 이름 3,193개). 자료의 모든 이름이 정확히 찾아지고, 표기 통일 규칙이 800선의 서로 다른 요리를 합치지 않는 것을 검사했습니다 |
| 이름 잇기 | **확인됨.** AI Hub 메뉴판 이름의 20%를 빼 두고 나머지 자료로 이어 보는 시험을 세 번 했습니다 (docs/vision.md 4장) |
| EasyOCR 엔진 | **샘플에서 확인됨.** 실제로 설치해 샘플 3장을 읽었습니다. 다만 샘플은 글자를 그려 만든 그림이라 실제 사진의 인식률은 아닙니다 |
| LLM 엔진의 요청·응답 처리 | **확인됨.** 임시 서버로 실제 `langchain-openai` 가 보내는 요청(글 + 이미지)과 응답 해석을 확인했습니다 |
| 화면: 8개 언어 | **확인됨.** 브라우저로 언어마다 22개 화면 상태를 눌러 보아 오류 0, 번역 누락 0, 섞여 나온 한글 0 을 확인했습니다. 번역문 자체는 AI 가 쓴 것으로 **원어민 검수 전**입니다 |
| `streamlit run app.py` | **샘플에서 확인됨.** EasyOCR 엔진으로 띄워 브라우저에서 사진 올리기 → 12줄 읽기 → 확인 단계 → 이름 고치기 → 언어 바꾸기 → 주문 문장까지 눌러 보았습니다. 자료가 없을 때 데모로 열리는 것, 질문 함수를 연결하면 그 답이 나오는 것도 확인했습니다. 실제 휴대폰·카메라 촬영·배포 환경은 확인하지 못했습니다 |
| 화면: 베트남어·태국어·인도네시아어의 실제 요리 설명 | **자료에 없음.** 팀 자료가 5개 언어뿐이라 이 세 언어에서는 요리 이름·설명이 영어로 나옵니다 (화면 문구와 샘플 요리는 번역됨) |
| 화면: "한식" 탭 (사진 없이 고르기) | **확인됨.** 실제 자료로 800개가 22개 종류에 모두 들어가고, 5개 언어의 이름으로 찾아지고, 담아서 주문 문장까지 만들어지는 것을 Streamlit 에서 눌러 보았습니다. 목록은 한국 음식 전체이지 식당의 메뉴가 아니고 가격이 없습니다 (docs/web.md 3.2) |
| 화면: 주문할 때의 요리 정보 | **확인됨, 한계 있음.** 매운 정도와 알레르기 관련 재료가 장바구니·주문 화면에 나옵니다. 맵기 기록이 있는 요리가 거의 없어 대부분 낱말로 짐작한 "매울 수 있음"이나 "기록 없음"으로 나옵니다 (docs/web.md 3.3) |
| 화면: 기호에 맞는 음식 추천 | **확인됨, 한계 있음.** 7개 언어의 질문 14개로 실제 자료에서 추천이 나오는 것을 확인했습니다. LLM 없이 낱말 규칙으로 고르며, 자료에 적히지 않은 재료(김밥의 달걀 등)는 거르지 못합니다 (docs/web.md 3.4) |
| 화면: 요리 사진 | **화면 표시는 확인됨, 실제 수집은 미확인.** 사진과 출처가 화면에 뜨는 것은 Streamlit 과 화면 서버에서 확인했습니다. 수집 도구(`python tools/fetch_dish_photos.py`)는 접속할 수 없는 환경이라 시험용 서버로만 돌려 봤습니다. 실제로 몇 장이 받아지는지는 팀 PC 에서 돌려 봐야 압니다. 받은 뒤 `web/photos/review.html` 로 엉뚱한 사진을 지워야 합니다 (docs/web.md 3.5) |
| 화면: "AI 에게 묻기"가 전체 자료에서 찾기 | **확인됨, 한계 있음.** 요리 이름이나 재료를 쓰면 수집한 요리 1,873개에서 찾아 답합니다("가리비" → 가리비구이 등 3개). 스캔한 메뉴만 보던 문제를 고쳤습니다. 낱말로 찾는 것이라 문장의 뜻은 이해하지 못합니다 (docs/web.md 3.6) |
| 화면: "AI 에게 묻기"의 그 밖의 질문 | **답하지 못함.** RAG 를 붙일 자리(`app.py` 의 `CHAT`)와 주고받는 값의 모양을 정해 두었습니다 (docs/web.md 5.2) |
| LLM 이 실제 메뉴판을 얼마나 잘 읽는지 | **미확인.** OpenAI 키가 없는 환경에서 만들었습니다. 팀이 `eval` 로 재야 합니다 |
| 실제 식당 사진 | **미확인.** 실제 사진을 한 장도 쓰지 못했습니다. 손글씨·세로쓰기·빛 반사·기울어짐에서의 성능은 알 수 없습니다 |

기본 모델 `openai:gpt-6-luna` 는 OpenAI 모델 문서에 입력 형식이 "text, image"로 적혀 있는 것을 확인하고 넣었습니다 (2026-12-10 열람). 다른 모델로 바꿀 때는 이미지 입력을 지원하는지 먼저 확인하세요.
