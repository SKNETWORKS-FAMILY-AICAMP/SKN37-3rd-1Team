"""LangGraph 코어의 기능별 단위 테스트(가짜 LLM, 외부 호출 없음). 스크립트(langgraph_unit.py)를 실행해 전부 통과해야 한다."""
import re
import runpy
from pathlib import Path


def test_core_unit_suite(capsys):
    runpy.run_path(str(Path(__file__).with_name("langgraph_unit.py")), run_name="__main__")
    out = capsys.readouterr().out
    assert "FAIL" not in out
    done = re.search(r"(\d+)/(\d+) 통과", out)
    assert done and done.group(1) == done.group(2) and int(done.group(2)) >= 50
