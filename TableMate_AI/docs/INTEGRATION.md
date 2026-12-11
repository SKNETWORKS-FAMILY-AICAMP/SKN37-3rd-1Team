# 통합 구현 보고

## 입력물과 재사용

요청 본문의 예전 파일명 대신 실제 제공된 `tablemate_ai-2.zip`, `menu-vision-4.zip`를 분석했습니다. 포함된 문서는 참고 자료로만 취급했습니다. ZIP의 `.env`는 추출·복사·내용 출력하지 않았습니다. 원본 ZIP과 원본 데이터는 수정하지 않았습니다.

A에서 `rag/`, `src/graph/`, `src/langgraph_core/`, `src/prompts/`, `src/ordering/`, `src/config/`, `models.py`, `examples/`와 모든 기존 테스트를 재사용했습니다. B에서 `menuvision/`, `web/`, `app.py`, `app_vision.py`, `config/menu_aliases.yaml`, `samples/`, 도구와 모든 기존 테스트를 재사용했습니다. CSS, 이미지 자산과 8개 언어 JSON은 그대로 보존했습니다. `web/index.html`은 기존 빌드 도구로 기존 화면을 다시 묶었습니다.

## 추가·변경 파일

| 파일 | 변경과 이유 |
|---|---|
| `src/integration/vision.py` (신규) | MenuVision → OCRProvider 변환. 전체 후보·원문·가격·분류·출처 보존, 사용자 pick 검증, 검색 가능 여부 계산 |
| `src/integration/chat.py` (신규) | SPA CHAT dict → run_request, 한국어 주문 문장, 실제 문서 출처를 문자열 응답에 첨부 |
| `src/integration/languages.py` (신규) | vi/th/id 질문·근거 답변 번역, 번역 불가 안내 |
| `src/integration/safety.py` (신규) | 알레르기 present/explicit_absent/unknown 구분. 기록 부재는 unknown |
| `src/config/paths.py` (신규) | 공통 CSV 경로, AI Hub 두 파일명, 서로 다른 데이터 경로 설정 차단 |
| `app.py` | CHAT 연결, Streamlit cache_resource를 통해 동일 MenuVision 재사용 |
| `menuvision/server.py` | 선택적 HTTP 실행에도 `/api/chat` 추가, 공유 Vision 사용 |
| `menuvision/settings.py`, `catalog.py` | 기본 경로 통일, AI Hub 호환 패턴 |
| `menuvision/handoff.py` | OCR confidence와 후보 sources/source_url도 전달 |
| `src/vision/adapter.py`, `src/graph/node/vision_node.py` | 기존 단순 OCRResult와 새 rich payload 구별. 확정되지 않은 메뉴의 자동 확정 차단 |
| `src/graph/workflow.py`, `adapters.py`, `state.py`, `interface.py` | per-request 검색 상태 격리, 원 질문·이력·메뉴 범위 전달, 출처 종류 변환, 근거 경로·안전성 상태 노출 |
| `src/langgraph_core/graph.py`, `data.py`, `retriever.py`, `i18n.py` | 재료를 메뉴로 오인하는 오류, 별칭 조회, 정확한 메뉴에서도 RAG 호출, 실제 재정렬 문서 사용, 프로필 제한 확장 |
| `rag/loader.py`, `retriever.py`, `vectorstore.py` | 공통 경로, 별칭까지 정확한 범위 검색, 빈 환경변수 처리. 기존 RRF/BM25/청킹/점수 기준 유지 |
| `src/config/settings.py` | 8개 언어 및 zh-Hans→zh, zh-Hant→zh_t |
| `src/graph/node/order_node.py` | 번역 미지원 언어는 한국어 주문과 `translation_complete=false` |
| `web/src/app.js` | 선택 ID·후보 pick·이력 전송, Order Node 연결, 기존 로컬 추천 보존, 백엔드 장애 시 데모 재료로 대체하지 않음 |
| `tests/test_integration.py` (신규) | 실제 어댑터/Graph/Chroma/프론트엔드 계산 및 문자열 계약 검증 |
| `requirements*`, `.env.example`, `.gitignore`, `docs/` | 설치·운영·출처·검증 재현성 |

전체 파일 단위의 unchanged/modified/added 목록과 SHA-256은 `file-changes.json`을 참고하세요.

## 데이터 전달 계약

```json
{
  "message": "소고기가 들어가나요?",
  "language": "zh-Hant",
  "profile": {"allergies": ["peanut"], "diet": ["noPork"]},
  "selected": "scan_1",
  "menu": [{"id":"scan_1", "text":"비빔밥", "price":9000, "status":"matched", "parts":[{"text":"비빔밥", "pick":0, "candidates":[{"name_ko":"비빔밥","relation":"exact","confirmed":true,"score":1.0}]}]}],
  "history": [{"role":"user","content":"비빔밥이 뭐예요?"}]
}
```

`message→question`, 언어 정규화, `profile.allergies→allergies`, `profile.diet→dietary_preferences`, 선택 ID를 현재 메뉴 행에 대응하여 `menu_name`, 메뉴 행 전체를 `menu_items`로 변환합니다. `menu_name_ko`, `standard_names`, `board_text`, `price_krw`, `status`, `rag_eligible`, `user_confirmed`를 계산하며 원본 필드를 유지합니다. `dishes` 배열만 전달하는 예전 클라이언트도 원문을 Catalog에서 다시 확인합니다. 후보 문자열만으로 확정하지 않습니다. SPA 반환은 기존과 같은 문자열(`data.text`)이며 근거 이름·파일·chunk ID·URL(있을 때)을 함께 표시합니다.

주문은 기존 chat transport 안에 `request_type=order`, cart ID/수량/요청을 보내고 실제 Order Node가 생성합니다. 장바구니 요리 이름은 메뉴판 원문이며 유사 후보 이름으로 바꿔 주문하지 않습니다. 전송·결제 기능은 없습니다. 사용자 자유 입력은 번역 확인이 필요한 원문으로 보존합니다.

## 공통 데이터

CSV는 수정·이름 변경·중복 복사하지 않았습니다. `data/preprocessed/`의 menu800 800행, AI Hub 2,230행, 식약처 레시피 1,156행을 공유합니다. Vision은 3,193개 고유 이름의 Catalog를 구성합니다. RAG는 기존 중복 제거에 따라 3,520개 문서를 로드합니다. 원본 필드와 각 CSV SHA-256, 컬럼 목록은 `datasets.json`에 있습니다.

CSV 값을 문자열로 읽은 후 JSON 배열 재료/알레르기, 숫자 맵기·가격 등을 기존 로더로 변환합니다. AI Hub 특정 식당의 관측 기록은 완전한 재료 목록이나 알레르기 안전 보증이 아닙니다. 일반 레시피도 실제 식당과 같다고 단정하지 않습니다. AI Hub 파일의 양식이 달라 필수 컬럼이 없으면 명시적인 설정 오류가 발생합니다.

## 검색·안전성과 언어

Dense:BM25 가중치 0.6:0.4, RRF C=60, 재정렬 점수 0~100과 기본 최소 70, 기존 Query Rewrite/Multi Query, 문서 ID 및 중복 제거를 유지했습니다. 기본 요청은 기존처럼 Multi Query를 끄고 필요할 때 `run_rag_pipeline(use_multi_query=True)`로 켤 수 있습니다. 정확한 메뉴 범위를 두 검색의 Top-K 이전에 적용합니다.

알레르기 근거는 `present`(근거에 관련 재료 있음), `explicit_absent`(출처에서 부재를 명시), `unknown`(포함 여부를 입증할 자료 없음)입니다. 현재 세 CSV는 부재를 보장하는 필드를 제공하지 않으므로, 단순히 라벨이 비어 있다는 이유로 `explicit_absent`가 되지 않습니다. 향후 검증된 문서가 명시적 부재 메타데이터와 source_url을 제공할 때만 해당 상태를 씁니다. 실제 식당의 교차접촉 안전을 보장하지 않습니다.

기본 QA 5개 언어는 기존 프롬프트·검증기를 사용합니다. vi/th/id는 영어로 질문을 번역하고 같은 코어에서 근거를 확인한 후 요청 언어로 번역합니다. 번역 모델이 없거나 실패하면 해당 언어로 번역 불가를 알리고 원문을 보존합니다. 실제 3개 언어의 모델 품질은 이번에 평가하지 않았습니다. 주문 템플릿 번역 지원은 ko/en/ja/zh이며 zh_t/vi/th/id는 한국어 문장만 제공합니다.

## 의존성·환경

시스템 Python 3.10.4에는 필요한 패키지가 설치되어 있지 않았습니다. 시스템 환경을 변경하지 않고 작업 폴더의 격리 Python 3.13.18 환경에 설치했습니다. B의 langchain-core 1.9.2 / langchain-openai 1.8.8 / pillow 13.0.0과 A의 RAG 추가 패키지를 함께 resolver로 검증했으며 `pip check`를 통과했습니다. 런타임 requirements는 고정 버전이며 실제 모든 전이 의존성은 `requirements-lock.txt`에 기록했습니다. 브라우저 도구는 `requirements-dev.txt`, EasyOCR는 `requirements-ocr.txt`로 분리했습니다.

패키지 기본 요건 확인 출처: [LangChain 공식 패키지](https://pypi.org/project/langchain/), [LangChain Core](https://pypi.org/project/langchain-core/), [Streamlit](https://pypi.org/project/streamlit/). 최종 호환성 판단은 이 환경의 실제 설치/테스트 결과에 따릅니다.

## 기존 테스트의 계약 변경

기존 RAG·LangGraph·Vision 테스트 항목을 모두 유지했습니다. 두 conftest의 같은 이름 FakeLLM 충돌은 fixture 내부 import로 해결했습니다. preprocessed 경로, 통합 CHAT 존재, OCR confidence 필드, 정확한 메뉴의 RAG 실행에 대한 기대값을 새 계약에 맞게 변경했습니다. `assert not p.calls`는 `len(p.calls)==1` 및 `menu_name` 일치 확인으로 강화했습니다. 원본 테스트와의 차이는 변경 목록에 기록했습니다. 기존 검증을 삭제하거나 xfail로 숨기지 않았습니다.

## 남은 한계

- 실제 키를 사용하지 않아 실제 OCR 모델·OpenAI 임베딩·유료 재정렬/생성·실제 번역 품질은 미검증입니다.
- production Chroma DB를 생성하지 않았습니다. 테스트에서는 실제 Chroma/Kiwi/BM25를 로컬 결정적 임베딩으로 검증했습니다.
- 브라우저 자동 검사용 Chromium 프로세스는 macOS sandbox의 Mach 권한 오류로 시작하지 못했습니다. 별도 브라우저 도구로 Streamlit 화면과 8개 언어 전환, 샘플 상세·장바구니·주문 화면을 직접 점검했습니다. 모든 버튼의 브라우저 완주를 주장하지 않습니다.
- EasyOCR·브라우저 음성·클립보드·실제 업로드 OCR 정확도·식당 운영에 대한 실사용 검증은 별도 필요합니다.
- 복합 메뉴는 단일 메뉴 RAG 범위로 확정하지 않습니다. 현재 UI에서 개별 음식을 다시 고르거나 이름을 수정하여 확인해야 합니다.
- 기존 `langchain-community`의 사용 중단 예고 경고가 있습니다. 기존 BM25 코드를 보존했습니다.

현재 메뉴 상세의 데이터 번역은 원본 CSV가 제공하는 5개 언어를 유지합니다. vi/th/id의 추가 설명은 AI 질의응답으로 번역할 수 있으며, CSV에 없는 메뉴 설명 번역을 프론트엔드에서 임의로 만들어 채우지 않습니다.
