"""연준 의장/이사 연설 수집. RSS 로 찾고 연설문 본문까지 가져옴.

NOTE: 기존 press_all.xml 엔 연설이 없음. 그래서 2026-08-28 워시 의장 잭슨홀 연설 원문이
봇에 안 들어왔고 "연설 시작" 속보만 나갔음. 연설 전용 피드는 speeches.xml.

RSS description 은 176자(장소 안내)뿐이라 그걸로 요약하면 내용이 없고 모델이 지어낼 수 있음.
연설은 한 달에 몇 건 수준이라 페이지 직접 받아도 부담 없음.
"""
import asyncio
import calendar
import html
import re

import feedparser
import httpx

from models import NewsItem

FEED = "https://www.federalreserve.gov/feeds/speeches.xml"
SOURCE = "연준 연설"
UA = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/128.0 Safari/537.36"),
}

# 정부 사이트 공통 문구 (본문에 섞이면 요약 꼬임)
_BOILER = re.compile(
    r"\.gov (website|websites)|padlock|Federal Reserve, the central bank|"
    r"Back to Top|Last Update|Constitution Avenue")

# 모델에 넘길 본문 상한
# NOTE: 6000 으로 했더니 앞부분(인사, AI 얘기)만 들어가고 물가/금리 판단 부분이 잘림.
#   연준 연설은 뒤쪽에 핵심이 있음. 하루 몇 건 안 돼서 넉넉하게.
BODY_LIMIT = 18000
# 본문 수집 대상 연설 최대 경과 시간(h)
MAX_AGE_H = 24


def _extract(page: str) -> str:
    m = re.search(r'id="article"(.*)', page, re.S)
    body = m.group(1) if m else page
    paras = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", p)).split())
             for p in re.findall(r"<p[^>]*>(.*?)</p>", body, re.S)]
    keep = [p for p in paras if len(p) > 60 and not _BOILER.search(p)]
    return "\n\n".join(keep)[:BODY_LIMIT]


async def fetch(client: httpx.AsyncClient) -> list[NewsItem]:
    try:
        r = await client.get(FEED, headers=UA, timeout=20, follow_redirects=True)
        r.raise_for_status()
        parsed = await asyncio.to_thread(feedparser.parse, r.content)
    except Exception as e:
        print(f"[fed-speech] 피드 실패 ({type(e).__name__}): {e or '(메시지 없음)'}")
        return []

    import time as _t
    now = _t.time()
    items: list[NewsItem] = []
    for e in parsed.entries[:8]:
        link = getattr(e, "link", "")
        if not link:
            continue
        ts = None
        if getattr(e, "published_parsed", None):
            ts = calendar.timegm(e.published_parsed)
        # 최근 연설만
        if ts and (now - ts) > MAX_AGE_H * 3600:
            continue
        title = getattr(e, "title", "")
        blurb = getattr(e, "summary", "") or ""
        body = blurb
        try:
            page = await client.get(link, headers=UA, timeout=25, follow_redirects=True)
            page.raise_for_status()
            full = _extract(page.text)
            if len(full) > len(blurb):
                body = f"{blurb}\n\n{full}"
        except Exception as ex:
            print(f"[fed-speech] 본문 실패({title[:30]}): {type(ex).__name__}")
        items.append(NewsItem(
            source=SOURCE,
            unique_id=link,
            title=f"[연준 연설] {title}",
            url=link,
            body=body[:BODY_LIMIT],
            region_hint="지표/긴급:연준연설",
            published_at=ts,
        ))
    if items:
        print(f"[fed-speech] 최근 {MAX_AGE_H}시간 연설 {len(items)}건 (본문 포함)")
    return items
