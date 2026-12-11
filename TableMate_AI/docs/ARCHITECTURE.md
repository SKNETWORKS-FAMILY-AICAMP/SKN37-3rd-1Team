# TableMate AI 아키텍처

## 디렉터리

```text
TableMate_AI/
  app.py, app_vision.py, models.py
  web/index.html, web/src/{app.js,style.css,i18n/}, web/photos/
  menuvision/{pipeline,reader,catalog,matcher,service,handoff,...}.py
  rag/{pipeline,retriever,vectorstore,query_rewrite,multi_query,rerank,splitter,...}.py
  src/
    integration/{chat,vision,languages,safety}.py
    config/{settings,paths}.py
    graph/{workflow,state,interface,services,adapters,node/}
    langgraph_core/{graph,data,retriever,prompts,check,verify,i18n,llm}.py
    ordering/, vision/, prompts/, main.py
  data/preprocessed/{menu800.csv,aihub_menu_korean_clean.csv,COOKRCP01_preprocessed.csv}
  config/menu_aliases.yaml
  samples/, examples/, tests/, tools/, docs/
  requirements.txt, requirements-lock.txt, requirements-dev.txt, requirements-ocr.txt
  .env.example, .gitignore
```

`data/vectorstore/chroma/`는 빌드 후 로컬에서 생성되며 소스 ZIP에 포함하지 않습니다.

## 전체 흐름

```mermaid
flowchart TD
  UI[기존 모바일 SPA] -->|사진 read| Service[menuvision.service]
  Service --> Vision[공유 MenuVision: reader → matcher → Catalog]
  Vision -->|원문/가격/status/후보/출처| UI
  UI -->|후보 확인/메뉴 선택/질문/프로필/이력| Chat[ChatAdapter]
  Chat --> Request[normalize_request]
  Request --> Route[Graph route]
  Route -->|이미지 Graph 요청| Adapter[MenuVisionOCRProvider]
  Adapter --> Vision
  Adapter -->|확정된 메뉴만| Core[LangGraph core]
  Route -->|질문| Core
  Route -->|장바구니| Order[Order Node / 기존 템플릿]
  Core --> Classify[Supervisor 역할: classify / extract_dish]
  Classify -->|메뉴 불명확| Clarify[확인 질문 / fallback]
  Classify --> Search[메뉴별 정확한 범위]
  Search --> Rewrite[Query Rewrite / 선택적 Multi Query]
  Rewrite --> Hybrid[Dense + Kiwi BM25]
  Hybrid --> RRF[가중 RRF / 중복 제거]
  RRF --> Rerank[재정렬 / 점수 필터]
  Rerank --> Grade[문서 범위 / 근거 검증]
  Grade --> Answer[Answer 역할: generate / verify / finalize]
  Grade -->|근거 부족| Clarify
  Answer --> Safety[알레르기 3상태 / 필요한 언어 번역]
  Safety --> Chat
  Order --> Chat
  Chat -->|문자열 답변 + 출처| UI
```

외부 Graph의 노드명은 `route/vision/core/order/fallback`입니다. 기존 `src/langgraph_core/graph.py` 내부의 `classify/extract_dish/search/generate/finalize`가 Supervisor·RAG·Answer 역할을 수행합니다. 이름만 맞추기 위해 동작 중인 코어를 새 그래프로 교체하지 않았습니다. `src/graph/node/`의 기존 OCR·주문·Fallback 노드도 유지했습니다.

## 경계와 신뢰

Vision은 메뉴판 글자를 Catalog의 표준 이름과 연결할 뿐, 알레르기 안전을 판정하지 않습니다. `matched/check/unknown`을 그대로 유지하며 후보의 원문, relation, score, 출처를 보존합니다. `check/unknown`은 사용자 확인 전까지 RAG 검색 범위로 사용할 수 없습니다. 여러 음식이 섞인 조합 메뉴는 단일 음식으로 확정하지 않습니다.

선택 메뉴가 있는 상대 질문의 재료명(예: 소고기)은 선택 메뉴를 덮어쓰지 않습니다. 질문에 다른 실제 메뉴를 명시하면 기존 Graph 계약대로 명시한 메뉴가 우선합니다. 선택도 메뉴 언급도 없는 지시어/재료 질문은 메뉴를 확인하도록 요청합니다.

메뉴별 검색은 Dense Top-K 이전의 Chroma 필터, BM25 Top-K 이전의 범위 필터, 어댑터의 canonical 이름 확인을 거칩니다. Vision의 별칭 규칙을 공유하므로 찌게/찌개 같은 표기 차이는 같은 범위로 취급하되, 원본 문서의 메뉴명은 보존합니다. 재정렬된 문서는 출처 종류를 올바르게 변환하여 실제 Answer 문맥에 들어갑니다.

벡터 검색/재정렬 실패 시 실제 CSV의 해당 메뉴 근거를 조회하는 기존 대체 경로를 유지합니다. `retrieval_mode=direct_csv`, 오류 종류와 `warnings`로 명시하며 하이브리드 성공으로 표시하지 않습니다. 관련 메뉴의 근거가 없으면 `no_context`로 처리합니다.
