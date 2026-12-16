"""출력 언어 검사. 가나/한자 섞인 글을 발행 전에 걸러냄.

RULES 9, 10-5 랑 프롬프트 두 군데에 "다국어 원문은 전부 한국어로" 지시가 있는데도
모델이 계속 어김. 발행 이력 5,474건 기준 하루 351건 중 9건꼴로 가나/한자가 남았음.
실제 발행된 예:

    UAE, 국가 ID 시스템 'UAE PASS'를 아바ランチ 네트워크로 전환   (CoinPost)
    오ンド·파이낸스, 미국 주식 무期限 선물 …                      (CoinPost)
    아서 헤イズ, 프랑스 은행 신용 불안으로 …                      (CoinPost)
    마이클 세일러 'CLARITY 법案 지연 시 …'                        (중국어 매체)

단어 중간에 원문이 남는 형태라 오타로도 안 보임.
그래서 country.enforce() 와 같은 방식 사용 (프롬프트는 권고, 여기서 강제).

처리 순서:
 1. 자주 나오는 단어는 사전(GLOSSARY)으로 바로 치환. API 호출 없음.
 2. 남으면 남은 조각만 모델에 넘겨 한국어 표기 받아서 치환 (summarizer).
    JSON 전체 재작성은 안 시킴, 사실관계가 바뀔 수 있음 (RULES 10-2).
 3. 그래도 남으면 로그 찍고 발행. LANG_STRICT=1 이면 발행 안 함.

괄호 안은 검사 안 함. 금융청(FSA), 신화그룹(新火科技控股) 같은 원어 병기는 허용 (RULES 9).
"""
import os
import re

LOCALE = os.getenv("LOCALE", "ko").lower()

# 1 이면 끝까지 안 고쳐진 글은 발행 안 함. 기본 0
# NOTE: 뉴스 놓치는 쪽이 더 나쁘다고 판단 (RULES 10-4)
STRICT = os.getenv("LANG_STRICT", "0") == "1"

# 남으면 안 되는 문자 범위. 한국어판은 가나/한자, 영문판은 한글까지
_KANA = "぀-ヿㇰ-ㇿ"
_HAN = "㐀-䶿一-鿿豈-﫿"
_HANGUL = "가-힣㄰-㆏"
FOREIGN = re.compile(f"[{_KANA}{_HAN}]" if LOCALE == "ko"
                     else f"[{_KANA}{_HAN}{_HANGUL}]")

# 검사 대상 필드. origin_text 는 제외 (원문 그대로 인용하는 자리, RULES 2)
FIELDS = ("headline", "lede", "comment", "context", "update_note", "summary")
LIST_FIELDS = ("bullets", "hashtags")

# 실제 발행 이력에서 자주 나온 단어들 (API 호출 절약용)
GLOSSARY: dict[str, str] = {
    # 일본어
    "アバランチ": "아발란체", "ビットコイン": "비트코인", "イーサリアム": "이더리움",
    "ステーブルコイン": "스테이블코인", "ブロックチェーン": "블록체인",
    "ストラテジーズ": "스트래티지스", "アセット": "애셋", "マネジメント": "매니지먼트",
    "仮想通貨": "가상자산", "暗号資産": "가상자산", "金融庁": "금융청",
    "取引所": "거래소", "無期限": "무기한", "決済": "결제", "証券": "증권",
    "経済": "경제", "追い風": "순풍", "券面": "권면",
    # 중국어(간체/번체)
    "美联储": "연준", "稳定币": "스테이블코인", "加息": "금리 인상", "降息": "금리 인하",
    "鹰派": "매파", "鸽派": "비둘기파", "被盗": "도난", "储备": "준비금",
    "托管": "수탁", "流动性": "유동성", "资本": "자본", "新币": "신규 코인",
    "计价": "표시", "計価": "표시", "波段": "스윙", "无期限": "무기한",
    "期限": "기한", "法案": "법안", "贷款": "대출", "旅行规则": "트래블룰",
}

_PARENS = re.compile(r"[\(（][^)）]{0,60}[\)）]")
_TAG = re.compile(r"<[^>]+>")
_TRIM = re.compile(r"^[\s\"'“”‘’·,.…()\[\]<>]+|[\s\"'“”‘’·,.…()\[\]<>]+$")


def _values(data: dict) -> list[str]:
    out = [str(data.get(f) or "") for f in FIELDS]
    for f in LIST_FIELDS:
        out += [str(v) for v in (data.get(f) or []) if isinstance(v, str)]
    return out


def leftovers(data: dict) -> list[str]:
    """한국어로 안 바뀐 조각 목록. 괄호 안(원어 병기)은 제외."""
    found: list[str] = []
    for value in _values(data):
        text = _PARENS.sub(" ", _TAG.sub(" ", value))
        for token in text.split():
            token = _TRIM.sub("", token)
            if token and FOREIGN.search(token) and token not in found:
                found.append(token)
    return found


def _replace_all(data: dict, mapping: dict[str, str]) -> None:
    """전체 필드에 mapping 치환. 긴 단어부터."""
    pairs = sorted(mapping.items(), key=lambda kv: -len(kv[0]))

    def fix(s: str) -> str:
        for src, dst in pairs:
            if src and dst and src in s:
                s = s.replace(src, dst)
        return s

    for f in FIELDS:
        if isinstance(data.get(f), str):
            data[f] = fix(data[f])
    for f in LIST_FIELDS:
        if isinstance(data.get(f), list):
            data[f] = [fix(v) if isinstance(v, str) else v for v in data[f]]


def apply_glossary(data: dict) -> None:
    _replace_all(data, GLOSSARY)


async def ensure(data: dict, translate=None) -> bool:
    """발행 전 언어 보정. 문제 없으면(또는 고쳐지면) True.

    Args:
        translate: [조각] -> {조각: 한국어} 반환하는 async 함수 (기본 summarizer.translate_terms).
            한도 소진으로 호출 실패 시 None 반환. 이때는 버리지 않고 발행함.
    """
    if not data:
        return True
    apply_glossary(data)
    stuck = leftovers(data)
    if not stuck:
        return True

    if translate is None:
        from summarizer import translate_terms as translate
    mapping = await translate(stuck)
    if mapping:
        _replace_all(data, mapping)
        stuck = leftovers(data)
        if not stuck:
            return True

    print(f"[언어] 한국어로 안 옮겨진 조각: {' '.join(stuck[:6])}"
          + (" — 발행 보류" if STRICT and mapping is not None else ""))
    # 호출 자체를 못 한 경우(한도 소진)는 발행
    return not (STRICT and mapping is not None)
