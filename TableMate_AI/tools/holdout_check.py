"""처음 보는 메뉴판 이름을 자료와 얼마나 이을 수 있는지 재 본다 (사진·API 키 불필요).

AI Hub 메뉴판 이름의 일부를 자료에서 빼 두고('처음 보는 가게의 메뉴'), 나머지 자료만으로 그 이름들을
이어 본다. 인식 엔진이 글자를 완벽하게 읽었다고 가정했을 때의 '자료 연결' 상한을 보여 준다.

    python tools/holdout_check.py                # 이름의 20% 를 빼 두고 시험
    python tools/holdout_check.py --show 15      # 관계별 예시를 15개씩 출력
"""
from __future__ import annotations

import argparse
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from menuvision.catalog import SOURCES, Catalog, _read_csv  # noqa: E402
from menuvision.matcher import Matcher  # noqa: E402
from menuvision.normalize import is_quantity_only  # noqa: E402
from menuvision.schema import RELATIONS, ReadItem  # noqa: E402
from menuvision.settings import get_settings  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ratio", type=float, default=0.2, help="빼 둘 이름의 비율")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--show", type=int, default=0, help="관계별로 보여 줄 예시 수")
    args = parser.parse_args()

    settings = get_settings()
    full = Catalog.load(settings.data_dir)
    if "aihub" not in full.files:
        raise SystemExit("AI Hub 메뉴판 CSV 가 필요합니다.")
    rows = {s: _read_csv(settings.data_dir / full.files[s], SOURCES[s]["required"]) for s in full.files}

    names = sorted({r["food_name_ko"] for r in rows["aihub"] if not is_quantity_only(r["food_name_ko"])})
    random.Random(args.seed).shuffle(names)
    held = set(names[: int(len(names) * args.ratio)])

    catalog = Catalog(full.rules)
    if "menu800" in rows:
        catalog._add_menu800(rows["menu800"])
    catalog._add_aihub([r for r in rows["aihub"] if r["food_name_ko"] not in held])
    if "recipe" in rows:
        catalog._add_recipe(rows["recipe"])
    catalog.finalize()
    matcher = Matcher(catalog, settings.typo_threshold, settings.max_candidates)

    status: Counter = Counter()
    relation: Counter = Counter()
    examples: dict[str, list[str]] = {}
    for name in sorted(held):
        entry = matcher.match_item(ReadItem(name))
        status[entry.status] += 1
        top = entry.best.relation if entry.best else "none"
        relation[top] += 1
        shown = " / ".join(f"{p.text}→{p.best.name_ko if p.best else '없음'}" for p in entry.parts)
        examples.setdefault(top, []).append(shown)

    total = len(held)
    print(f"빼 둔 메뉴판 이름 {total}개 (전체 {len(names)}개의 {args.ratio:.0%}, seed={args.seed})")
    for key, label in (("matched", "자료와 연결"), ("check", "확인 필요"), ("unknown", "자료에 없음")):
        print(f"  {label}: {status[key]}개 ({status[key] / total:.0%})")
    print("대표 후보의 관계:")
    for key, count in relation.most_common():
        print(f"  {key}: {count}개 — {RELATIONS.get(key, '후보 없음')}")
    if args.show:
        rnd = random.Random(args.seed)
        for key, items in examples.items():
            print(f"\n[{key}]")
            for line in rnd.sample(items, min(args.show, len(items))):
                print("  ", line)


if __name__ == "__main__":
    main()
