"""프롬프트 진입점.

실제 내용은 prompts_ko.py. 예전엔 언어 선택기였는데 영문판이
별도 리포(programmerSon717/crypto-news-bot-en)로 분리돼서 지금은 re-export 만 함.

NOTE: prompts_ko.py 는 예전 prompts.py 를 이름만 바꾼 것 (바이트 단위 동일).
합치다 한 글자라도 틀어지면 발행문이 바뀌므로 분리 유지. tests/ko_snapshot.py 로 대조 중.
"""
from prompts_ko import *          # noqa: F401,F403
from prompts_ko import (          # noqa: F401
    ANSWER_SYSTEM_PROMPT, build_answer_prompt,
    build_digest_prompt, build_insight_prompt, build_overview_prompt,
    build_purge_prompt, build_recent_block, build_reroute_prompt,
    build_user_prompt,
)
