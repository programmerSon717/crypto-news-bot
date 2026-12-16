"""Trading Economics 뉴스 스트림. 나라별 경제지표 발표를 구조화된 형태로 수집.

investing.com 은 제목으로 지표 종류를 추측해야 해서 누락이 많았음
(연준 선호 인플레이션 지표 = PCE 발표인데 문자열로는 판별 불가).
TE 스트림 API 는 category(지표 종류), country(국가)를 필드로 줘서 그걸로 판정.

참고: 사이트 RSS(/rss/news.aspx)는 403, 한국어 페이지는 표 파싱 필요.
이 스트림 엔드포인트가 웹 프론트가 실제 쓰는 거라 제일 안정적.
"""
import datetime
import os

import httpx

from models import NewsItem

API = "https://tradingeconomics.com/ws/stream.ashx"
SITE = "https://tradingeconomics.com"
SOURCE = "Trading Economics"

UA = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/128.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
}

# 사용자 지정 지표만. category 소문자 변환 후 부분일치
# (TE 는 나라마다 표기가 조금씩 다름. "Producer Prices Change" / "Producer Price Inflation" 등)
WANTED = {
    "CPI":  ("inflation rate", "core inflation", "cpi", "consumer price"),
    "PCE":  ("pce", "personal spending", "personal income"),
    "PPI":  ("producer price", "producer prices"),
    "고용":  ("non farm payrolls", "nonfarm", "unemployment rate",
            "employment change", "jobless claims"),
    "PMI":  ("pmi", "ism "),
    "GDP":  ("gdp growth", "gdp annual", "monthly gdp", "gdp"),
    "금리":  ("interest rate",),
}


def _label(category: str | None) -> str | None:
    c = (category or "").lower()
    if not c:
        return None
    for label, keys in WANTED.items():
        if any(k in c for k in keys):
            return label
    return None


def _epoch(raw: str) -> float | None:
    """'2026-08-28T15:31:10.627' 파싱. 타임존 표기 없지만 UTC."""
    try:
        return (datetime.datetime.fromisoformat(raw)
                .replace(tzinfo=datetime.timezone.utc).timestamp())
    except (TypeError, ValueError):
        return None


# TE 중요도(1~3) 하한
# NOTE: 2026-08-28 기준 9.5시간에 지표 21건(하루 약 53건), 그중 16건이 중요도 1
#   (마카오 실업률, 불가리아 PPI 등). 기본값 1 = 전부 수집. 탭이 시끄러우면 리포 Variables 에서
#   2 로 올리면 하루 10건 안팎. 코드 수정 없이 조절하려고 환경변수로 뺌.
MIN_IMPORTANCE = int(os.getenv("TE_MIN_IMPORTANCE", "1"))


async def fetch(client: httpx.AsyncClient, size: int = 60) -> list[NewsItem]:
    try:
        r = await client.get(API, params={"start": 0, "size": size},
                             headers=UA, timeout=20, follow_redirects=True)
        r.raise_for_status()
        rows = r.json()
    except Exception as e:
        print(f"[tradingeconomics] fetch 실패 ({type(e).__name__}): {e or '(메시지 없음)'}")
        return []

    items: list[NewsItem] = []
    for row in rows:
        label = _label(row.get("category"))
        if not label:
            continue
        try:
            if int(row.get("importance") or 1) < MIN_IMPORTANCE:
                continue
        except (TypeError, ValueError):
            pass
        rid, title = row.get("ID"), (row.get("title") or "").strip()
        if not rid or not title:
            continue
        country = (row.get("country") or "").strip()
        page = f"{SITE}{row.get('url') or ''}"
        # NOTE: 지표 페이지 URL 은 매번 같아서 그대로 쓰면 중복제거에 걸려 다음 달 발표가 막힘.
        #   발표 id 붙여서 구분.
        url = f"{page}?i={rid}"
        items.append(
            NewsItem(
                source=SOURCE,
                unique_id=str(rid),
                title=f"[{country}] {title}" if country else title,
                url=url,
                body=(row.get("description") or "")[:2000],
                region_hint=f"지표:{label}/{country}",
                published_at=_epoch(row.get("date")),
            )
        )
    if rows:
        print(f"[tradingeconomics] {len(rows)}건 중 지표 {len(items)}건")
    return items
