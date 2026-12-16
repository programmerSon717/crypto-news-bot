# crypto-news-bot 인수인계 문서

> 새로 작업을 이어받는 경우 이 파일을 끝까지 읽을 것. 여기 없는 맥락은 따로 없음.
> 최종 갱신: 2026-09-03
>
> 연결 정보(봇 토큰, chat_id, 계정)는 `HANDOFF.local.md` 에 있음. gitignore 처리된 로컬 전용 파일.
> 공개 상태판: https://programmerson717.github.io/crypto-news-bot/
>
> 이 리포는 한국어판이다. 영문판은 `programmerSon717/crypto-news-bot-en` 으로 갈라져
> 나갔고 코드를 공유하지 않는다. 로직을 고칠 때는 반대편도 같이 볼 것(0-1절).
> 전체 구성은 상위 폴더의 `START_HERE.md` 를 먼저 읽을 것.

---

## 0. 지금 상태 (2026-08-30)

봇은 정상 가동 중. GitHub Actions 에서 5시간 30분짜리 루프가 돌면서
전체 스윕 20분, 긴급 레인 5분 주기로 수집/발행한다. 맥을 꺼도 상관없음.

| 항목 | 상태 |
|---|---|
| 텔레그램 봇 | `@CryptoNewsKing_bot` (2026-08-27 교체) |
| 그룹 | CryptoNews, 탭 16개 |
| 클라우드 | GitHub Actions 자체 체인(WORKFLOW_PAT)으로 24시간 |
| 요약 엔진 | Gemini 무료, 모델 7개 폴백 |
| 상태판 | GitHub Pages, 폴링마다 자동 갱신 |
| 되돌리기 | 상태판에서 버튼으로 이전 버전 배포 (9-1) |
| 영문판 | 별도 리포로 분리 (0-1) |
| 잔디 | 총괄 브리핑 회차만 사람 이름으로 커밋 (0-2) |
| 누적 발행 | 약 1,960건 (8/17 시작) |

### 지금 손대기 전에 알아야 할 것

1. `RULES.md` 를 먼저 읽을 것. 사용자가 반복해서 지시한 규칙이 정리돼 있음.
2. 사용자가 "로직을 함부로 건드리지 말라"고 여러 번 말했음. 요청받은 범위만 고치고,
   개선점이 보이면 코드는 그대로 두고 말로 보고해서 승인을 받을 것.
3. 텔레그램 쪽(발행 포맷, 탭 구조)은 "잘 만들었으니 건드리지 말라"는 지시가 있었음.
4. 코드를 바꾸면 돌고 있는 실행을 취소해야 새 코드로 넘어간다(9절).
5. 푸시는 자주 하지 말 것. 푸시마다 새 실행이 생겨 서로 취소하고, 돌고 있던 실행은
   옛 코드에 묶인다. 30분에 7번 푸시해서 폴링이 밀린 적이 있음.
   여러 개를 고칠 때는 모아서 한 번에 푸시한다.
6. "발행이 멈춘 것 같다"는 신고가 오면 9절 진단 순서대로 볼 것. 대개는 고장이 아니라
   새벽 시간대라 처리할 뉴스가 없는 경우임.

### 0-1. 영문판은 별도 리포 (로직 수정 시 양쪽 확인)

2026-08-30 에 영문판(`crypto-news-bot-en`)을 리포 단위로 분리했다. 같은 리포에서
`LOCALE` 로 나누는 방식도 만들어서 검사까지 통과했지만, 사용자가 한국어판은 절대
건드리지 말라고 해서 파일이 겹칠 여지 자체를 없앴다.

대신 감수해야 하는 부분이 있다. 발행 로직, 수집기, 요약기 수정은 언어와 무관해서
대부분 양쪽에 다 들어가야 한다. 실제로 로직 커밋이 하루 4건 정도였음.
한쪽만 고치면 두 판이 모르는 사이에 달라진다.

두 판이 다른 부분은 네 군데뿐.

```
prompts_ko.py  ↔  prompts.py     프롬프트(분류 기준·중복 판정·말투)
i18n / topics                    탭 표시 이름과 고정 문구
분류 키                          한국어판은 "이슈"·"거래소이슈", 영문판은 "Main Issue"·"Exchange Issue"
시각 표기                        한국어판 KST, 영문판 미 동부시간 12시간제
```

나머지는 같은 코드다. `main.py`, `country.py`, `summarizer.py`, `store.py`,
수집기 전부. 여기를 고쳤으면 반대편 리포에도 같은 수정을 넣어야 함.

> 이미 갈라진 것 하나: 영문판에는 `summarizer.MODEL_RPM` 표가 있고 한국어판에는 없다.
> 분당 한도가 계열마다 다른데(Flash Lite 15, 풀 Flash 5) 양쪽 다 12 를 쓰고 있었음.
> 영문판은 과거분 이관 속도 때문에 먼저 고쳤다. 한국어판은 429 가 자주 나지만 다른 모델로
> 넘어가서 발행이 끊기지는 않아 그대로 둠. 넣을지는 사용자 승인 필요.

### 0-2. 커밋 신원 (총괄 브리핑 회차만 사람 이름)

GitHub 기여 그래프(잔디)는 커밋 작성자 이메일이 계정에 등록된 주소와 같을 때만 찍힌다.

```
총괄 브리핑이 나간 회차   programmerSon717 <73008892+programmerSon717@users.noreply.github.com>
                        "digest: 09-03 20시 브리핑 [skip ci]"        하루 6건 안팎
그 외 폴링              github-actions[bot]
                        "chore: 발행 이력 갱신 [skip ci]"            하루 70여 건
```

폴링 커밋까지 사람 이름으로 하면 하루 70여 건이 쌓여서 실제 작업 커밋이 묻힌다.
판정은 다이제스트 실행 전후로 `digest_log` 의 `overview` 행 수를 비교해서 한다
(`tools/overview_count.py`). 로그 문구를 grep 하는 방식은 문구가 바뀌면 티 안 나게 깨짐.

noreply 주소를 쓰는 이유: 리포가 public 이라 실제 gmail 을 커밋에 넣으면 모든
커밋에서 그대로 공개된다. 사용자 계정에서도 그 주소는 Private 로 설정돼 있음.

상태판에 잔디 패널이 있다. 아이소메트릭 블록으로 기여를 쌓아서 보여주고, 위에
다음 심기(커밋)까지 카운트다운이 돈다. 기여 데이터는 브라우저가 외부 API 에서 직접 받아오기 때문에
봇 코드와는 관계없음. 그 API 가 죽어도 발행에는 영향 없음.

---

## 1. 프로젝트 개요

크립토/블록체인 뉴스를 자동 수집해서 AI로 요약/분류한 뒤 텔레그램 그룹의 카테고리 탭에 발행하는 봇.

### 발행 포맷

```
📕 헤드라인

☑️ 한두 문장 상황 요약

📁 주요내용
┃ • 핵심 bullet
┃ • 핵심 bullet

🐧 펭귄 캐릭터의 코멘트 2~4문장

🔁 업데이트          ← 이미 나간 글과 겹치지만 새 내용이 있을 때만
무엇이 겹치고 무엇이 새로운지 한 문장

🕒 2026-08-29 12:06 KST 게시

기사 원문 - 매체명

#탭이름 #주제 #주제
```

### 파이프라인

```
[수집] RSS 42곳 + 거래소(바이낸스·업비트·빗썸) + 국가별 규제 17쿼리
       + 블록미디어 리서치 + 텔레그램 채널(로컬 전용)
   ↓
[사전 필터] 종합지에서 온 크립토 무관 기사를 모델 호출 전에 제거 (prefilter.py)
   ↓
[중복 제거] ① 소스+고유값 해시  ② URL 정규화(seen_urls). 소스가 달라도 같은 기사면 하나
   ↓
[우선순위] 규제·정책 → 일반 → 리서치, 각 단계 안에서는 최신순
   ↓
[요약·분류] Gemini → JSON. 이때 최근 12시간 발행 목록을 같이 보내서
             내용 중복 여부까지 한 번에 판정(추가 호출 0)
   ↓
[필터] relevant=false / importance < 3 / duplicate=true → 스킵
       예외: 거래소이슈 탭, force_category 항목은 중요도 문턱 면제
   ↓
[발행] 텔레그램 sendMessage. category → message_thread_id 로 탭 라우팅
       미국 거시·FOMC·잭슨홀은 이슈 탭에도 미러
```

---

## 2. 현재 상태

| 항목 | 상태 |
|---|---|
| 텔레그램 봇 + 그룹 연동 | O |
| 카테고리 탭 16개 | O (2-1) |
| 요약 엔진 = Gemini 무료 | O, 모델 7개 폴백 |
| 소스 | RSS 42 + 거래소 3 + 규제 17쿼리 + 리서치 |
| 국가별 규제 수집 | △ 수집은 되지만 12시간 창에서 대부분 탈락(10절 1번) |
| 나라 오분류 차단 | O `country.enforce()` |
| 긴급 레인(지표/FOMC/잭슨홀) | O 5분 주기 |
| 거래소이슈 탭 | O 2026-08-29 신설 |
| 공개 상태판 | O GitHub Pages |
| 버전 되돌리기 | O 2026-08-30 신설 (9-1) |
| GitHub Actions 24시간 | O 자체 체인 |
| 트위터 캡처 인사이트 | △ 코드 완성, Telethon 로그인 대기(로컬 전용) |
| 업비트 공지 | X 클라우드에서 403. 빗썸으로 대체 |

### 2-1. 카테고리 (탭)

내부 분류 키와 표시 이름. 라우팅/분류는 키로만 한다. 표시 이름은 바꿔도 되지만
키를 바꾸면 `prompts.py` 분류 기준, `country.py`, `main.normalize_category` 가 전부 어긋남.

| 키 | 표시 이름 | thread |
|---|---|---|
| `국내정책` | 🇰🇷한국정책 | 3 |
| `해외정책` | 🌎해외정책 | 4 |
| `이슈` | 🚨주요이슈 | 5 |
| `US Policy` | 🇺🇸미국정책 | 59 |
| `Japan Policy` | 🇯🇵일본정책 | 60 |
| `Hong Kong Policy` | 🇭🇰홍콩정책 | 61 |
| `Singapore Policy` | 🇸🇬싱가폴정책 | 62 |
| `UAE Policy` | 🇦🇪UAE정책 | 63 |
| `Vietnam Policy` | 🇻🇳베트남정책 | 64 |
| `Korea Rates` | 🇰🇷한국매크로 | 188 |
| `US Rates` | 🇺🇸미국매크로 | 189 |
| `Korea Equities` | 🇰🇷한국증시 | 190 |
| `US Equities` | 🇺🇸미국증시 | 191 |
| `Global Macro` | 🌐글로벌매크로 | 614 |
| `China` | 🇨🇳중국정책 | 615 |
| `거래소이슈` | 🏦거래소이슈 | 1282 |

- 이미 만들어진 탭은 `topics.py` 를 고쳐도 이름이 안 바뀐다. 텔레그램
  `editForumTopic`(`message_thread_id` + `name`)을 따로 호출해야 함.
- `setup_topics.py` 를 다시 돌리면 없는 키만 만든다. 기존 탭은 그대로.
- `거래소이슈`: 상장, 거래지원 종료, 유의종목, 입출금 중단, 마켓 추가, 수수료 정책,
  시스템 장애, 거래소 해킹, 거래소 대상 제재. 거래소 공지는 전부 여기로.
  규제당국이 주체이고 거래소는 대상일 뿐이면 그 나라 정책 탭이 우선.
  이 탭은 중요도 문턱을 적용하지 않음. 입출금 중단 공지는 2~3점이라 문턱을 걸면 탭이 빈다.
- `Global Macro` 에는 미국/한국이 들어가면 안 됨. 미국 거시는 `US Rates`,
  한국은 `Korea Rates`. 다이제스트가 탭 내용을 그대로 요약하기 때문에 라우팅이 틀리면
  요약까지 같이 틀어진다(실제로 글로벌매크로 요약에 잭슨홀이 나왔음).

### 2-2. 트위터 캡처 인사이트

소스 채널(`@enjoymyhobby`)은 트위터 캡처 이미지 + 한 줄 코멘트 형식.
본문이 이미지 안에 있어서 Gemini 비전으로 읽고 배경(📌)/영향(📈)/지켜볼 포인트(🔍)를 만든다.
Telethon 세션이 개인 계정 권한이라 리포에 올릴 수 없어서 로컬 전용이고, 지금은 미인증이라 안 돌고 있음.

### 2-3. 종합지 사전 필터 (`prefilter.py`)

소스에는 크립토 전문지 외에 종합지도 있다(Gulf News, ZDNet Korea, Vietnam News 등).
그 나라 소식을 놓치지 않으려고 넣은 건데, 향수/비자/유모차/풍력발전 기사까지 같이 들어와서
요약 한도를 쓰고 `relevant=false` 로 버려지고 있었다.

그래서 모델 호출 전에 제목 + 본문 앞 600자에서 크립토 관련 단어를 찾고, 없으면 넘긴다. 비용 0.

- `GENERAL_SOURCES` 에 있는 소스만 검사한다. 모르는 소스는 전문지로 취급.
  진짜 크립토 뉴스를 버리는 쪽이 한도 낭비보다 더 나쁘기 때문.
- 긴급 레인(지표/FOMC)은 원래 크립토 단어가 없는 게 정상이라 대상에서 제외.
- 단어는 한국어/영어/중국어/일본어/베트남어를 같이 본다.
- 측정치: 대기 146건 중 40건(27%) 제거, 같은 18건 요약 기준 발행 0건 -> 4건.

### 2-4. 중복 판정 (2단계)

① URL 중복 (`store.normalize_url`, `seen_urls` 테이블)
중복제거 키가 `해시(소스이름+고유값)`이라 같은 기사가 다른 피드로 들어오면 못 잡는다.
URL 을 정규화(스킴/www/끝 슬래시/utm 제거)해서 두 번째 기준으로 쓴다. 요약 전에 거름.

② 내용 부분집합 중복 (프롬프트)
요약 호출에 최근 12시간 발행 목록(최대 10건, `store.recent_for_dedup`)을 같이 보내서
모델이 함께 판정한다. 따로 물어보면 한도를 두 배로 씀.
`duplicate: true` 는 새 정보가 하나도 없을 때만. 수치, 다른 자산의 반응, 새 발언,
진행 상황 변화 중 하나라도 있으면 발행하고, `update_note` 에 무엇이 겹치고 무엇이
새로운지 적어서 본문에 `🔁 업데이트` 로 보여준다.
애매하면 발행한다. 놓치는 게 중복보다 나쁨.

> 아직 못 잡는 것: 같은 사건을 여러 매체가 쓴 별개 기사(URL 도 내용도 다름).
> 사용자가 "손보지 말라"고 해서 그대로 둠.

### 2-5. 한자/일본어 잔존 금지

중국/일본 소스를 번역하면 원문 한자가 섞여 나온다(`鹰派`, `美联储`, `타카派`).
`prompts.py` 에 이걸 위한 절이 따로 있다. 한국어에서 굳어진 한자어(연준/매파/긴축)로 바꾸고,
한국에서 안 쓰는 한자/가나는 한 글자도 남기지 않는다. 고유명사는 한글 표기 + 원문 병기.

### 2-6. 인명 보존 가드

모델이 낯선 이름을 유명인으로 바꿔 쓴 사고가 있었다(케빈 워시 -> 파월).
그래서 `prompts.py` 에 "원문에 없는 이름으로 바꾸지 마라"는 지시가 들어 있음. 빼지 말 것.

---

## 3. 파일 구조

```
crypto-news-bot/
├── main.py                     # 진입점. 모드 분기 + 우선순위 + 중복 + 발행 루프
├── config.py                   # .env 로딩, RSS/규제/긴급 소스 목록
├── models.py                   # NewsItem (force_category·mirror_to·deep 포함)
├── store.py                    # SQLite. seen / published / seen_urls / digest_log
├── prompts.py                  # 채널 스타일, 분류 기준, 중복 판정 (핵심)
├── summarizer.py               # Gemini 호출. 모델별 스로틀·쿨다운·순환·심층 요약
├── publisher.py                # 발행 + 탭 라우팅 + 렌더링 + 해시태그 + 출처 매체명
├── prefilter.py                # 종합지 잡기사를 요약 전에 제거
├── urgent.py                   # 긴급 레인(지표·FOMC·잭슨홀) 5분 주기
├── topics.py                   # 탭 생성/캐시/조회
├── country.py                  # 나라 오분류를 코드로 강제 보정
├── lang.py                     # 가나·한자가 남은 출력을 발행 전에 한국어로 강제
├── digest.py                   # 시간별 다이제스트 + 총괄 브리핑
├── purge.py / resort.py / reroute.py   # 정리·재정렬·재분류 도구
├── collectors/
│   ├── rss.py                  # RSS(재시도 3회, 예외 타입 로깅)
│   ├── binance.py              # 바이낸스 공지
│   ├── upbit.py                # 업비트 공지 (클라우드 403)
│   ├── bithumb.py              # 빗썸 공지. 업비트 대신 사용
│   ├── regulation.py           # 국가별 규제 17쿼리(구글뉴스)
│   ├── coin68.py               # 베트남 정책
│   ├── blockmedia_research.py  # 리서치 카테고리, 이슈 탭 강제
│   ├── tradingeconomics.py     # 지표 발표 기사(스트림 API)
│   ├── te_calendar.py          # 지표 실제/예상/직전 값(캘린더)
│   ├── fed_speech.py           # 연준 연설 본문(speeches.xml + 페이지 본문)
│   ├── telegram_channels.py    # Telethon (로컬 전용)
│   └── tg_web.py               # 공개 채널 웹 미리보기
├── admin/
│   ├── snapshot.py             # 상태를 JSON 으로 수집 + 히스토리 축적
│   └── build_docs.py           # 인수인계를 역할별로 나눠 JSON 생성
├── docs/                       # GitHub Pages 로 서비스되는 공개 상태판
│   ├── index.html              # 상태판
│   ├── handoff.html            # 인수인계(역할별 목차 + 검색)
│   ├── status.json             # 최신 스냅샷
│   └── history.jsonl           # 시점별 기록(최근 3000줄)
├── .github/workflows/bot.yml   # 24시간 클라우드 실행
├── .env                        # 실제 키. 커밋 금지
├── HANDOFF.local.md            # 연결 정보. 커밋 금지
├── RULES.md                    # 사용자가 반복 지시한 규칙
├── topics.json                 # 탭 thread_id 캐시
└── botstate.sqlite3            # 발행 이력
```

---

## 4. 실행 방법

```bash
cd ~/Desktop/HanwhaDAPnews/crypto-news-bot

venv/bin/python main.py --once                 # 전체 스윕 1회
venv/bin/python main.py --once --dry-run       # 발행 없이 진단 (진단은 항상 이걸로)
venv/bin/python main.py --urgent               # 긴급 레인만 1회
venv/bin/python main.py --digest               # 시간별 다이제스트
venv/bin/python main.py --purge --dry-run      # 비크립토 정리
venv/bin/python main.py --reroute --dry-run    # 재분류
venv/bin/python admin/snapshot.py --write      # 상태판 갱신
venv/bin/python admin/build_docs.py            # 인수인계 문서 재생성
```

python 은 반드시 `venv/bin/python` 으로 실행. 시스템 python 에는 의존성이 없음.

> 로컬에서 발행 모드로 돌리지 말 것. 클라우드와 동시에 켜지면 DB 가 따로 놀아서
> 같은 뉴스가 두 번 발행된다. 진단은 `--dry-run` 으로만.
>
> 로컬 드라이런은 클라우드보다 물량이 많게 나온다. 로컬은 업비트가 되고
> 클라우드는 403 이라, 로컬 대기 18건이 클라우드에선 4건인 식. 이걸 모르면
> "대기가 쌓였는데 발행을 안 한다"고 잘못 진단하게 됨.

---

## 5. 클라우드 운영 (GitHub Actions)

```
job 시작 → [전체 스윕 → 이력 커밋 → (긴급 레인 5분마다 ×4)] × 14회 → 5시간 30분 뒤 종료
                                                                  ↓
                                            스스로 다음 실행을 띄운다(workflow_dispatch)
```

체인을 이어가는 건 cron 이 아니라 자체 예약이다. GitHub 무료 티어의 예약 실행은
믿을 수가 없음. hourly 로 걸어도 하루 1~32회로 들쭉날쭉했고, 10시간 동안
예약 이벤트가 통째로 무시된 적도 있다. 반면 `push` 와 `workflow_dispatch` 는 바로 실행된다.

- 루프 마지막에 `WORKFLOW_PAT` 으로 자기 워크플로를 dispatch 한다
- 기본 `GITHUB_TOKEN` 으로는 안 됨(무한 재귀 방지로 GitHub 이 막아둠)
- `WORKFLOW_PAT` = fine-grained PAT, 이 리포만, Actions: Read and write, 만료 없음
- cron(30분)과 `push` 는 체인이 끊겼을 때를 위한 보조 수단

| 설정(리포 Variables 로 덮어쓰기 가능) | 기본값 | 뜻 |
|---|---|---|
| `POLL_INTERVAL_SEC` | 1200 (20분) | 전체 스윕 간격 |
| `URGENT_INTERVAL_SEC` | 300 (5분) | 긴급 레인 간격 |
| `LOOP_SECONDS` | 19800 (5시간 30분) | 루프 가동 시간(job 상한 6시간) |
| `RUN_BUDGET_SEC` | 150 | 폴링 1회 시간 상한. 모델 쉬는 시간(최소 60초)보다 넉넉해야 함 |
| `SUMMARY_CONCURRENCY` | 6 | 동시 요약 수. 스로틀이 모델별로 바뀐 뒤로는 이 값이 처리량을 결정 |
| `MIN_IMPORTANCE` | 3 | 중요도 문턱. 거래소이슈/지표는 면제 |
| `MAX_AGE_HOURS` | 12 | 이보다 오래된 기사는 발행하지 않음 |
| `TE_MIN_IMPORTANCE` | 1 | Trading Economics 지표 기사 중요도 하한 |
| `TE_CAL_MIN_IMPORTANCE` | 2 | 경제 캘린더 중요도 하한(평일 약 10건/일) |
| `MODEL_COOLDOWN_SEC` | 900 | 한도 걸린 모델이 쉬는 기본 시간 |

아래 설정은 되돌리지 말 것.

| 설정 | 이유 |
|---|---|
| `PYTHONUNBUFFERED: 1` | 없으면 로그가 버퍼에 남아 있다가 취소될 때 아무 기록도 안 남음 |
| 폴링마다 `save_state` | 루프 중간에 취소돼도 발행분은 기록돼야 함. 마지막에 한 번만 커밋하면 최대 5시간 반치를 잃는다 |
| `git rebase --abort` 안전장치 | rebase 가 멈추면 `.git` 이 rebase 상태로 남아서 이후 회차 커밋이 전부 실패함 |
| 발행 단계 별도 시계 | 요약이 예산을 넘겨 끝나면 발행 루프가 바로 시간 초과가 나서 요약에 쓴 한도가 통째로 날아간다(측정: 유효 18건 -> 발행 0건) |

한계: 업비트 공지는 클라우드에서 403(데이터센터 IP 차단). 빗썸으로 대체함.

### 5-1. 긴급 레인 (`urgent.py`)

지표 발표, FOMC, 잭슨홀은 20분 늦으면 의미가 없다. 실제로 워시 의장 잭슨홀 연설이
전체 스윕에서 안 잡혔음. 그래서 소스를 좁혀서 5분 주기로 따로 돌린다(`main.py --urgent`).

경로는 네 가지.

① 지표 숫자: `collectors/te_calendar.py`
캘린더 페이지 `ko.tradingeconomics.com/calendar` 를 파싱해서 실제/예상/직전 값을 그대로 전달.
- 시각은 UTC. 확인 근거: 캐나다 GDP 가 캘린더 `12:30 PM`, 스트림 API `12:38 UTC`,
  실제 발표 08:30 ET = 12:30 UTC. 이 전제가 틀리면 판정이 전부 어긋남.
- HTML 주의: 국가 칸에 표가 중첩돼 있어서 단순한 `<tr>...</tr>` 매칭은 첫 `</tr>` 에서 끊긴다.
  `data-id` 로 블록을 자르고 중첩 `<table>` 을 지운 뒤 읽는다.
  컬럼 순서 `[시각, (국가), 지표명, 실제, 이전, 예측치, 예상]`. `®`(개정)는 떼어낸다.
- 지난 이벤트는 뒤늦게 올리지 않는다. 발표 후 `TE_CAL_FRESH_MIN`(45분) 이내만.
  그래서 평소에는 0건이 정상.

② 지표 기사: `collectors/tradingeconomics.py`
스트림 API(`/ws/stream.ashx`)가 `category`, `country`, `importance` 를 구조화해서 준다.
- `size` 는 100 이하만 받음(150 이상은 `Size is not valid`)
- 지표 페이지 주소는 발표마다 같아서 `?i={ID}` 를 붙인다. 안 붙이면 다음 달 발표가 URL
  중복제거에 걸림.

③ 연준 연설: `collectors/fed_speech.py`
- `press_all.xml` 에는 연설이 없다. 연설 전용 피드는 `speeches.xml`.
  이걸 몰라서 잭슨홀 연설 원문이 한동안 봇에 들어오지 않았음.
- RSS description 이 176자(장소 안내)밖에 없어서 연설문 페이지 본문을 직접 받는다.
- `BODY_LIMIT` 18000. 6000 으로 잘랐을 때는 앞부분(인사, AI)만 들어가고 물가/금리 판단이
  통째로 빠졌다. 연준 연설은 뒤로 갈수록 핵심이 나옴.

④ 정책 이벤트: 제목 정규식
- 제목만 본다. 본문까지 보면 지나가듯 언급된 것까지 걸림.
- 대상: CPI, PCE, PPI, 고용/노동시장, PMI, GDP, FOMC/매파/긴축,
  유동성(신용스프레드/대출기준/자금조달), 잭슨홀, 트럼프
- 트럼프는 주제어와 같이 있을 때만. `트럼프+크립토/연준/금리/증시` 는 잡고
  `트럼프+관세` 는 버린다. 안 그러면 정치 기사로 탭이 도배됨.
- 단순 단어 매칭으로는 빠지는 게 있다: `연준 선호 인플레이션 지표`(PCE인데 PCE 없음),
  `체코 경제, 2분기 0.4% 성장`(GDP인데 성장률 아님). 그래서 정규식으로 잡는다.

공통
- 탭은 나라별로 고정: 미국 건은 `US Rates`, 그 외는 `Global Macro`. 연준 연설은 항상 `US Rates`.
- FOMC, 미국 거시, 잭슨홀은 `mirror_to="이슈"` 로 이슈 탭에도 한 번 더 올린다.
  렌더된 본문을 재사용하므로 모델은 한 번만 호출.
- `prompts.py` 에 예외가 있다. 힌트가 `지표:`/`긴급:` 이면 크립토를 직접 언급하지 않아도
  `relevant: true`. 이게 없으면 모델이 거시지표를 크립토 무관으로 버림(12건 중 6건 탈락).

### 5-2. 심층 요약 (FOMC, 연준 연설, 잭슨홀)

시장이 문장 하나하나까지 따지는 건은 bullet 3~6개로는 안 담긴다.
`prompts.BRIEFING_SYSTEM_PROMPT` + `summarizer.summarize_briefing()` 경로를 쓴다.
항목이 `NewsItem.deep = True` 면 이 경로로 간다.
bullet 10~16개, 논점마다 번호, 수치는 하위 항목(`  · `), 마지막은 '핵심 메시지'.
말투와 JSON 스키마는 기존과 같음. 테스트(워시 잭슨홀): bullet 23개, PCE 3.7%,
6개월 4.1%, 실업률 4.1%, Capex 9%, S&P500 +20% 가 그대로 잡혔다.

---

## 6. 무료 한도 (가장 큰 제약)

한도는 모델별로, 그리고 분당/일일이 각각 따로 걸린다. 그래서 모델을 늘리면
하루 처리량도 그만큼 늘어남.

```
quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier      (일일)
quotaId: GenerateRequestsPerMinutePerProjectPerModel-FreeTier   (분당, 값 15)
```

| 모델 | 일일 한도 | 비고 |
|---|---|---|
| `gemini-3.1-flash-lite` | 500건 | 주 모델 |
| `gemini-3.6-flash` | ? | 최신 full flash, 품질 최상 |
| `gemini-flash-lite-latest` | ? | 주 모델과 한도가 분리돼 있음(확인함) |
| `gemini-3.5-flash-lite` | ? | 안정적 |
| `gemini-3.7-flash` / `3.5-flash` / `3-flash-preview` | 각 20건 | 예비 |

- 한도 값은 다 써봐야 알 수 있다. 429 응답의 `quotaValue` 에 들어 있음.
- 리셋은 태평양 자정 = 16:00 KST.
- 안 넣은 모델: `gemini-3.1-flash-lite-preview`(주 모델과 한도 공유),
  `gemma-4-*`(계열이 다르고 같은 계열 모델이 빈 응답), `gemini-2.5-*`(퇴역).
- 스로틀은 모델별. 예전엔 전역 하나(분당 12건)라서 모델을 7개로 늘려도
  처리량이 그대로였다. 시작 모델도 호출마다 돌려가며 부하를 나눈다(`_rotate`).
- 한도에 걸린 모델을 영구 제외하면 안 됨. 예전엔 프로세스가 끝날 때까지
  제외했는데, 5시간 30분 루프에서는 새벽에 한 번 난 오류로 아침 내내 요약이 멈췄다
  (08:07 이후 3시간 발행 0, 수집만 +50).
  구글 오류는 `quotaId` 가 PerDay 인데도 `retryDelay` 가 26초인 경우가 있음.
  '오늘은 끝'이 아니라 '잠시 후 재시도'라는 뜻. `MODEL_COOLDOWN_SEC` 만큼 쉬고 다시 시도한다.
- 한도를 더 늘리려면 같은 계정에서 새 프로젝트를 만들어 키를 발급받으면 된다.
  한도가 프로젝트 단위라 통째로 늘어나고, 이것도 무료.
  다른 구글 계정을 새로 만드는 건 약관 위반 소지가 있어서 권하지 않음.

---

## 7. 주요 결정과 이유 (재논의 방지용)

| 결정 | 이유 |
|---|---|
| 채널 -> 그룹 | 텔레그램 Topics(탭)는 슈퍼그룹 전용 |
| Claude API -> Gemini 무료 | 비용 0원 요구. 포맷/품질 유지됨 |
| 주 모델 `gemini-3.1-flash-lite` | 무료 일일 500건이라 상시 운영 가능한 유일한 모델. 이 순서를 되돌리지 말 것 |
| 리포 public | private 는 Actions 무료 2,000분/월 초과. public 은 무제한 |
| 2025-01 전체 백필 거부 | 10만 건 이상. 한도/도배/저작권 문제 |
| X(트위터) 직접 수집 제외 | 무료 크롤링 차단, 공식 API 월 $200+. 캡처 채널을 비전으로 읽는 방식으로 대체 |
| 봇 교체 (`@CryptoNewsKing_bot`) | 텔레그램은 봇 username 변경을 지원하지 않음. 새 봇을 만들어 토큰을 바꾸는 방법뿐 |
| 상태판을 GitHub Pages 로 | Claude 아티팩트는 만든 사람 계정에 묶여서 다른 사람은 못 연다(실제로 404). 같은 출처 JSON 이라 CSP 제약도 없음 |
| 별도 DB(Mongo) 미사용 | 리포가 public 이라 히스토리를 리포에 쌓으면 자격증명 없이 누구나 읽을 수 있음. DB 는 고장 지점만 늘어남 |
| 업비트 우회 포기 | 사용자가 "상장 여부는 안 중요하다"고 판단. 빗썸으로 대체 |

---

## 8. 함정 / 주의사항

1. `post-sitemap.xml`(번호 없음)은 2018년치. 번호가 클수록 최신.
2. Telethon `start()` 는 미인증이면 stdin 입력을 무한정 기다린다.
   `connect()` + `is_user_authorized()` 로 바꿨음. 이 패턴은 되돌리지 말 것.
3. `tg_login.py` 는 실제 터미널(TTY)이 필요하다. 에이전트 bash 로 돌리면 `EOFError`.
4. Gemini 가 JSON 앞뒤에 설명을 붙일 때가 있어서 `_extract_json()` 이 객체만 뽑는다.
5. 한도 걸린 모델을 영구 제외하지 말 것(6절).
6. `store.mark_seen()` 은 발행 전에 호출된다. 프로세스가 중간에 죽으면 그 항목은
   발행 없이 유실됨. 그래서 시간 예산은 항목을 처리하기 전에 끊는다.
7. 시간 예산은 요약 단계에도 걸어야 한다. 발행 루프에만 걸면 소용없음(병목은 요약).
   그리고 발행 단계에는 별도 시계를 줘야 함. 안 그러면 요약이 예산을 다 써서
   발행이 0건이 된다.
8. 요약하지 못한 항목을 `mark_seen` 하면 안 됨. '요약 실패'와 '시간/한도 부족으로
   손대지 않음'은 다른 상태다. 후자는 `main.SKIPPED` 로 구분해서 다음 실행으로 넘긴다.
9. 커밋 메시지에 건너뛰기 표시(대괄호 skip ci)를 언급만 해도 푸시가 무시된다.
   GitHub 이 메시지 전체에서 그 문자열을 찾기 때문. 설명은 코드 주석이나 이 문서에 적을 것.
10. RSS 실패 로그에는 예외 타입을 남겨야 한다. httpx 연결 오류는 메시지가 비어 있어서
    `fetch 실패: ` 만 찍힘. 이것 때문에 살아 있는 피드를 죽은 피드로 잘못 판단한 적이 있음.
11. 블록미디어 리서치 글은 일반 `/feed` 에도 올라온다. 그래서 중복제거 키를 공유하게 했음.
12. 로컬 상시 실행과 클라우드를 동시에 켜면 중복 발행된다.
13. `git pull --rebase -X ours` 로 DB 를 덮어쓰지 말 것. 탭 이동 기록이 날아가서
    텔레그램에서는 옮겨졌는데 DB 는 옛 분류를 가리키는 상태가 됐었다.
14. zsh 는 기본적으로 단어 분리를 하지 않는다. `set -- $VAR` 가 안 쪼개져서 API 호출이
    깨진 적이 있음. 값은 하나씩 꺼내서 쓸 것. 커밋 메시지에 큰따옴표가 들어가도 깨지므로
    `git commit -F -` 에 heredoc 으로 넘길 것.
15. `ast.parse` 만으로 검증하지 말 것. 문법은 맞아도 함수가 엉뚱한 위치에 들어갈 수 있다.
    실제로 `deep` 분기를 동기 함수에 넣어서 `await outside async function` 이 났고,
    `main.py` import 자체가 실패해서 클라우드 폴링이 전부 죽었다(루프의 `|| echo` 가드
    때문에 겉으로는 정상처럼 보였음). 푸시 전에 `import` 까지 꼭 확인할 것.
16. `--once` 에 `--dry-run` 이 제대로 전달되는지 확인할 것. 한때 무시돼서 진단이 실제 발행으로
    이어졌다(메시지 1240을 지우고 DB 를 되돌려야 했음).
17. 마크다운 렌더러에서 백틱으로 시작하는 줄 주의. 인수인계 페이지의 자체
    렌더러가 그런 줄에서 무한 루프에 빠져 브라우저가 멈췄다. 모든 분기가 `i` 를
    증가시키도록 고치고 반복 상한을 걸었음.

---

## 9. 배포/운영 절차

코드를 바꾸면 돌고 있는 실행을 취소해야 새 코드로 넘어간다. 실행은 시작 시점 코드로
checkout 돼서 5시간 30분 동안 돈다. 취소하면 대기 중이던 실행이 바로 이어받음.
취소해도 `if: always()` 덕분에 발행 이력은 저장된다.

```bash
# 맥 키체인의 git 자격증명(gho_ 토큰)으로 GitHub API 호출
TOKEN=$(printf 'protocol=https\nhost=github.com\n\n' | git credential fill | sed -n 's/^password=//p')
ID=$(curl -s "https://api.github.com/repos/programmerSon717/crypto-news-bot/actions/workflows/bot.yml/runs?per_page=8" \
  -H "Accept: application/vnd.github+json" | python3 -c "
import json,sys
for r in json.load(sys.stdin)['workflow_runs']:
    if r['status']=='in_progress': print(r['id']); break")
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.github+json" \
  "https://api.github.com/repos/programmerSon717/crypto-news-bot/actions/runs/${ID}/cancel"
```

### "발행이 멈춘 것 같다" 진단 순서

대부분은 고장이 아니다. 아래 순서대로 확인하고, 확인 전에는 코드를 고치지 말 것.

```bash
# ① 폴링이 도는지 확인. 20분 간격이면 정상
git fetch -q origin && git log origin/main --format='%ci|%s' -10 | grep '발행 이력'

# ② 마지막 발행 시각 확인 (클라우드 DB 를 받아서 봄)
git show origin/main:botstate.sqlite3 > /tmp/s.db

# ③ 모델 한도가 남았는지. 7개 중 몇 개가 살아 있는지 직접 호출해 본다

# ④ 처리할 뉴스가 실제로 있는지. 반드시 --dry-run
venv/bin/python main.py --once --dry-run
```

- 커밋은 계속 올라오는데 발행이 0인 상태가 정상일 수 있다. 상태판 파일(`docs/`)이 폴링마다
  바뀌어서 커밋은 계속 나가기 때문. "폴링이 밀린다"와 "발행이 멈췄다"는 다른 문제임.
- 새벽(KST 02~08시)에는 발행 0건이 정상. 미국 장은 닫히고 아시아는 아직 안 열린
  시간대라 뉴스 자체가 없다. 예: 08-30 04:20 기준 클라우드가 볼 수 있는 대기 물량이
  4건(전부 중요도 3 이하)뿐이었음.
- 실행 목록의 `cancelled` 는 실패가 아니다. 루프가 도는 동안 들어온 예약이
  대기열에서 밀려난 것.
- 진행 중인 실행의 로그는 받을 수 없음(`BlobNotFound`). 끝나야 열린다.

### 9-1. 어드민에서 버전 되돌리기

상태판(`docs/index.html`)의 버전 되돌리기 패널에서 ⏪ 버튼이나 목록의 `적용`
버튼을 누르면 `.github/workflows/rollback.yml` 이 돌면서 그 버전으로 배포된다.

```
버튼 → rollback.yml → ① 도는 봇 루프 취소
                      ② 작업트리를 대상 커밋과 동일하게(보존 목록 제외)
                      ③ main 에 커밋·푸시 → push 트리거로 봇이 새로 뜬다
```

되돌리는 건 봇 로직뿐이고, 아래 항목은 되돌리지 않는다.
`rollback.yml` 의 보존 목록과 `admin/snapshot.py` 의 `PRESERVED` 는 항상 같아야 함.

| 보존 | 되돌리면 생기는 일 |
|---|---|
| `botstate.sqlite3` | 이미 발행한 뉴스를 처음부터 다시 발행함 |
| `topics.json` | 탭 thread_id 캐시가 사라져서 텔레그램에 탭이 중복 생성됨 |
| `docs/`, `admin/` | 되돌리기 버튼 자체가 사라져서 다시 최신으로 갈 수 없음 |
| `HANDOFF.md`, `RULES.md` | 쌓아 둔 문서가 날아감 |
| `rollback.yml` | 자기 자신을 지우면 다시 호출할 수 없음 |

- 되돌린 결과도 main 위의 새 커밋이다. 이력이 앞으로만 쌓이기 때문에 되돌린 뒤
  다시 최신으로 돌아오는 것도 같은 버튼으로 된다(`git reset --hard` 를 안 쓰는 이유).
- 워크플로 `concurrency` 그룹은 봇과 달라야 한다(`rollback`). 같으면 5시간 30분짜리
  루프 뒤에 줄을 서게 돼서 급할 때 몇 시간을 기다려야 함.
- 대상 커밋은 main 의 조상만 허용(`git merge-base --is-ancestor`). 안 그러면
  상태판 주소를 아는 사람이 아무 코드나 배포할 수 있다.
- 버전 목록은 `admin/snapshot.py` 의 `collect_versions()` 가 만든다. 보존 경로만
  바꾼 커밋은 목록에서 뺀다. 되돌려도 봇 동작이 안 바뀌어서 '적용'이 의미 없기 때문.
- 토큰은 리포에 없음. 상태판이 public 이라 넣으면 누구나 읽을 수 있다. 브라우저
  `localStorage` 에만 저장(🔑 버튼). fine-grained PAT, 이 리포만, Actions: Read and write.
  토큰이 없으면 목록은 보이지만 되돌리기는 안 됨.

### 백업

- `~/Desktop/HanwhaDAPnews/backups/2026-08-27_pre-bot-swap/`: 봇 교체 직전 전체 사본
  (`.env`, 세션, DB, `.git` 포함, `RESTORE.md` 와 체크섬 동봉)
- git 태그 `verified-2026-08-28-newbot`: 새 봇 검증 완료 시점
- 로컬 폴더만 되돌리면 반쪽짜리다. GitHub Actions 시크릿(`TELEGRAM_BOT_TOKEN`)도
  같이 되돌려야 클라우드가 옛 봇으로 돌아감.

---

## 10. 남은 일 / 진행 중인 논의

### 지금 남은 것

1. 영문판 `WORKFLOW_PAT` (현재 유일하게 급한 건). 상위 `START_HERE.md` 3절 참고.
   영문 리포에 이 시크릿이 없어서 자체 체인이 끊기고, cron 공백이 그대로 정지로 이어진다.
   2026-09-03 에 실제로 3시간 넘게 멈췄음. 사용자가 PAT 을 만들어 줘야 함.

2. 모델별 분당 한도(`MODEL_RPM`)를 한국어판에도 넣을지. 0-1절 참고. 승인 대기.

3. 참고 이미지에 있던 언어별 도넛 차트, 활동 레이더 차트. 잔디만 만들었고 사용자가 준
   참고 이미지에는 차트가 두 개 더 있었다. 지금 쓰는 기여 API 로는 그 데이터가 안 나와서
   다른 방법을 찾아야 함. 요청이 오면 진행.

### 사용자가 "손보지 말라"고 명시한 것

- 같은 사건을 여러 매체가 쓴 별개 기사(URL 도 내용도 다름)의 중복
- 업비트 클라우드 403 우회
- 과거에 잘못 붙은 해시태그의 소급 수정

### 보고했으나 지시 대기 중

- 거래소이슈 탭에서 "완료/종료"된 지난 공지 필터링.
  `업비트 헤데라(HBAR) 입출금 중단 및 재개 완료`, `엑스알피 트레이딩 이벤트 종료`
  같은 중요도 1 항목이 탭 면제 때문에 발행 대상이 된다. 이미 끝난 일이라 의미 없음.
  지금은 업비트가 클라우드에서 막혀 있어서 드러나지 않지만 빗썸 공지에도 같은 케이스가 있다.
- 바이빗/OKX 공지 추가(API 는 열려 있지만 대부분 판촉 공지라 상장/폐지만 골라야 함)
- `CryptoBriefing 규제` 피드가 가끔 Cloudflare 에 막힘(재시도로 완화됨)

### 거래소 API 접근성 확인 결과 (2026-08-29)

```
빗썸 200 · 바이빗 200 · OKX 200 · 바이낸스 200 · 코빗 503 · 코인베이스 403 · 업비트 403(클라우드)
```

---

## 11. 커스터마이징 포인트

- 채널 톤/이모지/펭귄 코멘트: `prompts.py` 의 `SYSTEM_PROMPT`
- 심층 요약 스타일: `prompts.py` 의 `BRIEFING_SYSTEM_PROMPT`
- 카테고리 분류 기준: `prompts.py` 의 "카테고리 분류 기준" 절
- 중복 판정 기준: `prompts.py` 의 "이미 발행된 글과 비교" 절
- 발행 임계값: `.env` 의 `MIN_IMPORTANCE`
- 소스 추가: `config.py` 의 `rss_sources` 에 `(이름, URL, 힌트)` 한 줄.
  종합지면 `prefilter.GENERAL_SOURCES` 에도 넣어야 잡기사가 안 들어옴
- 탭 추가: `topics.py` 의 `CATEGORIES` + `prompts.py` 분류 기준 -> `setup_topics.py`.
  `main.normalize_category` 에 별칭도 추가할 것(모델이 "거래소 이슈"처럼 띄어 쓰는 경우가 있음)
- 메시지 레이아웃: `publisher.py` 의 `render()`
- 하단 출처 표기: `publisher.py` 의 `_source_line()` + `source_label()`
  (`규제:미국(Bloomberg.com)` -> `Bloomberg.com` 으로 정리)
- 해시태그: 첫 태그는 탭 이름을 코드에서 직접 붙인다(`publisher._tab_tag`).
  모델에 맡기면 탭과 다른 값을 내놓는다(실제로 `#US_Rates` 가 발행됐음).
  나머지는 주제 태그만. 매체명, 인명 같은 건 넣지 않음
- 두 탭 동시 발행: `NewsItem.mirror_to`. `published.mirror_ids` 에 사본 id 를 남긴다.
  `--purge` 는 사본도 지우고 `--resort` 는 건드리지 않음

---

## 12. 검증된 RSS 소스

- 국내: 블록미디어, 토큰포스트, 블록체인투데이, 금융위원회 보도자료, ZDNet Korea
- 미국: CoinDesk, The Block, Decrypt, The Defiant, Protos, Bitcoin.com, CryptoSlate,
  Cointelegraph, DL News, 로이터(크립토/규제), SEC/CFTC/연준 보도자료
- 일본: CoinPost, あたらしい経済, NADA NEWS, CoinChoice
- 중국: PANews, ChainCatcher / 홍콩: MetaEra, SCMP
- 싱가포르: Business Times, Straits Times, FinTech News SG, Tech in Asia
- UAE: Gulf News, Arabian Business, Economy Middle East, FinTech News ME
- 베트남: Vietnam News, VnExpress / 아시아: Forkast
- 규제 전문: CryptoSlate 규제, CryptoBriefing 규제, Blockworks 정책, Cointelegraph 규제

> 제외: 디센터(404), 코인데스크코리아(빈 응답), Rekt(500), 코인리더스(404),
> 한국은행/금감원(빈 응답), 블록미디어 정책(`?cat=policy` 가 일반 피드와 10/10 동일.
> 소스 이름만 달라서 같은 기사가 두 번 발행됐음)

> 국내정책 탭이 비어 보이는 건 정상일 수 있음. 주말/공휴일엔 금융위가 보도자료를
> 안 내고, 국내 매체 기사 대부분은 시황/기업 소식이라 `이슈` 로 분류된다.
