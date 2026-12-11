"""메뉴판에서 읽은 이름을 자료의 요리와 잇는다.

확실한 것부터 차례로 시도하고, 어떤 근거로 이었는지(relation)를 함께 돌려준다.

  1. exact   : 같은 이름                       김치찌개 → 김치찌개
  2. alias   : 표기만 다른 같은 이름             김치찌게 → 김치찌개, 오뎅탕 → 어묵탕
  3. set     : 정식·세트                        보쌈정식 → 보쌈
     addon   : 추가 사리                        칼국수사리 → 칼국수
  4. typo    : 자모 몇 개만 다른 이름 (확인 필요)   삼게탕 → 삼계탕
  5. variant : 이름 끝이 같은 요리 (추정)         오뎅김치찌개 → 김치찌개
  6. related : 이름 안에 들어 있는 요리 (약한 관련)

4~6 은 틀릴 수 있다. 실제 자료에도 '조기구이/조개구이', '전주비빔밥/진주비빔밥'처럼
자모 하나만 다른 서로 다른 요리가 있으므로, 화면에서 사용자가 후보를 확인하게 해야 한다.
"""
from __future__ import annotations

from rapidfuzz import process
from rapidfuzz.distance import Levenshtein

from .catalog import Catalog
from .normalize import hangul_count, is_quantity_only, normalize_key, parse_menu_text, parse_price, to_jamo
from .schema import DishMatch, MenuEntry, PartResult, ReadItem

ADDON_SUFFIX = "사리"
EXTRA_WORD = "추가"  # '된장찌개(추가)', '공기밥 추가': 이미 있는 요리를 더 시키는 줄
SHORT_NAME_SYLLABLES = 2  # 이 길이 이하의 이름은 자모 1개 차이까지만 오타 후보로 본다
RELATED_MIN_SYLLABLES = 3  # 이름 중간에 들어 있는 요리는 이 길이 이상만 관련으로 본다


class Matcher:
    def __init__(self, catalog: Catalog, typo_threshold: float = 0.85, max_candidates: int = 3) -> None:
        self.catalog = catalog
        self.rules = catalog.rules
        self.typo_threshold = typo_threshold
        self.max_candidates = max_candidates

    # ── 요리 이름 하나 ──────────────────────────────────────
    def _make(self, relation: str, score: float, key: str, matched_text: str) -> DishMatch:
        entry = self.catalog.entries[key]
        return DishMatch(relation, round(score, 3), entry.name_ko, matched_text, entry.to_dict())

    def _confirmed(self, text: str, key: str) -> DishMatch | None:
        """확인 없이 써도 되는 관계: 같은 이름, 표기 차이, 정식·세트, 추가 사리."""
        entries = self.catalog.entries
        if key in entries:
            spelled_same = normalize_key(text) in {normalize_key(s) for s in entries[key].spellings}
            return self._make("exact" if spelled_same else "alias", 1.0 if spelled_same else 0.98, key, text)
        for suffix in self.rules.set_suffixes:
            base = key[: -len(suffix)]
            if key.endswith(suffix) and base in entries and hangul_count(base) >= 2:
                return self._make("set", 0.9, base, text)
        base = key[: -len(ADDON_SUFFIX)]
        if key.endswith(ADDON_SUFFIX) and base in entries and hangul_count(base) >= 2:
            return self._make("addon", 0.9, base, text)
        return None

    def _typos(self, text: str, key: str) -> list[DishMatch]:
        syllables = hangul_count(key)
        if syllables < 2:
            return []
        query = to_jamo(key)
        found: dict[str, float] = {}
        if syllables > SHORT_NAME_SYLLABLES:
            hits = process.extract(
                query,
                self.catalog.trusted_jamo,
                scorer=Levenshtein.normalized_similarity,
                score_cutoff=self.typo_threshold,
                limit=self.max_candidates * 2,
            )
            for _, score, index in hits:
                candidate = self.catalog.trusted_keys[index]
                found[candidate] = max(found.get(candidate, 0.0), float(score))
        else:
            # 두 글자 이름은 '곰탕/콩탕'처럼 서로 닮은 요리가 많아 자모 1개 차이까지만 허용한다
            hits = process.extract(
                query, self.catalog.trusted_jamo, scorer=Levenshtein.distance, score_cutoff=1, limit=self.max_candidates * 2
            )
            for form, _, index in hits:
                candidate = self.catalog.trusted_keys[index]
                found[candidate] = max(found.get(candidate, 0.0), Levenshtein.normalized_similarity(query, form))
        matches = [
            self._make("typo", score, candidate, text)
            for candidate, score in found.items()
            if abs(hangul_count(candidate) - syllables) <= 1
        ]
        return sorted(matches, key=lambda m: -m.score)

    def _contained(self, text: str, key: str) -> list[DishMatch]:
        """이름 끝(variant)이나 중간(related)에 들어 있는 기본 요리 — 가장 긴 것 하나씩."""
        matches: list[DishMatch] = []
        variant_key = ""
        for base in self.catalog.base_keys:  # 긴 이름부터
            if len(base) < len(key) and key.endswith(base):
                variant_key = base
                matches.append(self._make("variant", 0.6 + 0.3 * len(base) / len(key), base, text))
                break
        for base in self.catalog.base_keys:
            if hangul_count(base) < RELATED_MIN_SYLLABLES or len(base) >= len(key):
                continue
            if base in key and not key.endswith(base) and base not in variant_key:
                matches.append(self._make("related", 0.4 + 0.2 * len(base) / len(key), base, text))
                break
        return matches

    def match_name(self, text: str) -> list[DishMatch]:
        """요리 이름 하나에 대한 후보 목록 (점수 높은 순). 확실한 관계를 찾으면 그것 하나만 돌려준다."""
        key = self.rules.canon(text)
        if not key or hangul_count(key) == 0:
            return []
        confirmed = self._confirmed(text, key)
        if confirmed:
            return [confirmed]
        candidates = self._typos(text, key) + self._contained(text, key)
        seen: set[str] = set()
        unique = []
        for match in sorted(candidates, key=lambda m: -m.score):
            if match.name_ko not in seen:
                seen.add(match.name_ko)
                unique.append(match)
        return unique[: self.max_candidates]

    # ── 메뉴판 한 줄 ────────────────────────────────────────
    def _kind(self, key: str, qualifiers: list[str], parts: list[PartResult]) -> str:
        if not parts or all(hangul_count(part.text) == 0 or is_quantity_only(part.text) for part in parts):
            return "other"
        if any("추가" in q for q in qualifiers) or any(
            part.best and part.best.relation == "addon" for part in parts
        ):
            return "addon"
        has_confirmed = any(part.best and part.best.confirmed for part in parts)
        if not has_confirmed and any(word in key for word in self.rules.drink_keywords):
            return "drink"
        return "dish"

    def _extra_of_known_dish(self, parts: list[str], whole_key: str) -> bool:
        """메뉴판 이름이 '자료에 있는 요리 + 추가'인가.

        AI Hub 메뉴판 자료에는 '된장찌개추가'처럼 '추가'가 붙은 이름이 따로 기록돼 있다 (설명·번역 이름이 없고 관측도 적다).
        이름 전체가 자료에 있다고 그것으로 이으면 원래 요리의 설명과 재료 기록을 쓰지 못하므로, 원래 요리가 자료에 있을 때는 그쪽으로 잇는다.
        '추가'라는 사실은 options·qualifiers 에 그대로 남는다.
        """
        if len(parts) != 1:
            return False
        base = self.rules.canon(parts[0])
        return base in self.catalog.entries and whole_key in (base + EXTRA_WORD, EXTRA_WORD + base)

    def match_item(self, item: ReadItem) -> MenuEntry:
        parsed = parse_menu_text(item.text)
        whole_key = self.rules.canon(parsed.text)

        # 메뉴판 이름 전체가 자료에 그대로 있으면(예: '돼지보쌈+어리굴젓') 나누지 않는다.
        whole = self._confirmed(parsed.text, whole_key) if whole_key in self.catalog.entries else None
        if whole and self._extra_of_known_dish(parsed.parts, whole_key):
            whole = None  # '된장찌개(추가)': 자료에 '된장찌개추가'라는 이름이 따로 있어도 원래 요리(된장찌개)로 잇는다
        if whole:
            parts = [PartResult(parsed.text, [whole])]
        else:
            parts = [PartResult(part, self.match_name(part)) for part in parsed.parts]

        kind = self._kind(whole_key, parsed.qualifiers, parts)
        if is_quantity_only(parsed.text) or whole_key == "추가":
            kind = "other"  # "10개", "추가 7개"처럼 요리 이름이 없는 줄
        if kind == "other":
            for part in parts:
                part.matches = []
        elif kind == "drink":
            for part in parts:  # 요리가 아닌 줄에 억지 후보를 붙이지 않는다
                part.matches = [m for m in part.matches if m.confirmed]

        return MenuEntry(
            text=parsed.text,
            price=parse_price(item.price_text),
            price_text=item.price_text,
            section=item.section,
            note=item.note,
            kind=kind,
            unclear=item.unclear,
            confidence=item.confidence,
            options=parsed.options,
            qualifiers=parsed.qualifiers,
            parts=parts,
        )

    def match_items(self, items: list[ReadItem]) -> list[MenuEntry]:
        return [self.match_item(item) for item in items]
