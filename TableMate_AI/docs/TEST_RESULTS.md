# 테스트 결과

2026-12-10 Asia/Seoul. 원본 보고서의 성공 수치를 재사용하지 않고, 통합 코드에서 다시 실행했습니다.

## 최종 실행

```text
Python 3.13.18 (격리 환경)
python -m pytest -q --tb=short --junitxml=docs/test-results.xml
587 passed, 2 skipped, 1 warning in 26.57s

python -m pip check
No broken requirements found.
```

| 테스트 묶음 | 통과 | Skip |
|---|---:|---:|
| 기존 RAG / LangGraph | 59 | 2 |
| 기존 Vision / 프론트엔드 | 493 | 0 |
| 통합 신규 | 35 | 0 |

`src/langgraph_core`의 기존 50개 이상 내부 단위 검증은 기존 pytest 래퍼가 실행하고 모든 내부 검증 성공을 확인합니다. 표의 카운트는 pytest 테스트 케이스 수입니다. 두 skip은 키/운영 인덱스/명시적 `TABLEMATE_RUN_LIVE=1`이 필요한 유료 API 테스트입니다. 삭제·xfail·네트워크 실패 무시로 통과시킨 테스트는 없습니다. 원래 독립 Vision 테스트의 경로/미연결 CHAT/고정 payload 필드 등은 통합 계약에 맞게 기대값을 갱신했습니다(변경 이유는 INTEGRATION.md).

## 확인한 항목

| 영역 | 실제 검증 방식과 결과 |
|---|---|
| Vision | 기존 FakeReader/가짜 모델 응답 + 실제 이미지 전처리: 업로드 바이트 검증, 이름/가격/분류, 별칭, 오타·variant 후보, 수정 재검색, OCR 실패 처리 통과 |
| 실제 CSV | 세 CSV의 필수 컬럼, 행 수, 실제 메뉴명 매칭, 카테고리·별칭·재료 집계 검증 통과. 800 / 2,230 / 1,156행. 데이터 SHA-256 원본 동일 |
| Dense/BM25/RRF | 실제 Chroma·Kiwi·BM25, 결정적 로컬 Embeddings 주입으로 색인 갱신/삭제/캐시/메뉴 범위 Top-K 이전 적용/가중 RRF 검증 통과 |
| Rerank/Rewrite/Multi Query | 기존 파이프라인의 모의 모델 기반 점수·중복·필터/재시도 검증 통과. 실제 유료 모델 품질 검증 아님 |
| OCR→Graph→RAG | 동일 MenuVision과 이미지 읽기를 재사용하고 가격/원문/후보/출처를 유지하는 어댑터 검증 통과 |
| 선택 메뉴 | 비빔밥 선택 + “소고기가 들어가나요?”가 question과 menu_name을 정확히 전달. 다른 메뉴 문서 제거, 재정렬된 문서 ID가 최종 근거에 포함됨 확인 |
| 후보 미확정 | check/unknown은 문서/출처 없이 need_menu. 사용자 pick 후에만 확인된 음식 범위 사용. 예전 클라이언트의 dishes 배열만으로 확정하지 않음 |
| 알레르기 | present/explicit_absent/unknown 단위 검증, 땅콩 정보가 없으면 unknown·직원 확인 안내. 콩/땅콩 중첩에 의한 잘못된 항목 추출도 보완 |
| 대화·프로필 | 언어 코드, 알레르기, noPork/noBeef/vegan, 선택 ID, 원본 후보 pick, 최근 대화 이력 전달 검증 통과 |
| 다국어 | 8개 언어 코드 수용, UI 번역 키 8×426개, vi/th/id 번역 호출 3단계의 모의 모델 검증. 미연결시 안내 검증 |
| 주문 | UI 생성 버튼이 chat transport를 통해 request_type=order를 전달, 실제 Order Node의 수량·메뉴·알레르기·요청 한국어 문장 생성 검증 통과 |
| HTTP | FastAPI TestClient에서 실제 read/match/catalog/health/chat 경로와 공유 Vision 검증 통과 |
| Streamlit | AppTest로 페이지 표시/요청 1회 처리/오류 전달/CHAT 연결 검증 통과. 실제 서버 기동 및 브라우저 표시 확인 |
| 프론트엔드 | 기존 Node 실행 계산 테스트 및 신규 CHAT/후보/이력/Order transport 회귀 테스트 통과. JS 문법/번들 최신성/8개 언어/스타일 계약 검증 통과 |
| 장애 처리 | 검색 실패의 direct_csv 경로·경고, 미확정 메뉴 차단, 연결된 CHAT 장애 시 샘플 재료로 조용히 대체하지 않음 검증 |

## 요청된 CLI 5개

아래 명령을 `--mock` 없이 실행했습니다. 실제 API 키와 운영 Chroma DB가 없는 상태에서 **실제 CSV 대체 경로**로 모두 exit 0 / status=ok이며, 해당 메뉴 문서·출처를 반환했습니다. 하이브리드 성공으로 표시하지 않습니다.

```bash
python -m src.main --question "비빔밥에 소고기가 들어가나요?" --language ko
python -m src.main --question "땅콩 알레르기가 있는데 비빔밥을 먹어도 되나요?" --language ko
python -m src.main --question "비빔밥에 어떤 재료가 들어가나요?" --language ko
python -m src.main --question "김치찌개는 매운 음식인가요?" --language ko
python -m src.main --question "Does bibimbap contain beef?" --language en
```

모든 응답의 `retrieval_mode`는 `direct_csv`이며 키/DB 부재 오류 종류를 warnings로 제공합니다. 땅콩 질문은 `allergen_evidence=[{allergen:peanut,state:unknown,source_count:0}]`으로 처리합니다. 전체 입력/JSON 출력은 `cli-offline-results.json`에 보존했습니다.

## 브라우저 범위와 미검증

실제 Streamlit 서버에서 기존 모바일 화면·샘플 목록·비빔밥 상세·장바구니·주문 문장, 8개 언어 설정 전환을 직접 확인했습니다. 자세한 기록은 `BROWSER_CHECK.md`입니다. 자동 `tools/check_web.py`는 macOS sandbox의 Chromium Mach bootstrap 권한 오류로 브라우저를 시작하지 못해 완주하지 못했습니다.

실제 모델 OCR 정확도, 유료 임베딩/재정렬/생성, 실제 베트남어·태국어·인도네시아어 번역 품질, EasyOCR 모델, 음성·클립보드, 모든 버튼의 브라우저 완주는 미검증입니다. source ZIP에 운영 vectorstore를 넣거나 API 키를 복사하지 않았습니다. 모델·이미지·키를 준비한 뒤 `TABLEMATE_RUN_LIVE=1 python -m pytest -m live -v`로 별도 확인할 수 있습니다.

## 증거 파일

- `test-results.xml`: 최종 pytest JUnit 결과
- `pip-check.txt`: 실제 pip check 출력
- `cli-offline-results.json`: 요청된 CLI 5개의 실제 응답
- `datasets.json`: 컬럼·행 수·Catalog 통계·CSV SHA-256
- `file-changes.json`: 원본 대비 파일별 변경/불변/신규 및 해시

유일한 런타임 경고는 기존 `langchain-community`의 사용 중단 예고입니다. BM25 동작 보존을 위해 기존 구현을 유지했습니다.

## 2026-12-11 수정 뒤 다시 실행

위 표는 2026-12-10 통합 시점의 결과다. `docs/PATCH_2026-12-11.md` 의 수정을 넣은 뒤 다시 실행한 결과는 아래와 같다 (Linux, API 키 없음).

```text
Python 3.13 / requirements.txt 설치   python -m pytest -q   →  634 passed, 2 skipped, 1 warning
Python 3.11 / requirements.txt 설치   python -m pytest -q   →  634 passed, 2 skipped, 1 warning
python tools/check_web.py             →  8개 언어 × 화면 22개 모두 통과 (오류 0 · 번역 없음 0 · 한글 섞임 0 · 스크롤 문제 0)
```

늘어난 47개는 `tests/test_chat_search_and_order.py` 34개, `tests/test_screen_logic.py` 7개, `tests/test_service.py` 3개, `tests/test_photos.py`·`tests/test_catalog_matcher.py`·`tests/test_real_data.py` 각 1개다. 위 "확인한 항목" 표의 "UI 번역 키 8×426개"는 지금 8×429개다. 건너뛴 2개는 전과 같이 유료 API 를 쓰는 `tests/test_live.py` 다.

