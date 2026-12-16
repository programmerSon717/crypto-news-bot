"""요약 전 프리필터. 무료 한도 아끼려고 모델 호출 전에 걸러냄.

종합지 소스(Gulf News, ZDNet Korea, Vietnam News 등)는 각국 규제/시장 소식 때문에
넣었는데 향수, 비자, 유모차, 풍력발전 기사까지 딸려와서 요약 한도만 먹고
relevant=false 로 버려짐. (2026-08-29 기준 18건 요약 중 10건)

제목/본문에 크립토 낱말이 없으면 요약 없이 스킵 (비용 0).

전문지(블록미디어, CoinDesk 등)는 적용 안 함. 제목에 낱말이 없어도 본문은 크립토인
경우가 많음. 모르는 소스도 전문지로 취급 (진짜 뉴스 버리는 게 한도 낭비보다 나쁨).
"""
import json
import os
import re
import time

# 종합지 목록. 여기서 온 기사만 낱말 검사
GENERAL_SOURCES = {
    # 종합 일간/경제지
    "Gulf News", "Arabian Business", "Economy Middle East",
    "Vietnam News", "VnExpress", "SCMP(홍콩)",
    "Business Times(싱가포르)", "Straits Times(싱가포르)",
    "ZDNet Korea", "Tech in Asia",
    # 핀테크 일반 (크립토 비중 낮음)
    "FinTech News ME", "FinTech News SG",
    # 규제기관 피드 (대부분 크립토 무관한 은행/증권 공지)
    "금융위원회 보도자료", "SEC 보도자료", "CFTC 보도자료", "연준 보도자료",
}

# 전문지인데 일반 테크/경제 기사 비중이 높은 매체 (차단 후보)
# NOTE: 14일치 요약 호출 9,805건 중 토큰포스트 1,802건, PANews 1,064건이 요약 후 버려짐
#   (전체 낭비의 41%). 제목에 크립토 낱말 없는 건 2,149건 (마이크론 DDR5, 인도 심해탐사,
#   Databricks CEO, 할리우드 AI 영화 등). 근데 그중 541건(25%)은 실제 발행됐던 기사.
#   이 수치는 제목만 본 거고 is_offtopic 은 본문 600자까지 봄 (seen 테이블에 본문이 없어
#   오프라인 재현 불가). 그래서 기본은 감사 모드(기록만, 통과). 하루 로그 보고
#   PREFILTER_AUDIT_ONLY=0 으로 차단 켤 것.
CANDIDATE_SOURCES = {"토큰포스트", "PANews"}
AUDIT_ONLY = os.getenv("PREFILTER_AUDIT_ONLY", "1") == "1"

# 감사 기록 파일. docs/ 는 워크플로가 매 회차 커밋해서 남음 (Actions 로그는 90일 후 삭제)
AUDIT_FILE = os.getenv("PREFILTER_AUDIT_FILE", "docs/prefilter_audit.jsonl")
AUDIT_KEEP = 4000          # 최근 N줄만 유지
_audit: list[dict] = []

# 크립토 키워드 (한/영/중/일/베트남어)
CRYPTO_PAT = re.compile(
    r"암호화폐|가상자산|디지털\s?자산|크립토|블록체인|스테이블\s?코인|"
    r"비트코인|이더리움|리플|솔라나|알트코인|코인|토큰|지갑|채굴|디파이|"
    r"거래소\s?(상장|공지|해킹)|"
    r"crypto|bitcoin|\bbtc\b|ethereum|\beth\b|blockchain|stablecoin|"
    r"digital\s?asset|token|defi|\bnft\b|web3|altcoin|\bxrp\b|solana|"
    r"binance|coinbase|tether|\busdt\b|\busdc\b|mining|wallet|"
    r"加密|区块链|稳定币|比特币|以太坊|代币|"
    r"暗号資産|仮想通貨|ブロックチェーン|ステーブルコイン|"
    r"tiền\s?điện\s?tử|tiền\s?mã\s?hóa|blockchain",
    re.I)

# 본문 앞부분 검사 길이 (제목만으론 안 걸리는 경우 있음)
BODY_SCAN = 600



# ---- 가격/시황 기사 필터 ----
# 채널 목적은 규제/제도 흐름이지 시세 중계가 아님. 가격 기사는 제목에서 미리 거름.
# NOTE: 2026-09-03 발행 78건에 요약 호출 500건 나가서 주 모델 일일 한도 소진됨.
# NOTE: 오탐 주의. "SEC, ETF 자금 유입 급증에 승인 경로 재검토" 같은 건 규제 기사.
#   규제/제도 신호가 하나라도 있으면 살림 (KEEP_PAT 이 PRICE_PAT 보다 우선).

# 반복 칼럼/온체인 수급 글. 발행 이력 14일(요약까지 간 것) 기준 발행률 0% 인 것만.
#   [오후/저녁/모닝/자정 시세브리핑] 0/49    [트렌딩 나우] 0/13
#   [선물 고수 PICK] 0/11                   [코인 국장] 0/10
#   [월가 유동성 레이더] 0/12               [뉴욕 코인시황] 0/11
#   [온체인 주식선물] 0/14                  爆仓 0/39
#   浮盈/浮亏 0/37                          巨鲸/某地址 0/75
# NOTE: [속보] 는 일부러 제외 (발행률 8% 지만 놓치면 안 됨).
#   指数(지수)도 제외 (29% 발행, 거시지표 기사 섞임).
COLUMN_PAT = (
    r"\[[^\]]*시세\s?브리핑[^\]]*\]|\[트렌딩 나우\]|\[선물 고수[^\]]*\]|"
    r"\[코인 국장\]|\[코인 매집[^\]]*\]|\[월가 유동성[^\]]*\]|"
    r"\[뉴욕 코인시황\]|\[온체인 주식선물\]|\[자금 흐름 24시[^\]]*\]|"
    r"爆仓|浮盈|浮亏|巨鲸|某地址|某交易员|某巨|清算了|"
    r"레버리지 포지션 .*청산|청산 규모|全网合约爆仓"
)

PRICE_PAT = re.compile(
    COLUMN_PAT + r"|"
    r"급등|급락|폭등|폭락|치솟|고꾸라|반등|조정 국면|"
    r"사상 최고가|신고가|최고치 경신|저점|고점|"
    r"목표가|목표주가|가격 전망|시세 전망|전망치 상향|전망치 하향|"
    r"지지선|저항선|기술적 분석|차트|이평선|"
    r"프리미엄 지표|김치 프리미엄|도미넌스|시총 순위|시가총액 비교|"
    r"순유입|순유출|순매수|순매도|자금 유입|자금 유출|입출금 규모|"
    r"ETF[^|]{0,12}(유입|유출)액?|市值(排名|超|突破)|排名第|"
    r"고래 지갑|대규모 출금|대규모 이체|온체인 수급|"
    r"\d+% ?(상승|하락|급등|급락|오르|내리)|\d+배 (상승|급등)|"
    r"surge[ds]?|plunge[ds]?|soar[s]?|slump|rally|rebound|"
    r"all-time high|price target|price forecast|technical analysis|"
    r"support level|resistance level|dominance|net inflow|net outflow|"
    r"whale wallet|large withdrawal",
    re.I)

# 규제/제도/사건 신호. 있으면 가격 낱말 있어도 통과
KEEP_PAT = re.compile(
    r"규제|정책|법안|입법|시행령|가이드라인|당국|감독|인가|허가|라이선스|승인|반려|"
    r"제재|과징금|기소|소송|판결|과세|세제|"
    r"금융위|금감원|FIU|기재부|한국은행|국회|"
    r"토큰증권|증권형 토큰|STO|RWA|실물자산|토큰화|"
    r"해킹|탈취|유출|취약점|익스플로잇|"
    r"상장 폐지|거래지원 종료|유의종목|"
    r"SEC|CFTC|FSA|MAS|VARA|SFC|HKMA|BIS|FATF|ESMA|MiCA|"
    r"regulat|polic|legislat|licen[cs]|approv|denie|sanction|lawsuit|ruling|tax|"
    r"security token|tokeni[sz]|real.world asset|"
    r"hack|exploit|breach|delist",
    re.I)

# 거시지표 키워드. 있으면 통과 (2026-09-04 사용자 요청으로 유지)
# NOTE: "미국 7월 공장 주문 0.9% 증가하며 반등" 이 '반등' 때문에 잘리던 문제 대응
MACRO_PAT = re.compile(
    r"\bCPI\b|\bPCE\b|\bPPI\b|\bPMI\b|\bGDP\b|\bFOMC\b|"
    r"소비자물가|생산자물가|물가상승률|인플레이션|고용지표|실업률|비농업|"
    r"기준금리|금리 결정|금리 인상|금리 인하|점도표|국채 금리|"
    r"공장 주문|산업생산|소매판매|무역수지|경상수지|구매관리자|"
    r"연준|연방준비|중앙은행|한국은행|인민은행|일본은행|유럽중앙은행|"
    r"consumer price|producer price|inflation|unemploy|payroll|"
    r"interest rate|rate (decision|hike|cut)|treasury yield|"
    r"factory order|industrial production|retail sales|trade balance|"
    r"federal reserve|central bank",
    re.I)


def is_price_story(item) -> bool:
    """가격/시황 기사인지 판정 (제목만 검사).

    본문까지 보면 지나가듯 나온 가격 얘기에 걸려 규제 기사가 버려짐.
    """
    title = item.title or ""
    if KEEP_PAT.search(title) or MACRO_PAT.search(title):
        return False
    return bool(PRICE_PAT.search(title))

def is_offtopic(item) -> bool:
    """요약 없이 버려도 되는 기사인지 판정."""
    # 지표/정책 이벤트(긴급 레인)는 크립토 낱말 없는 게 정상이라 패스
    if getattr(item, "force_category", ""):
        return False

    candidate = item.source in CANDIDATE_SOURCES
    if not candidate and item.source not in GENERAL_SOURCES:
        return False

    text = f"{item.title}\n{(item.body or '')[:BODY_SCAN]}"
    offtopic = not CRYPTO_PAT.search(text)

    if candidate and offtopic and AUDIT_ONLY:
        # 감사 모드: 기록만 하고 통과 (CANDIDATE_SOURCES 주석 참고)
        _audit.append({"t": int(time.time()), "source": item.source,
                       "title": (item.title or "")[:160],
                       "url": (item.url or "")[:200]})
        print(f"[프리필터감사] 막혔을 것: [{item.source}] {(item.title or '')[:62]}")
        return False
    return offtopic


def flush_audit() -> int:
    """감사 기록을 파일에 append. 폴링 1회 끝날 때 호출.

    실패해도 무시 (감사 기록 때문에 발행이 멈추면 안 됨).
    """
    global _audit
    if not _audit:
        return 0
    n = len(_audit)
    try:
        os.makedirs(os.path.dirname(AUDIT_FILE) or ".", exist_ok=True)
        lines = []
        if os.path.exists(AUDIT_FILE):
            with open(AUDIT_FILE, encoding="utf-8") as f:
                lines = f.read().splitlines()
        lines += [json.dumps(r, ensure_ascii=False) for r in _audit]
        with open(AUDIT_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(lines[-AUDIT_KEEP:]) + "\n")
    except OSError as exc:
        print(f"[프리필터감사] 기록 실패(무시): {exc}")
    finally:
        _audit = []
    return n
