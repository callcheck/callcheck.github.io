#!/usr/bin/env python3
"""콜체크 공유 카드(Open Graph) 이미지 생성기 — 1200×630 PNG.

assets/og-callcheck.png(대표)와 카테고리별 assets/og-cat-{slug}.png를 만든다.
폰트는 Pretendard(/workspace/fonts 또는 FONT_DIR)를 쓴다.

    python3 tools/make_og.py
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "data" / "numbers.json").read_text(encoding="utf-8"))
W, H = 1200, 630
NAVY = "#0E2C4A"
BLUE = "#1259C3"
INK = "#0F172A"
SLATE = "#475569"
MUTED = "#64748B"
LINE = "#E2E8F0"
BG = "#EEF3F8"
GREEN_BG = "#DCFCE7"
GREEN_INK = "#166534"


def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    for base in (Path("/workspace/fonts"), Path(__file__).parent, ROOT / "assets"):
        p = base / f"Pretendard-{weight}.otf"
        if p.exists():
            return ImageFont.truetype(str(p), size)
    raise SystemExit("Pretendard font not found")


def fit(text: str, weight: str, size: int, max_w: int, min_size: int = 30):
    while size > min_size:
        f = font(weight, size)
        if f.getlength(text) <= max_w:
            return f
        size -= 2
    return font(weight, min_size)


def rounded(draw, box, r, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def draw_logo(img: Image.Image, x: int, y: int):
    d = ImageDraw.Draw(img)
    # 앱 아이콘과 같은 말풍선 + 체크 마크
    rounded(d, (x, y, x + 62, y + 62), 15, fill=NAVY)
    rounded(d, (x + 10, y + 13, x + 48, y + 42), 9, fill=BLUE)
    d.polygon([(x + 18, y + 40), (x + 27, y + 40), (x + 17, y + 51)], fill=BLUE)
    d.line([(x + 21, y + 28), (x + 28, y + 34), (x + 40, y + 21)], fill="#FFFFFF", width=5, joint="curve")
    d.text((x + 76, y + 7), "콜체크", font=font("Bold", 40), fill=NAVY)
    d.text((x + 190, y + 24), "CallCheck", font=font("SemiBold", 22), fill=MUTED)


def draw_search(d: ImageDraw.ImageDraw, x: int, y: int, w: int, placeholder: str):
    rounded(d, (x, y, x + w, y + 76), 18, fill="#FFFFFF", outline="#CBD5E1", width=2)
    cx, cy = x + 40, y + 38
    d.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), outline=INK, width=3)
    d.line((cx + 8, cy + 8, cx + 17, cy + 17), fill=INK, width=3)
    d.text((x + 74, y + 22), placeholder, font=fit(placeholder, "SemiBold", 27, w - 190 - 74 - 16, 16), fill=INK)
    bx = x + w - 190
    rounded(d, (bx, y + 13, x + w - 12, y + 63), 12, fill=BLUE)
    d.text((bx + 27, y + 23), "확인하기", font=font("Bold", 24), fill="#FFFFFF")


def draw_lookup_card(d: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int, rec: dict, kicker: str):
    rounded(d, (x, y, x + w, y + h), 26, fill="#FFFFFF", outline=LINE, width=2)
    d.text((x + 28, y + 26), kicker, font=font("Bold", 15), fill=BLUE)
    f_num = fit(rec["number"], "Bold", 42, w - 56, 30)
    d.text((x + 28, y + 52), rec["number"], font=f_num, fill=INK)
    f_name = fit(f"{rec['name']}", "SemiBold", 21, w - 56, 15)
    d.text((x + 28, y + 108), rec["name"], font=f_name, fill=SLATE)
    d.line((x + 28, y + 148, x + w - 28, y + 148), fill=LINE, width=2)
    # 공식 확인 배지
    rounded(d, (x + 28, y + 164, x + 220, y + 204), 20, fill=GREEN_BG)
    d.ellipse((x + 40, y + 174, x + 60, y + 194), fill=GREEN_INK)
    d.line([(x + 45, y + 184), (x + 49, y + 188), (x + 56, y + 180)], fill=GREEN_BG, width=2, joint="curve")
    d.text((x + 68, y + 172), "공식 확인 번호", font=font("Bold", 18), fill=GREEN_INK)
    # 운영시간 / 재발신 판단 / 문의 유형
    rows = [
        ("운영시간", rec["hours"]["weekday"]),
        ("다시 걸어도 되나요?", rec["callback"]["verdict"]),
        ("자주 찾는 문의", rec["reasons"][0]["title"]),
    ]
    ry = y + 224
    for label, value in rows:
        d.text((x + 28, ry), label, font=font("Bold", 14), fill=MUTED)
        f_v = fit(str(value), "SemiBold", 19, w - 56, 14)
        d.text((x + 28, ry + 20), str(value), font=f_v, fill=INK)
        ry += 58


def render(out: Path, headline: list[tuple[str, str]], sub: str, kicker_right: str,
           rec: dict, lookup_kicker: str, search_placeholder: str, foot: str):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    rounded(d, (26, 26, W - 26, H - 26), 34, fill="#FFFFFF", outline=LINE, width=2)
    draw_logo(img, 66, 64)
    d.text((W - 66 - font("Bold", 19).getlength(kicker_right), 84), kicker_right, font=font("Bold", 19), fill=BLUE)
    # 헤드라인
    hy = 168
    for text, color in headline:
        f_h = fit(text, "Bold", 64, 660, 34)
        d.text((66, hy), text, font=f_h, fill=color)
        hy += f_h.size + 14
    sub_f = fit(sub, "Medium", 24, 660, 18)
    d.text((66, hy + 6), sub, font=sub_f, fill=SLATE)
    draw_search(d, 66, 470, 610, search_placeholder)
    d.text((66, 566), foot, font=font("Regular", 17), fill=MUTED)
    draw_lookup_card(d, 730, 140, 410, 420, rec, lookup_kicker)
    img.save(out, "PNG", optimize=True)
    return out


def main():
    by_slug = {n["slug"]: n for n in DATA["numbers"]}
    total = len(DATA["numbers"])
    cats = DATA["categories"]
    assets = ROOT / "assets"

    main_rec = by_slug["wooribank-1588-5000"]
    render(
        assets / "og-callcheck.png",
        [("모르는 번호,", INK), ("3초 안에 공식 주인 확인", INK)],
        "공식 대표번호와 운영시간, 전화가 오는 이유를 바로 보여드립니다.",
        f"대한민국 공식 번호 {total}곳 · {len(cats)}개 분야",
        main_rec, "부재중 번호 확인",
        "예: 1899-8182, 시몬스, 택배",
        "각 기관 공식 홈페이지에서 확인한 번호만 정리합니다.",
    )
    # 대표 이미지의 둘째 줄에서 '3초 안에'만 파란색으로 다시 그린다.
    img = Image.open(assets / "og-callcheck.png")
    d = ImageDraw.Draw(img)
    d.rectangle((60, 232, 700, 320), fill="#FFFFFF")
    f = font("Bold", 64)
    x = 66
    for part, color in (("3초 안에 ", BLUE), ("공식 주인 확인", INK)):
        d.text((x, 240), part, font=f, fill=color)
        x += f.getlength(part)
    img.save(assets / "og-callcheck.png", "PNG", optimize=True)

    sample = {
        "appliance": "samsung-service-1588-3366",
        "telecom": "skt-1599-0011",
        "finance": "wooribank-1588-5000",
        "delivery": "epost-1588-1300",
        "shopping": "netflix-003083210161",
        "public": "gov24-1588-2188",
        "insurance": "samsungfire-1588-5114",
        "travel": "koreanair-1588-2001",
        "medical": "pnuh-051-240-7000",
    }
    for c in cats:
        rec = by_slug[sample.get(c["slug"], c["slug"])]
        render(
            assets / f"og-cat-{c['slug']}.png",
            [(f"{c['name']} 고객센터", INK), ("공식 번호와 운영시간", BLUE)],
            c["description"] + "을 한곳에 정리했습니다.",
            f"콜체크 공식 번호 {total}곳",
            rec, f"{c['name']} 번호 찾기",
            f"예: {rec['number']}, {rec['name']}",
            "번호를 누르면 발신 사유·ARS·사칭 주의까지 확인할 수 있습니다.",
        )
    print("wrote", 1 + len(cats), "og images")


if __name__ == "__main__":
    main()
