"""메인 루프. 수집, 중복제거, 요약/분류 후 카테고리 탭으로 발행.

첫 실행 때는 기존 뉴스가 전부 새 뉴스로 잡히니까
--warm 으로 발행 없이 seen 등록부터 하고 시작할 것.

    python main.py --warm                    # 최초 1회
    python main.py                           # 상시 실행
    python main.py --once                    # 1회만 (GitHub Actions 등 스케줄러용)
    python main.py --since 2026-08-16        # 해당 날짜 00시(KST) 이후 뉴스 백필
    python main.py --since 2026-08-16 --dry-run   # 발행 없이 대상만 출력
    python main.py --tg-since 2026-08-10     # 텔레그램 소스 채널만 백필(트위터 캡처 인사이트)
    python main.py --digest                  # 직전 1시간 카테고리별 요약 + 전체 브리핑
    python main.py --digest --hours 3        # 3시간 구간
    python main.py --digest --dry-run        # 발행 없이 확인
    python main.py --resort                  # 탭 안 글을 최신순으로 재정렬
    python main.py --resort --only 이슈       # 특정 탭만
"""
import asyncio
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import httpx

from collectors import (binance, bithumb, upbit, rss, telegram_channels, tg_web,
                        blockmedia_archive, blockmedia_research, coin68,
                        regulation)
import country
from config import settings
import eventdup
import glossary
from models import NewsItem
import prefilter
import publisher
from publisher import publish
from store import Store, normalize_url
import summarizer
import lang
from summarizer import summarize, summarize_briefing, summarize_insight

store = Store(settings.db_path)

KST = timezone(timedelta(hours=9))


def _arg_value(flag: str) -> str | None:
    if flag in sys.argv:
        i = sys.argv.index(flag)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return None


def filter_since(items: list[NewsItem], date_str: str) -> list[NewsItem]:
    """date_str(YYYY-MM-DD) 00:00 KST 이후 항목만 반환. 날짜 없는 건 제외.

    NOTE: 날짜 없는 걸 통과시키면 오래된 공지까지 다 들어옴
    """
    start = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=KST).timestamp()
    kept, undated = [], 0
    for it in items:
        if it.published_at is None:
            undated += 1
            continue
        if it.published_at >= start:
            kept.append(it)
    if undated:
        print(f"[since] 날짜 불명 {undated}건 제외")
    return kept


def normalize_category(cat: str | None) -> str:
    """모델이 준 카테고리를 실제 탭 키로 보정.

    NOTE: 'US policy', '미국정책' 같은 표기 흔들림 때문에 탭 라우팅이 조용히 실패한 적 있음
    """
    import topics as _topics

    if not cat:
        return "이슈"
    if cat in _topics.CATEGORIES:
        return cat
    lowered = cat.strip().lower()
    for known in _topics.CATEGORIES:
        if known.lower() == lowered:
            return known
    aliases = {
        "미국정책": "US Policy", "일본정책": "Japan Policy",
        "홍콩정책": "Hong Kong Policy", "싱가포르정책": "Singapore Policy",
        "싱가폴정책": "Singapore Policy", "uae정책": "UAE Policy",
        "베트남정책": "Vietnam Policy", "국내": "국내정책", "해외": "해외정책",
        "한국금리": "Korea Rates", "미국금리": "US Rates",
        "한국증시": "Korea Equities", "미국증시": "US Equities",
        "korea rate": "Korea Rates", "us rate": "US Rates",
        "korea equity": "Korea Equities", "us equity": "US Equities",
        "global macro": "Global Macro", "글로벌거시": "Global Macro",
        "중국": "China", "china": "China", "china policy": "China",
        # 띄어쓰기/영어 표기 대응
        "거래소 이슈": "거래소이슈", "거래소": "거래소이슈",
        "exchange": "거래소이슈", "exchange issue": "거래소이슈",
    }
    if lowered in aliases:
        return aliases[lowered]
    print(f"[분류] 알 수 없는 카테고리 '{cat}' → 이슈로 처리")
    return "이슈"


# 실시간 기준 (이보다 오래되면 게시 시각 표기)
FRESH_SEC = 3 * 3600

# 시장 지표 탭. 언론 보도만 (커뮤니티 시황 코멘트 제외)
MARKET_TABS = country.MARKET_TABS


def is_repost(item: NewsItem) -> bool:
    """텔레그램 채널에서 퍼온 글 여부 (수집처 != 출처)."""
    return item.source.startswith("TG:")


def topics_thread_id(category: str) -> int | None:
    import topics as _topics
    return _topics.thread_id_for(category)


def annotate_origin(data: dict, item: NewsItem):
    """발행 직전 출처, 게시시각 정보 추가.

    - 채널 캡션의 원문 링크가 있으면 모델 판단보다 우선
    - 게시 시각 라벨 세팅
    """
    if is_repost(item):
        # 수집처 링크를 출처로 안 쓰게 표시
        data["_repost"] = True
    if item.origin_url:
        data["origin_url"] = item.origin_url

    # 하단 '기사 원문' 옆 매체명 표시용
    data["_source_name"] = item.source

    # NOTE: 발행 시각은 실시간/백필 상관없이 항상 표기 (사용자 요청)
    if item.published_at is None:
        return
    dt = datetime.fromtimestamp(item.published_at, KST)
    data["_posted_label"] = dt.strftime("%Y-%m-%d %H:%M KST")


def age_limit_hours(item: NewsItem) -> int:
    """항목별 나이 상한(시간).

    NOTE: 국가별 규제 기사는 구글뉴스 when:7d 라 색인이 늦음. 일반 기사처럼 12시간 걸면
    195건 중 1건만 남아서 정책 탭이 빔. 게시 시각은 본문에 표기되고 중복은 따로 걸러짐.
    """
    if (item.region_hint or "").endswith("/규제"):
        return settings.regulation_max_age_hours
    return settings.max_age_hours


# 정책/규제 탭 (중요도 문턱 낮게 적용)
POLICY_TABS = {"국내정책", "US Policy", "Japan Policy", "Hong Kong Policy",
               "Singapore Policy", "UAE Policy", "Vietnam Policy",
               "해외정책", "China"}


def importance_floor(category: str) -> int:
    """탭별 최소 중요도.

    NOTE: 규제 기사는 3점이 많아서 문턱 4면 정책 탭이 빔. 전체를 3으로 내렸더니
    홍보성 글이 이슈 탭에 새어 나옴 (예측시장 펀드 유입, AI 에이전트 수익 공유 실험).
    그래서 탭 성격별로 문턱 분리.
    """
    if category in POLICY_TABS:
        return settings.policy_min_importance
    return settings.min_importance


def is_stale(item: NewsItem) -> bool:
    """설정 시간보다 오래된 기사 여부. 날짜 없으면 최신 취급 (공지 등)."""
    limit = age_limit_hours(item)
    if not limit or item.published_at is None:
        return False
    return datetime.now(tz=KST).timestamp() - item.published_at > limit * 3600


def summarize_priority(item: NewsItem) -> tuple:
    """요약 대기열 정렬 키 (작을수록 먼저).

    0: 국가별 규제/정책 (일반 기사에 밀리면 국가 탭이 빔, 기존 동작 유지)
    1: 일반 뉴스
    2: 리서치/분석 (시의성 낮음)

    같은 단계 안에서는 최신순.
    NOTE: 예전엔 오래된 순이었는데 회당 상한이 7건으로 줄면서 5분 전 속보가
    11시간 된 기사 뒤로 밀려 12시간 제한에 걸려 버려지는 일이 생김
    """
    hint = item.region_hint or ""
    if "리서치" in hint:
        tier = 2
    elif "/규제" in hint or "정책" in hint:
        tier = 0
    else:
        tier = 1
    return (tier, -(item.published_at or 0))


def dedupe_items(items: list[NewsItem]) -> list[NewsItem]:
    """수집 단계 중복 제거 (같은 키/URL 이면 먼저 온 것만 남김).

    NOTE: 블록미디어 리서치 글은 일반 피드에도 실림. 먼저 처리되는 쪽에 따라 탭이
    달라지므로 수집 순서(리서치 먼저)대로 자른다.
    """
    seen_keys, seen_urls, out = set(), set(), []
    for it in items:
        key = Store.make_key(it.source, it.unique_id)
        if key in seen_keys:
            continue
        # URL 기준 중복도 체크 (일반 + 규제 피드 등 같은 매체 여러 피드)
        # 여기서 안 거르면 둘 다 요약돼서 무료 한도 두 배로 씀
        url_key = normalize_url(it.url)
        if url_key and url_key in seen_urls:
            continue
        seen_keys.add(key)
        if url_key:
            seen_urls.add(url_key)
        out.append(it)
    dropped = len(items) - len(out)
    if dropped:
        print(f"[중복] 수집 단계에서 같은 글 {dropped}건 정리")
    return out


def publish_order(items: list[NewsItem]) -> list[NewsItem]:
    """발행 순서 정렬 (과거 먼저, 최신 나중).

    텔레그램은 탭 열면 맨 아래로 가니까 최신이 맨 아래 있어야 함.
    날짜 없는 건 맨 뒤.
    """
    return sorted(items, key=lambda i: i.published_at or float("inf"))


# 동시 요약 수
# NOTE: 예전엔 2 (스로틀이 전역이라 늘려도 429만 늘었음). 지금은 모델별 스로틀
#       (분당 15건/모델 측정치). 모델 7개 x 분당 12건 = 이론상 84건/분, 일부만 사용
SUMMARY_CONCURRENCY = int(os.getenv("SUMMARY_CONCURRENCY", "6"))

# 실행 예산 중 요약 단계 비율 (나머지는 발행용)
SUMMARIZE_BUDGET_RATIO = 0.6

# 모델 중복 판정에 넘길 발행 이력 개수
# NOTE: 원래 10이었는데 하루 300건(회당 최대 18건) 채널이라 직전 회차도 못 덮었음.
#       2026-09-28 CCIP 2.0 발표 한 건이 여섯 번 나감.
#       120이면 12시간 창 거의 커버. 헤드라인+리드만이라 토큰 증가는 2천 이내
DEDUP_RECENT = int(os.getenv("DEDUP_RECENT", "120"))

# 코드 중복 판정용 이력 창. 모델 쪽(12시간)보다 넓게 (비용 없고, 하루 넘어 재등장하는 사건 있음)
DEDUP_CODE_HOURS = int(os.getenv("DEDUP_CODE_HOURS", "36"))
DEDUP_CODE_LIMIT = int(os.getenv("DEDUP_CODE_LIMIT", "500"))

_corpus_loaded = False


def _ensure_corpus() -> None:
    """발행 이력으로 IDF 1회 학습.

    eventdup 은 드문 단어 겹침으로 같은 사건을 판정함. 희귀도는 실제 발행 헤드라인
    기준이라 외부 사전 불필요, 새 고유명사는 자동으로 가중치 높아짐.
    """
    global _corpus_loaded
    if _corpus_loaded:
        return
    n = eventdup.set_corpus(store.all_headlines())
    _corpus_loaded = True
    print(f"[중복] 발행 이력 {n:,}건으로 낱말 희귀도 학습")

# 예산 초과/모델 소진으로 처리 안 한 항목 표시
# NOTE: 요약 실패(None)와 구분할 것. 실패는 seen 처리, 이건 다음 실행에서 다시 잡아야 함
SKIPPED = object()


async def _summarize_one(item: NewsItem, recent: list | None = None) -> dict | None:
    """항목 1건 요약 (deep / 퍼온 글 / 일반 경로 분기)."""
    if item.deep:
        # FOMC, 연준 연설 등은 bullet 10~16개 심층 요약
        data = await summarize_briefing(item)
    elif is_repost(item):
        posted = (
            datetime.fromtimestamp(item.published_at, KST).strftime("%Y-%m-%d %H:%M")
            if item.published_at else "불명"
        )
        data = await summarize_insight(item, posted)
    else:
        data = await summarize(item, recent)
    # NOTE: 일본어/중국어가 반쯤 번역돼 나가는 일 잦음 (아바ランチ, 무期限 등)
    #       프롬프트로는 안 막혀서 코드로 강제
    if data and not await lang.ensure(data):
        print(f"[skip] 한국어 표기 보정 실패: {item.title[:50]}")
        return None
    # 고유명사 표기 통일 (모델이 새 음차를 자꾸 만들어서 강제 적용)
    # 표기가 흔들리면 중복 판정이랑 검색이 같이 깨짐
    if data:
        glossary.apply(data)
    return data


async def _summarize_ahead(items: list[NewsItem],
                           deadline: float | None = None,
                           recent: list | None = None) -> list:
    """요약 병렬 실행 (결과 순서 유지).

    직렬이면 건당 15~20초(이미지)라 수십 건에 수십 분 걸림.
    발행은 텔레그램 레이트리밋 때문에 순차로 둠.
    """
    sem = asyncio.Semaphore(SUMMARY_CONCURRENCY)
    skipped = 0

    async def one(it: NewsItem):
        nonlocal skipped
        async with sem:
            # 예산 초과 or 모델 소진이면 다음 실행으로 넘김
            # NOTE: 이 체크 없을 때 요약이 40분씩 돌다 job 타임아웃(20분)에 잘려서
            #       발행도 이력 커밋도 못 하고 9일 헛돈 적 있음
            if (deadline and time.monotonic() > deadline) or summarizer.all_exhausted():
                skipped += 1
                return SKIPPED
            try:
                return await _summarize_one(it, recent)
            except Exception as e:
                print(f"[요약] 실패({it.title[:40]}): {e}")
                return None

    out = await asyncio.gather(*[one(i) for i in items])
    if skipped:
        print(f"[요약] {skipped}건은 시간/한도 부족 — 손대지 않고 다음 실행으로 넘김")
    return out


async def process_items(client: httpx.AsyncClient, items: list[NewsItem], warm: bool,
                        dry_run: bool = False):
    stats: dict[str, int] = {}
    budget = settings.run_budget_sec
    started = time.monotonic()
    deferred = 0
    dup = 0
    dropped = 0
    covered = 0
    same_event = 0
    irrelevant = 0        # 크립토 무관 판정 or 요약 실패
    low_importance = 0    # 중요도 문턱 미달

    ordered = publish_order(dedupe_items(items))
    stale = 0

    # ---- 코드 중복 판정용 발행 이력 ----
    # 모델 판정(recent) 보완용. 모델은 요약 전 목록만 봐서 같은 회차 형제 기사끼리 못 잡음.
    # 이 목록은 발행할 때마다 추가됨 (eventdup 참고)
    _ensure_corpus()
    dedup_heads = [h for cat, h in
                   store.recent_headlines(hours=DEDUP_CODE_HOURS,
                                          limit=DEDUP_CODE_LIMIT)
                   if not eventdup.skip(cat)]

    # 안 본 것만 미리 요약 (오래된 것, URL 중복은 여기서 제외해야 한도 안 버림)
    pending = [i for i in ordered
               if not store.is_seen(Store.make_key(i.source, i.unique_id))
               and not store.is_url_seen(i.url)
               and not is_stale(i)
               and not prefilter.is_offtopic(i)
               and not prefilter.is_price_story(i)]
    # ---- 요약 우선순위 ----
    # 무료 한도 때문에 회당 몇 건만 요약 가능하니 이 순서가 곧 발행 내용이 됨.
    # 발행 순서(과거 먼저, RULES 1)와는 별개. 발행 순서는 아래 루프에서 처리
    pending.sort(key=summarize_priority)
    if pending:
        head = pending[0]
        print(f"[우선순위] {len(pending)}건 대기 — 선두: {head.title[:40]}")
    if budget:
        # 시간 상한 있는 실행(CI)이면 처리 가능한 만큼만 요약
        # 병목은 요약. 처리량 = 동시 실행 수 x (RATE_LIMIT_RPM / 60)
        # NOTE: 예전 식은 직렬 가정이라 과소평가였음 (스로틀이 모델별로 바뀐 뒤 수정)
        per_item = 60.0 / (summarizer.RATE_LIMIT_RPM * SUMMARY_CONCURRENCY)
        cap = max(1, int(budget * SUMMARIZE_BUDGET_RATIO / per_item))
        if len(pending) > cap:
            print(f"[요약] 시간 상한 고려해 {len(pending)}건 중 {cap}건만 처리")
            pending = pending[:cap]

    summaries: dict[str, dict | None] = {}
    # 발행 마감시각 (요약 끝나고 다시 세팅)
    publish_until = (started + budget) if budget else None
    if pending and not warm:
        print(f"[요약] {len(pending)}건 병렬 처리 시작 (동시 {SUMMARY_CONCURRENCY})")
        deadline = (started + budget * SUMMARIZE_BUDGET_RATIO) if budget else None
        # 모델 중복 판정용 최근 발행 목록
        recent = store.recent_for_dedup(hours=12, limit=DEDUP_RECENT)
        t0 = time.monotonic()
        results = await _summarize_ahead(pending, deadline, recent)
        took = time.monotonic() - t0
        # SKIPPED 는 제외 (아래에서 다음 실행으로 넘어감)
        summaries = {Store.make_key(i.source, i.unique_id): d
                     for i, d in zip(pending, results) if d is not SKIPPED}
        print(f"[요약] 완료 — 유효 {sum(1 for d in results if d and d is not SKIPPED)}건"
              f" ({took:.0f}초)")
        # NOTE: 요약이 예산 넘겨 끝나면 발행 루프가 바로 타임아웃 나서 요약 결과를 다 버림
        #       (유효 18건 만들고 발행 0건 나온 적 있음). 그래서 발행 시간은 따로 줌
        if budget:
            publish_until = time.monotonic() + budget * (1 - SUMMARIZE_BUDGET_RATIO)
            if took > budget:
                print(f"[요약] 예산({budget}초) 초과 — 발행에 "
                      f"{budget * (1 - SUMMARIZE_BUDGET_RATIO):.0f}초 따로 배정")

    for item in ordered:
        # 시간 초과 시 다음 실행으로 (seen 표시 전에 끊어야 유실 안 됨)
        if publish_until and time.monotonic() > publish_until:
            deferred += 1
            continue

        key = Store.make_key(item.source, item.unique_id)
        if store.is_seen(key):
            continue

        # 키는 새거지만 다른 피드로 이미 처리한 URL 이면 seen 만 찍고 스킵
        if store.is_url_seen(item.url):
            if not dry_run:
                store.mark_seen(key, item.source, item.title)
            dup += 1
            continue

        # 이번에 요약 못 한 항목(예산 초과, 모델 소진, 처리량 상한)은 건드리지 않음
        # NOTE: seen 찍으면 발행 안 된 채로 영영 사라짐. 오래된 기사는 예외 (아래서 버림)
        outdated = is_stale(item)
        # 요약 없이 seen 만 기록하는 것들 (모델 호출 X)
        #   - 종합지의 크립토 무관 기사
        #   - 가격/시황 기사 (2026-09-03 발행 78건에 요약 호출 500건 나가서 한도 소진)
        offtopic = prefilter.is_offtopic(item) or prefilter.is_price_story(item)
        if budget and not warm and not outdated and not offtopic and key not in summaries:
            deferred += 1
            continue

        if not dry_run:
            store.mark_seen(key, item.source, item.title)
            store.mark_url_seen(item.url, item.source, item.title)
        if warm:
            continue

        # 오래된 기사는 발행 안 함 (seen 기록됐으니 다시 안 잡힘)
        if outdated:
            stale += 1
            continue
        if offtopic:
            dropped += 1
            continue

        # 미리 요약한 결과 사용, 없으면 여기서 요약
        data = summaries[key] if key in summaries else await _summarize_one(item)
        if data is None:
            irrelevant += 1
            print(f"[skip] 무관/실패: {item.title[:60]}")
            continue
        if data.get("duplicate"):
            # 기존 발행글에 내용 다 있음
            covered += 1
            print(f"[skip] 이미 발행된 내용: {item.title[:56]}")
            continue
        # 중요도 문턱 예외
        #  - 탭 지정 소스 (리서치, 지표): 사용자가 직접 고른 소스
        #  - 거래소이슈: 입출금 중단, 유의종목 공지는 2~3점이 많아서 문턱 걸면 탭이 빔
        cat_raw = normalize_category(data.get("category"))
        exempt = item.force_category or cat_raw == "거래소이슈"
        floor = importance_floor(cat_raw)
        if not exempt and data.get("importance", 0) < floor:
            low_importance += 1
            print(f"[skip] 중요도 {data.get('importance')}(문턱 {floor}): {item.title[:52]}")
            continue

        cat = cat_raw
        # 프롬프트가 국가를 틀릴 때가 있어서 코드로 보정
        cat, why = country.enforce(cat, data)
        if why:
            print(f"[분류보정] {why}: {data.get('headline','')[:45]}")
        # 수집기 탭 지정이 최우선
        if item.force_category and cat != item.force_category:
            print(f"[탭지정] {cat} → {item.force_category}: {item.title[:45]}")
            cat = item.force_category
        # ---- 같은 사건 중복 체크 (코드) ----
        # 모델이 못 보는 형제 기사, 좁은 이력 창 보완용. 비용 없음
        headline = (data.get("headline") or "").strip()
        if headline and not eventdup.skip(cat):
            hit = eventdup.find_covered(headline, dedup_heads)
            if hit:
                same_event += 1
                print(f"[skip] 같은 사건({hit[1]:.2f}): {headline[:44]}")
                print(f"       이미 발행 → {hit[0][:44]}")
                continue

        if cat in MARKET_TABS and is_repost(item):
            # 금리/증시 탭은 언론 보도만 (커뮤니티 시황 코멘트는 근거 확인 불가라 제외)
            print(f"[skip] 커뮤니티 출처는 {cat} 탭에 넣지 않음: {item.title[:50]}")
            continue
        data["category"] = cat
        stats[cat] = stats.get(cat, 0) + 1
        annotate_origin(data, item)

        if dry_run:
            print(f"[dry-run][{cat}] 중요도{data.get('importance')} {data['headline'][:55]}")
            continue

        msg_id = await publish(client, data, item.url,
                               image_url=item.image_url, image=item.image)
        if msg_id:
            # 같은 회차 형제 기사 중복 체크용으로 바로 추가
            if headline and not eventdup.skip(cat):
                dedup_heads.append(headline)
            _, origin = publisher.origin_of(data)
            ids = [i for i in data.get("_message_ids", []) if i != msg_id]

            # 미러 발행 (FOMC, 미국 거시, 잭슨홀은 이슈 탭에도). 렌더된 본문 재사용
            mirror_ids = []
            if item.mirror_to and item.mirror_to != cat:
                mtid = topics_thread_id(item.mirror_to)
                body = data.get("_rendered", "")
                if mtid and body:
                    mid2 = await publisher.send_raw(client, body, mtid)
                    if mid2:
                        mirror_ids.append(mid2)
                        print(f"[미러] {cat} → {item.mirror_to} 탭에도 발행 "
                              f"({data['headline'][:34]})")

            store.record_published(key, msg_id, topics_thread_id(cat),
                                   origin or item.url, data["headline"],
                                   category=cat, lede=data.get("lede", ""),
                                   text=data.get("_rendered", ""), extra_ids=ids,
                                   photo_file_id=data.get("_photo_file_id", ""),
                                   origin_at=item.published_at,
                                   mirror_ids=mirror_ids)
        await asyncio.sleep(5)  # 사진+본문 2건 나가니까 여유 있게

    total = sum(stats.values())
    if total:
        dist = "  ".join(f"{k}:{v}" for k, v in stats.items())
        print(f"\n[집계] 발행대상 {total}건 — {dist}")
    if deferred:
        print(f"[집계] 시간 상한({budget}초) 도달 — {deferred}건은 다음 실행으로 미룸")
    if stale:
        print(f"[집계] 과거 기사 {stale}건 제외 "
              f"(일반 {settings.max_age_hours}시간 / 규제 {settings.regulation_max_age_hours}시간)")
    if dup:
        print(f"[집계] 다른 피드로 이미 처리한 같은 기사 {dup}건 제외")
    if dropped:
        print(f"[집계] 요약 전에 걸러낸 기사(무관·가격) {dropped}건 제외 (요약 안 함)")
    if covered:
        print(f"[집계] 이미 발행한 글에 내용이 다 들어 있어 제외 {covered}건 (모델 판정)")
    if same_event:
        print(f"[집계] 같은 사건이 이미 나가 제외 {same_event}건 (코드 판정)")
    # API 호출 수 일별 누적. NOTE: 한도가 KST 16시 리셋이라 16시 기준으로 하루를 셈
    # 요약 후 버린 건 이유별 집계 (호출 수랑 같이 쌓아서 하루 1,080회 사용처 확인용)
    #   무관: 크립토 아님 판정 (수집 범위 넓음)
    #   중요도: 문턱 미달 (문턱 높거나 소스 잡음)
    #   중복(모델)/중복(코드): 이미 나간 사건
    waste = {"무관": irrelevant, "중요도": low_importance,
             "중복(모델)": covered, "중복(코드)": same_event}
    waste = {k: v for k, v in waste.items() if v}

    calls = summarizer.drain_calls()
    if calls or waste:
        day = datetime.now(tz=KST).replace(minute=0, second=0, microsecond=0)
        day = (day - timedelta(hours=16)).strftime("%Y-%m-%d")
        tot = store.add_call_counts(day, calls)
        if waste:
            store.add_call_counts(f"{day}|버림", waste)
        by_kind: dict[str, int] = {}
        for k, v in tot.items():
            by_kind[k.split("|")[-1]] = by_kind.get(k.split("|")[-1], 0) + v
        print(f"[한도] 오늘(16시 기준 {day}) 누적 호출 {sum(tot.values()):,}회 — "
              + "  ".join(f"{k}:{v}" for k, v in sorted(by_kind.items(),
                                                        key=lambda kv: -kv[1])))
        if waste:
            print("[한도] 이번 회차 요약 후 버림 — "
                  + "  ".join(f"{k}:{v}" for k, v in waste.items()))

    audited = prefilter.flush_audit()
    if audited:
        print(f"[집계] 프리필터 감사 {audited}건 기록 "
              f"({prefilter.AUDIT_FILE}) — 아직 막지 않음")


async def recent_tg_web(client: httpx.AsyncClient, hours: int = 6) -> list[NewsItem]:
    """공개 채널 최근 글 수집 (상시 수집용, 짧은 구간)."""
    if not settings.tg_web_channels:
        return []
    since = datetime.now(tz=KST).timestamp() - hours * 3600
    items: list[NewsItem] = []
    for ch in settings.tg_web_channels:
        items += await tg_web.fetch_since(client, ch, since, max_pages=2)
    return items


async def collect_all(client: httpx.AsyncClient) -> list[NewsItem]:
    items: list[NewsItem] = []
    items += await binance.fetch(client)
    items += await upbit.fetch(client)
    items += await bithumb.fetch(client)   # 업비트가 클라우드에서 막혀서 국내는 빗썸으로 대체
    # NOTE: 리서치를 RSS 보다 먼저 넣어야 함 (dedupe_items 가 먼저 온 쪽을 남겨서 이슈 탭 강제 유지)
    items += await blockmedia_research.fetch(client)
    items += await rss.fetch_all(client, settings.rss_sources)
    items += await coin68.fetch(client)      # 베트남 정책 (RSS 없음)
    # 국가별 규제 뉴스 (각국 탭 주 소스)
    items += await regulation.fetch_all(client, settings.regulation_sources)
    items += await recent_tg_web(client)
    items += await telegram_channels.fetch()
    return items


async def exchange_loop(client: httpx.AsyncClient):
    while True:
        items = []
        items += await binance.fetch(client)
        items += await upbit.fetch(client)
        await process_items(client, items, warm=False)
        await asyncio.sleep(settings.poll_exchange_sec)


async def rss_loop(client: httpx.AsyncClient):
    while True:
        items = await blockmedia_research.fetch(client)
        items += await rss.fetch_all(client, settings.rss_sources)
        items += await telegram_channels.fetch()
        await process_items(client, items, warm=False)
        await asyncio.sleep(settings.poll_rss_sec)


async def main():
    warm_only = "--warm" in sys.argv
    once = "--once" in sys.argv
    since = _arg_value("--since")
    dry_run = "--dry-run" in sys.argv

    tg_since = _arg_value("--tg-since")
    do_digest = "--digest" in sys.argv
    digest_hours = int(_arg_value("--hours") or 1)

    async with httpx.AsyncClient() as client:
        if do_digest:
            import digest
            await digest.run(client, store, hours=digest_hours, dry_run=dry_run)
            return

        if "--purge" in sys.argv:
            import purge
            await purge.run(client, store, only=_arg_value("--only"), dry_run=dry_run)
            return

        if "--resort" in sys.argv:
            import resort
            await resort.run(client, store, only=_arg_value("--only"), dry_run=dry_run)
            return

        if "--reroute" in sys.argv:
            import reroute
            only = _arg_value("--only")
            await reroute.run(client, store, dry_run=dry_run,
                              only={c.strip() for c in only.split(",")} if only else None)
            return

        if tg_since:
            # 텔레그램 채널만 백필 (트위터 캡처를 비전 모델로 읽어서 인사이트 발행)
            start = datetime.strptime(tg_since, "%Y-%m-%d").replace(tzinfo=KST).timestamp()
            print(f"[TG백필] {tg_since} 00:00 KST 이후 채널 글 수집")
            items = []
            for ch in settings.tg_web_channels:
                items += await tg_web.fetch_since(client, ch, start)
            if not items:
                # 비공개 채널은 웹 미리보기가 비어서 개인 계정으로 재시도
                items = await telegram_channels.fetch_since(start)
            items = publish_order(items)   # 과거부터 발행
            withpic = sum(1 for i in items if i.image)
            print(f"[TG백필] 대상 {len(items)}건 (이미지 포함 {withpic}건)"
                  f"{' — dry-run: 발행하지 않음' if dry_run else ''}")
            await process_items(client, items, warm=False, dry_run=dry_run)
            return

        if since:
            print(f"[백필] {since} 00:00 KST 이후 뉴스 수집")
            items = await collect_all(client)
            # RSS 는 최신 몇 건만 줘서 블록미디어는 사이트맵으로 당일분 보강
            items += await blockmedia_archive.fetch_date(client, since)
            items = filter_since(items, since)
            items = publish_order(items)   # 과거부터 발행
            print(f"[백필] 대상 {len(items)}건"
                  f"{' (dry-run: 발행하지 않음)' if dry_run else ''}")
            await process_items(client, items, warm=False, dry_run=dry_run)
            return

        if warm_only:
            items = await collect_all(client)
            await process_items(client, items, warm=True)
            print(f"[warm] {len(items)}건 등록 완료. 이제 python main.py 로 실행하세요.")
            return

        if "--ask" in sys.argv:
            # 콘솔에서 자료검색 테스트 (텔레그램 안 거침)
            import assistant
            await assistant.ask_once(store, _arg_value("--ask") or "")
            return

        if "--answer" in sys.argv:
            # 자료검색 탭 질문 응답. 전체 스윕 사이 대기 시간에 호출됨 (bot.yml)
            import assistant
            await assistant.run(client, store,
                                seconds=int(_arg_value("--seconds") or 240),
                                dry_run=dry_run)
            return

        if "--urgent" in sys.argv:
            # 긴급 레인: 지표 발표, FOMC, 잭슨홀 등 시의성 중요한 것만 짧은 주기로 수집
            # 전체 스윕(--once)과 별도
            import urgent
            items = await urgent.collect(client)
            if items:
                for i in items:
                    print(f"  · {i.title[:58]}  [{i.region_hint}]")
            await process_items(client, items, warm=False, dry_run=dry_run)
            return

        if once:
            # GitHub Actions 등 스케줄러용. 1회 수집 후 종료
            items = await collect_all(client)
            print(f"[once] {len(items)}건 수집"
                  f"{' — dry-run: 발행하지 않음' if dry_run else ''}")
            # NOTE: dry_run 빠뜨려서 --once --dry-run 이 실제 발행된 적 있음
            await process_items(client, items, warm=False, dry_run=dry_run)
            print("[once] 완료")
            return

        if settings.use_topics:
            import topics

            mapping = topics._load()
            if not mapping:
                print("[경고] USE_TOPICS=true 인데 topics.json 이 없습니다. "
                      "먼저 python setup_topics.py 를 실행하세요.")
            else:
                print(f"[topics] 탭 라우팅 활성: {mapping}")

        await asyncio.gather(
            exchange_loop(client),
            rss_loop(client),
        )


if __name__ == "__main__":
    asyncio.run(main())
