"""공개 웹페이지(docs/) 생성. GitHub Pages 로 서비스.

NOTE: Claude 아티팩트 링크는 만든 사람 계정에 묶여서 남이 못 엶. public 리포 Pages 사용.

생성 파일:
  index.html    상태판 (status.json / history.jsonl 을 같은 출처에서 읽음)
  handoff.html  인수인계 문서 역할별 분류본
  handoff.json  위 문서 원본 데이터
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")

# 문서 역할 분류 (파일 순서 말고 찾는 목적 순)
# 값은 HANDOFF.md 절 번호. 하위 절(5-1 등)은 앞자리 기준으로 같은 역할
ROLES = [
    ("지금 상태",   "무슨 일이 있었고 지금 어떤 상태인가",       {"0", "2"}),
    ("남은 일",     "다음 세션이 이어서 할 것 · 승인 대기",      {"10"}),
    ("절대 규칙",   "고치기 전에 반드시 읽을 것",                "RULES"),
    ("운영",       "어떻게 돌고 있나 · 멈췄을 때 뭘 보나",      {"4", "5", "9"}),
    ("구조",       "무엇이 어디에 있나",                       {"1", "3"}),
    ("판단 근거",   "왜 이렇게 했나 · 되돌리지 말 것",          {"6", "7", "8"}),
    ("손보는 곳",   "톤·소스·탭을 바꾸려면",                    {"11", "12"}),
]


def split_sections(md: str, source: str) -> list[dict]:
    out, cur = [], None
    for line in md.splitlines():
        m = re.match(r"^(#{2,3})\s+(.*)", line)
        if m:
            if cur:
                out.append(cur)
            cur = {"level": len(m.group(1)), "title": m.group(2).strip(),
                   "body": [], "source": source}
        elif cur:
            cur["body"].append(line)
    if cur:
        out.append(cur)
    for s in out:
        s["body"] = "\n".join(s["body"]).strip()
    return out


def assign_role(sec: dict) -> str:
    """절 번호로 역할 결정.

    NOTE: 제목 문자열 매칭은 이름 조금만 바꿔도 깨져서 번호 사용.
    하위 절(5-1. 긴급 레인)은 앞자리로 부모와 묶임.
    """
    if sec["source"] == "RULES.md":
        return "절대 규칙"
    m = re.match(r"(\d+)", sec["title"])
    if not m:
        return "그 밖에"
    num = m.group(1)
    for role, _, nums in ROLES:
        if nums != "RULES" and num in nums:
            return role
    return "그 밖에"


def build_handoff() -> dict:
    secs = []
    for name in ("HANDOFF.md", "RULES.md"):
        path = os.path.join(ROOT, name)
        if os.path.exists(path):
            secs += split_sections(open(path, encoding="utf-8").read(), name)
    # 번호 없는 하위 절(### 발행 포맷 등)은 바로 위 절 역할 상속
    # (안 하면 대부분 '그 밖에'로 빠져서 목차가 의미 없어짐)
    grouped, carried = {}, "그 밖에"
    for s in secs:
        role = assign_role(s)
        if role == "그 밖에" and s["level"] > 2:
            role = carried
        else:
            carried = role
        grouped.setdefault(role, []).append(
            {"title": s["title"], "body": s["body"], "source": s["source"]})
    order = [r[0] for r in ROLES] + ["그 밖에"]
    return {
        "roles": [{"name": r, "hint": next((h for n, h, _ in ROLES if n == r), ""),
                   "sections": grouped[r]}
                  for r in order if grouped.get(r)],
    }


def main():
    os.makedirs(DOCS, exist_ok=True)
    handoff = build_handoff()
    with open(os.path.join(DOCS, "handoff.json"), "w", encoding="utf-8") as f:
        json.dump(handoff, f, ensure_ascii=False, indent=1)
    total = sum(len(r["sections"]) for r in handoff["roles"])
    print(f"handoff.json: 역할 {len(handoff['roles'])}개 / 항목 {total}개")


if __name__ == "__main__":
    main()
