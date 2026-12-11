> 교체 전 통합본 기준 문서입니다. 교체 후 내용은 [MERGE_NOTES.md](MERGE_NOTES.md) 를 보세요.

# 변경 파일

원본 Downloads 파일은 보존했습니다. 통합본의 기준 및 해시는 [provenance.json](provenance.json)에 기록했습니다. 비어 있는 작업 디렉터리에 통합본을 생성했으며 기존 전체 앱을 재작성하지 않았습니다.

| 파일 | 변경·재사용 내용 |
|---|---|
| models.py | 원본 모델·임베딩 identity 유지. LLM_MODEL 환경설정, timeout/max_retries 지정 |
| rag/__init__.py, query_rewrite.py, multi_query.py, rerank.py, filter_documents_by_score.py, splitter.py | 원본 그대로 재사용 |
| rag/pipeline.py | 기존 Pipeline/결과 유지. 기본 multi-query off, retry_query/previous_queries, 진단 문서 추가 |
| rag/loader.py | 기존 출처별 로딩·schema 유지. 데이터 디렉터리 환경설정과 기본 출처 URL 추가 |
| rag/retriever.py | 기존 Kiwi 토큰화·BM25·Chroma·weighted RRF 식과 검색 함수 유지. 점수 metadata 노출, 데이터 fingerprint 캐시 키, 캐시 무효화 추가. 기존 출력용 함수 유지 |
| rag/vectorstore.py | collection/model/metric 및 적재 인터페이스 유지. ID만 비교하던 적재를 본문·metadata 비교/upsert/삭제 동기화로 수정. manifest 검증과 캐시 무효화, 기존 진단 함수 유지 |
| rag/corpus.py | 새 내용 기반 fingerprint |
| src/graph/state.py | JSON 가능한 통합 GraphState |
| src/graph/workflow.py | 6노드 Graph, 조건부 분기, 재검색 최대 1회, ask/run_request 진입점 |
| src/graph/interface.py | 기존 UI/API JSON 및 lang 정규화, 장바구니 ID 해석, 출력 직렬화 검증 |
| src/graph/services.py | 실제 pipeline/LLM lazy 호출 및 테스트 의존성 주입 |
| src/graph/menu_catalog.py | core/graph.py의 최장 별칭 매칭을 이름 전용 사전으로 통합. 실제 CSV 이름 사용, 로마자 공백 차이 허용·패턴 캐시 |
| src/graph/node/supervisor_node.py | 기존 다국어 규칙 분류의 원칙을 4경로로 정리. 입력 초기화, 명시적 유형 우선, 후속 질문 대상 처리 |
| src/graph/node/rag_node.py | 기존 Pipeline 어댑터. 정확한 메뉴·비교 근거 확인 및 진단 저장 |
| src/graph/node/answer_node.py | 근거 답변, 출처 범위 검사, 다국어 안전 안내, 모델 예외 처리 |
| src/graph/node/order_node.py | 기존 주문 템플릿 어댑터 및 단일 메뉴 수량 해석 |
| src/graph/node/vision_node.py | OCR 공급자 호출 및 선택적 RAG 연결 |
| src/graph/node/fallback_node.py, common.py | 원인별 다국어 상태·안내, 처리 시간·안전한 예외 정보 |
| src/prompts/answer.py | 기존 langgraph.py SYSTEM 및 core/prompts.py 정책 통합 |
| src/ordering/{common,schemas,templates}.py | backend common/order schema·order_service의 내용 재사용, import만 수정 |
| src/vision/{adapter,schemas}.py | 기존 bytes→OCRResult async 계약용 검증·호출 어댑터. 기존 OCR schema 재사용, import만 수정 |
| src/config/settings.py, src/main.py | 언어·재검색 설정, 독립 CLI |
| data/preprocessed/*.csv | 기존 3개 CSV를 바이트 그대로 복사 |
| examples/mock_services.py, tests/*.py | 명시적인 Mock 시나리오, 원본 RAG 단계 및 실제 로컬 Chroma/Kiwi/BM25 검증, opt-in live |
| README.md, src/graph/README.md, rag/README.md, docs/* | 분석·계약·Mermaid·테스트 보고 |
| requirements.txt, requirements-lock.txt, pytest.ini, .env.example, .gitignore | 실행 환경, 민감 정보 없는 설정 예시 |

`langgraph.py` 원본은 통합본 루트로 옮기지 않았습니다. 외부 패키지와의 충돌을 없애면서 원본은 그대로 남겼습니다. 기존 core의 누락 retriever/i18n을 추측해 구현하는 대신 제공된 RAG와 실제 backend 주문 코드를 사용했습니다.
