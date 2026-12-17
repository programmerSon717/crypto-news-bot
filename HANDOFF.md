# market-intel-agent Runbook

운영 절차, 시스템 구조, 장애 대응 기록. 발행 규칙 상세는 `RULES.md` 참고.

- 상태판: https://programmerson717.github.io/market-intel-agent/
- 봇 계정: `@CryptoNewsKing_bot` (2026-08-27 교체) / 그룹: CryptoNews (탭 16개)
- 영문판 리포: `programmerSon717/crypto-news-bot-en` (별도 관리)
- 시크릿/계정 정보: `HANDOFF.local.md` (gitignore)

## 0. 기본 운영 원칙
- `RULES.md`의 발행 규칙, 텔레그램 포맷, 탭 구조는 운영 확정 상태.
- 푸시는 모아서 한 번에 진행. 푸시마다 Actions가 새로 뜨면서 기존 실행을 취소시켜 폴링이 밀림 (30분에 7번 푸시했다가 밀린 적 있음).
- 문서만 수정하는 커밋은 메시지에 `[skip ci]` 포함.
- 코드 변경을 즉시 반영하려면 실행 중인 Actions 잡을 수동 취소해야 함 (배포 / 백업 / 버전 되돌리기 참고).

### 영문판(`crypto-news-bot-en`) 동기화
한국어판 안정성 확보를 위해 리포 단위로 분리함 (2026-08-30). 아래 4개를 제외하면 `main.py`, `country.py`, `summarizer.py`, `store.py`, `collectors/` 코드가 동일하므로 로직 수정 시 양쪽 동기화 필요.
- `prompts_ko.py` <-> `prompts.py`
- `i18n` / `topics` (탭 이름 및 고정 문구)
- 분류 키 (`이슈`, `거래소이슈` <-> `Main Issue`, `Exchange Issue`)
- 시각 표기 (KST <-> ET 12시간제)

참고:
- 단일 리포 `LOCALE` 분기 방식도 테스트했으나 한국어판과 파일이 겹칠 여지를 없애기 위해 리포를 나눔.
- 로직 커밋이 하루 4건 내외라 한쪽만 고치면 금방 갈라짐.
- `summarizer.MODEL_RPM`(계열별 분당 한도: Flash Lite 15 / Flash 5)은 영문판에만 적용됨. 한국어판은 전 모델 12 RPM 공통이며 429 시 폴백 모델로 넘어가서 미적용 상태.

### 커밋 이력 분리 (CI 노이즈 방지)
폴링 커밋(일 70여 건)이 작업 이력을 덮지 않도록 작성자를 분리함.
- 총괄 브리핑 회차 (일 6건 내외): `programmerSon717 <73008892+programmerSon717@users.noreply.github.com>` / `"digest: 09-03 20시 브리핑 [skip ci]"`
- 일반 폴링: `github-actions[bot]` / `"chore: 발행 이력 갱신 [skip ci]"`
- 판정은 `digest_log`의 overview 행 수 전후 비교(`tools/overview_count.py`)로 처리 (로그 grep은 문구 변경 시 깨짐).
- 퍼블릭 리포이므로 개인 메일 대신 GitHub noreply 주소 사용.

## 1. 동작 구조 및 주요 모듈
RSS 42곳 + 거래소 공지(바이낸스, 빗썸) + 국가별 규제 17쿼리 + 리서치 수집 -> 종합지 비크립토 사전 필터(`prefilter.py`) -> 해시/URL 중복 제거 -> Gemini 요약 및 의미 중복 판정 -> 중요도 3 이상 필터 -> 코드 중복 검사(`eventdup.py`) -> 텔레그램 탭 라우팅 발행.

- `main.py`: 진입점, 모드 분기, 수집/요약/발행 루프
- `config.py`: `.env` 로드, RSS/규제/긴급 소스 목록
- `store.py`: SQLite (`seen`, `published`, `seen_urls`, `digest_log`)
- `prompts_ko.py`: 채널 스타일, 분류 기준, 중복 판정 프롬프트
- `summarizer.py`: Gemini 호출, 모델별 스로틀/쿨다운/폴백, 심층 요약
- `publisher.py`: 메시지 렌더링, 탭 라우팅, 해시태그, 출처 표기
- `urgent.py`: 지표/FOMC/잭슨홀 5분 주기 긴급 레인
- `prefilter.py` / `country.py` / `lang.py`: 종합지 사전 필터, 국가 오분류 보정, 한자/가나 잔존 제거
- `admin/snapshot.py`, `admin/build_docs.py`: 상태판 JSON 및 운영 문서 생성

### 파이프라인 세부
```text
[수집]      RSS 42곳 + 거래소(바이낸스, 업비트, 빗썸) + 국가별 규제 17쿼리
            + 블록미디어 리서치 + 텔레그램 채널(로컬 전용)
[사전 필터] 종합지의 크립토 무관 기사를 모델 호출 전에 제거 (prefilter.py)
[중복 제거] 1) 소스+고유값 해시  2) URL 정규화(seen_urls). 소스가 달라도 같은 기사면 하나
[우선순위]  규제/정책 -> 일반 -> 리서치, 단계 안에서는 최신순
[요약/분류] Gemini -> JSON. 최근 12시간 발행 목록을 같이 보내
            내용 중복까지 한 번에 판정(추가 호출 0)
[필터]      relevant=false / importance < 3 / duplicate=true -> 스킵
            예외: 거래소이슈 탭, force_category 항목은 중요도 문턱 면제
[중복 2차]  eventdup: 같은 회차 내 동일 사건을 코드로 한 번 더 거름
[발행]      텔레그램 sendMessage. category -> message_thread_id 로 탭 라우팅
            미국 거시, FOMC, 잭슨홀은 이슈 탭에도 미러
```

### 발행 포맷
```text
📕 헤드라인

☑️ 한두 문장 상황 요약

📁 주요내용
┃ • 핵심 bullet
┃ • 핵심 bullet

🐧 펭귄 캐릭터의 코멘트 2~4문장

🔁 업데이트          <- 이미 나간 글과 겹치지만 새 내용이 있을 때만
무엇이 겹치고 무엇이 새로운지 한 문장

🕒 2026-08-29 12:06 KST 게시

기사 원문 - 매체명

#탭이름 #주제 #주제
```

### 탭(카테고리) 구조
라우팅은 키 기준. 표시 이름은 바꿀 수 있지만 키를 바꾸면 `prompts_ko.py`, `country.py`, `main.normalize_category`가 전부 어긋남.

| 키 | 표시 이름 | thread_id |
|---|---|---|
| 국내정책 | 🇰🇷한국정책 | 3 |
| 해외정책 | 🌎해외정책 | 4 |
| 이슈 | 🚨주요이슈 | 5 |
| US Policy | 🇺🇸미국정책 | 59 |
| Japan Policy | 🇯🇵일본정책 | 60 |
| Hong Kong Policy | 🇭🇰홍콩정책 | 61 |
| Singapore Policy | 🇸🇬싱가폴정책 | 62 |
| UAE Policy | 🇦🇪UAE정책 | 63 |
| Vietnam Policy | 🇻🇳베트남정책 | 64 |
| Korea Rates | 🇰🇷한국매크로 | 188 |
| US Rates | 🇺🇸미국매크로 | 189 |
| Korea Equities | 🇰🇷한국증시 | 190 |
| US Equities | 🇺🇸미국증시 | 191 |
| Global Macro | 🌐글로벌매크로 | 614 |
| China | 🇨🇳중국정책 | 615 |
| 거래소이슈 | 🏦거래소이슈 | 1282 |

- 기존 탭 이름 변경은 `topics.py` 수정만으로 안 되며 텔레그램 `editForumTopic`(`message_thread_id`, `name`) 별도 호출 필요.
- `setup_topics.py` 재실행 시 없는 키만 생성하고 기존 탭은 유지.
- `거래소이슈` 범위: 상장, 거래지원 종료, 유의종목, 입출금 중단, 마켓 추가, 수수료 정책, 시스템 장애, 해킹, 거래소 대상 제재. 입출금 중단 공지가 중요도 2~3점대라 중요도 문턱 면제 (단, 규제당국이 주체면 해당 국가 정책 탭으로 라우팅).
- `Global Macro`에는 미국/한국 거시 제외 (`US Rates`, `Korea Rates` 사용). 다이제스트가 탭 단위로 요약하므로 라우팅이 틀리면 요약도 틀어짐.

### 필터 / 중복 / 보정 메모
세부 기준과 수치는 `RULES.md` 참고. 아래는 도입 배경 메모.
- **종합지 사전 필터 (`prefilter.py`)**: `GENERAL_SOURCES`(Gulf News, ZDNet Korea, Vietnam News 등)는 모델 호출 전 제목+본문 600자에서 크립토 키워드(한/영/중/일/베트남어)가 없으면 스킵 (긴급 레인 제외). 측정 결과 대기 146건 중 40건(27%) 제거, 동일 18건 요약 기준 발행 0건 -> 4건 개선. 미등록 소스는 전문지 취급.
- **중복 제거**: 1차 URL 정규화(`store.normalize_url`, `seen_urls`) -> 2차 요약 호출 시 최근 12시간 발행분 최대 120건(`DEDUP_RECENT`, `store.recent_for_dedup`) 주입 -> 3차 `eventdup` 코드 판정. 새 정보가 하나라도 있으면 발행하고 `🔁 업데이트` 블록 추가.
- **한자/가나 및 인명 가드**: 중/일 번역 시 원문 한자(`鹰派`, `美联储`, `타카派`) 잔존 및 인명 임의 치환(케빈 워시 -> 파월) 방지용 지시를 `prompts_ko.py`에 유지.
- **트위터 캡처 인사이트**: `@enjoymyhobby` 채널 이미지를 비전으로 읽어 배경(📌)/영향(📈)/지켜볼 포인트(🔍) 생성하는 코드 구현 완료. Telethon 세션이 개인 계정 권한이라 클라우드 불가, 로컬 미인증 대기 상태.

## 2. 현재 상태
GitHub Actions 러너에서 무인 실행. 5시간 30분 루프가 자체 체인으로 이어지며 전체 스윕 20분 / 긴급 레인 5분 주기로 동작.

| 구성 요소 | 상태 | 비고 |
|---|---|---|
| 텔레그램 봇 + 그룹 | 가동 | `@CryptoNewsKing_bot`, CryptoNews 그룹, 탭 16개 |
| 요약 엔진 | 가동 | Gemini 무료 티어, 모델 7개 폴백 |
| 수집 소스 | 가동 | RSS 42 + 거래소 3 + 규제 17쿼리 + 리서치 |
| 국가별 규제 수집 | 부분 | 수집은 되나 12시간 창에서 대부분 탈락 |
| 나라 오분류 차단 | 가동 | `country.enforce()` |
| 긴급 레인 | 가동 | 지표/FOMC/잭슨홀, 5분 주기 |
| 거래소이슈 탭 | 가동 | 2026-08-29 신설 |
| 공개 상태판 | 가동 | GitHub Pages, 폴링마다 갱신 |
| 버전 되돌리기 | 가동 | 2026-08-30 신설 |
| 자체 체인 | 가동 | `WORKFLOW_PAT` |
| 트위터 캡처 인사이트 | 대기 | 코드 완성, Telethon 로컬 로그인 필요 |
| 업비트 공지 | 불가 | 클라우드 403, 빗썸으로 대체 |

### 상태판 기여 그래프 패널
- 아이소메트릭 블록으로 커밋 기여를 표시하고 상단에 다음 커밋까지 카운트다운 출력.
- 브라우저가 외부 API에서 직접 데이터를 받아오므로 봇 코드와 무관하며, 외부 API 장애 시에도 발행에 영향 없음.

## 3. 파일 구조
```text
market-intel-agent/
├── main.py                     # 진입점. 모드 분기 + 우선순위 + 중복 + 발행 루프
├── config.py                   # .env 로딩, RSS/규제/긴급 소스 목록
├── models.py                   # NewsItem (force_category, mirror_to, deep 포함)
├── store.py                    # SQLite. seen / published / seen_urls / digest_log
├── prompts.py                  # 진입점 (re-export)
├── prompts_ko.py               # 채널 스타일, 분류 기준, 중복 판정 (핵심)
├── summarizer.py               # Gemini 호출. 모델별 스로틀, 쿨다운, 순환, 심층 요약
├── publisher.py                # 발행 + 탭 라우팅 + 렌더링 + 해시태그 + 출처 매체명
├── prefilter.py                # 종합지 잡기사를 요약 전에 제거
├── eventdup.py                 # 같은 사건 중복 발행 방지 (코드 판정)
├── urgent.py                   # 긴급 레인(지표, FOMC, 잭슨홀) 5분 주기
├── topics.py                   # 탭 생성/캐시/조회
├── country.py                  # 나라 오분류 강제 보정
├── lang.py                     # 가나/한자 남은 출력을 발행 전에 한국어로 강제
├── glossary.py                 # 고유명사 표기 통일
├── digest.py                   # 시간별 다이제스트 + 총괄 브리핑
├── purge.py / resort.py / reroute.py   # 정리, 재정렬, 재분류 도구
├── collectors/
│   ├── rss.py                  # RSS(재시도 3회, 예외 타입 로깅)
│   ├── binance.py              # 바이낸스 공지
│   ├── upbit.py                # 업비트 공지 (클라우드 403)
│   ├── bithumb.py              # 빗썸 공지. 업비트 대체
│   ├── regulation.py           # 국가별 규제 17쿼리(구글뉴스)
│   ├── coin68.py               # 베트남 정책
│   ├── blockmedia_research.py  # 리서치 카테고리, 이슈 탭 강제
│   ├── tradingeconomics.py     # 지표 발표 기사(스트림 API)
│   ├── te_calendar.py          # 지표 실제/예상/직전 값(캘린더)
│   ├── fed_speech.py           # 연준 연설 본문(speeches.xml + 페이지 본문)
│   ├── telegram_channels.py    # Telethon (로컬 전용)
│   └── tg_web.py               # 공개 채널 웹 미리보기
├── admin/
│   ├── snapshot.py             # 상태 JSON 수집 + 히스토리 축적
│   └── build_docs.py           # HANDOFF/RULES를 역할별로 나눠 JSON 생성
├── docs/                       # GitHub Pages 공개 상태판
│   ├── index.html              # 상태판
│   ├── handoff.html            # 운영 문서(역할별 목차 + 검색)
│   ├── status.json             # 최신 스냅샷
│   └── history.jsonl           # 시점별 기록(최근 3000줄)
├── .github/workflows/
│   ├── bot.yml                 # 24시간 클라우드 실행
│   └── rollback.yml            # 버전 되돌리기
├── .env                        # 실제 키. 커밋 금지
├── HANDOFF.local.md            # 연결 정보. 커밋 금지
├── RULES.md                    # 운영 규칙
├── topics.json                 # 탭 thread_id 캐시
└── botstate.sqlite3            # 발행 이력
```

## 4. 로컬 실행 및 진단
```bash
cd <repo-root>

venv/bin/python main.py --once                 # 전체 스윕 1회
venv/bin/python main.py --once --dry-run       # 발행 없이 진단 (로컬 진단은 이걸로)
venv/bin/python main.py --urgent               # 긴급 레인 1회
venv/bin/python main.py --digest               # 시간별 다이제스트
venv/bin/python main.py --purge --dry-run      # 비크립토 정리
venv/bin/python main.py --reroute --dry-run    # 재분류
venv/bin/python admin/snapshot.py --write      # 상태판 갱신
venv/bin/python admin/build_docs.py            # 운영 문서 JSON 재생성
```

- 반드시 `venv/bin/python` 사용 (시스템 python에는 의존성 없음).
- 클라우드 루프가 돌고 있을 때 로컬 발행 모드 실행 금지 (DB 분기로 중복 발행됨).
- 로컬 드라이런은 업비트(클라우드 403)까지 수집되므로 클라우드보다 대기 물량이 많게 나옴.

### "발행이 멈춘 것 같다" 진단 순서
대부분 정상 공백이나 한도 소진임. 코드 보기 전에 아래 순서로 확인.
```bash
# 1) 폴링 주기 확인 (20분 간격이면 정상)
git fetch -q origin && git log origin/main --format='%ci|%s' -10 | grep '발행 이력'

# 2) 마지막 발행 시각 확인 (클라우드 DB 기준)
git show origin/main:botstate.sqlite3 > /tmp/s.db

# 3) 모델 한도 잔여 여부 확인 (7개 모델 직접 호출)

# 4) 실제 처리 대상 기사 확인 (--dry-run 필수)
venv/bin/python main.py --once --dry-run
```

- 상태판 파일(`docs/`)이 폴링마다 갱신되므로 발행 0건이어도 커밋은 계속 올라감.
- 새벽(KST 02~08시)은 미국 장 마감 후 아시아 개장 전이라 발행 0건이 정상.
- 폴링 주기가 20분이므로 40분 미만 공백은 정상, 그 이상일 때 한도 소진 의심.
- Actions 목록의 `cancelled`는 루프 도중 들어온 예약이 concurrency로 밀린 정상 상태. 진행 중 잡의 로그는 종료 후 조회 가능(`BlobNotFound`).

## 5. 클라우드 운영 (GitHub Actions)
```text
job 시작 -> [전체 스윕 -> 이력 커밋 -> (긴급 레인 5분마다 x4)] x 14회 -> 5시간 30분 뒤 종료
                                                                  |
                                            스스로 다음 실행을 띄운다(workflow_dispatch)
```

- GitHub 무료 티어 cron은 신뢰 불가(hourly 설정 시 일 1~32회 편차, 10시간 누락 사례 있음). `push`와 `workflow_dispatch`는 즉시 실행되므로 자체 체인으로 구성.
- 루프 종료 시 `WORKFLOW_PAT`으로 자기 워크플로 dispatch (기본 `GITHUB_TOKEN`은 재귀 차단).
- `WORKFLOW_PAT`: fine-grained PAT, 단일 리포, Actions Read/Write, 만료 없음.
- cron(30분)과 `push`는 체인 단절 시 복구용 보조 트리거.
- 루프 시작 전 DB 정리 단계에서 60일 초과 `seen`/`seen_urls`(거래소 공지 제외) 삭제 후 VACUUM 실행 (`botstate.sqlite3`가 GitHub 100MB 제한 초과로 푸시 거부된 적 있음, 정리 후 약 70MB).

설정 기본값 (리포 Variables로 덮어쓰기 가능):

| 변수 | 기본값 | 의미 |
|---|---|---|
| `POLL_INTERVAL_SEC` | 1200 (20분) | 전체 스윕 간격 |
| `URGENT_INTERVAL_SEC` | 300 (5분) | 긴급 레인 간격 |
| `LOOP_SECONDS` | 19800 (5시간 30분) | 루프 가동 시간 (job 상한 6시간) |
| `RUN_BUDGET_SEC` | 150 | 폴링 1회 시간 상한 (모델 휴식 60초보다 여유 필요) |
| `SUMMARY_CONCURRENCY` | 6 | 동시 요약 수 (모델별 스로틀 도입 후 처리량 결정) |
| `MIN_IMPORTANCE` | 3 | 중요도 문턱 (거래소이슈/지표 면제) |
| `MAX_AGE_HOURS` | 12 | 초과 기사 스킵 |
| `TE_MIN_IMPORTANCE` | 1 | Trading Economics 지표 기사 하한 |
| `TE_CAL_MIN_IMPORTANCE` | 2 | 경제 캘린더 하한 (평일 약 10건/일) |
| `MODEL_COOLDOWN_SEC` | 900 | 분당 한도 등 일시 429 휴식 시간 |
| `MODEL_DAILY_COOLDOWN_SEC` | 3600 | 일일 한도 429 휴식 시간 |

유지 필수 설정:
- `PYTHONUNBUFFERED: 1`: 미설정 시 잡 취소 때 버퍼 로그 전체 유실.
- 폴링마다 `save_state`: 중간 취소 시 발행 이력 보존 (종료 시 일괄 커밋하면 최대 5시간 반 유실).
- `git rebase --abort` 안전장치: rebase 충돌 방치 시 이후 모든 회차 커밋 실패.
- 발행 단계 별도 시계: 요약이 예산을 다 쓰면 발행 루프가 즉시 타임아웃돼 요약 한도만 날림 (실측: 유효 18건 -> 발행 0건).

한계: 업비트 공지는 클라우드 IP 차단(403)으로 빗썸 대체.

### 긴급 레인 (`urgent.py`)
지표 발표, FOMC, 잭슨홀은 20분 지연 시 의미가 없어 소스를 좁혀 5분 주기로 별도 실행(`main.py --urgent`). 경로 4개.
- **지표 숫자 (`collectors/te_calendar.py`)**: `ko.tradingeconomics.com/calendar` 파싱. 시각은 UTC 기준(캐나다 GDP 12:30 PM = 08:30 ET = 12:30 UTC 검증). 국가 칸 중첩 `<table>` 때문에 `data-id`로 블록 분리 후 중첩 테이블 제거하고 파싱. 컬럼 `[시각, (국가), 지표명, 실제, 이전, 예측치, 예상]`, `®` 제거. 발표 후 `TE_CAL_FRESH_MIN`(45분) 이내만 발행.
- **지표 기사 (`collectors/tradingeconomics.py`)**: 스트림 API(`/ws/stream.ashx`). `size` <= 100 제한. 발표마다 URL이 동일해 `?i={ID}` 부여(미부여 시 다음 달 발표가 URL 중복 제거에 걸림).
- **연준 연설 (`collectors/fed_speech.py`)**: `press_all.xml`이 아닌 `speeches.xml` 사용. RSS description이 176자뿐이라 본문 직접 수집. `BODY_LIMIT` 18000 (6000 제한 시 후반부 물가/금리 판단 누락).
- **정책 이벤트 (제목 정규식)**: 제목만 매칭. 대상: CPI, PCE, PPI, 고용/노동시장, PMI, GDP, FOMC/매파/긴축, 유동성, 잭슨홀, 트럼프(크립토/연준/금리/증시 동반 시만, 관세 단독 제외).
- **공통**: 미국은 `US Rates`, 그 외 `Global Macro`. FOMC/미국 거시/잭슨홀은 `mirror_to="이슈"`로 미러링(렌더 본문 재사용, 모델 호출 1회). 힌트 `지표:`/`긴급:`은 크립토 언급 없어도 `relevant: true` 예외 적용.

### 심층 요약 (FOMC, 연준 연설, 잭슨홀)
- `NewsItem.deep = True` 시 `prompts.BRIEFING_SYSTEM_PROMPT` + `summarizer.summarize_briefing()` 경로 사용.
- bullet 10~16개, 논점 번호, 수치는 하위 항목(`  · `), 마지막은 '핵심 메시지'. JSON 스키마는 일반 요약과 동일.
- 검증(워시 잭슨홀): bullet 23개, PCE 3.7%, 6개월 4.1%, 실업률 4.1%, Capex 9%, S&P500 +20% 정상 추출.

## 6. 무료 한도
모델별, 분당/일일 각각 독립 적용. 요약 전 절감 전략은 `RULES.md` Quota & Cost Engineering 참고.
```text
quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier      (일일)
quotaId: GenerateRequestsPerMinutePerProjectPerModel-FreeTier   (분당, 값 15)
```

모델별 일일 한도 (2026-10-01, 429 응답 `quotaValue` 실측):

| 모델 | 일일 한도 | 비고 |
|---|---|---|
| `gemini-3.1-flash-lite` | 500 | 주 모델 |
| `gemini-3.5-flash-lite` | 500 | `gemini-flash-lite-latest`는 동일 버킷 별칭(`MODEL_ALIAS`) |
| `gemini-3.6-flash` | 20 | 예비 |
| `gemini-3.7-flash` | 20 | 예비 |
| `gemini-3.5-flash` | 20 | 예비 |
| `gemini-3-flash-preview` | 20 | 예비 |
| 합계 | 1,080 | 리셋 태평양 자정 = 16:00 KST |

- 미사용 모델: `gemini-3.1-flash-lite-preview`(주 모델과 한도 공유), `gemma-4-*`(빈 응답), `gemini-2.5-*`(퇴역).
- 모델별 스로틀(`summarizer.RATE_LIMIT_RPM = 12`). 대용량 모델 우선 소진 후 동급 내 순환(`_rotate`).
- 한도 걸린 모델을 프로세스 종료까지 영구 제외하면 새벽 일시 오류 하나로 아침 내내 요약이 멈춤 -> `MODEL_DAILY_COOLDOWN_SEC`(1시간) 휴식 후 재시도. (`retryDelay` 90초만 쉬면 `all_exhausted()`가 False라 헛돎)
- 호출 수는 `summarizer._count` -> `Store.add_call_counts`로 KST 16시 기준 실측.
- 한도 증설 시 동일 Google 계정 내 새 프로젝트로 키 발급 (프로젝트 단위 한도, 무료).

## 7. 주요 결정과 이유
- **채널 -> 그룹**: 텔레그램 Topics(탭)는 슈퍼그룹 전용.
- **Claude API -> Gemini 무료 티어**: 운영 비용 0원 조건, 포맷/품질 유지 확인.
- **주 모델 `gemini-3.1-flash-lite`**: 일 500건으로 상시 운영 가능한 유일한 무료 모델 (flash 계열은 20건 만에 정지).
- **리포 Public**: Private는 Actions 무료 2,000분/월 초과. Public은 무제한.
- **2025-01 전체 백필 보류**: 10만 건 이상으로 한도/도배/저작권 이슈.
- **X(트위터) 직접 수집 제외**: 크롤링 차단 및 공식 API 월 $200+. 캡처 채널 비전 파싱으로 대체.
- **봇 교체 (`@CryptoNewsKing_bot`)**: 텔레그램 봇 username 변경 불가.
- **상태판 GitHub Pages**: 외부 공유 링크는 계정 종속(404). 동일 출처 JSON으로 CSP 제약 없음.
- **외부 DB(Mongo 등) 미사용**: 퍼블릭 리포 히스토리로 상태 공유 가능하며 외부 DB는 장애 지점만 증가.
- **업비트 우회 포기**: 상장 정보 대비 우회 유지비 높음, 빗썸 대체.
- **자료검색 벡터 DB 미사용**: 코퍼스 2MB 이하 환경에서 BM25 + 최신성이 비용/설명력 우위.

## 8. 함정
운영 중 겪은 장애 및 주의사항 17건.
1. `post-sitemap.xml`(번호 없음)은 2018년치. 번호가 클수록 최신.
2. Telethon `start()`는 미인증 시 stdin 무한 대기. `connect()` + `is_user_authorized()` 사용.
3. `tg_login.py`는 실제 터미널(TTY) 필요. 비대화형 셸에서는 `EOFError`.
4. Gemini가 JSON 앞뒤에 설명을 붙이는 경우가 있어 `_extract_json()`으로 객체만 추출.
5. 한도 걸린 모델 영구 제외 금지 (무료 한도 참고).
6. `store.mark_seen()`이 발행 전 호출되므로 중간 종료 시 항목 유실. 시간 예산은 항목 처리 전에 컷.
7. 시간 예산은 요약 단계에도 걸어야 함(병목은 요약). 발행 단계는 별도 시계 부여.
8. 요약 미처리 항목에 `mark_seen` 금지. 요약 실패와 예산/한도 부족(`main.SKIPPED`)을 구분해 다음 회차로 이월.
9. 커밋 메시지에 `[skip ci]` 문자열이 설명용으로라도 들어가면 푸시가 무시됨.
10. RSS 실패 로그에 예외 타입 기록 필수. httpx 연결 오류는 메시지가 비어 `fetch 실패: `만 찍힘.
11. 블록미디어 리서치 글은 일반 `/feed`에도 올라오므로 중복제거 키 공유.
12. 로컬 상시 실행과 클라우드 동시 가동 시 중복 발행.
13. `git pull --rebase -X ours`로 DB 덮어쓰기 금지 (탭 이동 기록 유실).
14. zsh는 기본 단어 분리 미적용(`set -- $VAR` 깨짐). 커밋 메시지 큰따옴표 깨짐 방지는 `git commit -F -` heredoc 사용.
15. `ast.parse`만으로 검증 불충분. 동기 함수에 `await` 들어간 채 통과해 클라우드 폴링이 죽은 적 있음(`|| echo` 가드에 가려짐). 푸시 전 `import` 확인 필수.
16. `--once`에 `--dry-run` 전달 여부 확인 (한때 무시돼 실제 발행 후 메시지 1240 삭제 및 DB 롤백).
17. 마크다운 렌더러에서 백틱 시작 줄 무한 루프 주의. 모든 분기에서 인덱스 증가 및 반복 상한 적용.

## 9. 배포 / 백업 / 버전 되돌리기
실행 중인 잡은 시작 시점 코드로 checkout돼 5시간 30분 동안 동작. 코드 변경 즉시 반영 시 실행 중 잡 취소 (대기 잡이 이어받으며 `if: always()`로 이력 저장).
```bash
# 로컬 git credential helper(키체인) 토큰으로 실행 중 잡 취소
TOKEN=$(printf 'protocol=https\nhost=github.com\n\n' | git credential fill | sed -n 's/^password=//p')
ID=$(curl -s "https://api.github.com/repos/programmerSon717/market-intel-agent/actions/workflows/bot.yml/runs?per_page=8" \
  -H "Accept: application/vnd.github+json" | python3 -c "import json,sys
for r in json.load(sys.stdin)['workflow_runs']:
    if r['status']=='in_progress': print(r['id']); break")
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.github+json" \
  "https://api.github.com/repos/programmerSon717/market-intel-agent/actions/runs/${ID}/cancel"
```

### 어드민에서 버전 되돌리기
상태판(`docs/index.html`) 버전 되돌리기 패널의 ⏪ 또는 `적용` 버튼 -> `.github/workflows/rollback.yml` 실행 -> 해당 버전 배포.
```text
버튼 -> rollback.yml -> 1) 도는 봇 루프 취소
                        2) 작업트리를 대상 커밋과 동일하게(보존 목록 제외)
                        3) main 에 커밋, 푸시 -> push 트리거로 봇이 새로 뜬다
```

되돌리는 대상은 봇 로직뿐이며, `rollback.yml` 보존 목록과 `admin/snapshot.py`의 `PRESERVED`는 항상 일치해야 함.

| 경로 | 되돌릴 경우 영향 |
|---|---|
| `botstate.sqlite3` | 기발행 뉴스 전체 재발행 |
| `topics.json` | 탭 thread_id 캐시 소실, 탭 중복 생성 |
| `docs/`, `admin/` | 롤백 UI 소실로 최신 복귀 불가 |
| `HANDOFF.md`, `RULES.md` | 운영 문서 소실 |
| `rollback.yml` | 워크플로 소실로 재호출 불가 |

- `git reset --hard` 대신 main 위 새 커밋으로 롤백하므로 최신 복귀도 동일 버튼으로 가능.
- rollback `concurrency` 그룹은 봇 루프와 분리(동일 그룹이면 5시간 반 대기).
- 대상 커밋은 `git merge-base --is-ancestor`로 main 조상만 허용.
- 보존 경로만 바꾼 커밋은 `collect_versions()` 목록에서 제외.
- PAT 토큰은 리포에 두지 않고 브라우저 `localStorage`(🔑 버튼)에만 저장.

### 백업
- `<local-backup>/2026-08-27_pre-bot-swap/`: 봇 교체 직전 전체 사본 (`.env`, 세션, DB, `.git`, `RESTORE.md`, 체크섬 포함).
- git 태그 `verified-2026-08-28-newbot`: 새 봇 검증 완료 시점.
- 복구 시 GitHub Actions 시크릿(`TELEGRAM_BOT_TOKEN`)도 함께 원복 필요.

## 10. 남은 일

### 진행 예정
- 영문판 `WORKFLOW_PAT` 등록 (미등록으로 자체 체인 단절, 2026-09-03 3시간 정지 발생).
- `MODEL_RPM` 한국어판 적용 여부 검토.

### 미진행 항목
- 업비트 클라우드 403 우회
- 과거 발행분 해시태그 소급 수정

### 보류 중
- 거래소이슈 탭의 "완료/종료" 공지 필터링 (중요도 문턱 면제로 빗썸 종료 공지 포함 가능성).
- 바이빗/OKX 공지 추가 (판촉 공지 필터링 필요).
- CryptoBriefing 규제 피드 Cloudflare 간헐 차단 (재시도로 완화 중).
- 국가별 규제 수집 12시간 창 탈락률 개선.

### 거래소 API 접근성 확인 결과 (2026-08-29)
```text
빗썸 200, 바이빗 200, OKX 200, 바이낸스 200, 코빗 503, 코인베이스 403, 업비트 403(클라우드)
```

## 11. 커스터마이징
- 채널 톤/이모지/펭귄 코멘트: `prompts_ko.py`의 `SYSTEM_PROMPT`
- 심층 요약 스타일: `prompts_ko.py`의 `BRIEFING_SYSTEM_PROMPT`
- 카테고리 분류 기준: `prompts_ko.py`의 "카테고리 분류 기준" 절
- 중복 판정 기준: `prompts_ko.py`의 "이미 발행된 글과 비교" 절
- 발행 임계값: `.env`의 `MIN_IMPORTANCE`
- 소스 추가: `config.py`의 `rss_sources`에 `(이름, URL, 힌트)` 추가. 종합지는 `prefilter.GENERAL_SOURCES`에도 등록.
- 탭 추가: `topics.py`의 `CATEGORIES` + `prompts_ko.py` 분류 기준 -> `setup_topics.py`. `main.normalize_category`에 별칭 추가.
- 메시지 레이아웃: `publisher.py`의 `render()`
- 하단 출처 표기: `publisher.py`의 `_source_line()` + `source_label()`
- 해시태그: 첫 태그는 `publisher._tab_tag`로 코드 강제, 나머지는 주제 태그만 (매체명/인명 제외).
- 두 탭 동시 발행: `NewsItem.mirror_to` (`published.mirror_ids`에 사본 ID 기록. `--purge`는 사본 포함 삭제, `--resort`는 미대상).

## 12. 검증된 RSS 소스
- 국내: 블록미디어, 토큰포스트, 블록체인투데이, 금융위원회 보도자료, ZDNet Korea
- 미국: CoinDesk, The Block, Decrypt, The Defiant, Protos, Bitcoin.com, CryptoSlate, Cointelegraph, DL News, 로이터(크립토/규제), SEC/CFTC/연준 보도자료
- 일본: CoinPost, あたらしい経済, NADA NEWS, CoinChoice
- 중국: PANews, ChainCatcher / 홍콩: MetaEra, SCMP
- 싱가포르: Business Times, Straits Times, FinTech News SG, Tech in Asia
- UAE: Gulf News, Arabian Business, Economy Middle East, FinTech News ME
- 베트남: Vietnam News, VnExpress / 아시아: Forkast
- 규제 전문: CryptoSlate 규제, CryptoBriefing 규제, Blockworks 정책, Cointelegraph 규제

제외: 디센터(404), 코인데스크코리아(빈 응답), Rekt(500), 코인리더스(404), 한국은행/금감원(빈 응답), 블록미디어 정책(`?cat=policy`가 일반 피드와 10/10 동일).
