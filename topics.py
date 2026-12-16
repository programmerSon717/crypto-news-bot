"""포럼 토픽(탭) 관리.

텔레그램 Topics 는 슈퍼그룹 전용 (채널 type=channel 에서는 불가).
대상 채팅은 '주제(Topics)' 켜진 그룹이어야 함.

생성한 토픽의 message_thread_id 는 topics.json 에 캐시 (재실행 시 중복 생성 방지).
'All' 탭은 텔레그램이 자동으로 보여주므로 생성 안 함.
"""
import json
import os

import httpx

import i18n
from config import settings

API = f"https://api.telegram.org/bot{settings.telegram_bot_token}"

# 카테고리 -> (토픽 이름, 아이콘 색상)
# NOTE: 키는 모델이 뱉는 분류값이라 절대 바꾸지 말 것.
#   바꾸면 prompts.py 분류 기준, country.py, main.normalize_category 전부 어긋남.
#   표시 이름만 바꾸는 건 OK (라우팅은 키 기준).
# NOTE: 이미 만든 탭 이름은 여기 고쳐도 안 바뀜. editForumTopic 으로 따로 변경 (2026-08-28 에 처리함).
# 색상은 텔레그램 허용 6색 중 선택 (중복 가능)
#   0x6FB9F0 파랑  0xFFD67E 노랑  0xCB86DB 보라
#   0x8EEE98 초록  0xFF93B2 분홍  0xFB6F5F 빨강
# 주요 관심국은 나라별 탭, 나머지 국가/국제기구는 '해외정책'.
# 키(내부 식별자)는 모델 분류값이므로 탭 이름과 동일하게 유지.
CATEGORIES = {
    "국내정책": ("🇰🇷한국정책", 0x6FB9F0),
    "US Policy": ("🇺🇸미국정책", 0xFB6F5F),
    "Japan Policy": ("🇯🇵일본정책", 0xFF93B2),
    "Hong Kong Policy": ("🇭🇰홍콩정책", 0xFB6F5F),
    "Singapore Policy": ("🇸🇬싱가폴정책", 0x8EEE98),
    "UAE Policy": ("🇦🇪UAE정책", 0x8EEE98),
    "Vietnam Policy": ("🇻🇳베트남정책", 0xFFD67E),
    "해외정책": ("🌎해외정책", 0xFFD67E),
    # 금리/증시는 '이슈'에 묻히기 쉬워서 분리
    "Korea Rates": ("🇰🇷한국매크로", 0x6FB9F0),
    "US Rates": ("🇺🇸미국매크로", 0xFB6F5F),
    "Korea Equities": ("🇰🇷한국증시", 0x6FB9F0),
    "US Equities": ("🇺🇸미국증시", 0xFB6F5F),
    # 중국은 물량이 많아서 분리 (인민은행, 위안화, 규제, 상하이/항셍)
    "China": ("🇨🇳중국정책", 0xFB6F5F),
    # 미/한/중 외 국가의 거시지표, 통화정책 (일본은행, ECB 등)
    # NOTE: 이 탭 없으면 모델이 갈 곳 없는 뉴스를 US Rates 로 밀어넣음
    "Global Macro": ("🌐글로벌매크로", 0xCB86DB),
    # 거래소 관련 (상장, 폐지, 유의종목, 입출금 중단, 수수료 정책, 해킹, 규제 조치)
    "거래소이슈": ("🏦거래소이슈", 0xFFD67E),
    "이슈": ("🚨주요이슈", 0xCB86DB),
}

# 영문판: 키/색상/순서는 그대로, 표시 이름만 교체. 한국어면 tab_names() 가 None
_names = i18n.tab_names()
if _names:
    CATEGORIES = {k: (_names.get(k, n), c) for k, (n, c) in CATEGORIES.items()}


# 뉴스 안 들어가는 탭 (ensure_topics 에서 생성만, 분류에는 안 씀)
# NOTE: CATEGORIES 에 넣지 말 것. 거기 키는 분류값/라우팅/다이제스트/해시태그 기준이라
#   섞으면 모델이 뉴스를 이 탭으로 보냄.
EXTRA_TOPICS = {
    "자료검색": ("🔍자료검색", 0x8EEE98),
}


def _load() -> dict:
    if os.path.exists(settings.topics_file):
        with open(settings.topics_file, encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save(data: dict):
    with open(settings.topics_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


async def ensure_topics(client: httpx.AsyncClient) -> dict:
    """카테고리별 토픽을 생성(없을 때만)하고 {카테고리: thread_id} 를 반환."""
    cache = _load()
    for cat, (name, color) in {**CATEGORIES, **EXTRA_TOPICS}.items():
        if cat in cache:
            continue
        r = await client.post(
            f"{API}/createForumTopic",
            json={
                "chat_id": settings.telegram_channel_id,
                "name": name,
                "icon_color": color,
            },
            timeout=15,
        )
        data = r.json()
        if not data.get("ok"):
            raise RuntimeError(f"토픽 생성 실패({name}): {data.get('description')}")
        cache[cat] = data["result"]["message_thread_id"]
        print(f"[topics] 생성됨: {name} (thread_id={cache[cat]})")
    _save(cache)
    return cache


def load() -> dict:
    """topics.json 내용 반환. {탭 이름: thread_id}"""
    return _load()


def thread_id_for(category: str) -> int | None:
    """카테고리의 thread_id 반환. 토픽 미사용이면 None."""
    if not settings.use_topics:
        return None
    return _load().get(category)
