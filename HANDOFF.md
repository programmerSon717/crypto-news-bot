# market-intel-agent Runbook

운영 절차, 아키텍처, 장애 대응 기록. 발행 규칙은 `RULES.md`.

- 상태판: https://programmerson717.github.io/market-intel-agent/
- 봇 계정: `@CryptoNewsKing_bot` (2026-08-27 교체) / 그룹: `CryptoNews` (탭 16개)
- 영문판 리포: `programmerSon717/crypto-news-bot-en` (별도 관리)
- 토큰/계정 정보: `HANDOFF.local.md` (gitignore 처리됨)

---

## 0. 기본 운영 원칙

- `RULES.md`의 발행 규칙, 텔레그램 포맷, 탭 구조는 확정 상태. 변경 시 근거 필요.
- 로직 수정은 최소 범위로.
- 푸시는 모아서 한 번에. 푸시마다 Actions가 새로 뜨면서 기존 실행을 취소시켜 폴링이 밀림 (30분에 7번 푸시했다가 밀린 적 있음).
- 문서만 바꾸는 커밋은 메시지에 `[skip ci]`.
- 코드 변경 후에는 돌고 있는 실행을 수동 취소해야 새 코드가 바로 적용됨 (배포 / 백업 / 버전 되돌리기 참고).

### 영문판(`crypto-news-bot-en`) 동기화

한국어판 안정성 때문에 리포 단위로 분리함 (2026-08-30). 아래 4개를 제외하면 `main.py`, `country.py`, `summarizer.py`, `store.py`, `collectors/` 전부 동일 코드라 로직 수정 시 양쪽 다 반영할 것.

- `prompts_ko.py` <-> `prompts.py`
- `i18n` / `topics` (탭 이름 및 고정 문구)
- 분류 키 (`이슈`, `거래소이슈` <-> `Main Issue`, `Exchange Issue`)
- 시각 표기 (KST <-> ET 12시간제)

- 같은 리포에서 `LOCALE`로 나누는 방식도 구현, 검사까지 통과했으나 한국어판에 파일이 겹칠 여지를 없애려고 리포 분리를 택함.
- 로직 커밋이 하루 4건 정도라 한쪽만 고치면 두 판이 조용히 갈라짐.
- `summarizer.MODEL_RPM`(모델 계열별 분당 한도, Flash Lite 15 / Flash 5)은 영문판에만 있음. 한국어판은 전 모델 12 RPM 공통이고 429 시 폴백 모델로 넘어가서 미적용. 적용 여부 보류.

### 커밋 이력 분리 (CI 노이즈 방지)

폴링 커밋(하루 70여 건)을 운영자 계정으로 찍으면 실제 작업 커밋이 이력에 묻힘. 작성자를 둘로 나눔.

- 총괄 브리핑 회차 (하루 6건 내외): `programmerSon717 <73008892+programmerSon717@users.noreply.github.com>` / `"digest: 09-03 20시 브리핑 [skip ci]"`
- 일반 폴링: `github-actions[bot]` / `"chore: 발행 이력 갱신 [skip ci]"`
- 판정은 `digest_log`의 `overview` 행 수 전후 비교(`tools/overview_count.py`). 로그 grep 방식은 문구 바뀌면 깨짐.
- 퍼블릭 리포라 실제 메일 대신 noreply 주소 사용. 기여 그래프는 커밋 작성자 이메일이 계정 등록 주소와 같을 때만 집계됨.

---

## 1. 동작 구조 및 주요 모듈

RSS 42곳 + 거래소 공지(바이낸스, 빗썸) + 국가별 규제 17쿼리 + 리서치 수집 -> 종합지 비크립토 기사 사전 필터(`prefilter.py`) -> 해시/URL 중복 제거 -> Gemini 요약 및 내용 중복 판정 -> 중요도 3 이상 필터 -> 텔레그램 탭 라우팅 발행.

- `main.py`: 진입점, 모드 분기, 수집/요약/발행 루프
- `config.py`: `.env` 로드, RSS/규제/긴급 소스 목록
- `store.py`: SQLite (`seen`, `published`, `seen_urls`, `digest_log`)
- `prompts_ko.py`: 채널 스타일, 분류 기준, 중복 판정 프롬프트
- `summarizer.py`: Gemini 호출, 모델별 스로틀/쿨다운/폴백, 심층 요약
- `publisher.py`: 메시지 렌더링, 탭 라우팅, 해시태그, 출처 표기
- `urgent.py`: 지표/FOMC/잭슨홀 5분 주기 긴급 레인
- `prefilter.py` / `country.py` / `lang.py`: 종합지 사전 필터, 나라 오분류 보정, 한자/가나 잔존 제거
- `admin/snapshot.py`, `admin/build_docs.py`: 상태판 JSON 및 문서 생성

### 파이프라인 세부

```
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

```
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

라우팅은 **키** 기준. 표시 이름은 바꿔도 되지만 키를 바꾸면 `prompts_ko.py`, `country.py`, `main.normalize_category`가 다 어긋남.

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

- 기존 탭 이름 변경은 `topics.py` 수정만으로 안 됨. 텔레그램 `editForumTopic`(`message_thread_id` + `name`) 별도 호출.
- `setup_topics.py` 재실행은 없는 키만 만들고 기존 탭은 그대로 둠.
- `거래소이슈` 범위: 상장, 거래지원 종료, 유의종목, 입출금 중단, 마켓 추가, 수수료 정책, 시스템 장애, 거래소 해킹, 거래소 대상 제재. 거래소 공지는 전부 여기.
- `거래소이슈`는 입출금 중단 공지가 중요도 2~3점대라 문턱 면제 (문턱 걸면 탭이 빔). 단 규제당국이 주체면 해당 국가 정책 탭으로.
- `Global Macro`에 미국/한국 거시 금지 (각각 `US Rates`, `Korea Rates`). 다이제스트가 탭 내용을 그대로 요약해서 라우팅이 틀리면 요약도 틀어짐 (글로벌매크로 요약에 잭슨홀이 나온 적 있음).

### 필터 / 중복 / 보정 메모

세부 규칙과 수치는 `RULES.md` 기준. 여기는 배경만.

- **종합지 사전 필터 (`prefilter.py`)**: `GENERAL_SOURCES` 종합지는 모델 호출 전 제목+본문 600자에 크립토 키워드(한/영/중/일/베트남어)가 없으면 스킵. 긴급 레인은 제외.
  - 대상: Gulf News, ZDNet Korea, Vietnam News 등 (향수/비자/유모차/풍력발전 기사가 한도만 쓰고 `relevant=false`로 버려지던 문제).
  - 측정: 대기 146건 중 40건 제거(27%), 같은 18건 요약 기준 발행 0건 -> 4건. 비용 0.
  - `GENERAL_SOURCES`에 없는 소스는 전문지 취급. 진짜 크립토 뉴스를 버리는 게 한도 낭비보다 나쁨.
- **중복 제거**: 1차 URL 정규화(`store.normalize_url`, `seen_urls`), 2차 요약 호출 시 최근 12시간 발행분 최대 120건(`DEDUP_RECENT`, `store.recent_for_dedup`)을 같이 넘겨 모델이 판정, 3차 `eventdup` 코드 판정.
  - 2차를 별도 호출로 빼면 한도를 두 배로 씀.
  - `duplicate: true`는 새 정보가 하나도 없을 때만. 새 정보가 있으면 발행하고 `🔁 업데이트` 블록 추가. 애매하면 발행.
  - 다른 매체가 쓴 별개 기사는 일부러 안 막음.
- **한자/가나 및 인명 가드**: 중/일 번역 시 원문 한자(`鹰派`, `美联储`, `타카派`) 잔존, 낯선 인명을 유명인으로 바꿔 쓰는 문제(케빈 워시 -> 파월) 때문에 `prompts_ko.py`에 방지 지시. 빼지 말 것.
  - 한국어에서 굳어진 한자어(연준/매파/긴축)로 바꾸고 그 외 한자/가나는 남기지 않음. 고유명사는 한글 표기 + 원문 병기.
- **트위터 캡처 인사이트**: `@enjoymyhobby` 채널 이미지를 비전으로 읽어 배경(📌)/영향(📈)/지켜볼 포인트(🔍) 생성. 코드는 완성, Telethon 세션 파일이 개인 계정 권한이라 클라우드 불가. 로컬 미인증 상태.

---

## 2. 현재 상태

GitHub Actions 러너에서 무인 실행. 5시간 30분짜리 루프가 자체 체인으로 이어지며 전체 스윕 20분 / 긴급 레인 5분 주기로 수집, 발행. 로컬 머신 상시 가동 불필요.

| 구성 요소 | 상태 | 비고 |
|---|---|---|
| 텔레그램 봇 + 그룹 | 가동 | `@CryptoNewsKing_bot`, CryptoNews 그룹, 탭 16개 |
| 요약 엔진 | 가동 | Gemini 무료 티어, 모델 7개 폴백 |
| 소스 | 가동 | RSS 42 + 거래소 3 + 규제 17쿼리 + 리서치 |
| 국가별 규제 수집 | 부분 | 수집은 되지만 12시간 창에서 대부분 탈락 |
| 나라 오분류 차단 | 가동 | `country.enforce()` |
| 긴급 레인 | 가동 | 지표/FOMC/잭슨홀, 5분 주기 |
| 거래소이슈 탭 | 가동 | 2026-08-29 신설 |
| 공개 상태판 | 가동 | GitHub Pages, 폴링마다 갱신 |
| 버전 되돌리기 | 가동 | 2026-08-30 신설 |
| 자체 체인 | 가동 | `WORKFLOW_PAT` |
| 트위터 캡처 인사이트 | 대기 | 코드 완성, Telethon 로그인 필요(로컬 전용) |
| 업비트 공지 | 불가 | 클라우드 403. 빗썸으로 대체 |

### 상태판 기여 그래프 패널

- 아이소메트릭 블록으로 커밋 기여를 쌓고 위에 다음 커밋까지 카운트다운 표시.
- 데이터는 브라우저가 외부 API에서 직접 받음. 봇 코드와 무관하고, 그 API가 죽어도 발행에는 영향 없음.

---

## 3. 파일 구조

```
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

---

## 4. 로컬 실행 및 진단

```bash
cd <repo-root>

venv/bin/python main.py --once                 # 전체 스윕 1회
venv/bin/python main.py --once --dry-run       # 발행 없이 진단 (로컬 진단은 무조건 이걸로)
venv/bin/python main.py --urgent               # 긴급 레인 1회
venv/bin/python main.py --digest               # 시간별 다이제스트
venv/bin/python main.py --purge --dry-run      # 비크립토 정리
venv/bin/python main.py --reroute --dry-run    # 재분류
venv/bin/python admin/snapshot.py --write      # 상태판 갱신
venv/bin/python admin/build_docs.py            # 운영 문서 JSON 재생성
```

- python은 `venv/bin/python`. 시스템 python에는 의존성 없음.
- 로컬에서 발행 모드 금지. 클라우드와 동시에 돌면 DB가 갈라져 같은 뉴스가 두 번 나감.
- 로컬 드라이런은 클라우드보다 물량이 많음. 업비트가 로컬에선 되고 클라우드는 403이라 로컬 대기 18건이 클라우드에선 4건인 식. 이걸 모르면 "대기가 쌓였는데 발행을 안 한다"로 오진함.

### "발행이 멈춘 것 같다" 진단 순서

대부분 장애 아님. 아래 순서대로 확인하고, 확인 전에는 코드 수정 금지.

```bash
# 1) 폴링이 도는지. 20분 간격이면 정상
git fetch -q origin && git log origin/main --format='%ci|%s' -10 | grep '발행 이력'

# 2) 마지막 발행 시각 (클라우드 DB 를 받아서 봄)
git show origin/main:botstate.sqlite3 > /tmp/s.db

# 3) 모델 한도가 남았는지. 7개 중 몇 개가 살아 있는지 직접 호출해 본다

# 4) 처리할 뉴스가 실제로 있는지. 반드시 --dry-run
venv/bin/python main.py --once --dry-run
```

- 커밋은 계속 올라오는데 발행 0이 정상일 수 있음. 상태판 파일(`docs/`)이 폴링마다 바뀌어 커밋은 계속 나감. "폴링이 밀린다"와 "발행이 멈췄다"는 별개 문제.
- 새벽(KST 02~08시) 발행 0건은 정상. 미국 장 마감 후 아시아 개장 전이라 뉴스 자체가 없음 (08-30 04:20 클라우드 대기 4건, 전부 중요도 3 이하).
- 한도 소진 판단은 40분 넘는 발행 공백 기준. 폴링 주기가 20분이라 그 이하 공백은 정상.
- 실행 목록의 `cancelled`는 실패 아님. 루프가 도는 동안 들어온 예약이 대기열에서 밀려난 것.
- 진행 중인 실행의 로그는 못 받음(`BlobNotFound`). 끝나야 열림.

---

## 5. 클라우드 운영 (GitHub Actions)

```
job 시작 -> [전체 스윕 -> 이력 커밋 -> (긴급 레인 5분마다 x4)] x 14회 -> 5시간 30분 뒤 종료
                                                                  |
                                            스스로 다음 실행을 띄운다(workflow_dispatch)
```

체인은 cron이 아니라 자체 dispatch로 이음. 무료 티어 예약 실행은 신뢰 불가 (hourly로 걸어도 하루 1~32회로 들쭉날쭉, 10시간 동안 예약 이벤트가 통째로 무시된 적 있음). `push`와 `workflow_dispatch`는 즉시 실행됨.

- 루프 마지막에 `WORKFLOW_PAT`으로 자기 워크플로를 dispatch.
- 기본 `GITHUB_TOKEN`으로는 안 됨 (GitHub이 재귀 실행 차단).
- `WORKFLOW_PAT` = fine-grained PAT, 이 리포만, Actions: Read and write, 만료 없음.
- cron(30분)과 `push`는 체인이 끊겼을 때의 보조 수단.
- 루프 시작 전 "상태 DB 정리" 단계에서 60일 넘은 `seen`/`seen_urls`(거래소 공지 제외) 삭제 후 VACUUM. `botstate.sqlite3`가 GitHub 파일 한도 100MB를 넘어 이력 푸시가 거부된 적 있음 (정리 후 약 70MB).

설정 기본값 (리포 Variables로 덮어쓰기 가능):

| 변수 | 기본값 | 의미 |
|---|---|---|
| `POLL_INTERVAL_SEC` | 1200 (20분) | 전체 스윕 간격 |
| `URGENT_INTERVAL_SEC` | 300 (5분) | 긴급 레인 간격 |
| `LOOP_SECONDS` | 19800 (5시간 30분) | 루프 가동 시간 (job 상한 6시간) |
| `RUN_BUDGET_SEC` | 150 | 폴링 1회 시간 상한. 모델 휴식(최소 60초)보다 넉넉해야 함 |
| `SUMMARY_CONCURRENCY` | 6 | 동시 요약 수. 모델별 스로틀 도입 후 처리량을 결정 |
| `MIN_IMPORTANCE` | 3 | 중요도 문턱. 거래소이슈/지표는 면제 |
| `MAX_AGE_HOURS` | 12 | 이보다 오래된 기사는 발행 안 함 |
| `TE_MIN_IMPORTANCE` | 1 | Trading Economics 지표 기사 중요도 하한 |
| `TE_CAL_MIN_IMPORTANCE` | 2 | 경제 캘린더 중요도 하한 (평일 약 10건/일) |
| `MODEL_COOLDOWN_SEC` | 900 | 분당 한도 등 일시 429 시 모델 휴식 시간 |
| `MODEL_DAILY_COOLDOWN_SEC` | 3600 | 일일 한도 429 시 모델 휴식 시간 |

되돌리면 안 되는 설정:

- `PYTHONUNBUFFERED: 1`: 없으면 로그가 버퍼에 남아 취소 시 아무 기록도 안 남음.
- 폴링마다 `save_state`: 루프 중간 취소에도 발행분 기록 유지. 마지막에만 커밋하면 최대 5시간 반치 유실.
- `git rebase --abort` 안전장치: rebase가 멈추면 `.git`이 rebase 상태로 남아 이후 회차 커밋이 전부 실패함.
- 발행 단계 별도 시계: 요약이 예산을 넘겨 끝나면 발행 루프가 바로 시간 초과 나서 요약에 쓴 한도가 통째로 날아감 (측정: 유효 18건 -> 발행 0건).

한계: 업비트 공지는 클라우드에서 403 (데이터센터 IP 차단). 빗썸으로 대체.

### 긴급 레인 (`urgent.py`)

지표 발표, FOMC, 잭슨홀은 20분 지연이면 가치 없음 (워시 의장 잭슨홀 연설이 전체 스윕에서 누락된 적 있음). 소스를 좁혀 5분 주기로 별도 실행(`main.py --urgent`). 경로 4개.

**지표 숫자 (`collectors/te_calendar.py`)**: 캘린더 `ko.tradingeconomics.com/calendar` 파싱, 실제/예상/직전 값을 그대로 전달.

- 시각은 UTC. 근거: 캐나다 GDP가 캘린더 `12:30 PM`, 스트림 API `12:38 UTC`, 실제 발표 08:30 ET = 12:30 UTC. 이 전제가 틀리면 판정이 전부 어긋남.
- 국가 칸에 표가 중첩돼 있어 단순 `<tr>...</tr>` 매칭은 첫 `</tr>`에서 끊김. `data-id`로 블록을 자르고 중첩 `<table>` 제거 후 파싱.
- 컬럼 순서 `[시각, (국가), 지표명, 실제, 이전, 예측치, 예상]`. `®`(개정)는 제거.
- 발표 후 `TE_CAL_FRESH_MIN`(45분) 이내만 발행. 지난 이벤트는 안 올림. 평소 0건이 정상.

**지표 기사 (`collectors/tradingeconomics.py`)**: 스트림 API(`/ws/stream.ashx`)가 `category`, `country`, `importance`를 구조화해서 줌.

- `size`는 100 이하 (150 이상은 `Size is not valid`).
- 지표 페이지 주소가 발표마다 같아서 `?i={ID}`를 붙임. 안 붙이면 다음 달 발표가 URL 중복제거에 걸림.

**연준 연설 (`collectors/fed_speech.py`)**

- `press_all.xml`에는 연설이 없음. 연설 피드는 `speeches.xml` (이걸 몰라 잭슨홀 연설 원문이 한동안 누락).
- RSS description이 176자(장소 안내)뿐이라 연설문 페이지 본문을 직접 받음.
- `BODY_LIMIT` 18000. 6000으로 잘랐을 때 앞부분(인사, AI)만 들어가고 물가/금리 판단이 통째로 빠졌음. 연준 연설은 뒤로 갈수록 핵심.

**정책 이벤트 (제목 정규식)**

- 제목만 봄. 본문까지 보면 지나가는 언급까지 걸림.
- 대상: CPI, PCE, PPI, 고용/노동시장, PMI, GDP, FOMC/매파/긴축, 유동성(신용스프레드/대출기준/자금조달), 잭슨홀, 트럼프.
- 트럼프는 주제어 동반 시만. `트럼프+크립토/연준/금리/증시`는 잡고 `트럼프+관세`는 버림. 안 그러면 정치 기사로 탭이 도배됨.
- 단순 단어 매칭은 누락이 있어 정규식 사용: `연준 선호 인플레이션 지표`(PCE인데 PCE 없음), `체코 경제, 2분기 0.4% 성장`(GDP인데 성장률 아님).

**공통**

- 탭은 나라별 고정: 미국 건은 `US Rates`, 그 외 `Global Macro`. 연준 연설은 항상 `US Rates`.
- FOMC, 미국 거시, 잭슨홀은 `mirror_to="이슈"`로 이슈 탭에도 게시. 렌더된 본문 재사용이라 모델 호출 1회.
- `prompts_ko.py` 예외: 힌트가 `지표:`/`긴급:`이면 크립토 언급 없어도 `relevant: true`. 없으면 모델이 거시지표를 크립토 무관으로 버림 (12건 중 6건 탈락).

### 심층 요약 (FOMC, 연준 연설, 잭슨홀)

문장 단위로 해석되는 건은 bullet 3~6개로 안 담김. `NewsItem.deep = True`면 `prompts.BRIEFING_SYSTEM_PROMPT` + `summarizer.summarize_briefing()` 경로.

- bullet 10~16개, 논점마다 번호, 수치는 하위 항목(`  · `), 마지막은 '핵심 메시지'.
- 말투와 JSON 스키마는 일반 요약과 동일.
- 테스트(워시 잭슨홀): bullet 23개, PCE 3.7%, 6개월 4.1%, 실업률 4.1%, Capex 9%, S&P500 +20%가 그대로 잡힘.

---

## 6. 무료 한도

가장 큰 제약. 한도는 모델별, 분당/일일 각각 따로 걸림. 모델을 늘리면 하루 처리량도 그만큼 늘어남. 요약 전 절감 전략은 `RULES.md` Quota & Cost Engineering.

```
quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier      (일일)
quotaId: GenerateRequestsPerMinutePerProjectPerModel-FreeTier   (분당, 값 15)
```

모델별 일일 한도 (2026-10-01, 429 응답의 `quotaValue` 실측):

| 모델 | 일일 한도 | 비고 |
|---|---|---|
| `gemini-3.1-flash-lite` | 500 | 주 모델 |
| `gemini-3.5-flash-lite` | 500 | `gemini-flash-lite-latest`는 이 모델의 별칭 (`MODEL_ALIAS`로 한 버킷) |
| `gemini-3.6-flash` | 20 | 예비 |
| `gemini-3.7-flash` | 20 | 예비 |
| `gemini-3.5-flash` | 20 | 예비 |
| `gemini-3-flash-preview` | 20 | 예비 |
| 합계 | 1,080 | 리셋 태평양 자정 = 16:00 KST |

- 한도 값은 소진해 봐야 확인 가능. 429 응답의 `quotaValue`.
- 미사용 모델: `gemini-3.1-flash-lite-preview`(주 모델과 한도 공유), `gemma-4-*`(계열이 다르고 같은 계열 모델이 빈 응답), `gemini-2.5-*`(퇴역).
- 스로틀은 모델별 (`summarizer.RATE_LIMIT_RPM` = 12, 분당 15에서 여유). 예전엔 전역 하나라 모델을 7개로 늘려도 처리량이 그대로였음.
- 대용량 모델부터 소진하고 같은 등급 안에서는 순환(`_rotate`).
- 한도 걸린 모델을 영구 제외하면 안 됨. 예전엔 프로세스 종료까지 제외했는데, 5시간 30분 루프에서 새벽 오류 한 번으로 아침 내내 요약이 멈췄음 (08:07 이후 3시간 발행 0, 수집만 +50).
- 일일 한도 429는 `MODEL_DAILY_COOLDOWN_SEC`(1시간) 휴식. 응답의 `retryDelay`(최대 90초)만 쉬면 소진된 모델을 계속 재호출하고 `all_exhausted()`가 False라 다음 실행으로 못 넘김.
- 호출 수는 `summarizer._count` -> `Store.add_call_counts`로 KST 16시 기준 직접 계측. 추정치는 두 번 틀렸음.
- 한도 증설: 같은 계정에서 새 프로젝트를 만들어 키 발급 (한도가 프로젝트 단위, 무료). 다른 구글 계정 생성은 약관 위반 소지가 있어 비추천.

---

## 7. 주요 결정과 이유

재논의 방지용 ADR 요약. 형식: 결정 / 이유.

- **채널 -> 그룹**: 텔레그램 Topics(탭)는 슈퍼그룹 전용.
- **Claude API -> Gemini 무료 티어**: 운영 비용 0원 조건. 포맷/품질 유지 확인.
- **주 모델 `gemini-3.1-flash-lite`**: 일일 500건으로 상시 운영 가능한 모델. 우선순위 되돌리지 말 것 (flash 계열은 하루 20건 만에 정지).
- **리포 public**: private는 Actions 무료 2,000분/월 초과. public은 무제한.
- **2025-01 전체 백필 거부**: 10만 건 이상. 한도/도배/저작권 문제.
- **X(트위터) 직접 수집 제외**: 무료 크롤링 차단, 공식 API 월 $200+. 캡처 채널을 비전으로 읽는 방식으로 대체.
- **봇 교체 (`@CryptoNewsKing_bot`)**: 텔레그램은 봇 username 변경 불가. 새 봇 생성 후 토큰 교체가 유일한 방법.
- **상태판을 GitHub Pages로**: 외부 공유 링크는 만든 계정에 묶여 타인은 못 엶 (실제 404). 같은 출처 JSON이라 CSP 제약도 없음.
- **별도 DB(Mongo) 미사용**: 리포가 public이라 히스토리를 리포에 쌓으면 자격증명 없이 누구나 읽을 수 있음. 외부 DB는 장애 지점만 늘림.
- **업비트 우회 포기**: 상장 정보 가치 낮다고 판단. 빗썸으로 대체.
- **자료검색에 벡터 DB 미사용**: 코퍼스 2MB 이하. BM25 + 최신성 (`RULES.md` Retrieval 참고).

---

## 8. 함정

재발 방지용 장애 기록 17건.

1. `post-sitemap.xml`(번호 없음)은 2018년치. 번호가 클수록 최신.
2. Telethon `start()`는 미인증이면 stdin 입력을 무한 대기. `connect()` + `is_user_authorized()`로 교체함. 되돌리지 말 것.
3. `tg_login.py`는 실제 터미널(TTY) 필요. 비대화형 셸에서 돌리면 `EOFError`.
4. Gemini가 JSON 앞뒤에 설명을 붙일 때가 있어 `_extract_json()`이 객체만 추출.
5. 한도 걸린 모델 영구 제외 금지 (무료 한도 참고).
6. `store.mark_seen()`은 발행 전에 호출됨. 프로세스가 중간에 죽으면 그 항목은 발행 없이 유실. 그래서 시간 예산은 항목 처리 전에 끊음.
7. 시간 예산은 요약 단계에도 걸 것. 병목은 요약이라 발행 루프에만 걸면 무의미. 발행 단계에는 별도 시계. 안 그러면 요약이 예산을 다 써서 발행 0건.
8. 요약 못 한 항목에 `mark_seen` 금지. '요약 실패'와 '시간/한도 부족으로 미처리'는 다른 상태. 후자는 `main.SKIPPED`로 구분해 다음 실행으로 넘김.
9. 커밋 메시지에 건너뛰기 표시(대괄호 skip ci)를 언급만 해도 푸시가 무시됨. GitHub이 메시지 전체에서 그 문자열을 찾기 때문. 설명은 코드 주석이나 문서에 적을 것.
10. RSS 실패 로그에는 예외 타입을 남길 것. httpx 연결 오류는 메시지가 비어 `fetch 실패: `만 찍힘. 이것 때문에 살아 있는 피드를 죽은 피드로 오판한 적 있음.
11. 블록미디어 리서치 글은 일반 `/feed`에도 올라옴. 그래서 중복제거 키를 공유함.
12. 로컬 상시 실행과 클라우드를 동시에 켜면 중복 발행됨.
13. `git pull --rebase -X ours`로 DB 덮어쓰기 금지. 탭 이동 기록이 날아가 텔레그램에서는 옮겨졌는데 DB는 옛 분류를 가리키는 상태가 됐었음.
14. zsh는 기본적으로 단어 분리를 안 함. `set -- $VAR`가 안 쪼개져 API 호출이 깨진 적 있음. 값은 하나씩 꺼내 쓸 것. 커밋 메시지에 큰따옴표가 들어가도 깨지므로 `git commit -F -`에 heredoc으로 넘길 것.
15. `ast.parse`만으로 검증하지 말 것. 문법은 맞아도 함수가 엉뚱한 위치에 들어갈 수 있음. `deep` 분기를 동기 함수에 넣어 `await outside async function`이 났고, `main.py` import 실패로 클라우드 폴링이 전부 죽었음 (루프의 `|| echo` 가드 때문에 겉으로는 정상처럼 보였음). 푸시 전에 `import`까지 확인.
16. `--once`에 `--dry-run`이 실제로 전달되는지 확인. 한때 무시돼서 진단이 실제 발행으로 이어졌음 (메시지 1240 삭제, DB 롤백).
17. 마크다운 렌더러에서 백틱으로 시작하는 줄 주의. 운영 문서 페이지 자체 렌더러가 그런 줄에서 무한 루프에 빠져 브라우저가 멈췄음. 모든 분기가 `i`를 증가시키게 고치고 반복 상한을 걸었음.

---

## 9. 배포 / 백업 / 버전 되돌리기

실행은 시작 시점 코드로 checkout 돼서 5시간 30분 동안 돎. 코드 변경을 즉시 반영하려면 돌고 있는 실행을 취소. 대기 중인 실행이 바로 이어받고, `if: always()` 덕분에 취소돼도 발행 이력은 저장됨.

```bash
# 로컬 git credential helper(키체인)의 토큰으로 GitHub API 호출
TOKEN=$(printf 'protocol=https\nhost=github.com\n\n' | git credential fill | sed -n 's/^password=//p')
ID=$(curl -s "https://api.github.com/repos/programmerSon717/market-intel-agent/actions/workflows/bot.yml/runs?per_page=8" \
  -H "Accept: application/vnd.github+json" | python3 -c "
import json,sys
for r in json.load(sys.stdin)['workflow_runs']:
    if r['status']=='in_progress': print(r['id']); break")
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.github+json" \
  "https://api.github.com/repos/programmerSon717/market-intel-agent/actions/runs/${ID}/cancel"
```

### 어드민에서 버전 되돌리기

상태판(`docs/index.html`) 버전 되돌리기 패널의 ⏪ 버튼이나 목록의 `적용` 버튼 -> `.github/workflows/rollback.yml` 실행 -> 해당 버전 배포.

```
버튼 -> rollback.yml -> 1) 도는 봇 루프 취소
                        2) 작업트리를 대상 커밋과 동일하게(보존 목록 제외)
                        3) main 에 커밋, 푸시 -> push 트리거로 봇이 새로 뜬다
```

되돌리는 대상은 봇 로직뿐. `rollback.yml`의 보존 목록과 `admin/snapshot.py`의 `PRESERVED`는 항상 일치해야 함. 보존 대상과 되돌렸을 때의 결과:

| 경로 | 되돌리면 |
|---|---|
| `botstate.sqlite3` | 이미 발행한 뉴스를 처음부터 다시 발행 |
| `topics.json` | 탭 thread_id 캐시 소실, 텔레그램에 탭 중복 생성 |
| `docs/`, `admin/` | 되돌리기 버튼 자체가 사라져 최신으로 복귀 불가 |
| `HANDOFF.md`, `RULES.md` | 쌓아 둔 문서 소실 |
| `rollback.yml` | 자기 자신이 지워져 재호출 불가 |

- 되돌린 결과도 main 위의 새 커밋. 이력이 앞으로만 쌓이므로 최신 복귀도 같은 버튼으로 가능 (`git reset --hard`를 안 쓰는 이유).
- 워크플로 `concurrency` 그룹은 봇과 분리(`rollback`). 같으면 5시간 30분짜리 루프 뒤에 대기해서 긴급 시 몇 시간 지연.
- 대상 커밋은 main의 조상만 허용(`git merge-base --is-ancestor`). 안 그러면 상태판 주소를 아는 사람이 임의 코드를 배포할 수 있음.
- 버전 목록은 `admin/snapshot.py`의 `collect_versions()`가 생성. 보존 경로만 바꾼 커밋은 제외 (되돌려도 봇 동작이 안 바뀜).
- 토큰은 리포에 없음. 상태판이 public이라 넣으면 노출됨. 브라우저 `localStorage`에만 저장(🔑 버튼). fine-grained PAT, 이 리포만, Actions: Read and write. 토큰이 없으면 목록 조회만 되고 되돌리기는 불가.

### 백업

- `<local-backup>/2026-08-27_pre-bot-swap/`: 봇 교체 직전 전체 사본 (`.env`, 세션, DB, `.git` 포함, `RESTORE.md`와 체크섬 동봉)
- git 태그 `verified-2026-08-28-newbot`: 새 봇 검증 완료 시점
- 로컬 폴더만 되돌리면 반쪽. GitHub Actions 시크릿(`TELEGRAM_BOT_TOKEN`)도 같이 되돌려야 클라우드가 옛 봇으로 돎.

---

## 10. 남은 일

### 지금 남은 것

1. 영문판 `WORKFLOW_PAT` 등록. 영문 리포에 이 시크릿이 없어 자체 체인이 끊기고 cron 공백이 그대로 정지로 이어짐 (2026-09-03 3시간 넘게 정지). PAT은 수동 발급 필요.
2. 모델별 분당 한도(`MODEL_RPM`)를 한국어판에도 적용할지. 영문판 동기화 참고. 보류.

### 건드리지 않기로 한 것

- 같은 사건을 여러 매체가 쓴 별개 기사(URL도 내용도 다름)의 중복
- 업비트 클라우드 403 우회
- 과거에 잘못 붙은 해시태그의 소급 수정

### 보류 중

- 거래소이슈 탭의 "완료/종료"된 지난 공지 필터링. `업비트 헤데라(HBAR) 입출금 중단 및 재개 완료`, `엑스알피 트레이딩 이벤트 종료` 같은 중요도 1 항목이 탭 면제 때문에 발행 대상이 됨. 업비트는 클라우드에서 막혀 지금은 안 드러나지만 빗썸 공지에도 같은 케이스 있음.
- 바이빗/OKX 공지 추가 (API는 열려 있지만 대부분 판촉 공지라 상장/폐지만 골라야 함)
- `CryptoBriefing 규제` 피드가 가끔 Cloudflare에 막힘 (재시도로 완화)
- 국가별 규제 수집은 되지만 12시간 창에서 대부분 탈락.

### 거래소 API 접근성 확인 결과 (2026-08-29)

```
빗썸 200, 바이빗 200, OKX 200, 바이낸스 200, 코빗 503, 코인베이스 403, 업비트 403(클라우드)
```

---

## 11. 커스터마이징

- 채널 톤/이모지/펭귄 코멘트: `prompts_ko.py`의 `SYSTEM_PROMPT`
- 심층 요약 스타일: `prompts_ko.py`의 `BRIEFING_SYSTEM_PROMPT`
- 카테고리 분류 기준: `prompts_ko.py`의 "카테고리 분류 기준" 절
- 중복 판정 기준: `prompts_ko.py`의 "이미 발행된 글과 비교" 절
- 발행 임계값: `.env`의 `MIN_IMPORTANCE`
- 소스 추가: `config.py`의 `rss_sources`에 `(이름, URL, 힌트)` 한 줄. 종합지면 `prefilter.GENERAL_SOURCES`에도 추가해야 잡기사가 안 들어옴.
- 탭 추가: `topics.py`의 `CATEGORIES` + `prompts_ko.py` 분류 기준 -> `setup_topics.py`. `main.normalize_category`에 별칭도 추가 (모델이 "거래소 이슈"처럼 띄어 쓰는 경우가 있음).
- 메시지 레이아웃: `publisher.py`의 `render()`
- 하단 출처 표기: `publisher.py`의 `_source_line()` + `source_label()` (`규제:미국(Bloomberg.com)` -> `Bloomberg.com`)
- 해시태그: 첫 태그는 탭 이름을 코드에서 직접 붙임(`publisher._tab_tag`). 모델에 맡기면 탭과 다른 값이 나옴 (실제로 `#US_Rates`가 발행됨). 나머지는 주제 태그만. 매체명, 인명은 안 넣음.
- 두 탭 동시 발행: `NewsItem.mirror_to`. `published.mirror_ids`에 사본 id 저장. `--purge`는 사본도 지우고 `--resort`는 안 건드림.

---

## 12. 검증된 RSS 소스

- 국내: 블록미디어, 토큰포스트, 블록체인투데이, 금융위원회 보도자료, ZDNet Korea
- 미국: CoinDesk, The Block, Decrypt, The Defiant, Protos, Bitcoin.com, CryptoSlate, Cointelegraph, DL News, 로이터(크립토/규제), SEC/CFTC/연준 보도자료
- 일본: CoinPost, あたらしい経済, NADA NEWS, CoinChoice
- 중국: PANews, ChainCatcher / 홍콩: MetaEra, SCMP
- 싱가포르: Business Times, Straits Times, FinTech News SG, Tech in Asia
- UAE: Gulf News, Arabian Business, Economy Middle East, FinTech News ME
- 베트남: Vietnam News, VnExpress / 아시아: Forkast
- 규제 전문: CryptoSlate 규제, CryptoBriefing 규제, Blockworks 정책, Cointelegraph 규제

제외: 디센터(404), 코인데스크코리아(빈 응답), Rekt(500), 코인리더스(404), 한국은행/금감원(빈 응답), 블록미디어 정책(`?cat=policy`가 일반 피드와 10/10 동일. 소스 이름만 달라서 같은 기사가 두 번 발행됐음).

- 국내정책 탭이 비어 보이는 건 정상일 수 있음. 주말/공휴일엔 금융위 보도자료가 없고, 국내 매체 기사 대부분은 시황/기업 소식이라 `이슈`로 분류됨.
