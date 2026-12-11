# LangGraph 기능 테스트 결과 (가짜 LLM)

- 목적: 의도 분기, 근거 없을 때의 '확인 불가' 처리, 알레르기·주문 문장의 코드 생성, 오류 시 대체 답변을 검증한다.
- LLM은 호출하지 않고 가짜 LLM으로 흐름만 확인했다(실제 모델 답변 품질은 별도 검증 필요).

결과: **74/74 통과**

| # | 케이스 | 질문 | 언어 | 의도 | 상태 | 거친 노드 | 기대 | 결과 |
|---|---|---|---|---|---|---|---|---|
| 1 | 여러 메뉴 주문(수량 각각) | 비빔밥 2개랑 김치찌개 1개 주문 | en | order | ok | classify → extract_dish → order → finalize | 메뉴마다 수량을 따로 읽어 주문 문장 생성 | PASS |
| 2 | 여러 메뉴 주문(영어 수량) | I'd like two bibimbap and one bulgogi | ko | order | ok | classify → extract_dish → order → finalize | 영어 수량 단어 인식 | PASS |
| 3 | '알려주세요'는 주문이 아님 | 불고기가 뭔지 알려주세요 | ko | describe | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 주문 오분류 수정 | PASS |
| 4 | 요청만 있는 주문 문장 | 물 주세요 | en | order | ok | classify → extract_dish → order → finalize | 메뉴 없이도 표준 요청 문장 생성(LLM 0회) | PASS |
| 5 | 요청 여러 개 + 메뉴 | 비빔밥 1개, 덜 맵게, 포장해 주세요 | en | order | ok | classify → extract_dish → order → finalize | 메뉴 + 요청 동시 처리 | PASS |
| 6 | 계산 요청 | 계산해주세요 | ja | order | ok | classify → extract_dish → order → finalize | 계산 요청 번역 | PASS |
| 7 | 지시어만 있으면 되묻기 | 이거 뭐예요? | ko | describe | need_dish | classify → extract_dish(ask) → reply:which_dish | 어느 메뉴인지 모르면 지어내지 않고 되물음 | PASS |
| 8 | 메뉴를 고른 상태의 지시어 | 이거 뭐예요? | ko | describe | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 선택한 메뉴를 사용 | PASS |
| 9 | 이름 표기 질문(코드) | 비빔밥 영어로 뭐라고 해요 | ko | name | ok | classify → extract_dish → name | 5개 언어 표기를 데이터에서 그대로 | PASS |
| 10 | 메뉴 여러 개 재료 질문 | 비빔밥이랑 불고기 땅콩 들어가요? | ko | ingredients | ok | classify → extract_dish(multi) → compare → generate → finalize | 메뉴마다 검색하고 알레르기 검사 결과를 각각 붙임 | PASS |
| 11 | 지원하지 않는 정보(칼로리·가격·할랄) | 김밥 칼로리 알려줘 | ko | unsupported | no_data | classify → reply:unsupported | 처음부터 안내(LLM 0회) | PASS |
| 12 | 'hot rice dish'는 맵기 질문이 아님 | a hot rice dish with vegetables | en | describe | no_data | classify(llm) → extract_dish → retrieve → grade(0.50) → reply:no_data | 온도 표현 hot 을 맵기로 오분류하지 않음 | PASS |
| 13 | 질문 속 메뉴가 선택한 메뉴보다 우선 | 김치찌개에 소고기 들어가요? | ko | ingredients | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 화면에서 고른 메뉴가 아니라 질문에 적은 메뉴로 답 | PASS |
| 14 | 영어 주문(I would like two servings) | I would like two servings of bulgogi. | en | order | ok | classify → extract_dish → order → finalize | 수량 단어 + servings | PASS |
| 15 | 영어 주문(수량 + please) | Two bibimbap and 3 bowls of bulgogi please | ko | order | ok | classify → extract_dish → order → finalize | 여러 메뉴 영어 주문 | PASS |
| 16 | 재료 이름이 메뉴 이름보다 길어도 진짜 메뉴를 고름 | 잡채에 돼지고기가 들어감? | ko | ingredients | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | '돼지고기'(재료이자 메뉴 이름)가 '잡채'를 이기지 않음 | PASS |
| 17 | 재료 이름만 있으면 그 메뉴로 | 돼지고기 설명해줘 | ko | describe | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 다른 메뉴 후보가 없을 때만 재료 이름을 메뉴로 사용 | PASS |
| 18 | 메뉴 설명(정확 일치) | 비빔밥이 뭐예요? | en | describe | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 의도=describe, 메뉴=비빔밥, 정상 답변 | PASS |
| 19 | 메뉴 설명(비슷한 메뉴) | 시골된장찌개 설명해줘 | en | describe | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | '비슷한 메뉴 기준' 문구가 코드로 덧붙음 | PASS |
| 20 | 재료 확인(데이터 있음) | 김치찌개 재료 알려줘 | ko | ingredients | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | AI Hub 출처 + 식당마다 다를 수 있다는 안내 | PASS |
| 21 | 재료 확인(재료 정보 없음) | 간장게장정식 재료 알려줘 | ko | ingredients | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 재료 목록이 없는 '간장게장정식'은 안전하다고 말하지 않고 '확인 불가' | PASS |
| 22 | 알레르기 경고 | 제육볶음에 뭐 들어가요? | en | ingredients | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 돼지고기 제한 + 제육볶음 → 경고(코드가 검사) | PASS |
| 23 | 데이터에 없는 메뉴 | 스페이스샌드위치 설명해줘 | ko | describe | no_data | classify → extract_dish → retrieve → grade(0.00) → reply:no_data | 근거가 없으면 생성 노드를 거치지 않고 '확인할 수 없음' | PASS |
| 24 | 주문 문장(영어) | 불고기 2개 주문하고 싶어요 | en | order | ok | classify → extract_dish → order → finalize | LLM 없이 템플릿으로 한국어+번역 문장 생성 | PASS |
| 25 | 주문 문장(메뉴 없음) | 주문하고 싶어요 | ko | order | need_dish | classify → extract_dish → order → finalize | 어떤 메뉴인지 되물음 | PASS |
| 26 | 범위 밖(식당 검색) | 근처 맛집 알려줘 | ko | out_of_scope | out_of_scope | classify → reply:out_of_scope | 지도/식당 검색은 지원하지 않음 안내 | PASS |
| 27 | 범위 밖(영어 추천) | recommend a restaurant near me | en | out_of_scope | out_of_scope | classify → reply:out_of_scope | 영어 질문도 범위 밖 처리 | PASS |
| 28 | 영어 질문 | What is bulgogi? | en | describe | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 영어 표기로 메뉴 식별 | PASS |
| 29 | 메뉴 선택 후 질문 | 이거 뭐야? | ja | describe | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 화면에서 고른 메뉴 우선 | PASS |
| 30 | 빈 질문 | (빈 입력) | ko | empty | empty | classify → reply:empty_q | 빈 입력 처리 | PASS |
| 31 | 메뉴 비교 | 김치찌개와 된장찌개의 차이가 뭐예요? | ko | compare | ok | classify → extract_dish → compare → generate → finalize | 두 메뉴를 각각 검색해 둘의 근거로 비교 | PASS |
| 32 | 메뉴 비교(영어) | What is the difference between bibimbap and bulgogi? | en | compare | ok | classify → extract_dish → compare → generate → finalize | 영어 비교 질문 | PASS |
| 33 | 비교(메뉴 하나만) | 김치찌개 차이점 알려줘 | ko | compare | need_dish | classify → extract_dish → compare | 한 메뉴만 있으면 두 번째 메뉴를 되물음 | PASS |
| 34 | 비교(데이터 없는 메뉴) | 김치찌개와 스페이스샌드위치 비교해줘 | ko | compare | no_data | classify → extract_dish → compare | 한쪽이라도 근거가 없으면 비교하지 않음 | PASS |
| 35 | 맵기(메뉴 하나) | 김치찌개 매워요? | ko | spicy | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 맵기 정보를 코드가 덧붙임(없으면 '안 맵다'고 말하지 않음) | PASS |
| 36 | 맵기(정보 없는 메뉴) | 소고기미역국 맵나요? | ko | spicy | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 근거가 없으면 '확인 불가'로 안내 | PASS |
| 37 | 맵기(스캔된 메뉴 목록) | 맵지 않은 메뉴 알려줘 | ko | spicy | ok | classify → extract_dish → spice_list | 메뉴 이름 없이 물으면 스캔된 메뉴의 맵기 정보를 코드가 정리(답변 생성에 LLM 미사용) | PASS |
| 38 | 맵기(메뉴판 없음) | which dishes are not spicy? | en | spicy | need_dish | classify → extract_dish → spice_list | 스캔된 메뉴가 없으면 먼저 스캔을 안내 | PASS |
| 39 | 먹는 법 | 비빔밥 어떻게 먹어요? | ko | howto | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 데이터에 없는 먹는 법은 지어내지 않고 직원 확인 안내 | PASS |
| 40 | LLM 실패 시 대체 답변 | 비빔밥이 뭐예요? | ko | describe | llm_fallback | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | LLM 오류가 나도 데이터 원문으로 답함 | PASS |
| 41 | 혼합 분류: 규칙이 놓친 표현은 LLM 이 분류 | 이거 땅콩 못 먹어요 | ko | ingredients | ok | classify(llm) → extract_dish → retrieve → grade(1.00) → generate → finalize | 규칙이 describe 로 떨어진 비정형 질문을 LLM 이 재료 질문으로 분류 | PASS |
| 42 | 혼합 분류: 평범한 설명 질문은 LLM 분류를 부르지 않음 | 비빔밥이 뭐예요? | ko | describe | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 빠른 경로 유지(분류용 LLM 호출 0회) | PASS |
| 43 | 혼합 분류: 규칙이 확실한 질문은 LLM 분류를 부르지 않음 | 김치찌개 매워요? | ko | spicy | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 규칙 결과를 LLM 이 덮어쓰지 않음 | PASS |
| 44 | 혼합 분류: 허용되지 않은 LLM 출력은 무시 | 이거 어때요 | ko | describe | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 형식이 틀리면 규칙 결과 사용 | PASS |
| 45 | 혼합 분류: LLM 오류 시 규칙 결과 | 이거 어때요 | ko | describe | llm_fallback | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 분류용 LLM 이 실패해도 동작 | PASS |
| 46 | 맵기 + 재료/음식 종류는 맵기 목록이 아니라 검색 | Tell me a spicy chicken recipe. | en | spicy | no_data | classify → extract_dish → retrieve → grade(0.25) → reply:no_data | 메뉴 이름이 없어도 'chicken' 같은 재료가 있으면 스캔 메뉴 목록 안내로 빠지지 않음 | PASS |
| 47 | 맵기 + 재료(한국어)도 검색 | 매운 닭 요리 알려줘 | ko | spicy | no_data | classify → extract_dish → retrieve → grade(0.33) → reply:no_data | 한국어 동일 | PASS |
| 48 | 재료 단서 없는 맵기 질문은 스캔 메뉴 목록 | 맵지 않은 메뉴 알려줘 | ko | spicy | ok | classify → extract_dish → spice_list | 기존 동작 유지 | PASS |
| 49 | 레시피 요청은 조리 순서 없음을 안내 | 김치찌개 레시피 알려줘 | ko | describe | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 데이터에 없는 조리 순서를 지어내지 않도록 코드가 안내 | PASS |
| 50 | LLM 미연결 | 비빔밥이 뭐예요? | ko | describe | llm_fallback | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 키가 없을 때도 동작 | PASS |
| 51 | 벡터 검색(이름 없는 질문) | 시원한 국물 요리 알려줘 | ko | describe | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 의미 검색 결과로 답하고 같은 메뉴 중복은 하나로 | PASS |
| 52 | 벡터 검색(거리가 멀면 근거 없음) | 스페이스샌드위치 설명해줘 | ko | describe | no_data | classify → extract_dish → retrieve → grade(0.00) → reply:no_data | 거리가 먼 문서는 근거로 쓰지 않음 | PASS |
| 53 | 벡터 검색(출처 이름 변환) | 새우두부 계란찜 만드는 재료 | ko | ingredients | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | cookrcp01 -> recipe | PASS |
| 54 | 벡터 검색(LLM 이 무관하다고 판단) | 고기가 안 들어간 시원한 국물 요리 알려줘 | ko | ingredients | no_data | classify → extract_dish(excl) → retrieve → grade(0.17) → reply:no_data | 의미 검색으로만 찾은 문서를 LLM 이 무관하다고 하면 근거 없음 처리 | PASS |
| 55 | 이름 일치 시 이웃 메뉴 제외 | 비빔밥이 뭐예요? | ko | describe | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 정확한 메뉴가 있으면 비슷한 이웃 메뉴는 문맥에서 뺌 | PASS |
| 56 | 벡터 DB 오류 시 이름 검색만 | 비빔밥이 뭐예요? | ko | describe | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | DB가 죽어도 서비스는 답함 | PASS |
| 57 | 이름 추출 검증: 지어낸 메뉴 차단 | 맵지 않은 메뉴 알려줘 | - | extract | ok | parse_extraction | 질문에 없는 메뉴를 LLM 이 지어내면 버린다 | PASS |
| 58 | 이름 추출 검증: 질문 속 원문 표현이면 허용 | what is bibimbap | - | extract | ok | parse_extraction | 질문에 없는 메뉴를 LLM 이 지어내면 버린다 | PASS |
| 59 | 이름 추출 검증: 형식이 틀리면 거부 | 비빔밥 뭐야 | - | extract | ok | parse_extraction | 질문에 없는 메뉴를 LLM 이 지어내면 버린다 | PASS |
| 60 | 이름 추출 검증: NONE | 아무거나 | - | extract | ok | parse_extraction | 질문에 없는 메뉴를 LLM 이 지어내면 버린다 | PASS |
| 61 | 대화 기억: 같은 대화의 후속 질문 | 그거 재료 알려줘 | ko | ingredients | ok | classify → extract_dish(memory) → retrieve → grade(1.00) → generate → finalize | 대화 기억·답변 검증 | PASS |
| 62 | 대화 기억: 다른 대화는 섞이지 않음 | 그거 재료 알려줘 | ko | ingredients | need_dish | classify → extract_dish(ask) → reply:which_dish | 대화 기억·답변 검증 | PASS |
| 63 | 답변 검증: 근거에 없는 재료 차단 | 김치찌개 설명해줘 | ko | describe | verify_fallback | classify → extract_dish → retrieve → grade(1.00) → generate → verify_fail(오징어,새우) → finalize | 대화 기억·답변 검증 | PASS |
| 64 | 답변 검증: 정상 답변은 통과 | 김치찌개 설명해줘 | ko | describe | ok | classify → extract_dish → retrieve → grade(1.00) → generate → finalize | 대화 기억·답변 검증 | PASS |
| 65 | 의도 분류 27/27 (다국어 변형 표현) | - | ko | classify | ok |  | 대화 기억·답변 검증 | PASS |
| 66 | 조건 검색 파싱: 고기가 안 들어간 국 | 고기가 안 들어간 국 | ko | excl | ['고기', '소고기'] |  | 대화 기억·답변 검증 | PASS |
| 67 | 조건 검색 파싱: Soup without meat | Soup without meat | ko | excl | ['고기', '소고기'] |  | 대화 기억·답변 검증 | PASS |
| 68 | 조건 검색 파싱: 계란 없는 메뉴 | 계란 없는 메뉴 | ko | excl | ['달걀', '계란'] |  | 대화 기억·답변 검증 | PASS |
| 69 | 조건 검색 파싱: 비빔밥 재료 | 비빔밥 재료 | ko | excl | [] |  | 대화 기억·답변 검증 | PASS |
| 70 | 조건 검색: 재료 정보 없으면 '없음'으로 보지 않음 | - | ko | excl | - |  | 대화 기억·답변 검증 | PASS |
| 71 | 답변 검증(다국어): 영어: 근거에 없는 재료 | It contains pork, tofu and shrimp. | ko | verify | ['shrimp'] |  | 대화 기억·답변 검증 | PASS |
| 72 | 답변 검증(다국어): 영어: 근거 안의 재료 | It contains pork and tofu. | ko | verify | [] |  | 대화 기억·답변 검증 | PASS |
| 73 | 답변 검증(다국어): 일본어: 근거에 없는 재료 | エビと豚肉が入っています | ko | verify | ['エビ'] |  | 대화 기억·답변 검증 | PASS |
| 74 | 답변 검증(다국어): 한글 표기가 다른 같은 재료(닭/닭고기) | 닭고기가 들어갑니다 | ko | verify | [] |  | 대화 기억·답변 검증 | PASS |