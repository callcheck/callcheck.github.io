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

from guides import GUIDES as BASE_GUIDES
from guides_extra import NEW_GUIDES
from guides_hub import HUBS as HUB_GUIDES

# 총정리 리포트(허브)를 먼저 보여 주고, 기존 실전 가이드를 뒤에 둔다.
GUIDES = HUB_GUIDES + BASE_GUIDES + NEW_GUIDES
ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "numbers.json"
SITE_NAME = "콜체크"
SITE_NAME_EN = "CallCheck"
# 번호별 확인일(verified_on)이 없는 기존 항목의 기준일 — 2026-12-13 초기 일괄 확인
VERIFIED_ON = "2026-12-13"
# 사이트 전체 최종 갱신일 — 가장 최근에 검증·수정한 날짜
SITE_UPDATED_ON = "2027-01-03"

# 공유 카드(Open Graph) 이미지 — assets/og-callcheck.png(대표)와 카테고리별 이미지
OG_IMAGE_PATH = "/assets/og-callcheck.png"
OG_IMAGE_ALT = "콜체크 — 부재중 전화, 3초 안에 공식 주인을 확인"

def og_image_for_category(slug: str | None) -> str:
    return f"/assets/og-cat-{slug}.png" if slug else OG_IMAGE_PATH

# Google Analytics 4 — CallCheck KR property
GA_MEASUREMENT_ID = "G-GZZR5VXR9E"
GA_SNIPPET = (
    "<!-- Google tag (gtag.js): CallCheck KR -->\n"
    '<script async src="https://www.googletagmanager.com/gtag/js?id=' + GA_MEASUREMENT_ID + '"></script>\n'
    "<script>\n"
    "window.dataLayer = window.dataLayer || [];\n"
    "function gtag(){dataLayer.push(arguments);}\n"
    "gtag('js', new Date());\n"
    "gtag('config', '" + GA_MEASUREMENT_ID + "');\n"
    "</script>"
)

# ---------------------------------------------------------------- utilities


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


INLINE_LINK_RE = re.compile(r"\[\[([^\]|]+)\|([^\]]+)\]\]")


def rich(text: str, root: str) -> str:
    """본문 속 [[표시문구|경로]] 표기를 내부 링크로 바꾼다.

    원고는 guides*.py에 평문으로 두고, 링크가 필요한 자리만 이 표기로 적는다.
    나머지 텍스트는 그대로 이스케이프해 원고에 HTML이 섞이지 않게 한다.
    """
    out = []
    last = 0
    for m in INLINE_LINK_RE.finditer(text):
        out.append(esc(text[last:m.start()]))
        label = esc(m.group(1).strip())
        target = m.group(2).strip()
        if target.startswith("http"):
            href = target
            out.append(f'<a href="{esc(href)}" target="_blank" rel="noopener noreferrer">{label}</a>')
        else:
            # 내부 링크는 디렉터리 주소(/number/slug/)로 통일한다(index.html 없이).
            path_part, _, frag = target.partition("#")
            href = f"{root}/{path_part.lstrip('/')}"
            if not href.endswith("/"):
                href = href.rstrip("/") + "/"
            if frag:
                href += "#" + frag
            out.append(f'<a href="{esc(href)}">{label}</a>')
        last = m.end()
    out.append(esc(text[last:]))
    return "".join(out)


def digits_of(number: str) -> str:
    return re.sub(r"\D", "", number)


def national_digits(number: str) -> str:
    """02-412-9877 / +82-2-412-9877 / 024129877 를 같은 숫자열(024129877)로 맞춘다.

    1588-1144처럼 국번이 곧 앞자리인 대표번호는 8자리 그대로 두고,
    국가번호 82가 붙은 지역번호는 0을 되붙여 국내 표기와 같게 만든다.
    """
    d = digits_of(number)
    if d.startswith("82") and len(d) >= 10:
        rest = d[2:]
        if rest.startswith("0"):
            return rest
        if len(rest) == 8 and rest[0] == "2":
            return "0" + rest  # 82-2-412-9877 -> 024129877
        if len(rest) == 8:
            return rest  # 82-1588-1144 -> 15881144 (대표번호는 0이 붙지 않는다)
        if len(rest) == 9 and rest[0] in "23456":
            return "0" + rest  # 82-42-520-2500 -> 0425202500
        return rest
    return d


def fmt_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{y}년 {int(m)}월 {int(d)}일"


def short_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{y}.{int(m):02d}.{int(d):02d}"


def alias_line(n: dict) -> str:
    return f"하이픈 없이 {n['digits']}" if "-" in n["number"] else f"국번 없이 {n['digits']}"


# 운영시간 칸에 들어가는 '아직 확인하지 못한 값' 표기
UNKNOWN_HOUR_MARKERS = ("확인", "미기재", "미표시")


def hours_unknown(value: str) -> bool:
    return any(k in value for k in UNKNOWN_HOUR_MARKERS)


def hours_short(n: dict) -> str:
    wd = n["hours"]["weekday"]
    if hours_unknown(wd):
        return "운영시간 공식 페이지 미기재"
    if wd == "24시간":
        return "24시간 상담"
    if wd.startswith("24시간"):
        return wd.split("/")[0].strip()
    return f"평일 {wd}"


# ---------------------------------------------------------------- 자주 찾는 문의

# 칩 끝에서 떼어도 뜻이 남는 껍데기 말(…문의·…안내).
CHIP_TAIL_WORDS = {"문의", "안내", "확인", "상담", "접수", "신고", "조율"}


def reason_chip(title: str) -> str:
    """발신 사유 제목을 칩 길이의 문의 유형으로 줄인다.

    '출장 AS 접수와 방문 일정 확인' -> '출장 AS 접수',
    '카드·OTP·휴대폰 분실, 사고 신고' -> '카드·OTP·휴대폰 분실'.
    데이터에 적힌 말만 잘라 쓰고 새 표현을 만들지 않는다.
    """
    text = title.split(",")[0].strip()
    tokens = text.split()
    while len(tokens) > 1 and tokens[-1] in CHIP_TAIL_WORDS:
        tokens.pop()
    for i, tok in enumerate(tokens):
        if i > 0 and len(tok) >= 3 and tok.endswith(("와", "과", "이나")):
            tokens = tokens[:i] + [tok[:-1]]
            break
    while len(tokens) > 1 and len(" ".join(tokens)) > 16:
        tokens.pop()
    return " ".join(tokens).strip()


def inquiry_chips(n: dict) -> list[str]:
    """상세 페이지 '자주 찾는 문의' 칩 3~5개.

    앞의 3개는 발신 사유에서, 남는 자리는 이 페이지의 소개문(tagline)에 이미 쓰인
    검색어에서 고른다. 숫자·영문 약어·브랜드명은 문의 유형이 아니라서 뺀다.
    """
    chips: list[str] = []
    for r in n["reasons"]:
        chip = reason_chip(r["title"])
        if chip and chip not in chips:
            chips.append(chip)
        if len(chips) == 3:
            break
    for k in n.get("keywords", []):
        if len(chips) >= 5:
            break
        if not (2 <= len(k) <= 8) or k in chips:
            continue
        if re.search(r"\d", k) or not re.search(r"[가-힣]", k) or k.isupper():
            continue
        if k in n["name"] or n["name"] in k:
            continue
        if k not in n["tagline"]:
            continue
        if any(k in c or c in k for c in chips):
            continue
        chips.append(k)
    return chips[:5]


# ---------------------------------------------------------------- 주말·공휴일 FAQ

TIME_RANGE_RE = re.compile(r"^\d{2}:\d{2}~")


def hours_known(value: str) -> bool:
    return not hours_unknown(value)


def day_fragment(value: str) -> str:
    """운영시간 값을 '토요일은 OO' 문장에 끼울 조각으로 바꾼다.

    시간 범위·휴무·24시간은 그대로 붙이고, 해설이 붙은 값(예: '분실·정지·통화품질
    상담만')은 공식 표기 그대로임을 드러내려고 작은따옴표로 묶는다.
    """
    if value == "24시간":
        return "24시간 운영"
    if value == "휴무":
        return "휴무"
    if TIME_RANGE_RE.match(value) and "(" not in value and "/" not in value:
        return value
    return f"'{value}'"


def weekend_answer(n: dict) -> str:
    """'주말·공휴일에도 상담이 되나요?' 답변을 확인된 운영시간에서만 만든다."""
    h = n["hours"]
    wd, sat, sun = h["weekday"], h["saturday"], h["sunday"]
    parts: list[str] = []

    if hours_known(wd):
        parts.append(f"평일은 {wd}입니다.")

    sat_unknown, sun_unknown = not hours_known(sat), not hours_known(sun)
    if sat_unknown and sun_unknown:
        parts.append("주말·공휴일 상담 시간은 공식 안내에서 확인되지 않았습니다.")
        parts.append("전화하기 전에 공식 홈페이지의 운영시간 안내를 확인하세요.")
        return " ".join(parts)
    if sat_unknown != sun_unknown:
        known = sun if sat_unknown else sat
        known_day = "일요일" if sat_unknown else "토요일"
        unknown_day = "토요일" if sat_unknown else "일요일"
        parts.append(f"{known_day}은 {day_fragment(known)}이고, {unknown_day} 상담 시간은 공식 안내에서 확인되지 않았습니다.")
    elif sat == sun == "휴무":
        parts.append("토요일과 일요일은 상담하지 않습니다.")
    elif sat == sun == "24시간":
        parts.append("토요일과 일요일 모두 24시간 상담합니다.")
    elif sat == sun:
        parts.append(f"토요일과 일요일 모두 {day_fragment(sat)}입니다.")
    else:
        parts.append(f"토요일은 {day_fragment(sat)}, 일요일은 {day_fragment(sun)}입니다.")

    parts.append(holiday_sentence(n))

    closed_weekend = ("휴무" in sat or "상담 없음" in sat or "연결 없음" in sat) and \
                     ("휴무" in sun or "상담 없음" in sun or "연결 없음" in sun)
    if closed_weekend and not (sat_unknown or sun_unknown):
        parts.append("주말에 급한 일은 전화 대신 앱이나 홈페이지의 문의 창구를 먼저 확인해 보세요.")
    return " ".join(parts)


def holiday_sentence(n: dict) -> str:
    """공휴일 운영 문장.

    운영시간 표에 공휴일 표기가 있으면 그 문장을 그대로 인용하고, 없으면 확인되지
    않았다고 적는다. 어느 쪽이든 새로 지어낸 운영시간은 넣지 않는다.
    """
    h = n["hours"]
    note = h["note"]
    if "공휴일" not in " ".join([h["weekday"], h["saturday"], h["sunday"], note]):
        return ("공휴일 상담 여부는 공식 안내에 따로 적혀 있지 않습니다. "
                "공휴일에 전화하기 전에 공식 홈페이지의 운영시간 안내를 확인하세요.")
    vague = ("확인하지 못했습니다", "표기가 없어", "단정하지",
             "표시되어 있지", "적혀 있지", "안내되어 있지")
    for sent in re.split(r"(?<=\.)\s+", note):
        sent = sent.strip()
        if "공휴일" not in sent or any(k in sent for k in vague):
            continue
        if sent.endswith("."):
            sent = sent[:-1]
        return f"공식 안내에는 ‘{sent}’라고 적혀 있습니다."
    return ("공휴일 상담 여부는 공식 안내에 따로 적혀 있지 않습니다. "
            "공휴일에 전화하기 전에 공식 홈페이지의 운영시간 안내를 확인하세요.")


def faq_with_weekend(n: dict) -> list[dict]:
    """주말·공휴일 질문을 FAQ에 보강한다.

    이미 토·일·공휴일을 다룬 질문이 있으면 같은 질문을 하나 더 만들지 않고,
    그 답변에 빠진 공휴일 안내만 덧붙인다.
    """
    faq = [dict(f) for f in n["faq"]]
    idx = next(
        (i for i, f in enumerate(faq)
         if any(k in f["q"] for k in ("토요일", "일요일", "주말", "공휴일"))),
        None,
    )
    if idx is None:
        faq.append({"q": "주말·공휴일에도 상담이 되나요?", "a": weekend_answer(n)})
    elif "공휴일" not in faq[idx]["a"]:
        faq[idx]["a"] = f"{faq[idx]['a'].rstrip()} {holiday_sentence(n)}"
    return faq


def faq_with_what_call(n: dict, faq: list[dict]) -> list[dict]:
    """'무슨 전화인가요?' 질문을 FAQ 맨 앞에 보강한다.

    다음(Daum) 검색에서 '1588-1599 무슨 전화'처럼 번호와 발신 사유를 함께 묻는
    검색이 많다. 이미 같은 질문이 있으면 그대로 두고, 없을 때만 해당 번호의
    실제 연락 사유 3개와 callback 안내로 답변을 만든다.
    """
    if any("무슨 전화" in f["q"] for f in faq):
        return faq
    titles = ", ".join(r["title"] for r in n["reasons"][:3])
    q = f"{n['number']} {n['name']}, 무슨 전화인가요?"
    a = (f"{n['name']} 공식 번호로, {titles} 등을 상담합니다. "
         f"{n['callback']['detail']}")
    return [{"q": q, "a": a}] + list(faq)


def phone_html(number: str) -> str:
    """큰 전화번호에서 하이픈만 Pretendard로 그려 숫자 폰트의 넓은 하이픈을 피한다."""
    parts = number.split("-")
    return '<span class="pd">-</span>'.join(esc(p) for p in parts)


# 통화 타이밍 — 업종별 혼잡 시기와 상세 페이지에서 연결할 가이드
BUSY_BY_CATEGORY = {
    "appliance": "주말에 고장이 나면 월요일 오전에 출장 접수가 몰리는 편입니다.",
    "telecom": "개통과 해지가 많은 신학기·연말과 월요일 오전에 통화가 몰립니다.",
    "finance": "결제일 다음 날과 월말, 월요일 오전에 문의가 몰립니다.",
    "delivery": "명절 전후와 오전 집하 시간대에 문의가 몰립니다.",
    "shopping": "세일 기간과 배송이 밀리는 시기에 문의가 몰립니다.",
    "public": "민원 마감일과 연말정산 시즌에 상담이 몰립니다.",
    "insurance": "사고·재해가 많은 시기와 갱신·만기 시즌에 몰립니다.",
    "travel": "연휴 직전과 성수기 예약이 열리는 시각에 몰립니다.",
    "medical": "월요일 오전과 진료 시작 전 시간대에 예약·문의 전화가 몰립니다.",
}

GUIDES_FOR_CATEGORY = {
    "appliance": ["070-1588-missed-call-scam-report", "ars-fast-connect", "fake-support-check"],
    "telecom": ["070-1588-missed-call-scam-report", "telecom-spam-block", "prefix-070-050-001-006"],
    "finance": ["credit-card-loss-hotline", "bank-customer-service-numbers", "070-1588-missed-call-scam-report"],
    "delivery": ["delivery-parcel-customer-service", "delivery-sms-smishing", "delivery-claim-steps"],
    "shopping": ["temu-customer-service", "070-1588-missed-call-scam-report", "billing-subscription-inquiry", "non-call-alternatives"],
    "public": ["regional-area-codes", "070-1588-missed-call-scam-report", "call-center-busy-hours"],
    "insurance": ["070-1588-missed-call-scam-report", "call-center-busy-hours", "voice-phishing-response"],
    "travel": ["070-1588-missed-call-scam-report", "call-center-busy-hours", "non-call-alternatives"],
    "medical": ["regional-area-codes", "call-center-busy-hours", "missed-call-checklist"],
}

# ---------------------------------------------------------------- 관련 번호 묶음
# 상세 페이지 하단 '관련 번호'는 카테고리(8개)보다 좁은 '같은 분야' 기준으로 묶는다.
# 앞에 나오는 묶음이 그 번호의 주 묶음이고, 뒤에 적어 겹쳐 넣은 번호는 다른 페이지의
# 관련 번호로만 등장한다(예: 보일러 페이지의 위니아·위닉스).
RELATED_TOPICS = [
    {"id": "telecom", "label": "통신 3사·인터넷TV", "slugs": [
        "skt-1599-0011", "kt-100", "lguplus-101", "skbroadband-106",
        "lghellovision-1855-1000", "skylife-1588-3002", "dlive-1644-1100",
    ], "core": ["skt-1599-0011", "kt-100", "lguplus-101"]},
    {"id": "mvno", "label": "알뜰폰(MVNO)", "slugs": [
        "ktmmobile-1899-5000", "uplusumobile-1644-5353", "sk7mobile-1599-0999",
        "hellomobile-1855-1140", "kbliivm-1522-9999", "mobing-1899-3666",
        "tossmobile-1660-1114", "smartel-1566-0212", "eyesmobile-1800-6100",
    ]},
    {"id": "appliance-as", "label": "가전 AS·출장수리", "slugs": [
        "samsung-service-1588-3366", "lg-service-1544-7777", "winia-1588-9588",
        "dyson-1588-4253", "bosch-1899-4636", "winix-1544-5081",
    ]},
    {"id": "appliance-rental", "label": "주방가전·정수기 렌탈", "slugs": [
        "cuckoo-1588-8899", "cuchen-1577-2797", "coway-1588-5200",
        "skmagic-1600-1661", "chungho-1588-2290",
    ]},
    {"id": "appliance-heating", "label": "보일러·냉난방", "slugs": [
        "kdnavien-1588-1144", "kiturami-1588-9000", "rinnai-1544-3651",
        "winia-1588-9588", "winix-1544-5081",
    ]},
    {"id": "appliance-it", "label": "노트북·컴퓨터·프린터", "slugs": [
        "apple-080-330-8877", "hp-1588-3003", "lenovo-1670-0088",
        "asus-1566-6868", "canon-1533-3355", "samsung-service-1588-3366",
    ]},
    {"id": "appliance-home", "label": "가구·침대·홈리빙", "slugs": [
        "simmons-1899-8182", "hanssem-1688-4945", "coway-1588-5200",
        "skmagic-1600-1661", "chungho-1588-2290", "winix-1544-5081",
    ]},
    {"id": "finance-local", "label": "지방은행", "slugs": [
        "imbank-1588-5050", "busanbank-1588-6200", "knbank-1600-8585",
        "kjbank-1588-3388", "jbbank-1588-4477", "jejubank-1588-0079",
    ]},
    {"id": "finance-bank", "label": "은행·인터넷뱅킹", "slugs": [
        "kbbank-1588-9999", "shinhanbank-1599-8000", "kakaobank-1599-3333",
        "wooribank-1588-5000", "hanabank-1588-1111", "nhbank-1661-3000",
        "ibkbank-1566-2566", "tossbank-1661-7654", "kbank-1522-1000",
        "scfirstbank-1588-1599", "toss-1599-4905", "suhyup-1588-1515",
    ]},
    {"id": "finance-other", "label": "상호금융·새마을금고", "slugs": [
        "mg-1599-9000",
    ]},
    {"id": "finance-savings", "label": "저축은행·캐피탈", "slugs": [
        "daolsb-1544-6700", "koreainvestsb-1800-6000", "hanacapital-1800-1110",
    ]},
    {"id": "finance-pubfund", "label": "공제회·주택금융", "slugs": [
        "militarymutual-1544-9090", "sema-1577-0789", "hf-1688-8114",
    ]},
    {"id": "finance-card", "label": "카드·결제·분실신고", "slugs": [
        "samsungcard-1588-8700", "hyundaicard-1577-6000", "shinhancard-1544-7000",
        "kbcard-1588-1688", "lottecard-1588-8100", "hanacard-1800-1111",
        "wooricard-1588-9955", "nhcard-1644-4000", "bccard-1588-4000",
        "kakaopay-1644-7405",
    ]},
    {"id": "finance-report", "label": "금융 민원·신고", "slugs": [
        "fss-1332",
    ]},
    {"id": "delivery-domestic", "label": "국내 택배", "slugs": [
        "cjlogistics-1588-1255", "epost-1588-1300", "hanjin-1588-0011",
        "ilogen-1588-9988", "lotteglogis-1588-2121", "kdexp-1899-5368",
        "daesintb-043-222-4582", "ilyanglogis-1588-0002",
    ]},
    {"id": "delivery-intl", "label": "국제특송·통관", "slugs": [
        "dhl-1588-0001", "fedex-02-3496-7777", "ups-1588-6886",
        "epost-1588-1300", "cjlogistics-1588-1255",
    ]},
    {"id": "shopping-online", "label": "온라인 쇼핑·홈쇼핑", "slugs": [
        "coupang-1577-7011", "ssg-1577-3419", "gmarket-1566-5701",
        "11st-1599-0110", "oliveyoung-1577-4887", "musinsa-1544-7199",
        "daisomall-1599-2211", "gsshop-080-414-4545", "cjonstyle-1644-2525",
        "hyundaihmall-1600-0000", "lotteimall-1899-4000",
    ]},
    {"id": "shopping-ott", "label": "OTT·포털·구독", "slugs": [
        "netflix-003083210161", "tving-1670-1525", "wavve-1599-3709",
        "naver-1588-3820", "kakao-1577-3754", "coupang-1577-7011", "apple-080-330-8877",
    ]},
    {"id": "shopping-food", "label": "배달·숙박·외식·레저", "slugs": [
        "baemin-1600-0987", "kurly-1644-1107", "nol-1644-1346",
        "yeogi-1670-6250", "socar-1661-3315", "coupangeats-1670-9827",
        "agoda-02-6022-2443", "starbucks-1522-3232",
    ]},
    {"id": "public-welfare", "label": "복지·건강·노동 상담", "slugs": [
        "nhis-1577-1000", "nps-1355", "moel-1350", "comwel-1588-0075",
        "bogo129-129", "kdca-1339", "mentalhealth-1577-0199", "kinfa-1397",
    ]},
    {"id": "public-civil", "label": "민원·세금·공공 안내", "slugs": [
        "nts-126", "police-182", "gov24-1588-2188", "call110-110",
        "kepco-123", "koroad-1577-1120", "nec-1390",
        "nts-ars-1544-9944", "lh-1600-1004",
    ]},
    {"id": "public-life", "label": "소비자·법률 상담", "slugs": [
        "consumer1372-1372", "klac-132",
    ]},
    {"id": "public-charity", "label": "후원·모금 단체", "slugs": [
        "unicef-02-737-1004", "chorogusan-1588-1940", "goodneighbors-1544-7944",
        "worldvision-02-2078-7000", "sc-02-6900-4400", "redcross-1577-8179",
        "chest-080-890-1212",
    ]},
    {"id": "public-agency", "label": "공단·협회·공공기관", "slugs": [
        "korcham-02-6050-3114", "kar-02-2015-9800", "semas-1533-0100",
        "hrdkorea-1644-8000", "keco-032-590-4000", "esunhwan-1599-0903",
    ]},
    {"id": "public-120", "label": "지역 민원 콜센터(지역번호 120)", "slugs": [
        "seoul120-02-120", "incheon120-032-120", "gyeonggi120-031-120",
        "busan120-051-120", "daegu120-053-120", "daejeon120-042-120",
        "gwangju120-062-120", "ulsan120-052-120", "jeju120-064-120",
        "gangwon120-033-120", "chungnam120-041-120", "gyeongnam120-055-120",
        "gyeongbuk120-054-120", "jeonnam120-061-120", "sejong120-044-120",
        "jeonbuk-063-280-2114",
    ]},
    {"id": "public-transit", "label": "도시철도·고속도로", "slugs": [
        "seoulmetro-1577-1234", "dtro-053-643-2114", "djtc-042-539-3114",
        "grtc-062-604-8000", "koreaexpressway-1588-2504",
    ]},
    {"id": "medical-univ", "label": "지역 거점 대학병원", "slugs": [
        "pnuh-051-240-7000", "jejunuh-064-717-1114", "gnuh-055-750-8000",
        "knuh-033-258-2000", "jbuh-1577-7877",
    ]},
    {"id": "public-gas", "label": "도시가스 고객센터", "slugs": [
        "samchullygas-1544-3002", "yescogas-1544-3131", "seoulgas-1588-5788",
        "koone-1599-3366", "busangas-1544-0009", "kdgas-1577-8181",
        "daesungenergy-1577-1190",
    ]},
    {"id": "public-consular", "label": "해외 안전·영사", "slugs": [
        "consular-02-3210-0404",
    ]},
    {"id": "insurance-damage", "label": "자동차·손해보험", "slugs": [
        "samsungfire-1588-5114", "hyundaihi-1588-5656", "dbins-1588-0100",
        "kbinsure-1544-0114", "meritzfire-1566-7711",
        "axa-1566-1566", "hanainsure-1566-3000", "heungkukfire-1688-1688",
        "hwgeneralins-1566-8000",
    ]},
    {"id": "insurance-life", "label": "생명보험·증권", "slugs": [
        "samsunglife-1588-3114", "hanwhalife-1588-6363", "kyobolife-1588-1001",
        "nhlife-1544-4000", "kiwoom-1544-9000", "miraeasset-1588-6800",
        "koreainvest-1544-5000", "nhsec-1544-0000",
    ]},
    {"id": "travel-air", "label": "항공사 예약·환불", "slugs": [
        "koreanair-1588-2001", "asiana-1588-8000", "jejuair-1599-1500",
        "jinair-1600-6200", "tway-1688-8686",
    ]},
    {"id": "travel-car", "label": "자동차·정비", "slugs": [
        "hyundai-080-600-6000", "kia-080-200-2000", "tesla-080-617-1399",
        "bmw-080-700-8000", "benz-080-001-1886",
    ]},
    {"id": "travel-rail", "label": "철도·고속철도", "slugs": [
        "korail-1588-7788",
    ]},
    {"id": "travel-info", "label": "관광 안내·여행 정보", "slugs": [
        "kto-1330",
    ]},
]

RELATED_TOPIC_BY_SLUG: dict[str, dict] = {}
for _topic in RELATED_TOPICS:
    for _slug in _topic["slugs"]:
        RELATED_TOPIC_BY_SLUG.setdefault(_slug, _topic)

# '함께 보는 번호' 묶음에서 먼저 보여 줄 다른 분야 순서.
# 은행 → 카드·금융민원, OTT → 배달·쇼핑, 택배 → 국제특송처럼 실제로 이어서 찾는 순서다.
TOPIC_CROSS: dict[str, list[str]] = {
    "finance-bank": ["finance-card", "finance-report", "finance-local"],
    "finance-card": ["finance-bank", "finance-report", "finance-local"],
    "finance-local": ["finance-bank", "finance-card", "finance-report"],
    "finance-report": ["finance-card", "finance-bank", "finance-local"],
    "finance-other": ["finance-bank", "finance-card", "finance-report"],
    "finance-savings": ["finance-bank", "finance-card", "finance-report"],
    "finance-pubfund": ["finance-bank", "finance-other", "finance-report"],
    "shopping-ott": ["shopping-food", "shopping-online"],
    "shopping-online": ["shopping-ott", "shopping-food"],
    "shopping-food": ["shopping-ott", "shopping-online"],
    "delivery-domestic": ["delivery-intl"],
    "delivery-intl": ["delivery-domestic"],
    "public-120": ["public-civil", "public-welfare", "public-transit"],
    "public-civil": ["public-120", "public-welfare", "public-transit"],
    "public-transit": ["public-120", "public-civil"],
    "public-welfare": ["public-civil", "public-120", "public-charity"],
    "public-gas": ["public-120", "public-civil"],
    "public-life": ["public-civil", "public-welfare", "public-agency"],
    "public-charity": ["public-agency", "public-welfare", "public-life"],
    "public-agency": ["public-charity", "public-civil", "public-welfare"],
    "public-consular": ["public-civil", "public-120"],
    "travel-air": ["travel-rail", "travel-car", "travel-info"],
    "travel-car": ["travel-rail", "travel-air", "travel-info"],
    "travel-rail": ["travel-air", "travel-car", "travel-info"],
    "travel-info": ["travel-air", "travel-rail", "travel-car"],
    "appliance-as": ["appliance-rental", "appliance-heating", "appliance-it", "appliance-home"],
    "appliance-rental": ["appliance-home", "appliance-as", "appliance-heating"],
    "appliance-heating": ["appliance-as", "appliance-home"],
    "appliance-it": ["appliance-as", "appliance-home"],
    "appliance-home": ["appliance-rental", "appliance-as"],
    "insurance-damage": ["insurance-life"],
    "insurance-life": ["insurance-damage"],
    "telecom": ["mvno"],
    "mvno": ["telecom"],
    "medical-univ": [],
}


def related_cluster(data: dict, n: dict, picks: list[dict], limit: int = 8) -> list[dict]:
    """상세 페이지 '함께 보는 번호' — 다른 분야로 건너가는 내부 링크 칩.

    같은 분야(관련 번호 카드)만 이어 주면 클러스터가 닫혀 있어서, 은행을 찾다가
    카드·금융민원으로, OTT를 찾다가 배달·쇼핑으로, 택배를 찾다가 국제특송으로
    이어지는 횡단 링크를 카드 아래 칩으로 붙인다.
    """
    topic = RELATED_TOPIC_BY_SLUG.get(n["slug"])
    if not topic:
        return []
    by_slug = {x["slug"]: x for x in data["numbers"]}
    by_id = {t["id"]: t for t in RELATED_TOPICS}
    taken = {n["slug"]} | {x["slug"] for x in picks}
    order = TOPIC_CROSS.get(topic["id"])
    if order is None:
        # 지정이 없으면 같은 카테고리의 다른 묶음을 데이터 순서대로 쓴다.
        cat = n["category"]
        order = [t["id"] for t in RELATED_TOPICS
                 if t["id"] != topic["id"] and any(by_slug.get(s, {}).get("category") == cat for s in t["slugs"])]
    chips: list[dict] = []
    for tid in order:
        other = by_id.get(tid)
        if not other:
            continue
        per_topic = 0
        for slug in list(other.get("core", [])) + other["slugs"]:
            x = by_slug.get(slug)
            if not x or slug in taken:
                continue
            taken.add(slug)
            chips.append(x)
            per_topic += 1
            if per_topic >= 3 or len(chips) >= limit:
                break
        if len(chips) >= limit:
            break
    return chips[:limit]


def related_numbers(data: dict, n: dict, limit: int = 6) -> tuple[list[dict], str]:
    """상세 페이지 하단 '관련 번호'로 보여 줄 같은 분야 번호 4~6개와 분야 이름.

    주 묶음 안에서 자기 자리 다음 번호부터 돌아가며 고른다. 묶음이 커도 페이지마다
    다른 번호가 걸려 내부 링크가 한쪽으로 쏠리지 않는다.
    """
    by_slug = {x["slug"]: x for x in data["numbers"]}
    topic = RELATED_TOPIC_BY_SLUG.get(n["slug"])
    picks: list[dict] = []
    if topic and n["slug"] in topic["slugs"]:
        members = topic["slugs"]
        start = members.index(n["slug"]) + 1
        # 묶음에 core가 있으면 가장 먼저 보여 준다(예: 통신 묶음은 3사·SK브로드밴드를 권함).
        order = list(topic.get("core", [])) + members[start:] + members[:start - 1]
        for slug in order:
            x = by_slug.get(slug)
            if x and x["slug"] != n["slug"] and x not in picks:
                picks.append(x)
    # 묶음이 없거나 4개가 안 되면 같은 카테고리의 다른 번호로 채운다.
    if len(picks) < 4:
        for x in data["numbers"]:
            if x["category"] == n["category"] and x["slug"] != n["slug"] and x not in picks:
                picks.append(x)
            if len(picks) >= limit:
                break
    label = topic["label"] if topic else n["category_name"]
    return picks[:limit], label


def related_block(data: dict, n: dict, root: str) -> str:
    """상세 페이지 하단 '관련 번호' 섹션 — 같은 분야 번호로 이어지는 내부 링크 묶음."""
    picks, label = related_numbers(data, n)
    if not picks:
        # 관련 번호 카드는 빌드 시 정적 HTML로 이미 채워 둔다. 만약 비어도
        # 빈 섹션을 두지 않고 카테고리 페이지로 이어 준다.
        return (f'<section class="content-block" id="related-numbers">\n'
                f'        <h2>관련 번호</h2>\n'
                f'        <p class="muted">같은 분야 번호는 <a href="{root}/category/{n["category"]}/index.html">'
                f'{esc(n["category_name"])} 카테고리</a>에서 더 볼 수 있습니다.</p>\n'
                '      </section>')
    cat_map = {c["slug"]: c for c in data["categories"]}
    cards = "".join(
        f'<a class="related-card" href="{root}/{path_for(x["slug"])}">'
        f'<span class="related-card-cat">{esc(cat_map[x["category"]]["short"])}</span>'
        f'<strong class="related-card-name">{esc(x["name"])}</strong>'
        f'<span class="related-card-phone">{esc(x["number"])}</span>'
        f'<span class="related-card-desc">{esc(x["tagline"])}</span></a>'
        for x in picks
    )
    cluster = related_cluster(data, n, picks)
    cluster_html = ""
    if cluster:
        chips_html = "".join(
            f'<a class="shortcut-link" href="{root}/{path_for(x["slug"])}">'
            f'<span class="shortcut-name">{esc(x["name"])}</span>'
            f'<span class="shortcut-num">{esc(x["number"])}</span></a>'
            for x in cluster
        )
        cluster_html = (
            '<div class="related-also">'
            '<p class="related-also-title">함께 보는 번호 <span>다른 분야에서 이어서 찾는 번호</span></p>'
            f'<div class="shortcut-links">{chips_html}</div>'
            '</div>'
        )
    return f"""<section class="content-block" id="related-numbers">
        <h2>관련 번호</h2>
        <p class="muted">‘{esc(label)}’ 분야에서 함께 찾는 번호입니다. 검색한 번호로 해결이 안 되면 아래 번호도 확인해 보세요.</p>
        <div class="related-grid">{cards}</div>
        {cluster_html}
        <p class="hours-note">{esc(n["category_name"])} 번호 {sum(1 for x in data["numbers"] if x["category"] == n["category"])}곳은 <a href="{root}/category/{n["category"]}/">{esc(n["category_name"])} 카테고리</a>에서 한 번에 볼 수 있습니다.</p>
      </section>"""


# 통신 3사·알뜰폰 상세 페이지 하단의 '통신 3사 · 알뜰폰 고객센터 바로가기' 묶음.
# 상세 페이지끼리 서로 이동할 수 있도록 통신 카테고리 번호를 세 갈래로 나눠 전체를 연결한다.
TELECOM_SHORTCUT_GROUPS = [
    {"title": "통신 3사", "slugs": ["skt-1599-0011", "kt-100", "lguplus-101"]},
    {"title": "알뜰폰(MVNO)", "slugs": [
        "ktmmobile-1899-5000", "uplusumobile-1644-5353", "sk7mobile-1599-0999",
        "hellomobile-1855-1140", "kbliivm-1522-9999", "mobing-1899-3666",
        "tossmobile-1660-1114", "smartel-1566-0212", "eyesmobile-1800-6100",
    ]},
    {"title": "인터넷·TV", "slugs": [
        "skbroadband-106", "lghellovision-1855-1000", "skylife-1588-3002", "dlive-1644-1100",
    ]},
]


def telecom_shortcut_block(data: dict, root: str, current_slug: str | None = None) -> str:
    """통신 카테고리 상세 페이지의 '통신 3사·알뜰폰 고객센터 바로가기' 섹션.

    통신 3사, 알뜰폰(MVNO), 인터넷·TV 사업자의 상세 페이지를 한 번에 오갈 수 있도록
    전화번호만 눌러 이동하는 내부 링크 칩으로 보여 준다. 현재 페이지는 뺀다.
    """
    by_slug = {x["slug"]: x for x in data["numbers"]}
    groups_html = ""
    for group in TELECOM_SHORTCUT_GROUPS:
        links = "".join(
            f'<a class="shortcut-link" href="{root}/{path_for(x["slug"])}index.html">'
            f'<span class="shortcut-name">{esc(x["name"])}</span>'
            f'<span class="shortcut-num">{esc(x["number"])}</span></a>'
            for slug in group["slugs"]
            if slug != current_slug and (x := by_slug.get(slug))
        )
        if not links:
            continue
        groups_html += (f'<div class="shortcut-group">'
                        f'<h3 class="shortcut-group-title">{esc(group["title"])}</h3>'
                        f'<div class="shortcut-links">{links}</div></div>')
    return f"""<section class="content-block" id="telecom-shortcuts">
        <h2>통신 3사 · 알뜰폰 고객센터 바로가기</h2>
        <p class="muted">이동통신 3사와 알뜰폰(MVNO), 인터넷·TV 사업자의 공식 고객센터를 한데 모았습니다. 이름을 누르면 전화가 오는 이유와 상담 방법을 확인할 수 있습니다.</p>
        <div class="shortcut-groups">{groups_html}</div>
      </section>"""


# ---------------------------------------------------------------- 카테고리별 바로가기 묶음
# 통신(위 TELECOM_SHORTCUT_GROUPS)과 같은 패턴을 나머지 카테고리 상세 페이지에도 적용한다.
# 카테고리에 속한 공식 번호 전체를 주제별로 나눠, 상세 페이지에서 서로 오갈 수 있게 한다.
CATEGORY_SHORTCUTS = {
    "finance": {
        "id": "finance-shortcuts",
        "heading": "은행 · 카드 · 금융 민원 바로가기",
        "intro": "은행과 카드사, 금융감독원 콜센터의 공식 번호를 한데 모았습니다. 이름을 누르면 전화가 오는 이유와 상담 방법을 확인할 수 있습니다.",
        "groups": [
            {"title": "은행", "slugs": [
                "kbbank-1588-9999", "shinhanbank-1599-8000", "kakaobank-1599-3333",
                "wooribank-1588-5000", "hanabank-1588-1111", "nhbank-1661-3000",
                "ibkbank-1566-2566", "tossbank-1661-7654", "kbank-1522-1000",
                "scfirstbank-1588-1599", "toss-1599-4905", "suhyup-1588-1515",
            ]},
            {"title": "저축 · 새마을금고", "slugs": ["mg-1599-9000"]},
            {"title": "저축은행·캐피탈", "slugs": [
                "daolsb-1544-6700", "koreainvestsb-1800-6000", "hanacapital-1800-1110",
            ]},
            {"title": "지방은행", "slugs": [
                "imbank-1588-5050", "busanbank-1588-6200", "knbank-1600-8585",
                "kjbank-1588-3388", "jbbank-1588-4477", "jejubank-1588-0079",
            ]},
            {"title": "카드·간편결제", "slugs": [
                "samsungcard-1588-8700", "hyundaicard-1577-6000", "shinhancard-1544-7000",
                "kbcard-1588-1688", "lottecard-1588-8100", "hanacard-1800-1111",
                "wooricard-1588-9955", "nhcard-1644-4000", "bccard-1588-4000",
                "kakaopay-1644-7405",
            ]},
            {"title": "금융 민원·신고", "slugs": ["fss-1332"]},
            {"title": "공제회·주택금융", "slugs": [
                "militarymutual-1544-9090", "sema-1577-0789", "hf-1688-8114",
            ]},
        ],
    },
    "insurance": {
        "id": "insurance-shortcuts",
        "heading": "손해보험 · 생명보험 · 증권사 바로가기",
        "intro": "자동차·손해보험사와 생명보험사, 증권사 고객센터를 한데 모았습니다. 보험금 청구나 계좌 문의 전에 공식 번호를 확인하세요.",
        "groups": [
            {"title": "자동차·손해보험", "slugs": [
                "samsungfire-1588-5114", "hyundaihi-1588-5656", "dbins-1588-0100",
                "kbinsure-1544-0114", "meritzfire-1566-7711",
                "axa-1566-1566", "hanainsure-1566-3000", "heungkukfire-1688-1688",
                "hwgeneralins-1566-8000",
            ]},
            {"title": "생명보험", "slugs": [
                "samsunglife-1588-3114", "hanwhalife-1588-6363", "kyobolife-1588-1001",
                "nhlife-1544-4000",
            ]},
            {"title": "증권사", "slugs": [
                "kiwoom-1544-9000", "miraeasset-1588-6800", "koreainvest-1544-5000",
                "nhsec-1544-0000",
            ]},
        ],
    },
    "delivery": {
        "id": "delivery-shortcuts",
        "heading": "국내 택배 · 국제특송 고객센터 바로가기",
        "intro": "국내 택배사와 국제특송(DHL·페덱스·UPS) 고객센터를 한데 모았습니다. 배송 조회가 막히면 각 택배사 상세 페이지에서 접수 방법을 확인하세요.",
        "groups": [
            {"title": "국내 택배", "slugs": [
                "cjlogistics-1588-1255", "epost-1588-1300", "hanjin-1588-0011",
                "ilogen-1588-9988", "lotteglogis-1588-2121", "kdexp-1899-5368",
                "daesintb-043-222-4582", "ilyanglogis-1588-0002",
            ]},
            {"title": "국제특송", "slugs": ["dhl-1588-0001", "fedex-02-3496-7777", "ups-1588-6886"]},
        ],
    },
    "shopping": {
        "id": "shopping-shortcuts",
        "heading": "쇼핑몰 · 배달 · OTT 고객센터 바로가기",
        "intro": "온라인 쇼핑·홈쇼핑, 배달·숙박·레저, OTT·포털 고객센터를 한데 모았습니다. 주문·환불·구독 문의 전에 공식 번호와 운영시간을 확인하세요.",
        "groups": [
            {"title": "온라인 쇼핑·홈쇼핑", "slugs": [
                "coupang-1577-7011", "ssg-1577-3419", "gmarket-1566-5701",
                "11st-1599-0110", "oliveyoung-1577-4887", "musinsa-1544-7199",
                "daisomall-1599-2211", "gsshop-080-414-4545", "cjonstyle-1644-2525",
                "hyundaihmall-1600-0000", "lotteimall-1899-4000",
            ]},
            {"title": "배달·숙박·외식·레저", "slugs": [
                "baemin-1600-0987", "kurly-1644-1107", "nol-1644-1346",
                "yeogi-1670-6250", "socar-1661-3315",
                "coupangeats-1670-9827", "agoda-02-6022-2443", "starbucks-1522-3232",
            ]},
            {"title": "OTT·포털·구독", "slugs": [
                "netflix-003083210161", "tving-1670-1525", "wavve-1599-3709",
                "naver-1588-3820", "kakao-1577-3754",
            ]},
        ],
    },
    "appliance": {
        "id": "appliance-shortcuts",
        "heading": "가전 A/S · 렌탈 · IT 고객센터 바로가기",
        "intro": "가전 출장수리, 주방가전·정수기, 보일러·냉난방, IT·프린터, 가구·침대 서비스센터를 한데 모았습니다.",
        "groups": [
            {"title": "가전 A/S·출장수리", "slugs": [
                "samsung-service-1588-3366", "lg-service-1544-7777", "winia-1588-9588",
                "dyson-1588-4253", "bosch-1899-4636",
            ]},
            {"title": "주방가전·정수기", "slugs": [
                "cuckoo-1588-8899", "cuchen-1577-2797", "coway-1588-5200",
                "skmagic-1600-1661", "chungho-1588-2290",
            ]},
            {"title": "보일러·냉난방", "slugs": [
                "kdnavien-1588-1144", "kiturami-1588-9000", "rinnai-1544-3651",
                "winix-1544-5081",
            ]},
            {"title": "노트북·컴퓨터·프린터", "slugs": [
                "apple-080-330-8877", "hp-1588-3003", "lenovo-1670-0088",
                "asus-1566-6868", "canon-1533-3355",
            ]},
            {"title": "가구·침대", "slugs": ["simmons-1899-8182", "hanssem-1688-4945"]},
        ],
    },
    "public": {
        "id": "public-shortcuts",
        "heading": "복지 · 민원 · 지역 콜센터 · 도시가스 바로가기",
        "intro": "복지·건강·노동 상담, 민원·세금·공공 안내, 지역 민원 콜센터(120), 도시가스 고객센터, 영사안전콜센터, 소비자·법률 상담 번호를 한데 모았습니다.",
        "groups": [
            {"title": "복지·건강·노동 상담", "slugs": [
                "nhis-1577-1000", "nps-1355", "moel-1350",
                "comwel-1588-0075", "bogo129-129", "kdca-1339",
                "mentalhealth-1577-0199", "kinfa-1397",
            ]},
            {"title": "민원·세금·공공 안내", "slugs": [
                "nts-126", "police-182", "gov24-1588-2188", "call110-110",
                "kepco-123", "koroad-1577-1120", "nec-1390",
                "nts-ars-1544-9944", "lh-1600-1004",
            ]},
            {"title": "지역 민원 콜센터(지역번호 120) · 도청", "slugs": [
                "seoul120-02-120", "incheon120-032-120", "gyeonggi120-031-120",
                "busan120-051-120", "daegu120-053-120", "daejeon120-042-120",
                "gwangju120-062-120", "ulsan120-052-120", "jeju120-064-120",
                "gangwon120-033-120", "chungnam120-041-120", "gyeongnam120-055-120",
                "gyeongbuk120-054-120", "jeonnam120-061-120", "sejong120-044-120",
                "jeonbuk-063-280-2114",
            ]},
            {"title": "도시철도·고속도로", "slugs": [
                "seoulmetro-1577-1234", "dtro-053-643-2114", "djtc-042-539-3114",
                "grtc-062-604-8000", "koreaexpressway-1588-2504",
            ]},
            {"title": "도시가스 고객센터", "slugs": [
                "samchullygas-1544-3002", "yescogas-1544-3131", "seoulgas-1588-5788",
                "koone-1599-3366", "busangas-1544-0009", "kdgas-1577-8181",
                "daesungenergy-1577-1190",
            ]},
            {"title": "해외 안전·영사", "slugs": ["consular-02-3210-0404"]},
            {"title": "소비자·법률 상담", "slugs": ["consumer1372-1372", "klac-132"]},
            {"title": "후원·모금 단체", "slugs": [
                "unicef-02-737-1004", "chorogusan-1588-1940", "goodneighbors-1544-7944",
                "worldvision-02-2078-7000", "sc-02-6900-4400", "redcross-1577-8179",
                "chest-080-890-1212",
            ]},
            {"title": "공단·협회·공공기관", "slugs": [
                "korcham-02-6050-3114", "kar-02-2015-9800", "semas-1533-0100",
                "hrdkorea-1644-8000", "keco-032-590-4000", "esunhwan-1599-0903",
            ]},
        ],
    },
    "travel": {
        "id": "travel-shortcuts",
        "heading": "항공사 · 자동차 고객센터 바로가기",
        "intro": "항공사 예약·환불 창구와 자동차 브랜드 고객센터·긴급출동 번호를 한데 모았습니다.",
        "groups": [
            {"title": "항공사", "slugs": [
                "koreanair-1588-2001", "asiana-1588-8000", "jejuair-1599-1500",
                "jinair-1600-6200", "tway-1688-8686",
            ]},
            {"title": "자동차", "slugs": [
                "hyundai-080-600-6000", "kia-080-200-2000", "tesla-080-617-1399",
                "bmw-080-700-8000", "benz-080-001-1886",
            ]},
            {"title": "철도·고속철도", "slugs": ["korail-1588-7788"]},
            {"title": "관광 안내", "slugs": ["kto-1330"]},
        ],
    },
    "medical": {
        "id": "medical-shortcuts",
        "heading": "지역 거점 대학병원 바로가기",
        "intro": "부산·제주·경남·강원·전북 지역 거점 대학병원의 공식 대표번호를 모았습니다. 진료 예약·제증명·응급실 문의 전에 확인하세요.",
        "groups": [
            {"title": "지역 거점 대학병원", "slugs": [
                "pnuh-051-240-7000", "jejunuh-064-717-1114", "gnuh-055-750-8000",
                "knuh-033-258-2000", "jbuh-1577-7877",
            ]},
        ],
    },
}


def category_shortcut_block(data: dict, root: str, n: dict) -> str:
    """카테고리 상세 페이지의 '고객센터 바로가기' 내부 링크 묶음(통신 제외)."""
    spec = CATEGORY_SHORTCUTS.get(n["category"])
    if not spec:
        return ""
    by_slug = {x["slug"]: x for x in data["numbers"]}
    groups_html = ""
    for group in spec["groups"]:
        links = "".join(
            f'<a class="shortcut-link" href="{root}/{path_for(x["slug"])}index.html">'
            f'<span class="shortcut-name">{esc(x["name"])}</span>'
            f'<span class="shortcut-num">{esc(x["number"])}</span></a>'
            for slug in group["slugs"]
            if slug != n["slug"] and (x := by_slug.get(slug))
        )
        if not links:
            continue
        groups_html += (f'<div class="shortcut-group">'
                        f'<h3 class="shortcut-group-title">{esc(group["title"])}</h3>'
                        f'<div class="shortcut-links">{links}</div></div>')
    if not groups_html:
        return ""
    return f"""<section class="content-block" id="{spec['id']}">
        <h2>{esc(spec['heading'])}</h2>
        <p class="muted">{esc(spec['intro'])}</p>
        <div class="shortcut-groups">{groups_html}</div>
      </section>"""


# ---------------------------------------------------------------- 번호대별 허브
# 다음 검색에서 '1588 고객센터' '1577 번호'처럼 앞자리로 찾는 유입을 받도록
# 번호대별 전체 목록 페이지를 만든다.
PREFIX_HUBS = [
    {"code": "1588", "title": "1588 고객센터 전화번호 전체 목록",
     "blurb": "은행·카드·가전·택배·보험 업체가 많이 쓰는 1588 대표번호를 한 화면에 모았습니다."},
    {"code": "1577", "title": "1577 고객센터 전화번호 전체 목록",
     "blurb": "카드·쇼핑몰·공공기관 상담에 자주 쓰이는 1577 대표번호를 모았습니다."},
    {"code": "1544", "title": "1544 고객센터 전화번호 전체 목록",
     "blurb": "가전 서비스센터와 구독형 상품 상담에 자주 보이는 1544 대표번호를 모았습니다."},
    {"code": "1599", "title": "1599 고객센터 전화번호 전체 목록",
     "blurb": "통신사·은행·쇼핑몰이 많이 쓰는 1599 대표번호를 모았습니다."},
    {"code": "1644", "title": "1644 고객센터 전화번호 전체 목록",
     "blurb": "금융·쇼핑·케이블방송 상담에 쓰이는 1644 대표번호를 모았습니다."},
    {"code": "1899", "title": "1899 고객센터 전화번호 전체 목록",
     "blurb": "가전·택배·홈쇼핑에서 자주 보이는 1899 대표번호를 모았습니다."},
    {"code": "080", "title": "080 수신자 부담 고객센터 전화번호 전체 목록",
     "blurb": "전화를 받는 쪽이 통화료를 내는 080 번호는 발신자 무료로 상담할 수 있습니다."},
    {"code": "070", "title": "070 번호 안내 — 인터넷전화·추가 번호 모음",
     "blurb": "070은 인터넷전화 번호입니다. 콜체크 대표번호로 등록된 곳은 없고, 공식 안내에 함께 적힌 추가 번호만 확인됩니다."},
]


def prefix_hub_for(digits: str):
    """번호의 앞자리에 해당하는 번호대 허브(1588·1577·1544·1599·1644·1899·080)를 돌려준다."""
    for p in PREFIX_HUBS:
        if p["code"] != "070" and digits.startswith(p["code"]):
            return p
    return None


def prefix_count_text(data: dict, code: str) -> str:
    """번호대 허브 칩에 붙는 개수 문구. 070은 대표번호가 없어 추가 번호 건수를 센다."""
    if code == "070":
        n = sum(1 for _, _, nat in other_number_rows(data) if nat.startswith("070"))
        return f"추가 {n}건"
    n = sum(1 for x in data["numbers"] if digits_of(x["number"]).startswith(code))
    return f"{n}곳"


def build_prefix(data: dict, spec: dict) -> str:
    base = data["site"]["base_url"]
    root = "../.."
    code = spec["code"]
    cat_map = {c["slug"]: c for c in data["categories"]}
    matched = [n for n in data["numbers"] if digits_of(n["number"]).startswith(code)]
    alt_matches = []
    if code == "070":
        alt_matches = [(n, a, nat) for n, a, nat in other_number_rows(data) if nat.startswith("070")]

    cards = "".join(number_card(n, root, cat_map[n["category"]]) for n in matched)
    grid = (f'<div class="num-grid">{cards}</div>' if cards else
            f'<p class="muted">{code}으로 시작하는 대표번호는 콜체크에 아직 등록되어 있지 않습니다. 아래 추가 번호를 확인하세요.</p>')
    alt_html = ""
    if alt_matches:
        alt_html = (
            '<div class="content-block" id="prefix-alt">'
            f'<h2>{esc(code)} 추가 번호 ({len(alt_matches)}건)</h2>'
            '<p class="muted">콜체크에 대표번호로 등록된 070 번호는 없고, 각 기관 공식 안내에 함께 적힌 추가 번호만 있습니다.</p>'
            '<div class="mini-grid">' + "".join(
                f'<a class="mini-link" href="{root}/{path_for(n["slug"])}index.html#other-numbers">'
                f'<span>{esc(n["name"])} — {esc(a["label"])}</span>'
                f'<strong>{esc(a["number"])}</strong></a>'
                for n, a, nat in alt_matches
            ) + '</div></div>'
        )
    other_links = "".join(
        f'<a class="shortcut-link" href="{root}/prefix/{p["code"]}/index.html">'
        f'<span class="shortcut-name">{esc(p["code"])}</span>'
        f'<span class="shortcut-num">{prefix_count_text(data, p["code"])}</span></a>'
        for p in PREFIX_HUBS if p["code"] != code
    )
    body = f"""<main>
<section class="page-head">
  <div class="wrap">
    <nav class="crumb" aria-label="위치"><a href="{root}/index.html">콜체크</a><span>/</span><span>{esc(code)} 번호대</span></nav>
    <p class="kicker">번호대별 허브</p>
    <h1>{esc(spec['title'])}</h1>
    <p class="page-sub">{esc(spec['blurb'])} {esc(code)}로 시작하는 공식 번호 {len(matched)}곳의 운영시간과 상담원 연결 방법을 확인하세요.</p>
  </div>
</section>
<section class="section">
  <div class="wrap">
    <p class="result-line">{esc(code)} 번호대 {len(matched)}곳</p>
    {grid}
  </div>
</section>
<section class="section section-alt">
  <div class="wrap">
    {alt_html}
    <div class="content-block">
      <h2>다른 번호대 보기</h2>
      <div class="shortcut-links">{other_links}</div>
    </div>
    <div class="content-block">
      <h2>번호대 읽는 법과 사칭 구분</h2>
      <div class="mini-grid">
        <a class="mini-link" href="{root}/guide/number-prefixes/index.html"><span>1588·1899·1644·070·080, 번호 앞자리로 성격을 읽는 법</span><strong>번호 읽기</strong></a>
        <a class="mini-link" href="{root}/guide/070-1588-missed-call-scam-report/index.html"><span>070·1588·1661 부재중 전화 공식 vs 스팸 구분 리포트</span><strong>총정리 리포트</strong></a>
      </div>
    </div>
  </div>
</section>
</main>"""
    title = f"{spec['title']} | 콜체크"
    desc = (f"{spec['blurb']} {code}로 시작하는 공식 번호 {len(matched)}곳의 운영시간, 상담원 연결 방법, "
            "무료번호 여부를 한 화면에 정리했습니다.")
    extra = f'<script type="application/ld+json">{json.dumps({
        "@context": "https://schema.org", "@type": "CollectionPage", "name": spec["title"],
        "url": f"{base}/prefix/{code}/", "inLanguage": "ko-KR", "description": desc,
    }, ensure_ascii=False)}</script>'
    return page(title, desc, root, body, data, f"{base}/prefix/{code}/", extra, "page-cat")


# ---------------------------------------------------------------- 최신 사칭·스미싱 주의
# 2026년 12월 실제 사칭·스미싱 동향(금융감독원 소비자경보 2026-30호 등)을
# 번호 상세 페이지의 3초 결론 바로 아래에 카테고리별 주의 박스로 붙인다.
SCAM_ALERTS = {
    "delivery-shopping": {
        "title": "택배·쇼핑몰 사칭 스미싱 — '재배송비' 가짜 결제창 주의",
        "items": [
            "금융감독원 소비자경보 2026-30호(2026-12-14): '배송 불가·재배송비 결제' 가짜 결제창에 카드정보를 입력하도록 유도한 뒤 해외 고액 부정결제를 일으키는 스미싱이 늘고 있습니다. 재배송비 4,000원을 내려다 약 270만원이 결제된 사례가 있습니다.",
            "택배사·쇼핑몰 발신번호를 도용한 문자도 있습니다(예: 쿠팡 1577-7011로 표시된 문자). 링크를 누르지 말고 공식 앱에서 주문·배송 상태를 직접 확인하세요.",
            "카드정보를 입력했다면 즉시 카드사에 카드 정지를 요청하고 112·1332로 신고하세요.",
        ],
        "links": [("118", "tel:118"), ("112", "tel:112"), ("1332", "tel:1332"),
                  ("12월 스미싱 사례 자세히", "guide/070-1588-missed-call-scam-report/index.html#dec-2026-scams")],
    },
    "finance": {
        "title": "카드사·은행·보험사 사칭 전화·문자 주의",
        "items": [
            "'신청하지 않은 카드 배송', '치과 치료 환급 혜택' 등을 빙자한 사칭 전화·문자와 가짜 취소 번호 안내가 늘고 있습니다.",
            "카드사·은행·보험사는 전화로 비밀번호·인증번호·앱 설치·원격제어를 요구하지 않습니다. 요구가 나오면 끊고 카드 뒷면이나 이 페이지의 공식 번호로 직접 다시 전화하세요.",
            "이미 결제·송금했거나 정보를 입력했다면 112 또는 금융감독원 1332로 신고하고 카드사에 카드 정지를 요청하세요.",
        ],
        "links": [("112", "tel:112"), ("1332", "tel:1332"), ("118", "tel:118"),
                  ("12월 스미싱 사례 자세히", "guide/070-1588-missed-call-scam-report/index.html#dec-2026-scams")],
    },
    "telecom": {
        "title": "'통신 서비스 정지 예정' 자동음성·이관부서 사칭 주의",
        "items": [
            "'통신 서비스가 2시간 뒤 정지 예정'이라는 자동음성으로 ARS 1번을 누르게 한 뒤 상담원을 사칭하는 전화가 늘고 있습니다.",
            "인터넷 이관부서를 사칭해 계좌·카드 정보나 앱 설치를 요구하는 경우도 있습니다. 통신사는 전화로 앱 설치나 계좌 이체를 요구하지 않습니다.",
            "정지 안내가 의심되면 끊고 이 페이지의 공식 고객센터 번호나 공식 앱에서 직접 확인하세요.",
        ],
        "links": [("118", "tel:118"), ("112", "tel:112"),
                  ("12월 스미싱 사례 자세히", "guide/070-1588-missed-call-scam-report/index.html#dec-2026-scams")],
    },
    "public": {
        "title": "법원·검찰·교통민원24 사칭 문자·전화 주의",
        "items": [
            "'법원·법인·세관·우체국 등기 반송' 안내를 빙자한 문자와 중수청·검찰을 사칭하는 전화가 늘고 있습니다.",
            "'교통민원24' 사칭 과태료 문자에 주의하세요. 경찰청 교통 과태료 전자고지서는 카카오톡·PASS로만 발송되고 문자메시지로는 보내지 않습니다(가짜 결제창 1만5,000원→약 650만원 피해 사례).",
            "기관을 사칭해 송금이나 카드정보를 요구하면 끊고 112·118로 신고하세요.",
        ],
        "links": [("112", "tel:112"), ("118", "tel:118"), ("1332", "tel:1332"),
                  ("12월 스미싱 사례 자세히", "guide/070-1588-missed-call-scam-report/index.html#dec-2026-scams")],
    },
    "general": {
        "title": "발신번호 도용 스미싱·070 대량 광고 전화 주의",
        "items": [
            "공식 번호를 도용하거나 070 대량 광고 대역(070-8997-xxxx·070-7737~7739-xxxx·070-4198-xxxx)으로 발신해 앱 설치·결제를 유도하는 스미싱이 늘고 있습니다.",
            "문자 속 링크를 누르지 말고, 의심되면 끊고 이 페이지의 공식 번호로 직접 확인하세요.",
            "스미싱·스팸 신고는 118, 사기·사칭 신고는 112입니다.",
        ],
        "links": [("118", "tel:118"), ("112", "tel:112"),
                  ("12월 스미싱 사례 자세히", "guide/070-1588-missed-call-scam-report/index.html#dec-2026-scams")],
    },
}
SCAM_ALERT_CATEGORY = {
    "delivery": "delivery-shopping", "shopping": "delivery-shopping",
    "finance": "finance", "insurance": "finance",
    "telecom": "telecom", "public": "public",
}


def scam_alert_block(n: dict, root: str) -> str:
    """번호 상세 페이지의 '최신 사칭·스미싱 주의' 콜아웃 박스(카테고리별)."""
    key = SCAM_ALERT_CATEGORY.get(n["category"], "general")
    a = SCAM_ALERTS[key]
    items = "".join(f"<li>{esc(t)}</li>" for t in a["items"])
    links = " · ".join(
        f'<a href="{esc(h if h.startswith("tel:") else root + "/" + h)}">{esc(label)}</a>'
        for label, h in a["links"]
    )
    return f"""<aside class="scam-alert" id="scam-alert" aria-label="최신 사칭·스미싱 주의">
  <p class="scam-alert-kicker">최신 사칭·스미싱 주의 · 2026년 12월</p>
  <h2 class="scam-alert-title">{esc(a["title"])}</h2>
  <ul class="scam-alert-list">{items}</ul>
  <p class="scam-alert-links">신고·확인: {links}</p>
</aside>"""


LUNCH_RE = re.compile(r"점심\s*(\d{2}:\d{2}~\d{2}:\d{2})")


def timing_block(n: dict, cat: dict, root: str) -> str:
    """상세 페이지용 통화 타이밍·대체 채널 블록.

    업체가 공식 안내한 대기 시간 통계가 아니므로, 운영시간에서 확인되는 사실(24시간·
    점심시간)과 업종 공통 경향만 적고 출처를 명시한다.
    """
    wd = n["hours"]["weekday"]
    rows = []
    if "24시간" in wd and "긴급출동" in wd:
        rows.append(("운영 성격", "긴급출동 서비스는 연중무휴 24시간 연결되는 번호입니다. 일반 주문·계정 상담 운영시간은 공식 페이지에 따로 표시되어 있지 않으니, 긴급 상황이 아니면 낮 시간대에 전화하거나 앱·홈페이지의 공식 창구를 먼저 확인하세요."))
    elif "24시간" in wd:
        rows.append(("운영 성격", "24시간 연결되는 번호라 통화 시간대에 따른 대기 차이가 크지 않습니다. 야간에는 자동 안내로 처리되는 업무가 많으니, 상담원이 필요한 일은 낮에 전화하는 편이 좋습니다."))
    else:
        rows.append(("한산한 때", "평일 오전 10시~11시, 오후 2시~4시가 대체로 한산합니다. " + BUSY_BY_CATEGORY.get(cat["slug"], "")))
        lunch = LUNCH_RE.search(wd)
        if lunch:
            rows.append(("피할 때", f"평일 {lunch.group(1)}은 점심시간이라 상담이 늦어질 수 있습니다. 월요일 오전과 연휴 다음 날도 대기가 깁니다."))
        else:
            rows.append(("피할 때", "업무 시작 직후인 오전 9시대와 마감 직전, 월요일 오전과 연휴 다음 날은 대기가 깁니다."))

    labels = []
    for o in n["online"]:
        if o["label"] not in labels:
            labels.append(o["label"])
        if len(labels) == 2:
            break
    rows.append((
        "대체 채널",
        "전화 대기가 길면 앱이나 홈페이지 1:1 문의, 채팅 상담, 콜백(회신 요청)처럼 수화기를 붙들지 않는 창구를 먼저 확인해 보세요. "
        "아래 ‘전화 없이 처리하기’에서 " + esc(", ".join(labels)) + " 등 공식 창구를 볼 수 있습니다.",
    ))

    rows_html = "".join(
        f'<div class="timing-row"><dt>{esc(k)}</dt><dd>{v}</dd></div>' for k, v in rows
    )
    return f"""<section class="content-block" id="timing">
  <h2>통화 타이밍과 대체 채널</h2>
  <dl class="timing-box">{rows_html}</dl>
  <p class="hours-note">한산한 때와 붐비는 때는 같은 업종 고객센터에서 공통으로 보이는 경향이며, 이 업체가 공식적으로 안내한 대기 시간은 아닙니다. 운영시간은 위 표를 그대로 따르세요.</p>
  <p class="hours-note"><a href="{root}/guide/call-center-busy-hours/index.html">고객센터 덜 붐비는 시간과 통화 전 준비</a> · <a href="{root}/guide/ars-fast-connect/index.html">상담원 연결 요령</a></p>
</section>"""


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
    "insurance": '<path d="M12 3 5 6v6c0 4.2 2.9 7.3 7 9 4.1-1.7 7-4.8 7-9V6l-7-3Z"/><path d="m9 12 2 2 4-4"/>',
    "travel": '<path d="M2.5 16.5h19"/><path d="M6 12.5 3.5 10V7.5l2.5 1 2-1.5V4h2v3l2 1.5 2.5-1V10L12 12.5v4h-2.5v-4L6 12.5Z"/>',
    "medical": '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M12 8v8M8 12h8"/>',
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
      <a href="{root}/directory.html">전체 번호</a>
      <a href="{root}/guide/index.html">가이드</a>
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


def safety_strip() -> str:
    """모든 페이지 상단에 붙는 118/112 신고 바로가기 띠.

    스미싱·사칭 전화를 받았을 때 가장 먼저 찾아야 할 공식 신고 번호를
    헤더 바로 아래 같은 자리에 둔다. 기존 정보 사이트 톤(네이비·파랑)을 유지한다.
    """
    return """<div class="safety-strip">
  <div class="wrap safety-strip-inner">
    <span class="safety-strip-label">사칭 전화·문자 피해 신고</span>
    <a href="tel:118"><b>118</b> 불법스팸·스미싱 신고</a>
    <a href="tel:112"><b>112</b> 사기·사칭 신고</a>
  </div>
</div>"""


def footer(data: dict, root: str) -> str:
    return f"""<footer class="site-footer">
  <div class="wrap footer-grid">
    <div class="footer-brand">
      <p class="footer-logo">콜체크 <span>CallCheck</span></p>
      <p class="footer-desc">부재중 전화의 공식 주인을 찾고, 다시 걸기 전에 확인할 것을 정리합니다.<br>표시된 번호와 운영시간은 공식 홈페이지에서 확인한 뒤 직접 정리한 것입니다.</p>
      <p class="footer-cross"><a href="https://callcheck-en.github.io/">미국·캐나다 번호가 궁금하신가요? &rarr; CallCheck EN</a></p>
    </div>
    <div class="footer-links">
      <div>
        <p class="footer-title">카테고리</p>
        {''.join(f'<a href="{root}/category/{c["slug"]}/index.html">{esc(c["name"])}</a>' for c in data["categories"])}
      </div>
      <div>
        <p class="footer-title">안내</p>
        <a href="{root}/about.html">서비스 소개</a>
        <a href="{root}/guide/index.html">번호·ARS 가이드</a>
        <a href="{root}/directory.html">전체 고객센터 목록</a>
        <a href="{root}/contact.html">문의·정보 제보</a>
        <a href="{root}/terms.html">이용약관·면책</a>
        <a href="{root}/privacy.html">개인정보 처리방침</a>
        <a href="{root}/index.html#guide">부재중 전화 확인 순서</a>
      </div>
    </div>
  </div>
  <div class="wrap footer-bottom">
    <p>© 2026 콜체크. 각 브랜드·기관과 무관한 정보 안내 사이트입니다.</p>
    <p>사이트 최종 갱신일 {fmt_date(SITE_UPDATED_ON)}</p>
  </div>
</footer>"""


def page(title: str, description: str, root: str, body: str, data: dict,
         canonical: str, extra_head: str = "", body_class: str = "",
         robots: str = "index,follow", og_image: str | None = None,
         og_alt: str | None = None) -> str:
    og_url = data["site"]["base_url"] + (og_image or OG_IMAGE_PATH)
    og_alt_text = og_alt or OG_IMAGE_ALT
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="robots" content="{robots}">
<meta name="naver-site-verification" content="0e5afe4459951ad98fe31242d4e53d420dfd5ac8" />
{GA_SNIPPET}
<link rel="canonical" href="{canonical}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="콜체크">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{canonical}">
<meta property="og:locale" content="ko_KR">
<meta property="og:image" content="{og_url}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(og_alt_text)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{og_url}">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="theme-color" content="#0E2C4A">
<link rel="icon" href="{root}/assets/favicon.svg" type="image/svg+xml">
<link rel="alternate" type="application/rss+xml" title="콜체크 최신 업데이트" href="{root}/rss.xml">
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
{safety_strip()}
{body}
{footer(data, root)}
<script src="{root}/assets/app.js" defer></script>
</body>
</html>
"""


def verified_badge() -> str:
    # '사칭 아님'만 있으면 발신번호를 변작한 전화도 안심하고 받게 된다.
    # 공식 번호임과 동시에 표시번호는 조작될 수 있다는 점을 배지에서 바로 읽히게 둔다.
    return ('<span class="badge badge-verified">'
            '<svg viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m5 10.4 3.2 3.2L15 6.8"/></svg>'
            '<span>공식 확인 번호<span class="badge-sep">·</span>발신번호 변작 주의</span></span>')


def number_card(n: dict, root: str, cat: dict) -> str:
    nat = national_digits(n["number"])
    search = " ".join([n["name"], n["number"], n["digits"], nat, n["category_name"],
                       " ".join(n.get("keywords", []))])
    return f"""<a class="num-card" href="{root}/{path_for(n['slug'])}index.html" data-search="{esc(search)}" data-cat="{n['category']}" data-digits="{nat}" data-name="{esc(n['name'])}" data-phone="{esc(n['number'])}">
  <span class="num-card-cat">{icon(cat['icon'], 'ico ico-sm')}{esc(n['category_name'])}</span>
  <strong class="num-card-name">{esc(n['name'])}</strong>
  <span class="num-card-phone">{esc(n['number'])}</span>
  <span class="num-card-desc">{esc(n['tagline'])}</span>
  <span class="num-card-go">바로 보기<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m9 5 7 7-7 7"/></svg></span>
</a>"""


def other_number_rows(data: dict) -> list[tuple[dict, dict, str]]:
    """상세 페이지 '함께 쓰는 번호'에 적힌 번호를 검색용 카드로 뽑는다.

    이미 따로 등록된 대표번호와 같은 번호, 전화번호가 아닌 항목(홈페이지·이메일),
    여러 페이지에 겹쳐 적힌 번호는 한 번만 남긴다.
    """
    seen = {national_digits(n["number"]) for n in data["numbers"]}
    rows = []
    for n in data["numbers"]:
        for a in n.get("alt_numbers") or []:
            nat = national_digits(a["number"])
            if not nat or nat in seen:
                continue
            seen.add(nat)
            rows.append((n, a, nat))
    return rows


def other_number_card(n: dict, a: dict, nat: str, root: str, cat: dict) -> str:
    shown = a["number"]
    search = " ".join([n["name"], a["label"], a["number"], nat,
                       n["category_name"], "추가 번호 다른 번호"])
    return f"""<a class="num-card num-card-other" hidden href="{root}/{path_for(n['slug'])}index.html#other-numbers" data-search="{esc(search)}" data-cat="{n['category']}" data-digits="{nat}" data-name="{esc(n['name'])}" data-phone="{esc(shown)}" data-other="1">
  <span class="num-card-cat">{icon(cat['icon'], 'ico ico-sm')}추가 번호 &middot; {esc(n['category_name'])}</span>
  <strong class="num-card-name">{esc(n['name'])} &mdash; {esc(a['label'])}</strong>
  <span class="num-card-phone">{esc(shown)}</span>
  <span class="num-card-desc">{esc(a['label'])} 번호입니다. {esc(n['name'])} 공식 안내에 대표번호와 함께 적혀 있습니다.</span>
  <span class="num-card-go">{esc(n['name'])} 페이지로 이동<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m9 5 7 7-7 7"/></svg></span>
</a>"""


def guide_card(g: dict, root: str) -> str:
    return f"""<a class="guide-card" href="{root}/guide/{g['slug']}/index.html">
  <span class="guide-card-kicker">{esc(g['kicker'])}</span>
  <strong class="guide-card-title">{esc(g['title'])}</strong>
  <span class="guide-card-desc">{esc(g['description'])}</span>
  <span class="guide-card-go">읽기<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m9 5 7 7-7 7"/></svg></span>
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
    other_by_slug: dict[str, list[tuple[dict, str]]] = {}
    for n, a, nat in other_number_rows(data):
        other_by_slug.setdefault(n["slug"], []).append((a, nat))
    all_cards = ""
    for n in data["numbers"]:
        all_cards += number_card(n, root, cat_map[n["category"]])
        for a, nat in other_by_slug.get(n["slug"], []):
            all_cards += other_number_card(n, a, nat, root, cat_map[n["category"]])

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

    # 홈은 검색용 번호 카드가 이미 있어서, 카테고리 블록에 같은 번호를
    # 미니 링크로 또 나열하지 않는다(외부 리뷰: 같은 번호 2~3번 반복).
    # 여기서는 8개 카테고리 입구만 카드로 보여 주고, 각 카테고리 페이지로 보낸다.
    cat_sections = ""
    for c in data["categories"]:
        items = [n for n in data["numbers"] if n["category"] == c["slug"]]
        cat_sections += f"""<a class="cat-card" id="cat-{c['slug']}" href="{root}/category/{c['slug']}/index.html">
  <span class="cat-card-top">{icon(c['icon'], 'ico')}<span class="cat-card-count">{len(items)}곳</span></span>
  <strong class="cat-card-name">{esc(c['name'])}</strong>
  <span class="cat-card-desc">{esc(c['description'])}</span>
  <span class="cat-card-go">번호 보기<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m9 5 7 7-7 7"/></svg></span>
</a>"""
    cat_sections = f'<div class="cat-card-grid">{cat_sections}</div>'

    prefix_cards = "".join(
        f'<a class="shortcut-link" href="{root}/prefix/{p["code"]}/index.html">'
        f'<span class="shortcut-name">{esc(p["code"])}</span>'
        f'<span class="shortcut-num">{prefix_count_text(data, p["code"])}</span></a>'
        for p in PREFIX_HUBS
    )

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
      <li><strong>{short_date(SITE_UPDATED_ON)}</strong><span>최종 갱신</span></li>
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
    <div class="lookalike" id="lookalike" hidden>
      <p class="lookalike-kicker">한 자리만 다른 번호</p>
      <p class="lookalike-title" id="lookalike-title"></p>
      <p class="lookalike-body" id="lookalike-body"></p>
      <div class="lookalike-actions">
        <a class="btn btn-navy" id="lookalike-official" href="{root}/index.html">공식 번호 페이지 열기</a>
        <a class="btn btn-ghost" href="{root}/guide/fake-support-check/index.html">사칭 번호 구별 기준 보기</a>
      </div>
    </div>
    <div class="num-grid" id="num-grid">
      {all_cards}
    </div>
    <div class="empty" id="empty" hidden>
      <p class="empty-lead" id="empty-lead">검색 결과가 없습니다. 번호 일부나 브랜드 이름으로 다시 찾아보세요.</p>
      <div class="unlisted" id="unlisted" hidden>
        <p class="unlisted-title">공식 확인된 번호 목록에 없습니다</p>
        <p class="unlisted-body">목록에 없다고 안전한 번호도, 위험한 번호도 아닙니다. 콜체크는 {len(data['numbers'])}곳의 공식 홈페이지에서 확인한 번호만 싣기 때문에, 새로 생긴 번호나 지점·대리점 번호는 여기에 없을 수 있습니다. 반대로 사칭·스미싱에 쓰이는 번호도 공식 목록에는 없는 것이 보통입니다. 다시 걸기 전에 다섯 단계로 확인하고, 이 번호의 주인을 알고 있다면 알려주세요.</p>
        <div class="unlisted-actions">
          <a class="btn btn-navy" href="{root}/guide/missed-call-checklist/index.html">다시 걸기 전 5단계 확인</a>
          <a class="btn btn-ghost" id="suggest-btn" href="{root}/contact.html">이 번호 제보하기</a>
        </div>
      </div>
    </div>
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

<section class="section" id="guides">
  <div class="wrap">
    <div class="section-head">
      <div>
        <p class="kicker">가이드</p>
        <h2>번호를 읽는 법부터 차근차근</h2>
      </div>
      <p class="section-desc">총정리 리포트와 실전 가이드 {len(GUIDES)}편입니다.</p>
    </div>
    <div class="guide-grid">{''.join(guide_card(g, root) for g in GUIDES)}</div>
  </div>
</section>

<section class="section section-alt" id="prefixes">
  <div class="wrap">
    <div class="section-head">
      <div>
        <p class="kicker">번호대별 찾기</p>
        <h2>앞자리로 번호대별로 찾기</h2>
      </div>
      <p class="section-desc">1588·1577·1544·1599·1644·1899·080·070 번호를 앞자리별로 모았습니다.</p>
    </div>
    <div class="shortcut-group"><div class="shortcut-links">{prefix_cards}</div></div>
    <p class="hours-note">번호 앞자리의 성격과 통화료 차이는 <a href="{root}/guide/number-prefixes/index.html">번호 앞자리로 성격을 읽는 법</a>, 070·1588 사칭 구분은 <a href="{root}/guide/070-1588-missed-call-scam-report/index.html">부재중 전화 공식 vs 스팸 구분 리포트</a>에서 자세히 볼 수 있습니다.</p>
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

<section class="section section-alt">
  <div class="wrap note-box">
    <div>
      <h2>{len(data['numbers'])}곳 전체 번호를 한 화면에서</h2>
      <p>업체명·대표번호·운영시간만 모은 <a href="{root}/directory.html">전체 고객센터 목록</a>을 따로 만들었습니다. 훑어보다 필요한 이름을 누르면 발신 사유와 ARS 연결 방법까지 정리된 상세 페이지로 이동합니다.</p>
    </div>
    <a class="btn btn-ghost" href="{root}/directory.html">전체 번호 목록 보기</a>
  </div>
</section>

<section class="section section-note">
  <div class="wrap note-box">
    <div>
      <h2>번호와 운영시간은 바뀔 수 있습니다</h2>
      <p>콜체크는 각 브랜드·기관의 공식 홈페이지와 고객센터 안내 화면을 확인해 정리합니다. 확인일 이후 운영시간이 바뀌었을 수 있으므로, 중요한 업무 전에는 공식 페이지에서 한 번 더 확인하세요. 잘못된 정보는 <a href="{root}/contact.html">문의·정보 제보</a>로 알려주시면 반영하겠습니다.</p>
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
    return page(title, desc, root, body, data, f"{base}/category/{cat['slug']}/", "", "page-cat",
                og_image=og_image_for_category(cat["slug"]),
                og_alt=f"{cat['name']} 고객센터 번호 모음 — 콜체크")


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
    verified = n.get("verified_on") or VERIFIED_ON
    cat = next(c for c in data["categories"] if c["slug"] == n["category"])
    related = [x for x in data["numbers"] if x["category"] == n["category"] and x["slug"] != n["slug"]][:4]
    faq = faq_with_what_call(n, faq_with_weekend(n))
    prefix_spec = prefix_hub_for(n["digits"])
    inquiries = "".join(f'<li class="tag-chip">{esc(c)}</li>' for c in inquiry_chips(n))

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
    if n.get("ars"):
        ars_block = f"""<section class="content-block" id="ars">
  <h2>ARS 단축번호와 연결 팁</h2>
  {ars}
  <p class="muted">{esc(n['ars_note'])}</p>
</section>"""
    else:
        ars_block = f"""<section class="content-block" id="ars">
  <h2>전화 연결 팁</h2>
  <p class="ars-tip">{esc(n['ars_note'])}</p>
  <p class="hours-note">상담사 연결은 첫 안내 멘트에서 알려주는 번호를 따르면 됩니다. 많은 고객센터가 0번을 상담사 연결로 배정하지만 업체마다 다르니, ‘상담사 연결’ 안내가 나오는 번호를 확인하는 것이 정확합니다. 대기가 길면 아래 ‘전화 없이 처리하기’의 앱·채팅을 먼저 이용하세요.</p>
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
    # 상위 번호에만 넣는 고유 문맥 블록(사칭 체크리스트·상담 전 준비 사항).
    # 같은 틀을 모든 번호에 복제하지 않고, 해당 기관에 맞는 내용이 있을 때만 렌더링한다.
    extra_html = ""
    for blk in n.get("extra_blocks") or []:
        items = "".join(f"<li>{esc(x)}</li>" for x in blk["items"])
        extra_html += (f'<section class="content-block" id="{esc(blk["id"])}">\n'
                       f'        <h2>{esc(blk["heading"])}</h2>\n'
                       f'        <p class="muted">{esc(blk["lead"])}</p>\n'
                       f'        <ul class="check-list">{items}</ul>\n'
                       '      </section>\n\n')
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
        for f in faq
    )
    guide_by_slug = {g["slug"]: g for g in GUIDES}
    aside_guides = "".join(
        f'<a class="mini-link two-line" href="{root}/guide/{slug}/index.html"><span>{esc(guide_by_slug[slug]["title"])}</span><strong>{esc(guide_by_slug[slug]["kicker"])}</strong></a>'
        for slug in GUIDES_FOR_CATEGORY.get(n["category"], []) if slug in guide_by_slug
    )

    shortcut_section = (telecom_shortcut_block(data, root, n["slug"])
                        if n["category"] == "telecom"
                        else category_shortcut_block(data, root, n))
    shortcut_html = f"\n      {shortcut_section}\n" if shortcut_section else ""
    prefix_fact = (
        f'<div><dt>번호대</dt><dd><a href="{root}/prefix/{prefix_spec["code"]}/index.html">'
        f'{prefix_spec["code"]} 번호 전체 보기</a></dd></div>'
        if prefix_spec else ""
    )
    keywords_meta = ", ".join([n["name"], n["number"], n["digits"], "고객센터", "전화번호", "운영시간", "부재중", "발신 사유", "스팸 확인"] + n.get("keywords", [])[:6])
    name_suffix = "" if n["name"].endswith(("콜센터", "고객센터")) else ' <span class="detail-title-sub">고객센터</span>'

    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": f["q"],
             "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
            for f in faq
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
          <span class="detail-title-name">{esc(n['name'])}{name_suffix}</span>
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

      {scam_alert_block(n, root)}

      {extra_html}
      <section class="content-block" id="inquiry">
        <h2>자주 찾는 문의</h2>
        <p class="muted">이 번호로 연결해 주로 묻는 문의 유형입니다. 아래 처리 순서와 함께 보세요.</p>
        <ul class="tag-chips">{inquiries}</ul>
      </section>

      <section class="content-block" id="hours">
        <h2>운영시간</h2>
        {hours_table(n)}
      </section>

      {timing_block(n, cat, root)}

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

      {related_block(data, n, root)}
{shortcut_html}
      <section class="content-block" id="source">
        <h2>출처와 확인일</h2>
        <p class="muted">{esc(n['name'])} 공식 안내를 {fmt_date(verified)}에 확인해 정리했습니다. 번호와 운영시간은 사정에 따라 바뀔 수 있으니 중요한 업무 전에는 공식 페이지에서 다시 확인하세요.</p>
        <a class="source-link" href="{esc(n['official_url'])}" target="_blank" rel="noopener noreferrer">{esc(n['official_url'])}</a>
      </section>
    </div>

    <aside class="detail-aside">
      <div class="aside-card">
        <p class="aside-title">한눈에 보기</p>
        <dl class="fact-list">
          <div><dt>공식 대표번호</dt><dd><a href="tel:{esc(n['tel'])}">{esc(n['number'])}</a></dd></div>
          <div><dt>평일</dt><dd{' class="unknown"' if hours_unknown(n['hours']['weekday']) else ''}>{esc(n['hours']['weekday'])}</dd></div>
          <div><dt>토요일</dt><dd{' class="unknown"' if hours_unknown(n['hours']['saturday']) else ''}>{esc(n['hours']['saturday'])}</dd></div>
          <div><dt>일요일</dt><dd{' class="unknown"' if hours_unknown(n['hours']['sunday']) else ''}>{esc(n['hours']['sunday'])}</dd></div>
          {prefix_fact}
          <div><dt>확인일</dt><dd>{fmt_date(verified)}</dd></div>
        </dl>
        <a class="btn btn-navy btn-block" href="tel:{esc(n['tel'])}">전화 걸기</a>
      </div>
      {'<div class="aside-card" id="other-numbers"><p class="aside-title">함께 쓰는 번호</p><ul class="alt-list">' + alt + '</ul><p class="alt-note">공식 안내에 함께 적힌 용도별 번호입니다. 위 <a href="' + root + '/index.html#numbers">번호 찾기</a>에서 이 번호로도 검색됩니다.</p></div>' if alt else ''}
      <div class="aside-card">
        <p class="aside-title">관련 가이드</p>
        <div class="mini-grid one">{aside_guides}</div>
      </div>
      <div class="aside-card">
        <p class="aside-title">{esc(cat['name'])} 다른 번호</p>
        <div class="mini-grid one">{related_html}</div>
      </div>
    </aside>
  </div>
</section>
</main>
<a class="mobile-call-bar" href="tel:{esc(n['tel'])}" aria-label="{esc(n['name'])} {esc(n['number'])}로 전화 걸기">
  <span>{esc(n['name'])} {phone_html(n['number'])}</span><strong>전화 걸기</strong>
</a>"""

    variants = f" ({n['digits']})" if '-' in n['number'] else ""
    name_label = n["name"] if n["name"].endswith(("고객센터", "콜센터")) else f"{n['name']} 고객센터"
    title = f"{n['number']} {name_label} 전화번호·상담원 연결·운영시간 | 콜체크"
    desc = (f"{n['number']} {name_label} 전화번호{variants}입니다. "
            "무슨 전화인지, 운영시간과 상담원 연결 방법, 무료번호 여부를 확인하세요. "
            f"부재중 발신 사유와 스팸·사칭 구별, ARS 연결 순서를 정리했습니다. {n['tagline']}.")
    extra_short = " 공식 번호와 확인일을 함께 정리했습니다."
    if len(desc) + len(extra_short) <= 160:
        desc += extra_short
    if len(desc) < 140:
        desc += " 공식 안내 기준으로 정리했습니다."
    return page(title, desc, root, body, data, url_for(base, n["slug"]), extra, "page-number",
                og_image=og_image_for_category(n["category"]),
                og_alt=f"{n['name']} {n['number']} — 콜체크")


def build_directory(data: dict) -> str:
    """전체 고객센터를 카테고리별로 한 화면에 모은 목록.

    상세 페이지로 들어가는 내부 링크를 한 장에 모아 두면, 검색 로봇이 모든 번호 상세를
    더 빠짐없이 발견한다. 이용자에게는 번호만 빨리 훑어보는 용도다.
    """
    base = data["site"]["base_url"]
    root = "."
    total = len(data["numbers"])

    jump = "".join(
        f'<a class="dir-jump-link" href="#dir-{c["slug"]}">{icon(c["icon"], "ico ico-sm")}'
        f'<span class="dir-jump-name">{esc(c["name"])}</span>'
        f'<b>{len([n for n in data["numbers"] if n["category"] == c["slug"]])}</b></a>'
        for c in data["categories"]
    )

    blocks = ""
    for c in data["categories"]:
        items = [n for n in data["numbers"] if n["category"] == c["slug"]]
        rows = "".join(dir_row(n, root) for n in items)
        blocks += f"""<section class="dir-block" id="dir-{c['slug']}">
  <div class="dir-block-head">
    <h2>{icon(c['icon'], 'ico')}{esc(c['name'])} <span class="dir-block-count">{len(items)}곳</span></h2>
    <p>{esc(c['description'])}</p>
    <a class="text-link" href="{root}/category/{c['slug']}/index.html">카테고리 페이지<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m9 5 7 7-7 7"/></svg></a>
  </div>
  <p class="dir-row dir-row-head" aria-hidden="true"><span>업체·기관</span><span>대표번호</span><span>운영시간</span></p>
  <ul class="dir-list">{rows}</ul>
</section>"""

    body = f"""<main>
<section class="page-head">
  <div class="wrap">
    <nav class="crumb" aria-label="위치"><a href="{root}/index.html">콜체크</a><span>/</span><span>전체 번호 목록</span></nav>
    <p class="kicker">전체 목록</p>
    <h1>고객센터 대표번호 {total}곳 한눈에 보기</h1>
    <p class="page-sub">가전·통신·카드·보험·택배·쇼핑·병원·항공·공공 {len(data['categories'])}개 분야의 공식 대표번호와 요약 운영시간을 모았습니다. 이름을 누르면 전화가 오는 이유와 ARS 연결 방법까지 정리된 상세 페이지로 이동합니다.</p>
    <ul class="dir-facts">
      <li><strong>{total}</strong><span>공식 번호</span></li>
      <li><strong>{len(data['categories'])}</strong><span>카테고리</span></li>
      <li><strong>{short_date(SITE_UPDATED_ON)}</strong><span>최종 갱신</span></li>
    </ul>
  </div>
</section>
<section class="section">
  <div class="wrap">
    <form class="search-mid" role="search" action="{root}/index.html" method="get">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/></svg>
      <input type="search" name="q" placeholder="번호·브랜드로 바로 찾기" aria-label="번호 또는 브랜드 검색">
      <button type="submit">검색</button>
    </form>
    <div class="dir-jump" role="group" aria-label="카테고리 바로가기">{jump}</div>
    {blocks}
  </div>
</section>
<section class="section section-alt">
  <div class="wrap">
    <div class="section-head">
      <div><p class="kicker">총정리 리포트</p><h2>업종별 고객센터 번호 총정리</h2></div>
      <p class="section-desc">카드 분실, 은행, 택배, 070·1588 번호를 비교표로 정리한 허브 페이지입니다.</p>
    </div>
    <div class="mini-grid">{''.join(f'<a class="mini-link two-line" href="{root}/guide/{h["slug"]}/index.html"><span>{esc(h["title"])}</span><strong>{esc(h["kicker"])}</strong></a>' for h in HUB_GUIDES)}</div>
  </div>
</section>
<section class="section section-note">
  <div class="wrap note-box">
    <div>
      <h2>번호와 운영시간은 바뀔 수 있습니다</h2>
      <p>각 번호는 공식 홈페이지와 고객센터 안내 화면에서 확인해 정리했고, 번호별 확인일은 상세 페이지에 표시합니다. 사이트 최종 갱신일은 {fmt_date(SITE_UPDATED_ON)}입니다. 목록에서 빠진 번호나 바뀐 시간은 <a href="{root}/contact.html">문의·정보 제보</a>로 알려주시면 대조해 반영하겠습니다.</p>
    </div>
    <a class="btn btn-ghost" href="{root}/guide/missed-call-checklist/index.html">다시 걸기 전 5단계</a>
  </div>
</section>
</main>"""

    list_ld = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": f"고객센터 대표번호 {total}곳",
        "numberOfItems": total,
        "itemListElement": [
            {"@type": "ListItem", "position": i,
             "name": f"{n['name']} {n['number']}",
             "url": url_for(base, n["slug"])}
            for i, n in enumerate(data["numbers"], 1)
        ],
    }
    crumb_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "콜체크", "item": base + "/"},
            {"@type": "ListItem", "position": 2, "name": "전체 번호 목록", "item": f"{base}/directory.html"},
        ],
    }
    extra = (f'<script type="application/ld+json">{json.dumps(list_ld, ensure_ascii=False)}</script>\n'
             f'<script type="application/ld+json">{json.dumps(crumb_ld, ensure_ascii=False)}</script>')

    title = f"고객센터 대표번호 전체 목록 {total}곳 · 운영시간 한눈에 | 콜체크"
    desc = (f"가전·통신·카드·보험·택배·쇼핑·병원·항공·공공 {len(data['categories'])}개 분야 "
            f"{total}곳의 공식 고객센터 대표번호와 운영시간을 카테고리별로 한 화면에 정리했습니다.")
    return page(title, desc, root, body, data, f"{base}/directory.html", extra, "page-doc page-directory")


def dir_row(n: dict, root: str) -> str:
    return (f'<li class="dir-row">'
            f'<a class="dir-name" href="{root}/{path_for(n["slug"])}index.html">{esc(n["name"])}</a>'
            f'<a class="dir-phone" href="tel:{esc(n["tel"])}">{esc(n["number"])}</a>'
            f'<span class="dir-hours">{esc(hours_short(n))}</span>'
            f'</li>')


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
    <h2>무엇을 하는 사이트인가요</h2>
    <p>콜체크는 생활에서 자주 걸려오는 번호를 분야별로 정리합니다. 각 번호마다 공식 대표번호, 운영시간, 전화가 오는 주된 이유 3가지, ARS 연결 방법, 전화 없이 처리하는 경로, 사칭 주의사항을 한 화면에 담았습니다. 모르는 번호로 전화가 왔을 때 번호의 주인을 확인하고, 다시 걸어도 되는지 판단하는 데 목적이 있습니다.</p>
    <p>2026년 12월 기준으로 가전·가구, 통신, 카드·은행, 보험·증권, 택배, 쇼핑·배달·OTT, 항공·자동차, 공공·생활, 병원·대학병원 9개 분야의 번호를 정리했습니다. 단순히 번호만 나열하지 않고, 그 번호로 전화가 오는 상황과 대응 순서를 함께 적는 것을 원칙으로 합니다.</p>
    <h2>번호를 확인하는 기준</h2>
    <p>번호와 운영시간은 각 브랜드·기관의 공식 홈페이지, 고객센터 안내 화면, 공식 공지에서 1차로 확인합니다. 검색 결과의 블로그나 카페 글은 참고만 하고, 공식 출처와 다르면 공식 출처를 따릅니다. 공식 페이지에 적힌 번호가 여러 개라면 용도별로 나누어 표시하고, 어느 번호가 어떤 업무를 담당하는지 함께 적습니다.</p>
    <p>확인되지 않은 운영시간이나 ARS 단축번호는 추측해 적지 않습니다. 공식 안내에 시간이 표시되어 있지 않으면 '공식 페이지 미기재'로 남기고, 단축번호가 확인되지 않으면 '음성 안내를 따르라'고 안내합니다. 각 상세 페이지 하단에는 공식 출처 링크와 확인일을 적어 두었습니다.</p>
    <h2>업데이트 정책</h2>
    <p>번호와 운영시간은 예고 없이 바뀔 수 있습니다. 콜체크는 전체 번호를 주기적으로 다시 확인하고, 확인일을 페이지마다 표시합니다. 이용자가 제보한 오류는 공식 출처와 대조한 뒤 다음 갱신에 반영합니다. 제보는 <a href="./contact.html">문의·정보 제보</a> 페이지의 이메일로 받습니다.</p>
    <p>브랜드 통합이나 서비스 종료처럼 큰 변화가 있으면 해당 페이지에 안내를 덧붙입니다. 예를 들어 아시아나항공 예약센터가 대한항공으로 통합되는 일정처럼, 확인일 이후에 효력이 바뀌는 정보는 본문에 날짜와 함께 적습니다.</p>
    <h2>정보의 한계</h2>
    <ul class="prose-list">
      <li>콜체크는 각 브랜드·기관이 운영하는 공식 사이트가 아닙니다.</li>
      <li>표시된 번호로 걸면 통화료는 이용자에게 부과됩니다. 무료 여부는 각 페이지에 적어 두었습니다.</li>
      <li>금융·공공기관을 사칭한 전화는 콜체크의 정보와 무관하게 사기일 수 있습니다. 의심되면 통화를 끊고 공식 번호로 직접 거세요.</li>
      <li>운영시간은 공휴일·임시휴무에 따라 달라질 수 있습니다. 중요한 업무 전에는 공식 페이지에서 한 번 더 확인하세요.</li>
      <li>ARS 단축번호는 상담 정책 변경으로 예고 없이 바뀔 수 있습니다.</li>
    </ul>
    <h2>광고와 운영</h2>
    <p>콜체크는 생활 정보를 정리해 공개하는 개인 운영 사이트입니다. 사이트 운영 비용을 위해 Google AdSense 등 제3자 광고가 표시될 수 있으며, 광고 수익은 사이트 운영과 정보 갱신에 사용됩니다. 광고는 콜체크의 정보 내용에 영향을 주지 않습니다.</p>
    <h2>문의</h2>
    <p>서비스 소개, 정보 정정, 제휴와 일반 문의는 <a href="./contact.html">문의·정보 제보</a> 페이지를 참고하세요. 이메일은 <a href="mailto:hello@harutest.com">hello@harutest.com</a>입니다.</p>
  </div>
</section>
</main>"""
    title = "서비스 소개 | 콜체크"
    desc = "콜체크가 번호와 운영시간을 확인하는 기준, 업데이트 정책, 정보의 한계와 오류 제보 방법을 정리했습니다."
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
    <p>콜체크는 회원가입과 로그인이 없으며, 이름·전화번호·주소 같은 개인정보를 직접 입력받지 않습니다. 검색어는 서버로 전송되지 않고 이용자의 브라우저 안에서만 처리됩니다. 문의 이메일을 보내는 경우에는 이용자가 자발적으로 적은 이메일 주소와 문의 내용이 전달됩니다.</p>
    <h2>2. 쿠키와 접속 기록</h2>
    <p>콜체크는 자체적으로 로그인 쿠키나 개인 식별 쿠키를 사용하지 않습니다. 사이트가 GitHub Pages에서 제공되는 과정에서 호스팅 사업자가 접속 기록을 처리할 수 있습니다. 광고와 통계 도구가 도입되면 아래 3항에 적은 범위에서 제3자 쿠키가 사용될 수 있습니다.</p>
    <h2>3. 제3자 광고와 통계 도구</h2>
    <p>콜체크는 사이트 운영 비용을 위해 Google AdSense를 통해 제3자 광고를 게재할 수 있습니다. Google을 포함한 제3자 광고 사업자는 이용자가 이 사이트나 다른 사이트를 방문한 기록을 바탕으로 맞춤형 광고를 표시하기 위해 쿠키를 사용할 수 있습니다. Google의 광고 쿠키 사용에 대한 자세한 내용은 Google 광고 및 콘텐츠 네트워크 정책에서 확인할 수 있습니다.</p>
    <p>또한 방문 통계 분석을 위해 Google Analytics를 사용할 수 있습니다. Google Analytics는 쿠키를 통해 방문 수, 유입 경로, 기기 종류 같은 통계 정보를 수집하지만, 개별 이용자를 직접 식별하는 정보는 수집하지 않습니다.</p>
    <p>맞춤형 광고를 원하지 않으면 <a href="https://adssettings.google.com/" target="_blank" rel="noopener noreferrer">Google 광고 설정</a>에서 맞춤형 광고를 사용 중지할 수 있습니다. 또는 <a href="https://www.aboutads.info/choices/" target="_blank" rel="noopener noreferrer">www.aboutads.info</a>에서 제3자 광고 사업자의 쿠키 사용을 거부할 수 있습니다. 브라우저 설정에서 쿠키 저장을 차단하거나 삭제하는 방법도 있습니다. 다만 쿠키를 차단하면 사이트의 일부 기능 이용이 제한될 수 있습니다.</p>
    <h2>4. 개인정보의 이용과 보관</h2>
    <p>문의 이메일로 받은 정보는 문의에 답변하고 정보를 정정하는 목적으로만 사용합니다. 법령에 따라 보관이 필요한 경우를 제외하고, 목적이 달성되면 지체 없이 파기합니다. 제3자에게 판매하거나 제공하지 않습니다.</p>
    <h2>5. 외부 링크</h2>
    <p>각 상세 페이지와 가이드에는 브랜드·기관의 공식 홈페이지와 Google 광고 설정 같은 외부 링크가 있습니다. 링크를 누르면 해당 사이트의 개인정보 처리방침이 적용되며, 콜체크는 그 사이트의 처리 방식을 통제하지 않습니다.</p>
    <h2>6. 이용자의 권리</h2>
    <p>이용자는 언제든지 브라우저 설정에서 쿠키를 삭제하거나 차단할 수 있습니다. 문의 이메일로 자신이 보낸 문의의 삭제를 요청할 수 있으며, 확인 후 처리합니다.</p>
    <h2>7. 문의</h2>
    <p>개인정보와 관련한 문의는 <a href="mailto:hello@harutest.com">hello@harutest.com</a>으로 보내주세요. 확인 후 처리하겠습니다.</p>
    <h2>8. 변경 고지</h2>
    <p>이 방침이 변경되면 이 페이지에 변경 내용과 시행일을 적어 공지합니다. 중요한 변경이 있으면 사이트 첫 화면에서도 안내합니다.</p>
  </div>
</section>
</main>"""
    title = "개인정보 처리방침 | 콜체크"
    desc = "콜체크의 개인정보 처리방침입니다. 검색어는 브라우저에서만 처리하고, Google AdSense·Analytics 쿠키와 맞춤형 광고 거부 방법을 안내합니다."
    return page(title, desc, ".", body, data, f"{base}/privacy.html", "", "page-doc")


def build_contact(data: dict) -> str:
    base = data["site"]["base_url"]
    body = f"""<main>
<section class="page-head">
  <div class="wrap narrow">
    <nav class="crumb" aria-label="위치"><a href="./index.html">콜체크</a><span>/</span><span>문의·정보 제보</span></nav>
    <h1>문의·정보 제보</h1>
    <p class="page-sub">잘못된 번호와 운영시간을 알려주시면 공식 출처와 대조해 반영합니다.</p>
  </div>
</section>
<section class="section">
  <div class="wrap narrow prose">
    <h2>이메일로 받습니다</h2>
    <p>정보 정정과 일반 문의는 <a href="mailto:hello@harutest.com">hello@harutest.com</a>으로 보내주세요. 제목에 문의 종류를 적으면 확인이 빠릅니다. 예: <strong>[번호 정정] OO은행 대표번호</strong>, <strong>[일반 문의] 사이트 이용</strong>.</p>
    <div class="suggest-box" id="suggest" hidden>
      <p class="suggest-title">검색에서 넘어온 번호</p>
      <p class="suggest-body">제보하실 번호는 <strong id="suggest-number"></strong>입니다. 어느 업체·기관 번호인지, 그 번호가 적힌 공식 홈페이지 주소를 함께 알려주세요. 사칭·스미싱에 쓰이는 번호라면 그 사실을 적어주시면 경고로 올리겠습니다.</p>
      <a class="btn btn-navy" id="suggest-mail" href="mailto:hello@harutest.com">이 번호 제보 메일 쓰기</a>
    </div>
    <h2>번호를 제보할 때 적어주세요</h2>
    <ul class="prose-list">
      <li>콜체크에서 본 페이지 주소(URL) 또는 브랜드 이름</li>
      <li>현재 표시된 번호와 운영시간</li>
      <li>정정이 필요한 내용과 그 근거가 되는 공식 홈페이지 주소</li>
      <li>가능하면 공식 안내 화면의 캡처 이미지</li>
    </ul>
    <p>공식 홈페이지에 적힌 번호와 운영시간을 기준으로 대조합니다. 블로그나 카페 글만으로는 반영이 어려울 수 있습니다. 확인되지 않은 정보는 '공식 페이지 미기재'로 남기고, 공식 출처가 확인되면 갱신합니다.</p>
    <h2>답변 시간</h2>
    <p>영업일 기준 3일 안에 답변하는 것을 목표로 합니다. 제보가 많거나 공식 기관의 회신이 필요한 경우에는 더 걸릴 수 있습니다. 답변은 보내주신 이메일로 회신합니다.</p>
    <h2>개인정보를 보내지 마세요</h2>
    <p>문의 과정에서 주민등록번호, 계좌번호, 카드번호, 비밀번호, 인증번호 같은 민감한 개인정보는 보내지 마세요. 콜체크는 번호와 운영시간을 확인하는 데 필요한 최소한의 정보만 요청합니다. 이미 보낸 민감 정보가 있다면 삭제를 요청해 주세요.</p>
    <h2>긴급 상황은 공식 기관으로</h2>
    <p>보이스피싱 피해, 범죄, 화재·응급 상황은 콜체크가 아니라 해당 기관에 바로 신고해야 합니다. 범죄·긴급 신고는 112, 화재·구급은 119, 보이스피싱 신고는 112 또는 금융감독원 1332, 스미싱 신고는 한국인터넷진흥원 118입니다.</p>
    <h2>광고·제휴 문의</h2>
    <p>광고와 제휴 문의도 같은 이메일로 받습니다. 다만 콜체크의 정보 내용과 확인 기준은 광고나 제휴 여부와 무관하게 유지합니다. 특정 업체의 번호를 유리하게 소개하거나, 확인되지 않은 정보를 광고 목적으로 게재하지 않습니다.</p>
  </div>
</section>
</main>"""
    title = "문의·정보 제보 | 콜체크"
    desc = "콜체크에 잘못된 번호와 운영시간을 제보하거나 일반 문의를 보내는 방법을 안내합니다."
    return page(title, desc, ".", body, data, f"{base}/contact.html", "", "page-doc")


def build_terms(data: dict) -> str:
    base = data["site"]["base_url"]
    body = f"""<main>
<section class="page-head">
  <div class="wrap narrow">
    <nav class="crumb" aria-label="위치"><a href="./index.html">콜체크</a><span>/</span><span>이용약관·면책</span></nav>
    <h1>이용약관 및 면책조항</h1>
    <p class="page-sub">시행일 {fmt_date(VERIFIED_ON)}</p>
  </div>
</section>
<section class="section">
  <div class="wrap narrow prose">
    <h2>제1조 목적</h2>
    <p>이 약관은 콜체크(이하 '사이트')가 제공하는 생활 정보 콘텐츠의 이용 조건과 책임 범위를 정합니다. 사이트는 부재중 전화 번호와 공식 고객센터 정보를 정리해 제공합니다.</p>
    <h2>제2조 정보의 성격</h2>
    <p>사이트의 모든 정보는 각 브랜드·기관이 공개한 공식 안내를 바탕으로 정리한 참고 자료입니다. 사이트는 브랜드·기관이 운영하는 공식 사이트가 아니며, 정보의 정확성·완전성·최신성을 보증하지 않습니다. 번호와 운영시간은 사정에 따라 바뀔 수 있으므로, 중요한 업무 전에는 반드시 해당 기관의 공식 페이지에서 다시 확인해야 합니다.</p>
    <p>각 페이지에 표시된 최종 확인일은 정보를 마지막으로 대조한 날짜입니다. 확인일 이후 변경된 내용은 반영되지 않았을 수 있습니다.</p>
    <h2>제3조 이용자의 책임</h2>
    <p>이용자는 사이트의 정보를 참고해 자신의 판단으로 전화와 거래를 진행합니다. 사이트는 이용자가 표시된 번호로 전화해 발생한 통화료, 수리비, 결제, 계약 등에 대해 책임지지 않습니다. 사이트의 정보를 근거로 한 투자·금융·의료·법률상 결정은 이용자의 책임입니다.</p>
    <h2>제4조 사칭과 사기 주의</h2>
    <p>사이트에 표시된 번호와 무관하게, 브랜드·기관을 사칭한 전화와 문자는 사기일 수 있습니다. 사이트는 사칭 전화로 인한 피해에 대해 책임지지 않습니다. 의심되는 전화를 받으면 통화를 끊고 공식 번호로 직접 확인하세요. 보이스피싱 피해는 112 또는 금융감독원 1332, 스미싱은 한국인터넷진흥원 118로 신고할 수 있습니다.</p>
    <h2>제5조 지식재산권</h2>
    <p>사이트가 직접 작성한 설명과 가이드의 저작권은 사이트 운영자에게 있습니다. 출처를 표시한 인용은 허용되지만, 사이트의 콘텐츠를 대량으로 복제해 다른 사이트에 게재하거나 상업적으로 재판매하는 행위는 금지합니다.</p>
    <h2>제6조 광고</h2>
    <p>사이트에는 Google AdSense 등 제3자 광고가 표시될 수 있습니다. 광고 내용은 광고 사업자와 광고주가 제공하며, 사이트는 광고 상품의 품질이나 거래에 대해 보증하지 않습니다. 광고를 통한 거래는 해당 광고주와 이용자 사이의 문제입니다.</p>
    <h2>제7조 서비스의 변경과 중단</h2>
    <p>사이트는 정보 갱신, 운영상 필요, 호스팅 사업자의 사정에 따라 서비스의 전부 또는 일부를 변경하거나 중단할 수 있습니다. 이로 인해 이용자에게 발생한 손해에 대해 사이트는 책임지지 않습니다.</p>
    <h2>제8조 면책</h2>
    <p>사이트는 천재지변, 통신 장애, 호스팅 장애 등 사이트의 통제를 벗어난 사유로 발생한 서비스 중단과 정보 오류에 대해 책임지지 않습니다. 사이트의 정보를 신뢰해 발생한 간접적·특별 손해에 대해서도 책임지지 않습니다.</p>
    <h2>제9조 약관의 변경</h2>
    <p>사이트는 필요에 따라 이 약관을 변경할 수 있습니다. 변경된 약관은 이 페이지에 시행일과 함께 게시하며, 게시 후 사이트를 이용하면 변경된 약관에 동의한 것으로 봅니다.</p>
    <h2>제10조 문의</h2>
    <p>약관과 관련한 문의는 <a href="mailto:hello@harutest.com">hello@harutest.com</a>으로 보내주세요.</p>
  </div>
</section>
</main>"""
    title = "이용약관·면책조항 | 콜체크"
    desc = "콜체크 이용약관과 면책조항입니다. 공식 안내 기준 정보 제공 목적, 사칭 주의, 책임 범위를 안내합니다."
    return page(title, desc, ".", body, data, f"{base}/terms.html", "", "page-doc")


def hub_table_html(tbl: dict, data: dict, root: str) -> str:
    """총정리 리포트의 비교표를 만든다.

    rows에 slug를 적은 표는 data/numbers.json의 업체명·대표번호·운영시간을 끌어와
    상세 페이지 링크와 tel 링크를 자동으로 붙인다.
    auto="prefix_counts" 표는 등록 번호의 앞자리 분포를 빌드 시점 데이터로 센다.
    """
    by_slug = {n["slug"]: n for n in data["numbers"]}
    total = len(data["numbers"])
    head = "".join(f'<th scope="col">{esc(c)}</th>' for c in tbl["columns"])
    rows_html = ""
    if tbl.get("auto") == "prefix_counts":
        for spec in tbl.get("prefixes", []):
            code = spec["code"]
            matched = [n for n in data["numbers"] if digits_of(n["number"]).startswith(code)]
            examples = ", ".join(
                f'{n["name"]} {n["number"]}' for n in matched[:spec.get("example_count", 3)]
            )
            share = f"{len(matched) / total * 100:.1f}%" if total else "0.0%"
            cells = [
                f'<b class="hub-prefix">{esc(spec.get("label", code))}</b>',
                f'{len(matched)}곳 <span class="hub-share">{share}</span>',
                esc(examples) if examples else "—",
                esc(spec.get("note", "")),
            ]
            rows_html += "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"
    else:
        for r in tbl.get("rows", []):
            n = by_slug.get(r["slug"])
            if not n:
                continue
            link = f'{root}/number/{n["slug"]}/index.html'
            extras = r.get("extra") or []
            if isinstance(extras, str):
                extra_html = esc(extras)
            else:
                parts = []
                for num, label in extras:
                    tel_num = digits_of(num)
                    # 해외에서 거는 국가번호(+82 …)는 tel: 링크에도 +를 붙여야 국제전화로 연결된다.
                    if tel_num.startswith("82") and len(tel_num) >= 10:
                        tel_num = "+" + tel_num
                    parts.append(
                        f'<span class="hub-alt"><a href="tel:{esc(tel_num)}">{esc(num)}</a>'
                        f'<span class="hub-extra">{esc(label)}</span></span>'
                    )
                extra_html = "".join(parts) if parts else "—"
            hours = esc(r.get("hours") or n["hours"]["weekday"])
            rows_html += (
                f'<tr><td><a class="hub-name" href="{link}">{esc(n["name"])}</a></td>'
                f'<td><a href="tel:{esc(n["tel"])}">{esc(n["number"])}</a></td>'
                f'<td>{extra_html}</td><td class="hub-hours">{hours}</td>'
                f'<td><a class="hub-go" href="{link}">상세 보기</a></td></tr>'
            )
    heading = f'<h3 class="hub-table-title">{esc(tbl["heading"])}</h3>' if tbl.get("heading") else ""
    note = f'<p class="hours-note">{esc(tbl["note"])}</p>' if tbl.get("note") else ""
    hint = '<p class="hub-scroll-hint">좌우로 밀어 표 전체를 볼 수 있습니다.</p>'
    return (
        f'<div class="hub-table-block">{heading}{hint}'
        f'<div class="ars-table-wrap hub-table-wrap"><table class="ars-table hub-table">'
        f'<thead><tr>{head}</tr></thead><tbody>{rows_html}</tbody></table></div>{note}</div>'
    )


def build_guide_index(data: dict) -> str:
    base = data["site"]["base_url"]
    cards = "".join(guide_card(g, "..") for g in GUIDES)
    body = f"""<main>
<section class="page-head">
  <div class="wrap">
    <nav class="crumb" aria-label="위치"><a href="../index.html">콜체크</a><span>/</span><span>가이드</span></nav>
    <p class="kicker">정보 가이드</p>
    <h1>번호와 고객센터를 다루는 법</h1>
    <p class="page-sub">업종별 번호를 비교표로 정리한 총정리 리포트와 함께, 앞자리 읽기부터 사칭 구별, 부재중 전화 확인, 스팸·스미싱 대응, 보이스피싱·결제 문의, ARS·비대면 상담까지 {len(GUIDES)}편으로 정리했습니다.</p>
  </div>
</section>
<section class="section">
  <div class="wrap">
    <div class="guide-grid">{cards}</div>
  </div>
</section>
</main>"""
    title = "번호·고객센터 정보 가이드 | 콜체크"
    desc = "번호 앞자리 읽기, 사칭 고객센터 구별, 부재중 전화 확인 순서, 스팸·스미싱 대응, 보이스피싱과 결제 문의, ARS·비대면 상담까지 정리한 콜체크 가이드입니다."
    return page(title, desc, "..", body, data, f"{base}/guide/", "", "page-doc")


def build_guide(data: dict, g: dict) -> str:
    base = data["site"]["base_url"]
    root = "../.."
    tables_by_after: dict[int, list[str]] = {}
    for t in g.get("tables", []):
        tables_by_after.setdefault(int(t.get("after", 0)), []).append(hub_table_html(t, data, root))

    sections = ""
    for idx, section in enumerate(g["sections"]):
        h2, paragraphs = section[0], section[1]
        bullets = section[2] if len(section) > 2 and isinstance(section[2], list) else []
        opts = (section[3] if len(section) > 3 and isinstance(section[3], dict) else
                (section[2] if len(section) > 2 and isinstance(section[2], dict) else {}))
        anchor = f' id="{esc(opts["id"])}"' if opts.get("id") else ""
        body = "".join(f"<p>{rich(p, root)}</p>" for p in paragraphs)
        if bullets:
            body += '<ul class="prose-list">' + "".join(f"<li>{rich(b, root)}</li>" for b in bullets) + "</ul>"
        sections += f"<h2{anchor}>{esc(h2)}</h2>{body}"
        sections += "".join(tables_by_after.get(idx, []))

    extra_head = ""
    faq = g.get("faq") or []
    if faq:
        faq_html = "".join(
            f'<details class="faq"><summary>{esc(f["q"])}</summary><div class="faq-a">{esc(f["a"])}</div></details>'
            for f in faq
        )
        sections += f'<h2 class="hub-faq-heading">자주 묻는 질문</h2><div class="faq-list">{faq_html}</div>'
        faq_ld = {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": f["q"],
                 "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
                for f in faq
            ],
        }
        crumb_ld = {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "콜체크", "item": base + "/"},
                {"@type": "ListItem", "position": 2, "name": "가이드", "item": base + "/guide/"},
                {"@type": "ListItem", "position": 3, "name": g["title"], "item": f"{base}/guide/{g['slug']}/"},
            ],
        }
        extra_head = (
            f'<script type="application/ld+json">{json.dumps(faq_ld, ensure_ascii=False)}</script>\n'
            f'<script type="application/ld+json">{json.dumps(crumb_ld, ensure_ascii=False)}</script>'
        )

    by_slug = {n["slug"]: n for n in data["numbers"]}
    related_items = g.get("related")
    if related_items is None and g.get("tables"):
        seen: set[str] = set()
        related_items = []
        for t in g["tables"]:
            for r in t.get("rows", []):
                slug = r.get("slug")
                if slug and slug not in seen and slug in by_slug:
                    seen.add(slug)
                    n = by_slug[slug]
                    related_items.append({
                        "slug": slug,
                        "label": f"{n['name']} {n['number']}",
                        "note": n["category_name"],
                    })
    related = ""
    if related_items:
        cards = "".join(
            f'<a class="mini-link" href="{root}/number/{r["slug"]}/index.html"><span>{esc(r["label"])}</span><strong>{esc(r["note"])}</strong></a>'
            for r in related_items
        )
        related = f"""<section class="section section-alt">
  <div class="wrap">
    <div class="section-head">
      <div><p class="kicker">관련 번호</p><h2>이 글에서 다룬 번호</h2></div>
      <p class="section-desc">번호와 운영시간, 전화가 오는 이유는 각 상세 페이지에서 확인하세요.</p>
    </div>
    <div class="mini-grid">{cards}</div>
  </div>
</section>"""
    others = "".join(
        f'<a class="mini-link" href="../{o["slug"]}/index.html"><span>{esc(o["title"])}</span><strong>{esc(o["kicker"])}</strong></a>'
        for o in GUIDES if o["slug"] != g["slug"]
    )
    body = f"""<main>
<section class="page-head">
  <div class="wrap narrow">
    <nav class="crumb" aria-label="위치"><a href="../../index.html">콜체크</a><span>/</span><a href="../index.html">가이드</a><span>/</span><span>{esc(g['kicker'])}</span></nav>
    <p class="kicker">{esc(g['kicker'])}</p>
    <h1>{esc(g['title'])}</h1>
    <p class="page-sub">{esc(g['description'])}</p>
  </div>
</section>
<section class="section">
  <div class="wrap narrow prose">
    {sections}
    <p class="hours-note">이 글은 {fmt_date(g['updated'])}에 공식 안내와 실사용 절차를 바탕으로 작성·갱신했습니다. 번호와 운영시간은 바뀔 수 있으므로, 실제로 전화하기 전에 <a href="../../index.html#numbers">번호 찾기</a>에서 해당 기관의 공식 출처를 확인하세요.</p>
  </div>
</section>
{related}
<section class="section section-alt">
  <div class="wrap">
    <div class="section-head">
      <div><p class="kicker">다른 가이드</p><h2>이어서 읽기</h2></div>
    </div>
    <div class="mini-grid">{others}</div>
  </div>
</section>
</main>"""
    title = f"{g['title']} | 콜체크"
    return page(title, g["description"], "../..", body, data, f"{base}/guide/{g['slug']}/", extra_head, "page-doc")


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
                "", body, data, data["site"]["base_url"] + "/404.html", "", "page-404",
                robots="noindex,follow")


def build_sitemap(data: dict) -> str:
    base = data["site"]["base_url"]
    urls = ["/", "/directory.html", "/about.html", "/contact.html", "/terms.html", "/privacy.html", "/guide/"]
    priorities = {"/": "1.0", "/directory.html": "0.8", "/about.html": "0.4", "/contact.html": "0.4",
                  "/terms.html": "0.2", "/privacy.html": "0.2", "/guide/": "0.7"}
    urls = [(u, priorities[u]) for u in urls]
    for g in GUIDES:
        urls.append((f"/guide/{g['slug']}/", "0.6", g["updated"]))
    for c in data["categories"]:
        urls.append((f"/category/{c['slug']}/", "0.7"))
    for p in PREFIX_HUBS:
        urls.append((f"/prefix/{p['code']}/", "0.7"))
    for n in data["numbers"]:
        urls.append((f"/{path_for(n['slug'])}", "0.9", n.get("verified_on") or VERIFIED_ON))
    items = ""
    for entry in urls:
        loc, priority = entry[0], entry[1]
        lastmod = entry[2] if len(entry) > 2 else SITE_UPDATED_ON
        items += (f"  <url><loc>{base}{loc}</loc><lastmod>{lastmod}</lastmod>"
                  f"<changefreq>monthly</changefreq><priority>{priority}</priority></url>\n")
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{items}</urlset>\n'


def build_robots(data: dict) -> str:
    base = data["site"]["base_url"]
    return ("User-agent: *\nAllow: /\n\n"
            "User-agent: Daumoa\nAllow: /\n\n"
            "User-agent: Yeti\nAllow: /\n\n"
            f"Sitemap: {base}/sitemap.xml\n"
            "#DaumWebMasterTool:41701a0e5026f8240a3eeee1058d22a55c494856f2c9c47869fd54045c38d65b:dh67FadfobRs5bb1vxGG+A==\n")


def build_rss(data: dict) -> str:
    """최신 갱신 번호·가이드를 담은 가벼운 RSS 2.0 피드.

    다음(Daum)·네이버 크롤러가 사이트의 최신 변경을 다시 발견할 수 있도록
    새로 확인한 번호(verified_on)와 갱신한 가이드를 최신순으로 싣는다.
    """
    from datetime import datetime, timedelta, timezone

    kst = timezone(timedelta(hours=9))

    def rfc(iso: str) -> str:
        d = datetime.strptime(iso, "%Y-%m-%d").replace(tzinfo=kst)
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        return f"{days[d.weekday()]}, {d.day:02d} {months[d.month - 1]} {d.year} 09:00:00 +0900"

    base = data["site"]["base_url"]
    entries = []
    for n in data["numbers"]:
        d = n.get("verified_on") or VERIFIED_ON
        entries.append((d, 0, f"{base}/{path_for(n['slug'])}",
                        f"{n['number']} {n['name']} 고객센터 전화번호·상담원 연결·운영시간",
                        f"{n['name']} {n['number']} 공식 번호의 운영시간과 상담원 연결 방법, 전화가 오는 이유를 정리했습니다."))
    for g in GUIDES:
        entries.append((g.get("updated") or SITE_UPDATED_ON, 1, f"{base}/guide/{g['slug']}/",
                        g["title"], g["description"]))
    entries.sort(key=lambda e: e[0], reverse=True)
    items = ""
    for d, kind, link, title, desc in entries[:40]:
        items += ("    <item>\n"
                  f"      <title>{esc(title)}</title>\n"
                  f"      <link>{esc(link)}</link>\n"
                  f"      <guid isPermaLink=\"true\">{esc(link)}</guid>\n"
                  f"      <pubDate>{rfc(d)}</pubDate>\n"
                  f"      <description>{esc(desc)}</description>\n"
                  "    </item>\n")
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
            "<rss version=\"2.0\">\n  <channel>\n"
            "    <title>콜체크 최신 업데이트</title>\n"
            f"    <link>{base}/</link>\n"
            "    <description>부재중 전화 번호·공식 고객센터 번호와 가이드의 최신 갱신 소식</description>\n"
            "    <language>ko</language>\n"
            f"    <lastBuildDate>{rfc(SITE_UPDATED_ON)}</lastBuildDate>\n"
            f"{items}  </channel>\n</rss>\n")


FAVICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect width="64" height="64" rx="14" fill="#0E2C4A"/>
<path d="M16 14h26a7 7 0 0 1 7 7v13a7 7 0 0 1-7 7H29l-9 7v-7h-4a7 7 0 0 1-7-7V21a7 7 0 0 1 7-7Z" fill="#1259C3"/>
<path d="m25 28 6 6 11-12" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""


INDEX_LINK_RE = re.compile(r'(href|action)="([^"]*?)/index\.html(#[^"]*)?"')
BARE_INDEX_RE = re.compile(r'(href|action)="index\.html(#[^"]*)?"')


def clean_internal_urls(text: str) -> str:
    """내부 링크의 /index.html을 디렉터리 주소(/…/)로 통일한다.

    12-24 감사에서 내부 링크 4,000여 곳이 …/index.html 형식이라는 지적을 반영했다.
    canonical·sitemap과 같은 주소(−/number/slug/)로 맞춰 중복 신호를 없앤다.
    """
    def repl(m: re.Match) -> str:
        return f'{m.group(1)}="{m.group(2)}/{m.group(3) or ""}"'

    def bare(m: re.Match) -> str:
        return f'{m.group(1)}="./{m.group(2) or ""}"'

    text = INDEX_LINK_RE.sub(repl, text)
    return BARE_INDEX_RE.sub(bare, text)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".html":
        text = clean_internal_urls(text)
    path.write_text(text, encoding="utf-8")


def main() -> None:
    data = load()
    cat_map = {c["slug"]: c for c in data["categories"]}

    write(ROOT / "index.html", build_index(data))
    write(ROOT / "directory.html", build_directory(data))
    for c in data["categories"]:
        write(ROOT / "category" / c["slug"] / "index.html", build_category(data, c))
    for p in PREFIX_HUBS:
        write(ROOT / "prefix" / p["code"] / "index.html", build_prefix(data, p))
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
    write(ROOT / "contact.html", build_contact(data))
    write(ROOT / "terms.html", build_terms(data))
    write(ROOT / "privacy.html", build_privacy(data))
    write(ROOT / "guide" / "index.html", build_guide_index(data))
    for g in GUIDES:
        write(ROOT / "guide" / g["slug"] / "index.html", build_guide(data, g))
    write(ROOT / "404.html", build_404(data))
    write(ROOT / "sitemap.xml", build_sitemap(data))
    write(ROOT / "robots.txt", build_robots(data))
    write(ROOT / "rss.xml", build_rss(data))
    write(ROOT / "assets" / "favicon.svg", FAVICON)
    write(ROOT / ".nojekyll", "")

    print(f"built {len(data['numbers'])} numbers / {len(data['categories'])} categories")


if __name__ == "__main__":
    main()
