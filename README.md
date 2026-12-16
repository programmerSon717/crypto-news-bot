# crypto-news-bot

크립토/블록체인 뉴스(국내 규제, 거래소 공지, 해외 이슈) 수집해서 텔레그램 채널 스타일로 큐레이션하는 봇입니다.

- Python 3 / asyncio
- 요약: Google Gemini (무료 티어)
- 발행: Telegram Bot API
- 저장: SQLite (`botstate.sqlite3`)
- 운영: GitHub Actions (24시간)

## Pipeline

```
[수집] Binance/Upbit 공지 API + RSS(블록미디어, 금융위, CoinDesk 등)
   ↓
[중복제거] SQLite (소스+URL 해시)
   ↓
[요약] Gemini API → JSON (헤드라인/요약 bullet/펭귄 코멘트/중요도/국내·해외 분류)
   ↓
[필터] importance < MIN_IMPORTANCE 이면 스킵
   ↓
[발행] Telegram Bot API sendMessage (HTML + blockquote)
```

자세한 흐름(사전 필터, 탭 라우팅, 긴급 레인 등)은 `HANDOFF.md` 1절 참고.

## Directory Structure

```
crypto-news-bot/
├── main.py                 # 진입점. 실행 모드 분기, 수집 → 요약 → 발행 루프
├── config.py               # .env 로딩, RSS/규제/긴급 소스 목록
├── models.py               # NewsItem 데이터 클래스
├── store.py                # SQLite (seen / published / seen_urls / digest_log)
├── prompts.py              # 프롬프트 진입점 (실제 내용은 prompts_ko.py)
├── prompts_ko.py           # 채널 스타일, 분류 기준, 중복 판정 프롬프트
├── summarizer.py           # Gemini 호출. 모델별 스로틀/쿨다운/폴백
├── publisher.py            # 렌더링, 탭 라우팅, 해시태그, 발행
├── prefilter.py            # 종합지 비크립토 기사 사전 제거
├── eventdup.py             # 같은 사건 중복 발행 방지
├── urgent.py               # 긴급 레인 (지표, FOMC, 잭슨홀)
├── topics.py               # 텔레그램 탭(토픽) 생성/캐시/조회
├── country.py              # 나라 오분류 보정
├── lang.py                 # 가나/한자 잔존 출력 보정
├── glossary.py             # 고유명사 한국어 표기 통일
├── i18n.py                 # 발행문 고정 문구
├── digest.py               # 시간별 다이제스트, 총괄 브리핑
├── search.py               # 발행 이력 검색 (자료검색 탭)
├── assistant.py            # 자료검색 1:1 질의응답
├── purge.py                # 발행된 글 중 비크립토 글 정리
├── resort.py               # 발행 순서 재정렬
├── reroute.py              # 탭 재분류
├── setup_topics.py         # 그룹에 카테고리 탭 최초 생성 (1회)
├── tg_login.py             # Telethon 최초 로그인 (1회, 로컬 전용)
├── test_publish.py         # 1회성 테스트 발행
├── collectors/             # 소스별 수집기
│   ├── rss.py
│   ├── binance.py
│   ├── upbit.py            # 클라우드에서 403
│   ├── bithumb.py          # 업비트 대체
│   ├── regulation.py       # 국가별 규제 (구글뉴스)
│   ├── coin68.py           # 베트남 정책
│   ├── blockmedia_research.py
│   ├── blockmedia_archive.py
│   ├── tradingeconomics.py # 지표 발표 기사
│   ├── te_calendar.py      # 지표 실제/예상/직전 값
│   ├── fed_speech.py       # 연준 연설 본문
│   ├── telegram_channels.py# Telethon (로컬 전용)
│   └── tg_web.py           # 공개 채널 웹 미리보기
├── admin/
│   ├── snapshot.py         # 상태 스냅샷 + 히스토리
│   └── build_docs.py       # 인수인계 문서 → docs/handoff.json
├── docs/                   # GitHub Pages 상태판 (봇이 자동 갱신)
├── tools/                  # 측정/평가용 스크립트 (운영 루프와 무관)
├── tests/
│   └── ko_snapshot.py      # 한국어판 출력 지문 비교
├── .github/workflows/
│   ├── bot.yml             # 24시간 실행 루프
│   └── rollback.yml        # 버전 되돌리기
├── topics.json             # 탭 thread_id 캐시
├── botstate.sqlite3        # 발행 이력 (봇이 커밋)
├── HANDOFF.md              # 인수인계 문서
├── RULES.md                # 발행 규칙
├── START_HERE.md           # 처음 읽을 문서
└── PENDING.md              # 대기 중인 작업
```

## Getting Started

1. 텔레그램 채널 생성 -> @BotFather 로 봇 생성 -> 봇을 채널 관리자로 추가
2. `.env.example` 를 `.env` 로 복사 후 토큰 입력
3. 설치 및 실행

```bash
pip install -r requirements.txt
python main.py --warm   # 최초 1회: 기존 뉴스를 발행 없이 등록 (과거 뉴스 폭탄 방지)
python main.py          # 상시 실행
```

## Usage

```bash
python main.py --once              # 1회 수집/발행 후 종료
python main.py --once --dry-run    # 발행 없이 확인
python main.py --urgent            # 긴급 레인만 1회
python main.py --digest            # 시간별 다이제스트
```

나머지 옵션(`--purge`, `--resort`, `--reroute`, `--answer` 등)은 `HANDOFF.md` 4절 참고.

## Customizing

- 스타일/페르소나: `prompts_ko.py` 의 SYSTEM_PROMPT 에서 전부 제어 (이모지 규칙, 코멘트 톤, bullet 개수 등)
- 소스 추가: RSS 는 `config.py` 의 `rss_sources` 에 한 줄 추가. API형 소스는 `collectors/` 에 모듈 추가 후 `main.py` 루프에 연결
- 발행 임계값: `.env` 의 `MIN_IMPORTANCE` (기본 3). 낮추면 공지까지 다 나가고 높이면 대형 뉴스만 나감
- 메시지 포맷: `publisher.py` 의 `render()`

## Deploy (VPS)

```ini
# /etc/systemd/system/crypto-news-bot.service
[Unit]
Description=Crypto News Telegram Bot
After=network.target

[Service]
WorkingDirectory=/opt/crypto-news-bot
ExecStart=/usr/bin/python3 main.py
Restart=always
EnvironmentFile=/opt/crypto-news-bot/.env

[Install]
WantedBy=multi-user.target
```

## Deploy (GitHub Actions)

맥을 꺼도 10분마다 자동 실행됨. `.github/workflows/bot.yml` 참고.

### Setup

1. GitHub 에 빈 리포지토리 생성 (public 권장. private 는 무료 2,000분/월이라 10분 주기면 초과)
2. 이 폴더 푸시 (`.gitignore` 가 `.env`, 세션파일을 제외하므로 비밀정보는 안 올라감)
3. 리포 Settings -> Secrets and variables -> Actions 에 등록
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHANNEL_ID` (그룹이면 `-100` 으로 시작하는 숫자 id)
   - `GEMINI_API_KEY`
4. Actions 탭 -> crypto-news-bot -> Run workflow 로 수동 1회 실행해서 동작 확인

### How it works

- `main.py --once` 로 1회 수집/발행 후 종료
- 발행 이력(`botstate.sqlite3`)을 리포에 커밋해서 다음 실행 때 중복 발행 안 함
- `concurrency` 로 동시 실행 막아서 상태 경합 방지

### Notes

- 텔레그램 채널 수집(Telethon)은 클라우드에서 자동 비활성화됨. 세션 파일이 개인 계정 접근 권한이라 리포에 올릴 수 없어서 로컬에서만 동작
- GitHub cron 은 부하에 따라 몇 분 지연될 수 있음 (무료 티어 특성)

## Backfill

```bash
python main.py --since 2026-08-16 --dry-run   # 발행 없이 대상 확인
python main.py --since 2026-08-16             # 실제 발행
```

- 지정 날짜 00:00 KST 이후 기사만 처리하고 시간순으로 발행
- 발행일 없는 소스(거래소 공지 등)는 백필에서 제외 (과거 공지 무한 유입 방지)
- 블록미디어는 RSS 가 최신 10건만 줘서 공개 사이트맵으로 당일 전체 보강

## Caution

- 뉴스 저작권: 전문 복제 대신 요약 + 원문 링크 방식 유지 (현재 구조가 그렇게 되어 있음)
- Binance/Upbit 공지 API 는 비공식 엔드포인트라 스키마 변경이나 차단 가능성 있음. 실패 시 스킵하도록 되어 있음
- 코멘트가 투자 권유로 읽히지 않도록 프롬프트에 가드 포함. 채널 공개 운영 시 면책 문구를 채널 소개에 넣는 것 권장

## Ideas

- X(트위터) 모니터링: 공식 API Basic tier 필요(유료). `collectors/x.py` 로 특정 계정(프로젝트 공식 계정, 온체인 분석가) 폴링
- 타 텔레그램 채널 리포스트: Telethon(유저 계정 API)으로 다른 채널 구독해서 소스로 사용
- 본문 크롤링: RSS summary 가 빈약한 소스는 URL fetch 후 본문 추출(trafilatura)해서 `body` 에 넣기
- 이미지/표 첨부: 원문 og:image 를 sendPhoto 로 같이 발행
- 일간 브리핑: 하루치 발행 내역 모아서 아침에 요약 1건 발행
