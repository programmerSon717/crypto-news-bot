"""총괄 브리핑(overview) 누적 발행 횟수 출력.

워크플로에서 다이제스트 전후 값을 비교해 이번 회차 브리핑 발행 여부 판단용.
(로그 문구 grep 은 문구 바뀌면 깨져서 안 씀)
숫자 한 줄만 출력, 실패 시 0 출력 (루프 안 멈추게).
"""
import os
import sqlite3

try:
    db = os.getenv("DB_PATH", "botstate.sqlite3")
    con = sqlite3.connect(db)
    print(con.execute(
        "SELECT count(*) FROM digest_log WHERE scope='overview'").fetchone()[0])
except Exception:
    print(0)
