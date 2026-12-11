"""메뉴 자료 색인 — 팀이 전처리한 CSV 세 개를 '메뉴 이름 → 정보'로 찾을 수 있게 묶는다.

| 자료 | 파일 (data/preprocessed) | 무엇을 주는가 |
|---|---|---|
| 한식진흥원 외국어표기 800선 | menu800*.csv | 표준 메뉴 이름, 5개 언어 이름·설명, 분류 |
| AI Hub 관광 음식메뉴판 | aihub_menu_korean*.csv | 실제 메뉴판에 쓰인 이름, 기록된 식재료·알레르기 식재료 |
| 식약처 조리식품 레시피 | COOKRCP01_preprocessed*.csv | 같은 이름의 레시피 번호 (재료·만드는 법은 RAG 가 찾는다) |

같은 요리가 여러 표기로 나오므로(순대국/순댓국, 돈까스/돈가스) 표기를 통일한 키로 묶는다.
"""
from __future__ import annotations

import csv
import json
import logging
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .normalize import AliasRules, hangul_count, is_quantity_only, load_alias_rules, nfc, normalize_key, to_jamo
from .settings import ConfigError

logger = logging.getLogger(__name__)

SOURCES = {
    "menu800": {
        "pattern": "menu800*.csv",
        "label": "한식진흥원 한식메뉴 외국어표기 길라잡이 800선",
        "required": ["no", "category", "ko_name", "en_name", "en_desc"],
    },
    "aihub": {
        "pattern": "aihub_menu_korean*.csv",
        "label": "AI Hub 관광 음식메뉴판 데이터",
        "required": ["food_name_ko", "food_type", "ingredients_ko", "allergens"],
    },
    "recipe": {
        "pattern": "COOKRCP01_preprocessed*.csv",
        "label": "식약처 조리식품의 레시피 DB",
        "required": ["RCP_SEQ", "RCP_NM"],
    },
}
MENU800_LANGS = ("ko", "en", "ja", "zh_s", "zh_t")
AIHUB_NAME_COLUMNS = {"en": "food_name_en", "ja": "food_name_ja", "zh_s": "food_name_zh_cn", "zh_t": "food_name_zh_tw"}
AIHUB_INGREDIENT_COLUMNS = {
    "en": "ingredients_en", "ja": "ingredients_ja", "zh_s": "ingredients_zh_cn", "zh_t": "ingredients_zh_tw",
}  # fmt: skip
# 양념·젓갈 이름("간장", "새우젓")은 다른 요리 이름의 일부로 자주 나오므로 '○○의 한 종류' 판단에 쓰지 않는다.
NOT_A_BASE_CATEGORY = ("장 [", "젓갈 [")
BASE_MIN_OBSERVATIONS = 2  # AI Hub 이름은 이만큼 이상 관측된 것만 기본 요리로 본다

csv.field_size_limit(1_000_000_000)


@dataclass
class CatalogEntry:
    """표기를 통일한 메뉴 이름 하나에 대한 정보."""

    key: str
    name_ko: str = ""
    spellings: Counter = field(default_factory=Counter)  # 자료에 나온 표기와 횟수
    menu800: dict[str, Any] | None = None
    aihub: dict[str, Any] | None = None
    recipes: list[dict[str, str]] = field(default_factory=list)

    @property
    def sources(self) -> list[str]:
        found = []
        if self.menu800:
            found.append("menu800")
        if self.aihub:
            found.append("aihub")
        if self.recipes:
            found.append("recipe")
        return found

    def to_dict(self) -> dict[str, Any]:
        return {
            "name_ko": self.name_ko,
            "spellings": [name for name, _ in self.spellings.most_common()],
            "sources": self.sources,
            "menu800": self.menu800,
            "aihub": self.aihub,
            "recipes": self.recipes,
        }


def _read_csv(path: Path, required: list[str]) -> list[dict[str, str]]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as fp:
            reader = csv.DictReader(fp)
            columns = reader.fieldnames or []
            missing = [c for c in required if c not in columns]
            if missing:
                raise ConfigError(f"{path.name} 에 필요한 열이 없습니다: {', '.join(missing)}")
            return list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise ConfigError(f"{path.name} 을(를) 읽지 못했습니다 ({type(exc).__name__}). UTF-8 CSV 인지 확인해 주세요.") from exc


def _json_list(raw: str) -> list[str]:
    """CSV 안에 JSON 문자열로 들어 있는 목록(["돼지고기", "굴"])을 읽는다. 빈칸·깨진 값은 빈 목록."""
    raw = (raw or "").strip()
    if not raw:
        return []
    try:
        value = json.loads(raw)
    except ValueError:
        return [nfc(part) for part in raw.strip("[]").replace('"', "").replace("'", "").split(",") if part.strip()]
    if isinstance(value, list):
        return [nfc(v) for v in value if str(v).strip()]
    return [nfc(value)] if str(value).strip() else []


class Catalog:
    """메뉴 이름 색인."""

    def __init__(self, rules: AliasRules | None = None) -> None:
        self.rules = rules or load_alias_rules()
        self.entries: dict[str, CatalogEntry] = {}
        self.files: dict[str, str] = {}  # 자료 종류 → 읽은 파일 이름
        self.row_counts: dict[str, int] = {}
        self.skipped: Counter = Counter()  # 자료 종류 → 요리 이름이 아니라서 넣지 않은 행 수
        self._aihub_rows: dict[str, list[dict[str, str]]] = {}
        self._ingredient_votes: dict[str, dict[str, Counter]] = {}
        self.ingredient_names: dict[str, dict[str, str]] = {}  # 재료(한국어) → {en, ja, zh_s, zh_t}
        # 검색용 (finalize 에서 채운다)
        # 오타 후보로 삼는 이름: 800선 전체 + 두 번 이상 관측된 메뉴판 이름.
        # 통일한 표기(어묵탕)와 자료에 적힌 표기(오뎅탕)를 모두 넣고, 각각 어느 항목인지 기억한다.
        self.trusted_keys: list[str] = []  # typo_jamo 와 같은 순서의 항목 키
        self.trusted_jamo: list[str] = []
        self.base_keys: list[str] = []  # '○○의 한 종류' 판단에 쓰는 기본 요리 이름 (긴 것부터)

    # ── 불러오기 ────────────────────────────────────────────
    @classmethod
    def load(cls, data_dir: Path, rules: AliasRules | None = None) -> "Catalog":
        """data_dir 에서 CSV 를 찾아 색인을 만든다. 일부 파일이 없어도 있는 것만으로 동작한다."""
        catalog = cls(rules)
        data_dir = Path(data_dir)
        for source, spec in SOURCES.items():
            patterns = ("aihub_preprocessed.csv", "aihub_menu_korean*.csv") if source == "aihub" else (spec["pattern"],)
            found = list(dict.fromkeys(p for pattern in patterns for p in sorted(data_dir.glob(pattern)))) if data_dir.exists() else []
            if not found:
                logger.warning("%s 파일이 없습니다: %s/%s", spec["label"], data_dir, spec["pattern"])
                continue
            path = found[0]
            if len(found) > 1:
                logger.warning("%s 파일이 여러 개라 첫 번째만 씁니다: %s", spec["label"], path.name)
            rows = _read_csv(path, spec["required"])
            getattr(catalog, f"_add_{source}")(rows)
            catalog.files[source] = path.name
            catalog.row_counts[source] = len(rows)
        if not catalog.files:
            patterns = ", ".join(spec["pattern"] for spec in SOURCES.values())
            raise ConfigError(
                f"메뉴 자료를 찾지 못했습니다. {data_dir} 폴더에 전처리된 CSV 를 넣어 주세요. (찾는 파일: {patterns})"
            )
        catalog.finalize()
        return catalog

    def _entry(self, name: str) -> CatalogEntry | None:
        display = nfc(name)
        key = self.rules.canon(display)
        if not key:
            return None
        entry = self.entries.setdefault(key, CatalogEntry(key=key))
        entry.spellings[display] += 1
        return entry

    def _add_menu800(self, rows: list[dict[str, str]]) -> None:
        for row in rows:
            entry = self._entry(row.get("ko_name", ""))
            if entry is None or entry.menu800:
                continue  # 같은 키의 두 번째 행은 표기만 기록한다
            entry.menu800 = {
                "no": nfc(row.get("no")),
                "category": nfc(row.get("category")),
                "roman": nfc(row.get("roman")),
                "name": {lang: nfc(row.get(f"{lang}_name")) for lang in MENU800_LANGS},
                "desc": {lang: nfc(row.get(f"{lang}_desc")) for lang in MENU800_LANGS},
            }
            entry.name_ko = nfc(row.get("ko_name"))

    def _add_aihub(self, rows: list[dict[str, str]]) -> None:
        for row in rows:
            name = row.get("food_name_ko", "")
            if is_quantity_only(name):  # 원본 라벨에 섞여 있는 "10개", "추가7개" 같은 항목
                self.skipped["aihub"] += 1
                continue
            entry = self._entry(name)
            if entry is not None:
                self._aihub_rows.setdefault(entry.key, []).append(row)
                self._collect_ingredient_names(row)

    def _collect_ingredient_names(self, row: dict[str, str]) -> None:
        """한국어 재료 목록과 다른 언어 목록의 순서가 같으므로, 같은 자리의 말을 번역으로 모은다."""
        korean = _json_list(row.get("ingredients_ko", ""))
        for lang, column in AIHUB_INGREDIENT_COLUMNS.items():
            translated = _json_list(row.get(column, ""))
            if len(translated) != len(korean):
                continue  # 개수가 다르면 짝을 맞출 수 없다
            for ko, other in zip(korean, translated):
                self._ingredient_votes.setdefault(ko, {}).setdefault(lang, Counter())[other] += 1

    def _add_recipe(self, rows: list[dict[str, str]]) -> None:
        for row in rows:
            entry = self._entry(row.get("RCP_NM", ""))
            if entry is None:
                continue
            seq = nfc(row.get("RCP_SEQ")).split(".")[0]
            if seq and all(r["rcp_seq"] != seq for r in entry.recipes):
                entry.recipes.append(
                    {"rcp_seq": seq, "name": nfc(row.get("RCP_NM")), "category": nfc(row.get("RCP_PAT2"))}
                )

    # ── 정리 ────────────────────────────────────────────────
    def _summarize_aihub(self, rows: list[dict[str, str]]) -> dict[str, Any]:
        """같은 이름으로 관측된 여러 메뉴판의 기록을 하나로 모은다 (관측 횟수와 함께)."""
        ingredients: Counter = Counter()
        allergens: Counter = Counter()
        spicy: Counter = Counter()
        with_allergen_label = 0
        for row in rows:
            ingredients.update(set(_json_list(row.get("ingredients_ko", ""))))  # 한 항목에서 한 번만 센다
            listed = _json_list(row.get("allergens", ""))
            allergens.update(set(listed))
            with_allergen_label += bool(listed)
            level = nfc(row.get("spicy_level")).split(".")[0]
            if level in {"1", "2", "3"}:
                spicy[int(level)] += 1

        def first(column: str) -> str:
            return next((nfc(r.get(column)) for r in rows if nfc(r.get(column))), "")

        def most_common(column: str) -> str:
            values = Counter(nfc(r.get(column)) for r in rows if nfc(r.get(column)))
            return values.most_common(1)[0][0] if values else ""

        return {
            "observations": len(rows),  # 이 이름이 기록된 메뉴판 항목 수
            "food_type": most_common("food_type"),
            "food_subtype": most_common("food_subtype"),
            "roman": first("food_name_roman"),
            "name": {lang: first(column) for lang, column in AIHUB_NAME_COLUMNS.items()},
            "ingredients": dict(ingredients.most_common()),  # 식재료 → 그 재료가 기록된 항목 수
            "ingredient_names": {ko: self.ingredient_names[ko] for ko in ingredients if ko in self.ingredient_names},
            "allergens": dict(allergens.most_common()),  # 알레르기 식재료 → 기록된 항목 수
            "allergen_labeled": with_allergen_label,  # 알레르기 정보가 한 개라도 기록된 항목 수
            "spicy_levels": dict(sorted(spicy.items())),  # 원본 맵기 단계(1~3) → 항목 수
            "source_url": first("source_url"),
        }

    def finalize(self) -> None:
        self.ingredient_names = {
            ko: {lang: votes.most_common(1)[0][0] for lang, votes in by_lang.items()}
            for ko, by_lang in self._ingredient_votes.items()
        }
        self._ingredient_votes.clear()
        for key, rows in self._aihub_rows.items():
            self.entries[key].aihub = self._summarize_aihub(rows)
        self._aihub_rows.clear()
        for entry in self.entries.values():
            if not entry.name_ko:
                entry.name_ko = entry.spellings.most_common(1)[0][0]

        trusted, base = [], []
        for key, entry in self.entries.items():
            if hangul_count(key) < 2:
                continue
            repeated = bool(entry.aihub) and entry.aihub["observations"] >= BASE_MIN_OBSERVATIONS and key.isalpha()
            if entry.menu800 or repeated:
                trusted.append(key)
            if entry.menu800:
                if not entry.menu800["category"].startswith(NOT_A_BASE_CATEGORY):
                    base.append(key)
            elif repeated:
                base.append(key)
        forms: dict[str, str] = {}  # 비교할 글자 → 항목 키
        for key in sorted(trusted):
            forms.setdefault(key, key)
            for spelling in self.entries[key].spellings:
                forms.setdefault(normalize_key(spelling), key)
        self.trusted_keys = list(forms.values())
        self.trusted_jamo = [to_jamo(form) for form in forms]
        self.base_keys = sorted(base, key=lambda k: (-len(k), k))

    # ── 조회 ────────────────────────────────────────────────
    def get(self, name: str) -> CatalogEntry | None:
        return self.entries.get(self.rules.canon(name))

    def __len__(self) -> int:
        return len(self.entries)

    def stats(self) -> dict[str, Any]:
        by_source = Counter(source for entry in self.entries.values() for source in entry.sources)
        return {
            "files": dict(self.files),
            "rows": dict(self.row_counts),
            "unique_names": len(self.entries),
            "names_by_source": dict(by_source),
            "names_in_both_menu800_and_aihub": sum(
                1 for e in self.entries.values() if e.menu800 and e.aihub
            ),
            "trusted_names": len(set(self.trusted_keys)),
            "base_dishes": len(self.base_keys),
            "skipped_rows": dict(self.skipped),
        }
