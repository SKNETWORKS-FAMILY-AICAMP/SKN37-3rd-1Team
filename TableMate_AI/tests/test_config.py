"""설정·보안·문서 일관성 테스트."""
import re
from importlib.metadata import version

import pytest

from menuvision.settings import ROOT, ConfigError, get_settings, require_api_key
from tests.conftest import ENV_NAMES


# ── 설정 ─────────────────────────────────────────────────────
def test_defaults(settings, data_dir):
    assert (settings.engine, settings.vision_model) == ("llm", "openai:gpt-6-luna")
    assert (settings.max_image_side, settings.max_image_mb) == (1600, 15.0)
    assert (settings.typo_threshold, settings.max_candidates, settings.request_timeout) == (0.85, 3, 60.0)
    assert settings.data_dir == data_dir


def test_default_data_folder_is_inside_the_project(monkeypatch):
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    assert get_settings().data_dir == ROOT / "data" / "preprocessed"
    monkeypatch.setenv("VISION_DATA_DIR", "")  # .env.example 처럼 값을 비워 둔 경우
    assert get_settings().data_dir == ROOT / "data" / "preprocessed"


def test_env_example_matches_code_defaults(settings):
    example = dict(
        line.split("=", 1)
        for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#") and "=" in line
    )
    assert example["VISION_ENGINE"] == settings.engine
    assert example["VISION_MODEL"] == settings.vision_model
    assert int(example["VISION_MAX_IMAGE_SIDE"]) == settings.max_image_side
    assert float(example["VISION_MAX_IMAGE_MB"]) == settings.max_image_mb
    assert float(example["VISION_TYPO_THRESHOLD"]) == settings.typo_threshold
    assert int(example["VISION_MAX_CANDIDATES"]) == settings.max_candidates
    assert float(example["VISION_REQUEST_TIMEOUT"]) == settings.request_timeout
    assert example["OPENAI_API_KEY"] == "" and example["VISION_DATA_DIR"] == ""


@pytest.mark.parametrize(
    "name, value",
    [
        ("VISION_ENGINE", "tesseract"),
        ("VISION_MAX_IMAGE_SIDE", "abc"),
        ("VISION_MAX_IMAGE_SIDE", "10"),
        ("VISION_TYPO_THRESHOLD", "1.5"),
        ("VISION_MAX_CANDIDATES", "0"),
        ("VISION_REQUEST_TIMEOUT", "0"),
    ],
)
def test_invalid_settings_name_the_variable(settings, monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ConfigError, match=name):
        get_settings()


def test_api_key_check_depends_on_the_provider(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ConfigError, match="OPENAI_API_KEY"):
        require_api_key("openai:any-model")
    require_api_key("ollama:llava")  # 키가 필요 없는 제공자는 통과


# ── 보안 ─────────────────────────────────────────────────────
SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{30,}"),
    re.compile(r"serviceKey=[A-Za-z0-9%+/=]{20,}", re.IGNORECASE),
    re.compile(r"foodsafetykorea\.go\.kr/api/(?!sample\b)[A-Za-z0-9]{16,}/"),
]
TEXT_SUFFIXES = {".py", ".yaml", ".yml", ".md", ".txt", ".toml", ".json", ".example", ".ini", ".html", ".js", ".css", ""}
SKIP_DIRS = {"data", ".git", "venv", ".venv", "env", "site-packages", "__pycache__", ".pytest_cache", "results", "photos"}


def _repo_files():
    for path in ROOT.rglob("*"):
        if not path.is_file() or SKIP_DIRS & set(path.relative_to(ROOT).parts) or path.name == ".env":
            continue
        yield path


def test_no_hardcoded_secrets_in_repo():
    for path in _repo_files():
        if path.suffix not in TEXT_SUFFIXES:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in SECRET_PATTERNS:
            assert not pattern.search(text), f"{path.relative_to(ROOT)} 에 API 키로 보이는 문자열이 있습니다"


def test_secrets_data_and_real_photos_are_gitignored():
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    for entry in (".env", "data/vectorstore/", "eval/photos/"):
        assert entry in gitignore, entry


def test_team_data_files_are_not_bundled_with_the_code():
    """전처리된 CSV(특히 AI Hub 자료)는 코드와 함께 배포하지 않는다. 테스트 자료는 코드에서 만들어 쓴다."""
    bundled = [p.relative_to(ROOT).as_posix() for p in _repo_files() if p.suffix in {".csv", ".jsonl", ".xlsx", ".zip"}]
    assert bundled == []


# ── 문서와 코드의 일관성 ─────────────────────────────────────
def _requirements(name="requirements.txt") -> dict[str, str]:
    pins = {}
    for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            assert "==" in line, f"버전을 고정하지 않은 패키지: {line}"
            package, pinned = line.split("==")
            pins[package] = pinned
    return pins


def test_installed_versions_match_requirements():
    for name, pinned in _requirements().items():
        assert version(name) == pinned, f"{name}: 설치 {version(name)} / 고정 {pinned}"
    assert list(_requirements("requirements-ocr.txt")) == ["easyocr"]


def test_doc_lists_the_same_versions_as_requirements():
    doc = (ROOT / "docs" / "vision.md").read_text(encoding="utf-8")
    pins = {**_requirements(), **_requirements("requirements-ocr.txt")}
    for name, pinned in pins.items():
        assert re.search(rf"{re.escape(name)}\s*\|\s*{re.escape(pinned)}\b", doc), f"{name}=={pinned} 이 문서에 없습니다"


def test_docs_mention_every_command_and_setting():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for command in ("catalog", "match", "read", "eval"):
        assert f"menuvision.cli {command}" in readme, command
    docs = readme + (ROOT / "docs" / "vision.md").read_text(encoding="utf-8")
    for name in ENV_NAMES + ("OPENAI_API_KEY",):
        assert name in docs, name
    for relation in ("exact", "alias", "set", "addon", "typo", "variant", "related"):
        assert f"`{relation}`" in docs, relation


def test_screen_is_documented():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    web_doc = (ROOT / "docs" / "web.md").read_text(encoding="utf-8")
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    for command in ("streamlit run app.py", "python -m menuvision.server", "python tools/build_web.py", "python tools/check_web.py"):
        assert command in readme and command in web_doc, command
    assert "CHAT" in web_doc and "CHAT" in (ROOT / "app.py").read_text(encoding="utf-8")
    for name, default in (("VISION_HOST", "127.0.0.1"), ("VISION_PORT", "8000")):
        assert f"{name}={default}" in example and name in web_doc and name in (ROOT / "docs" / "vision.md").read_text(encoding="utf-8")
    for route in ("/api/health", "/api/menu/read", "/api/menu/match", "/api/chat"):
        assert route in web_doc, route
    for language in ("한국어", "English", "日本語", "简体中文", "繁體中文", "Tiếng Việt", "ไทย", "Bahasa Indonesia"):
        assert language in web_doc, language


def test_readme_and_doc_show_the_same_diagram():
    def diagram(path):
        text = (ROOT / path).read_text(encoding="utf-8")
        return re.search(r"```mermaid\n(.*?)```", text, re.S).group(1)

    assert diagram("README.md") == diagram("docs/vision.md")
