import pytest
from examples.mock_services import FakePipeline, FakeLLM
from src.graph import Services


@pytest.fixture
def components():
    from examples.mock_services import FakeLLM as BackendFakeLLM
    pipeline, llm = FakePipeline(), BackendFakeLLM()
    return pipeline, llm, Services(pipeline=pipeline, llm=llm)

"""테스트 공용 도구.

API 키·네트워크·실제 자료 없이 전체 흐름을 검증한다.
  - 자료 : 실제 CSV 와 열 구성이 같은, 테스트용으로 지어낸 작은 CSV (설명 문장도 지어낸 것)
  - 엔진 : 정해진 결과를 돌려주는 FakeReader, 정해진 글자를 돌려주는 FakeLLM
  - 사진 : 메모리에서 만든 단색 그림

팀의 실제 CSV 가 data/preprocessed 에 있으면 tests/test_real_data.py 가 그것으로도 검사한다 (없으면 건너뜀).
"""


import csv
import io
import json
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage
from PIL import Image

from menuvision.catalog import Catalog
from menuvision.matcher import Matcher
from menuvision.pipeline import MenuVision
from menuvision.reader import ReadOutput
from menuvision.schema import ReadItem
from menuvision.settings import get_settings

ENV_NAMES = (
    "VISION_ENGINE", "VISION_MODEL", "VISION_DATA_DIR", "VISION_MAX_IMAGE_SIDE", "VISION_MAX_IMAGE_MB",
    "VISION_TYPO_THRESHOLD", "VISION_MAX_CANDIDATES", "VISION_REQUEST_TIMEOUT",
)  # fmt: skip

# ── 테스트용 자료 (지어낸 것) ────────────────────────────────
MENU800_COLUMNS = ["no", "category", "ko_name", "roman", "ko_desc", "en_name", "en_desc", "ja_name", "ja_desc",
                   "zh_s_name", "zh_s_desc", "zh_t_name", "zh_t_desc"]  # fmt: skip
MENU800 = [  # (번호, 분류, 한국어 이름, 로마자, 영어 이름)
    ("001", "찌개 [Jjigae]", "김치찌개", "Kimchijjigae", "Kimchi Stew"),
    ("002", "찌개 [Jjigae]", "된장찌개", "Doenjangjjigae", "Soybean Paste Stew"),
    ("003", "탕 [Tang]", "삼계탕", "Samgyetang", "Ginseng Chicken Soup"),
    ("004", "밥 [Bap]", "비빔밥", "Bibimbap", "Bibimbap"),
    ("005", "밥 [Bap]", "전주비빔밥", "Jeonjubibimbap", "Jeonju Bibimbap"),
    ("006", "밥 [Bap]", "진주비빔밥", "Jinjubibimbap", "Jinju Bibimbap"),
    ("007", "구이 [Gui]", "불고기", "Bulgogi", "Bulgogi"),
    ("008", "찜 [Jjim]", "보쌈", "Bossam", "Napa Wraps with Pork"),
    ("009", "찜 [Jjim]", "족발", "Jokbal", "Braised Pigs' Feet"),
    ("010", "탕 [Tang]", "닭볶음탕", "Dakbokkeumtang", "Braised Spicy Chicken"),
    ("011", "국 [Guk]", "순댓국", "Sundaetguk", "Blood Sausage Soup"),
    ("012", "국 [Guk]", "만둣국", "Mandutguk", "Dumpling Soup"),
    ("013", "탕 [Tang]", "곰탕", "Gomtang", "Beef Bone Soup"),
    ("014", "탕 [Tang]", "콩탕", "Kongtang", "Soybean Soup"),
    ("015", "장 [Jang]", "간장", "Ganjang", "Soy Sauce"),
    ("016", "면 [Myeon]", "막국수", "Makguksu", "Buckwheat Noodles"),
    ("017", "전 [Jeon]", "해물파전", "Haemulpajeon", "Seafood and Green Onion Pancake"),
    ("018", "밥 [Bap]", "밥", "Bap", "Steamed Rice"),
    ("019", "구이 [Gui]", "LA갈비", "LA Galbi", "LA-style Grilled Beef Ribs"),
    ("020", "면 [Myeon]", "칼국수", "Kalguksu", "Noodle Soup"),
    ("021", "숙채 [Sukchae]", "잡채", "Japchae", "Stir-fried Glass Noodles and Vegetables"),
    ("022", "구이 [Gui]", "조기구이", "Jogigui", "Grilled Yellow Croaker"),
    ("023", "구이 [Gui]", "조개구이", "Jogaegui", "Grilled Clams"),
]
AIHUB_COLUMNS = ["food_type", "food_subtype", "food_name_ko", "food_name_roman", "food_name_en", "food_name_ja",
                 "food_name_zh_cn", "food_name_zh_tw", "ingredients_ko", "ingredients_en", "ingredients_ja",
                 "ingredients_zh_cn", "ingredients_zh_tw", "allergens", "spicy_level", "source_url", "rag_text"]  # fmt: skip
AIHUB = [  # (세부 분류, 이름, 영어 이름, 식재료, 알레르기 식재료, 맵기)
    ("찌개", "김치찌개", "Kimchi Jjigae", ["김치", "돼지고기"], ["돼지고기"], ""),
    ("찌개", "김치찌개", "Kimchi Jjigae", ["김치", "두부"], ["콩"], "2"),
    ("찌개", "김치찌개", "Kimchi Jjigae", ["김치"], [], ""),
    ("탕", "오뎅탕", "Fish Cake Soup", ["어묵"], ["밀"], ""),
    ("탕", "오뎅탕", "Fish Cake Soup", ["어묵", "무"], [], ""),
    ("탕", "닭도리탕", "Spicy Braised Chicken", ["닭고기"], ["닭고기"], "3"),
    ("밥", "공기밥", "Steamed Rice", ["쌀"], [], ""),
    ("밥", "공기밥", "Steamed Rice", ["쌀"], [], ""),
    ("면", "라면", "Ramyeon", ["밀가루"], ["밀"], ""),
    ("면", "라면", "Ramyeon", ["밀가루", "계란"], ["밀", "계란"], ""),
    ("기타", "돼지보쌈+어리굴젓", "Pork Bossam + Salted Oysters", ["돼지고기", "굴"], ["돼지고기", "굴"], ""),
    ("면", "막국수(물/비빔)", "Makguksu (Cold/Spicy)", ["메밀"], ["메밀"], ""),
    ("기타", "10개", "10 pieces", [], [], ""),
    ("국", "순대국", "Sundae Soup", ["순대"], ["돼지고기"], ""),
    ("국", "순대국", "Sundae Soup", ["순대"], [], ""),
    ("구이/적", "우삼겹", "Beef Brisket", ["쇠고기"], ["쇠고기"], ""),
    ("구이/적", "우삼겹", "Beef Brisket", ["쇠고기"], ["쇠고기"], ""),
    ("기타", "한번만나온세트", "One-off Set", [], [], ""),
]
RECIPE_COLUMNS = ["source_row_id", "RCP_PARTS_DTLS", "RCP_WAY2", "RCP_SEQ", "INFO_NA", "INFO_PRO", "INFO_FAT",
                  "HASH_TAG", "RCP_PAT2", "ATT_FILE_NO_MAIN", "INFO_CAR", "RCP_NA_TIP", "INFO_ENG", "RCP_NM",
                  "cooking_steps"]  # fmt: skip
RECIPES = [("9001", "김치찌개", "국&찌개"), ("9002", "테스트 두부 조림", "반찬"), ("9003", "김치 찌개", "국&찌개")]


def _write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in columns})


def write_test_data(folder: Path, sources: tuple[str, ...] = ("menu800", "aihub", "recipe")) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    if "menu800" in sources:
        rows = []
        for no, category, ko, roman, en in MENU800:
            row = {"no": no, "category": category, "ko_name": ko, "roman": roman, "en_name": en,
                   "ko_desc": f"테스트용 설명: {ko}", "en_desc": f"Test description of {en}.",
                   "ja_name": f"JA-{roman}", "ja_desc": f"テスト説明 {roman}",
                   "zh_s_name": f"ZHS-{roman}", "zh_s_desc": f"测试说明 {roman}",
                   "zh_t_name": f"ZHT-{roman}", "zh_t_desc": f"測試說明 {roman}"}  # fmt: skip
            rows.append(row)
        _write_csv(folder / "menu800.csv", MENU800_COLUMNS, rows)
    if "aihub" in sources:
        rows = []
        for subtype, ko, en, ingredients, allergens, spicy in AIHUB:
            rows.append({
                "food_type": "한식", "food_subtype": subtype, "food_name_ko": ko, "food_name_roman": "roman",
                "food_name_en": en, "food_name_ja": f"JA-{en}", "food_name_zh_cn": f"ZHS-{en}",
                "food_name_zh_tw": f"ZHT-{en}",
                "ingredients_ko": json.dumps(ingredients, ensure_ascii=False) if ingredients else "",
                "allergens": json.dumps(allergens, ensure_ascii=False) if allergens else "",
                "spicy_level": spicy, "source_url": "https://example.org/aihub", "rag_text": f"한국어 메뉴명: {ko}",
            })  # fmt: skip
        _write_csv(folder / "aihub_menu_korean_clean.csv", AIHUB_COLUMNS, rows)
    if "recipe" in sources:
        rows = [{"RCP_SEQ": seq, "RCP_NM": name, "RCP_PAT2": category} for seq, name, category in RECIPES]
        _write_csv(folder / "COOKRCP01_preprocessed.csv", RECIPE_COLUMNS, rows)
    return folder


# ── 가짜 엔진 ────────────────────────────────────────────────
class FakeReader:
    """정해진 메뉴 줄을 돌려주는 엔진."""

    name = "fake"
    model = "fake-model"

    def __init__(self, items: list[ReadItem] | None = None, is_menu: bool = True, error: Exception | None = None):
        self.items = items if items is not None else [
            ReadItem("김치찌게", "8.0", section="식사"),
            ReadItem("닭도리탕 (중)", "30,000", section="안주", note="2인 이상"),
            ReadItem("삼게탕", "17,000", unclear=True),
            ReadItem("족발+보쌈", "45,000"),
            ReadItem("소주", "5,000"),
            ReadItem("모르는요리", "9,000"),
        ]  # fmt: skip
        self.is_menu = is_menu
        self.error = error
        self.calls = 0
        self.last_image = None

    def read(self, image) -> ReadOutput:
        self.calls += 1
        self.last_image = image
        if self.error:
            raise self.error
        return ReadOutput(items=list(self.items), is_menu=self.is_menu)


class FakeLLM:
    """정해진 글자를 순서대로 돌려주는 LLM. 받은 메시지를 기록한다."""

    def __init__(self, replies: list, as_blocks: bool = False):
        self.replies = list(replies)
        self.as_blocks = as_blocks
        self.calls: list[list] = []

    def invoke(self, messages):
        self.calls.append(messages)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        if self.as_blocks:  # 응답이 블록 목록으로 오는 모델 흉내
            return AIMessage(content=[{"type": "text", "text": reply}])
        return AIMessage(content=reply)


def make_image(size=(800, 600), color="white", mode="RGB") -> Image.Image:
    return Image.new(mode, size, color)


def image_bytes(size=(800, 600), fmt="JPEG", **save_kwargs) -> bytes:
    buffer = io.BytesIO()
    make_image(size).save(buffer, format=fmt, **save_kwargs)
    return buffer.getvalue()


# ── 픽스처 ───────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def no_photos(tmp_path, monkeypatch):
    """테스트는 이 PC 의 web/photos 에 무엇이 있든 같은 결과를 내야 한다. 빈 사진 폴더로 바꿔 끼운다."""
    from menuvision import service
    from menuvision.photos import PhotoIndex

    index = PhotoIndex(tmp_path / "photos")
    monkeypatch.setattr(service, "PHOTOS", index)
    return index


@pytest.fixture
def data_dir(tmp_path) -> Path:
    return write_test_data(tmp_path / "processed")


@pytest.fixture
def settings(data_dir, monkeypatch):
    """테스트용 자료 폴더를 쓰는 기본 설정. 개발자 PC 의 .env 값에 영향받지 않게 환경 변수를 비운다."""
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VISION_DATA_DIR", str(data_dir))
    return get_settings()


@pytest.fixture
def catalog(data_dir) -> Catalog:
    return Catalog.load(data_dir)


@pytest.fixture
def matcher(catalog) -> Matcher:
    return Matcher(catalog)


@pytest.fixture
def reader() -> FakeReader:
    return FakeReader()


@pytest.fixture
def vision(reader, catalog, settings) -> MenuVision:
    return MenuVision(reader, catalog, settings)


@pytest.fixture
def photo(tmp_path) -> Path:
    path = tmp_path / "menu.jpg"
    path.write_bytes(image_bytes())
    return path
