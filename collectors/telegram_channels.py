"""다른 텔레그램 채널을 소스로 수집(Telethon).

봇 API 로는 남의 채널을 못 읽어서 개인 계정(User API) 사용.
my.telegram.org 에서 API_ID / API_HASH 발급 후 최초 1회 로그인(전화번호+코드) 필요.
세션은 tg_session.session 에 저장돼서 이후 자동 로그인.

NOTE: 개인 계정 자동화는 과하게 쓰면 텔레그램 정책상 제한될 수 있음. 읽기 전용 + 저빈도로만 사용.
"""
import os

from models import NewsItem

_client = None


async def _get_client():
    """로그인된 Telethon 클라이언트 반환. 설정/세션 없으면 None.

    NOTE: start() 는 미인증이면 stdin 으로 전화번호 물어보면서 무한 대기함.
    백그라운드/CI 에선 그대로 멈추니까 connect() 후 인증 여부만 보고 미인증이면 스킵.
    (로그인은 tg_login.py 로 직접 1회)
    """
    global _client
    from config import settings

    if not (settings.tg_api_id and settings.tg_api_hash):
        return None
    if not os.path.exists("tg_session.session"):
        return None

    if _client is None:
        from telethon import TelegramClient

        c = TelegramClient("tg_session", int(settings.tg_api_id), settings.tg_api_hash)
        await c.connect()
        if not await c.is_user_authorized():
            print("[telegram] 세션 미인증 — python tg_login.py 로 로그인하세요. 이번엔 건너뜁니다.")
            await c.disconnect()
            return None
        _client = c
    return _client


async def _to_item(client, entity, ch, msg, with_image: bool) -> NewsItem | None:
    """텔레그램 메시지 1건을 NewsItem 으로 변환. 대상 아니면 None.

    대부분 트위터 캡처 + 한 줄 코멘트라 본문이 이미지 안에 있음.
    사진 있는 글은 캡션 짧아도 살리고 이미지 같이 보냄.
    """
    text = (msg.message or "").strip()
    has_photo = msg.photo is not None

    # 사진 없고 캡션도 짧으면 스킵 (이모지, 인사 등)
    if not has_photo and len(text) < 40:
        return None

    uname = getattr(entity, "username", None) or str(entity.id)
    title = (text.split("\n")[0][:120] if text else f"[트위터 캡처] {uname}:{msg.id}")

    image = None
    if has_photo and with_image:
        try:
            image = await client.download_media(msg, file=bytes)
        except Exception as e:
            print(f"[telegram:{ch}] 이미지 다운로드 실패(msg {msg.id}): {e}")

    return NewsItem(
        source=f"TG:{ch}",
        unique_id=f"{uname}:{msg.id}",
        title=title,
        url=f"https://t.me/{uname}/{msg.id}",
        body=text[:2000],
        region_hint="",
        published_at=msg.date.timestamp() if msg.date else None,
        image=image,
        image_mime="image/jpeg",
    )


async def fetch(limit_per_channel: int = 10, with_image: bool = True) -> list[NewsItem]:
    from config import settings

    channels = settings.tg_source_channels
    if not channels:
        return []

    try:
        client = await _get_client()
        if client is None:
            return []
    except Exception as e:
        print(f"[telegram] 로그인 실패: {e}")
        return []

    items: list[NewsItem] = []
    for ch in channels:
        try:
            entity = await client.get_entity(ch)
            async for msg in client.iter_messages(entity, limit=limit_per_channel):
                item = await _to_item(client, entity, ch, msg, with_image)
                if item:
                    items.append(item)
        except Exception as e:
            print(f"[telegram:{ch}] 수집 실패: {e}")
    return items


async def fetch_since(since_epoch: float, with_image: bool = True) -> list[NewsItem]:
    """지정 시각 이후 글 전부 수집 (백필용).

    iter_messages 는 최신순이라 since 이전 글 나오면 중단.
    """
    from config import settings

    channels = settings.tg_source_channels
    if not channels:
        return []

    try:
        client = await _get_client()
        if client is None:
            print("[telegram] 세션 미인증 — python tg_login.py 로 먼저 로그인하세요.")
            return []
    except Exception as e:
        print(f"[telegram] 로그인 실패: {e}")
        return []

    items: list[NewsItem] = []
    for ch in channels:
        try:
            entity = await client.get_entity(ch)
            scanned = 0
            async for msg in client.iter_messages(entity, limit=None):
                if msg.date and msg.date.timestamp() < since_epoch:
                    break
                scanned += 1
                item = await _to_item(client, entity, ch, msg, with_image)
                if item:
                    items.append(item)
            print(f"[telegram:{ch}] {scanned}건 스캔 → {len(items)}건 수집")
        except Exception as e:
            print(f"[telegram:{ch}] 수집 실패: {e}")
    return items
