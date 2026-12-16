# START HERE: 크립토 뉴스 봇 인수인계

- 이 레포 처음 볼 때 읽는 문서. 필요한 건 디스크와 git에 다 있음.
- 최종 갱신: 2026-09-03

## 1. 현재 돌고 있는 것

뉴스 수집 -> AI 요약/분류 -> 텔레그램 그룹 카테고리 탭 발행하는 봇 두 개. 한국어판/영문판이고 리포 따로 있음.

**한국어판**

- 로컬: `~/Desktop/HanwhaDAPnews/crypto-news-bot`
- GitHub: `programmerSon717/crypto-news-bot`
- 텔레그램 봇: `@CryptoNewsKing_bot`
- 그룹: 손우진 크립토뉴스창고
- 콘솔: https://programmerson717.github.io/crypto-news-bot/
- 누적 발행: 약 1,960건

**영문판**

- 로컬: `~/Desktop/HanwhaDAPnews/crypto-news-bot-en`
- GitHub: `programmerSon717/crypto-news-bot-en`
- 텔레그램 봇: `@CryptoNewsKingEN_bot`
- 그룹: Woojin-Son's Crypto Stash
- 콘솔: https://programmerson717.github.io/crypto-news-bot-en/
- 누적 발행: 약 1,170건

- 두 리포는 코드 공유 안 함. 발행 로직, 수집기, 요약기 수정은 언어와 무관해서 대부분 양쪽에 다 넣어야 함.
- 한쪽만 고치면 두 판이 모르는 사이에 갈라짐. 배경은 각 리포 `HANDOFF.md` 기본 운영 원칙.

## 1-1. 대기 중인 작업

- `PENDING.md` 먼저 볼 것. 끝낸 항목은 거기서 지울 것.

## 2. 읽는 순서

0. `PENDING.md`: 지금 넘어가는 작업
1. `START_HERE.md` (이 파일): 전체 구성
2. `crypto-news-bot/RULES.md`: 운영 규칙
3. `crypto-news-bot/HANDOFF.md`: 한국어판 전체 (구조, 운영, 함정, 남은 일)
4. `crypto-news-bot-en/HANDOFF.md`: 영문판에서 다른 점만
5. `crypto-news-bot/HANDOFF.local.md`: 연결 정보(토큰, 키). git에 없음, 로컬 전용

- `RULES.md`와 `HANDOFF.md`는 두 리포에 각각 있고 내용이 다름. 둘 다 볼 것.

## 3. 지금 급한 것 (1건)

영문판에 `WORKFLOW_PAT` 시크릿 없음. 이것 때문에 영문 봇이 하루 몇 시간씩 멈춤.

- 봇은 5시간 30분짜리 루프를 돌고 끝날 때 다음 루프를 스스로 예약함. 이 예약에 PAT 필요.
- 기본 `GITHUB_TOKEN`으로는 워크플로 못 띄움 (GitHub의 무한 재귀 방지). 영문 리포에는 이게 없음. 실제 로그:

```
⚠️ 다음 루프 예약 실패 (HTTP ...) — cron 이 대신 깨우기를 기다린다
```

- cron은 못 믿음. 한국어판 측정으로 하루 6~32회, 간격 중앙값 42분, 최대 11시간 공백.
- 2026-09-03에 영문판이 실제로 3시간 넘게 발행 안 했음.

PAT은 직접 만들어야 함.

```
github.com/settings/personal-access-tokens/new
  Token name        crypto-news-bot-en chain
  Expiration        No expiration          (만료되면 봇이 조용히 멈춘다)
  Repository access -> Only select repositories -> crypto-news-bot-en
  Permissions       -> Repository permissions -> Actions -> Read and write
```

- 받으면 영문 리포 시크릿에 `WORKFLOW_PAT`으로 등록. 방법은 `HANDOFF.local.md`.

## 4. 반복해서 강조하는 것

매번 지킬 것. 전부 실제로 어겨서 문제가 됐던 것들임.

1. 잘 돌고 있는 건 건드리지 말 것. 필요한 범위만 고칠 것. 개선점이 보여도 바로 코드에 넣지 말 것.
2. 작업 중에 발행 멈추면 안 됨. 배포할 때 돌고 있는 실행을 함부로 취소하지 말 것. 급한 거 아니면 푸시만 하고 다음 루프에서 넘어가게 둘 것.
3. 한국어판과 영문판은 서로 영향 없어야 함. 리포별로 작업하고 다른 쪽에 영향 없는지 확인할 것.
4. 텔레그램 발행 포맷은 건드리지 말 것.
5. 푸시는 모아서 한 번에. 푸시마다 새 실행이 생겨서 서로 취소됨 (30분에 7번 푸시해서 폴링 밀린 적 있음).

- 한국어판에는 `tests/ko_snapshot.py` 회귀 검사 있음. 발행문 렌더, 탭 이름, 해시태그, 매체명 정리를 지문으로 떠서 비교함.
- 한국어판 건드렸으면 반드시 돌릴 것.

```bash
cd ~/Desktop/HanwhaDAPnews/crypto-news-bot && venv/bin/python tests/ko_snapshot.py
```

## 5. 계정 바꿀 때 할 일

- 봇은 GitHub Actions에서 돌고 개인 계정과 연결된 거 없음. 작업용 계정 바꿔도 발행 안 멈춤.
- 그대로 남는 것: 리포 코드/문서 전부(git), 로컬 `.env`, 백업 폴더, GitHub 시크릿, 봇/그룹/API 키
- 단, GitHub 계정은 그대로 둘 것. `programmerSon717`로 로그인된 git 자격증명이 맥 키체인에 있고 배포, 시크릿 등록, 실행 취소가 다 이걸로 돎.

## 6. 상태 빠르게 확인하기

```bash
# 두 봇이 살아 있는지 (마지막 발행 시각)
cd ~/Desktop/HanwhaDAPnews
for R in crypto-news-bot crypto-news-bot-en; do
  (cd $R && git fetch -q origin && git show origin/main:botstate.sqlite3 > /tmp/s.db)
  crypto-news-bot/venv/bin/python -c "
import sqlite3,datetime
KST=datetime.timezone(datetime.timedelta(hours=9))
c=sqlite3.connect('/tmp/s.db')
n=c.execute('select count(*) from published').fetchone()[0]
h,ts=c.execute('select headline,published_at from published order by published_at desc limit 1').fetchone()
d=datetime.datetime.fromtimestamp(ts,KST)
print(f'$R {n}건 · 마지막 {d:%m-%d %H:%M}')"
done
```

- 웹은 1번 항목의 콘솔 주소 두 개. 발행 추이, 폴링 리듬, 탭별 분포, 버전 되돌리기 버튼, 기여 그래프 있음.
- "멈춘 것 같다"는 신고 오면 각 리포 `HANDOFF.md` 로컬 실행 및 진단 순서대로 볼 것. 대부분 고장이 아니라 새벽이라 처리할 뉴스가 없는 경우임.

## 7. 백업

```
~/Desktop/HanwhaDAPnews/backups/2026-08-27_pre-bot-swap/
    봇 교체 직전 전체 사본(.env, 세션, DB, .git 포함, RESTORE.md 와 체크섬 동봉)
```

- git 태그 `verified-2026-08-28-newbot`도 있음.
- 로컬 폴더만 되돌리면 반쪽임. GitHub Actions 시크릿도 같이 되돌려야 클라우드가 옛 봇으로 돎.
- 두 콘솔에 버전 되돌리기 기능 있음. 목록에서 버튼 누르면 그 버전으로 배포되고 봇이 새로 뜸. 발행 이력 DB와 탭 캐시는 보존됨. (각 리포 `HANDOFF.md` 배포 / 백업 / 버전 되돌리기)
