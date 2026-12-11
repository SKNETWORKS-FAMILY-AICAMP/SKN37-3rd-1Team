# TableMate AI — LangGraph 파트 아키텍처

## 1. 역할과 범위
외국인 관광객이 메뉴판을 보며 하는 질문(설명·재료/알레르기·맵기·주문 문장·먹는 법·비교)에 **근거 데이터가 있을 때만** 답한다.
범위 밖: 주변 식당 검색, 개인 맞춤 추천 (→ `out_of_scope` 로 안내).

## 2. 구성 (파일)
| 파일 | 역할 |
|---|---|
| `core/graph.py` | LangGraph 본체: 의도 분류 → 메뉴 추출 → 검색 → 근거 판정 → 생성 → 검증 → 마무리 |
| `core/prompts.py` | LLM 프롬프트(답변 규칙/예시, 이름 추출, 관련성 판정) |
| `core/verify.py` | 답변 검증: 근거에 없는 재료를 말하는 답변을 차단 |
| `core/check.py` | 알레르기·식이 제한, 맵기 판정(코드) |
| `core/retriever.py` | 이름 기반 검색 + 벡터 검색 병합 |
| `core/rag_adapter.py` | RAG 담당 Chroma DB 읽기 전용 어댑터 (점수 환산, 오류 시 빈 결과) |
| `core/llm.py` | `.env` 기반 LLM 생성/호출 (오류 메시지에 키 노출 안 함) |
| `core/i18n.py` | 5개 언어 문구, 주문 문장 템플릿 |
| `core/data.py` | 전처리 CSV 로더 (800선·AI Hub·레시피) |
| `core/ocr.py` | 메뉴판 OCR(OpenAI Vision) — 실제 이미지 검증 전 |

## 3. 워크플로우
`docs/workflow.md` (자동 생성 Mermaid) 참고. 추가 노드: `which_dish`(어느 메뉴인지 되묻기), `name`(5개 언어 이름 표기), `unsupported`(칼로리·가격·할랄 안내). 한 질문에 메뉴가 여럿이면 `compare` 노드로 메뉴별 검색. 요약:

```
START → classify ─┬ out_of_scope / empty → END
                  └ extract_dish ─┬ order → finalize
                                  ├ compare → generate | no_data
                                  ├ spice_list(메뉴 전체 맵기, LLM 미사용) → END
                                  └ retrieve → grade ─┬ generate → finalize → END
                                                      ├ rewrite → retrieve (1회)
                                                      └ no_data → END
```

## 4. 환각 방지 장치
1. **근거 점수 기준(THRESH=0.6)**: 미만이면 LLM 을 부르지 않고 "데이터에서 확인할 수 없음".
2. **의미 검색 관련성 판정**: 벡터로만 찾은 문서는 LLM 이 질문과 관련 있는지 확인(통과 시 기준 점수로 인정). LLM 이 없으면 더 엄격한 기준(0.8).
3. **이름 추출 검증**: LLM 이 뽑은 메뉴명이 질문에 실제로 나온 표현이어야 채택(`parse_extraction`).
4. **코드가 만드는 부분**: 알레르기 검사, 주문 문장, 맵기 안내, "비슷한 메뉴 기준" 표시 — LLM 에 맡기지 않는다. 정보 없음은 "안전"이 아니라 "확인 불가".
5. **답변 검증 노드**: 한글·영어·일본어·중국어 답변에서 재료 단어를 찾아, 근거 문서·질문에 없으면 폐기하고 원문 기반 답(`verify_fallback`)으로 대체.
6. **조건 검색("고기 안 들어간 국")**: 제외 재료를 코드가 파싱하고, 재료 목록으로 '없음'이 확인된 메뉴만 코드가 나열한다(재료 정보가 없는 메뉴는 제외, LLM 이 '없음'을 단정하지 않음).
7. **LLM 실패/미연결**: 근거 원문을 그대로 보여 주는 대체 답변.

## 5. 대화 기억
LangGraph `MemorySaver` 체크포인터. 같은 `thread_id` 로 호출하면 직전 메뉴(`last_dish`)를 기억해 "그거 재료 알려줘" 같은 후속 질문을 처리한다. 대화(thread)끼리는 섞이지 않고, 매 턴 나머지 상태는 초기화한다.

## 6. 검색 점수 보정 (실제 Chroma DB 측정)
RAG 담당 DB(`korean_food_menu`, 기본 L2): 정답 거리 0.65–1.13, 오답 1.11–1.78.
`score = 1 − (d − 0.45)/1.5` (환경변수 `RAG_DIST_FULL`, `RAG_DIST_SPAN`). 벡터만으로는 정답/오답이 완전히 분리되지 않아(정답 최저 0.43 < 오답 최고 0.56) **이름 일치 + LLM 판정** 하이브리드로 보완. 상세: `docs/검색평가.md`.

## 7. 라이브러리 버전 (`requirements.txt`, Python 3.12)
| 패키지 | 버전 |
|---|---|
| langchain | 1.5.2 |
| langchain-core | 1.8.0 |
| langchain-openai | 1.7.4 |
| langchain-chroma | 1.1.0 |
| chromadb | 1.5.9 |
| langgraph | 1.2.21 |
| openai | 3.59.0 |
| pandas | 2.3.3 |
| pillow | 12.3.0 |
| python-dotenv | 1.2.4 |
| streamlit | 1.63.0 |

## 8. 설정 (`.env`, 저장소에 올리지 않음)
`OPENAI_API_KEY`, `LLM_MODEL`, `EMBEDDING_MODEL`(기본 text-embedding-3-small), `CHROMA_DIR`, `CHROMA_COLLECTION`, `USE_VECTOR=0`(벡터 검색 끄기), `RAG_DIST_FULL/SPAN`.
키 없음/DB 없음/LLM 오류 시에도 화면이 죽지 않고 이름 기반 검색 + 원문 답변으로 동작한다.

## 9. RAG 담당 연결 방법
`graph.build_graph(llm, retriever_fn=...)` 에 `retrieve(query, lang, k, source) -> [{"text","score","source","metadata"}]` 형식의 함수를 넘기면 `retriever.py`/`rag_adapter.py` 없이 교체할 수 있다.
