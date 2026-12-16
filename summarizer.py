"""Gemini(무료 티어)로 뉴스를 채널 포맷 JSON으로 변환.

기존 Claude 버전과 인터페이스 동일: summarize(item) -> dict | None.
Gemini SDK가 동기라 asyncio.to_thread 로 감싸서 async 유지.

무료 티어는 503(과부하)이 잦아서 백오프 재시도 + 대체 모델 폴백.
모델이 JSON 앞뒤에 설명을 붙이는 경우가 있어서 JSON 객체만 추출함.
"""
import asyncio
import json
import os
import re
import time

from google import genai
from google.genai import types

from config import settings
from models import NewsItem
from prompts import (
    BRIEFING_SYSTEM_PROMPT,
    INSIGHT_SYSTEM_PROMPT,
    SYSTEM_PROMPT,
    TERM_FIX_SYSTEM_PROMPT,
    build_insight_prompt,
    build_term_fix_prompt,
    build_user_prompt,
)

# NOTE: 타임아웃 없으면 응답 끊겨도 무한 대기. 백필이 이걸로 7시간 멈췄었음 (단위: ms)
client = genai.Client(
    api_key=settings.gemini_api_key,
    http_options=types.HttpOptions(timeout=90_000),
)

# 자료검색 탭 전용 클라이언트. 별도 키 없으면 위 client 재사용
# (이 경우 검색이 발행 한도를 같이 씀, config 주석 참고)
search_client = genai.Client(
    api_key=settings.gemini_search_api_key,
    http_options=types.HttpOptions(timeout=90_000),
) if settings.gemini_search_api_key else client

# 라이브러리 타임아웃이 안 먹을 때 대비한 상한(초)
CALL_TIMEOUT = 120

# 분당 한도는 모델별 (2026-08-29 확인):
#   quotaId = GenerateRequestsPerMinutePerProjectPerModel-FreeTier, quotaValue = 15
# NOTE: 예전엔 스로틀이 전역 하나라 모델 7개로 늘린 뒤 병목이 됨
# (모델 수 상관없이 분당 12건에 묶임). 그래서 모델별로 검.
RATE_LIMIT_RPM = 12          # 모델당. 실제 한도 15 에서 여유 둠
_MIN_GAP = 60.0 / RATE_LIMIT_RPM
_gate = asyncio.Lock()
_last_call: dict[str, float] = {}


async def _throttle(model: str, kind: str = "기타"):
    """모델별 직전 호출과 간격 유지.

    API 호출 직전에 항상 거치는 유일한 지점이라 호출 수 집계(_count)도 여기서 함.
    """
    _count(model, kind)
    async with _gate:
        now = asyncio.get_running_loop().time()
        wait = _MIN_GAP - (now - _last_call.get(model, 0.0))
        if wait > 0:
            await asyncio.sleep(wait)
        _last_call[model] = asyncio.get_running_loop().time()


# 라운드로빈 인덱스. 매번 같은 모델부터 쓰면 그 모델만 한도 소진되므로 시작점을 돌림
_rr = 0


# 모델별 하루 한도 (2026-10-01, 429 응답의 quotaValue 기준)
# 여기 없는 모델은 큰 쪽으로 가정 (새 모델 들어오면 먼저 써봄)
# NOTE: gemini-flash-lite-latest 는 gemini-3.5-flash-lite 별칭이라 한도 통 공유.
# 모델 이름은 7개지만 실제 한도 통은 6개
MODEL_DAILY_LIMIT = {
    "gemini-3.1-flash-lite": 500,
    "gemini-3.5-flash-lite": 500,
    "gemini-flash-lite-latest": 500,
    "gemini-3.6-flash": 20,
    "gemini-3.7-flash": 20,
    "gemini-3.5-flash": 20,
    "gemini-3-flash-preview": 20,
}
# 이 값 이하면 예비 모델. 큰 모델 다 막혔을 때만 사용
SMALL_LIMIT = 100


def _rotate(models: list[str]) -> list[str]:
    """모델 사용 순서 결정. 한도 큰 모델 먼저, 작은 모델은 예비.

    NOTE: 예전엔 균등하게 돌려써서 하루 20회짜리 4개가 초반 100여 회 만에 소진됨
    (2026-10-01 16~17시: 3.5-flash 19/20, 3.6-flash 18/20, flash-lite 두 통은 950회 남음).
    같은 등급 안에서는 라운드로빈 (분당 한도가 모델별이라서).
    """
    global _rr
    if len(models) < 2:
        return models
    big = [m for m in models if MODEL_DAILY_LIMIT.get(m, 500) > SMALL_LIMIT]
    small = [m for m in models if m not in big]
    if len(big) >= 2:
        _rr = (_rr + 1) % len(big)
        big = big[_rr:] + big[:_rr]
    elif len(small) >= 2:
        _rr = (_rr + 1) % len(small)
        small = small[_rr:] + small[:_rr]
    return big + small


# 한도 걸린 모델 -> 재시도 가능 시각
# NOTE: 예전엔 set 이라 한 번 걸리면 프로세스 끝날 때까지 제외됐음.
# 5시간 30분 루프로 바뀐 뒤 새벽 오류 한 번에 아침 내내 멈춤 (08:07 이후 3시간 발행 0).
# 구글 오류가 quotaId 는 PerDay 인데 retryDelay 26초인 경우도 있어서 쿨다운 방식으로 바꿈
COOLDOWN_SEC = int(os.getenv("MODEL_COOLDOWN_SEC", "900"))   # 15분
_exhausted: dict[str, float] = {}


# ---- API 호출 수 집계 ----
# NOTE: 요약 호출만 세면 하루 764회, 한도 합계 1,080회인데 실제로는 6개 통 다 소진됨.
# 긴급 레인(5분마다), translate_terms, 재시도, 비전 중 어디서 240회+ 더 나가는지 확인용.
# 호출 직전마다 (모델, 종류)별 +1, main 이 폴링 끝에 DB로 옮김
_calls: dict[str, int] = {}


def _count(model: str, kind: str) -> None:
    key = f"{model}|{kind}"
    _calls[key] = _calls.get(key, 0) + 1


def drain_calls() -> dict[str, int]:
    """누적 호출 수 반환 후 초기화."""
    global _calls
    out, _calls = _calls, {}
    return out


def _rest(model: str, seconds: float | None = None):
    _exhausted[model] = time.monotonic() + (seconds or COOLDOWN_SEC)


def _is_quota_exhausted(msg: str) -> bool:
    """분당 초과(잠시 후 회복)와 일일 한도 소진 구분.

    NOTE: 분당 메시지에도 'PerMinutePerProject...' 처럼 Per 가 들어가서 PerDay 로 정확히 판별.
    잘못 판정하면 멀쩡한 모델이 빠짐.
    """
    if "RESOURCE_EXHAUSTED" not in msg:
        return False
    return "PerDay" in msg and "PerMinute" not in msg


# 같은 한도 통 쓰는 별칭: 별칭 -> 실제 모델
# NOTE: 둘 다 후보에 두면 스로틀이 따로 걸려서 분당 429 가 더 남
MODEL_ALIAS = {
    "gemini-flash-lite-latest": "gemini-3.5-flash-lite",
}


def _candidates() -> list[str]:
    """시도할 모델 목록. 중복 제거 + 별칭은 실제 모델로 묶음(MODEL_ALIAS)."""
    out: list[str] = []
    seen: set[str] = set()
    for m in [settings.gemini_model, *FALLBACK_MODELS]:
        bucket = MODEL_ALIAS.get(m, m)
        if bucket in seen:
            continue
        seen.add(bucket)
        out.append(bucket)
    return out


def _usable(models: list[str]) -> list[str]:
    """현재 사용 가능한 모델만 반환. 쿨다운 끝난 모델은 다시 포함.

    NOTE: 예전엔 전부 소진이어도 목록 그대로 돌려서 건마다 429 를 모델 수만큼 받음.
    (당시 _throttle 전역이라 호출당 5초, 100여 건에 40분 걸려 job 타임아웃)
    쓸 모델 없으면 그냥 포기.
    """
    now = time.monotonic()
    return [m for m in models if _exhausted.get(m, 0) <= now]


def all_exhausted() -> bool:
    """쓸 수 있는 모델이 하나도 없으면 True.

    호출부에서 남은 항목을 요약 실패 대신 미처리로 두고 다음 실행에 넘기는 용도.
    """
    return not _usable(_candidates())


# 하루 한도(PerDay) 걸렸을 때 쿨다운
# NOTE: 예전엔 retryDelay(최대 90초)를 그대로 썼는데 일일 한도는 리셋(태평양 자정 = KST 16시)
# 전엔 안 풀림. all_exhausted() 가 계속 False 라 다음 실행으로 못 넘기고 헛돌았음
# (_usable() docstring 의 '40분 걸려 타임아웃' 이 이 증상)
DAILY_COOLDOWN_SEC = int(os.getenv("MODEL_DAILY_COOLDOWN_SEC", "3600"))


def _retry_after(msg: str) -> float:
    """429 응답에서 대기 시간 추출. 없으면 기본값."""
    m = re.search(r"retry in ([0-9.]+)s", msg) or re.search(r"'retryDelay': '(\d+)s'", msg)
    if m:
        try:
            return min(float(m.group(1)) + 2, 90)
        except ValueError:
            pass
    return 20.0

# 기본 모델 소진/과부하 시 순서대로 시도할 대체 모델
# 한도가 모델별이라 모델 늘리면 하루 처리량도 늘어남.
# 무료 티어 일일 한도 (2026-08-29, 429 응답의 quotaValue):
#   gemini-3.1-flash-lite   500건/일  (주 모델)
#   gemini-flash-latest      20건/일
#   나머지 flash 계열         20건/일
#
# 아래 3개는 같은 기사로 요약 품질 비교 후 추가
# (한국어, JSON 형식, 수치/인명 보존, 코멘트 문장 확인)
#   gemini-3.6-flash          최신 full flash. 문장 자연스럽고 맥락 파악 정확
#   gemini-flash-lite-latest  최신 lite 별칭. 3.1-flash-lite 와 한도 통 분리됨
#   gemini-3.5-flash-lite     안정적, 형식 준수 좋음
#
# 제외:
#   gemini-3.1-flash-lite-preview  주 모델과 한도 통 공유 (같이 소진)
#   gemma-4-*                      Gemini 계열 아님, 형제 모델이 빈 응답 준 적 있음
#   gemini-2.5-*                   퇴역 (generateContent 불가)
#
# 순서는 품질 순. 앞에서부터 쓰다 한도 걸리면 다음 모델로
FALLBACK_MODELS = ["gemini-3.1-flash-lite", "gemini-3.6-flash",
                   "gemini-flash-lite-latest", "gemini-3.5-flash-lite",
                   "gemini-3.7-flash", "gemini-3.5-flash", "gemini-3-flash-preview"]

_config = types.GenerateContentConfig(
    system_instruction=SYSTEM_PROMPT,
    response_mime_type="application/json",
    temperature=0.7,
    max_output_tokens=1500,
)

# 트위터 캡처용. 배경/영향/지켜볼 포인트까지 써서 출력 토큰 넉넉하게
# 사실 왜곡 줄이려고 temperature 낮춤
_insight_config = types.GenerateContentConfig(
    system_instruction=INSIGHT_SYSTEM_PROMPT,
    response_mime_type="application/json",
    temperature=0.4,
    max_output_tokens=3000,
)


def _retryable(err: Exception, msg: str) -> bool:
    """같은 모델로 재시도할 오류인지 판별.

    NOTE: 타임아웃도 재시도 대상. 빼면 한 번 느려졌을 때 바로 다른 모델로 넘어감.
    """
    if isinstance(err, (TimeoutError, asyncio.TimeoutError)):
        return True
    return ("503" in msg or "429" in msg or "UNAVAILABLE" in msg
            or "RESOURCE_EXHAUSTED" in msg)


def _extract_json(text: str) -> dict:
    """응답에서 JSON 객체만 뽑아서 파싱."""
    text = text.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if not m:
            raise
        return json.loads(m.group(0))


def _generate_sync(model: str, user_prompt: str) -> str:
    resp = client.models.generate_content(
        model=model, contents=user_prompt, config=_config
    )
    return resp.text or ""


def _generate_vision_sync(model: str, user_prompt: str, image: bytes | None,
                          mime: str) -> str:
    contents = [user_prompt] if image is None else [
        types.Part.from_bytes(data=image, mime_type=mime),
        user_prompt,
    ]
    resp = client.models.generate_content(
        model=model, contents=contents, config=_insight_config
    )
    return resp.text or ""


async def generate_json(system_prompt: str, user_prompt: str,
                        max_tokens: int = 2000, *,
                        use_search_key: bool = False) -> dict | None:
    """임의 시스템 프롬프트로 JSON 응답 받기 (다이제스트 등 범용).

    요약 경로와 동일하게 503/429 재시도 + 대체 모델 폴백.

    Args:
        use_search_key: True 면 자료검색 전용 키 사용. 키 없으면 발행용 client (한도 공유).
    """
    api = search_client if use_search_key else client
    config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        response_mime_type="application/json",
        temperature=0.4,
        max_output_tokens=max_tokens,
    )

    def _call(model: str) -> str:
        resp = api.models.generate_content(
            model=model, contents=user_prompt, config=config
        )
        return resp.text or ""

    models = _rotate(_usable(_candidates()))
    if not models:
        return None                      # 오늘 쓸 모델 없음, 헛호출 방지
    last_err = None
    for model in models:
        for attempt in range(3):
            try:
                await _throttle(model, "json")
                return _extract_json(
                    await asyncio.wait_for(asyncio.to_thread(_call, model), CALL_TIMEOUT)
                )
            except Exception as e:
                last_err = e
                msg = str(e)
                if _is_quota_exhausted(msg):
                    # 한도 걸림. 쿨다운 걸고 다음 모델로
                    if _exhausted.get(model, 0) <= time.monotonic():
                        wait = DAILY_COOLDOWN_SEC
                        _rest(model, wait)
                        left = [m for m in _usable(_candidates()) if m != model]
                        print(f"[모델] {model}(하루 {MODEL_DAILY_LIMIT.get(model,'?')}회) "
                              f"소진 — {wait/60:.0f}분 쉰다. "
                              + (f"남은 모델 {len(left)}개" if left
                                 else "**모든 모델 소진** — 다음 리셋은 KST 16시"))
                    break
                if _retryable(e, msg):
                    delay = _retry_after(msg) if "429" in msg or "RESOURCE_EXHAUSTED" in msg \
                        else 2 * (attempt + 1)
                    await asyncio.sleep(delay)
                    continue
                break

    print(f"[generate_json] 실패: {last_err}")
    return None


async def translate_terms(tokens: list[str]) -> dict[str, str] | None:
    """한국어로 안 바뀐 조각들의 한국어 표기 반환.

    Returns:
        None 이면 호출 자체 실패(한도 소진 등), 빈 dict 면 고칠 게 없음. 호출부에서 구분할 것.
    """
    if not tokens:
        return {}
    data = await generate_json(TERM_FIX_SYSTEM_PROMPT,
                               build_term_fix_prompt(tokens[:40]), max_tokens=800)
    if not data:
        return None
    terms = data.get("terms")
    if not isinstance(terms, dict):
        return None
    return {str(k): str(v) for k, v in terms.items() if k and v}


async def summarize_insight(item: NewsItem, posted_at: str) -> dict | None:
    """퍼온 글을 인사이트 JSON으로 변환.

    이미지 있으면 비전으로 캡처 읽고, 없으면 본문 텍스트만 사용.
    NOTE: 이미지 없어도 일반 뉴스 경로로 보내면 안 됨. 그쪽은 출처를 수집처 링크로
    찍어서 퍼온 채널이 출처로 표시됨.
    """
    user_prompt = build_insight_prompt(item.body, item.url, posted_at,
                                       has_image=bool(item.image))
    models = _rotate(_usable(_candidates()))
    if not models:
        return None                      # 오늘 쓸 모델 없음, 헛호출 방지
    last_err = None

    for model in models:
        for attempt in range(3):
            try:
                await _throttle(model, "insight")
                text = await asyncio.wait_for(
                    asyncio.to_thread(_generate_vision_sync, model, user_prompt,
                                      item.image, item.image_mime),
                    CALL_TIMEOUT,
                )
                data = _extract_json(text)
                if not data.get("relevant"):
                    return None
                data["_insight"] = True
                return data
            except Exception as e:
                last_err = e
                msg = str(e)
                if _is_quota_exhausted(msg):
                    # 한도 걸림. 쿨다운 걸고 다음 모델로
                    if _exhausted.get(model, 0) <= time.monotonic():
                        wait = DAILY_COOLDOWN_SEC
                        _rest(model, wait)
                        left = [m for m in _usable(_candidates()) if m != model]
                        print(f"[모델] {model}(하루 {MODEL_DAILY_LIMIT.get(model,'?')}회) "
                              f"소진 — {wait/60:.0f}분 쉰다. "
                              + (f"남은 모델 {len(left)}개" if left
                                 else "**모든 모델 소진** — 다음 리셋은 KST 16시"))
                    break
                if _retryable(e, msg):
                    delay = _retry_after(msg) if "429" in msg or "RESOURCE_EXHAUSTED" in msg \
                        else 2 * (attempt + 1)
                    await asyncio.sleep(delay)
                    continue
                break

    print(f"[insight] 실패 ({item.url}): {last_err}")
    return None


# 심층 요약용. bullet 10~16개라 출력 토큰 넉넉하게
# 사실 왜곡 줄이려고 temperature 낮춤
_briefing_config = types.GenerateContentConfig(
    system_instruction=BRIEFING_SYSTEM_PROMPT,
    response_mime_type="application/json",
    temperature=0.3,
    max_output_tokens=4000,
)


def _generate_briefing_sync(model: str, user_prompt: str) -> str:
    resp = client.models.generate_content(
        model=model, contents=user_prompt, config=_briefing_config
    )
    return resp.text or ""


async def summarize_briefing(item: NewsItem) -> dict | None:
    """FOMC, 연준 연설 같은 최상위 정책 이벤트 심층 요약.

    summarize() 와 프롬프트/출력 길이만 다름.
    """
    user_prompt = build_user_prompt(
        item.source, item.title, item.url, item.body, item.region_hint
    )
    models = _rotate(_usable(_candidates()))
    if not models:
        return None
    last_err = None
    for model in models:
        for attempt in range(3):
            try:
                await _throttle(model, "briefing")
                text = await asyncio.wait_for(
                    asyncio.to_thread(_generate_briefing_sync, model, user_prompt),
                    CALL_TIMEOUT,
                )
                data = _extract_json(text)
                if not data.get("relevant"):
                    return None
                return data
            except Exception as e:
                last_err = e
                msg = str(e)
                if _is_quota_exhausted(msg):
                    # NOTE: _exhausted 는 dict. 예전에 set 시절 .add() 가 남아 있어서
                    # 여기서 AttributeError 가 났고 심층 요약이 한도 걸리면 그냥 버려졌었음
                    if _exhausted.get(model, 0) <= time.monotonic():
                        wait = DAILY_COOLDOWN_SEC
                        _rest(model, wait)
                        left = [m for m in _usable(_candidates()) if m != model]
                        print(f"[모델] {model}(하루 {MODEL_DAILY_LIMIT.get(model,'?')}회) "
                              f"소진 — {wait/60:.0f}분 쉰다. "
                              + (f"남은 모델 {len(left)}개" if left
                                 else "**모든 모델 소진** — 다음 리셋은 KST 16시"))
                    break
                if _retryable(e, msg):
                    delay = _retry_after(msg) if "429" in msg or "RESOURCE_EXHAUSTED" in msg \
                        else 2 * (attempt + 1)
                    await asyncio.sleep(delay)
                    continue
                break
    print(f"[briefing] 실패 ({item.title[:40]}): {last_err}")
    return None


async def summarize(item: NewsItem, recent: list | None = None) -> dict | None:
    """뉴스 요약. 실패하거나 관련 없는 뉴스면 None.

    Args:
        recent: 이미 발행한 글 목록. 요약 호출에 같이 넣어서 중복 판정까지 한 번에 함
            (따로 물어보면 한도 두 배).
    """
    user_prompt = build_user_prompt(
        item.source, item.title, item.url, item.body, item.region_hint, recent
    )
    models = _rotate(_usable(_candidates()))
    if not models:
        return None                      # 오늘 쓸 모델 없음, 헛호출 방지
    last_err = None

    for model in models:
        for attempt in range(3):
            try:
                await _throttle(model, "summary")
                text = await asyncio.wait_for(
                    asyncio.to_thread(_generate_sync, model, user_prompt), CALL_TIMEOUT
                )
                data = _extract_json(text)
                if not data.get("relevant"):
                    return None
                return data
            except Exception as e:
                last_err = e
                msg = str(e)
                # 과부하/레이트리밋이면 잠깐 쉬고 재시도, 나머지는 다음 모델로
                if _is_quota_exhausted(msg):
                    # 한도 걸림. 쿨다운 걸고 다음 모델로
                    if _exhausted.get(model, 0) <= time.monotonic():
                        wait = DAILY_COOLDOWN_SEC
                        _rest(model, wait)
                        left = [m for m in _usable(_candidates()) if m != model]
                        print(f"[모델] {model}(하루 {MODEL_DAILY_LIMIT.get(model,'?')}회) "
                              f"소진 — {wait/60:.0f}분 쉰다. "
                              + (f"남은 모델 {len(left)}개" if left
                                 else "**모든 모델 소진** — 다음 리셋은 KST 16시"))
                    break
                if _retryable(e, msg):
                    delay = _retry_after(msg) if "429" in msg or "RESOURCE_EXHAUSTED" in msg \
                        else 2 * (attempt + 1)
                    await asyncio.sleep(delay)
                    continue
                break  # 파싱 실패 등은 다음 모델로

    print(f"[summarizer] 실패 ({item.title[:40]}): {last_err}")
    return None
