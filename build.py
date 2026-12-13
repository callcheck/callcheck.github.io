#!/usr/bin/env python3
"""콜체크(CallCheck) 정적 사이트 빌더.

data/numbers.json 하나만 고치고 다시 실행하면
메인·카테고리·번호 상세·사이트맵·404까지 전부 다시 만들어집니다.

    python3 build.py
"""
from __future__ import annotations

import html
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "numbers.json"
SITE_NAME = "콜체크"
SITE_NAME_EN = "CallCheck"
VERIFIED_ON = "2026-12-13"

# ---------------------------------------------------------------- utilities


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def digits_of(number: str) -> str:
    return re.sub(r"\D", "", number)


def fmt_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{y}년 {int(m)}월 {int(d)}일"


def short_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{y}.{int(m):02d}.{int(d):02d}"


def alias_line(n: dict) -> str:
    return f"하이픈 없이 {n['digits']}" if "-" in n["number"] else f"국번 없이 {n['digits']}"


def hours_short(n: dict) -> str:
    wd = n["hours"]["weekday"]
    if "확인" in wd:
        return "운영시간 공식 확인 필요"
    return f"평일 {wd}"


def phone_html(number: str) -> str:
    """큰 전화번호에서 하이픈만 Pretendard로 그려 숫자 폰트의 넓은 하이픈을 피한다."""
    parts = number.split("-")
    return '<span class="pd">-</span>'.join(esc(p) for p in parts)


def load() -> dict:
    with DATA.open(encoding="utf-8") as f:
        data = json.load(f)
    data["site"]["verified_on"] = VERIFIED_ON
    for n in data["numbers"]:
        n["digits"] = digits_of(n["number"])
        n["category_name"] = next(
            c["name"] for c in data["categories"] if c["slug"] == n["category"]
        )
    return data


def path_for(slug: str) -> str:
    return f"number/{slug}/"


def url_for(base: str, slug: str) -> str:
    return f"{base}/{path_for(slug)}"


# ---------------------------------------------------------------- components

ICONS = {
    "appliance": '<path d="M6 3h9a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z"/><path d="M4 9h13"/><path d="M8 5.5h.01M8 12.5h.01"/>',
    "telecom": '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/><path d="M9.5 5.5h5"/>',
    "finance": '<rect x="2.5" y="5" width="19" height="14" rx="2.5"/><path d="M2.5 10h19"/><path d="M6.5 15h3"/>',
    "delivery": '<path d="M3 7h10v10H3z"/><path d="M13 10h4l4 4v3h-8z"/><circle cx="7" cy="18.5" r="1.8"/><circle cx="17.5" cy="18.5" r="1.8"/>',
    "shopping": '<path d="M5 8h14l-1.2 12H6.2L5 8Z"/><path d="M9 8V6a3 3 0 0 1 6 0v2"/>',
    "public": '<path d="M12 2.8 3.5 7.2v2h17v-2L12 2.8Z"/><path d="M5.5 11v7M9.8 11v7M14.2 11v7M18.5 11v7"/><path d="M3.5 20.5h17"/>',
}


def icon(name: str, cls: str = "ico") -> str:
    return (
        f'<svg class="{cls}" viewBox="0 0 24 24" aria-hidden="true" fill="none" '
        'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
        f'stroke-linejoin="round">{ICONS.get(name, ICONS["public"])}</svg>'
    )


LOGO = (
    '<a class="brand" href="{root}/index.html" aria-label="콜체크 홈">'
    '<span class="brand-mark" aria-hidden="true">'
    '<svg viewBox="0 0 28 28" fill="none">'
    '<path d="M6.4 4.5h11.4a4 4 0 0 1 4 4v6.2a4 4 0 0 1-4 4h-6.1l-4.7 3.4v-3.4H6.4a4 4 0 0 1-4-4V8.5a4 4 0 0 1 4-4Z" '
    'fill="#0E2C4A"/>'
    '<path d="M9.2 11.7l2.6 2.6 5-5" stroke="#fff" stroke-width="2.1" '
    'stroke-linecap="round" stroke-linejoin="round"/>'
    "</svg></span>"
    '<span class="brand-text">콜체크<span class="brand-en">CallCheck</span></span>'
    "</a>"
)


def header(root: str) -> str:
    return f"""<header class="site-header">
  <div class="wrap header-inner">
    {LOGO.format(root=root)}
    <nav class="site-nav" aria-label="주요 메뉴">
      <a href="{root}/index.html#numbers">번호 찾기</a>
      <a href="{root}/index.html#guide">확인 순서</a>
      <a href="{root}/about.html">서비스 소개</a>
    </nav>
    <form class="header-search" role="search" action="{root}/index.html" method="get">
      <input type="search" name="q" placeholder="번호·브랜드 검색" aria-label="번호 또는 브랜드 검색" autocomplete="off">
      <button type="submit" aria-label="검색">{'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/></svg>'}</button>
    </form>
    <a class="mobile-search-link" href="{root}/index.html#numbers" aria-label="번호 검색">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/></svg>
    </a>
  </div>
</header>"""


def footer(data: dict, root: str) -> str:
    return f"""<footer class="site-footer">
  <div class="wrap footer-grid">
    <div class="footer-brand">
      <p class="footer-logo">콜체크 <span>CallCheck</span></p>
      <p class="footer-desc">부재중 전화의 공식 주인을 찾고, 다시 걸기 전에 확인할 것을 정리합니다.<br>표시된 번호와 운영시간은 공식 홈페이지에서 확인한 뒤 직접 정리한 것입니다.</p>
    </div>
    <div class="footer-links">
      <div>
        <p class="footer-title">카테고리</p>
        {''.join(f'<a href="{root}/category/{c["slug"]}/index.html">{esc(c["name"])}</a>' for c in data["categories"])}
      </div>
      <div>
        <p class="footer-title">안내</p>
        <a href="{root}/about.html">서비스 소개</a>
        <a href="{root}/privacy.html">개인정보 처리방침</a>
        <a href="{root}/index.html#guide">부재중 전화 확인 순서</a>
      </div>
    </div>
  </div>
  <div class="wrap footer-bottom">
    <p>© 2026 콜체크. 각 브랜드·기관과 무관한 정보 안내 사이트입니다.</p>
    <p>최종 확인일 {fmt_date(VERIFIED_ON)}</p>
  </div>
</footer>"""


def page(title: str, description: str, root: str, body: str, data: dict,
         canonical: str, extra_head: str = "", body_class: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="robots" content="index,follow">
<link rel="canonical" href="{canonical}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="콜체크">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{canonical}">
<meta name="theme-color" content="#0E2C4A">
<link rel="icon" href="{root}/assets/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap">
<link rel="stylesheet" href="{root}/assets/style.css">
{extra_head}
</head>
<body class="{body_class}">
{header(root)}
{body}
{footer(data, root)}
<script src="{root}/assets/app.js" defer></script>
</body>
</html>
"""


def verified_badge() -> str:
    return ('<span class="badge badge-verified">'
            '<svg viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m5 10.4 3.2 3.2L15 6.8"/></svg>'
            "공식 대표번호<span class=\"badge-sep\">·</span>사칭 아님</span>")


def number_card(n: dict, root: str, cat: dict) -> str:
    return f"""<a class="num-card" href="{root}/{path_for(n['slug'])}index.html" data-search="{esc(' '.join([n['name'], n['number'], n['digits'], n['category_name'], ' '.join(n.get('keywords', []))]))}" data-cat="{n['category']}">
  <span class="num-card-cat">{icon(cat['icon'], 'ico ico-sm')}{esc(n['category_name'])}</span>
  <strong class="num-card-name">{esc(n['name'])}</strong>
  <span class="num-card-phone">{esc(n['number'])}</span>
  <span class="num-card-desc">{esc(n['tagline'])}</span>
  <span class="num-card-go">바로 보기<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m9 5 7 7-7 7"/></svg></span>
</a>"""


def chips(data: dict, root: str) -> str:
    items = ['<button class="chip is-active" type="button" data-cat="all">전체</button>']
    for c in data["categories"]:
        items.append(
            f'<button class="chip" type="button" data-cat="{c["slug"]}">{esc(c["short"])}</button>'
        )
    return f'<div class="chips" role="group" aria-label="카테고리 필터">{"".join(items)}</div>'


# ---------------------------------------------------------------- pages


def build_index(data: dict) -> str:
    base = data["site"]["base_url"]
    root = "."
    cat_map = {c["slug"]: c for c in data["categories"]}
    popular = [n for n in data["numbers"] if n.get("popular")][:8]
    all_cards = "".join(number_card(n, root, cat_map[n["category"]]) for n in data["numbers"])

    guide = [
        ("1", "번호만 보고 검색하지 마세요",
         "같은 번호를 여러 업체가 쓰는 경우가 있습니다. 02·15·18로 시작하는 대표번호라도 검색 결과의 업체명이 내가 이용하는 곳과 같은지 먼저 확인합니다."),
        ("2", "공식 홈페이지의 번호와 대조하세요",
         "문자에 적힌 번호를 누르지 말고, 브랜드 공식 홈페이지 하단이나 고객센터 화면에 적힌 번호와 숫자를 하나씩 맞춰봅니다."),
        ("3", "다시 걸 때는 공식 창구로",
         "부재중 번호가 공식 번호로 확인되면 그대로 걸어도 됩니다. 낯선 번호가 환급·결제·앱 설치를 요구하면 끊고 공식 번호로 직접 거세요."),
    ]
    guide_html = "".join(
        f'<li><span class="step-no">{no}</span><div><strong>{esc(t)}</strong><p>{esc(d)}</p></div></li>'
        for no, t, d in guide
    )

    cat_sections = ""
    for c in data["categories"]:
        items = [n for n in data["numbers"] if n["category"] == c["slug"]]
        links = "".join(
            f'<a class="mini-link" href="{root}/{path_for(n["slug"])}index.html">'
            f'<span>{esc(n["name"])}</span><strong>{esc(n["number"])}</strong></a>'
            for n in items
        )
        cat_sections += f"""<section class="cat-block" id="cat-{c['slug']}">
  <div class="cat-block-head">
    <h2>{icon(c['icon'], 'ico')}{esc(c['name'])}</h2>
    <p>{esc(c['description'])}</p>
    <a class="text-link" href="{root}/category/{c['slug']}/index.html">전체 {len(items)}곳 보기<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m9 5 7 7-7 7"/></svg></a>
  </div>
  <div class="mini-grid">{links}</div>
</section>"""

    body = f"""<main>
<section class="hero">
  <div class="wrap hero-inner">
    <p class="eyebrow">부재중 전화 역조회 · 공식 고객센터 안내</p>
    <h1>모르는 번호,<br><span class="hl">3초 안에</span> 공식 주인을 확인하세요.</h1>
    <p class="hero-sub">번호를 입력하거나 브랜드 이름을 검색하면 <br class="hero-br">공식 대표번호와 전화가 오는 이유를 바로 보여드립니다.</p>
    <form class="search-big" role="search" id="search-form" action="{root}/index.html" method="get">
      <label class="sr-only" for="q">번호 또는 브랜드 검색</label>
      <svg class="search-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/></svg>
      <input id="q" name="q" type="search" inputmode="search" autocomplete="off" placeholder="예: 18998182, 시몬스, 택배">
      <button type="submit">확인하기</button>
    </form>
    <div class="quick-row">
      <span class="quick-label">지금 많이 찾는 번호</span>
      {''.join(f'<a class="quick" href="{root}/{path_for(n["slug"])}index.html">{esc(n["name"])} <b>{esc(n["number"])}</b></a>' for n in popular[:5])}
    </div>
    <ul class="hero-facts">
      <li><strong>{len(data['numbers'])}</strong><span>공식 번호</span></li>
      <li><strong>{len(data['categories'])}</strong><span>생활 카테고리</span></li>
      <li><strong>{short_date(VERIFIED_ON)}</strong><span>최종 확인</span></li>
    </ul>
  </div>
</section>

<section class="section" id="numbers">
  <div class="wrap">
    <div class="section-head">
      <div>
        <p class="kicker">번호 찾기</p>
        <h2>부재중 번호를 검색하세요</h2>
      </div>
      <p class="section-desc">하이픈 없이 입력해도, 브랜드 이름으로 찾아도 됩니다.</p>
    </div>
    {chips(data, root)}
    <p class="result-line" id="result-line" aria-live="polite">전체 {len(data['numbers'])}곳</p>
    <div class="num-grid" id="num-grid">
      {all_cards}
    </div>
    <p class="empty" id="empty" hidden>검색 결과가 없습니다. 번호 앞자리나 브랜드 이름 일부로 다시 찾아보세요.</p>
  </div>
</section>

<section class="section section-alt" id="guide">
  <div class="wrap">
    <div class="section-head">
      <div>
        <p class="kicker">확인 순서</p>
        <h2>부재중 전화 왔을 때, 이 순서로</h2>
      </div>
      <p class="section-desc">급할수록 번호부터 누르지 말고 30초만 확인하세요.</p>
    </div>
    <ol class="steps">{guide_html}</ol>
  </div>
</section>

<section class="section">
  <div class="wrap">
    <div class="section-head">
      <div>
        <p class="kicker">카테고리</p>
        <h2>생활 영역별로 찾기</h2>
      </div>
    </div>
    {cat_sections}
  </div>
</section>

<section class="section section-note">
  <div class="wrap note-box">
    <div>
      <h2>번호와 운영시간은 바뀔 수 있습니다</h2>
      <p>콜체크는 각 브랜드·기관의 공식 홈페이지와 고객센터 안내 화면을 확인해 정리합니다. 확인일 이후 운영시간이 바뀌었을 수 있으므로, 중요한 업무 전에는 공식 페이지에서 한 번 더 확인하세요. 잘못된 정보는 <a href="{root}/about.html">서비스 소개</a>의 제보 방법으로 알려주시면 반영하겠습니다.</p>
    </div>
    <a class="btn btn-ghost" href="{root}/about.html">정보 확인 기준 보기</a>
  </div>
</section>
</main>"""

    title = "콜체크 — 부재중 전화 번호·공식 고객센터 3초 확인"
    desc = (f"{len(data['numbers'])}개 브랜드·기관의 공식 대표번호와 운영시간, 전화가 오는 이유를 한 화면에서 확인하세요. "
            "1899-8182 같은 번호를 하이픈 없이 검색해도 바로 찾아집니다.")
    extra = f"""<script type="application/ld+json">{json.dumps({
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": "콜체크",
        "alternateName": "CallCheck",
        "url": base + "/",
        "description": desc,
        "inLanguage": "ko-KR",
    }, ensure_ascii=False)}</script>"""
    return page(title, desc, root, body, data, base + "/", extra, "page-home")


def build_category(data: dict, cat: dict) -> str:
    base = data["site"]["base_url"]
    root = "../.."
    cat_map = {c["slug"]: c for c in data["categories"]}
    items = [n for n in data["numbers"] if n["category"] == cat["slug"]]
    cards = "".join(number_card(n, root, cat_map[n["category"]]) for n in items)

    body = f"""<main>
<section class="page-head">
  <div class="wrap">
    <nav class="crumb" aria-label="위치"><a href="{root}/index.html">콜체크</a><span>/</span><span>{esc(cat['name'])}</span></nav>
    <p class="kicker">{icon(cat['icon'], 'ico ico-sm')}카테고리</p>
    <h1>{esc(cat['name'])} 고객센터 번호</h1>
    <p class="page-sub">{esc(cat['description'])}. 각 번호의 운영시간과 전화가 오는 이유, ARS 연결 방법을 함께 정리했습니다.</p>
  </div>
</section>
<section class="section">
  <div class="wrap">
    <form class="search-mid" role="search" action="{root}/index.html" method="get">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/></svg>
      <input type="search" name="q" placeholder="이 카테고리에서 번호·브랜드 검색" aria-label="번호 또는 브랜드 검색">
      <button type="submit">검색</button>
    </form>
    <p class="result-line">{esc(cat['name'])} {len(items)}곳</p>
    <div class="num-grid">{cards}</div>
  </div>
</section>
</main>"""

    title = f"{cat['name']} 고객센터 전화번호 모음 | 콜체크"
    desc = f"{cat['description']}을 한곳에 정리했습니다. 공식 대표번호와 운영시간, 전화가 오는 이유를 확인하세요."
    return page(title, desc, root, body, data, f"{base}/category/{cat['slug']}/", "", "page-cat")


def hours_table(n: dict) -> str:
    h = n["hours"]
    rows = [
        ("평일", h["weekday"]),
        ("토요일", h["saturday"]),
        ("일요일", h["sunday"]),
    ]
    cells = "".join(
        f'<tr><th scope="row">{esc(k)}</th><td>{esc(v)}</td></tr>' for k, v in rows
    )
    return f"""<table class="hours-table"><tbody>{cells}</tbody></table>
<p class="hours-note">{esc(h['note'])}</p>"""


def build_number(data: dict, n: dict) -> str:
    base = data["site"]["base_url"]
    root = "../.."
    cat = next(c for c in data["categories"] if c["slug"] == n["category"])
    related = [x for x in data["numbers"] if x["category"] == n["category"] and x["slug"] != n["slug"]][:4]

    reasons = "".join(
        f'<li><span class="reason-no">{i}</span><div><strong>{esc(r["title"])}</strong><p>{esc(r["detail"])}</p></div></li>'
        for i, r in enumerate(n["reasons"], 1)
    )
    hero_reasons = "".join(
        f'<li><span class="reason-no">{i}</span><div><strong>{esc(r["title"])}</strong><p>{esc(r["detail"])}</p></div></li>'
        for i, r in enumerate(n["reasons"][:3], 1)
    )

    ars = ""
    if n.get("ars"):
        rows = "".join(
            f'<tr><td class="ars-key">{esc(a["keys"])}</td><td>{esc(a["action"])}</td></tr>'
            for a in n["ars"]
        )
        ars = f"""<div class="ars-table-wrap"><table class="ars-table">
<thead><tr><th scope="col">누르는 번호</th><th scope="col">연결되는 업무</th></tr></thead>
<tbody>{rows}</tbody></table></div>"""
    ars_block = f"""<section class="content-block" id="ars">
  <h2>{'ARS 단축번호와 연결 팁' if n.get('ars') else '전화 연결 팁'}</h2>
  {ars}
  <p class="{'muted' if n.get('ars') else 'ars-tip'}">{esc(n['ars_note'])}</p>
</section>"""

    steps = "".join(
        f'<li><span class="step-no">{i}</span><p>{esc(s)}</p></li>'
        for i, s in enumerate(n["steps"], 1)
    )
    online = "".join(
        f'<a class="link-card" href="{esc(o["url"])}" target="_blank" rel="noopener noreferrer">'
        f'<span>{esc(o["label"])}</span>'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4h6v6"/><path d="M20 4 11 13"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>'
        "</a>"
        for o in n["online"]
    )
    cautions = "".join(f"<li>{esc(c)}</li>" for c in n["cautions"])
    alt = ""
    if n.get("alt_numbers"):
        alt = "".join(
            f'<li><span>{esc(a["label"])}</span><b>{esc(a["number"])}</b></li>'
            for a in n["alt_numbers"]
        )
    related_html = "".join(
        f'<a class="mini-link" href="{root}/{path_for(x["slug"])}index.html"><span>{esc(x["name"])}</span><strong>{esc(x["number"])}</strong></a>'
        for x in related
    )
    faq_html = "".join(
        f"<details class=\"faq\"><summary>{esc(f['q'])}</summary><div class=\"faq-a\">{esc(f['a'])}</div></details>"
        for f in n["faq"]
    )

    keywords_meta = ", ".join([n["name"], n["number"], n["digits"], "고객센터", "전화번호", "운영시간"] + n.get("keywords", [])[:6])

    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": f["q"],
             "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
            for f in n["faq"]
        ],
    }
    crumb_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "콜체크", "item": base + "/"},
            {"@type": "ListItem", "position": 2, "name": cat["name"], "item": f"{base}/category/{cat['slug']}/"},
            {"@type": "ListItem", "position": 3, "name": f"{n['name']} {n['number']}", "item": url_for(base, n["slug"]) + ""},
        ],
    }
    contact_ld = {
        "@context": "https://schema.org",
        "@type": "ContactPoint",
        "contactType": "customer service",
        "telephone": n["tel"],
        "areaServed": "KR",
        "availableLanguage": "Korean",
    }
    extra = (
        f'<script type="application/ld+json">{json.dumps(faq_ld, ensure_ascii=False)}</script>\n'
        f'<script type="application/ld+json">{json.dumps(crumb_ld, ensure_ascii=False)}</script>\n'
        f'<script type="application/ld+json">{json.dumps(contact_ld, ensure_ascii=False)}</script>\n'
        f'<meta name="keywords" content="{esc(keywords_meta)}">'
    )

    body = f"""<main>
<section class="detail-hero">
  <div class="wrap">
    <nav class="crumb" aria-label="위치"><a href="{root}/index.html">콜체크</a><span>/</span><a href="{root}/category/{cat['slug']}/index.html">{esc(cat['name'])}</a><span>/</span><span>{esc(n['name'])}</span></nav>
    <div class="detail-grid">
      <div class="detail-lead">
        {verified_badge()}
        <h1 class="detail-title">
          <span class="detail-title-name">{esc(n['name'])} <span class="detail-title-sub">고객센터</span></span>
          <span class="phone-line">
            <a class="phone-big" href="tel:{esc(n['tel'])}" aria-label="{esc(n['name'])} 대표번호 {esc(n['number'])}로 전화">{phone_html(n['number'])}</a>
            <button class="copy-btn" type="button" data-copy="{esc(n['digits'])}" aria-label="전화번호 복사" title="전화번호 복사">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M15 5H6a1 1 0 0 0-1 1v9"/></svg>
            </button>
          </span>
          <span class="phone-sub">{esc(alias_line(n))} · {esc(hours_short(n))}</span>
        </h1>
        <p class="detail-tagline">{esc(n['tagline'])}</p>
        <div class="lead-actions">
          <a class="btn btn-call" href="tel:{esc(n['tel'])}">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6.6 3.5h3l1.4 4.2-2 1.5a12 12 0 0 0 5.8 5.8l1.5-2 4.2 1.4v3a2 2 0 0 1-2.2 2A17 17 0 0 1 4.6 5.7a2 2 0 0 1 2-2.2Z"/></svg>
            바로 전화 걸기
          </a>
          <a class="btn btn-ghost" href="#hours">운영시간 보기</a>
        </div>
      </div>
      <div class="reason-panel">
        <div class="reason-head">
          <h2>왜 전화가 왔나요?</h2>
          <span>발신 사유 TOP 3</span>
        </div>
        <ol class="reason-list">{hero_reasons}</ol>
        <p class="reason-foot">대부분 이 세 가지 중 하나입니다. 아래에서 대응 방법을 확인하세요.</p>
      </div>
    </div>
  </div>
</section>

<section class="detail-body">
  <div class="wrap detail-cols">
    <div class="detail-main">
      <section class="content-block" id="summary">
        <h2>3초 결론</h2>
        <p class="lead-text">{esc(n['summary'])}</p>
        <div class="callout callout-blue">
          <strong>{esc(n['badge'])}</strong>
          <p>{esc(n['callback']['detail'])}</p>
          <span class="verdict">다시 걸어도 되나요? <b>{esc(n['callback']['verdict'])}</b></span>
        </div>
      </section>

      <section class="content-block" id="hours">
        <h2>운영시간</h2>
        {hours_table(n)}
      </section>

      {ars_block}

      <section class="content-block" id="steps">
        <h2>이렇게 처리하세요</h2>
        <ol class="steps compact">{steps}</ol>
      </section>

      <section class="content-block" id="online">
        <h2>전화 없이 처리하기</h2>
        <p class="muted">앱이나 홈페이지에서 바로 되는 일은 전화 대기보다 빠릅니다.</p>
        <div class="link-grid">{online}</div>
      </section>

      <section class="content-block" id="caution">
        <h2>사칭·사기 주의</h2>
        <ul class="caution-list">{cautions}</ul>
      </section>

      <section class="content-block" id="faq">
        <h2>자주 묻는 질문</h2>
        <div class="faq-list">{faq_html}</div>
      </section>

      <section class="content-block" id="source">
        <h2>출처와 확인일</h2>
        <p class="muted">{esc(n['name'])} 공식 안내를 {fmt_date(VERIFIED_ON)}에 확인해 정리했습니다. 번호와 운영시간은 사정에 따라 바뀔 수 있으니 중요한 업무 전에는 공식 페이지에서 다시 확인하세요.</p>
        <a class="source-link" href="{esc(n['official_url'])}" target="_blank" rel="noopener noreferrer">{esc(n['official_url'])}</a>
      </section>
    </div>

    <aside class="detail-aside">
      <div class="aside-card">
        <p class="aside-title">한눈에 보기</p>
        <dl class="fact-list">
          <div><dt>공식 대표번호</dt><dd><a href="tel:{esc(n['tel'])}">{esc(n['number'])}</a></dd></div>
          <div><dt>평일</dt><dd{' class="unknown"' if '확인' in n['hours']['weekday'] else ''}>{esc(n['hours']['weekday'])}</dd></div>
          <div><dt>토요일</dt><dd{' class="unknown"' if '확인' in n['hours']['saturday'] else ''}>{esc(n['hours']['saturday'])}</dd></div>
          <div><dt>일요일</dt><dd{' class="unknown"' if '확인' in n['hours']['sunday'] else ''}>{esc(n['hours']['sunday'])}</dd></div>
          <div><dt>확인일</dt><dd>{fmt_date(VERIFIED_ON)}</dd></div>
        </dl>
        <a class="btn btn-navy btn-block" href="tel:{esc(n['tel'])}">전화 걸기</a>
      </div>
      {'<div class="aside-card"><p class="aside-title">함께 쓰는 번호</p><ul class="alt-list">' + alt + "</ul></div>" if alt else ''}
      <div class="aside-card">
        <p class="aside-title">{esc(cat['name'])} 다른 번호</p>
        <div class="mini-grid one">{related_html}</div>
      </div>
    </aside>
  </div>
</section>
</main>"""

    variants = f" ({n['digits']})" if '-' in n['number'] else ""
    title = f"{n['name']} {n['number']}{variants} 고객센터 전화번호·운영시간 | 콜체크"
    desc = (f"{n['name']} 공식 고객센터 {n['number']}{variants} 전화번호와 운영시간, "
            "전화가 오는 이유, ARS 연결 방법을 정리했습니다. 다시 걸어도 되는지 바로 확인하세요.")
    return page(title, desc, root, body, data, url_for(base, n["slug"]), extra, "page-number")


def build_about(data: dict) -> str:
    base = data["site"]["base_url"]
    body = f"""<main>
<section class="page-head">
  <div class="wrap narrow">
    <nav class="crumb" aria-label="위치"><a href="./index.html">콜체크</a><span>/</span><span>서비스 소개</span></nav>
    <h1>서비스 소개</h1>
    <p class="page-sub">부재중 전화를 받고 검색했을 때, 광고성 스팸 페이지 대신 공식 번호와 실제 절차를 보여주는 사이트입니다.</p>
  </div>
</section>
<section class="section">
  <div class="wrap narrow prose">
    <h2>무엇을 보여주나요</h2>
    <p>콜체크는 생활에서 자주 걸려오는 번호를 분야별로 정리합니다. 각 번호마다 공식 대표번호, 운영시간, 전화가 오는 주된 이유 3가지, ARS 연결 방법, 전화 없이 처리하는 경로, 사칭 주의사항을 한 화면에 담았습니다.</p>
    <h2>정보를 확인하는 방법</h2>
    <p>번호와 운영시간은 각 브랜드·기관의 공식 홈페이지, 고객센터 안내 화면, 공식 공지에서 확인합니다. 확인되지 않은 운영시간이나 ARS 단축번호는 추측해 적지 않고, '공식 확인 필요'로 표시합니다. 각 상세 페이지 하단에 공식 출처 링크와 최종 확인일을 적어 두었습니다.</p>
    <h2>틀린 정보를 발견했다면</h2>
    <p>운영시간이나 번호가 바뀌었는데 반영되지 않은 경우, 상세 페이지의 공식 출처와 대조한 뒤 알려주세요. 확인 후 다음 갱신에 반영합니다.</p>
    <h2>알아두세요</h2>
    <ul class="prose-list">
      <li>콜체크는 각 브랜드·기관이 운영하는 공식 사이트가 아닙니다.</li>
      <li>표시된 번호로 걸면 통화료는 이용자에게 부과됩니다. 무료 여부는 각 페이지에 적어 두었습니다.</li>
      <li>금융·공공기관을 사칭한 전화는 콜체크의 정보와 무관하게 사기일 수 있습니다. 의심되면 통화를 끊고 공식 번호로 직접 거세요.</li>
      <li>운영시간은 공휴일·임시휴무에 따라 달라질 수 있습니다.</li>
    </ul>
    <h2>운영</h2>
    <p>콜체크는 생활 정보를 정리해 공개하는 개인 운영 사이트입니다. 광고가 표시될 수 있으며, 광고 수익은 사이트 운영에 사용됩니다.</p>
  </div>
</section>
</main>"""
    title = "서비스 소개 | 콜체크"
    desc = "콜체크가 번호와 운영시간을 확인하는 방법, 정보의 한계와 오류 제보 안내를 정리했습니다."
    return page(title, desc, ".", body, data, f"{base}/about.html", "", "page-doc")


def build_privacy(data: dict) -> str:
    base = data["site"]["base_url"]
    body = f"""<main>
<section class="page-head">
  <div class="wrap narrow">
    <nav class="crumb" aria-label="위치"><a href="./index.html">콜체크</a><span>/</span><span>개인정보 처리방침</span></nav>
    <h1>개인정보 처리방침</h1>
    <p class="page-sub">시행일 {fmt_date(VERIFIED_ON)}</p>
  </div>
</section>
<section class="section">
  <div class="wrap narrow prose">
    <h2>1. 수집하는 개인정보</h2>
    <p>콜체크는 회원가입과 로그인이 없으며, 이름·전화번호·주소 같은 개인정보를 직접 입력받지 않습니다. 검색어는 서버로 전송되지 않고 이용자의 브라우저 안에서만 처리됩니다.</p>
    <h2>2. 쿠키와 접속 기록</h2>
    <p>현재 사이트는 자체 쿠키를 사용하지 않습니다. 사이트가 GitHub Pages에서 제공되는 과정에서 호스팅 사업자가 접속 기록을 처리할 수 있습니다.</p>
    <h2>3. 광고와 통계</h2>
    <p>사이트에 광고나 통계 도구가 도입되면, 해당 사업자의 쿠키 사용과 선택 해제 방법을 이 페이지에 고지합니다. 도입 전에는 광고·통계 목적의 쿠키를 사용하지 않습니다.</p>
    <h2>4. 외부 링크</h2>
    <p>각 상세 페이지에는 브랜드·기관의 공식 홈페이지로 가는 링크가 있습니다. 링크를 누르면 해당 사이트의 개인정보 처리방침이 적용됩니다.</p>
    <h2>5. 문의</h2>
    <p>개인정보와 관련한 문의는 사이트 운영자에게 전달해 주세요. 확인 후 처리하겠습니다.</p>
  </div>
</section>
</main>"""
    title = "개인정보 처리방침 | 콜체크"
    desc = "콜체크의 개인정보 처리방침입니다. 회원가입 없이 검색어를 브라우저에서만 처리합니다."
    return page(title, desc, ".", body, data, f"{base}/privacy.html", "", "page-doc")


def build_404(data: dict) -> str:
    body = """<main>
<section class="notfound">
  <div class="wrap narrow">
    <p class="code">404</p>
    <h1>페이지를 찾을 수 없습니다</h1>
    <p>주소가 바뀌었거나 없는 번호입니다. 메인에서 번호나 브랜드로 다시 찾아보세요.</p>
    <div class="lead-actions center">
      <a class="btn btn-navy" href="/index.html">메인으로 가기</a>
      <a class="btn btn-ghost" href="/index.html#numbers">번호 찾기</a>
    </div>
  </div>
</section>
</main>"""
    return page("페이지를 찾을 수 없습니다 | 콜체크", "요청하신 페이지를 찾을 수 없습니다.",
                "", body, data, data["site"]["base_url"] + "/404.html", "", "page-404")


def build_sitemap(data: dict) -> str:
    base = data["site"]["base_url"]
    urls = [("/", "1.0"), ("/about.html", "0.4"), ("/privacy.html", "0.2")]
    for c in data["categories"]:
        urls.append((f"/category/{c['slug']}/", "0.7"))
    for n in data["numbers"]:
        urls.append((f"/{path_for(n['slug'])}", "0.9"))
    items = "".join(
        f"  <url><loc>{base}{u}</loc><lastmod>{VERIFIED_ON}</lastmod><changefreq>monthly</changefreq><priority>{p}</priority></url>\n"
        for u, p in urls
    )
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{items}</urlset>\n'


def build_robots(data: dict) -> str:
    base = data["site"]["base_url"]
    return f"User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n"


FAVICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect width="64" height="64" rx="14" fill="#0E2C4A"/>
<path d="M16 14h26a7 7 0 0 1 7 7v13a7 7 0 0 1-7 7H29l-9 7v-7h-4a7 7 0 0 1-7-7V21a7 7 0 0 1 7-7Z" fill="#1259C3"/>
<path d="m25 28 6 6 11-12" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main() -> None:
    data = load()
    cat_map = {c["slug"]: c for c in data["categories"]}

    write(ROOT / "index.html", build_index(data))
    for c in data["categories"]:
        write(ROOT / "category" / c["slug"] / "index.html", build_category(data, c))
    for n in data["numbers"]:
        write(ROOT / "number" / n["slug"] / "index.html", build_number(data, n))
        # 구 경로 호환(/n/{slug}/) — 검색엔진에는 정식 주소만 남깁니다.
        compat = f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">
<title>{esc(n['name'])} {esc(n['number'])} | 콜체크</title>
<link rel="canonical" href="{data['site']['base_url']}/{path_for(n['slug'])}">
<meta name="robots" content="noindex,follow">
<meta http-equiv="refresh" content="0; url=../../number/{n['slug']}/">
</head><body><a href="../../number/{n['slug']}/">{esc(n['name'])} {esc(n['number'])} 안내로 이동</a></body></html>"""
        write(ROOT / "n" / n["slug"] / "index.html", compat)

    write(ROOT / "about.html", build_about(data))
    write(ROOT / "privacy.html", build_privacy(data))
    write(ROOT / "404.html", build_404(data))
    write(ROOT / "sitemap.xml", build_sitemap(data))
    write(ROOT / "robots.txt", build_robots(data))
    write(ROOT / "assets" / "favicon.svg", FAVICON)
    write(ROOT / ".nojekyll", "")

    print(f"built {len(data['numbers'])} numbers / {len(data['categories'])} categories")


if __name__ == "__main__":
    main()
