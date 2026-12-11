"""데이터 로딩과 메뉴명 매칭.

세 데이터를 표로 합치지 않고, 메뉴명으로 각각 조회해서 출처별로 보여 준다.
(벡터 DB/RAG가 붙으면 find() 자리를 검색 호출로 바꾸면 된다.)
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from difflib import get_close_matches
import os
from functools import lru_cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
from src.config.paths import DATA_DIR, aihub_path
#   # RAG(rag/loader.py)와 같은 전처리 CSV를 쓴다
MENU800_CSV = DATA_DIR / "menu800.csv"
AIHUB_CSVS = [aihub_path()]
RECIPE_CSV = DATA_DIR / "COOKRCP01_preprocessed.csv"

LANGS = ("ko", "en", "ja", "zh_s", "zh_t")
AIHUB_SUFFIX = {"ko": "ko", "en": "en", "ja": "ja", "zh_s": "zh_cn", "zh_t": "zh_tw"}


def norm(s) -> str:
    return re.sub(r"[\s()\[\]·\-_,.+/~!?:：]", "", str(s or "")).lower()


def _read(path: Path):
    try:
        return pd.read_csv(path, dtype=str).fillna("")
    except (FileNotFoundError, pd.errors.ParserError, UnicodeDecodeError):
        return None


@lru_cache(maxsize=1)
def load_menu800() -> dict:
    df = _read(MENU800_CSV)
    return {} if df is None else {norm(r["ko_name"]): r for r in df.to_dict("records")}


def _json_list(s: str) -> list[str]:
    try:
        v = json.loads(s)
        return [str(x) for x in v] if isinstance(v, list) else []
    except (ValueError, TypeError):
        return []  # 'unknown' 등은 결측으로 취급


@lru_cache(maxsize=1)
def load_aihub() -> dict:
    """AI Hub 메뉴판 라벨: 같은 메뉴(여러 식당)를 한국어 이름 기준으로 묶는다."""
    df = next((d for d in (_read(p) for p in AIHUB_CSVS) if d is not None), None)
    if df is None:
        return {}
    out: dict[str, dict] = {}
    for _, r in df.iterrows():
        k = norm(r["food_name_ko"])
        e = out.setdefault(k, {"ko": r["food_name_ko"], "names": {}, "ingredients": {l: [] for l in LANGS},
                               "allergens": [], "n": 0, "ing_sets": set(), "spicy": None})
        e["n"] += 1
        for l in LANGS:
            nm = r.get(f"food_name_{AIHUB_SUFFIX[l]}", "")
            if nm and l not in e["names"]:
                e["names"][l] = nm.strip().rstrip(".")
        sp = str(r.get("spicy_level", "")).strip()
        if sp.isdigit():
            e["spicy"] = max(e["spicy"] or 0, int(sp))
        ko_ing = _json_list(r.get("ingredients_ko", ""))
        if ko_ing:
            e["ing_sets"].add(tuple(sorted(ko_ing)))
            for l in LANGS:
                for x in _json_list(r.get(f"ingredients_{AIHUB_SUFFIX[l]}", "")):
                    if x not in e["ingredients"][l]:
                        e["ingredients"][l].append(x)
        for a in _json_list(r.get("allergens", "")):
            if a not in e["allergens"]:
                e["allergens"].append(a)
    for e in out.values():
        e["has_ingredients"] = bool(e["ingredients"]["ko"])
        e["varies"] = len(e["ing_sets"]) > 1
        del e["ing_sets"]
    return out


@lru_cache(maxsize=1)
def load_recipes() -> dict:
    df = _read(RECIPE_CSV)
    if df is None:
        return {}
    out = {}
    manual = sorted([c for c in df.columns if re.fullmatch(r"MANUAL\d+", c)])
    for r in df.to_dict("records"):
        steps = r.get("cooking_steps") or "\n".join(r[c] for c in manual if r.get(c))
        out.setdefault(norm(r["RCP_NM"]), {"name": r["RCP_NM"], "parts": r.get("RCP_PARTS_DTLS", ""),
                                           "category": r.get("RCP_PAT2", ""), "steps": steps})
    return out


@dataclass
class Match:
    query: str
    kind: str = "none"            # exact | similar | none  (800선 기준)
    matched_name: str = ""        # 실제로 찾은 800선 메뉴명
    menu800: dict | None = None
    aihub: dict | None = None
    recipe: dict | None = None
    notes: list[str] = field(default_factory=list)

    def display_name(self, lang: str) -> str:
        if self.kind == "exact" and self.menu800:
            return self.menu800[f"{lang}_name"] or self.query
        if self.aihub and self.aihub["names"].get(lang):
            return self.aihub["names"][lang]
        return self.query

    def category(self) -> str:
        if self.menu800:
            return self.menu800["category"]
        return self.recipe["category"] if self.recipe else ""


@lru_cache(maxsize=512)
def find(query: str) -> Match:
    M, A, R = load_menu800(), load_aihub(), load_recipes()
    q = norm(query)
    from menuvision.normalize import load_alias_rules
    canon = load_alias_rules().canon
    key = canon(query)
    if q not in M:
        q = next((k for k, r in M.items() if canon(r['ko_name']) == key), q)
    m = Match(query=query.strip())
    if q in M:
        m.kind, m.menu800, m.matched_name = "exact", M[q], M[q]["ko_name"]
    else:
        contained = [k for k in M if len(k) >= 3 and k in q]          # 예: 시골된장찌개 ⊃ 된장찌개
        near = get_close_matches(q, list(M), n=1, cutoff=0.8) if q else []
        k = max(contained, key=len) if contained else (near[0] if near else None)
        if k:
            m.kind, m.menu800, m.matched_name = "similar", M[k], M[k]["ko_name"]
    aq = next((k for k, r in A.items() if canon(r['ko']) == key), q) if q not in A else q
    rq = next((k for k, r in R.items() if canon(r['name']) == key), q) if q not in R else q
    m.aihub = A.get(aq) or (A.get(norm(m.matched_name)) if m.kind != "none" else None)
    m.recipe = R.get(rq) or (R.get(norm(m.matched_name)) if m.kind != "none" else None)
    return m


def ingredient_text(m: Match) -> tuple[str, bool]:
    """재료 키워드 검사용 한국어 텍스트와 '실제 재료 목록이 있는지' 여부."""
    parts, has_list = [], False
    if m.aihub and m.aihub["has_ingredients"]:
        parts += m.aihub["ingredients"]["ko"] + m.aihub["allergens"]
        has_list = True
    if m.recipe and m.recipe["parts"]:
        parts.append(m.recipe["parts"])
        has_list = True
    if m.menu800:
        parts.append(m.menu800["ko_desc"])
    return " ".join(parts), has_list
