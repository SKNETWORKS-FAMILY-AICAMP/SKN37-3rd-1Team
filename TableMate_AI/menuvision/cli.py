"""명령줄 도구.

    python -m menuvision.cli catalog                       # 자료 색인 현황
    python -m menuvision.cli match 김치찌게 "오뎅김치찌개"      # 이름만 자료와 이어 보기 (API 키 불필요)
    python -m menuvision.cli read 사진.jpg                   # 사진 한 장 읽기
    python -m menuvision.cli read 사진.jpg --engine easyocr --json
    python -m menuvision.cli eval                           # 정답이 있는 사진으로 평가 (기본: samples/labels.yaml)
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import sys
from pathlib import Path

from .catalog import Catalog
from .handoff import LANGUAGES, summarize_entry
from .image import ImageError
from .matcher import Matcher
from .pipeline import MenuVision
from .reader import ReaderError
from .schema import MenuEntry, ReadItem
from .settings import ENGINES, ROOT, ConfigError, get_settings

STATUS_MARK = {"matched": "✔", "check": "?", "unknown": "·"}


def _safe_console() -> None:
    """✔ 같은 기호를 표현하지 못하는 콘솔에서도 멈추지 않게 한다."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def _settings(args: argparse.Namespace):
    settings = get_settings()
    engine = getattr(args, "engine", None)
    return dataclasses.replace(settings, engine=engine) if engine else settings


def _print_entry(entry: MenuEntry, lang: str) -> None:
    summary = summarize_entry(entry, lang)
    price = f"{entry.price:,}원" if entry.price else entry.price_text
    flags = "".join(
        [
            " [잘 안 보임]" if entry.unclear else "",
            f" [{summary['kind_label']}]" if entry.kind != "dish" else "",
            f" 선택: {'/'.join(entry.options)}" if entry.options else "",
            f" ({entry.note})" if entry.note else "",
        ]
    )
    print(f"{STATUS_MARK[entry.status]} {entry.text}" + (f"  —  {price}" if price else "") + flags)
    for dish in summary["dishes"]:
        local = f" = {dish['name']}" if dish["name"] and lang != "ko" else ""
        print(f"    → {dish['name_ko']}{local}  [{dish['relation_label']}]")
        if dish["allergens_observed"]:
            found = ", ".join(f"{k} {v}건" for k, v in dish["allergens_observed"].items())
            print(f"      기록된 알레르기 식재료(메뉴판 {dish['observations']}건 중): {found}")


def cmd_catalog(args: argparse.Namespace) -> int:
    stats = Catalog.load(_settings(args).data_dir).stats()
    print("메뉴 자료 색인")
    for source, name in stats["files"].items():
        print(f"  {source}: {name} ({stats['rows'][source]}행 → 이름 {stats['names_by_source'].get(source, 0)}개)")
    print(f"  고유 이름 {stats['unique_names']}개 (800선과 AI Hub 양쪽에 있는 이름 {stats['names_in_both_menu800_and_aihub']}개)")
    print(f"  오타 후보로 쓰는 이름 {stats['trusted_names']}개, '○○의 한 종류' 판단에 쓰는 기본 요리 {stats['base_dishes']}개")
    for source, count in stats["skipped_rows"].items():
        print(f"  {source}: 요리 이름이 아니라서 넣지 않은 행 {count}개")
    return 0


def cmd_match(args: argparse.Namespace) -> int:
    settings = _settings(args)
    matcher = Matcher(Catalog.load(settings.data_dir), settings.typo_threshold, settings.max_candidates)
    for name in args.names:
        _print_entry(matcher.match_item(ReadItem(text=name)), args.lang)
    return 0


def cmd_read(args: argparse.Namespace) -> int:
    vision = MenuVision.from_settings(_settings(args))
    result = vision.read(args.image)
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return 0
    counts = result.counts()
    print(
        f"[{result.engine} · {result.model}] {result.elapsed_sec}초 — {counts['total']}줄: "
        f"자료와 연결 {counts['matched']}, 확인 필요 {counts['check']}, 자료 없음 {counts['unknown']}"
    )
    for warning in result.warnings:
        print(f"※ {warning}")
    sections = list(dict.fromkeys(entry.section for entry in result.entries))  # 처음 나온 순서
    for section in sections:
        if section:
            print(f"\n[{section}]")
        for entry in result.entries:
            if entry.section == section:
                _print_entry(entry, args.lang)
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    from .evaluation import run_eval

    vision = MenuVision.from_settings(_settings(args))
    labels = Path(args.labels) if args.labels else ROOT / "samples" / "labels.yaml"
    summary = run_eval(vision, labels, Path(args.out))
    total = summary["total"]
    for row in summary["rows"]:
        score = row["score"]
        if not score:
            print(f"✘ {row['photo']['file']} — 읽기 실패: {row['error']}")
            continue
        print(
            f"{row['photo']['file']}: 정답 {score['expected']} / 읽음 {score['read']} / "
            f"이름 맞힘 {score['name_hit']} / 가격 맞힘 {score['price_ok']}/{score['price_total']}"
        )
    if total["expected"]:
        print(
            f"\n이름 재현율 {total['name_hit'] / total['expected']:.0%}, "
            f"이름 정밀도 {total['name_hit'] / max(total['read'], 1):.0%} — 보고서: {summary['report_path']}"
        )
    return 0 if not summary["failed"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m menuvision.cli", description="메뉴판 사진 인식 도구")
    parser.add_argument("-v", "--verbose", action="store_true", help="자세한 로그 출력")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func, help_text: str, engine: bool = False, lang: bool = False) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=help_text)
        if engine:
            p.add_argument("--engine", choices=ENGINES, default=None, help="인식 엔진 (기본: .env 의 VISION_ENGINE)")
        if lang:
            p.add_argument("--lang", choices=list(LANGUAGES), default="en", help="요리 이름을 보여 줄 언어")
        p.set_defaults(func=func)
        return p

    add("catalog", cmd_catalog, "메뉴 자료 색인 현황")

    p = add("match", cmd_match, "이름만 자료와 이어 보기 (사진·API 키 불필요)", lang=True)
    p.add_argument("names", nargs="+", help="메뉴 이름 (여러 개 가능)")

    p = add("read", cmd_read, "메뉴판 사진 한 장 읽기", engine=True, lang=True)
    p.add_argument("image", help="사진 파일 경로")
    p.add_argument("--json", action="store_true", help="다른 프로그램에 넘길 JSON 으로 출력")

    p = add("eval", cmd_eval, "정답이 있는 사진으로 인식 정확도 평가", engine=True)
    p.add_argument("--labels", default=None, help="정답 파일 (기본 samples/labels.yaml)")
    p.add_argument("--out", default=str(ROOT / "eval" / "results"), help="보고서 저장 폴더")
    return parser


def main(argv: list[str] | None = None) -> int:
    _safe_console()
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.ERROR,
        format="%(levelname)s %(name)s: %(message)s",
    )
    try:
        return args.func(args)
    except (ConfigError, ImageError, ReaderError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n중단했습니다.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
