# RAG 검색 엔진

기존 팀 `rag.zip`의 공개 함수와 파일명을 유지합니다. Graph는 `run_rag_pipeline`만 호출하며 Query Rewrite/Hybrid Search/RRF/Rerank/Filtering을 재구현하지 않습니다. 최종 사용자 답변은 `src/graph/node/answer_node.py`가 담당합니다.

```text
rewrite_query → retrieve_documents (Chroma + Kiwi/BM25 weighted RRF)
→ fuse_search_results → rerank_documents → filter_documents_by_score
→ RAGResult(documents, context, sources, status)
```

첫 검색의 Multi Query 기본값은 false입니다. Graph가 no_context일 때만 한 번 확장합니다. `previous_queries`와 `retry_query`는 재작성 호출 및 동일 질의 재검색을 막기 위한 추가 선택 인자입니다. 나머지 인자·RAGResult 기존 필드는 유지했습니다. 진단용 candidates/reranked_documents 필드를 추가했습니다.

실제 필터 파일명은 `filter_documents_by_score.py`입니다. Dense/Sparse 10개, 가중치 0.6/0.4, RRF c=60, 후보 10개, 최종 5개, rerank 최소 70점입니다. distance/RRF/rerank metadata는 별개로 유지합니다.

```bash
python -m rag.vectorstore
python -m rag.pipeline
```

Vector DB 구축에는 API 키가 필요합니다. 데이터 변경 후에는 같은 적재 명령으로 내용·삭제 ID를 동기화해야 합니다. 파일·모델·분할 fingerprint가 다르면 검색을 차단하며, 적재 완료 시 BM25 캐시를 무효화합니다. 임베딩 모델은 기존 text-embedding-3-small /1536을 유지합니다.

자세한 계약과 실행 흐름: [Graph README](../src/graph/README.md).

선택 메뉴가 있는 경우 `retrieve_documents(..., menu_name="비빔밥")`으로 정확한 metadata 범위 안에서 Dense/Sparse Top-K를 선택합니다. BM25 IDF·가중치·점수 기준은 유지합니다. 자세한 원인과 실제 로그는 [검색 진단](../docs/retrieval-diagnosis/README.md)에 있습니다.
