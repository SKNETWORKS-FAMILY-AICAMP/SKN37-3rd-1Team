# 통합 내역 (LangGraph 교체)

팀장님의 `tablemate_ai` 통합본에서 **LangGraph(src/graph 의 6노드 워크플로우)를 우리 LangGraph 코어로 교체**했습니다.
원본은 수정하지 않았고, 이 폴더는 별도 사본입니다.

## 그대로 둔 것
`rag/`(검색 파이프라인), `models.py`, `data/preprocessed/`, `src/ordering/`, `src/vision/`, `src/config/`, `src/graph/interface.py`(입력 정규화), `node/vision_node.py`, `node/order_node.py`, `node/fallback_node.py`, `src/main.py` CLI, 공개 진입점 `run_request / ask / build_graph / mermaid / Services`.

## 교체·추가한 것
| 구분 | 내용 |
|---|---|
| 제거 | `supervisor_node`, `rag_node`, `answer_node`, `src/prompts/answer.py` (질문 처리를 코어가 대신함) |
| 추가 | `src/langgraph_core/`(코어 9개 파일), (전처리 CSV는 `data/preprocessed/` 하나로 통일), `src/graph/adapters.py` |
| 변경 | `src/graph/workflow.py`(route/vision/order/core/fallback), `services.py`(`answer` → `llm`), `examples/mock_services.py`, `tests/` |
| 이식 | 코어 단위 테스트 → `tests/langgraph_unit.py` (+ `test_langgraph_core.py`), 코어 문서 → `docs/langgraph/` |

## 같은 질문 36개를 실제 모델로 돌린 결과 (같은 인덱스·같은 키)
| 항목 | 기존 통합본 | 교체 후 |
|---|---|---|
| 평균 응답 시간 | 약 24초 | 약 6.5초 (이름 일치 질문은 2~3초) |
| "김치찌개와 된장찌개 차이", "떡볶이 매워요?", "비빔밥 어떻게 먹어요?" | no_context(근거 없음) | 정상 답변 |
| 여러 메뉴 주문 / "물 주세요" / "계산해주세요" | need_menu(거부) | 주문·요청 문장 생성 |
| "이 메뉴 설명해줘"(메뉴 불명) | 엉뚱한 메뉴 여러 개 설명 | 어떤 메뉴인지 되물음 |
| "맵지 않은 메뉴 알려줘" | 엉뚱한 메뉴 소개 | 스캔된 메뉴의 맵기 정보 정리 |
| 영어 이름 질문, 칼로리·가격 질문 | LLM 답변 / 근거 없음 | 데이터 그대로 / 미지원 안내 |
| 의미 질문("생일에 먹는 미역국") | 정상 | 정상(RAG 재정렬 결과 사용) |
| "고기 안 들어간 국", "계란 없는 메뉴" | no_context | **no_context (미해결)** — RAG 재정렬(70점 컷)을 통과하는 문서가 0~1개뿐이고, 그 문서가 코어 데이터와 이름이 맞지 않으면 재료 목록으로 검증할 수 없어 제외됨 |

한계: 질문 36개를 한 번씩 돌린 결과이며 점수가 아니라 관찰 기록입니다. 모델도 같지 않았습니다(기존 통합본 `gpt-5-nano`, 교체 후 `.env` 의 `LLM_MODEL`).

## 팀장님께 전달할 점검 사항 (RAG 쪽, 수정하지 않음)
1. **인덱스가 폴더 위치에 묶임**: `corpus_fingerprint` 가 데이터 파일의 *절대 경로*를 포함해서, 폴더를 옮기거나 다른 PC 로 가져가면 `StaleIndexError` 로 검색이 멈춥니다. 상대 경로 또는 파일 내용만으로 계산하는 것이 안전합니다. (이번에 폴더를 옮긴 뒤 의미 검색이 전부 실패했고, 코어가 이를 응답 `warnings` 로 알리도록 했습니다.)
2. 재정렬(rerank) 점수 70 컷 때문에 "조건 검색"(재료 제외) 후보가 거의 남지 않습니다.
3. AI Hub 데이터 중복 행(예: 갈비살 5건)과 영어 이름 `Galbi` 등 일반 명칭 충돌은 전처리 단계에서 정리가 필요합니다.
4. (해결) AI Hub 데이터는 `data/preprocessed/aihub_menu_korean_clean.csv` 하나로 통일했습니다. `rag/loader.py` 의 경로·필수 컬럼·문서 ID(행 번호)만 바꿨고 기존 `aihub_preprocessed.csv` 는 제거했습니다. 인덱스는 다시 적재해야 합니다. 이 파일에는 중복 행(예: 갈비살 5건)이 남아 있습니다.

## 아직 확인하지 못한 것
실제 OCR 공급자(없음), Streamlit/프런트 연결, FastAPI 라우터 연결, 장시간 동시 요청.

## 최신 반영 사항 (2026-12-10)

### 팀장님 새 버전(`tablemate_ai_diagnosed`)에서 가져온 것
| 항목 | 내용 |
|---|---|
| RAG 검색 수정 | `rag/retriever.py`, `rag/pipeline.py`: 메뉴 이름 범위를 Top-K 이전에 적용(비빔밥 소고기 근거 탈락 수정). 가중치·점수 기준·임베딩은 그대로 |
| 벡터 저장소 | `rag/vectorstore.py`: 본문·metadata 비교/upsert/삭제 동기화, manifest 검증 |
| AI Hub 중복 삭제 | `rag/loader.py`: `rag_text` 가 같은 행은 하나만 남김(정제본 2,230 → 1,564건). 전체 문서 3,520건 |
| 모델 기본값·테스트 | `models.py`, `tests/test_rag_pipeline.py`, `tests/test_index.py`(통합본 구조에 맞게 조정), `.env.example`, `docs/retrieval-diagnosis/` |

가져오지 않은 것: `supervisor_node`(LLM 의도 분류), `answer_node`, 이에 의존하는 `scripts/diagnose_retrieval.py`·`tests/test_live.py` 수정분. 질문 처리는 우리 코어가 하고, LLM 의도 분류는 코어의 **혼합 분류**(규칙이 확실하면 규칙, 모호하면 LLM)가 맡는다.

### 코어 변경
- 노드 16개 → 8개(`classify, extract_dish, reply, code, compare, search, generate, finalize`).
- 혼합 의도 분류, 맵기 질문 보정("spicy chicken" 은 맵기 목록이 아니라 검색), 레시피 요청 안내 문구.
- 자세한 흐름·이력: `docs/langgraph/`(흐름도 PNG 포함).

### 반드시 해야 할 일
데이터가 바뀌었으므로 받는 쪽은 `python -m rag.vectorstore` 로 인덱스를 다시 만들어야 한다(약 1,500건 임베딩, 소량 비용).
