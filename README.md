# market-intel-agent

- 국내 규제, 거래소 공지, 해외 크립토/거시 이슈를 24시간 자율 수집, 중복판정, 요약해서 텔레그램 16개 탭으로 라우팅하는 AI 에이전트(Agent).
- GitHub Actions에서 24시간 돌아감.

## Architecture

![Architecture](docs/architecture.svg)

## Agent Design

- **Multi-Model Orchestration:** 7개 Gemini 모델 폴백, 모델별 스로틀/쿨다운 및 로테이션으로 무료 티어 한도 내 24시간 무중단 운영
- **2-Stage Memory & Dedup:** SQLite URL 정규화(1차) + 최근 12시간 발행 컨텍스트 기반 LLM 의미론적 중복/업데이트 판정(2차)
- **Deterministic Guardrails:** 사전 키워드 필터(`prefilter.py`), 국가 오분류 강제 보정(`country.py`), 한자/가나 잔존 차단(`lang.py`), 인명 변조 방지 프롬프트 가드(`prompts_ko.py`)
- **Serverless GitOps Ops:** GitHub Actions 5.5시간 자가 체이닝(`workflow_dispatch`), Git 기반 상태 영속화(`botstate.sqlite3`), GitHub Pages 모니터링 및 1-Click 롤백

## Requirements

- Python 3 (asyncio)
- Google Gemini API 키 (무료 티어)
- Telegram 봇 토큰
- SQLite (`botstate.sqlite3`)

## Install

1. 텔레그램 채널 생성, @BotFather로 봇 생성, 봇을 채널 관리자로 추가
2. `.env.example`를 `.env`로 복사하고 토큰 입력
3. 설치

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

- 나머지 옵션(`--purge`, `--resort`, `--reroute`, `--answer` 등)은 `HANDOFF.md` 로컬 실행 및 진단 참고.

백필:

```bash
python main.py --since 2026-08-16 --dry-run   # 발행 없이 대상 확인
python main.py --since 2026-08-16             # 실제 발행
```

- 지정 날짜 00:00 KST 이후 기사만 시간순으로 발행함.
- 발행일 없는 소스(거래소 공지 등)는 제외. 과거 공지가 끝없이 들어오기 때문.
- 블록미디어는 RSS가 최신 10건만 줘서 공개 사이트맵으로 당일분 채움.

## Pipeline

```
[수집] Binance/Upbit 공지 API + RSS(블록미디어, 금융위, CoinDesk 등)
   |
[중복제거] SQLite (소스+URL 해시)
   |
[요약] Gemini API -> JSON (헤드라인/요약 bullet/펭귄 코멘트/중요도/국내/해외 분류)
   |
[필터] importance < MIN_IMPORTANCE 이면 스킵
   |
[발행] Telegram Bot API sendMessage (HTML + blockquote)
```

- 사전 필터, 탭 라우팅, 긴급 레인 등 세부 흐름은 `HANDOFF.md` 동작 구조 및 주요 모듈 참고.

## Structure

```
crypto-news-bot/
├── main.py                 # 진입점. 모드 분기, 수집/요약/발행 루프
├── config.py               # .env, RSS/규제/긴급 소스 목록
├── models.py               # NewsItem
├── store.py                # SQLite (seen / published / seen_urls / digest_log)
├── prompts.py              # 진입점만. 내용은 prompts_ko.py
├── prompts_ko.py           # 채널 스타일, 분류 기준, 중복 판정 프롬프트
├── summarizer.py           # Gemini 호출, 모델별 스로틀/쿨다운/폴백
├── publisher.py            # 렌더링, 탭 라우팅, 해시태그, 발행
├── prefilter.py            # 종합지 비크립토 기사 제거
├── eventdup.py             # 같은 사건 중복 발행 방지
├── urgent.py               # 긴급 레인 (지표, FOMC, 잭슨홀)
├── topics.py               # 텔레그램 탭 생성/캐시
├── country.py              # 나라 오분류 보정
├── lang.py                 # 가나/한자 잔존 보정
├── glossary.py             # 고유명사 표기 통일
├── i18n.py                 # 발행문 고정 문구
├── digest.py               # 시간별 다이제스트, 총괄 브리핑
├── search.py               # 발행 이력 검색 (자료검색 탭)
├── assistant.py            # 자료검색 1:1 질의응답
├── purge.py                # 비크립토 발행글 정리
├── resort.py               # 발행 순서 재정렬
├── reroute.py              # 탭 재분류
├── setup_topics.py         # 탭 최초 생성 (1회)
├── tg_login.py             # Telethon 최초 로그인 (1회, 로컬)
├── test_publish.py         # 테스트 발행
├── collectors/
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
│   └── build_docs.py       # 인수인계 문서 -> docs/handoff.json
├── docs/                   # GitHub Pages 상태판 (에이전트가 갱신)
├── tools/                  # 측정/평가 스크립트 (운영 루프와 무관)
├── tests/
│   └── ko_snapshot.py      # 한국어판 출력 지문 비교
├── .github/workflows/
│   ├── bot.yml             # 24시간 루프
│   └── rollback.yml        # 버전 되돌리기
├── topics.json             # 탭 thread_id 캐시
├── botstate.sqlite3        # 발행 이력 (에이전트가 커밋)
├── HANDOFF.md              # 인수인계
├── RULES.md                # 발행 규칙
├── START_HERE.md           # 처음 읽을 문서
└── PENDING.md              # 대기 작업
```

## Note

### 설정

- 스타일/페르소나: `prompts_ko.py`의 SYSTEM_PROMPT (이모지 규칙, 코멘트 톤, bullet 개수 등)
- 소스 추가: RSS는 `config.py`의 `rss_sources`에 한 줄. API형은 `collectors/`에 모듈 추가 후 `main.py` 루프에 연결.
- 발행 임계값: `.env`의 `MIN_IMPORTANCE` (기본 3). 낮추면 공지까지 다 나가고 높이면 대형 뉴스만 나감.
- 메시지 포맷: `publisher.py`의 `render()`

### GitHub Actions

- 맥 꺼도 10분마다 돌아감. `.github/workflows/bot.yml` 참고.

1. GitHub에 빈 리포 생성. public 권장 (private는 무료 2,000분/월이라 10분 주기면 초과)
2. 푸시. `.gitignore`가 `.env`, 세션 파일을 빼서 비밀정보는 안 올라감
3. Settings -> Secrets and variables -> Actions에 등록
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHANNEL_ID` (그룹이면 `-100`으로 시작하는 숫자 id)
   - `GEMINI_API_KEY`
4. Actions -> crypto-news-bot -> Run workflow로 1회 수동 실행해서 확인

- `main.py --once`로 1회 돌고 종료함.
- `botstate.sqlite3`를 리포에 커밋해서 다음 실행 때 중복 발행 막음.
- `concurrency`로 동시 실행 막음 (상태 경합).
- Telethon 채널 수집은 클라우드에서 꺼짐. 세션 파일이 개인 계정 권한이라 리포에 못 올림.
- GitHub cron은 부하에 따라 몇 분씩 밀림 (무료 티어).

### VPS (systemd)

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

### 주의

- 저작권: 전문 복제 없이 요약 + 원문 링크만 씀. 현재 구조가 그렇게 돼 있음.
- Binance/Upbit 공지 API는 비공식 엔드포인트. 스키마 변경, 차단 가능성 있음. 실패하면 스킵.
- 코멘트가 투자 권유로 읽히지 않게 프롬프트에 가드 넣어둠. 공개 운영 시 채널 소개에 면책 문구 넣을 것.

### TODO

- X(트위터) 모니터링. 공식 API Basic tier(유료) 필요. `collectors/x.py`로 특정 계정 폴링
- 타 텔레그램 채널을 Telethon으로 구독해서 소스로 사용
- RSS summary가 빈약한 소스는 본문 크롤링(trafilatura)해서 `body`에 넣기
- 원문 og:image를 sendPhoto로 같이 발행
- 하루치 발행분을 모아 아침 브리핑 1건
