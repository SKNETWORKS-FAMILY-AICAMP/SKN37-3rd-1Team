# Graph README (통합본)

질문 처리(의도 분류 · 메뉴 추출 · 근거 판정 · 답변 · 답변 검증 · 주문 문장 · 대화 기억)는 **LangGraph 코어 `src/langgraph_core/`** 가 맡고,
검색(재작성 → 하이브리드 검색 → 재정렬)은 팀 RAG `rag/` 가 맡습니다. 이미지(OCR)와 장바구니 주문은 기존 노드를 그대로 씁니다.

```text
START → route ─┬ vision(OCR) ─┬ core (vision_to_rag 요청일 때만)
               │              └ END / fallback
               ├ order  (장바구니 주문: 기존 backend 템플릿) → END / fallback
               ├ core   (질문 처리, 아래 코어 그래프) → END
               └ fallback (잘못된 입력) → END
```

코어 그래프의 상세 흐름은 [langgraph/workflow.md](../../docs/langgraph/workflow.md), 설계는 [langgraph/아키텍처_LangGraph.md](../../docs/langgraph/아키텍처_LangGraph.md).

## 파일
| 파일 | 역할 |
|---|---|
| `workflow.py` | 바깥 그래프(route/vision/order/core/fallback), `run_request`, `ask`, `build_graph`, `mermaid` |
| `adapters.py` | 변환 계층: 언어 코드, 알레르기·식이 문자열 → 코어 키, 대화 기록 → 직전 메뉴, **RAG 파이프라인 → 코어 검색 형식** |
| `services.py` | 주입 지점 `Services(pipeline, llm, vision, use_semantic)` |
| `interface.py` | 기존 UI/API JSON 정규화·응답(변경 없음) |
| `node/vision_node.py`, `node/order_node.py`, `node/fallback_node.py` | 기존 노드(변경 없음) |
| `../langgraph_core/` | LangGraph 코어(graph, prompts, llm, check, data, i18n, verify, retriever) |

## RAG 와의 연결 방식
- 메뉴 이름이 데이터와 **정확히 일치**하면 코어가 전처리 CSV(`data/preprocessed/`, RAG와 같은 파일)에서 직접 근거를 만든다 → RAG 호출 없음(빠름, LLM 1회).
- 이름이 없거나 모호한 질문(예: "생일에 먹는 미역국")만 `rag.pipeline.run_rag_pipeline`(재작성 + 하이브리드 검색 + 재정렬)을 호출한다.
  재정렬 점수 0~100 을 0~1 로 바꿔 쓰고, 이미 재정렬을 통과한 문서는 코어가 LLM 으로 다시 판정하지 않는다.
- RAG 호출이 실패해도(`StaleIndexError` 등) 응답이 죽지 않고 이름 검색으로 계속하며, 응답 `warnings` 에 `semantic_search_error: <예외 이름>` 을 남긴다.

## 입력·출력
입력 형식은 기존과 같다(`question`, `language`, `menu_name`, `history`, `menu_items`, `allergies`, `dietary_preferences`, `restrictions`, `cart`/`items`, `image`, `vision_to_rag` ...).
- `history` 에서 마지막으로 다룬 메뉴를 찾아 "그거 매워요?" 같은 후속 질문을 처리한다(서버에 대화 상태를 저장하지 않음).
- 질문에 메뉴 이름이 있으면 화면에서 고른 `menu_name` 보다 우선한다.
- `allergies` / `dietary_preferences` / `restrictions` 중 코어가 아는 항목(땅콩, 돼지고기, 채식 ...)은 코드가 재료 목록과 대조한다. 모르는 항목은 버리지 않고 `warnings` 로 알린다.

출력은 기존 `RESPONSE_FIELDS` 와 같고, `status` 는 `ok / no_context / need_menu / out_of_scope / empty_input / invalid_input / vision_*` 중 하나다.
코어의 `llm_fallback`(LLM 실패 시 원문 답변)과 `verify_fallback`(검증 실패 시 원문 답변)은 `ok` 로 반환하고 `trace` 에 `core:verify_fail(...)` 이 남는다.
`documents/sources` 는 `page_content / metadata` 및 `menu_name/source/source_type/matched/score` 형태이며, `queries/attempts/retries` 는 더 이상 채우지 않는다(재검색 루프 제거).

## 실행
```bash
python -m pytest -q                     # 59 passed, 1 skipped (live)
python -m src.main --mock --question "What is bibimbap?" --language en
python -m rag.vectorstore               # 실제 검색용 인덱스 적재(임베딩 API 호출)
python -m src.main --question "생일에 먹는 미역 들어간 국" --language ko
```
