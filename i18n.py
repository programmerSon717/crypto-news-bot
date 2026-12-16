"""발행문 고정 표시 문구 모음.

영문판은 별도 리포(programmerSon717/crypto-news-bot-en), 코드 공유 안 함.

NOTE: 한국어 값은 이 파일 생기기 전 코드에 하드코딩돼 있던 문자열 그대로임.
한 글자라도 바뀌면 발행문이 달라짐. tests/ko_snapshot.py 로 매번 대조.
"""
import os

LOCALE = os.getenv("LOCALE", "ko").lower()

# 탭 표시 이름. 키는 모델 분류값이라 언어 무관하게 고정 (라우팅 코드 안 건드리려고)
# 실제 이름은 topics.py 에 있음. 영문판 분리 후 여기는 비워 둠
TAB_NAMES: dict[str, dict[str, str]] = {}

STRINGS = {
    "ko": {
        "section_default": "주요내용",
        "update": "업데이트",
        "source_link": "기사 원문",
        "posted": "게시",
        "insight_context": "배경",
        "insight_impact": "영향",
        "insight_watch": "지켜볼 포인트",
        "author_original": "원문",
        "digest_title": "정리",
        "digest_count": "이 시간대 발행 {n}건",
        "overview_title": "브리핑",
        "overview_by_cat": "카테고리별",
        "overview_count": "이 시간대 총 {n}건",
    },
    "en": {
        "section_default": "Key points",
        "update": "Update",
        "source_link": "Read the original",
        "posted": "published",
        "insight_context": "Context",
        "insight_impact": "Impact",
        "insight_watch": "What to watch",
        "author_original": "original post",
        "digest_title": "recap",
        "digest_count": "{n} published this hour",
        "overview_title": "briefing",
        "overview_by_cat": "By tab",
        "overview_count": "{n} in total this hour",
    },
}


def T(key: str) -> str:
    """표시 문구 조회. 없는 키는 한국어로 fallback (빈 문구 방지)."""
    return STRINGS.get(LOCALE, STRINGS["ko"]).get(key) or STRINGS["ko"][key]


def tab_names() -> dict | None:
    """현재 언어 탭 이름표. 한국어면 None (topics.py 값 사용)."""
    return TAB_NAMES.get(LOCALE)
