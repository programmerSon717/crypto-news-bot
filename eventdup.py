"""같은 사건 중복 발행 방지 (헤드라인 기반, 모델 호출 없음).

배경 (2026-09-28): CCIP 2.0 발표 한 건이 여섯 번 나감.

    12:44 체인링크, CCIP 2.0 출시로 기업용 맞춤형 보안 검사 기능 도입   (CoinDesk)
    15:20 체인링크, 보안 통제 강화한 CCIP 2.0 출시                     (CoinDesk 규제)
    17:25 체인링크, 기업 맞춤형 보안 검증 지원하는 CCIP 2 출시          (ChainCatcher)
    18:13 체인링크, 금융기관용 브릿지 보안 검증 기능 CCIP 2.0 도입      (Decrypt)
    19:02 체인링크, 커스텀 검증기 도입한 CCIP 2.0 출시                  (The Defiant)

프롬프트(prompts_ko '이미 발행된 글과 비교')의 중복 판정만으로는 못 막는 이유:
  1. 한 회차 안에서는 서로를 못 봄. main.process_items 가 발행 이력을 요약 전에
     한 번만 읽어서 묶음 전체에 넘김 (회당 최대 18건 동시 요약).
  2. 이력 창이 좁았음. Store.recent_for_dedup 기본 10건, 하루 300건(시간당 12건)
     채널에서는 한 회차도 못 덮음.
2번은 main.DEDUP_RECENT 로 창을 넓혀 해결. 1번은 아직 발행 안 된 형제 기사라
이력에 없으므로 이 모듈에서 처리.

판정 방식:
  - 처음엔 자카드로 했는데 재현율 28%. 매체마다 수식어가 달라 0.25 근처로 깔림.

        A 체인링크, CCIP 2.0 출시로 기업용 맞춤형 보안 검사 기능 도입
        B 체인링크, 보안 통제 강화한 CCIP 2.0 출시
        겹침: {체인링크, CCIP, 보안} (자카드 0.25)

  - 반대로 흔한 말만 겹쳐도 비율이 높게 나와 오탐.

        A 게이트아이오, 밈 코인 ALLINU 무기한 선물 상장
        B OKX, AKE 무기한 선물 상장
        겹침: {무기한, 선물, 상장} (자카드 0.75, 다른 사건)

  - 그래서 겹치는 개수보다 희귀도를 봄. 발행 이력으로 낱말별 DF 를 세서
    IDF 가중 코사인 사용. 코퍼스는 set_corpus() 로 넣음 (main 이 기동 때 채움).
    안 넣으면 전부 같은 무게라 동작은 하지만 재현율이 떨어짐.
  - 표기가 흔들리면 판정이 깨지므로 glossary.canonicalize 를 먼저 거침.
    ('글램스터담'/'그램스타덤', 영문으로 남은 'Ondo Finance' 등)

애매하면 발행하는 쪽으로 둔다. 놓치는 게 중복보다 나쁘다는 기존 판단(RULES 10-4).
문턱은 tools/eval_dedup.py 로 실제 발행 이력 기준 재현/오탐 측정해서 맞춤.
"""

import math
import re

import glossary

# IDF 가중 코사인 문턱 (이상이면 같은 사건)
# NOTE: 0.42 = 오탐 0 이 되는 최저값 (tools/eval_dedup.py 기준).
#   0.40 이면 재현 76% -> 84% 지만 다른 뉴스가 묶임. 예) 0.40:
#     미국 XRP 현물 ETF 일간 2619만 달러 순유입
#     미국 비트코인 현물 ETF, 9일간의 순유입세 마감하고 순유출 기록
#   뉴스 버리는 게 중복보다 나쁨(RULES 10-4). 바꾸면 eval_dedup.py 돌릴 것.
SIM_FLOOR = 0.42
# 낱말 수가 이보다 적으면 판정 안 함 (한두 낱말에 점수가 좌우됨)
MIN_TOKENS = 3

# 상투어(TEMPLATE_WORDS) 제외 공유 낱말 최소 개수. 점수가 넘어도 이보다 적으면 다른 사건.
# NOTE: 짧은 제목 둘이 드문 낱말 2개만 공유해도 문턱을 넘음. 점수로는 못 가르고 개수로 갈림.
#   0.420  시세(8.1) 실시간(7.7)                                  (오탐)
#          "Pyth Network, 나스닥 실시간 시세 데이터 외부분파사 선정"
#          "X, 실시간 암호화폐 시세 확인 및 거래 연동 기능 도입"
#   0.425  글램스터담(7.2) 차기(7.1) 업그레이드(5.6) 이더리움(4.5)   (진짜 중복)
#   0.436  지분(6.1) 인수(5.7) 바이낸스(4.3) 달러(3.1)             (진짜 중복)
#   같은 사건이면 주체/행위/대상이 다 겹쳐서 3개 이상 나옴.
MIN_SHARED = 3

# 코드 판정 제외 탭
# NOTE: 지표 탭(Trading Economics), 거래소이슈 탭은 제목이 같은 틀이라 다른 사건끼리 겹침.
#   "<나라> <월> 제조업 PMI <숫자>", "<거래소>, <토큰> 무기한 선물 상장". 실제 오탐:
#     한국 8월 제조업 PMI 52.3, 예상치 하회
#     말레이시아 8월 제조업 PMI 50.2 기록                     (다른 나라 발표)
#     빗썸, 솔라나 기반 USELESS 원화 마켓 상장
#     업비트, BTC·USDT 마켓에 HEMI 및 USELESS 토큰 상장        (다른 거래소 공지)
#   서술형 탭은 0.40 이상 쌍이 거의 다 진짜 중복 (이슈 8/8, US Policy 8/8).
#   여기서 빠져도 prompts_ko 쪽 모델 중복 판정은 모든 탭에 그대로 걸림.
SKIP_CATEGORIES = frozenset({
    "Global Macro", "US Rates", "Korea Rates", "US Equities", "Korea Equities",
    "거래소이슈",
})

_LATIN = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:\.[0-9]+)?")
_HANGUL = re.compile(r"[가-힣]+")
# 조사/어미. 긴 것부터 매칭 ('으로는' 이 '는' 으로 잘리지 않게)
_TAIL = re.compile(
    r"(으로서|으로써|에서는|에서도|에게서|에게도|으로는|이라는|이라도|으로|에서|에게"
    r"|과의|와의|이라|라는|라도|까지|부터|에도|이나|만을|들을|들이|들은|이랑|한테"
    r"|처럼|같이|마다|조차|보다|로써|의|를|을|이|가|은|는|도|로|와|과|에|만|나|서|랑)$"
)

# 불용어. IDF 로도 눌리지만 코퍼스 없을 때(uniform 가중) 대비용
STOPWORDS = frozenset("""
출시 도입 추진 검토 발표 공개 협력 체결 확대 지원 적용 예정 완료 시작 가능 관련
위해 통해 기능 사업 계획 전망 분석 보도 확인 강화 개시 대상 기반 신규 최초 공식
밝혔다 전했다 따르면 이번 지난 올해 내년 기준 규모 수준 가운데 대해 대한 위한
중인 중이다 했다 한다 된다 되는 하는 있는 없는 같은 다른 등의
""".split())

# 시황/지표 기사 상투어. 이것만 겹치면 같은 사건으로 안 봄.
# STOPWORDS 와 달리 토큰에서 빼진 않음 ('금리 인하', '주가 급락' 등은 필요한 말).
# 공유 낱말 셀 때만 제외 (나라만 다른 지표, 회사만 다른 주가 걸러냄)
TEMPLATE_WORDS = frozenset("""
주가 장중 상승 하락 급등 급락 반등 조정 강세 약세 시세 종가 시초가 최고치 최저치
순유입 순유출 유입 유출 거래량 시가총액 미결제약정
금리 기준금리 인상 인하 국채 수익률 물가 인플레이션 인플레이션율 지수 지표
제조업 서비스업 종합 속보치 확정치 예상치 전망치 성장률 실업률
억원 만원 달러 원화 엔화 유로 위안 위안화 파운드 루블 포인트 퍼센트
기록 경신 돌파 회복 규모 발행 공급
""".split())

# 낱말별 DF (발행 글 수). set_corpus() 에서 채움
_DF: dict[str, int] = {}
_N = 0


def tokens(headline: str) -> frozenset[str]:
    """헤드라인을 판정용 낱말 집합으로 변환. 표기 변형은 먼저 표준화.

    영문 약어(CCIP, DTCC, ETF)는 대문자로 맞춰 한글 낱말과 같이 넣음.
    """
    text = glossary.canonicalize(headline or "")

    out = {m.group(0).upper() for m in _LATIN.finditer(text)
           if len(m.group(0)) >= 2}
    for run in _HANGUL.findall(text):
        # 조사 제거
        stem = _TAIL.sub("", run)
        # NOTE: 떼고 1글자 남으면 원래대로. '온도'(Ondo) -> '온' 으로 잘려 버려지는 바람에
        #   Ondo 기사들이 회사명으로 매칭 안 됐던 적 있음.
        if len(stem) < 2:
            stem = run
        if len(stem) >= 2 and stem not in STOPWORDS:
            out.add(stem)
    return frozenset(out)


def set_corpus(headlines) -> int:
    """발행 이력으로 IDF 학습. 사용한 글 수 반환.

    기동 때 한 번만 호출. 8,600건 기준 1초 이내.
    """
    global _N
    _DF.clear()
    n = 0
    for h in headlines:
        n += 1
        for t in tokens(h):
            _DF[t] = _DF.get(t, 0) + 1
    _N = n
    return n


def weight(token: str) -> float:
    """낱말 가중치 (드물수록 큼). 코퍼스 없으면 전부 1.0."""
    if not _N:
        return 1.0
    # +1: 코퍼스에 없던 낱말(새 고유명사)이 가장 무겁게 나오도록
    return math.log((_N + 1) / (_DF.get(token, 0) + 1)) + 1.0


def _cosine(a: frozenset[str], b: frozenset[str]) -> float:
    shared = a & b
    if not shared:
        return 0.0
    num = sum(weight(t) ** 2 for t in shared)
    na = math.sqrt(sum(weight(t) ** 2 for t in a))
    nb = math.sqrt(sum(weight(t) ** 2 for t in b))
    return num / (na * nb) if na and nb else 0.0


def same_event(a: str, b: str) -> tuple[bool, float]:
    """두 헤드라인이 같은 사건인지 판정. (판정, 점수) 반환."""
    ta, tb = tokens(a), tokens(b)
    if len(ta) < MIN_TOKENS or len(tb) < MIN_TOKENS:
        return False, 0.0
    # NOTE: 공유 낱말은 상투어 빼고 셈. 시황/지표 제목은 상투어만으로 3개가 참.
    #   "마이크로스트래티지 주가 장중 5.03% 상승"
    #   "비트디어(Bitdeer) 주가 장중 10%대 상승 기록"
    #     공유 {주가, 장중, 상승} 전부 상투어, 다른 회사
    #   "중국 인민은행, 23일 홍콩서 600억 위안 규모 중앙은행어음 발행"
    #   "중국 인민은행, 역환매조건부채권 통해 320억 위안 유동성 공급"
    #     공유 {중국, 인민은행, 위안}, 위안 빼면 주체뿐 (어음 발행 / 역레포로 다른 사건)
    shared = (ta & tb) - TEMPLATE_WORDS
    if len(shared) < MIN_SHARED:
        return False, 0.0
    sim = _cosine(ta, tb)
    return sim >= SIM_FLOOR, sim


def skip(category: str) -> bool:
    """코드 판정 제외 탭인지 여부 (SKIP_CATEGORIES 참고)."""
    return (category or "") in SKIP_CATEGORIES


def find_covered(headline: str, published) -> tuple[str, float] | None:
    """발행된 헤드라인 중 같은 사건 찾기. 없으면 None.

    published: 최근 발행 목록. 이전 회차 이력 + 이번 회차에서 방금 보낸 것을
    같이 넘길 것 (형제 기사는 아직 이력에 없음).
    """
    best: tuple[str, float] | None = None
    for prev in published:
        hit, sim = same_event(headline, prev)
        if hit and (best is None or sim > best[1]):
            best = (prev, sim)
    return best
