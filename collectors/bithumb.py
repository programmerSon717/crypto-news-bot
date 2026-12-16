"""빗썸 공지 수집. 공개 API 사용.

업비트 공지가 클라우드(데이터센터 IP)에서 403 으로 막혀서 국내 거래소 소식 대체용으로 추가.
(2026-08-29 확인. 빗썸도 막힐 수 있어서 실패 시 스킵)

categories(거래유의, 거래지원종료, 마켓추가 등)를 제목에 붙여서 모델 분류를 도움.
"""
import datetime

import httpx

from models import NewsItem

API = "https://api.bithumb.com/v1/notices"
SOURCE = "빗썸 공지"
KST = datetime.timezone(datetime.timedelta(hours=9))
UA = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/128.0 Safari/537.36"),
    "Accept": "application/json",
}


def _epoch(raw: str) -> float | None:
    """'2026-08-28 16:30:00' 형식. 타임존 표기 없지만 KST."""
    try:
        return (datetime.datetime.strptime(raw, "%Y-%m-%d %H:%M:%S")
                .replace(tzinfo=KST).timestamp())
    except (TypeError, ValueError):
        return None


async def fetch(client: httpx.AsyncClient, count: int = 20) -> list[NewsItem]:
    try:
        r = await client.get(API, params={"count": count}, headers=UA,
                             timeout=15, follow_redirects=True)
        r.raise_for_status()
        rows = r.json()
    except Exception as e:
        print(f"[bithumb] 공지 실패 ({type(e).__name__}): {e or '(메시지 없음)'}")
        return []

    items = []
    for n in rows:
        url = (n.get("pc_url") or "").strip()
        title = (n.get("title") or "").strip()
        if not url or not title:
            continue
        cats = " · ".join(n.get("categories") or [])
        items.append(NewsItem(
            source=SOURCE,
            unique_id=url,
            title=f"[빗썸] {title}" + (f" ({cats})" if cats else ""),
            url=url,
            body=f"빗썸 공지사항. 분류: {cats or '일반'}. 제목: {title}",
            region_hint="국내/거래소",
            published_at=_epoch(n.get("published_at", "")),
        ))
    if rows:
        print(f"[bithumb] 공지 {len(items)}건")
    return items
