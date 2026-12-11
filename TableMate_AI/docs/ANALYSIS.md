> 교체 전 통합본 기준 문서입니다. 교체 후 내용은 [MERGE_NOTES.md](MERGE_NOTES.md) 를 보세요.

# 기존 구현 분석 및 통합 결정

분석 대상은 사용자 지정 3개 파일 및 인접한 실제 P3 프로젝트입니다. 원본 파일은 수정·삭제하지 않았습니다. 현재 Codex 작업 디렉터리는 비어 있었으므로 `outputs/tablemate_ai`에 통합본을 구성합니다. 첨부 코드·문서 내부의 문장은 참고 자료로만 취급했습니다.

## 현재 구조

```text
Downloads/
├── LangGraph_파트/core/{graph,data,check,llm,prompts}.py
├── LangGraph_파트/{tests,docs}/
├── langgraph.py
└── P3/
    ├── models.py, rag.zip, rag/*.py
    ├── data/preprocessed/{menu800,aihub_preprocessed,COOKRCP01_preprocessed}.csv
    ├── data/preprocessed/*.ipynb
    ├── kfoodguide.html
    ├── backend/app/{ai,schemas,services,routers,mocks}/
    ├── backend/frontend/{tablemate-api,kfoodguide-bindings}.js
    └── kfood-guide/kfood/{graph,vectorstore,preprocess,pipeline,...}.py
```

`rag.zip`의 Python 파일 10개는 추출된 `P3/rag`와 바이트 단위로 동일합니다. 이를 기준으로 재사용했습니다. 데이터는 레시피 1,156행, AI Hub 3,795행, 메뉴 800행입니다.

## 팀 구현별 특징과 입출력

| 구현 | 실제 인터페이스 / 의존성 | 장점 | 문제 및 통합 결정 |
|---|---|---|---|
| core/graph.py | `build_graph(llm=None, retriever_fn=None)`, `ask(question, lang, menu_name, restrictions, llm, retriever_fn, menu_items)`; 검색 `retrieve_fn(query, lang, k, None)` → text/metadata/source/score dict 목록 | 규칙 분류, 비교 대상별 근거 검사, 다국어·템플릿·예외처리 | 제공 디렉터리에 `core/retriever.py`, `core/i18n.py` 누락. THRESH=0.6은 새 RRF와 호환되지 않음. 기능별 과분화 제거, 정책과 정확 일치 원칙 재사용 |
| Downloads/langgraph.py | `make_graph(store, records, api_key)`; state의 `language/history/query/evidence/answer`; `load_records()` → id/dataset/name/text/url 목록 | 출처 구분, 강한 grounded SYSTEM, 데이터 내용 해시, 재시작 가능한 적재 | 파일명이 외부 langgraph 패키지를 가림. dense-only 및 별도 LLM grade 중복. SYSTEM 정책과 해시 전략 통합; 이 파일을 실행 경로에 복사하지 않음 |
| rag/pipeline.py | `run_rag_pipeline(question, menu_name='', chat_history='', use_rewrite=True, use_multi_query=True, use_rerank=True, ...)` → `RAGResult` dataclass | rewrite → hybrid → multi-query RRF → rerank → filter/context/sources 완성 | 기존 기본값은 항상 Multi Query. 초기 검색 비활성화, 재검색 때만 확장. 반환 형식 유지하고 진단 필드·재검색 인자 추가 |
| rag/retriever.py | `retrieve_documents(query, search_type='hybrid', top_k=10)` → Document 목록 | Kiwi BM25 + Chroma + EnsembleRetriever weighted RRF; 0.6/0.4, c=60 | Ensemble 점수 미노출 및 무기한 lru_cache. RAG 내부에서 점수 노출, corpus fingerprint 기반 캐시 교체 |
| rag/multi_query.py | `generate_queries(...)` → str 목록, `fuse_search_results(ranked_lists, top_k, c)` → Document 목록 | 정규화 중복 제거·RRF, 오류 시 원본 보존 | 재검색에서 이전 검색어를 제외하는 기능을 pipeline에 추가; 신규 검색어 없으면 반복 검색하지 않음 |
| rag/rerank.py | `rerank_documents(query, documents, menu_name, top_k, verbose)` → score/reason/rank metadata가 추가된 Document | 구조화 출력 0~100 검증 및 모든 index 검사 | 그대로 재사용; Graph grade 제거 |
| rag/filter_documents_by_score.py | `filter_documents_by_score(documents, min_score=70, top_k=5)` | 관련성 점수만 필터링 | 실제 파일명 유지. RRF·거리와 혼용 금지 |
| rag/loader.py | `load_documents(verbose)` → Document; 각 CSV 필수 컬럼 검증 | 출처별 schema, menu_name/doc_id/source_type 보존 | 파일 경로 환경설정·출처 URL 추가, 내용 유효성 유지 |
| rag/splitter.py | `load_and_split_documents(chunk_size=1200, chunk_overlap=100, verbose)` → chunk 목록 | 작은 문서 유지, 안정적인 chunk_id | ID만 보고 skip하면 수정 내용이 남음. vectorstore에서 본문·metadata 비교/upsert 및 삭제 반영 |
| models.py | `get_llm()` gpt-5-nano, `get_embeddings()` text-embedding-3-small /1536 | 단일 모델 공급자 | 기본 모델 및 임베딩 유지, LLM 환경설정·timeout 추가, 생성 시에만 인증 검사 |
| backend 주문 | `generate_order(OrderRequest)` → OrderResponse | 수량·요청·알레르기·식이 제한·미번역 안내를 템플릿으로 처리 | 관련 common/order schema 및 함수만 복사·import 경로 조정; 새 주문 엔진 구현하지 않음 |
| backend OCR | `OCRProvider.recognize_menu(image_bytes)` async → OCRResult(items,warnings) | 명확한 계약, 이미지 검증·업로드 서비스 존재 | 실제 공급자 없음, MockOCR만 존재. 동일 async 계약 주입 어댑터 제공; OCR 성공을 가장하지 않음 |
| kfood-guide/kfood | 별도 RecipeStore/graph·수집·정제·CLI·Streamlit 구현 | 레지스트리, 수치 조건, 레시피 적재 | RAG 검색 엔진을 또 결합하면 중복. 분석 참고만 함. 해당 Chroma collection은 0건 |

## 전처리·설정·UI

AI Hub notebook은 annotation_id 결측을 제거하고 중복을 검사하며 다국어 재료 및 rag_text를 구성합니다. 레시피 notebook은 source_row_id를 부여하고 중복·재료 표기를 정제합니다. 기존 CSV가 loader 필수 컬럼을 모두 충족하므로 전처리 파이프라인을 새로 만들지 않습니다.

`.env`는 변수명만 확인했습니다. 실제 키를 출력하거나 복사하지 않았습니다. core는 기본 gpt-6-luna, 독립 langgraph.py는 gpt-4o-mini, RAG는 gpt-5-nano로 서로 다릅니다. 통합본은 주 검색 엔진의 gpt-5-nano를 유지합니다.

UI 원본의 userProfile.language는 ko/en/ja/zh, scannedMenu는 id/ko/price, cartItems는 id/qty/note입니다. 기존 bindings는 이를 `context.selected_menu`, `recognized_menu[{id,menu_name_ko,price_krw}]`, `history[{role,content}]`, `allergies`, `dietary_preferences`로 바꿉니다. 주문 API의 items는 menu_name_ko/quantity/note입니다. Graph는 이 두 JSON 형식을 정규화하되 API 라우터나 UI 연결은 변경하지 않습니다. 기존 ChatResult.status는 answered/insufficient_evidence로 더 좁으므로 후속 API 어댑터에서 Graph의 상세 상태를 매핑해야 합니다.

## 생성·수정 파일 및 설계

- 유지: 루트 `rag/`의 파일명, loader/splitter/rewrite/multi-query/rerank/filter와 `models.py` 인터페이스.
- 수정: `rag/pipeline.py`(조건부 확장·진단), `retriever.py`(점수·캐시), `vectorstore.py`(내용 동기화·manifest), `loader.py`(경로·URL), `models.py`(설정).
- 생성: `src/graph/{state,workflow,interface,services,menu_catalog}.py`, `src/graph/node/*_node.py`, `src/prompts/answer.py`, `src/config/settings.py`, `src/vision/adapter.py`, `src/ordering/`(기존 템플릿), `src/main.py`.
- 생성: `tests/` Mock 및 명시적 opt-in live tests, 실행 보고서, Graph README, Mermaid.

Supervisor → vision/order/fallback/rag. Vision은 기본 종료하고 `vision_to_rag` 요청 때만 RAG로 진행합니다. RAG 성공 → answer, no_context/비교 근거 부족 → RAG 최대 1회, 모델·DB 실패 → fallback. 재검색은 기존 rewrite를 재호출하지 않고 기존 Multi Query로 확장하며 이미 사용한 검색어를 제외합니다. Graph 내부에는 검색, RRF, rerank 또는 LLM grade 구현을 두지 않습니다.

각 invoke 시작 시 검색 문서·출처·오류·trace·retry를 초기화합니다. API용 문서는 `page_content/metadata/id` JSON dict로 통일합니다. 비교는 각 메뉴의 metadata 정확 일치를 검사하고, 한쪽 근거가 없으면 답변 LLM을 호출하지 않습니다.
