"""발행된 글(HTML)을 부품 단위로 다시 파싱.

영문판 만들 때 원 기사 재수집 대신 한국어판 발행 결과물을 재료로 씀.
  - 옛 URL 은 상당수 죽었거나 유료화됨
  - 이미 확인된 내용이라 사실관계 검증돼 있음
  - 요약 두 번 안 하니 무료 한도 절약

publisher.render 포맷이 규칙적이라 역파싱 가능.
"""
import html as _html
import re

_TAG = re.compile(r"<[^>]+>")


def _plain(s: str) -> str:
    return _html.unescape(_TAG.sub("", s)).strip()


def parse(text: str) -> dict | None:
    """발행 원문을 dict 로 파싱.

    Returns:
        {headline, header_emoji, lede, section_title, bullets,
        comment, update_note, context, impact, watch, hashtags}
    """
    if not text:
        return None
    out: dict = {"bullets": [], "hashtags": []}

    m = re.search(r"^(\S+)\s*<b>(.*?)</b>", text, re.M)
    if m:
        out["header_emoji"], out["headline"] = m.group(1), _plain(m.group(2))

    m = re.search(r"^☑️\s*(.+?)$", text, re.M)
    if m:
        out["lede"] = _plain(m.group(1))

    m = re.search(r"^📁\s*<b>(.*?)</b>\s*\n<blockquote>(.*?)</blockquote>", text, re.M | re.S)
    if m:
        out["section_title"] = _plain(m.group(1))
        out["bullets"] = [_plain(b) for b in m.group(2).split("\n") if _plain(b).strip("• ")]
        out["bullets"] = [b.removeprefix("•").strip() for b in out["bullets"]]

    for emoji, key in (("📌", "context"), ("📈", "impact"), ("🔍", "watch")):
        m = re.search(rf"^{emoji}\s*<b>.*?</b>\s*\n(.+?)$", text, re.M)
        if m:
            out[key] = _plain(m.group(1))

    m = re.search(r"^🐧\s*(.+?)$", text, re.M)
    if m:
        out["comment"] = _plain(m.group(1))

    m = re.search(r"^🔁\s*<b>.*?</b>\s*\n(.+?)$", text, re.M)
    if m:
        out["update_note"] = _plain(m.group(1))

    # 원 게시물 인용(트위터 캡처 경로)
    for i, m in enumerate(re.finditer(r"<blockquote expandable>(.*?)</blockquote>", text, re.S)):
        out["origin_text" if i == 0 else "origin_text_ko"] = _plain(m.group(1))

    m = re.search(r"^🕒\s*(.+?)\s*게시\s*$", text, re.M)
    if m:
        out["_posted_label"] = m.group(1).strip()

    m = re.search(r"^(#\S.*)$", text, re.M)
    if m:
        out["hashtags"] = [t.lstrip("#") for t in _plain(m.group(1)).split()]

    return out


def missing(d: dict) -> list[str]:
    """빠진 필수 필드 목록."""
    need = ("headline", "lede", "comment")
    out = [k for k in need if not d.get(k)]
    if not d.get("bullets"):
        out.append("bullets")
    return out
