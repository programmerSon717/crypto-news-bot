# 대기 중인 작업

> 새 세션에서는 이 파일부터 확인할 것. 끝난 항목은 지우면 됨.
> 최종 갱신: 2026-09-04

---

## 1. 발행량/한도 재측정 (2026-09-05 15:27 KST 이후)

배경: 2026-09-04 에 두 가지를 바꿨다.
- 발행 범위를 가격/수급 제외, 규제/제도 중심으로 변경 (프롬프트, 양쪽 리포)
- 가격 기사를 모델 호출 전에 거르는 사전 필터 추가 (코드, 양쪽 리포)

효과는 하루 뒤에 측정하기로 했음.

방법: 아래 명령 한 줄. 읽기만 하고 봇은 건드리지 않는다.

```bash
cd ~/Desktop/HanwhaDAPnews && python3 tools/measure_daily.py --stdout
```

`--stdout` 을 빼면 `reports/YYYY-MM-DD.md` 로 저장됨.

확인할 것

| | 기준선 (09-03, 변경 전) | 예측치 |
|---|---|---|
| 한국어판 발행 | 357건 | 약 214건 |
| 영문판 발행 | 273건 | 약 156건 |
| 합계 | 630건 | 약 370건 |

- 핵심은 규제/정책 탭 비중이 늘었는지 (원래 목적이 각국 규제 모니터링)
- 한도는 리셋(16:00 KST) 직전에 봐야 하루치 사용량이 나온다
- 너무 많이 줄었으면 원인을 나눠서 볼 것: 수집이 줄었는지, 필터가 과한지, 한도에 걸렸는지

주의: 표본 검증하느라 모델을 많이 부르면 한도를 또 쓴다. 2026-09-04 에 50건씩
100번을 호출해서 주 모델 일일 한도를 다 쓴 적이 있음. 필요하면 10건 이하로.

---

## 2. 영문판 `WORKFLOW_PAT` (아직 없음)

영문 리포에 이 시크릿이 없어서 자체 체인이 끊기고, cron 공백이 그대로 정지로 이어진다.
2026-09-03 에 실제로 3시간 넘게 멈췄음. 로그: `다음 루프 예약 실패 (HTTP ...)`

사용자가 만들어 줘야 함. fine-grained PAT, `crypto-news-bot-en` 만,
Actions: Read and write, 만료 없음. 등록 방법은
`crypto-news-bot-en/HANDOFF.local.md` 참고.

---

## 3. launchd 자동 측정 (권한 문제로 막힘)

`~/Library/LaunchAgents/com.woojin.cryptonews.measure.plist` 를 등록해 뒀지만
macOS 가 막고 있다. launchd 로 실행되는 프로세스는 `~/Desktop` 을 읽을 수 없음(TCC 보호).

```
/usr/bin/python3: can't open file '.../measure_daily.py': [Errno 1] Operation not permitted
```

해결 방법은 둘 중 하나.

1. 시스템 설정 -> 개인정보 보호 및 보안 -> 전체 디스크 접근 권한 에
   `/usr/bin/python3` 를 추가한다. 그 다음:
   ```bash
   launchctl kickstart -k gui/$(id -u)/com.woojin.cryptonews.measure
   cat ~/Desktop/HanwhaDAPnews/reports/_launchd.err   # 비어 있으면 성공
   ```
2. 그냥 수동으로 돌린다. 위 1번 항목의 명령 한 줄.

권한을 줄 생각이 없으면 등록을 지워도 됨.
```bash
launchctl unload ~/Library/LaunchAgents/com.woojin.cryptonews.measure.plist
rm ~/Library/LaunchAgents/com.woojin.cryptonews.measure.plist
```

---

## 4. 영문판 중복 발행 8건 (삭제 여부 미정)

2026-09-04 새벽, 영문 봇 루프(#26)가 02:21 에 멈췄는데 GitHub 에서는 계속
`in_progress` 로 표시됐다. 그 사이 텔레그램에는 87건이 나갔지만 DB 커밋이
안 올라와서, 다음 실행이 그걸 "안 본 것"으로 판단하고 다시 발행했음.

헤드라인이 글자까지 똑같은 중복 8건이 남아 있다.

```
Tornado Cash developer Roman Storm's trial postponed
US SEC crypto custody rule revision enters White House review
Security vulnerability discovered in Bitcoin Core
IMF calls for international cooperation on stablecoin
Japan FSA requests budget increase to establish new …
… 외 3건
```

찾는 방법:

```bash
cd ~/Desktop/HanwhaDAPnews/crypto-news-bot-en
git fetch -q origin && git show origin/main:botstate.sqlite3 > /tmp/en.db
venv/bin/python -c "
import sqlite3, collections
c=sqlite3.connect('/tmp/en.db')
cnt=collections.Counter(h for (h,) in c.execute('select headline from published'))
for h,k in cnt.items():
    if k>1:
        ids=[r[0] for r in c.execute('select message_id from published where headline=?',(h,))]
        print(k, ids, h[:60])"
```

지운다면 나중에 나간 message_id 를 텔레그램에서 삭제하고 `published` 에서도 지운다.
`seen` 은 남겨 둬야 다시 수집되지 않음.

---

## 5. 루프 워치독 (미조치)

증상: 루프가 멈춰도 GitHub 은 `in_progress` 로 둔다. 그동안 다음 실행이
대기열에서 들어가지 못해서 봇 전체가 멈춤. 실제로 두 번 있었다.

```
09-03  #23  324분째 in_progress (LOOP_SECONDS 는 330분)
09-04  #26  02:21 에 멎었는데 계속 in_progress → 05:49 에 손으로 취소
```

해결안: 폴링 루프에 진행 감시를 넣는다. 일정 시간(예: 40분) 동안 폴링이
한 번도 성공하지 않으면 job 을 스스로 종료. 그러면 대기 중인 실행이 바로 이어받는다.
`LOOP_SECONDS` 와는 별개로 동작하는 안전장치.

주의: 양쪽 리포에 각각 넣어야 함.

---

## 6. 커밋 실패가 계속될 때 폴링 중단 (미조치)

증상: 발행은 되는데 DB 커밋이 밀리면, 그 사이 발행분이 다음 실행에서 통째로
다시 나간다. 4번 항목의 중복 8건이 이렇게 생겼음.

`mark_seen` 은 발행 전에 하지만 그건 로컬 DB 기준이다. 커밋/푸시가 돼야
다음 실행이 알 수 있음. 지금은 푸시가 실패해도 로그만 남기고 폴링을 계속한다.

해결안: `save_state` 가 연속 N 회(예: 3회) 실패하면 폴링을 멈추고 job 을
종료. 발행을 잠깐 쉬는 손해가 중복이 쌓이는 손해보다 작다.

참고: 이번 실패의 원인은 내가 30분에 네 번 푸시한 것이었다. 푸시할 때마다
새 실행이 대기열에 들어가서 원격이 앞서 나가고, `save_state` 의 rebase 가 계속 밀렸음.
`START_HERE.md` 4-5 의 "푸시는 자주 하지 말 것" 이 바로 이 얘기다.

---

## 7. 수동으로 옮긴 글 1건 (발행 이력 DB 가 옛 위치를 가리킴)

2026-09-16, 국내정책(🇰🇷한국정책) 탭에 잘못 올라간 미 하원 법안 기사를 US Policy
탭으로 옮겼다(옛 msg 8731 삭제 -> 새 msg 8776, 첫 해시태그도 `#미국정책` 으로).

DB 는 일부러 건드리지 않았음. 봇이 5시간 30분 루프로 `botstate.sqlite3` 을
계속 커밋하고 있어서, 지금 같은 파일을 푸시하면 `save_state` 의 rebase 가
충돌해서 그 회차 발행 이력이 통째로 날아간다(6번 항목과 같은 사고).

그래서 `published` 의 해당 행은 아직 옛 값이다:

```
key   681977d557b0f935941360c956edb1a22774307ebd3e2894803e7a45f3a266c5
지금  message_id=8731 · thread_id=3 · category=국내정책   ← 8731 은 이미 지워졌다
맞는값 message_id=8776 · thread_id=59 · category=US Policy
```

영향은 크지 않음. 중복 발행은 `seen`, `seen_urls` 가 막아서 다시 나가지 않는다.
다만 `--resort`, `--purge` 가 이 행을 만나면 없는 메시지를 고치려다 실패함.

할 일: 다음에 DB 를 손댈 일이 생기면(루프가 쉬는 사이에) 위 값으로 고친다.
`store.update_published_location(key, 8776, 59, "US Policy")` 한 줄.

같이 남아 있는 것: 같은 시간대 다이제스트("🇰🇷한국정책 · 09월 17일 05시~06시 정리")
에는 그 기사 요약이 그대로 남아 있다. 다이제스트는 별도 메시지라 같이 옮겨지지 않음.
사용자 결정으로 그대로 둔다.
