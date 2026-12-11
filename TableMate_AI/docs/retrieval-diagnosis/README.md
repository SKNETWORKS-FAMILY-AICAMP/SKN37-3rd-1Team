# 비빔밥 소고기 검색 실패 진단 및 수정 결과

원인은 데이터 부족이 아니라 **메뉴 범위가 검색에 전달되지 않아 근거 문서가 Top-K에서 탈락한 것**입니다. 메뉴별 필터를 RAG 검색에 연결하는 운영 코드 2개 파일만 수정했습니다. 가중치·Top-K·RRF 상수·70점 기준·임베딩 모델·Reranker 프롬프트는 변경하지 않았습니다.

## 수정 전후

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 원 질문 | Does bibimbap contain beef? | 동일 |
| 재작성 질의 | 비빔밥에는 소고기가 들어가나요? | 동일 기록 재생 |
| 검색 범위 | 전체 메뉴 | 정확한 menu_name=비빔밥 |
| 비빔밥 원문 후보 포함 | 없음 | 있음 |
| 비빔밥 원문 rerank | 평가 대상에 진입하지 못함 | 95 |
| Graph 결과 | no_context | ok |
| 재검색 횟수 | 1 | 0 |
| Answer Node | 미호출 | 호출 |

실패 당시 실제 Rewrite·Multi Query 문자열을 고정해 질의 생성의 확률적 차이를 제거했습니다. 검색·임베딩 질의·rerank·최종 답변은 실제 공급자로 실행했습니다. 추가로 재작성까지 실제 API를 호출하는 독립 live 회귀 테스트도 통과했습니다.

## 1. 원본 CSV

- `menu800.csv` 헤더 포함 레코드 32, no=031, ko_name=비빔밥.
- 작업 데이터와 Downloads/P3 원본 CSV는 앞선 바이트 비교에서 동일했습니다.
- 명시적 소고기 근거:

> Rice topped with sautéed beef and a variety of colorful vegetables that is mixed at the table with spicy gochujang. A hint of sesame oil helps bring out the flavor.

- 현재 AI Hub CSV에서 정확한 이름이 비빔밥인 7행의 목록에는 소고기가 기록돼 있지 않습니다. 별도 메뉴인 소고기간장비빔밥에는 소고기가 명시되어 있습니다. 이 변형 메뉴를 일반 비빔밥과 동일하게 취급하지 않았습니다. 재료 미표기는 재료 부재를 의미하지 않습니다.

## 2. Chunking 및 임베딩 누락 여부

- 실제 loader: 5,751문서 → 실제 splitter: 5,751청크. 추적 대상은 일반 비빔밥 8개와 소고기간장비빔밥 1개입니다.
- 핵심 청크 `menu800_031_chunk_000`, 길이 531자, total_chunks=1. 다국어 설명과 beef 문장이 그대로 보존됐습니다.

```text
음식명: 비빔밥
로마자: Bibimbap
음식 분류: 밥 [Bap]
한국어 설명: 쌀밥에 고기볶음, 갖은 나물과 고명을 올리고 고추장에 비벼 먹는 음식이다. 참기름을 첨가하면 더욱 맛있다.
English Name: Bibimbap
English Description: Rice topped with sautéed beef and a variety of colorful vegetables that is mixed at the table with spicy gochujang. A hint of sesame oil helps bring out the flavor.
日本語メニュー名: ビビンバ
日本語説明: ご飯に炒めた肉や数種類のナムルをのせ、コミョンを飾りつけたものにコチュジャンを混ぜて食べる。ごま油を加えるといっそう風味が増す。
简体中文名称: 拌饭
简体中文说明: 米饭中加入炒肉丝、各种小菜和，用辣椒酱或酱油搅拌即可。搅拌时适当加入麻油会更加美味。
繁體中文名稱: 拌飯
繁體中文說明: 在米飯中加入各種素菜和炒肉，放入辣椒醬再將所有食材均勻攪拌後食用。用醬油調料拌著食用也十分美味。
```

```json
{
  "doc_id": "menu800_031",
  "source": "menu800",
  "source_type": "menu_description",
  "source_url": "https://data.mafra.go.kr/opendata/data/indexOpenDataDetail.do?data_id=20240725000000002598",
  "file_name": "menu800.csv",
  "menu_name": "비빔밥",
  "menu_name_en": "Bibimbap",
  "category": "밥 [Bap]",
  "menu_id": "031",
  "parent_doc_id": "menu800_031",
  "chunk_id": "menu800_031_chunk_000",
  "chunk_index": 0,
  "total_chunks": 1,
  "chunk_length": 531
}
```

## 3. ChromaDB 저장 확인

- collection=tablemate_food. 위 청크 본문·metadata가 loader/splitter 결과와 모두 일치합니다.
- 벡터: 1536차원, finite=True, norm=1.000002405.
- 벡터 SHA256: `4ce1411252f83b9bb439eb67f45d3548cb838e715bda2a2fbe4b006b0375f85b`.
- 누락·빈 임베딩 문제가 아닙니다. 복사본 경로 변경으로 manifest를 다시 검증했으며, 모든 기존 청크 일치를 확인해 재임베딩은 0건이었습니다. 원래 실패는 이동 전 실행에서도 발생해 경로 문제와 별개입니다.

## 4. Query Rewrite

```text
Does bibimbap contain beef?
→ 비빔밥에는 소고기가 들어가나요?
```

- 메뉴명과 소고기 의도가 유지됐습니다. 한국어 질의와 영어 beef 설명의 표현 차이는 순위에 영향을 주지만, 질문을 잘못 바꾼 것으로 판단할 근거는 없습니다.

## 5. Dense Search와 BM25

다음은 최초 한국어 질의의 실제 Top-10입니다. 전체 본문·metadata는 before.json의 각 문서에 들어 있습니다.

| 순위 | Dense 메뉴 · 청크 | Cosine distance | BM25 메뉴 · 청크 | BM25 score |
|---:|---|---:|---|---:|
| 1 | 소고기주먹밥 · `aihub_SL_KF07_M0002_246515_1-tf_138_chunk_000` | 0.425830603 | 전주비빔밥 · `menu800_061_chunk_000` | 10.579753506 |
| 2 | 소고기김밥 · `aihub_SL_KF02_M0002_353168_1-tf-18_chunk_000` | 0.448902190 | 소고기간장비빔밥 · `aihub_SL_KF01_M0004_33406_5-tf_43_chunk_000` | 9.904916294 |
| 3 | 소고기김밥 · `aihub_SL_KF02_M0003_320733_1-tf_73_chunk_000` | 0.448902190 | 볶음고추장 · `menu800_585_chunk_000` | 8.953189175 |
| 4 | 소고기김밥 · `aihub_SL_KF01_M0002_416228_1-tf_48_chunk_000` | 0.448913097 | 콩가루비빔밥 · `recipe_414_chunk_000` | 8.281760218 |
| 5 | 소고기김밥 · `aihub_SL_KF07_M0002_246515_1-tf_96_chunk_000` | 0.448913097 | 새싹비빔밥 · `menu800_034_chunk_000` | 7.061167060 |
| 6 | 불고기덮밥 · `recipe_337_chunk_000` | 0.454625010 | 육회돌솥비빔밥 · `menu800_054_chunk_000` | 6.788655743 |
| 7 | 소고기간장비빔밥 · `aihub_SL_KF01_M0004_33406_5-tf_43_chunk_000` | 0.455380321 | 새싹 비빔밥 · `recipe_1006_chunk_000` | 6.611349189 |
| 8 | 소고기볶음밥 · `aihub_SL_IF01_M0001_33538_3-tf_11_chunk_000` | 0.459047079 | 강된장 · `menu800_259_chunk_000` | 6.378387675 |
| 9 | 소고기볶음밥 · `aihub_SL_KF07_M0002_246515_1-tf_114_chunk_000` | 0.459047079 | 멍게비빔밥 · `recipe_924_chunk_000` | 6.369758672 |
| 10 | 소고기볶음밥 · `aihub_SL_KF07_M0004_414691_3-tf_28_chunk_000` | 0.459047079 | 삼선비빔밥 · `menu800_033_chunk_000` | 6.349365716 |

핵심 문서의 보조 전체 순위 조회: Dense 208위(distance=0.565956116), BM25 35위(score=4.953044173). 양쪽 Top-10에서 제외되어 최초 RRF에 진입하지 못했습니다.

## 6. Weighted RRF 및 Multi Query RRF

- 재검색의 영어 원문 질의는 핵심 문서를 BM25 2위로 찾습니다. 그러나 Dense Top-10에는 없습니다.
- 영어 질의의 weighted RRF에서 핵심 문서는 12위, score=0.006451612903입니다. Hybrid Top-10에서 잘려 Multi Query RRF 후보로 전달되지 않습니다.
- 현재 설정에서 dense-only 최저 점수는 0.6/(60+10)=0.008571..., sparse-only 최고는 0.4/(60+1)=0.006557...입니다. 그래서 이 사례처럼 양쪽 결과가 다른 경우 sparse-only 근거가 밀릴 수 있습니다. 수식 오류로 단정하거나 가중치를 임의 변경하지 않았습니다.
- 전체 질의별 Hybrid 전체 순위, 절단 사유, Multi Query 전체 순위와 후보 Top-10은 before.json / before.md에 기록했습니다.

## 7. Reranking 점수 및 이유

- 핵심 일반 비빔밥 문서는 후보에 없어서 **수정 전 점수는 N/A**입니다. 0점으로 평가된 것이 아닙니다.
- 대신 변형 메뉴를 높은 점수로 평가했습니다. 아래는 새로 재현한 실제 평가입니다.

| 시도 | 청크 | 메뉴 | score | 평가 이유 |
|---|---|---|---:|---|
| 1 | `aihub_SL_KF01_M0004_33406_5-tf_43_chunk_000` | 소고기간장비빔밥 | 92 | 비빔밥으로 명시되고 재료에 소고기가 포함되어 있어 질문에 직결된 정보 |
| 1 | `aihub_SL_KF07_M0002_246515_1-tf_138_chunk_000` | 소고기주먹밥 | 40 | 비빔밥이 아니라 주먹밥 메뉴로 직접적 관련성 낮음; 재료에 소고기 포함 가능 |
| 1 | `recipe_337_chunk_000` | 불고기덮밥 | 40 | 불고기덮밥은 쇠고기와 밥 정보를 포함하지만 비빔밥과는 다른 메뉴 |
| 1 | `aihub_SL_KF02_M0002_353168_1-tf-18_chunk_000` | 소고기김밥 | 35 | 비빔밥이 아닌 김밥 메뉴로 직접적 관련성 낮음 |
| 1 | `aihub_SL_KF02_M0003_320733_1-tf_73_chunk_000` | 소고기김밥 | 35 | 비빔밥이 아닌 김밥 메뉴로 직접적 관련성 낮음 |
| 1 | `aihub_SL_KF01_M0002_416228_1-tf_48_chunk_000` | 소고기김밥 | 35 | 비빔밥이 아닌 김밥 메뉴로 직접적 관련성 낮음 |
| 1 | `aihub_SL_KF07_M0002_246515_1-tf_96_chunk_000` | 소고기김밥 | 35 | 비빔밥이 아닌 김밥 메뉴로 직접적 관련성 낮음 |
| 1 | `aihub_SL_IF01_M0001_33538_3-tf_11_chunk_000` | 소고기볶음밥 | 35 | 소고기볶음밥은 밥 요리이나 비빔밥과의 직접성 낮음 |
| 1 | `aihub_SL_KF07_M0002_246515_1-tf_114_chunk_000` | 소고기볶음밥 | 35 | 소고기볶음밭은 밥 요리이나 비빔밥과의 직접성 낮음 |
| 1 | `aihub_SL_KF07_M0004_414691_3-tf_28_chunk_000` | 소고기볶음밥 | 35 | 소고기볶음밥은 밥 요리이나 비빔밥과의 직접성 낮음 |
| 2 | `aihub_SL_KF01_M0004_33406_5-tf_43_chunk_000` | 소고기간장비빔밥 | 95 | 비빔밥 메뉴인 소고기간장비빔밥에 소고기가 재료로 명시되어 직접적 관련. |
| 2 | `recipe_414_chunk_000` | 콩가루비빔밥 | 85 | 콩가루비빔밥에 소고기가 곁들임채소로 포함되어 있어 관련성 높음. |
| 2 | `aihub_SL_KF02_M0002_353168_1-tf-18_chunk_000` | 소고기김밥 | 35 | 비빔밥이 아니라 소고기김밥으로 직접적 관련성 낮음. |
| 2 | `aihub_SL_KF02_M0003_320733_1-tf_73_chunk_000` | 소고기김밥 | 35 | 비빔밥이 아닌 소고기김밥으로 직접적 관련성 낮음. |
| 2 | `aihub_SL_KF07_M0002_246515_1-tf_96_chunk_000` | 소고기김밥 | 35 | 비빔밥이 아닌 소고기김밥으로 직접적 관련성 낮음. |
| 2 | `aihub_SL_KF01_M0002_263407_2-tf_14_chunk_000` | 불고기김밥 | 35 | 비빔밥이 아닌 불고기김밥으로 직접적 관련성 낮음. |
| 2 | `aihub_SL_KF01_M0002_416228_1-tf_48_chunk_000` | 소고기김밥 | 35 | 비빔밥이 아닌 소고기김밥으로 직접적 관련성 낮음. |
| 2 | `aihub_SL_KF02_M0004_375763_4-tf_34_chunk_000` | 불고기김밥 | 35 | 비빔밥이 아닌 불고기김밥으로 직접적 관련성 낮음. |
| 2 | `recipe_337_chunk_000` | 불고기덮밥 | 30 | 비빔밥이 아닌 덮밥 계열로 직접적 관련성 낮음. |
| 2 | `aihub_SL_KF07_M0002_246515_1-tf_138_chunk_000` | 소고기주먹밥 | 25 | 비빔밥이 아닌 주먹밥으로 직접적 관련성 낮음. |

## 8. 70점 Filtering과 Graph 메뉴 검사

- 소고기간장비빔밥은 92/95점으로 필터를 통과했고, 재검색의 콩가루비빔밥도 85점으로 통과했습니다. 나머지 70점 미만 문서는 filtering에서 제거됐습니다.
- 통과한 변형 메뉴는 Graph의 정확한 menu_name 검사에서 제거됐습니다. 다른 메뉴를 비빔밥의 근거로 쓰지 않는 이 검사는 유지했습니다.
- 따라서 원인은 70점이 과도해서가 아니라, **정확한 원문 근거를 가져오지 못한 후보 구성**입니다. Filtering은 점수가 있는 후보에만 작용하며 누락된 원문은 평가하지 못했습니다.

## 9. Answer Node의 최종 Context

- 수정 전: Answer Node 미호출. 최종 context는 빈 문자열입니다. Pipeline이 만든 변형 메뉴 Context도 Graph 검사 후 폐기됐습니다.
- 수정 후: 아래 원문이 Answer Node 입력으로 실제 전달됐습니다.

```text
[문서 1]
음식명: 비빔밥
데이터 출처: menu800
문서 ID: menu800_031_chunk_000
음식명: 비빔밥
로마자: Bibimbap
음식 분류: 밥 [Bap]
한국어 설명: 쌀밥에 고기볶음, 갖은 나물과 고명을 올리고 고추장에 비벼 먹는 음식이다. 참기름을 첨가하면 더욱 맛있다.
English Name: Bibimbap
English Description: Rice topped with sautéed beef and a variety of colorful vegetables that is mixed at the table with spicy gochujang. A hint of sesame oil helps bring out the flavor.
日本語メニュー名: ビビンバ
日本語説明: ご飯に炒めた肉や数種類のナムルをのせ、コミョンを飾りつけたものにコチュジャンを混ぜて食べる。ごま油を加えるといっそう風味が増す。
简体中文名称: 拌饭
简体中文说明: 米饭中加入炒肉丝、各种小菜和，用辣椒酱或酱油搅拌即可。搅拌时适当加入麻油会更加美味。
繁體中文名稱: 拌飯
繁體中文說明: 在米飯中加入各種素菜和炒肉，放入辣椒醬再將所有食材均勻攪拌後食用。用醬油調料拌著食用也十分美味。
```

실제 생성 답변:

Yes. The Bibimbap (비빔밥) entry describes it as rice topped with sautéed beef and a variety of vegetables, mixed at the table with gochujang, with a hint of sesame oil. [1]

This is a general menu description, not a recipe; actual ingredients may vary by restaurant. [1]

Missing ingredients or allergen labels do not establish absence; please confirm ingredients, oils, and potential cross-contact with staff. [1]

Ingredients and preparation vary by restaurant. Confirm allergens and cross-contact with staff. This information does not certify food safety.

## 최소 수정

- `rag/pipeline.py`: 기존 menu_name을 retrieve_documents에 전달하는 인자 1개 추가.
- `rag/retriever.py`: 선택 메뉴가 있을 때 Dense에는 Chroma metadata filter를 적용하고 BM25는 기존 전체 코퍼스 점수·IDF로 정렬한 뒤 정확한 메뉴 범위에서 Top-K를 선택합니다. 공유 BM25 객체의 k나 vectorizer는 변경하지 않습니다.
- 메뉴가 없는 일반·비교 검색은 기존 동작을 유지합니다. Graph의 정확한 메뉴 검사도 유지합니다.
- 검색 가중치 0.6/0.4, Dense/Sparse 10/10, RRF c=60, 후보 10, 최종 5, 최소 rerank=70 및 모델·차원은 동일합니다.
- Loader·splitter·rewrite·Multi Query·Reranker·Filtering 코드는 변경하지 않았습니다.

## 테스트 및 실행

- 오프라인: **58 passed, 2 skipped**, 3.59초. skipped는 opt-in 실제 API 검사 2개입니다.
- 별도 실제 API: `test_real_bibimbap_beef_evidence_reaches_answer` **1 passed**, 37.86초. 실제 Rewrite부터 Answer까지 실행해 문서 ID·beef 본문·최종 Context·출처·답변을 검사했습니다.
- 회귀 테스트는 전역 양쪽 Top-10 밖의 근거 문서를 메뉴 범위로 복구하는지, 기존 BM25 객체/IDF가 유지되는지, 없는 메뉴에 다른 음식을 대체하지 않는지 검사합니다.
- 이전 live suite의 소고기 질문은 no_context도 통과로 허용해 검색 결함을 놓쳤습니다. 이제 해당 항목은 ok를 요구하며 별도 live 테스트는 명시적 근거 문서도 요구합니다. 과거 live-report.json은 기록 보존용으로 유지했습니다.

```bash
python scripts/diagnose_retrieval.py --env-file "/Users/seungahan/Downloads/P3/.env" --phase after --print-full
python -m pytest -q
```

`before` 옵션은 현재 설치된 코드를 추적하는 보고서 이름입니다. 수정 전을 다시 재현하려면 수정 전 코드에서 실행해야 하며, 이미 생성한 before.json / before.md는 이번 수정 전 실제 실행을 보존합니다.

## 산출물·적용 범위

- [수정 전 전체 로그](before.md) · [JSON](before.json)
- [수정 후 전체 로그](after.md) · [JSON](after.json)
- [운영 코드 2개 파일 패치](fix.patch)
- [오프라인 JUnit](tests.xml) · [실제 API JUnit](live-tests.xml)

이동된 Downloads/P3/2 rag + langgraph/tablemate_ai 폴더는 쓰기 권한이 부여되지 않아 수정하지 않았습니다. 변경 사항은 outputs/tablemate_ai_diagnosed 수정본에 반영했습니다. 패치는 같은 기존 코드 버전에 `git apply fix.patch` 또는 `patch -p1 < fix.patch`로 적용할 수 있습니다. 폴더 이동으로 manifest가 오래된 경우 기존 데이터가 동일한지 확인하고 `python -m rag.vectorstore`로 동기화하세요.
