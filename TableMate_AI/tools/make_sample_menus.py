"""설치 확인용 샘플 메뉴판 이미지를 만든다 (samples/ 폴더).

실제 식당 사진이 아니라 글자를 그려 만든 그림이다. 코드가 처음부터 끝까지 도는지 확인하는 용도이고,
실제 사진에서의 인식률은 팀이 찍은 사진으로 따로 재야 한다 (docs/vision.md 5장).

    python tools/make_sample_menus.py            # 한글 글꼴을 자동으로 찾는다
    python tools/make_sample_menus.py --font C:/Windows/Fonts/malgun.ttf
"""
from __future__ import annotations

import argparse
import random
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "samples"
FONT_CANDIDATES = [
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 1),  # 리눅스 (1 = 한국어)
    ("C:/Windows/Fonts/malgun.ttf", 0),  # 윈도우 맑은 고딕
    ("/System/Library/Fonts/AppleSDGothicNeo.ttc", 0),  # 맥
    ("/Library/Fonts/NanumGothic.ttf", 0),
]

# (구역, [(이름, 가격 표기, 덧붙임 글)])
MENU_1 = [
    ("식사류", [("김치찌개", "8,000", ""), ("된장찌개", "8,000", ""), ("순두부찌개", "8,500", ""),
              ("제육볶음", "9,000", ""), ("비빔밥", "9,000", ""), ("물냉면", "9,500", "")]),
    ("안주류", [("해물파전", "15,000", ""), ("보쌈", "32,000", ""), ("닭볶음탕", "28,000", "")]),
]  # fmt: skip
MENU_2 = [  # 메뉴판에서 흔한 표기(찌게, 닭도리탕, 오뎅), 크기별 가격, 조합 메뉴
    ("식사", [("김치찌게", "8.0", ""), ("육계장", "9.0", ""), ("순대국", "9.0", ""),
             ("떡만두국", "8.5", ""), ("막국수(물/비빔)", "9.0", ""), ("공기밥", "1.0", "")]),
    ("안주", [("닭도리탕 (중)", "30.0", "2인 이상"), ("닭도리탕 (대)", "40.0", ""), ("족발+보쌈", "45.0", ""),
             ("오뎅탕", "15.0", ""), ("계란말이", "10.0", ""), ("소주", "5.0", "")]),
]  # fmt: skip
MENU_3 = [
    ("", [("설렁탕", "11,000", ""), ("갈비탕", "14,000", ""), ("육회비빔밥", "13,000", ""),
          ("불고기 정식", "15,000", ""), ("삼계탕", "17,000", ""), ("모둠전", "20,000", "")]),
]  # fmt: skip


def find_font(explicit: str | None) -> tuple[str, int]:
    if explicit:
        return explicit, 0
    for path, index in FONT_CANDIDATES:
        if Path(path).exists():
            return path, index
    raise SystemExit("한글 글꼴을 찾지 못했습니다. --font 로 글꼴 파일 경로를 알려 주세요.")


def draw_single(menu, font_path, index, bg="#fffdf5", fg="#222222", title="메 뉴") -> Image.Image:
    head = ImageFont.truetype(font_path, 54, index=index)
    section_font = ImageFont.truetype(font_path, 46, index=index)
    body = ImageFont.truetype(font_path, 38, index=index)
    small = ImageFont.truetype(font_path, 24, index=index)
    rows = sum(len(items) for _, items in menu) + sum(1 for s, _ in menu if s)
    img = Image.new("RGB", (900, 190 + rows * 70), bg)
    d = ImageDraw.Draw(img)
    d.text((450, 60), title, font=head, fill=fg, anchor="mm")
    y = 130
    for section, items in menu:
        if section:
            d.text((60, y), section, font=section_font, fill="#a04020")
            y += 76
        for name, price, note in items:
            d.text((80, y), name, font=body, fill=fg)
            if note:
                d.text((80 + d.textlength(name, font=body) + 16, y + 14), note, font=small, fill="#777777")
            d.text((820, y), price, font=body, fill=fg, anchor="ra")
            y += 70
    d.text((450, y + 20), "원산지: 쌀(국내산) 김치(국내산)   02-000-0000", font=small, fill="#999999", anchor="mm")
    return img


def draw_two_columns(menu, font_path, index) -> Image.Image:
    section_font = ImageFont.truetype(font_path, 44, index=index)
    body = ImageFont.truetype(font_path, 34, index=index)
    small = ImageFont.truetype(font_path, 22, index=index)
    rows = max(len(items) for _, items in menu)
    img = Image.new("RGB", (1300, 170 + rows * 66), "#1f2a24")
    d = ImageDraw.Draw(img)
    for col, (section, items) in enumerate(menu):
        x = 60 + col * 640
        d.text((x, 50), section, font=section_font, fill="#f2c94c")
        y = 130
        for name, price, note in items:
            d.text((x, y), name, font=body, fill="#f5f5f5")
            if note:
                d.text((x + d.textlength(name, font=body) + 12, y + 12), note, font=small, fill="#bbbbbb")
            d.text((x + 560, y), price, font=body, fill="#f5f5f5", anchor="ra")
            y += 66
    return img


def photo_like(img: Image.Image, seed: int = 7) -> Image.Image:
    """찍은 사진처럼 보이게: 살짝 기울이고, 흐리게 하고, 한쪽을 밝게(빛 반사) 만든다."""
    rnd = random.Random(seed)
    img = img.rotate(2.5, expand=True, fillcolor="#d8d2c4", resample=Image.BICUBIC)
    glare = Image.new("L", img.size, 0)
    gd = ImageDraw.Draw(glare)
    w, h = img.size
    gd.ellipse((w * 0.55, -h * 0.2, w * 1.2, h * 0.45), fill=90)
    glare = glare.filter(ImageFilter.GaussianBlur(120))
    img = Image.composite(Image.new("RGB", img.size, "white"), img, glare)
    img = ImageEnhance.Contrast(img).enhance(0.85).filter(ImageFilter.GaussianBlur(1.1))
    px = img.load()
    for _ in range(w * h // 40):  # 약한 잡음
        x, y = rnd.randrange(w), rnd.randrange(h)
        r, g, b = px[x, y]
        delta = rnd.randint(-18, 18)
        px[x, y] = (max(0, min(255, r + delta)), max(0, min(255, g + delta)), max(0, min(255, b + delta)))
    return img


def labels_of(menu) -> list[dict]:
    return [{"name": name, "price": price} for _, items in menu for name, price, _ in items]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--font", default=None, help="한글 글꼴 파일 경로")
    args = parser.parse_args()
    font_path, index = find_font(args.font)
    OUT.mkdir(exist_ok=True)

    draw_single(MENU_1, font_path, index).save(OUT / "sample_menu_1.png")
    draw_two_columns(MENU_2, font_path, index).save(OUT / "sample_menu_2.png")
    photo_like(draw_single(MENU_3, font_path, index, bg="#f3ead8", title="점심 특선")).save(
        OUT / "sample_menu_3.jpg", quality=80
    )
    labels = {
        "photos": [
            {"file": "sample_menu_1.png", "note": "깨끗한 인쇄 메뉴판, 구역 2개", "items": labels_of(MENU_1)},
            {"file": "sample_menu_2.png", "note": "두 단, 줄임 가격(8.0), 메뉴판식 표기", "items": labels_of(MENU_2)},
            {"file": "sample_menu_3.jpg", "note": "기울어짐·흐림·빛 반사를 흉내 낸 그림", "items": labels_of(MENU_3)},
        ]
    }
    header = (
        "# 샘플 메뉴판의 정답 (tools/make_sample_menus.py 가 만든 그림)\n"
        "# 팀이 찍은 사진으로 평가할 때는 이 형식으로 eval/labels.yaml 을 만드세요.\n"
        "#   file  : 이 파일이 있는 폴더 기준 사진 경로\n"
        "#   items : 사진에 실제로 적힌 메뉴 (name 은 메뉴판 표기 그대로, price 는 적힌 그대로 또는 숫자)\n\n"
    )
    (OUT / "labels.yaml").write_text(header + yaml.safe_dump(labels, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print("만든 파일:", ", ".join(p.name for p in sorted(OUT.iterdir())))


if __name__ == "__main__":
    main()
