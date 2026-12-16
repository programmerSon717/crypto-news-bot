"""국가 판정 및 카테고리 보정.

프롬프트로 막아도 모델이 가끔 어겨서(인민은행 위안화 기사가 US Rates 로 나간 적 있음)
발행 직전에 코드로 한 번 더 거른다.
판정은 키워드 기반. 나라 이름, 중앙은행, 통화, 지수 등 오탐 적은 단어만 사용.
"""
import re

# 나라별 식별 키워드. 일반명사(달러, 금리)는 오탐 때문에 제외.
# NOTE: 약어/기관명은 나라 구분이 안 돼서 여러 번 오분류됨
#  - FIU: 인도 금융정보분석원 기사가 KR 로 잡혀 국내정책 탭에 실림
#  - 금융위: "미 하원 금융위"가 KR 로 잡힘. 한국은 금융위원회/금융위원장 형태로만 셈
#  - won: 영어 동사 won("won approval")이 원화로 잡힘. KRW 로 셈
#  - FSC: BVI, 모리셔스에도 있음. 넣었다가 BVI 라이선스 기사가 국내정책으로 가서 뺌
# 전용 탭 없는 나라(인도, 브라질, 영국 등)도 판정에는 포함. 전용 탭에 잘못 들어갔을 때
# 해외정책으로 빼내기 위함.
SIGNALS: dict[str, tuple[str, ...]] = {
    "CN": ("중국", "인민은행", "위안화", "위안 ", "PBOC", "상하이종합", "항셍", "홍콩H",
           "China", "Chinese", "yuan", "renminbi", "Shanghai", "Beijing"),
    "JP": ("일본", "일본은행", "BOJ", "엔화", "엔 캐리", "니케이", "금융청", "FSA",
           "Japan", "Japanese", "yen", "Nikkei"),
    "KR": ("한국", "코스피", "코스닥", "원화", "원·달러", "한국은행", "금통위",
           "금융위원회", "금융위원장", "금감원", "금융감독원", "국회", "기재부",
           "기획재정부", "디지털자산기본법", "가상자산이용자보호법", "특금법",
           "Korea", "Korean", "South Korea", "KOSPI", "KRW", "Korean won",
           "FSS", "Financial Supervisory Service", "Bank of Korea"),
    "US": ("미국", "연준", "FOMC", "Fed", "SEC", "CFTC", "재무부", "나스닥", "S&P",
           "다우", "미 국채", "美", "백악관", "미 하원", "미 상원", "미 의회",
           "미하원", "미상원", "하원 금융서비스위원회", "H.R.", "United States",
           "Nasdaq", "Treasury", "Powell"),
    "EU": ("유럽", "ECB", "유로존", "유로화", "MiCA", "Europe", "European", "euro"),
    "HK": ("홍콩", "SFC", "HKMA", "Hong Kong"),
    "SG": ("싱가포르", "MAS", "Singapore"),
    "AE": ("UAE", "두바이", "아부다비", "VARA", "Dubai", "Abu Dhabi", "Emirates"),
    "VN": ("베트남", "SBV", "Vietnam", "Vietnamese"),
    # 이하 전용 탭 없는 나라 (판정용, 결과는 해외정책)
    "IN": ("인도 ", "인도의", "인도는", "인도가", "India", "Indian", "루피"),
    "BR": ("브라질", "Brazil", "헤알"),
    "RU": ("러시아", "루블", "Russia", "Russian"),
    "GB": ("영국", "FCA", "파운드화", "영란은행", "United Kingdom", "Britain"),
    "TH": ("태국", "Thailand", "바트화"),
    "TW": ("대만", "Taiwan"),
    "AU": ("호주", "ASIC", "Australia", "Australian"),
    "CA": ("캐나다", "Canada", "Canadian"),
    "TR": ("튀르키예", "터키", "리라화", "Turkey"),
    "ID": ("인도네시아", "Indonesia", "루피아"),
    "PH": ("필리핀", "Philippines"),
    "MY": ("말레이시아", "Malaysia"),
    "KZ": ("카자흐스탄", "Kazakhstan"),
    "SA": ("사우디", "Saudi"),
    "CH": ("스위스", "FINMA", "Switzerland", "Swiss"),
    "AR": ("아르헨티나", "Argentina"),
    "NG": ("나이지리아", "Nigeria"),
    "SV": ("엘살바도르", "El Salvador"),
}

# 카운트 전에 제거할 문구 (나라 이름은 들어있지만 나라 얘기는 아닌 것)
# NOTE: 한국시간은 시차 환산이라 미국 기사에도 나옴. "미 하원 금융위, 비트코인 전략 비축 법안"이
#   한국시간 1 + 금융위 1 로 KR 판정돼서 국내정책 탭으로 나간 적 있음.
NOISE: tuple[str, ...] = ("한국시간", "한국 시간", "한국시각", "한국 시각",
                          "미국 동부시간", "미 동부시간")


def _clean(text: str) -> str:
    for w in NOISE:
        text = text.replace(w, " ")
    return text


# 나라 전용 탭 (다른 나라 기사 금지)
COUNTRY_TABS: dict[str, str] = {
    "US Rates": "US", "US Equities": "US",
    "Korea Rates": "KR", "Korea Equities": "KR",
    "국내정책": "KR", "US Policy": "US", "Japan Policy": "JP",
    "Hong Kong Policy": "HK", "Singapore Policy": "SG",
    "UAE Policy": "UAE", "Vietnam Policy": "VN", "China": "CN",
}
# UAE 키 표기 통일
COUNTRY_TABS["UAE Policy"] = "AE"

# 시장/거시 탭 (대체 탭 고를 때 정책 탭과 구분용)
MARKET_TABS = {"Korea Rates", "US Rates", "Korea Equities", "US Equities",
               "Global Macro", "China"}

_WORD = re.compile(r"[A-Za-z]+")


def mentions(text: str, code: str) -> int:
    """본문 내 해당 나라 키워드 등장 횟수."""
    if not text:
        return 0
    text = _clean(text)
    return sum(text.count(w) for w in SIGNALS.get(code, ()))


def detect(text: str) -> str | None:
    """가장 많이 언급된 나라 코드 반환. 없으면 None."""
    if not text:
        return None
    text = _clean(text)
    scores: dict[str, int] = {}
    for code, words in SIGNALS.items():
        n = sum(text.count(w) for w in words)
        if n:
            scores[code] = n
    if not scores:
        return None
    top = max(scores.values())
    winners = [c for c, v in scores.items() if v == top]
    # 동점이면 판정 안 함 (억지로 고르면 오분류)
    return winners[0] if len(winners) == 1 else None


# 증시 탭 전용 판정용 지수 이름
# NOTE: "코스피 1.79% 하락, 금리 경계 반도체로 번졌다"가 US Equities 로 간 적 있음
#   (코스피 3회 vs 미국/연준/Fed 5회). 증시 기사는 지수 이름으로 먼저 판정.
INDEX_SIGNALS: dict[str, tuple[str, ...]] = {
    "KR": ("코스피", "코스닥", "KOSPI", "KOSDAQ"),
    "US": ("나스닥", "S&P", "다우", "Nasdaq", "Dow", "러셀"),
    "JP": ("니케이", "Nikkei"),
    "CN": ("상하이종합", "항셍", "Hang Seng", "Shanghai Composite"),
}
EQUITY_TABS = {"Korea Equities", "US Equities"}


def detect_index(text: str) -> str | None:
    """지수 이름 기준 시장 판정. 동점/없음이면 None."""
    text = _clean(text)
    scores = {c: sum(text.count(w) for w in ws) for c, ws in INDEX_SIGNALS.items()}
    scores = {c: n for c, n in scores.items() if n}
    if not scores:
        return None
    top = max(scores.values())
    winners = [c for c, v in scores.items() if v == top]
    return winners[0] if len(winners) == 1 else None


def text_of(data: dict) -> str:
    parts = [data.get("headline", ""), data.get("lede", ""),
             *(data.get("bullets") or []), data.get("context", "")]
    return " ".join(p for p in parts if p)


# 카테고리 성격 (옮길 때 금리/증시/정책 안 섞이게)
KIND = {
    "US Rates": "rates", "Korea Rates": "rates",
    "US Equities": "equities", "Korea Equities": "equities",
    "국내정책": "policy", "US Policy": "policy", "Japan Policy": "policy",
    "Hong Kong Policy": "policy", "Singapore Policy": "policy",
    "UAE Policy": "policy", "Vietnam Policy": "policy",
}

# (나라, 성격)별 목적 탭. 없는 조합은 catch-all 로.
# 중국은 탭 하나로 정책/거시/증시 다 받음.
DEST: dict[str, dict[str, str]] = {
    "US": {"rates": "US Rates", "equities": "US Equities", "policy": "US Policy"},
    "KR": {"rates": "Korea Rates", "equities": "Korea Equities", "policy": "국내정책"},
    "CN": {"rates": "China", "equities": "China", "policy": "China"},
    "JP": {"policy": "Japan Policy"},
    "HK": {"policy": "Hong Kong Policy"},
    "SG": {"policy": "Singapore Policy"},
    "AE": {"policy": "UAE Policy"},
    "VN": {"policy": "Vietnam Policy"},
    "EU": {"policy": "해외정책"},
}


# catch-all 탭. 전용 탭 있는 나라 기사는 여기 두면 안 됨
# NOTE: 해외정책 탭에 미국 SEC 기사가 남아있던 적 있음
CATCH_ALL = {"해외정책": "policy", "Global Macro": "rates"}


def enforce(category: str, data: dict) -> tuple[str, str | None]:
    """카테고리 보정.

    - 나라 전용 탭인데 본문이 다른 나라면 이동
    - catch-all 탭(해외정책, Global Macro)인데 전용 탭 있는 나라면 그 탭으로 이동

    Returns:
        (보정된 카테고리, 사유). 문제 없으면 사유는 None.
    """
    if category in CATCH_ALL:
        found = detect(text_of(data))
        if found is None:
            return category, None
        dest = DEST.get(found, {}).get(CATCH_ALL[category])
        if dest and dest != category:
            return dest, f"{category} → {dest} ({found} 전용 탭 있음)"
        return category, None

    want = COUNTRY_TABS.get(category)
    if not want:
        return category, None       # 이슈 탭은 나라 제약 없음

    text = text_of(data)

    # 증시 탭은 지수 이름 우선 (INDEX_SIGNALS 참고)
    if category in EQUITY_TABS:
        idx = detect_index(text)
        if idx and idx != want:
            dest = DEST.get(idx, {}).get("equities") or DEST.get(idx, {}).get("rates")
            if dest and dest != category:
                return dest, f"{category} → {dest} (지수 기준 {idx})"
        if idx == want:
            return category, None   # 지수 일치하면 나라 키워드 빈도로 뒤집지 않음

    found = detect(text)
    if found is None or found == want:
        return category, None

    kind = KIND.get(category, "policy")
    dest = DEST.get(found, {}).get(kind)
    if not dest:
        # 전용 탭 없는 나라가 이긴 경우. catch-all 로만 옮길 수 있음
        # NOTE: "사우디 아람코 피격에 미국 국채금리 하락"(주어는 미 국채)이 Global Macro 로 가면
        #   RULES 5(글로벌매크로에 미국/한국 금지) 위반. 그래서 헤드라인이 그 나라만 언급할 때만
        #   옮김 ("영국 상원, ..."이 US Policy 에 있던 케이스).
        head = data.get("headline", "")
        head_wins = mentions(head, found) and not mentions(head, want)
        # 헤드라인에 없고 본문에 한 번 스친 정도면 안 옮김
        # ("US gasoline prices ..."에 Canadian 1회 나온 케이스)
        if not head_wins and (mentions(text, want) or mentions(text, found) < 2):
            return category, None
        # 해당 성격 탭 없으면 성격별 catch-all 로
        dest = "Global Macro" if kind in ("rates", "equities") else "해외정책"

    if dest == category:
        return category, None
    return dest, f"{category} → {dest} ({found} 기사)"
