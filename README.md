# 콜체크 (CallCheck)

부재중 전화 번호를 검색했을 때 **공식 대표번호·운영시간·전화가 오는 이유**를 3초 안에 보여주는 정적 사이트입니다.
예정 주소: `https://callcheck.github.io`

## 구조

```
index.html                 메인(검색·카테고리·확인 순서)
category/{slug}/index.html  카테고리별 목록 9개
number/{slug}/index.html    번호 상세 203개 (정식 URL)
prefix/{code}/index.html    번호대별 허브 8개 (1588·1577·1544·1599·1644·1899·080·070)
n/{slug}/index.html         구 경로 호환 리다이렉트(noindex)
about.html / contact.html / terms.html / privacy.html / 404.html
guide/index.html            정보 가이드 목록
guide/{slug}/index.html     번호·ARS·사칭 구별 가이드
sitemap.xml / rss.xml / robots.txt / .nojekyll
data/numbers.json           모든 번호 콘텐츠의 단일 원본
guides.py / guides_extra.py / guides_hub.py   정보 가이드·총정리 리포트 원고
build.py                    정적 HTML 생성기
assets/style.css            디자인 시스템(Pretendard CDN + Plus Jakarta Sans)
assets/app.js               검색·필터·번호 복사
assets/og-callcheck.png     공유 카드(1200×630) 대표 이미지 + assets/og-cat-{slug}.png 카테고리별 9장
tools/make_og.py            공유 카드 이미지 생성기(PIL·Pretendard, 저장소 밖에서는 실행 안 함)
```

## 빌드

```bash
python3 build.py
python3 -m http.server 8765     # 확인용
```

`build.py`는 외부 라이브러리 없이 표준 라이브러리만 사용합니다. `numbers.json`을 고치고 다시 실행하면
메인·카테고리·상세·사이트맵·리다이렉트 페이지가 모두 다시 만들어집니다.

## 번호 추가하기

`data/numbers.json`의 `numbers` 배열에 항목을 하나 추가하고 `python3 build.py`를 실행합니다.

필수 필드:

- `slug` — URL에 쓰는 영문 소문자·숫자·하이픈 (예: `simmons-1899-8182`)
- `category` — `appliance` · `telecom` · `finance` · `delivery` · `shopping` · `public` · `insurance` · `travel` · `medical`
- `name`, `number`(표기용), `tel`(tel: 링크용 숫자만), `digits`는 빌드 시 자동 계산
- `badge`, `tagline`, `summary`
- `hours` — `weekday` / `saturday` / `sunday` / `note`
- `reasons` 3개, `callback`, `steps`, `online`, `cautions`, `faq`, `official_url`, `keywords`
- `verified_on`(선택) — 다른 날 추가한 번호의 확인일(예: `2026-12-21`). 없으면 `VERIFIED_ON`을 씁니다.

`ars`는 **공식 안내에서 확인된 단축번호만** 넣습니다. 확인하지 못했으면 비우고 `ars_note`에 그 사실을 적습니다.
운영시간도 마찬가지로, 확인되지 않으면 `"공식 페이지 미기재"`로 표기합니다.

## 정보 확인 기준

- 모든 번호·운영시간은 각 브랜드·기관의 공식 홈페이지, 고객센터 안내 화면, 공식 공지에서 확인했습니다.
- 최종 확인일: 2026-12-13 초기 일괄 확인(`build.py`의 `VERIFIED_ON`), 2026-12-21 추가 8곳·2026-12-23 운영시간 검증 7곳·2026-12-26 알뜰폰 6곳, 금융·택배·쇼핑·가전·공공 10곳, 지방은행·지역 민원 콜센터(120)·도시가스·영사안전콜센터 20곳, 2026-12-31 지역번호 중심 21곳(시도 콜센터 6·전북도청·대학병원 5·도시철도 3·수협은행·새마을금고·코레일·도로공사·서울교통공사·대성에너지), 2027-01-02 뮤즈 2차 검증 16곳(후원·모금 단체 7: 유니세프한국위원회·초록우산·굿네이버스·월드비전·세이브더칠드런·대한적십자사·사랑의열매 / 공단·협회 5: 대한상공회의소·한국공인중개사협회·소상공인시장진흥공단·한국산업인력공단(Q-Net)·한국환경공단 / 공제회·주택금융 3: 군인공제회·과학기술인공제회·한국주택금융공사 / 관광안내: 한국관광공사 1330), 2027-01-03 검색량 상위 16곳 추가(카카오페이·다올저축은행·한국투자저축은행·하나캐피탈·AXA손해보험·하나손해보험·흥국화재·한화손해보험·쿠팡이츠·스타벅스 코리아·아고다·정신건강 위기상담전화·국세청 국세고지 ARS·LH 콜센터·서민금융콜센터 1397·E-순환거버넌스)과 기존 4곳 보강(현대카드 카드신청 1577-0100·NH농협카드 대표전화 1588-1600·SK텔레콤 유선 고객센터 1600-2000·SK브로드밴드 Btv 고객센터)은 항목별 `verified_on`으로 따로 표기합니다. 사이트 전체 최종 갱신일은 `SITE_UPDATED_ON`(2027-01-03)입니다.
- 테무(Temu)는 전화 상담 번호를 운영하지 않아 번호 상세 대신 가이드 `guide/temu-customer-service/`(앱·웹 채팅 문의, 국내대리인 1811-3073)로 안내합니다.
- 확인하지 못한 값은 추측하지 않고 "공식 페이지 미기재"로 남겼습니다.
  - 대신택배·중앙선거관리위원회 1390: 공식 홈페이지에 전화 상담 운영시간 표기가 없음(대신택배는 취급점 운영시간만 공식 FAQ에 있음)
  - LG헬로비전·딜라이브: 평일 시간만 공식 표기, 주말·공휴일 표기 없음
  - 테슬라: 긴급출동은 공식 매뉴얼에 연중무휴 24시간, 일반 상담 시간은 공식 페이지 표기 없음
  - 로젠택배·보쉬 가전: 토·일 전화 상담 여부 표기 없음
  - 넷플릭스: 과거 080-001-9587 안내가 널리 퍼져 있으나 현재 공식 표기는 00-308-321-0161(수신자 부담)
  - 아고다: 공식 도움말 센터는 앱·웹 메시지 상담(연중무휴 24시간)을 먼저 안내하며 전화 상담 운영시간 표기 없음(번호는 도움말 국가별 목록·제휴사 안내 기준)

## SEO

- 제목·설명·본문·JSON-LD에 하이픈 번호(`1899-8182`)와 숫자만(`18998182`)을 함께 표기
- 상세 페이지마다 `FAQPage` · `BreadcrumbList` · `ContactPoint` 구조화 데이터
- 정식 주소는 `/number/{slug}/`, `/n/`은 `noindex` 리다이렉트
- `sitemap.xml`(245개 URL) · `rss.xml`(최신 갱신 번호·가이드 40건) · `robots.txt`(Daumoa·Yeti·전체 크롤러 허용 + Sitemap + 다음 웹마스터 인증) · `404.html`
- 상세 페이지 하단 `관련 번호` — `build.py`의 `RELATED_TOPICS` 묶음 기준으로 같은 분야 번호 4~6개를 내부 링크로 연결(통신 3사·인터넷TV / 알뜰폰(MVNO) 토픽 분리)
- 통신 카테고리 상세 페이지 하단 `통신 3사 · 알뜰폰 고객센터 바로가기` — `TELECOM_SHORTCUT_GROUPS` 기준으로 통신 3사·알뜰폰·인터넷TV 상세 페이지 15개를 전부 연결
- 나머지 8개 카테고리 상세 페이지 하단에도 같은 `.shortcut-*` 패턴의 `고객센터 바로가기` 묶음(`CATEGORY_SHORTCUTS`)을 적용해 카테고리 안의 모든 상세 페이지를 서로 연결
- `관련 번호` 카드 아래 `함께 보는 번호` 칩(`TOPIC_CROSS`·`related_cluster`) — 은행→카드·금융민원, OTT→배달·쇼핑, 택배→국제특송처럼 다른 분야로 건너가는 횡단 내부 링크 8개
- 상세 페이지 `extra_blocks` — 사칭 체크리스트·상담 전 준비 사항 문맥 블록(2027-01-01 뮤즈 1차 검증 162곳 반영, 2027-01-03 기준 202/203곳 보유·003 시몬스 제외)
- 내부 링크는 디렉터리 주소(`/number/{slug}/`)로 통일(`clean_internal_urls`, `index.html` 링크 0건)
- 모든 페이지에 `og:image`(대표 또는 카테고리별 1200×630 PNG) · `twitter:card` · `og:locale`
- 총정리 리포트 `guide/regional-area-codes/` — 지역번호 읽기, 시도 콜센터·대학병원·도시철도 비교표
- 번호대별 허브 `/prefix/{code}/` 8개(1588·1577·1544·1599·1644·1899·080·070) — 상세 페이지 '한눈에 보기'의 `번호대` 링크, 홈 `번호대별 찾기` 섹션, `guide/number-prefixes`에서 연결
- 다음(Daum) 검색 의도에 맞춘 `<title>`(`{번호} {이름} 고객센터 전화번호·상담원 연결·운영시간`, 60자 이내)과 `<meta description>`(140~160자, `무슨 전화`·`운영시간`·`상담원 연결`·`무료번호 여부`·하이픈 없는 번호 포함), FAQ 첫 질문 `무슨 전화인가요?`
- 상세 페이지 3초 결론 아래 `최신 사칭·스미싱 주의` 콜아웃(`SCAM_ALERTS`, 2026년 12월 카테고리별 동향 + 118·112·1332 링크 + 070·1588 리포트 `#dec-2026-scams`)

## 배포

저장소 `callcheck/callcheck.github.io`의 `main` 브랜치 루트를 그대로 올리면 `https://callcheck.github.io`에 게시됩니다(별도 빌드 단계 없음). 배포에는 해당 저장소 한정 Contents Read/Write 단기 토큰을 사용하고, 푸시 직후 토큰을 폐기합니다.
