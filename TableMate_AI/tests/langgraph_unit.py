"""LangGraph 기능별 테스트 (실제 LLM 호출 없음: 가짜 LLM). 결과를 docs/ 에 저장한다.

실행:  python tests/run_questions.py     (agent 가상환경)
"""
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.langgraph_core import data, graph  # noqa: E402


class FakeLLM:
    """호출 기록을 남기는 가짜 LLM. 표준 이름 추출 프롬프트에는 NONE, 그 외에는 [FAKE] 응답."""
    def __init__(self, fail=False, grade="1,2,3,4,5", intent_reply=None):
        self.calls, self.fail, self.grade, self.intent_reply = [], fail, grade, intent_reply

    def invoke(self, messages):
        self.calls.append(messages[0][1][:20])
        if self.fail:
            raise RuntimeError("simulated LLM failure")
        if "INTENT-CLASSIFY" in messages[0][1]:
            return SimpleNamespace(content=self.intent_reply or "describe")
        if "GRADE-REFS" in messages[0][1]:
            return SimpleNamespace(content=self.grade)
        if "NONE 이라고만" in messages[0][1]:
            return SimpleNamespace(content="NONE")
        return SimpleNamespace(content="[FAKE] " + messages[1][1][:60].replace("\n", " "))


# 800선에는 있지만 AI Hub/레시피에 재료 정보가 없는 메뉴 하나
NO_ING = next(r["ko_name"] for k, r in data.load_menu800().items()
              if not (data.find(r["ko_name"]).aihub and data.find(r["ko_name"]).aihub["has_ingredients"])
              and not data.find(r["ko_name"]).recipe)

CASES = [
    # (이름, 질문, 언어, 옵션, 검증 함수(결과, llm) -> bool, 기대 설명)
    ("여러 메뉴 주문(수량 각각)", "비빔밥 2개랑 김치찌개 1개 주문", "en", {}, lambda r, l: "비빔밥 2개 주세요." in r["answer"] and "김치찌개 1개 주세요." in r["answer"] and len(l.calls) == 0, "메뉴마다 수량을 따로 읽어 주문 문장 생성"),
    ("여러 메뉴 주문(영어 수량)", "I'd like two bibimbap and one bulgogi", "ko", {}, lambda r, l: "비빔밥 2개 주세요." in r["answer"] and "불고기 1개 주세요." in r["answer"], "영어 수량 단어 인식"),
    ("'알려주세요'는 주문이 아님", "불고기가 뭔지 알려주세요", "ko", {}, lambda r, l: r["intent"] == "describe", "주문 오분류 수정"),
    ("요청만 있는 주문 문장", "물 주세요", "en", {}, lambda r, l: "물 좀 주세요." in r["answer"] and "Water, please." in r["answer"] and len(l.calls) == 0, "메뉴 없이도 표준 요청 문장 생성(LLM 0회)"),
    ("요청 여러 개 + 메뉴", "비빔밥 1개, 덜 맵게, 포장해 주세요", "en", {}, lambda r, l: all(x in r["answer"] for x in ("비빔밥 1개 주세요.", "포장해 주세요.", "덜 맵게 해 주세요.")), "메뉴 + 요청 동시 처리"),
    ("계산 요청", "계산해주세요", "ja", {}, lambda r, l: "お会計" in r["answer"], "계산 요청 번역"),
    ("지시어만 있으면 되묻기", "이거 뭐예요?", "ko", {}, lambda r, l: r["status"] == "need_dish" and "retrieve" not in r["trace"] and len(l.calls) == 0, "어느 메뉴인지 모르면 지어내지 않고 되물음"),
    ("메뉴를 고른 상태의 지시어", "이거 뭐예요?", "ko", {"menu_name": "비빔밥"}, lambda r, l: r["dish"] == "비빔밥" and r["status"] == "ok", "선택한 메뉴를 사용"),
    ("이름 표기 질문(코드)", "비빔밥 영어로 뭐라고 해요", "ko", {}, lambda r, l: r["intent"] == "name" and "Bibimbap" in r["answer"] and "ビビンバ" in r["answer"] and len(l.calls) == 0, "5개 언어 표기를 데이터에서 그대로"),
    ("메뉴 여러 개 재료 질문", "비빔밥이랑 불고기 땅콩 들어가요?", "ko", {"restrictions": ["peanut"]}, lambda r, l: "compare" in r["trace"] and "[비빔밥]" in r["answer"] and "[불고기]" in r["answer"], "메뉴마다 검색하고 알레르기 검사 결과를 각각 붙임"),
    ("지원하지 않는 정보(칼로리·가격·할랄)", "김밥 칼로리 알려줘", "ko", {}, lambda r, l: r["status"] == "no_data" and "데이터에 없습니다" in r["answer"] and len(l.calls) == 0, "처음부터 안내(LLM 0회)"),
    ("'hot rice dish'는 맵기 질문이 아님", "a hot rice dish with vegetables", "en", {}, lambda r, l: r["intent"] != "spicy", "온도 표현 hot 을 맵기로 오분류하지 않음"),
    ("질문 속 메뉴가 선택한 메뉴보다 우선", "김치찌개에 소고기 들어가요?", "ko", {"menu_name": "비빔밥"}, lambda r, l: r["dish"] == "김치찌개", "화면에서 고른 메뉴가 아니라 질문에 적은 메뉴로 답"),
    ("영어 주문(I would like two servings)", "I would like two servings of bulgogi.", "en", {}, lambda r, l: "불고기 2개 주세요." in r["answer"] and len(l.calls) == 0, "수량 단어 + servings"),
    ("영어 주문(수량 + please)", "Two bibimbap and 3 bowls of bulgogi please", "ko", {}, lambda r, l: "비빔밥 2개 주세요." in r["answer"] and "불고기 3개 주세요." in r["answer"], "여러 메뉴 영어 주문"),
    ("재료 이름이 메뉴 이름보다 길어도 진짜 메뉴를 고름", "잡채에 돼지고기가 들어감?", "ko", {}, lambda r, l: r["dish"] == "잡채" and r["intent"] == "ingredients", "'돼지고기'(재료이자 메뉴 이름)가 '잡채'를 이기지 않음"),
    ("재료 이름만 있으면 그 메뉴로", "돼지고기 설명해줘", "ko", {}, lambda r, l: r["dish"] == "돼지고기", "다른 메뉴 후보가 없을 때만 재료 이름을 메뉴로 사용"),
    ("메뉴 설명(정확 일치)", "비빔밥이 뭐예요?", "en", {}, lambda r, l: r["intent"] == "describe" and r["dish"] == "비빔밥" and r["status"] == "ok", "의도=describe, 메뉴=비빔밥, 정상 답변"),
    ("메뉴 설명(비슷한 메뉴)", "시골된장찌개 설명해줘", "en", {}, lambda r, l: "된장찌개" in r["answer"] and "similar" in str(r["sources"]), "'비슷한 메뉴 기준' 문구가 코드로 덧붙음"),
    ("재료 확인(데이터 있음)", "김치찌개 재료 알려줘", "ko", {}, lambda r, l: r["intent"] == "ingredients" and any(s["source"] == "aihub" for s in r["sources"]) and "식당마다" in r["answer"], "AI Hub 출처 + 식당마다 다를 수 있다는 안내"),
    ("재료 확인(재료 정보 없음)", f"{NO_ING} 재료 알려줘", "ko", {"restrictions": ["peanut"]}, lambda r, l: "확인할 수 없" in r["answer"] and "확인된 정보에는 없음" not in r["answer"], f"재료 목록이 없는 '{NO_ING}'은 안전하다고 말하지 않고 '확인 불가'"),
    ("알레르기 경고", "제육볶음에 뭐 들어가요?", "en", {"restrictions": ["pork"]}, lambda r, l: "⚠️" in r["answer"], "돼지고기 제한 + 제육볶음 → 경고(코드가 검사)"),
    ("데이터에 없는 메뉴", "스페이스샌드위치 설명해줘", "ko", {}, lambda r, l: r["status"] == "no_data" and "generate" not in r["trace"], "근거가 없으면 생성 노드를 거치지 않고 '확인할 수 없음'"),
    ("주문 문장(영어)", "불고기 2개 주문하고 싶어요", "en", {"restrictions": ["peanut"]}, lambda r, l: "불고기 2개 주세요." in r["answer"] and "땅콩 알레르기" in r["answer"] and len(l.calls) == 0, "LLM 없이 템플릿으로 한국어+번역 문장 생성"),
    ("주문 문장(메뉴 없음)", "주문하고 싶어요", "ko", {}, lambda r, l: r["status"] == "need_dish", "어떤 메뉴인지 되물음"),
    ("범위 밖(식당 검색)", "근처 맛집 알려줘", "ko", {}, lambda r, l: r["status"] == "out_of_scope" and len(l.calls) == 0, "지도/식당 검색은 지원하지 않음 안내"),
    ("범위 밖(영어 추천)", "recommend a restaurant near me", "en", {}, lambda r, l: r["status"] == "out_of_scope", "영어 질문도 범위 밖 처리"),
    ("영어 질문", "What is bulgogi?", "en", {}, lambda r, l: r["dish"] == "불고기" and r["status"] == "ok", "영어 표기로 메뉴 식별"),
    ("메뉴 선택 후 질문", "이거 뭐야?", "ja", {"menu_name": "삼계탕"}, lambda r, l: r["dish"] == "삼계탕" and r["status"] == "ok", "화면에서 고른 메뉴 우선"),
    ("빈 질문", "", "ko", {}, lambda r, l: r["status"] == "empty", "빈 입력 처리"),
    ("메뉴 비교", "김치찌개와 된장찌개의 차이가 뭐예요?", "ko", {}, lambda r, l: r["intent"] == "compare" and r["status"] == "ok" and {"김치찌개", "된장찌개"} <= {s["menu_name"] for s in r["sources"]}, "두 메뉴를 각각 검색해 둘의 근거로 비교"),
    ("메뉴 비교(영어)", "What is the difference between bibimbap and bulgogi?", "en", {}, lambda r, l: r["intent"] == "compare" and r["status"] == "ok", "영어 비교 질문"),
    ("비교(메뉴 하나만)", "김치찌개 차이점 알려줘", "ko", {}, lambda r, l: r["intent"] == "compare" and r["status"] == "need_dish" and len(l.calls) == 0, "한 메뉴만 있으면 두 번째 메뉴를 되물음"),
    ("비교(데이터 없는 메뉴)", "김치찌개와 스페이스샌드위치 비교해줘", "ko", {}, lambda r, l: r["status"] == "no_data", "한쪽이라도 근거가 없으면 비교하지 않음"),
    ("맵기(메뉴 하나)", "김치찌개 매워요?", "ko", {}, lambda r, l: r["intent"] == "spicy" and "🌶️" in r["answer"], "맵기 정보를 코드가 덧붙임(없으면 '안 맵다'고 말하지 않음)"),
    ("맵기(정보 없는 메뉴)", "소고기미역국 맵나요?", "ko", {}, lambda r, l: "🌶️" in r["answer"] and "안 맵" not in r["answer"].replace("안 맵다는 뜻이 아니니", ""), "근거가 없으면 '확인 불가'로 안내"),
    ("맵기(스캔된 메뉴 목록)", "맵지 않은 메뉴 알려줘", "ko", {"menu_items": ["김치찌개", "삼계탕", "떡볶이"]}, lambda r, l: r["intent"] == "spicy" and "spice_list" in r["trace"] and "generate" not in r["trace"] and "안 맵" not in r["answer"].replace("안 맵다는", ""), "메뉴 이름 없이 물으면 스캔된 메뉴의 맵기 정보를 코드가 정리(답변 생성에 LLM 미사용)"),
    ("맵기(메뉴판 없음)", "which dishes are not spicy?", "en", {}, lambda r, l: r["status"] == "need_dish", "스캔된 메뉴가 없으면 먼저 스캔을 안내"),
    ("먹는 법", "비빔밥 어떻게 먹어요?", "ko", {}, lambda r, l: r["intent"] == "howto" and "먹는 방법 안내가 없" in r["answer"], "데이터에 없는 먹는 법은 지어내지 않고 직원 확인 안내"),
    ("LLM 실패 시 대체 답변", "비빔밥이 뭐예요?", "ko", {"fail": True}, lambda r, l: r["status"] == "llm_fallback" and len(r["answer"]) > 10, "LLM 오류가 나도 데이터 원문으로 답함"),
    ("혼합 분류: 규칙이 놓친 표현은 LLM 이 분류", "이거 땅콩 못 먹어요", "ko", {"menu_name": "비빔밥", "intent_reply": "ingredients"}, lambda r, l: r["intent"] == "ingredients" and "classify(llm)" in r["trace"], "규칙이 describe 로 떨어진 비정형 질문을 LLM 이 재료 질문으로 분류"),
    ("혼합 분류: 평범한 설명 질문은 LLM 분류를 부르지 않음", "비빔밥이 뭐예요?", "ko", {"intent_reply": "order"}, lambda r, l: r["intent"] == "describe" and not any(c.startswith("INTENT-CLASSIFY") for c in l.calls), "빠른 경로 유지(분류용 LLM 호출 0회)"),
    ("혼합 분류: 규칙이 확실한 질문은 LLM 분류를 부르지 않음", "김치찌개 매워요?", "ko", {"intent_reply": "order"}, lambda r, l: r["intent"] == "spicy" and not any(c.startswith("INTENT-CLASSIFY") for c in l.calls), "규칙 결과를 LLM 이 덮어쓰지 않음"),
    ("혼합 분류: 허용되지 않은 LLM 출력은 무시", "이거 어때요", "ko", {"menu_name": "비빔밥", "intent_reply": "banana"}, lambda r, l: r["intent"] == "describe" and "classify(llm)" not in r["trace"], "형식이 틀리면 규칙 결과 사용"),
    ("혼합 분류: LLM 오류 시 규칙 결과", "이거 어때요", "ko", {"menu_name": "비빔밥", "fail": True}, lambda r, l: r["intent"] == "describe", "분류용 LLM 이 실패해도 동작"),
    ("맵기 + 재료/음식 종류는 맵기 목록이 아니라 검색", "Tell me a spicy chicken recipe.", "en", {}, lambda r, l: "spice_list" not in r["trace"] and "retrieve" in r["trace"], "메뉴 이름이 없어도 'chicken' 같은 재료가 있으면 스캔 메뉴 목록 안내로 빠지지 않음"),
    ("맵기 + 재료(한국어)도 검색", "매운 닭 요리 알려줘", "ko", {}, lambda r, l: "spice_list" not in r["trace"] and "retrieve" in r["trace"], "한국어 동일"),
    ("재료 단서 없는 맵기 질문은 스캔 메뉴 목록", "맵지 않은 메뉴 알려줘", "ko", {"menu_items": ["김치찌개", "삼계탕"]}, lambda r, l: "spice_list" in r["trace"] and "retrieve" not in r["trace"], "기존 동작 유지"),
    ("레시피 요청은 조리 순서 없음을 안내", "김치찌개 레시피 알려줘", "ko", {}, lambda r, l: "조리 순서" in r["answer"], "데이터에 없는 조리 순서를 지어내지 않도록 코드가 안내"),
    ("LLM 미연결", "비빔밥이 뭐예요?", "ko", {"nollm": True}, lambda r, l: r["status"] == "llm_fallback" and "LLM 미연결" in r["answer"], "키가 없을 때도 동작"),
]


# ---- 벡터 DB 연결(rag_adapter) 테스트: 가짜 DB를 꽂아 실제 임베딩 호출 없이 검증 ----
class rag_adapter:  # noqa: N801  통합본에서는 RAG 파이프라인 연결을 tests/test_workflow.py 가 검증한다
    set_store = staticmethod(lambda *_: None)


class FakeStore:
    def __init__(self, hits=None, boom=False, grade="1,2,3,4,5"):
        self.hits, self.boom, self.grade = hits or [], boom, grade

    def similarity_search_with_score(self, q, k=5, filter=None):
        if self.boom:
            raise RuntimeError("db down")
        return [(SimpleNamespace(page_content=t_, metadata=m), d) for t_, m, d in self.hits]


def _hit(name, src="menu800", d=0.2, text=None):
    return (text or f"{name} 설명", {"source": src, "menu_ko": name}, d)


VEC_CASES = [
    ("벡터 검색(이름 없는 질문)", "시원한 국물 요리 알려줘", "ko", FakeStore([_hit("미역국", d=0.2), _hit("미역국", d=0.21), _hit("콩나물국", d=0.3)], ),
     lambda r: r["status"] in ("ok", "llm_fallback") and [s["menu_name"] for s in r["sources"]].count("미역국") == 1, "의미 검색 결과로 답하고 같은 메뉴 중복은 하나로"),
    ("벡터 검색(거리가 멀면 근거 없음)", "스페이스샌드위치 설명해줘", "ko", FakeStore([_hit("김밥", d=1.4)]),
     lambda r: r["status"] == "no_data", "거리가 먼 문서는 근거로 쓰지 않음"),
    ("벡터 검색(출처 이름 변환)", "새우두부 계란찜 만드는 재료", "ko", FakeStore([_hit("새우 두부 계란찜", src="cookrcp01", d=0.15)]),
     lambda r: any(s["source"] == "recipe" for s in r["sources"]), "cookrcp01 -> recipe"),
    ("벡터 검색(LLM 이 무관하다고 판단)", "고기가 안 들어간 시원한 국물 요리 알려줘", "ko", FakeStore([_hit("삼색소고기만두", d=0.97)], grade="NONE"),
     lambda r: r["status"] == "no_data", "의미 검색으로만 찾은 문서를 LLM 이 무관하다고 하면 근거 없음 처리"),
    ("이름 일치 시 이웃 메뉴 제외", "비빔밥이 뭐예요?", "ko", FakeStore([_hit("멍게비빔밥", d=0.82), _hit("채소비빔밥", d=0.9)]),
     lambda r: [s["menu_name"] for s in r["sources"]].count("멍게비빔밥") == 0 and r["dish"] == "비빔밥", "정확한 메뉴가 있으면 비슷한 이웃 메뉴는 문맥에서 뺌"),
    ("벡터 DB 오류 시 이름 검색만", "비빔밥이 뭐예요?", "ko", FakeStore(boom=True),
     lambda r: r["status"] in ("ok", "llm_fallback") and r["dish"] == "비빔밥", "DB가 죽어도 서비스는 답함"),
]

# ---- 이름 추출 검증(LLM 이 질문에 없는 메뉴를 지어내는 경우 차단) ----
EXTRACT_CHECKS = [
    ("지어낸 메뉴 차단", "불고기|불고기", "맵지 않은 메뉴 알려줘", None),
    ("질문 속 원문 표현이면 허용", "비빔밥|bibimbap", "what is bibimbap", "비빔밥"),
    ("형식이 틀리면 거부", "비빔밥", "비빔밥 뭐야", None),
    ("NONE", "NONE", "아무거나", None),
]

VEC_CASES = []
rows, passed = [], 0
for name, q, lang, opt, check_fn, expect in CASES:
    llm = None if opt.get("nollm") else FakeLLM(fail=opt.get("fail", False), intent_reply=opt.get("intent_reply"))
    try:
        r = graph.ask(q, lang, menu_name=opt.get("menu_name"), restrictions=opt.get("restrictions"), llm=llm, menu_items=opt.get("menu_items"))
        ok = bool(check_fn(r, llm or SimpleNamespace(calls=[])))
    except Exception as e:  # noqa: BLE001
        r, ok = {"status": f"EXC {type(e).__name__}", "intent": "-", "trace": [], "answer": str(e)}, False
    passed += ok
    rows.append((name, q or "(빈 입력)", lang, r.get("intent"), r.get("status"), " → ".join(r.get("trace") or []), expect, "PASS" if ok else "FAIL"))
    print(("PASS" if ok else "FAIL"), "|", name, "|", r.get("intent"), "|", r.get("status"))

for name, q, lang, store, check_fn, expect in VEC_CASES:
    rag_adapter.set_store(store)
    llm = FakeLLM(grade=getattr(store, "grade", "1,2,3,4,5"))
    try:
        r = graph.ask(q, lang, llm=llm)
        ok = bool(check_fn(r))
    except Exception as e:  # noqa: BLE001
        r, ok = {"status": f"EXC {type(e).__name__}", "intent": "-", "trace": [], "answer": str(e)}, False
    passed += ok
    rows.append((name, q, lang, r.get("intent"), r.get("status"), " → ".join(r.get("trace") or []), expect, "PASS" if ok else "FAIL"))
    print(("PASS" if ok else "FAIL"), "|", name, "|", r.get("intent"), "|", r.get("status"))
rag_adapter.set_store(None)
for name, out, q, want in EXTRACT_CHECKS:
    got = graph.parse_extraction(out, q)
    ok = got == want
    passed += ok
    rows.append((f"이름 추출 검증: {name}", q, "-", "extract", "ok" if ok else "bad", "parse_extraction", "질문에 없는 메뉴를 LLM 이 지어내면 버린다", "PASS" if ok else "FAIL"))
    print(("PASS" if ok else "FAIL"), "|", name)

class ShrimpLLM(FakeLLM):
    """근거에 없는 재료(새우)를 지어내는 LLM — 답변 검증 노드가 걸러내야 한다."""
    def invoke(self, messages):
        out = super().invoke(messages)
        if "[FAKE]" in out.content:
            return SimpleNamespace(content="이 음식에는 새우와 오징어가 들어갑니다.")
        return out


def _mem():
    llm = FakeLLM()
    graph.ask("김치찌개 설명해줘", "ko", llm=llm, thread_id="t1")
    r1 = graph.ask("그거 재료 알려줘", "ko", llm=llm, thread_id="t1")
    r2 = graph.ask("그거 재료 알려줘", "ko", llm=llm, thread_id="t2")
    return [("대화 기억: 같은 대화의 후속 질문", "그거 재료 알려줘", r1, r1["dish"] == "김치찌개" and r1["intent"] == "ingredients"),
            ("대화 기억: 다른 대화는 섞이지 않음", "그거 재료 알려줘", r2, r2["dish"] is None)]


def _verify():
    bad = graph.ask("김치찌개 설명해줘", "ko", llm=ShrimpLLM())
    good = graph.ask("김치찌개 설명해줘", "ko", llm=FakeLLM())
    return [("답변 검증: 근거에 없는 재료 차단", "김치찌개 설명해줘", bad, bad["status"] == "verify_fallback" and "새우" not in bad["answer"].split("[")[0]),
            ("답변 검증: 정상 답변은 통과", "김치찌개 설명해줘", good, good["status"] == "ok")]


INTENTS = [("비빔밥이 뭐야", "describe"), ("Tell me about bibimbap", "describe"), ("ビビンバってどんな料理", "describe"), ("什么是拌饭", "describe"),
           ("김치찌개에 뭐 들어가?", "ingredients"), ("이거 고기 들어있어?", "ingredients"), ("Does this have pork?", "ingredients"),
           ("Is it vegetarian?", "ingredients"), ("これは何が入っていますか", "ingredients"), ("里面有花生吗", "ingredients"),
           ("새우 알러지 있어요", "ingredients"), ("얼마나 매워요?", "spicy"), ("Is this dish hot?", "spicy"), ("这个辣吗", "spicy"),
           ("辛いですか", "spicy"), ("불고기 하나 주세요", "order"), ("I'd like to order two bibimbap", "order"), ("これを2つください", "order"),
           ("点一份拌饭", "order"), ("직원에게 어떻게 말해요", "order"), ("A와 B 뭐가 달라요", "compare"),
           ("What's the difference between kimchi jjigae and doenjang jjigae", "compare"), ("어떻게 먹는 거예요", "howto"),
           ("How should I eat this?", "howto"), ("쌈은 어떻게 싸 먹어요", "howto"), ("근처 한식당 추천해줘", "out_of_scope"),
           ("Where is the nearest restaurant", "out_of_scope")]
EXCL_CASES = [("고기가 안 들어간 국", ["고기"]), ("Soup without meat", ["고기"]), ("계란 없는 메뉴", ["달걀"]), ("비빔밥 재료", [])]
VERIFY_CASES = [("영어: 근거에 없는 재료", "It contains pork, tofu and shrimp.", ["shrimp"]), ("영어: 근거 안의 재료", "It contains pork and tofu.", []),
                ("일본어: 근거에 없는 재료", "エビと豚肉が入っています", ["エビ"]), ("한글 표기가 다른 같은 재료(닭/닭고기)", "닭고기가 들어갑니다", [])]


def _extra2():
    from src.langgraph_core.check import exclusions, lacks_all
    from src.langgraph_core.verify import unsupported
    res = []
    bad = [(q, e, graph.classify_intent(q)) for q, e in INTENTS if graph.classify_intent(q) != e]
    res.append((f"의도 분류 {len(INTENTS) - len(bad)}/{len(INTENTS)} (다국어 변형 표현)", "-", {"intent": "classify", "status": "ok" if not bad else str(bad)[:80], "trace": []}, not bad))
    for q, want in EXCL_CASES:
        got = exclusions(q)
        res.append((f"조건 검색 파싱: {q}", q, {"intent": "excl", "status": str(got[:2]), "trace": []}, (bool(got) and want[0] in got) if want else not got))
    m_no, m_yes = data.find("김치찌개"), data.find("비빔밥")
    res.append(("조건 검색: 재료 정보 없으면 '없음'으로 보지 않음", "-", {"intent": "excl", "status": "-", "trace": []},
                not lacks_all(data.find(NO_ING), ["고기"]) and not lacks_all(m_no, ["돼지고기"])))
    D = [{"text": "김치찌개 돼지고기 두부 김치 닭"}]
    for name, ans, want in VERIFY_CASES:
        got = unsupported(ans, D)
        res.append((f"답변 검증(다국어): {name}", ans, {"intent": "verify", "status": str(got), "trace": []}, got == want))
    return res


EXTRA_N = 0
for name, q, r, ok in _mem() + _verify() + _extra2():
    EXTRA_N += 1
    passed += ok
    rows.append((name, q, "ko", r.get("intent"), r.get("status"), " → ".join(r.get("trace") or []), "대화 기억·답변 검증", "PASS" if ok else "FAIL"))
    print(("PASS" if ok else "FAIL"), "|", name)

md = ["# LangGraph 기능 테스트 결과 (가짜 LLM)", "",
      "- 목적: 의도 분기, 근거 없을 때의 '확인 불가' 처리, 알레르기·주문 문장의 코드 생성, 오류 시 대체 답변을 검증한다.",
      "- LLM은 호출하지 않고 가짜 LLM으로 흐름만 확인했다(실제 모델 답변 품질은 별도 검증 필요).", "",
      f"결과: **{passed}/{(len(CASES) + len(VEC_CASES) + len(EXTRACT_CHECKS) + EXTRA_N)} 통과**", "",
      "| # | 케이스 | 질문 | 언어 | 의도 | 상태 | 거친 노드 | 기대 | 결과 |", "|---|---|---|---|---|---|---|---|---|"]
for i, r in enumerate(rows, 1):
    md.append(f"| {i} | " + " | ".join(str(x).replace("|", "/") for x in r[:6]) + f" | {r[6]} | {r[7]} |")
(ROOT / "docs/langgraph/테스트결과_LangGraph.md").write_text("\n".join(md), encoding="utf-8")
(ROOT / "docs/langgraph/workflow.md").write_text("# LangGraph 워크플로우\n\n```mermaid\n" + graph.mermaid() + "\n```\n", encoding="utf-8")
print(f"\n{passed}/{(len(CASES) + len(VEC_CASES) + len(EXTRACT_CHECKS) + EXTRA_N)} 통과 -> docs/langgraph/테스트결과_LangGraph.md, docs/langgraph/workflow.md")
