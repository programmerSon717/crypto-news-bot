"""요약 전 중복 차단 시뮬레이션 (호출 절감 / 유실 측정)

    python tools/eval_presummary.py --db botstate.sqlite3 --days 14

eventdup 은 요약 후 판정이라 호출은 이미 쓴 상태. 같은 사건 6건이면 6번 요약하고 5번 버림.
요약 전에 자르려면 원문 제목(영/중/일)끼리 봐야 함. 고유명사는 glossary.canonicalize 로 한글 표준화돼서 겹침.

    Chainlink launches CCIP 2.0 to give apps more control   (CoinDesk)
    Chainlink 发布 CCIP 2.0，允许企业添加自定义安全检查       (PANews)
    チェーンリンク「CCIP 2.0」公開                           (CoinPost)
    => 전부 {체인링크, CCIP} 공유

주의: 요약 전 판정은 기사를 아예 안 읽고 버림. 절감률보다 유실률(실제 발행됐던 걸 자른 비율)이 중요.
유실률 0 근처 아니면 쓰지 말 것.
"""

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sqlite3  # noqa: E402

import eventdup  # noqa: E402

# 원문 vs 한국어는 겹치는 단어가 적음. MIN_SHARED(3) 쓰면 아무것도 안 걸림
MIN_SHARED_CROSS = 2
# 흔한 단어 둘로 자르면 안 됨. 6.0 = 발행 이력 약 0.7% 이하 등장
MIN_RARE_WEIGHT = 6.0
WINDOW_HOURS = 36


def crosslang_same(title: str, published_title: str) -> tuple[bool, float]:
    ta = eventdup.tokens(title)
    tb = eventdup.tokens(published_title)
    shared = (ta & tb) - eventdup.TEMPLATE_WORDS
    if len(shared) < MIN_SHARED_CROSS:
        return False, 0.0
    rare = max(eventdup.weight(t) for t in shared)
    if rare < MIN_RARE_WEIGHT:
        return False, rare
    return True, rare


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="botstate.sqlite3")
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--show", type=int, default=12)
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    eventdup.set_corpus(
        h for (h,) in con.execute(
            "SELECT headline FROM published WHERE headline IS NOT NULL"))

    rows = con.execute(
        """SELECT s.published_at, s.title, p.headline, p.category
           FROM seen s LEFT JOIN published p ON p.key = s.key
           WHERE s.published_at > strftime('%s','now',?)
           ORDER BY s.published_at ASC""",
        (f"-{args.days} days",),
    ).fetchall()
    if not rows:
        print("재생할 수집 이력이 없다."); return

    window: list[tuple[float, str]] = []     # (발행시각, 한국어 헤드라인)
    saved = 0          # 요약을 건너뛰게 되는 수집 항목
    lost: list[tuple[str, str, float]] = []  # 진짜 유실 (중복 아닌데 잘릴 것)
    dup_ok = 0         # 잘려도 되는 것 (요약 후 판정도 중복 처리했을 것)
    total = 0

    for ts, title, headline, category in rows:
        total += 1
        cutoff = ts - WINDOW_HOURS * 3600
        window = [(t, h) for t, h in window if t >= cutoff][-400:]

        hit = None
        for _t, prev in window:
            ok, _w = crosslang_same(title, prev)
            if ok:
                hit = prev
                break

        if hit:
            saved += 1
            if headline:
                # 요약 후 판정에서도 중복이었을 거면 유실 아님
                already_dup = eventdup.find_covered(headline, [h for _t, h in window])
                if already_dup:
                    dup_ok += 1
                else:
                    lost.append((title, hit, ts))
        if headline and not eventdup.skip(category or ""):
            window.append((ts, headline))

    print(f"재생 {args.days}일 · 수집 {total:,}건 (발행 {sum(1 for r in rows if r[2]):,}건)")
    print(f"  요약 전에 잘릴 항목   {saved:,}건  ({saved / total * 100:.1f}%)  ← 절감")
    print(f"    · 애초에 중복이라 잘렸을 것 {dup_ok:,}건  (순이득)")
    print(f"    · **진짜 유실** {len(lost):,}건  "
          f"({len(lost) / saved * 100 if saved else 0:.1f}% of 잘릴 것)")
    print(f"  설정: 공유 {MIN_SHARED_CROSS}개 이상 · 희귀도 {MIN_RARE_WEIGHT} 이상 "
          f"· 창 {WINDOW_HOURS}시간")

    if lost and args.show:
        print(f"\n── 진짜 유실 예시 {min(args.show, len(lost))}건 ──")
        step = max(1, len(lost) // args.show)
        for title, prev, ts in lost[::step][:args.show]:
            when = time.strftime("%m-%d %H:%M", time.localtime(ts))
            print(f"  [{when}] 잘릴 원문: {title[:66]}")
            print(f"            이미 발행: {prev[:66]}")


if __name__ == "__main__":
    main()
