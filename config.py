"""환경변수 기반 설정. .env 파일 또는 시스템 환경변수 사용."""
import os
from dataclasses import dataclass, field

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


@dataclass
class Settings:
    # Telegram
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_channel_id: str = os.getenv("TELEGRAM_CHANNEL_ID", "")  # 예: @my_crypto_brief 또는 -100xxxxxxxxxx

    # Gemini (무료 티어), 요약 엔진
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    # NOTE: 무료 티어 일일 한도 500건으로 제일 큼. 나머지 flash 계열은 20건/일이라
    # 주 모델로 쓰면 하루 20건에서 발행 멈춤 (summarizer.FALLBACK_MODELS 참고)

    # ---- 자료검색 전용 봇 ----
    # 발행 봇과 별도 봇 사용. 검색은 1:1 대화에서만 함(privacy).
    # 같은 봇이면 뉴스 채널이랑 개인 질문이 대화 목록에 섞임.
    # 비워 두면 발행 봇 그대로 사용 (동작 동일)
    assistant_bot_token: str = os.getenv("ASSISTANT_BOT_TOKEN", "")
    # 안내문용 봇 사용자명 (@ 없이)
    assistant_bot_username: str = os.getenv("ASSISTANT_BOT_USERNAME", "")

    # 자료검색 탭 전용 Gemini 키. 비워 두면 발행용 키 같이 씀.
    # NOTE: 무료 한도가 프로젝트 단위라 같은 키면 검색이 발행 몫을 깎음.
    # 2026-10-01 기준 검색 질문 2건 중 1건이 검색 결과만으로 떨어졌음.
    # 별도 프로젝트 키 넣으면 간섭 없음. 없어도 기능은 돌아감 (답변이 투박해질 뿐)
    gemini_search_api_key: str = os.getenv("GEMINI_SEARCH_API_KEY", "")

    # (구) Anthropic. 현재 미사용, 롤백 참고용으로만 남겨둠
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    claude_model: str = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")

    # 폴링 주기(초)
    poll_exchange_sec: int = int(os.getenv("POLL_EXCHANGE_SEC", "120"))   # 거래소 공지
    poll_rss_sec: int = int(os.getenv("POLL_RSS_SEC", "420"))             # 뉴스 RSS

    # 발행 필터: 중요도(1~5) 이 값 미만은 발행 안 함
    min_importance: int = int(os.getenv("MIN_IMPORTANCE", "3"))
    # 정책 탭 전용 문턱. 지금은 기본값과 같지만 분리해 둠.
    # NOTE: 규제 기사는 3점이 많아서 문턱 올리면 나라별 탭부터 비게 됨.
    # NOTE: 예전에 이슈 탭만 4로 올렸다가 토큰화 주식 거래량, 온체인 대규모 출금,
    # 시총 비교 같은 진짜 시장 뉴스까지 3점이라 같이 잘렸음 (유효 20건 중 발행 1건).
    # 범위는 중요도 말고 크립토 주제 여부로 거름 (prompts 의 '크립토 관련성' 절)
    policy_min_importance: int = int(os.getenv("POLICY_MIN_IMPORTANCE", "3"))

    # 이 시간보다 오래된 기사는 발행 안 함 (0이면 제한 없음)
    # NOTE: 무료 한도가 빡빡해서 과거 기사까지 처리하면 최신 뉴스가 밀림.
    # 걸러진 건 '본 것'으로만 기록 (다음 실행에서 재수집 방지)
    max_age_hours: int = int(os.getenv("MAX_AGE_HOURS", "12"))
    # 국가별 규제 기사는 따로 넉넉하게.
    # NOTE: 구글뉴스 검색이 when:7d 라 며칠 지난 기사가 대부분. 12시간으로 자르면
    # 195건 중 1건만 남아서 나라별 탭이 통째로 빔 (2026-08-30).
    # when:1d 로 좁히면 베트남, 싱가포르, UAE 가 0건 됨
    regulation_max_age_hours: int = int(os.getenv("REGULATION_MAX_AGE_HOURS", "48"))

    # 1회 실행(--once) 발행 시간 상한(초). 0이면 무제한
    # NOTE: CI job 타임아웃으로 취소되면 발행 이력이 저장 안 돼서 다음 실행에 중복 발행됨.
    # 그 전에 알아서 멈추게 하는 용도
    run_budget_sec: int = int(os.getenv("RUN_BUDGET_SEC", "0"))

    db_path: str = os.getenv("DB_PATH", "botstate.sqlite3")

    # 포럼 토픽(탭) 사용 여부. 슈퍼그룹에서만 동작
    use_topics: bool = os.getenv("USE_TOPICS", "false").lower() == "true"
    topics_file: str = os.getenv("TOPICS_FILE", "topics.json")

    # 공개 텔레그램 채널은 웹 미리보기(t.me/s/...)로 읽음. 로그인 불필요, 클라우드에서도 됨
    # 비공개 채널만 아래 Telethon 필요
    tg_web_channels: list = field(default_factory=lambda: [
        c.strip() for c in os.getenv(
            "TG_WEB_CHANNELS", os.getenv("TG_SOURCE_CHANNELS", "")
        ).split(",") if c.strip()
    ])

    # 텔레그램 채널 수집(Telethon). my.telegram.org 에서 발급
    tg_api_id: str = os.getenv("TG_API_ID", "")
    tg_api_hash: str = os.getenv("TG_API_HASH", "")
    tg_source_channels: list = field(default_factory=lambda: [
        c.strip() for c in os.getenv("TG_SOURCE_CHANNELS", "").split(",") if c.strip()
    ])

    # 국가별 규제(Regulation) 전용 소스
    # 크립토 매체 대부분 Regulation 섹션 RSS 가 없음 (대부분 404).
    # 그래서 구글뉴스 검색 피드로 "국가 + 규제" 검색.
    # 힌트에 '규제' 있으면 프롬프트가 정책 탭 후보로 우선 판단
    regulation_sources: list = field(default_factory=lambda: [
        ("규제:미국", "crypto regulation SEC OR CFTC OR stablecoin bill when:7d", "en-US", "US", "US:en", "미국/규제"),
        ("규제:한국", "가상자산 규제 금융위 OR 금감원 OR 디지털자산기본법 when:7d", "ko", "KR", "KR:ko", "한국/규제"),
        ("규제:일본", "暗号資産 規制 金融庁 OR ステーブルコイン when:7d", "ja", "JP", "JP:ja", "일본/규제"),
        ("규제:홍콩", "Hong Kong crypto regulation SFC OR stablecoin when:7d", "en-US", "US", "US:en", "홍콩/규제"),
        ("규제:싱가포르",  # NOTE: 예전 쿼리 "Singapore crypto regulation MAS OR digital token" 은 구글이
         # Singapore crypto regulation (MAS OR digital token) 으로 해석해서
         # 싱가포르 무관한 글로벌 기사가 섞였음 (51건 중 9건만 싱가포르).
         # MAS 따옴표 고정 후 20건 중 18건 싱가포르
         'Singapore "MAS" crypto OR digital asset OR stablecoin when:14d', "en-US", "US", "US:en", "싱가포르/규제"),
        ("규제:UAE", "UAE OR Dubai crypto regulation VARA OR ADGM when:7d", "en-US", "US", "US:en", "UAE/규제"),
        ("규제:베트남", "quy định tài sản số OR crypto Việt Nam when:7d", "vi", "VN", "VN:vi", "베트남/규제"),
        ("규제:중국", "China crypto regulation PBOC OR digital yuan when:7d", "en-US", "US", "US:en", "중국/규제"),
        # 아래는 RSS 없는 매체를 site: 검색으로 대체
        # (Decenter, The Block, CoinDesk 규제, Blockhead, BlockBeats, Odaily, Caixin,
        #  Foresight News, VIR 전부 피드 경로 못 찾음)
        ("Decenter", "site:decenter.kr 가상자산 OR 디지털자산 OR 스테이블코인 when:7d", "ko", "KR", "KR:ko", "한국/규제"),
        # 중국어 원문 정책 기사. 위 영어 쿼리는 서방 매체만 잡혀서
        # 인민은행, 증감회 발표를 놓침
        ("규제:중국", "中国 加密货币 OR 稳定币 OR 区块链 监管 OR 政策 when:7d",
         "zh-CN", "CN", "CN:zh-Hans", "중국/규제"),
        ("CoinDesk 규제", "site:coindesk.com regulation OR SEC OR policy when:7d", "en-US", "US", "US:en", "미국/규제"),
        ("The Block", "site:theblock.co regulation OR policy OR SEC when:7d", "en-US", "US", "US:en", "미국/규제"),
        ("Blockhead", "site:blockhead.co MAS OR regulation OR tokenisation when:7d", "en-US", "US", "US:en", "싱가포르/규제"),
        ("BlockBeats", "site:theblockbeats.info 香港 OR 监管 OR 稳定币 when:7d", "zh-CN", "CN", "CN:zh-Hans", "중국/규제"),
        ("Odaily", "site:odaily.news 监管 OR 稳定币 OR 香港 when:7d", "zh-CN", "CN", "CN:zh-Hans", "중국/규제"),
        ("Foresight News", "site:foresightnews.pro 香港 OR 监管 OR RWA when:7d", "zh-CN", "CN", "CN:zh-Hans", "홍콩/규제"),
        ("Vietnam Investment Review", "site:vir.com.vn crypto OR blockchain OR digital asset when:7d", "en-US", "US", "US:en", "베트남/규제"),
    ])

    # 긴급 레인 전용 소스. 짧은 주기로 따로 돌림 (urgent.py 참고)
    # NOTE: 여기 있는 건 rss_sources 에 넣지 말 것 (전체 스윕에서 중복 수집됨)
    # investing.com 이 경제지표 발표를 나라별로 제일 빨리 올림
    # (경제 캘린더 페이지, AJAX 는 Cloudflare 403 이라 RSS 만 사용 가능)
    urgent_sources: list = field(default_factory=lambda: [
        # NOTE: news_95(경제 지표 뉴스) 제외. Trading Economics 가 같은 발표를
        # 더 정확하게 줘서 같이 두면 같은 지표가 두 번 발행됨
        ("Investing 경제뉴스", "https://kr.investing.com/rss/news_14.rss", "지표"),
        # FOMC 성명, 연준 의장 연설 1차 출처 (매체보다 빠름)
        ("연준 보도자료", "https://www.federalreserve.gov/feeds/press_all.xml", "미국"),
    ])

    # RSS 소스: (이름, URL, 기본 분류 힌트). 2026-08 기준 수신 확인된 피드만 등록
    rss_sources: list = field(default_factory=lambda: [
        # ---- 국가별 지정 매체 (2026-08-17 피드 수신 확인) ----
        # 한국
        ("ZDNet Korea", "https://zdnet.co.kr/feed", "한국"),
        # 미국
        ("DL News", "https://dlnews.com/arc/outboundfeeds/rss/", "미국"),
        # UAE
        ("Arabian Business", "https://arabianbusiness.com/feed", "UAE"),
        ("FinTech News ME", "https://fintechnews.ae/feed", "UAE"),
        ("Economy Middle East", "https://economymiddleeast.com/feed", "UAE"),
        ("Gulf News", "https://gulfnews.com/feed", "UAE"),
        # 싱가포르
        ("FinTech News SG", "https://fintechnews.sg/feed", "싱가포르"),
        ("Tech in Asia", "https://techinasia.com/feed", "싱가포르"),
        # 베트남
        ("Vietnam News", "https://vietnamnews.vn/rss/economy.rss", "베트남"),
        ("VnExpress", "https://vnexpress.net/rss/kinh-doanh.rss", "베트남"),
        # 중국
        ("PANews", "https://panewslab.com/rss.xml", "중국"),
        ("ChainCatcher", "https://chaincatcher.com/rss.xml", "중국"),
        # 홍콩
        ("MetaEra", "https://metaera.hk/rss.xml", "홍콩"),
        # 일본
        ("NADA NEWS", "https://coindeskjapan.com/feed", "일본"),
        ("CoinChoice", "https://coinchoice.net/feed", "일본"),

        # 크립토 매체의 규제 섹션 (실제로 규제만 걸러 나오는 것만 등록)
        ("CryptoSlate 규제", "https://cryptoslate.com/regulation/feed/", "해외/규제"),
        ("CryptoBriefing 규제", "https://cryptobriefing.com/category/regulation/feed/", "해외/규제"),
        ("Blockworks 정책", "https://blockworks.co/feed/category/policy", "해외/규제"),
        # 국내
        ("블록미디어", "https://www.blockmedia.co.kr/feed", "국내"),
        ("토큰포스트", "https://www.tokenpost.kr/rss", "국내"),
        ("블록체인투데이", "https://www.blockchaintoday.co.kr/rss/allArticle.xml", "국내"),
        ("금융위원회 보도자료", "http://www.fsc.go.kr/about/fsc_bbs_rss/?fid=0111", "국내"),
        # ("블록미디어 정책", ".../feed?cat=policy") 제거 (2026-08-28)
        # NOTE: cat=policy 필터가 안 먹어서 일반 피드랑 똑같은 10건이 옴.
        # 소스 이름만 달라서 중복제거 키가 갈려 같은 기사가 두 번 발행됐었음
        # 일본: 현지 매체여야 금융청(FSA) 소식이 제때 잡힘
        ("CoinPost(일본)", "https://coinpost.jp/?feed=rss2", "일본"),
        ("あたらしい経済(일본)", "https://www.neweconomy.jp/feed", "일본"),
        # 홍콩, 아시아
        ("Forkast(아시아)", "https://forkast.news/feed/", "아시아"),
        ("SCMP(홍콩)", "https://www.scmp.com/rss/36/feed", "홍콩"),
        # 싱가포르: MAS, 금융권 소식
        ("Business Times(싱가포르)", "https://www.businesstimes.com.sg/rss/banking-finance", "싱가포르"),
        ("Straits Times(싱가포르)", "https://www.straitstimes.com/news/business/rss.xml", "싱가포르"),
        # 미국 규제기관 원문
        ("CFTC 보도자료", "https://www.cftc.gov/RSS/RSSGP/rssgp.xml", "미국"),
        ("연준 보도자료", "https://www.federalreserve.gov/feeds/press_all.xml", "미국"),
        # 해외
        # 로이터는 2020년 자체 RSS 폐지. 구글뉴스 검색 피드로 우회
        ("로이터(크립토)",
         "https://news.google.com/rss/search?q=site%3Areuters.com%20crypto%20OR%20bitcoin%20OR%20cryptocurrency&hl=en-US&gl=US&ceid=US%3Aen",
         "해외"),
        ("로이터(규제)",
         "https://news.google.com/rss/search?q=site%3Areuters.com%20crypto%20regulation%20OR%20SEC%20OR%20stablecoin&hl=en-US&gl=US&ceid=US%3Aen",
         "해외"),
        ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/", "해외"),
        ("Bitcoin.com", "https://news.bitcoin.com/feed/", "해외"),
        ("CryptoSlate", "https://cryptoslate.com/feed/", "해외"),
        ("Cointelegraph", "https://cointelegraph.com/rss", "해외"),
        ("Cointelegraph 규제", "https://cointelegraph.com/rss/tag/regulation", "해외"),
        ("The Block", "https://www.theblock.co/rss.xml", "해외"),
        ("Decrypt", "https://decrypt.co/feed", "해외"),
        ("The Defiant", "https://thedefiant.io/api/feed", "해외"),
        ("Protos", "https://protos.com/feed/", "해외"),
        ("SEC 보도자료", "https://www.sec.gov/news/pressreleases.rss", "해외"),
    ])


settings = Settings()
