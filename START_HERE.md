# START HERE: 크립토 뉴스 봇 인수인계

> 클로드 계정을 바꾼 뒤 새 세션에서 가장 먼저 읽을 문서.
> 대화 기록은 계정 간에 넘어가지 않음. 디스크와 git 에 남은 게 전부다.
> 최종 갱신: 2026-09-03

---

## 1. 현재 돌고 있는 것

크립토 뉴스를 수집해서 AI 로 요약/분류하고 텔레그램 그룹의 카테고리 탭에 발행하는 봇이
두 개 돌고 있다. 한국어판과 영문판이고, 리포가 아예 따로 나뉘어 있음.

| | 한국어판 | 영문판 |
|---|---|---|
| 로컬 | `~/Desktop/HanwhaDAPnews/crypto-news-bot` | `~/Desktop/HanwhaDAPnews/crypto-news-bot-en` |
| GitHub | `programmerSon717/crypto-news-bot` | `programmerSon717/crypto-news-bot-en` |
| 텔레그램 봇 | `@CryptoNewsKing_bot` | `@CryptoNewsKingEN_bot` |
| 그룹 | 손우진 크립토뉴스창고 | Woojin-Son's Crypto Stash |
| 콘솔 | https://programmerson717.github.io/crypto-news-bot/ | https://programmerson717.github.io/crypto-news-bot-en/ |
| 누적 발행 | 약 1,960건 | 약 1,170건 |

두 리포는 코드를 공유하지 않는다. 발행 로직, 수집기, 요약기 수정은 언어와 무관해서
대부분 양쪽에 다 넣어야 함. 한쪽만 고치면 두 판이 모르는 사이에 달라진다.
자세한 배경은 각 리포 `HANDOFF.md` 0절 참고.

---

## 1-1. 대기 중인 작업

`PENDING.md` 를 먼저 볼 것. 넘겨받을 작업과 배경이 정리돼 있다.
끝낸 항목은 그 파일에서 지우면 됨.

## 2. 새 세션에서 읽는 순서

```
0  PENDING.md                          지금 넘어가는 작업
1  이 파일 (START_HERE.md)              전체 구성
2  crypto-news-bot/RULES.md             사용자가 반복 지시한 규칙
3  crypto-news-bot/HANDOFF.md           한국어판 전체 (구조·운영·함정·남은 일)
4  crypto-news-bot-en/HANDOFF.md        영문판에서 다른 점만
5  crypto-news-bot/HANDOFF.local.md     연결 정보(토큰·키). git 에 없음. 로컬 전용
```

`RULES.md` 와 `HANDOFF.md` 는 두 리포에 각각 있고 내용이 다르다. 둘 다 볼 것.

---

## 3. 지금 급한 것 (1건)

영문판에 `WORKFLOW_PAT` 시크릿이 없다. 이것 때문에 영문 봇이 하루에 몇 시간씩 멈춤.

봇은 5시간 30분짜리 루프를 돌고, 끝날 때 다음 루프를 스스로 예약한다. 이 예약에
PAT 이 필요한데(기본 `GITHUB_TOKEN` 으로는 워크플로를 띄울 수 없음. GitHub 이 무한
재귀 방지로 막아둠) 영문 리포에는 없다. 실제 로그:

```
⚠️ 다음 루프 예약 실패 (HTTP ...) — cron 이 대신 깨우기를 기다린다
```

cron 은 믿을 수 없다(한국어판 측정: 하루 6~32회, 간격 중앙값 42분, 최대 11시간 공백).
그래서 2026-09-03 에 영문판이 실제로 3시간 넘게 발행하지 않았음.

PAT 은 사용자가 직접 만들어 줘야 한다.

```
github.com/settings/personal-access-tokens/new
  Token name        crypto-news-bot-en chain
  Expiration        No expiration          ← 만료되면 봇이 조용히 멈춘다
  Repository access → Only select repositories → crypto-news-bot-en
  Permissions       → Repository permissions → Actions → Read and write
```

받으면 영문 리포 시크릿에 `WORKFLOW_PAT` 으로 등록한다(방법은 `HANDOFF.local.md`).

---

## 4. 사용자가 반복해서 강조한 것

아래 지시는 매번 지킬 것. 어긴 적이 있어서 사용자가 여러 번 다시 말한 내용들이다.

1. 잘 돌고 있는 건 건드리지 말 것. 요청받은 범위만 고친다. 개선점이 보이면
   코드는 그대로 두고 말로 보고해서 승인을 받을 것.
2. 작업 중에 발행이 멈추면 안 된다. 배포할 때 돌고 있는 실행을 함부로 취소하지 말 것.
   급한 변경이 아니면 푸시만 하고 다음 루프에서 자연스럽게 넘어가게 둔다.
3. 한국어판과 영문판은 서로 영향이 없어야 한다. 리포가 나뉘어 있으니 각각 작업하고,
   한쪽 작업이 다른 쪽에 영향을 주지 않는지 확인할 것.
4. 텔레그램 발행 포맷은 잘 만들어 둔 것이니 건드리지 말 것.
5. 푸시는 자주 하지 말 것. 푸시마다 새 실행이 생겨서 서로 취소된다. 여러 개를 고칠 때는
   모아서 한 번에 푸시한다. (30분에 7번 푸시해서 폴링이 밀린 적이 있음)
6. 질문에 `이건 질문이야` 가 붙어 있으면 답만 하고 코드는 고치지 않는다.

한국어판에는 `tests/ko_snapshot.py` 회귀 검사가 있다. 발행문 렌더, 탭 이름,
해시태그, 매체명 정리를 지문으로 떠서 비교함. 한국어판을 건드렸으면 반드시 돌릴 것.

```bash
cd ~/Desktop/HanwhaDAPnews/crypto-news-bot && venv/bin/python tests/ko_snapshot.py
```

---

## 5. 계정 바꿀 때 할 일

클로드 쪽

1. 터미널에서 `/logout` -> `/login` 으로 새 계정 로그인.
2. 새 세션에서 이 파일을 읽게 한다:
   `~/Desktop/HanwhaDAPnews/START_HERE.md 부터 읽고 이어받아라`

넘어가는 것 / 안 넘어가는 것

| | |
|---|---|
| 넘어감 | 리포 코드/문서 전부(git), 로컬 `.env`, 백업 폴더, GitHub 시크릿, 봇/그룹/API 키 |
| 안 넘어감 | 이 대화 기록, 클로드 메모리(`~/.claude/projects/…/memory/`)의 계정 귀속분 |

클로드 계정은 봇과 관계없다. 봇은 GitHub Actions 에서 돌고 클로드 계정과는
연결된 게 없음. 계정을 바꿔도 발행은 전혀 멈추지 않는다.

단, GitHub 계정은 그대로 유지해야 한다. `programmerSon717` 로 로그인된 git 자격증명이
맥 키체인에 있고, 배포, 시크릿 등록, 실행 취소가 전부 이 자격증명으로 돌아감.

---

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

웹으로도 볼 수 있다. 위 표의 콘솔 주소 두 개. 발행 추이, 폴링 리듬, 탭별 분포,
버전 되돌리기 버튼, 기여 그래프가 다 들어 있음.

"멈춘 것 같다"는 신고가 오면 각 리포 `HANDOFF.md` 9절의 진단 순서대로 볼 것.
대부분은 고장이 아니라 새벽이라 처리할 뉴스가 없는 경우다.

---

## 7. 백업

```
~/Desktop/HanwhaDAPnews/backups/2026-08-27_pre-bot-swap/
    봇 교체 직전 전체 사본(.env·세션·DB·.git 포함, RESTORE.md 와 체크섬 동봉)
```

git 태그 `verified-2026-08-28-newbot` 도 있다. 로컬 폴더만 되돌리면 반쪽짜리임.
GitHub Actions 시크릿도 같이 되돌려야 클라우드가 옛 봇으로 돌아간다.

그리고 두 콘솔에 버전 되돌리기 기능이 있다. 목록에서 버튼 한 번 누르면 그 버전으로
배포되고 봇이 새로 뜬다. 되돌려도 발행 이력 DB 와 탭 캐시는 보존됨.
(각 리포 `HANDOFF.md` 9-1절)
