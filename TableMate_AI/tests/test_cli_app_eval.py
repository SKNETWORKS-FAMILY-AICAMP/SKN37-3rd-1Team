"""명령줄 도구, 시연 화면, 인식 평가 테스트."""
import json
from pathlib import Path

import pytest
import streamlit as st
import yaml
from streamlit.testing.v1 import AppTest

from menuvision import cli, pipeline
from menuvision.evaluation import load_labels, run_eval, score_photo
from menuvision.reader import ReaderError
from menuvision.settings import ROOT, ConfigError
from tests.conftest import FakeReader, image_bytes

APP = str(ROOT / "app_vision.py")
SAMPLE_CHOICE = "샘플 메뉴판 · Sample"


@pytest.fixture(autouse=True)
def clear_streamlit_cache():
    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


@pytest.fixture
def fake_engine(settings, monkeypatch):
    """.env 설정대로 엔진을 만드는 자리에 가짜 엔진을 끼운다 (명령줄·화면 공통)."""
    reader = FakeReader()
    monkeypatch.setattr(pipeline, "get_reader", lambda _settings: reader)
    return reader


# ── 명령줄 ───────────────────────────────────────────────────
def test_cli_catalog_shows_what_was_loaded(settings, capsys):
    assert cli.main(["catalog"]) == 0
    out = capsys.readouterr().out
    assert "menu800: menu800.csv (23행 → 이름 23개)" in out
    assert "aihub: 요리 이름이 아니라서 넣지 않은 행 1개" in out


def test_cli_match_needs_no_api_key(settings, monkeypatch, capsys):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert cli.main(["match", "김치찌게", "삼게탕", "처음보는요리", "--lang", "ja"]) == 0
    out = capsys.readouterr().out
    assert "✔ 김치찌게" in out and "→ 김치찌개 = JA-Kimchijjigae  [표기만 다른 같은 이름" in out
    assert "? 삼게탕" in out and "확인 필요" in out
    assert "· 처음보는요리" in out
    assert "기록된 알레르기 식재료(메뉴판 3건 중): 돼지고기 1건, 콩 1건" in out


def test_cli_read_prints_sections_prices_and_status(fake_engine, photo, capsys):
    assert cli.main(["read", str(photo)]) == 0
    out = capsys.readouterr().out
    assert "[fake · fake-model]" in out and "6줄: 자료와 연결 3, 확인 필요 1, 자료 없음 2" in out
    assert "[식사]" in out and "✔ 김치찌게  —  8,000원" in out
    assert "닭도리탕 (중)  —  30,000원 선택: 중 (2인 이상)" in out
    assert "? 삼게탕  —  17,000원 [잘 안 보임]" in out
    assert "· 소주  —  5,000원 [음료·주류]" in out


def test_cli_read_json_is_machine_readable(fake_engine, photo, capsys):
    assert cli.main(["read", str(photo), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["counts"]["total"] == 6 and data["entries"][0]["text"] == "김치찌게"


def test_cli_engine_option_overrides_env(settings, photo, monkeypatch, capsys):
    seen = {}

    def fake_get_reader(used_settings):
        seen["engine"] = used_settings.engine
        return FakeReader()

    monkeypatch.setattr(pipeline, "get_reader", fake_get_reader)
    assert cli.main(["read", str(photo), "--engine", "easyocr"]) == 0
    assert seen["engine"] == "easyocr"


@pytest.mark.parametrize(
    "make_argv, message",
    [
        (lambda tmp: ["read", str(tmp / "none.jpg")], "사진 파일을 찾을 수 없습니다"),
        (lambda tmp: ["eval", "--labels", str(tmp / "none.yaml")], "정답 파일이 없습니다"),
    ],
)
def test_cli_errors_are_one_line_messages(fake_engine, tmp_path, capsys, make_argv, message):
    assert cli.main(make_argv(tmp_path)) == 1
    err = capsys.readouterr().err
    assert err.startswith("오류:") and message in err and "Traceback" not in err


def test_cli_without_api_key_explains_env_file(settings, photo, monkeypatch, capsys):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert cli.main(["read", str(photo)]) == 1
    err = capsys.readouterr().err
    assert "OPENAI_API_KEY" in err and ".env" in err


def test_cli_without_data_tells_where_to_put_files(settings, monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("VISION_DATA_DIR", str(tmp_path / "nothing"))
    assert cli.main(["catalog"]) == 1
    assert "전처리된 CSV 를 넣어 주세요" in capsys.readouterr().err


# ── 인식 평가 ────────────────────────────────────────────────
@pytest.fixture
def labelled(tmp_path) -> Path:
    (tmp_path / "photos").mkdir()
    (tmp_path / "photos" / "a.jpg").write_bytes(image_bytes())
    labels = {"photos": [{"file": "photos/a.jpg", "note": "테스트 사진", "items": [
        {"name": "김치찌게", "price": 8000},
        {"name": "닭도리탕 (중)", "price": "30,000"},
        {"name": "삼계탕", "price": 17000},  # 엔진은 '삼게탕'으로 읽는다 → 놓친 메뉴
        {"name": "족발 + 보쌈", "price": 40000},  # 엔진은 45,000 으로 읽는다 → 가격 다름
        {"name": "소주"},
    ]}]}  # fmt: skip
    path = tmp_path / "labels.yaml"
    path.write_text(yaml.safe_dump(labels, allow_unicode=True), encoding="utf-8")
    return path


def test_scores_compare_names_exactly_as_written(vision, photo):
    expected = [{"name": "김치찌게", "price": 8000}, {"name": "삼계탕", "price": 17000}, {"name": "족발+보쌈", "price": "40,000"}]
    score = score_photo(expected, vision.read(photo))
    assert (score["expected"], score["read"], score["name_hit"]) == (3, 6, 2)
    assert score["missed"] == ["삼계탕"]  # '삼게탕'으로 읽은 것은 맞힌 것으로 치지 않는다
    assert "삼게탕" in score["extra"] and "소주" in score["extra"]
    assert (score["price_total"], score["price_ok"]) == (2, 1)
    assert score["price_wrong"] == ["족발+보쌈: 정답 40,000 / 읽음 45,000"]
    assert (score["dish_lines"], score["linked"], score["check"], score["unknown"]) == (5, 3, 1, 1)


def test_eval_report_has_metrics_and_mistakes(vision, labelled, tmp_path):
    summary = run_eval(vision, labelled, tmp_path / "results")
    assert summary["failed"] == 0 and summary["total"]["name_hit"] == 4
    report = Path(summary["report_path"]).read_text(encoding="utf-8")
    assert "엔진: `fake` / 모델: `fake-model`" in report
    assert "| 이름 재현율 | 80% (4/5) |" in report and "| 이름 정밀도 | 67% (4/6) |" in report
    assert "| 가격 정확도 | 67% (2/3) |" in report
    assert "| photos/a.jpg | 5 | 6 | 4 | 2/3 | 3 / 1 / 1 |" in report and "테스트 사진" in report
    assert "- 놓친 메뉴: 삼계탕" in report and "- 정답에 없는 줄: 삼게탕, 모르는요리" in report
    assert "- 가격 다름 — 족발 + 보쌈: 정답 40,000 / 읽음 45,000" in report


def test_eval_counts_photos_that_could_not_be_read(vision, labelled, tmp_path):
    (labelled.parent / "photos" / "a.jpg").write_bytes(b"broken")
    summary = run_eval(vision, labelled, tmp_path / "results")
    assert summary["failed"] == 1
    assert "읽기 실패: 사진으로 읽을 수 없는 파일" in Path(summary["report_path"]).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "body, message",
    [
        ("photos: []", "photos 목록"),
        ("photos:\n  - file: a.jpg", "file 과 items"),
        ("photos:\n  - file: a.jpg\n    items:\n      - {price: 1000}", "name 이 없는"),
        ("photos: [unclosed", "문법 오류"),
    ],
)
def test_bad_label_files_are_explained(tmp_path, body, message):
    path = tmp_path / "labels.yaml"
    path.write_text(body, encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_labels(path)


def test_cli_eval_runs_and_reports(fake_engine, labelled, tmp_path, capsys):
    assert cli.main(["eval", "--labels", str(labelled), "--out", str(tmp_path / "results")]) == 0
    out = capsys.readouterr().out
    assert "photos/a.jpg: 정답 5 / 읽음 6 / 이름 맞힘 4 / 가격 맞힘 2/3" in out
    assert "이름 재현율 80%, 이름 정밀도 67%" in out


def test_bundled_samples_and_labels_are_consistent():
    photos = load_labels(ROOT / "samples" / "labels.yaml")
    assert len(photos) == 3 and sum(len(p["items"]) for p in photos) == 27
    for photo in photos:
        assert (ROOT / "samples" / photo["file"]).is_file(), photo["file"]


# ── 시연 화면 ────────────────────────────────────────────────
def run_sample(at: AppTest) -> AppTest:
    at.radio[0].set_value(SAMPLE_CHOICE).run()
    at.button[0].click().run()
    return at


def test_app_shows_setup_guide_when_data_is_missing(settings, monkeypatch, tmp_path):
    monkeypatch.setenv("VISION_DATA_DIR", str(tmp_path / "nothing"))
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert "설정 오류" in at.error[0].value and "data/preprocessed" in at.info[0].value
    assert len(at.button) == 0


def test_app_read_button_waits_for_a_photo(fake_engine):
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert at.button[0].disabled  # 사진을 고르기 전에는 누를 수 없다
    assert "메뉴 이름 31개" in at.sidebar.success[0].value
    assert "사진은 저장하지 않습니다" in at.sidebar.caption[-2].value
    assert "streamlit run app.py" in at.sidebar.caption[-1].value  # 관광객용 화면이 어디인지 알려 준다


def test_app_reads_a_sample_and_lists_every_line(fake_engine):
    at = run_sample(AppTest.from_file(APP, default_timeout=30).run())
    assert not at.exception
    assert [m.value for m in at.metric] == ["6", "3", "1", "2"]
    labels = [e.label for e in at.expander]
    assert labels[0] == "✅ 김치찌게  ·  8,000원  ·  → Kimchi Stew"
    assert "🔎 삼게탕  ·  17,000원  ·  → Ginseng Chicken Soup ?" in labels  # 확인이 필요한 후보에는 물음표
    assert "▫️ 모르는요리  ·  9,000원" in labels
    assert any("아래 요리가 맞는지 확인해 주세요" in w.value for w in at.warning)
    assert fake_engine.calls == 1 and fake_engine.last_image.name.startswith("sample_menu_")


def test_app_language_choice_changes_names(fake_engine):
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.sidebar.selectbox[0].set_value("ja").run()
    run_sample(at)
    assert not at.exception
    assert at.expander[0].label == "✅ 김치찌게  ·  8,000원  ·  → JA-Kimchijjigae"


def test_app_user_can_fix_a_misread_name(fake_engine):
    at = run_sample(AppTest.from_file(APP, default_timeout=30).run())
    at.text_input(key="fix_5").set_value("비빔밥").run()
    at.button(key="refind_5").click().run()
    assert not at.exception
    assert at.expander[5].label == "✅ 비빔밥  ·  9,000원  ·  → Bibimbap"  # 가격은 그대로 두고 요리만 다시 찾는다
    assert [m.value for m in at.metric] == ["6", "4", "1", "1"]
    assert fake_engine.calls == 1  # 사진을 다시 읽지 않는다


def test_app_shows_reader_problems_as_messages(settings, monkeypatch):
    reader = FakeReader(error=ReaderError("메뉴판을 읽는 모델을 부르지 못했습니다."))
    monkeypatch.setattr(pipeline, "get_reader", lambda _settings: reader)
    at = run_sample(AppTest.from_file(APP, default_timeout=30).run())
    assert not at.exception
    assert at.error[0].value == "메뉴판을 읽는 모델을 부르지 못했습니다."
    assert len(at.metric) == 0


def test_app_photo_without_menu(settings, monkeypatch):
    reader = FakeReader([], is_menu=False)
    monkeypatch.setattr(pipeline, "get_reader", lambda _settings: reader)
    at = run_sample(AppTest.from_file(APP, default_timeout=30).run())
    assert not at.exception
    assert [m.value for m in at.metric] == ["0", "0", "0", "0"]
    assert "사진에서 메뉴를 찾지 못했습니다" in at.warning[0].value
