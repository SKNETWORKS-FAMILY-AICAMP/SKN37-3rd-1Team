"""인식 평가 — 정답을 아는 메뉴판 사진으로 엔진의 정확도를 잰다.

정답 파일(YAML) 형식:

    photos:
      - file: photos/menu01.jpg          # 정답 파일이 있는 폴더 기준
        items:
          - {name: 김치찌개, price: 8000}  # 메뉴판에 적힌 그대로의 이름, 가격(숫자 또는 적힌 그대로)

지표
  - 이름 재현율 : 정답 메뉴 중 읽어 낸 비율        (놓친 메뉴가 많으면 낮다)
  - 이름 정밀도 : 읽은 줄 중 정답에 있는 비율      (없는 메뉴를 지어내거나 잡글자를 읽으면 낮다)
  - 가격 정확도 : 이름을 맞힌 메뉴 중 가격도 맞은 비율
  - 자료 연결률 : 읽은 요리 줄 중 자료와 확실히 이어진 비율 (matched)
이름 비교는 띄어쓰기·기호를 무시한 '적힌 그대로'의 글자로 한다 (찌게를 찌개로 고쳐 읽으면 틀린 것으로 센다).
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from .image import ImageError
from .normalize import normalize_key, parse_price
from .pipeline import MenuVision
from .reader import ReaderError
from .settings import ConfigError


def load_labels(path: Path) -> list[dict[str, Any]]:
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except FileNotFoundError as exc:
        raise ConfigError(f"정답 파일이 없습니다: {path}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"정답 파일 문법 오류 — {exc}") from exc
    photos = data.get("photos")
    if not isinstance(photos, list) or not photos:
        raise ConfigError(f"{path} 에 photos 목록이 없습니다.")
    for photo in photos:
        if not isinstance(photo, dict) or not photo.get("file") or not isinstance(photo.get("items"), list):
            raise ConfigError(f"{path}: 모든 사진에 file 과 items 가 필요합니다. ({photo!r})")
        for item in photo["items"]:
            if not isinstance(item, dict) or not item.get("name"):
                raise ConfigError(f"{path}: {photo['file']} 의 items 에 name 이 없는 항목이 있습니다.")
    return photos


def _price(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return int(value)
    return parse_price(value)


def score_photo(expected: list[dict[str, Any]], result: Any) -> dict[str, Any]:
    """사진 한 장의 정답과 인식 결과를 비교한다."""
    want = {normalize_key(item["name"]): item for item in expected}
    got = {normalize_key(entry.text): entry for entry in result.entries}
    hit = [key for key in want if key in got]
    missed = [want[key]["name"] for key in want if key not in got]
    extra = [got[key].text for key in got if key not in want]

    price_total = price_ok = 0
    price_wrong = []
    for key in hit:
        target = _price(want[key].get("price"))
        if target is None:
            continue
        price_total += 1
        if got[key].price == target:
            price_ok += 1
        else:
            price_wrong.append(f"{want[key]['name']}: 정답 {target:,} / 읽음 {got[key].price_text or '없음'}")

    dishes = [entry for entry in result.entries if entry.kind in ("dish", "addon")]
    return {
        "expected": len(want),
        "read": len(got),
        "name_hit": len(hit),
        "missed": missed,
        "extra": extra,
        "price_total": price_total,
        "price_ok": price_ok,
        "price_wrong": price_wrong,
        "dish_lines": len(dishes),
        "linked": sum(entry.status == "matched" for entry in dishes),
        "check": sum(entry.status == "check" for entry in dishes),
        "unknown": sum(entry.status == "unknown" for entry in dishes),
        "elapsed_sec": result.elapsed_sec,
    }


def _ratio(numerator: int, denominator: int) -> str:
    return f"{numerator / denominator:.0%} ({numerator}/{denominator})" if denominator else "-"


def run_eval(vision: MenuVision, labels_path: Path, out_dir: Path) -> dict[str, Any]:
    labels_path = Path(labels_path)
    photos = load_labels(labels_path)
    rows = []
    for photo in photos:
        path = labels_path.parent / photo["file"]
        try:
            result = vision.read(path)
            rows.append({"photo": photo, "score": score_photo(photo["items"], result), "error": ""})
        except (ImageError, ReaderError) as exc:
            rows.append({"photo": photo, "score": None, "error": str(exc)})

    scored = [r["score"] for r in rows if r["score"]]
    total = {
        key: sum(s[key] for s in scored)
        for key in ("expected", "read", "name_hit", "price_total", "price_ok", "dish_lines", "linked", "check", "unknown")
    }
    now = datetime.now()
    lines = [
        "# 메뉴판 인식 평가 결과",
        "",
        f"- 실행 일시: {now:%Y-%m-%d %H:%M}",
        f"- 엔진: `{vision.reader.name}` / 모델: `{vision.reader.model}`",
        f"- 사진: {len(rows)}장 (읽기 실패 {len(rows) - len(scored)}장) / 정답 파일: `{labels_path.name}`",
        f"- 설정: 긴 변 {vision.settings.max_image_side}px, 오타 후보 기준 {vision.settings.typo_threshold}",
        "",
        "| 지표 | 결과 | 뜻 |",
        "|---|---|---|",
        f"| 이름 재현율 | {_ratio(total['name_hit'], total['expected'])} | 정답 메뉴 중 읽어 낸 비율 |",
        f"| 이름 정밀도 | {_ratio(total['name_hit'], total['read'])} | 읽은 줄 중 정답에 있는 비율 |",
        f"| 가격 정확도 | {_ratio(total['price_ok'], total['price_total'])} | 이름을 맞힌 메뉴 중 가격도 맞은 비율 |",
        f"| 자료 연결률 | {_ratio(total['linked'], total['dish_lines'])} | 읽은 요리 줄 중 자료와 확실히 이어진 비율 |",
        "",
        "| 사진 | 정답 | 읽음 | 이름 맞힘 | 가격 맞힘 | 연결 / 확인 필요 / 자료 없음 | 소요(초) | 비고 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        photo, score = row["photo"], row["score"]
        if not score:
            lines.append(f"| {photo['file']} | {len(photo['items'])} | - | - | - | - | - | 읽기 실패: {row['error']} |")
            continue
        lines.append(
            f"| {photo['file']} | {score['expected']} | {score['read']} | {score['name_hit']} | "
            f"{score['price_ok']}/{score['price_total']} | {score['linked']} / {score['check']} / {score['unknown']} | "
            f"{score['elapsed_sec']} | {photo.get('note', '')} |"
        )
    lines += ["", "## 사진별 틀린 내용", ""]
    for row in rows:
        score = row["score"]
        if not score or not (score["missed"] or score["extra"] or score["price_wrong"]):
            continue
        lines.append(f"### {row['photo']['file']}")
        if score["missed"]:
            lines.append(f"- 놓친 메뉴: {', '.join(score['missed'])}")
        if score["extra"]:
            lines.append(f"- 정답에 없는 줄: {', '.join(score['extra'])}")
        for wrong in score["price_wrong"]:
            lines.append(f"- 가격 다름 — {wrong}")
        lines.append("")
    if all(r["score"] and not (r["score"]["missed"] or r["score"]["extra"] or r["score"]["price_wrong"]) for r in rows):
        lines.append("틀린 내용 없음")

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / f"vision_eval_{vision.reader.name}_{now:%Y%m%d_%H%M%S}.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"rows": rows, "total": total, "report_path": report, "failed": len(rows) - len(scored)}
