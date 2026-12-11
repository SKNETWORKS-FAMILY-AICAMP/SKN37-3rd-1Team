# SKN37-3rd-1Team

# TableMate AI
## Vision · RAG · LangGraph 기반 다국어 한국 음식 메뉴 안내 서비스

> **프로젝트 목적**  
> 외국인 관광객과 한국 음식에 익숙하지 않은 사용자가 메뉴판 이미지를 인식하고, 한국 음식의 메뉴명·설명·식재료·알레르기·조리 정보 등을 다국어로 이해하고 주문 문장을 준비할 수 있도록 지원하는 AI 서비스다.

> **최종 제출본:** `TableMate_AI_final.zip` (2026-12-11)  
> 팀 통합본(2026-12-11 수정, `docs/PATCH_2026-12-11.md`)에 LangGraph 최신 코어를 합친 버전이다. 이 README 의 테스트 결과는 모두 이 최종본에서 확인한 값이다.

---

## 목차

1. [프로젝트 개요](#1-프로젝트-개요)
2. [수집된 데이터 및 데이터 전처리 문서](#2-수집된-데이터-및-데이터-전처리-문서)
3. [시스템 아키텍처](#3-시스템-아키텍처)
4. [개발된 소프트웨어: RAG·LLM·벡터 데이터베이스](#4-개발된-소프트웨어-ragllm벡터-데이터베이스)
5. [설치 및 실행](#5-설치-및-실행)
6. [테스트 계획 및 결과](#6-테스트-계획-및-결과)
7. [안전성·보안 및 알려진 한계](#7-안전성보안-및-알려진-한계)
8. [제출 문서 및 산출물](#8-제출-문서-및-산출물)

---

## 1. 프로젝트 개요

TableMate AI는 다음 기능을 하나의 서비스로 통합한다.

- **Menu Vision:** 메뉴판 이미지에서 메뉴명과 가격을 인식하고 표준 음식 Catalog와 연결한다.
- **RAG 검색:** 음식 관련 데이터에서 질문과 관련된 근거 문서를 검색한다.
- **LLM 답변:** 검색된 근거를 바탕으로 음식 설명·재료·맵기·조리 관련 답변을 생성한다.
- **LangGraph:** 질문의 종류를 나누고, 메뉴 이름을 찾고, 규칙으로 답할 질문과 검색·LLM 이 필요한 질문을 갈라 처리한다.
- **다국어 UI:** 한국어, 영어, 일본어, 중국어 간체·번체, 베트남어, 태국어, 인도네시아어 등 8개 언어 UI를 지원한다.
- **주문 문장 생성:** 선택한 메뉴·수량·요청사항·알레르기를 바탕으로 직원에게 보여 줄 한국어 주문 문장을 만든다. 실제 주문 전송이나 결제는 수행하지 않는다.

### 주요 기능 흐름

```text
메뉴판 이미지 / 사용자 질문
          │
          ▼
     사용자 UI
          │
     ┌────┴─────┐
     ▼          ▼
 Menu Vision  ChatAdapter
     │          │
     ▼          ▼
 음식 Catalog  Request Normalization
     └────┬─────┘
          ▼
    LangGraph Workflow
          │
  ┌───────┼────────┐
  ▼       ▼        ▼
Vision   RAG Core  Order
          │
          ▼
  검색 및 근거 확인
          │
          ▼
      LLM 답변
          │
          ▼
    답변 및 출처 표시
```

---

## 2. 수집된 데이터 및 데이터 전처리 문서

### 2.1 데이터 출처 및 구성

프로젝트에서 사용하는 전처리 CSV 3종은 다음과 같다. 행 수와 열 수는 최종본의 `data/preprocessed/` 파일을 직접 읽어 확인한 값이다.

| 데이터셋 | 행 수 | 열 수 | 주요 정보 | 활용 |
|---|---:|---:|---|---|
| `menu800.csv` | 800 | 13 | 한국어·영어·일본어·중국어 간체·번체 음식명 및 설명, 분류 | 표준 음식명 및 다국어 음식 설명 |
| `aihub_menu_korean_clean.csv` | 2,230 | 17 | 음식명, 음식 유형, 식재료, 알레르기, 맵기, 출처 URL, `rag_text` | 메뉴판 관측 기반 음식·식재료 정보 |
| `COOKRCP01_preprocessed.csv` | 1,156 | 15 | 레시피명, 재료 상세, 조리 방법, 조리 단계, 영양 정보 | 조리·레시피·영양 정보 |
| **합계** | **4,186** | — | 세 데이터셋 통합 | Vision Catalog 및 RAG 지식 데이터 |

### 2.2 데이터별 주요 컬럼

#### A. `menu800.csv` — 한식진흥원 한식 메뉴 외국어 표기 800선

- `ko_name`, `en_name`, `ja_name`, `zh_s_name`, `zh_t_name`: 언어별 음식명
- `ko_desc`, `en_desc`, `ja_desc`, `zh_s_desc`, `zh_t_desc`: 언어별 음식 설명
- `category`: 음식 분류
- `roman`: 음식명 로마자 표기

한국 음식의 표준 명칭과 다국어 설명을 제공하여 메뉴명 정규화 및 외국어 안내에 활용한다.

#### B. `aihub_menu_korean_clean.csv` — AI Hub 관광 음식메뉴판 데이터

- 음식명: `food_name_ko`, `food_name_roman`, `food_name_en`, `food_name_ja`, `food_name_zh_cn`, `food_name_zh_tw`
- 분류: `food_type`, `food_subtype`
- 식재료: `ingredients_ko` 및 언어별 식재료 필드 (메뉴판 라벨 기준)
- 주의 정보: `allergens`, `spicy_level`
- 출처: `source_url`
- 검색용 텍스트: `rag_text`

전처리 CSV 에는 가격·매장 정보가 없다. 음식 지식(이름·재료·알레르기·맵기)만 남겼다.

#### C. `COOKRCP01_preprocessed.csv` — 식품의약품안전처 레시피 데이터

- `RCP_NM`: 레시피명
- `RCP_PARTS_DTLS`: 재료 상세
- `RCP_WAY2`: 조리 방법
- `cooking_steps`: 조리 단계
- `INFO_NA`, `INFO_PRO`, `INFO_FAT`, `INFO_CAR`, `INFO_ENG`: 영양 정보
- `RCP_PAT2`, `HASH_TAG`: 음식 분류 및 태그

### 2.3 전처리 및 정제 과정

1. 출처별 CSV를 UTF-8 인코딩으로 로드한다.
2. 음식명·외국어 표기·카테고리·재료·출처 등 주요 필드를 확인하고 표준화한다.
3. 결측값은 데이터의 의미에 맞게 정리하며, 검색 텍스트에 불필요한 결측 표기가 들어가지 않도록 처리한다.
4. RAG 문서에 출처 및 식별에 필요한 메타데이터를 연결한다.
5. AI Hub 데이터는 `rag_text` 기준으로 중복을 제거한다.
6. RAG Document를 Chunk로 분할하고 임베딩을 생성하여 벡터 데이터베이스에 저장한다.
7. Vision Catalog는 세 데이터셋의 음식명을 통합해 메뉴명 매칭에 활용한다.

### 2.4 최종 데이터 집계

최종본의 CSV 로더(`rag/loader.py`)와 색인 생성(`python -m rag.vectorstore`)을 실행해 확인한 값이다.

| 구분 | 건수 | 집계 기준 |
|---|---:|---|
| 원본 CSV 전체 | 4,186행 | 800 + 2,230 + 1,156 |
| AI Hub 중복 제거 후 | 1,564건 | `rag_text` 고유 문서 |
| RAG 전체 Document | **3,520건** | 메뉴 설명 800 + 메뉴판 기록 1,564 + 레시피 1,156 |
| 벡터 DB Chunk | **3,520개** | Chunk Size 1,200 / Overlap 100 (현재 데이터에서는 문서 하나가 Chunk 하나) |
| Vision Catalog | 3,193개 | 고유 음식명 기준 |

```text
원본 CSV 행 수      = 800 + 2,230 + 1,156 = 4,186
AI Hub 중복 제거 건수 = 2,230 - 1,564      = 666
RAG Document 수     = 800 + 1,564 + 1,156 = 3,520
```

> 초기 Jupyter Notebook 에서는 800개 메뉴를 5개 언어별로 따로 문서화해 총 7,386건(메뉴 4,000 + 레시피 1,156 + AI Hub 2,230)으로 집계했다. 최종본은 메뉴 한 개를 문서 한 개로 묶고 AI Hub 중복을 제거하므로 **3,520건**이 최종 기준이다.

### 2.5 데이터 품질 확인

최종본의 CSV 를 직접 읽어 확인한 값이다. 답변 방식에 영향을 주는 항목은 오른쪽에 적었다.

| 데이터 | 확인 항목 | 결과 | 답변에 주는 영향 |
|---|---|---|---|
| `menu800.csv` | 결측값 / 메뉴 이름 중복 | 결측 0, 이름 800개 모두 고유, 분류 25종 | 5개 언어 이름·설명을 빠짐없이 쓸 수 있다 |
| `aihub_menu_korean_clean.csv` | `rag_text` 중복 | 고유 1,564개 (666행 중복) | 중복을 지워 같은 문서가 검색 결과를 차지하지 않게 했다 |
| | 한국어 음식명 | 고유 1,505개 | 같은 음식의 서로 다른 메뉴판 기록이 여러 행으로 있다 |
| | 식재료 (`ingredients_ko`) | 2,070행 기록, 160행 없음 | 재료 기록이 없는 음식은 알레르기를 '판단 불가'(`unknown`)로 안내한다 |
| | 알레르기 (`allergens`) | 1,481행(66%)만 기록 | 알레르기 표기가 없다고 '없다'고 하지 않는다 (7.1) |
| | 맵기 단계 (`spicy_level`) | 34행(1.5%)만 기록 | 맵기는 대부분 설명·재료 속 낱말(고추장·얼큰 등)로 판단하고, 그 낱말을 근거로 보여 준다 |
| `COOKRCP01_preprocessed.csv` | 레시피 이름 / 결측 | 1,156행 중 고유 이름 1,149개, 조리 단계 결측 1행, 해시태그 결측 799행 | 조리 방법 질문에 쓰며, 레시피는 '일반 레시피 기준'이라 식당마다 다를 수 있다고 안내한다 |

---

## 3. 시스템 아키텍처

### 3.1 전체 구조

시스템은 사용자 인터페이스, 입력 처리, 오케스트레이션, 검색·생성, 데이터 저장 계층으로 구성된다.

```text
[사용자 / 8개 언어 Web UI]
             │
             ▼
 [Streamlit app.py + web/index.html]
             │
       ┌─────┴─────────────┐
       ▼                   ▼
 [Menu Vision]        [ChatAdapter]
 image / reader /          │
 matcher / Catalog         ▼
       │            [Request Normalization]
       └─────────────┬─────┘
                     ▼
           [LangGraph Workflow]
          route / vision / core /
              order / fallback
                     │
            ┌────────┼────────┐
            ▼        ▼        ▼
          Vision   RAG Core  Order
                     │
              classify / extract_dish
                     │
              menu-scoped retrieval
                     │
             Query Rewrite / optional
                 Multi-Query
                     │
             ┌───────┴────────┐
             ▼                ▼
        Dense Search     Sparse Search
         ChromaDB          Kiwi + BM25
             └───────┬────────┘
                     ▼
                Weighted RRF
                     │
              Reranking / Filter
                     │
              Evidence Check
                     │
               LLM Answer
                     │
              Safety / Language
                     │
                     ▼
              UI response + sources
```

### 3.2 주요 모듈

| 컴포넌트 | 주요 경로 | 역할 |
|---|---|---|
| 사용자 앱 | `app.py`, `web/` | Streamlit 앱 및 다국어 웹 UI |
| Vision | `menuvision/` | 이미지 전처리, Reader, Catalog, Matcher, Pipeline |
| RAG | `rag/` | 데이터 로딩, Chunking, VectorStore, 검색, RRF, Reranking |
| Graph 통합 | `src/graph/` | 상태, Workflow, 인터페이스, 서비스, 노드 |
| LangGraph Core | `src/langgraph_core/` | 질문 분류, 메뉴 추출, 조건 검색, 오타 처리, 프롬프트, 답변 검증, 다국어 문구 |
| 통합 어댑터 | `src/integration/` | ChatAdapter, Vision 연결, 언어 처리, 알레르기 판단 |
| 설정 | `src/config/`, `config/menu_aliases.yaml`, `.env` | 경로, 언어, 모델, 메뉴 표기 사전 |

### 3.3 LangGraph 워크플로우 (바깥 그래프)

통합 Graph는 요청을 다음 노드로 분기한다.

| 노드 | 책임 |
|---|---|
| `route` | 입력과 요청 유형을 분석하여 처리 경로 결정 |
| `vision` | 메뉴판 인식 어댑터를 통해 MenuVision 호출 |
| `core` | 질문 분류, 메뉴 추출, RAG 검색, 답변 생성·검증 (3.4) |
| `order` | 장바구니 항목과 수량·요청사항을 주문 문장으로 구성 |
| `fallback` | 메뉴 불명확, 근거 부족, 처리 오류에 대한 안내 |

### 3.4 LangGraph Core (질문 처리 그래프)

`src/langgraph_core/graph.py` 의 코어는 노드 8개로 이루어진다. 흐름도는 `docs/langgraph/workflow.md` 에 있다.

```text
classify ──┬─> reply ───────────────────────────────> 끝   (범위 밖·지원 안 함·빈 질문)
           └─> extract_dish ─┬─> code ─────┬───────> 끝   (이름·주문·맵기 목록·조건 검색)
                             │             └─> finalize
                             ├─> compare ──┬─────────────────────────> 끝   (메뉴가 하나뿐이거나 한쪽 자료 없음)
                             │             ├─> generate ─> finalize ─> 끝
                             │             └─> reply
                             ├─> search ───┬─> generate ─> finalize ─> 끝
                             │             └─> reply       (근거 없음)
                             └─> reply                     (메뉴를 특정할 수 없음)
```

| 노드 | 하는 일 |
|---|---|
| `classify` | 질문 종류를 나눈다: 설명·재료·맵기·조리법·비교·주문·이름·조건 검색·지원 안 함·범위 밖. 규칙으로 먼저 나누고, 규칙이 '설명'으로만 본 애매한 질문만 LLM 이 다시 분류한다. LLM 답은 허용된 값만 받고, 실패하면 규칙 결과를 쓴다 |
| `extract_dish` | 질문 속 메뉴 이름을 찾는다. 5개 언어 별칭 사전, 표기 사전(찌게→찌개), 오타 처리를 거친다. 질문에 이름이 없으면 화면에서 고른 메뉴를 쓰고, "그거" 같은 지시어가 있으면 직전 대화의 메뉴를 쓴다. 메뉴를 특정할 수 없으면 되묻는다 |
| `code` | LLM 없이 규칙으로 답한다: 메뉴 이름 번역, 주문 문장, 맵기 목록, 조건 검색 |
| `compare` | 두 메뉴를 각각 검색해 둘 다 근거가 있을 때만 비교 답변으로 보낸다. 메뉴가 하나뿐이거나 한쪽 자료가 없으면 바로 안내하고 끝낸다 |
| `search` | 근거 문서를 검색하고(RAG 파이프라인), 점수 0.6 미만은 버린다. 근거가 없으면 LLM 으로 질문에서 메뉴 이름을 다시 뽑아 한 번 더 찾는다 |
| `generate` | 근거 문서만 사용하도록 한 프롬프트로 LLM 답변을 만들고, 답변이 근거에 없는 재료를 말하면 걸러 낸다 (`verify.py`) |
| `finalize` | 답변 끝에 맵기 근거, 알레르기·식이 제한 판정 줄, 확인 안내 문구를 붙인다 |
| `reply` | 정해 둔 안내 문구로 답한다 (근거 없음, 메뉴를 특정할 수 없음, 지원하지 않는 질문 등) |

**주요 기능**

- **조건 검색:** "닭 들어간 안 매운 국물 요리", "고기 빼고", "有不辣的汤吗？"처럼 재료·음식 종류·맵기·부정 표현을 조합해 800선에서 요리를 찾는다. 부정 표현은 한국어·영어·일본어·중국어의 어순에 맞춰 판단한다.
- **주재료 우선:** 재료로 찾을 때 그 재료가 주재료인 요리를 부재료로만 들어간 요리보다 앞에 보여 준다.
- **오타 처리:** 표기 사전으로 고칠 수 있는 오타는 바로 고친다. 소리가 같은 오타(예: ㅐ/ㅔ 혼동)는 고친 뒤 "알아들었어요"라고 알린다. 애매한 오타는 "혹시 ○○인가요?"라고 되묻고, 다음 질문의 "네/아니요"로 이어 간다.
- **연속 질문:** 대화 기록을 받아 "그거 매워요?" 같은 질문을 직전에 말한 메뉴로 이어 답한다.
- **알레르기:** 질문에 나온 알레르기와 사용자가 설정한 알레르기를 함께 판정하고(7.1), 데이터에 없다고 '안전하다'고 말하지 않는다.

### 3.5 Vision 처리 흐름

```text
메뉴판 이미지 입력
  → 이미지 방향 보정 및 전처리
  → Reader를 통한 메뉴명·가격 추출
  → Catalog 및 별칭 매칭
  → 매칭 상태와 후보 반환
  → 사용자 확인
  → 확정된 메뉴를 RAG 검색 범위로 전달
```

메뉴 매칭 상태는 `matched`, `check`, `unknown`으로 구분한다. `check` 또는 `unknown` 상태는 사용자가 확인하기 전까지 확정 메뉴로 RAG에 전달하지 않는다.

### 3.6 RAG 질문응답 처리 흐름

1. 질문, 선택 메뉴, 언어 및 사용자 프로필을 정규화한다.
2. 질문 의도를 분류하고 질문 속 메뉴명을 추출한다.
3. 선택 메뉴가 있으면 해당 메뉴의 메타데이터 범위로 검색을 제한한다.
4. Query Rewrite 및 필요 시 Multi-Query로 검색 질의를 보완한다.
5. ChromaDB Dense Search와 Kiwi/BM25 Sparse Search를 수행한다.
6. Weighted RRF로 결과를 통합하고 중복 제거·Reranking·점수 필터링을 수행한다.
7. 근거 문서를 확인한 후 LLM 답변을 생성하고 Verify/Finalize 단계를 거친다.
8. 최종 답변과 출처를 UI에 전달한다. 출처는 말풍선 아래 접는 '출처' 칸에 요리 이름과 자료 이름으로 보여 주고, 파일 이름·조각 번호는 응답 데이터에만 남긴다.

### 3.7 주문 및 다국어 처리

주문 기능은 사용자가 UI에서 선택한 메뉴 ID, 수량, 요청사항을 주문 문장으로 구성한다. 메뉴판 원문을 기준으로 하며 유사 후보의 이름으로 임의 대체하지 않는다. 주문 문장은 LLM 이 아니라 템플릿으로 만들어 같은 입력에 항상 같은 문장이 나온다. 실제 주문 전송과 결제는 포함하지 않는다.

UI는 8개 언어를 지원한다. LangGraph 코어는 한국어·영어·일본어·중국어 간체·번체 5개 언어로 직접 답한다. 베트남어·태국어·인도네시아어 질문은 영어로 변환해 코어에서 근거를 확인한 뒤 요청 언어로 번역하며, 번역 품질은 별도 검증 대상이다.

---

## 4. 개발된 소프트웨어: RAG·LLM·벡터 데이터베이스

### 4.1 핵심 기술

| 구분 | 기술 | 역할 |
|---|---|---|
| LLM 연동 | LangChain, `langchain-openai` | 모델·프롬프트·검색 컴포넌트 연결 |
| LLM | OpenAI Chat Model | 근거 기반 자연어 답변 생성 |
| Embedding | `text-embedding-3-small` | 문서 및 질문 임베딩, 1,536차원 |
| Vector DB | ChromaDB | 임베딩 저장 및 Dense 검색 |
| Sparse Search | Kiwi, `rank-bm25` | 형태소·키워드 기반 검색 |
| Workflow | LangGraph | 요청 분기 및 노드 실행 |
| Data | Pandas | CSV 로딩 및 전처리 |
| Validation | Pydantic | 입력·출력 데이터 구조 검증 |
| Test | Pytest | 단위·통합 테스트 |

### 4.2 RAG 검색 구성

| 검색 단계 | 구현 | 설명 |
|---|---|---|
| Dense Retrieval | ChromaDB + OpenAI Embedding | 질문과 문서의 의미적 유사도 기반 검색 |
| Sparse Retrieval | Kiwi + BM25 | 형태소 및 키워드 기반 검색 |
| Fusion | Weighted RRF | Dense와 BM25 검색 순위를 가중 결합 |
| Reranking | 관련성 점수 0~100 | 검색 후보를 재평가하고 기준 점수로 필터링 |
| Context | 문서·출처 메타데이터 | LLM 답변 생성에 사용된 근거와 출처 보존 |

기본 설정 (`rag/retriever.py`, `rag/pipeline.py`, `rag/multi_query.py`, `rag/filter_documents_by_score.py`, `rag/splitter.py`):

- Dense : BM25 가중치 = 0.6 : 0.4
- RRF 상수 C = 60
- Dense 및 Sparse 검색 후보 = 각각 Top-10
- RRF 통합 후보 = 10개
- 최종 답변 문서 = 5개
- Reranking 최소 점수 = 70
- Chunk Size = 1,200 / Chunk Overlap = 100
- Multi-Query = 기본 비활성화, 필요한 경우 선택 적용

정확한 메뉴명이 확정된 경우 Dense 및 BM25 Top-K 검색 이전에 메뉴 범위 필터를 적용한다.

### 4.3 주요 구현 파일

| 파일 | 역할 |
|---|---|
| `models.py` | OpenAI LLM 및 Embedding 모델 초기화 |
| `rag/loader.py` | CSV 로딩, 필수 컬럼 검사, Document 생성 및 중복 제거 |
| `rag/splitter.py` | Document를 검색용 Chunk로 분할 |
| `rag/vectorstore.py` | ChromaDB 생성·저장·갱신 및 인덱스 검증 |
| `rag/retriever.py` | Dense/BM25 하이브리드 검색 및 RRF 결합 |
| `rag/query_rewrite.py` | 검색 질의 재작성 |
| `rag/multi_query.py` | 선택적 다중 질의 생성 |
| `rag/rerank.py` | 검색 결과 재정렬 |
| `rag/pipeline.py` | 검색, Context 및 출처 구성 |
| `src/langgraph_core/graph.py` | 코어 그래프: 질문 분류, 메뉴 추출, 오타 처리, 근거 평가, 답변 생성 |
| `src/langgraph_core/explore.py` | 조건 검색: 재료·종류·맵기·부정 표현 해석, 주재료 우선 정렬 |
| `src/langgraph_core/verify.py` | 답변 검증: 근거에 없는 재료를 말했는지 확인 |
| `src/langgraph_core/i18n.py` | 5개 언어 안내 문구와 주문 문장 템플릿 |
| `src/langgraph_core/llm.py` | LLM 초기화 및 호출 |
| `src/graph/workflow.py` | 바깥 그래프(route·vision·core·order·fallback) |
| `src/integration/chat.py` | 화면 요청을 그래프 요청으로 바꾸고 답변과 출처를 돌려줌 |
| `src/integration/safety.py` | 알레르기 판정과 근거 |

### 4.4 벡터 데이터베이스 및 LLM 연동

- 전처리 CSV를 Document로 로드한다.
- Document를 Chunk 단위로 분할한다.
- OpenAI Embedding 모델로 1,536차원 임베딩을 생성한다.
- 임베딩과 메타데이터를 로컬 Persistent ChromaDB에 저장한다.
- 사용자 질문을 임베딩하고 Dense 검색과 BM25 검색을 수행한다.
- 통합·재정렬된 근거 문서를 LLM에 전달한다.
- 생성된 답변과 사용된 출처 정보를 UI에 전달한다.

벡터 저장소는 제출 ZIP에 포함되지 않으며 실행하는 컴퓨터에서 생성한다(5.4).

### 4.5 예외 처리

- API Key가 설정되지 않은 경우 설정 오류를 표시하거나 LLM 미연결 경로(자료 원문을 그대로 보여 줌)로 처리한다.
- CSV 파일 누락 및 필수 컬럼 누락을 확인한다.
- 빈 문서 또는 유효하지 않은 데이터가 검색 인덱스에 들어가지 않도록 검사한다.
- 인덱스 Manifest 및 데이터 지문을 이용해 오래된 인덱스 여부를 확인한다. 인덱스가 없거나 오래되면 RAG 검색(의미·키워드)을 건너뛰고 메뉴 이름으로 CSV 에서 직접 찾은 자료로만 답하며(`retrieval_mode: direct_csv`), 서버 기록에 `chat warnings: semantic_search_error` 를 남긴다.
- 검색 결과가 부족하거나 근거가 확인되지 않으면 `no_context` 또는 fallback 경로를 사용하고, 그 답에는 출처를 붙이지 않는다.
- LLM 분류 결과가 허용된 값이 아니면 버리고 규칙 결과를 쓴다.

### 4.6 API Key 및 보안

실제 API Key는 소스 코드에 직접 작성하지 않고 `.env` 환경변수로 관리한다. 제출 ZIP에는 `.env` 가 들어 있지 않고 `.env.example` 만 있다.

`.env.example`을 복사해 `.env`를 만들고, 실제 키를 입력한다.

```dotenv
OPENAI_API_KEY=발급받은_API_KEY
LLM_MODEL=사용 가능한 모델명
VISION_MODEL=이미지 입력을 지원하는 모델명
```

---

## 5. 설치 및 실행

### 5.1 개발 환경

- Python 3.10 이상
- 확인한 환경: Windows 11 + Python 3.12 (최종본 테스트·실행), Linux + Python 3.11·3.13 (팀 통합본 테스트, `docs/PATCH_2026-12-11.md`)

### 5.2 Windows 설치

`TableMate_AI_final.zip` 을 압축 해제하고 프로젝트 루트에서 실행한다.

> **주의: 프로젝트 폴더 경로에 한글이 있으면 안 된다.** (예: `바탕 화면\프로젝트\...`)  
> ChromaDB 가 한글이 들어간 경로에는 벡터 색인 파일을 만들지 못한다. 색인 생성은 "완료"로 끝나지만 검색할 때 `Error loading hnsw index` 가 난다. `C:\TableMate_AI_final` 처럼 영문 경로에 압축을 푼다.

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements-lock.txt
```

`requirements-lock.txt` 설치가 실패하면(예: Python 3.11) 다음을 사용한다.

```powershell
python -m pip install -r requirements.txt
```

### 5.3 환경변수 설정

```powershell
copy .env.example .env
```

`.env` 파일에 `OPENAI_API_KEY` 및 사용할 모델 설정을 입력한다.

### 5.4 벡터 인덱스 구축

색인은 만든 컴퓨터의 폴더 경로에 묶여 있으므로 **컴퓨터마다, 폴더를 옮길 때마다 다시 만든다.**

```powershell
python -m rag.vectorstore
```

정상이면 마지막에 `Indexed 3520 chunks` 가 출력된다. 임베딩 생성에는 OpenAI API 사용량 비용이 발생한다.

### 5.5 애플리케이션 실행

```powershell
streamlit run app.py
```

브라우저에서 `http://localhost:8501` 이 열린다. 대화·장바구니·설정은 브라우저에 저장되므로 앱을 다시 켜도 남아 있다. 대화는 'AI에게 묻기' 화면의 "대화 지우기" 단추로 지울 수 있다.

개발자용 Vision 확인 화면:

```powershell
streamlit run app_vision.py
```

### 5.6 테스트 실행

```powershell
python -m pytest -q             # 전체 테스트
python tests/langgraph_unit.py  # LangGraph 코어 단위 테스트 (결과: docs/langgraph/테스트결과_LangGraph.md)
```

---

## 6. 테스트 계획 및 결과

### 6.1 테스트 목적 및 범위

테스트는 기능 정확성, 데이터 무결성, 예외 처리 및 모듈 간 연결을 확인하는 것을 목적으로 한다. 특히 알레르기 정보가 누락된 경우 이를 안전하다고 단정하지 않는지 확인한다.

```text
데이터 검증
   → 단위 기능 검증
   → Vision·RAG 연결 검증
   → UI 통합 검증
   → 오류 수정
   → 동일 입력 재시험
```

판정 기준:

- **PASS:** 최종본에서 직접 실행해 확인한 결과
- **기록:** 팀원 문서(`docs/PATCH_2026-12-11.md`, Vision README 등)에 기록된 결과
- **미검증:** 실행하지 못한 항목

### 6.2 자동 테스트 (2026-12-11, 최종본, Windows 11 + Python 3.12)

| 테스트 | 결과 |
|---|---|
| `python -m pytest -q` | **632 passed**, 2 skipped, 2 failed (아래) |
| `python tests/langgraph_unit.py` | **119 / 119 PASS** |

알레르기 질문에 '안전합니다'라고 답하지 않는 것은 `tests/test_integration.py` 에서 확인한다.

실패한 2개는 기능 오류가 아니다.

| 테스트 | 원인 |
|---|---|
| `test_config.py::test_installed_versions_match_requirements` | 테스트한 PC 에 설치된 langgraph 버전(1.2.21)이 requirements 의 고정 버전(1.2.25)과 다름 |
| `test_web.py::test_style_is_one_file_and_the_art_is_inside_the_page` | 통합본 ZIP 에 정리되었어야 할 `web/src/original.css`, `web/src/extra.css` 가 남아 있음 (두 파일을 지우면 통과) |

### 6.3 데이터 무결성

| ID | 테스트 항목 | 결과 | 판정 |
|---|---|---|---|
| D01 | CSV 3종 로딩 | 800 / 2,230 / 1,156 행 | PASS |
| D02 | AI Hub 중복 제거 | 2,230 → 1,564 | PASS |
| D03 | RAG Document 수 | 3,520 (800 + 1,564 + 1,156) | PASS |
| D04 | 벡터 색인 생성 | 3,520 Chunk, 색인 파일 생성 확인 | PASS |
| D05 | 색인 검증 | 데이터 지문이 다르면 오래된 색인으로 판단해 사용하지 않음 | 코드 확인 |

### 6.4 실제 API 종단 간 테스트 (앱과 같은 경로: ChatAdapter → LangGraph → RAG → LLM)

색인을 만든 뒤 실제 OpenAI API 로 질문했다. R06 을 뺀 모든 질문의 검색 방식은 `hybrid_reranked`(의미 + 키워드 + 재정렬)였고, R06 은 조건 검색이라 RAG 없이 규칙으로 답했다(`direct_csv`). 검색 오류 경고는 없었다.

| ID | 언어 | 질문 | 답변 요약 | 판정 |
|---|---|---|---|---|
| R01 | 한국어 | 김치찌개에 돼지고기 들어가요? | 레시피에는 넣을 수 있다고 하나 메뉴판 라벨에는 채소·김치만 있음 → 확인할 수 없으니 직원에게 확인 | PASS |
| R02 | 영어 | Is bibimbap spicy? | 고추장이 들어가 매울 수 있음, 매운 정도는 식당마다 다름 + 맵기 근거 단어 표시 | PASS |
| R03 | 일본어 | サムゲタンはどんな料理ですか | 삼계탕 설명 (인삼·대추·밤·찹쌀·마늘), 알레르기 표시 재료(닭고기) 안내 | PASS |
| R04 | 중국어 간체 | 石锅拌饭辣吗？ | 고추장 때문에 매울 수 있음, 매운 정도는 확인 불가 | PASS |
| R05 | 중국어 간체 | 参鸡汤里有什么？ | 인삼·대추·밤·찹쌀·마늘 | PASS |
| R06 | 중국어 간체 | 有不辣的汤吗？ | 안 매운 국물 요리 목록 (된장찌개·뚝배기불고기·삼계탕·황태해장국 …) | PASS |
| R07 | 중국어 번체 | 海鮮煎餅有蝦嗎？ | 해물파전 설명에 새우가 있음, 식당마다 다를 수 있음 | PASS |

### 6.5 LangGraph 기능 테스트 (`tests/langgraph_unit.py`, 실제 API 없이 가짜 LLM 사용)

| 영역 | 확인 내용 | 판정 |
|---|---|---|
| 질문 분류 | 설명·재료·맵기·조리법·비교·주문·이름·범위 밖·지원 안 함 | PASS |
| 메뉴 추출 | 한국어·영어·로마자 메뉴 이름(`doenjang jjigae`), 질문 속 메뉴가 선택한 메뉴보다 우선, 재료 이름과 메뉴 이름 구분 | PASS |
| 조건 검색 | 재료·종류·맵기 조합, 부정 표현 4개 언어("돼지고기 빼고 고기", `don't contain`, `入っていない`, `不加`), 주재료 우선 | PASS |
| 오타 처리 | 김치찌게·김치찌계·떡뽀끼 자동 수정, 애매하면 되묻기(감자탐), "네/아니요" 이어 받기, 실제 낱말(물고기)은 고치지 않음 | PASS |
| 정보 부족 | 데이터에 없는 메뉴·근거 없는 질문 → "확인할 수 없습니다", 출처 없음 | PASS |
| 알레르기 | 알레르기 경고, 재료 정보가 없으면 '없음'으로 보지 않음 | PASS |
| 연속 질문 | 같은 대화의 "그거 재료 알려줘"를 직전 메뉴로 이어 받고, 다른 대화와는 섞이지 않음 | PASS |
| 답변 검증 | 근거에 없는 재료를 말한 답 걸러 내기 (한국어·영어·일본어), 지어낸 메뉴 차단 | PASS |
| 혼합 분류 | 규칙이 놓친 표현만 LLM 분류, 허용되지 않은 LLM 출력 무시, LLM 오류 시 규칙 결과 | PASS |
| 주문 | 여러 메뉴 수량, 영어 주문(`I would like two servings`), 요청만 있는 주문, '추천해 주세요'는 주문 아님 | PASS |

### 6.6 Vision 및 UI

| ID | 테스트 항목 | 결과 |
|---|---|---|
| V01 | CSV 3종 로딩 및 고유 음식명 Catalog | 3,193개 / PASS |
| V02 | 실제 메뉴판 이름 잇기 (`된장찌개(추가)` → 된장찌개 등) | 기록 PASS (`docs/PATCH_2026-12-11.md` #8) |
| V03 | EasyOCR 합성 메뉴판 샘플 3장 | 기록 PASS (샘플) |
| V04 | 실제 식당 사진 인식 (LLM Reader) | 미검증 |
| U01 | 8개 언어 × 화면 22개 (`tools/check_web.py`) | 기록 PASS |
| U02 | 주문 문장: 알레르기·수량 변경, 새로고침 후에도 서버 문장 유지 | 기록 PASS (PATCH #3) |
| U03 | 실제 RAG 연동 | PASS (6.4) |
| U04 | 모바일·카메라·배포 환경 | 미검증 |

### 6.7 발견한 문제와 수정 이력 (최종본)

| 발견한 문제 | 원인 | 조치 | 상태 |
|---|---|---|---|
| "칼국수 있어요?"에 엉뚱한 면 요리 목록이 나옴 | 칼국수가 재료 이름 목록에도 있어 메뉴 후보에서 빠짐 | 800선 메뉴 이름은 재료 이름과 겹쳐도 메뉴로 찾고, 칼국수 계열(바지락칼국수 등)도 찾도록 수정 | 수정 |
| 메뉴 이름 오타("김치찌게", "떡뽀끼")를 못 알아들음 | 정확한 이름만 찾음 | 표기 사전 + 소리 비교 오타 처리, 애매하면 되묻기 | 수정 |
| 오타 처리가 맞는 낱말을 바꿈 (물고기→불고기) | 비슷한 글자만 비교 | 실제 낱말 목록·합성어 규칙 추가, 소리가 다르면 자동으로 고치지 않고 되묻기 | 수정 |
| 알레르기 판정이 두 번, 서로 다르게 나옴 | 판정하는 곳이 두 군데 | 판정 기준을 하나로 통일 | 수정 |
| 말풍선에 파일 이름·조각 번호·오류 이름이 보임 | 답 글 뒤에 근거를 이어 붙임 | 출처를 따로 보내 접는 '출처' 칸에 표시 (PATCH #10) | 수정 |
| "가리비"처럼 낱말로 찾으면 "확인할 수 없습니다" | 요리 이름이 있어야 근거로 삼음 | 화면이 전체 자료에서 먼저 찾아 카드로 보여 줌 (PATCH #1) | 수정 |
| 색인 생성은 끝났는데 의미 검색이 안 됨 | 한글이 들어간 폴더 경로에서 ChromaDB 가 색인 파일을 만들지 못함 | 영문 경로에서 다시 생성, 설치 안내에 주의 추가 (5.2) | 해결 (사용 조건) |

그 밖의 화면·Vision 수정은 `docs/PATCH_2026-12-11.md` 에 정리되어 있다.

### 6.8 이전 기록

초기 RAG Notebook 에서 `What is Bibimbap?` 질문에 한식진흥원 비빔밥 영문·국문 설명 2건을 근거로 영어 답변과 출처를 출력한 기록이 있다. 이는 최종본 이전의 Notebook 실행 기록이며, 최종본 결과는 6.2~6.5 를 기준으로 한다.

---

## 7. 안전성·보안 및 알려진 한계

### 7.1 알레르기 정보 처리

알레르기 상태는 근거 수준에 따라 구분한다 (`src/integration/safety.py`).

| 상태 | 의미 | 처리 원칙 |
|---|---|---|
| `present` | 근거 문서에 관련 재료가 있음 | 관련 재료가 기록되었음을 안내 |
| `not_in_records` | 재료 기록은 있는데 해당 재료가 보이지 않음 | 기록에 없다고만 말하고, 안전하다고 하지 않음 |
| `unknown` | 재료 기록 자체가 없음 | 판단할 수 없다고 안내하고 식당 확인을 권함 |
| `explicit_absent` | 출처가 해당 재료가 없다고 명시 | 명시적 부재 근거가 있을 때만 사용 |

현재 CSV는 특정 재료가 없다는 사실을 보장하는 필드를 제공하지 않는다. 따라서 알레르기 라벨이 비어 있다는 이유만으로 `explicit_absent`로 처리하지 않는다. 재료 질문의 답변에는 "재료와 조리 방법은 식당마다 다를 수 있으니 주문 전에 직원에게 확인하라"는 안내를 붙이며, 실제 식당의 조리 환경과 교차접촉 안전을 보장하지 않는다.

### 7.2 알려진 한계

**실행 환경**
- 프로젝트 경로에 한글이 있으면 벡터 색인이 만들어지지 않는다 (5.2).
- 벡터 색인은 만든 컴퓨터의 경로에 묶여 있어 컴퓨터·폴더마다 다시 만들어야 한다 (5.4).
- 색인이 없거나 오래되면 화면에는 표시 없이 메뉴 이름으로 직접 찾은 자료로만 답한다 (의미 검색·키워드 검색 없음). 시연 전에 서버 기록에 `semantic_search_error` 가 없는지 확인한다.

**LangGraph**
- 메뉴 이름 안의 '맵다'는 낱말(예: 매운탕) 때문에 일반 질문이 맵기 질문으로 분류될 수 있다.
- 재료 이름이기도 한 메뉴("라면에 뭐가 들어가요?")는 어느 쪽인지 되물을 수 있다.
- 서로 다른 요리가 같은 외국어 이름을 쓰는 경우(예: 소고기국밥·장국밥 = "Beef and Rice Soup")를 구분하지 못하고 먼저 등록된 요리로 답한다.

**데이터**
- AI Hub 기록 중 맵기 단계는 1.5%(34행), 알레르기 표기는 66%(1,481행)에만 있다. 맵기는 대부분 설명 속 낱말로 판단하므로 "매울 수 있다" 수준으로만 답한다 (2.5).

**Vision·UI**
- 실제 식당 사진의 반사·기울기·손글씨·세로쓰기 인식은 미검증이다.
- `후식 물·비냉` 같은 줄임말은 자료에 없는 메뉴로 나온다.
- 일본어·중국어 문장형 검색("ホタテ料理はありますか")은 화면의 전체 자료 찾기가 낱말을 떼어 내지 못한다.

**품질 검증**
- 베트남어·태국어·인도네시아어 번역 품질과 8개 언어 UI 번역문은 원어민 검수 전이다.
- 모바일·카메라·배포 환경은 미검증이다.
- 주문 문장 생성은 지원하지만 실제 주문 전송 및 결제는 지원하지 않는다.

### 7.3 버전 및 문서 관리

- 팀 저장소: https://github.com/SKNETWORKS-FAMILY-AICAMP/SKN37-3rd-1Team
- 최종 제출본: `TableMate_AI_final.zip` (`.env`, 벡터 색인, 캐시 파일 제외)
- 변경 이력: `docs/PATCH_2026-12-11.md`(통합본 수정), `docs/langgraph/`(LangGraph 흐름도·테스트 결과), `docs/CHANGELOG.md`(Vision)

---

## 8. 제출 문서 및 산출물

| 번호 | 제출 항목 | 포함 내용 | 위치 |
|---|---|---|---|
| 1 | 수집된 데이터 및 데이터 전처리 문서 | 데이터 출처, CSV 3종, 컬럼 구성, 전처리 및 데이터 집계 | 이 README 2장, `data/preprocessed/` |
| 2 | 시스템 아키텍처 | Vision, RAG, LangGraph, LLM, UI 구성 및 데이터 흐름 | 이 README 3장, `docs/ARCHITECTURE.md`, `docs/langgraph/workflow.md` |
| 3 | 개발된 소프트웨어 | RAG 기반 LLM 및 ChromaDB 연동 코드, 검색·예외 처리·보안 | `TableMate_AI_final.zip` |
| 4 | 테스트 계획 및 결과 보고서 | 테스트 범위, 테스트 케이스, 결과, 오류 및 개선 이력 | 이 README 6장, `docs/TEST_RESULTS.md`, `docs/langgraph/테스트결과_LangGraph.md` |
