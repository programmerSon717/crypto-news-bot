from dataclasses import dataclass


@dataclass
class NewsItem:
    source: str          # 수집처 이름 (예: "Binance 공지", "블록미디어")
    unique_id: str       # 소스 내 고유값 (URL, article id 등). 중복제거 키
    title: str
    url: str
    body: str = ""       # 본문 또는 요약문 (있으면 요약 품질 올라감)
    region_hint: str = ""  # "국내" / "해외" 힌트 (LLM이 최종 판단)
    published_at: float | None = None  # 발행시각(epoch), 백필 날짜 필터용. 모르면 None

    # 트위터 캡처처럼 본문이 이미지인 경우. 값 있으면 summarizer 가 비전 모델로 처리
    image: bytes | None = None
    image_mime: str = "image/jpeg"
    image_url: str = ""  # 원본 이미지 주소 (지연 다운로드용)

    # 탭 강제 지정. 값 있으면 모델/country.enforce 결과 무시
    # ex) 블록미디어 리서치는 키워드로 걸러서 무조건 이슈 탭
    force_category: str = ""

    # FOMC, 연준 연설 등 상세 요약 대상 (summarize_briefing 사용)
    deep: bool = False

    # 추가로 한 부 더 보낼 탭. 비어있으면 미러 안 함
    # NOTE: FOMC, 미국 거시, 잭슨홀은 Global Macro + 이슈 탭 둘 다 올림 (사용자 요청)
    mirror_to: str = ""

    # 퍼온 글의 원 출처 (채널이 캡처한 트윗/공지 원문 주소 등). 없으면 url 사용
    origin_url: str = ""
