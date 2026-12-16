"""긴급 레인. 지표 발표, FOMC, 잭슨홀 등 시간 민감한 건 즉시 수집.

일반 폴링(소스 60여 곳, 20분 주기)으로는 지표 발표가 최대 20분 늦음.
2026-08-28 워시 의장 잭슨홀 연설(23:00 KST)이 그날 폴링에 안 잡힌 적 있음.
소스 몇 곳만 짧은 주기로 따로 돌림. 전체 스윕과 분리돼 있어 일반 파이프라인 동작/비용엔 영향 없음.
"""
import re

import httpx

from collectors import fed_speech, rss, te_calendar, tradingeconomics
from config import settings
from models import NewsItem

# 지표/정책 이벤트 대상 탭. 미국은 미국매크로(키 US Rates), 나머지는 글로벌매크로.
# NOTE: 예전엔 전부 Global Macro 였는데 미국 건은 미국매크로 탭에 모아달라는 요청으로 분리.
#   country.enforce() 도 같은 방향으로 보정함.
US_TAB = "US Rates"
TARGET_TAB = "Global Macro"

# FOMC, 미국 거시, 잭슨홀은 이슈 탭에도 같이 올림 (사용자 요청, 조회 제일 많은 탭)
MIRROR_TAB = "이슈"

# 미러 대상 판정용 미국 키워드
_US = re.compile(
    r"미국|美|연준|연방준비|\bfed\b|\bfomc\b|united states|\bu\.s\.|\bUS\b|"
    r"워시|잭슨홀|jackson\s?hole")


def is_us(title: str, region_hint: str) -> bool:
    return bool(_US.search(f"{title} {region_hint}"))


def target_tab(title: str, region_hint: str) -> str:
    """미국이면 미국매크로 탭, 아니면 글로벌매크로 탭."""
    return US_TAB if is_us(title, region_hint) else TARGET_TAB


def should_mirror(label: str, title: str, region_hint: str) -> bool:
    """이슈 탭 미러 여부.

    대상은 FOMC, 잭슨홀, 미국 거시. 다른 나라 지표는 매크로 탭에만.
    """
    if label in ("FOMC", "잭슨홀"):
        return True
    return is_us(title, region_hint)

# 제목 매칭되면 긴급 처리. 본문은 안 봄 (크립토 기사에 스친 언급까지 걸려서 오탐 급증)
# NOTE: 단순 단어 매칭은 누락이 많아 정규식 사용. 놓쳤던 예:
#   "연준 선호 인플레이션 지표, 7월에도 목표치 상회" (PCE 발표인데 PCE 단어 없음)
#   "체코 경제, 2분기 0.4% 성장" (GDP 발표인데 성장률 아님)
#   인플레이션 단독으로 걸면 논평까지 걸려서 상승/둔화/지표/기록 등과 같이 있을 때만.
KEYWORDS: dict[str, str] = {
    "CPI":   r"소비자\s?물가|\bcpi\b|인플레이션.{0,25}(상승|하락|둔화|가속|지표|기록|예상|%)|기조적\s?인플레",
    "PCE":   r"\bpce\b|개인\s?소비\s?지출",
    "PPI":   r"생산자\s?물가|\bppi\b",
    "고용":   r"비농업|고용\s?(지표|보고서|동향|시장)|노동\s?시장|실업률|실업수당|nonfarm|non-farm|unemployment|payroll",
    "PMI":   r"\bism\b|\bpmi\b|구매관리자",
    "GDP":   r"\bgdp\b|국내총생산|성장률|\d\s?분기[^,]{0,30}성장",
    "FOMC":  r"\bfomc\b|연방공개시장위원회|금리\s?(결정|인상|인하|동결|경로)|기준금리|점도표|매파|비둘기파|긴축|완화\s?기조|양적\s?긴축|\bqt\b|\bqe\b",
    "유동성": r"신용\s?스프레드|대출\s?(기준|태도)|자금\s?조달|기업\s?자금|금융\s?여건|유동성",
    "잭슨홀": r"잭슨홀|jackson\s?hole",
    # 트럼프 발언은 크립토/거시에 바로 반영됨. 관세, 이민 등 무관한 기사로 도배되지 않게
    # 주제어랑 같이 있을 때만 매칭.
    "트럼프": r"(트럼프|trump).{0,40}(암호화폐|가상자산|크립토|비트코인|블록체인|스테이블코인|crypto|bitcoin|"
             r"연준|\bfed\b|금리|인플레이션|관세.{0,10}물가|고용|실업|증시|달러)|"
             r"(암호화폐|가상자산|크립토|비트코인|블록체인|연준|금리|인플레이션).{0,40}(트럼프|trump)",
}
_COMPILED = {k: re.compile(v, re.I) for k, v in KEYWORDS.items()}


def urgency_of(title: str) -> str | None:
    """제목에 해당하는 긴급 라벨 반환. 없으면 None."""
    t = title or ""
    for label, pat in _COMPILED.items():
        if pat.search(t):
            return label
    return None


async def collect(client: httpx.AsyncClient) -> list[NewsItem]:
    """긴급 소스 수집 후 지표/정책 이벤트만 반환.

    - Trading Economics: category 필드로 지표 종류 판정. 나라별 지표 발표 주 소스
    - RSS(투자, 연준): 제목 정규식으로 판정. FOMC 성명, 연준 발언, 잭슨홀 등 정책 이벤트용
    """
    hits: list[NewsItem] = []

    # ---- 1. 지표 발표 수치 (캘린더) ----
    # 기사보다 빠름. 발표 즉시 실제/예상/직전 값이 채워짐.
    # 발표 후 창(기본 45분) 지난 이벤트는 제외.
    for it in await te_calendar.fetch(client):
        it.force_category = target_tab(it.title, it.region_hint)
        if should_mirror("지표", it.title, it.region_hint):
            it.mirror_to = MIRROR_TAB
        hits.append(it)

    # ---- 2. 지표 발표 기사 (구조화 판정) ----
    for it in await tradingeconomics.fetch(client):
        label = it.region_hint.split("/")[0].removeprefix("지표:") or "지표"
        it.force_category = target_tab(it.title, it.region_hint)
        if should_mirror(label, it.title, it.region_hint):
            it.mirror_to = MIRROR_TAB
        hits.append(it)

    # ---- 3. 연준 연설 본문 ----
    # NOTE: press_all.xml 에 연설이 없어서 잭슨홀 원문은 못 나가고 "연설 시작" 속보만 나갔었음.
    #   전용 피드 + 본문 수집으로 해결.
    for it in await fed_speech.fetch(client):
        it.force_category = US_TAB     # 연준은 항상 미국
        it.mirror_to = MIRROR_TAB      # 연준 발언은 항상 이슈 탭에도
        it.deep = True                 # 심층 요약 (bullet 10~16개)
        hits.append(it)

    # ---- 4. 정책 이벤트 (제목 판정) ----
    rss_items = await rss.fetch_all(client, settings.urgent_sources)
    for it in rss_items:
        label = urgency_of(it.title)
        if not label:
            continue
        it.region_hint = f"{it.region_hint}/긴급:{label}".lstrip("/")
        it.force_category = target_tab(it.title, it.region_hint)
        if should_mirror(label, it.title, it.region_hint):
            it.mirror_to = MIRROR_TAB
        # FOMC 성명, 잭슨홀은 문장 단위로 보는 건이라 심층 요약
        if label in ("FOMC", "잭슨홀"):
            it.deep = True
        hits.append(it)

    mirrored = sum(1 for i in hits if i.mirror_to)
    if hits or rss_items:
        print(f"[긴급] 지표·정책 이벤트 {len(hits)}건 "
              f"(그중 {mirrored}건은 {MIRROR_TAB} 탭에도 발행)")
    return hits
