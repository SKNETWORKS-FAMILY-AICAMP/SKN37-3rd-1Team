> **통합본(LangGraph 교체)**: 질문 처리는 `src/langgraph_core/` 가 맡습니다. 변경 내역은 [docs/MERGE_NOTES.md](docs/MERGE_NOTES.md), 구조는 [src/graph/README.md](src/graph/README.md). 아래 문서 중 `ANALYSIS/CHANGES/TEST_RESULTS` 는 교체 전 통합본 기준입니다.

# TableMate AI — LangGraph 통합본

팀 RAG 모듈을 검색 엔진으로 유지하고 Supervisor / Vision / RAG / Answer / Order / Fallback의 6개 LangGraph 노드로 통합했습니다. Downloads의 원본은 수정하지 않았으며 FastAPI·프론트엔드 연결은 포함하지 않습니다.

- [기존 코드 분석·의존성·통합 결정](docs/ANALYSIS.md)
- [Graph README: 입력·출력, 상태, 분기, 안전 정책](src/graph/README.md)
- [변경 파일 및 재사용 내역](docs/CHANGES.md)
- [테스트 결과와 검증 한계](docs/TEST_RESULTS.md)
- [Mock 실행 상세 JSON](docs/mock-report.json)
- [실제 Graph에서 생성한 Mermaid](docs/workflow.mmd)

## 실행

아래 명령은 이 README가 있는 `tablemate_ai` 폴더에서 실행합니다. Python 3.10.4 / macOS arm64에서 검증했습니다.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m src.main --mock --question "What is bibimbap?" --language en
python -m pytest -q
```

완전한 검증 환경의 전이 의존성은 `requirements-lock.txt`에 기록했습니다. Mock 실행과 테스트에는 키나 운영 Vector DB가 필요 없습니다. 테스트 중 실제 Chroma·Kiwi·BM25를 사용하지만 임베딩과 LLM은 로컬 대역을 사용합니다.

```bash
python -m src.main --mock --demo-suite --output docs/mock-report.json
python -m src.main --mermaid --output docs/workflow.mmd
```

실제 모델 연동:

```bash
cp .env.example .env
# .env에 본인의 OPENAI_API_KEY 설정
python -m rag.vectorstore
python -m src.main --question "What is bibimbap?" --language en --menu-name 비빔밥
python -m src.main --chat --language ko        # 직접 질문하며 대화(.env 필요, 종료: exit)
TABLEMATE_RUN_LIVE=1 python -m pytest -q -m live
```

`rag.vectorstore`는 실제 임베딩 API를 호출합니다. 제공된 전처리 CSV 3,520개 문서(레시피 1,156 + AI Hub 1,564 + 메뉴 800. AI Hub는 aihub_menu_korean_clean.csv로 통일하고 같은 내용의 행은 하나만 남김)를 이용하며, 확인된 기존 운영 RAG DB가 없어 최초 적재가 필요합니다. 이후에는 변경되지 않은 청크의 임베딩을 재사용합니다. 데이터·분할 규칙 변경 시 검색을 차단하므로 다시 이 명령을 실행해야 합니다.

## 디렉터리

```text
models.py                   # 기존 모델 공급자, 임베딩 모델/차원 유지
rag/                        # 기존 파일명과 공개 함수 유지
  corpus.py                 # 추가: 데이터/처리 코드 fingerprint
src/
  graph/
    state.py, workflow.py   # 상태와 분기
    interface.py            # UI/API JSON 입력 정규화·응답
    services.py             # pipeline / answer / OCR 주입
    menu_catalog.py         # 이름만 조회하는 별칭 사전
    node/                   # 6개 업무 노드 및 작은 공통 함수
  vision/                   # 기존 async OCR 계약용 어댑터와 schema
  ordering/                 # 기존 backend 주문 템플릿과 schema 재사용
  prompts/answer.py         # 두 Graph의 답변 정책 통합
  config/settings.py
  main.py                   # 독립 실행 CLI
examples/mock_services.py   # 명시적인 오프라인 대역
tests/                     # Mock, 로컬 검색 통합, opt-in live
data/preprocessed/         # 기존 CSV 3개 그대로 복사
docs/
```

루트에 `langgraph.py`를 두지 않습니다. 해당 원본을 이 폴더로 복사하거나 `PYTHONPATH`에 Downloads를 넣으면 외부 LangGraph 패키지 import를 가릴 수 있습니다.

기본 채팅 모델은 RAG 원본의 `gpt-5-nano`이며 `LLM_MODEL`로 설정합니다. 임베딩은 원본의 `text-embedding-3-small`, 1536차원으로 고정했습니다. API 키는 산출물에 포함하지 않았습니다.
