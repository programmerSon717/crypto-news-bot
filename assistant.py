"""자료검색. 봇에게 1:1로 질문하면 발행 이력에서 찾아서 답함.

    python main.py --answer                # 기본 240초 동안 질문을 받는다
    python main.py --answer --seconds 60
    python main.py --ask "체인링크 요번에 업뎃된거 뭐임?"   # 콘솔에서 시험

구조:
    질문 -> 검색(코드, 무료) -> 판단(모델 1회) -> 요약 + 원본 글 링크

검색은 코드, 판단은 모델. search 가 BM25 로 후보 6건 뽑고 모델은 그중 맞는 걸 골라
한두 문장으로 답함. 원문은 이미 채널에 있으니 본문은 다시 안 쓰고 링크만 보냄
(발행 때 저장한 message_id, thread_id 로 생성. search.channel_link).
모델은 고르기만 함. 후보 밖 내용을 말하면 틀려도 검증할 방법이 없어서.

한도:
    발행용 Gemini 무료 한도를 이 기능이 잡아먹으면 안 됨 (발행 멈추는 것보단 검색이 투박한 게 나음).
    - 질문 1건당 모델 호출 1회 (고르기 + 답 한 번에)
    - 하루 DAILY_BUDGET 회 넘으면 모델 없이 검색 결과만
    - 한도 소진된 날(summarizer.all_exhausted)도 검색 결과만
    모델 없어도 기능은 동작함. 답변 문장만 빠짐.

왜 그룹 탭이 아니라 1:1 인지:
    처음엔 자료검색 토픽에서 주고받았는데 텔레그램 그룹 토픽은 전부 공개라
    A가 뭘 검색했는지 B, C가 다 보고 ALL 탭에도 쌓임. 사람별로 다른 화면을 줄 방법 없음.
    그래서 질문/답은 봇과의 1:1 에서만. 그룹 탭에 질문하면 답 대신 "1:1로 물어보라" 안내만 함.
    단, 텔레그램은 봇이 먼저 말을 못 걸어서 사용자가 한 번 봇 대화 열고 시작을 눌러야 함(1회).

사용 가능 대상:
    그룹 멤버만. 1:1 은 누구나 열 수 있으니 getChatMember 로 뉴스 그룹 멤버인지 확인하고
    아니면 응답 안 함 (회사 뉴스 아카이브라 외부 공개 금지). 확인 결과는 잠깐 캐시.

설정:
    1. 사용자마다 봇과 1:1 대화 열고 시작 누르기(1회). 이걸로 끝.
    2. (선택) python setup_topics.py 로 자료검색 탭 만들어두면 거기 질문한 사람에게
       1:1 안내함. 탭 없어도 1:1 은 그냥 됨.
    3. (권장) GEMINI_SEARCH_API_KEY 따로 설정. 없으면 답변 생성이 발행 몫 한도를 깎음(config 주석 참고).

webhook 과 같이 못 씀:
    getUpdates 는 webhook 설정돼 있으면 409 로 실패. 지금은 webhook 안 써서 문제 없음.
    나중에 webhook 으로 옮기면 수신부만 바꾸면 되고 compose() 는 그대로 사용 가능.
"""

import asyncio
import os
import re
import time
from datetime import datetime, timedelta, timezone

import httpx

import publisher
import search
import summarizer
from config import settings
from prompts import ANSWER_SYSTEM_PROMPT, build_answer_prompt

TOPIC_NAME = "자료검색"


def _bot_token() -> str:
    """질문 받는 봇 토큰. 지정 없으면 발행 봇 사용."""
    return settings.assistant_bot_token or settings.telegram_bot_token


def _api(method: str, token: str | None = None) -> str:
    return f"https://api.telegram.org/bot{token or _bot_token()}/{method}"


def _bot_id(token: str) -> str:
    """토큰 앞부분(봇 id). offset 을 봇별로 저장하는 데 사용.

    봇 바꾸면 update_id 체계가 달라서 이전 offset 쓰면 안 됨.
    """
    return (token or "").split(":", 1)[0] or "0"

# 모델에 넘길 후보 수 (늘려도 정확도는 그대로, 토큰만 늘어남)
CANDIDATES = int(os.getenv("ANSWER_CANDIDATES", "6"))
# 답에 붙일 원본 글 최대 개수
MAX_LINKS = int(os.getenv("ANSWER_MAX_LINKS", "3"))
# 하루 모델 호출 상한 (발행 한도 보호용, 모듈 docstring 참고)
DAILY_BUDGET = int(os.getenv("ANSWER_DAILY_BUDGET", "60"))
# getUpdates 롱폴링 대기(초), 텔레그램 권장 범위
POLL_TIMEOUT = int(os.getenv("ANSWER_POLL_TIMEOUT", "25"))

_CMD = re.compile(r"^/(찾아|검색|ask|find)(@\S+)?\s*")


# ---- 한도 계산 ----

KST = timezone(timedelta(hours=9))


def _today() -> str:
    """KST 기준 날짜 (발행 한도와 기준 맞춤)."""
    return datetime.now(tz=KST).strftime("%Y-%m-%d")


def _budget_left(store) -> int:
    day, _, used = store.kv_get("answer_budget", "::0").partition(":")
    used = used.lstrip(":")
    if day != _today():
        return DAILY_BUDGET
    try:
        return max(0, DAILY_BUDGET - int(used or 0))
    except ValueError:
        return DAILY_BUDGET


def _budget_spend(store) -> None:
    left = _budget_left(store)
    used = DAILY_BUDGET - left + 1
    store.kv_set("answer_budget", f"{_today()}::{used}")


# ---- 답변 생성 ----

async def compose(store, question: str, now: float | None = None) -> str:
    """질문에 대한 답변 메시지(HTML) 생성. 모델 못 쓰면 검색 결과만."""
    idx = search.index(store)
    hits = idx.search(question, limit=CANDIDATES, now=now)
    if not hits:
        return ("🔍 발행 이력에서 관련 기사를 못 찾았습니다.\n"
                "고유명사(프로젝트·기관 이름)를 넣어 다시 물어보시면 더 잘 찾습니다.")

    answer = ""
    picked = list(range(min(MAX_LINKS, len(hits))))
    # 모델이 맞는 게 없다고 한 경우 후보를 관련 글로 보여주지 않음
    # (없다면서 기사 세 건 붙이면 그게 답인 줄 앎)
    nothing_fits = False

    may_call = _budget_left(store) > 0 and not summarizer.all_exhausted()
    if may_call:
        data = await summarizer.generate_json(
            ANSWER_SYSTEM_PROMPT, build_answer_prompt(question, hits),
            max_tokens=900, use_search_key=True,
        )
        _budget_spend(store)
        if data:
            answer = (data.get("answer") or "").strip()
            raw = data.get("picks") or []
            # 범위 밖 번호가 가끔 옴. 그냥 버림
            idxs = [int(i) for i in raw
                    if isinstance(i, (int, str)) and str(i).isdigit()
                    and 0 <= int(i) < len(hits)]
            if idxs:
                picked = list(dict.fromkeys(idxs))[:MAX_LINKS]
            elif answer:
                # 답은 있는데 고른 게 없음 = 맞는 기사 없음
                nothing_fits = True
                picked = picked[:2]

    return render(question, hits, picked, answer, nothing_fits)


def render(question: str, hits: list[dict], picked: list[int], answer: str,
           nothing_fits: bool = False) -> str:
    import html as _h
    e = _h.escape

    parts = [f"🔍 <b>{e(question[:120])}</b>", ""]
    if answer:
        parts += [e(answer), ""]
    else:
        # 모델 못 쓴 경우. 답 문장 없는 이유 표시
        parts += ["<i>검색 결과만 보여드립니다 (요약 한도 소진)</i>", ""]

    parts.append("🤔 <b>혹시 이건가요</b>" if nothing_fits
                 else "📎 <b>관련 발행글</b>")
    for n in picked:
        h = hits[n]
        when = time.strftime("%m-%d %H:%M", time.localtime(h["published_at"]))
        link = search.channel_link(settings.telegram_channel_id,
                                   h["message_id"], h["thread_id"])
        title = e(h["headline"])
        head = f'<a href="{link}">{title}</a>' if link else title
        tail = f" <i>(같은 사건 {h['dupes'] + 1}건)</i>" if h["dupes"] else ""
        parts.append(f"• {head}\n   <i>{when} · {e(h['category'])}</i>{tail}")
    return "\n".join(parts)


# ---- 텔레그램 수신 ----

def thread_id() -> int | None:
    """자료검색 토픽 thread id. topics.json 에 없으면 None."""
    import topics
    return topics.load().get(TOPIC_NAME)


# 멤버 확인 캐시 {user_id: (확인시각, 멤버여부)}
_member_cache: dict[int, tuple[float, bool]] = {}
MEMBER_TTL = 3600.0

OK_STATUS = {"creator", "administrator", "member", "restricted"}


async def _is_member(client: httpx.AsyncClient, user_id: int) -> bool:
    """뉴스 그룹 멤버 여부 확인 (외부인 1:1 차단용)."""
    hit = _member_cache.get(user_id)
    if hit and time.time() - hit[0] < MEMBER_TTL:
        return hit[1]
    # 검색 봇은 그룹에 없을 수 있어서 발행 봇 토큰으로 조회
    url = _api("getChatMember", settings.telegram_bot_token)
    try:
        r = await client.get(url, params={"chat_id": settings.telegram_channel_id,
                                          "user_id": user_id}, timeout=20)
        ok = (r.json().get("result") or {}).get("status") in OK_STATUS
    except (httpx.HTTPError, ValueError) as exc:
        print(f"[자료검색] 멤버 확인 실패({user_id}): {exc}")
        return False
    _member_cache[user_id] = (time.time(), ok)
    return ok


def guide_line() -> str:
    """질문 위치 안내 문구."""
    name = settings.assistant_bot_username.lstrip("@")
    return (f"👉 @{name} 대화창을 열고 물어보세요 (처음 한 번 '시작')"
            if name else "저와의 대화창을 열고 같은 질문을 보내 주세요.")


async def _send(client: httpx.AsyncClient, chat_id, text: str,
                thread_id: int | None = None, reply_to: int | None = None,
                token: str | None = None):
    """임의 대화로 전송. publisher.send_raw 는 뉴스 그룹 전용이라 별도 구현."""
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
               "link_preview_options": {"is_disabled": True}}
    if thread_id:
        payload["message_thread_id"] = thread_id
    if reply_to:
        payload["reply_parameters"] = {"message_id": reply_to}
    url = _api("sendMessage", token)
    try:
        r = await client.post(url, json=payload, timeout=30)
        if r.status_code != 200:
            print(f"[자료검색] 전송 실패 {r.status_code}: {r.text[:140]}")
    except httpx.HTTPError as exc:
        print(f"[자료검색] 전송 오류: {exc}")


async def _get_updates(client: httpx.AsyncClient, offset: int) -> list[dict]:
    url = _api("getUpdates")
    try:
        r = await client.post(url, json={
            "offset": offset, "timeout": POLL_TIMEOUT, "limit": 20,
            "allowed_updates": ["message"],
        }, timeout=POLL_TIMEOUT + 15)
    except httpx.HTTPError as exc:
        print(f"[자료검색] getUpdates 통신 실패: {exc}")
        return []
    if r.status_code != 200:
        print(f"[자료검색] getUpdates {r.status_code}: {r.text[:160]}")
        return []
    return r.json().get("result", [])


def _classify(msg: dict, tid: int | None) -> tuple[str, str] | None:
    """메시지 출처 분류.

    Returns:
        (출처, 질문) 또는 None.
        "dm": 1:1 대화. 여기서만 답함
        "group": 자료검색 탭. 내용이 다 보여서 1:1 안내만 함
    """
    chat = msg.get("chat") or {}
    if (msg.get("from") or {}).get("is_bot"):
        return None

    text = (msg.get("text") or msg.get("caption") or "").strip()
    text = _CMD.sub("", text).strip()
    if not text or text.startswith("/"):
        return None
    text = text[:300]

    if chat.get("type") == "private":
        return "dm", text
    if str(chat.get("id")) == str(settings.telegram_channel_id):
        if tid and msg.get("message_thread_id") == tid:
            return "group", text
    return None


async def run(client: httpx.AsyncClient, store, seconds: int = 240,
              dry_run: bool = False) -> None:
    """seconds 동안 질문 받아서 답변.

    발행 루프(bot.yml)가 스윕 사이사이 호출함. 길게 한 번보다 짧게 여러 번이 응답 빠름.
    답은 1:1 로만 보냄. 그룹 탭 질문엔 안내만 (모듈 docstring 참고).
    """
    tid = thread_id()
    # NOTE: offset 은 봇별로 저장. 봇 바꾸면 update_id 체계가 달라서
    #   이전 봇 offset 쓰면 새 질문을 통째로 건너뜀
    okey = f"answer_offset:{_bot_id(_bot_token())}"
    offset = int(store.kv_get(okey, "0") or 0)
    deadline = time.monotonic() + seconds
    answered = 0
    nudged = 0

    while time.monotonic() < deadline:
        updates = await _get_updates(client, offset)
        if not updates:
            continue
        for up in updates:
            offset = max(offset, up.get("update_id", 0) + 1)
            msg = up.get("message") or {}
            got = _classify(msg, tid)
            if not got:
                continue
            where, question = got
            user = (msg.get("from") or {}).get("id")

            if where == "group":
                # 여기 답하면 다 보이니까 안내만
                nudged += 1
                if not dry_run:
                    await _send(client, msg["chat"]["id"],
                                "🔒 검색 결과는 <b>1:1 대화</b>로만 보내 드립니다.\n"
                                "여기서 답하면 다른 분들께도 보이기 때문입니다.\n\n"
                                + guide_line(),
                                thread_id=tid, reply_to=msg.get("message_id"),
                                token=settings.telegram_bot_token)
                continue

            # ---- 1:1 ----
            if not await _is_member(client, user):
                print(f"[자료검색] 그룹 멤버가 아니라 거절: {user}")
                if not dry_run:
                    await _send(client, msg["chat"]["id"],
                                "이 봇은 뉴스 그룹 멤버만 쓸 수 있습니다.")
                continue

            print(f"[자료검색] 질문(1:1 {user}): {question[:50]}")
            text = await compose(store, question)
            if dry_run:
                print(text)
            else:
                await _send(client, msg["chat"]["id"], text,
                            reply_to=msg.get("message_id"))
            answered += 1
        # NOTE: offset 은 답한 뒤 저장. 중간에 죽으면 같은 질문 다시 받음
        #   (누락보다 중복 답변이 나음)
        store.kv_set(okey, str(offset))

    if answered or nudged:
        print(f"[자료검색] 1:1 답변 {answered}건 · 그룹 안내 {nudged}건 "
              f"(남은 모델 한도 {_budget_left(store)}회)")


async def ask_once(store, question: str) -> None:
    """콘솔 테스트용 단건 질의 (텔레그램 안 거침)."""
    print(await compose(store, question))


def main() -> None:                      # pragma: no cover
    """python assistant.py "질문" 으로 실행."""
    import sys
    from store import Store
    q = " ".join(sys.argv[1:])
    if not q:
        sys.exit('사용법: python assistant.py "질문"')
    asyncio.run(ask_once(Store(settings.db_path), q))


if __name__ == "__main__":               # pragma: no cover
    main()
