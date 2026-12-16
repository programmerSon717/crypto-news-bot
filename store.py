"""발행 이력 저장소. URL(또는 소스별 고유 ID) 기준 중복 발행 방지."""
import hashlib
import re
import sqlite3
import time
from contextlib import contextmanager
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# URL 정규화 시 제거할 추적 파라미터
# ex) 블록미디어 RSS 링크에 ?utm_source=general&utm_medium=rss 붙음
_TRACKING = re.compile(r"^(utm_.*|fbclid|gclid)$")


def normalize_url(url: str) -> str:
    """URL 정규화 (소스 무관 중복 체크용).

    한 매체를 여러 피드로 등록하면(일반 + 규제 피드 등) 같은 기사가 두 번 들어오는데,
    seen 키는 소스이름+고유값 해시라 못 잡음. 그래서 URL 기준으로 한 번 더 거른다.

    스킴, www, 끝 슬래시, 추적 파라미터, 프래그먼트 제거. 일반 쿼리(?id=123 등)는 유지.
    """
    if not url:
        return ""
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return url.strip().lower()
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    query = urlencode([(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                       if not _TRACKING.match(k)])
    path = p.path.rstrip("/") or "/"
    return urlunsplit(("", host, path, query, "")).lstrip("/") or url.strip().lower()


def _as_float(v) -> float | None:
    """float 변환. origin_at 은 ALTER TABLE 로 추가한 TEXT 컬럼이라 문자열로 옴."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


class Store:
    def __init__(self, path: str):
        self.path = path
        with self._conn() as c:
            c.execute(
                """CREATE TABLE IF NOT EXISTS seen (
                    key TEXT PRIMARY KEY,
                    source TEXT,
                    title TEXT,
                    published_at REAL
                )"""
            )
            # 발행 메시지 id 저장 (editMessageText 수정, 삭제할 때 필요)
            c.execute(
                """CREATE TABLE IF NOT EXISTS published (
                    key TEXT PRIMARY KEY,
                    message_id INTEGER,
                    thread_id INTEGER,
                    source_url TEXT,
                    headline TEXT,
                    published_at REAL
                )"""
            )
            # 다이제스트용으로 분류, 요약문 컬럼 추가 (기존 DB 대응: 없을 때만 ALTER)
            cols = {r[1] for r in c.execute("PRAGMA table_info(published)")}
            # text: 발행 원문(HTML), 탭 이동 시 재사용
            # extra_ids: 사진+본문 두 메시지로 나갈 때 나머지 id (쉼표 구분)
            # photo_file_id: --resort 때 사진 재업로드 없이 재사용
            # origin_at: 원 게시 시각, --resort 정렬 기준 (발행 시각 아님)
            # mirror_ids: 다른 탭에 올린 사본 message_id (쉼표 구분)
            # NOTE: mirror_ids 를 extra_ids 에 섞으면 안 됨. extra_ids 는 같은 탭 소속이라
            #       --resort 가 한 탭으로 몰아넣음
            for col in ("category", "lede", "text", "extra_ids",
                        "photo_file_id", "origin_at", "mirror_ids"):
                if col not in cols:
                    c.execute(f"ALTER TABLE published ADD COLUMN {col} TEXT")
            # 소스 무관 URL 색인 (seen 은 소스별 해시라 다른 피드로 들어온 같은 기사를 못 잡음)
            c.execute(
                """CREATE TABLE IF NOT EXISTS seen_urls (
                    url_key TEXT PRIMARY KEY,
                    source TEXT,
                    title TEXT,
                    first_seen REAL
                )"""
            )
            # 색인이 비었으면 기존 발행글로 1회 백필 (안 하면 도입 직후 과거 기사 재발행됨)
            if not c.execute("SELECT 1 FROM seen_urls LIMIT 1").fetchone():
                rows = c.execute(
                    "SELECT source_url, headline FROM published WHERE source_url IS NOT NULL"
                ).fetchall()
                now = time.time()
                c.executemany(
                    "INSERT OR IGNORE INTO seen_urls (url_key, source, title, first_seen)"
                    " VALUES (?,?,?,?)",
                    [(normalize_url(u), "backfill", t or "", now)
                     for u, t in rows if normalize_url(u)],
                )
                if rows:
                    print(f"[store] 기존 발행 {len(rows)}건을 URL 색인에 등록")

            # 다이제스트 중복 발행 방지 (요약한 구간 기록)
            c.execute(
                """CREATE TABLE IF NOT EXISTS digest_log (
                    scope TEXT,
                    window_end REAL,
                    message_id INTEGER,
                    PRIMARY KEY (scope, window_end)
                )"""
            )

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path)
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def make_key(source: str, unique: str) -> str:
        return hashlib.sha256(f"{source}::{unique}".encode()).hexdigest()

    def is_seen(self, key: str) -> bool:
        with self._conn() as c:
            row = c.execute("SELECT 1 FROM seen WHERE key=?", (key,)).fetchone()
            return row is not None

    def is_url_seen(self, url: str) -> bool:
        """소스 무관하게 이미 처리한 URL 인지 확인."""
        k = normalize_url(url)
        if not k:
            return False
        with self._conn() as c:
            return c.execute("SELECT 1 FROM seen_urls WHERE url_key=?", (k,)).fetchone() is not None

    def mark_url_seen(self, url: str, source: str, title: str):
        k = normalize_url(url)
        if not k:
            return
        with self._conn() as c:
            c.execute(
                "INSERT OR IGNORE INTO seen_urls (url_key, source, title, first_seen)"
                " VALUES (?,?,?,?)",
                (k, source, title, time.time()),
            )

    def mark_seen(self, key: str, source: str, title: str):
        with self._conn() as c:
            c.execute(
                "INSERT OR IGNORE INTO seen (key, source, title, published_at) VALUES (?,?,?,?)",
                (key, source, title, time.time()),
            )

    def record_published(self, key: str, message_id: int, thread_id: int | None,
                         source_url: str, headline: str,
                         category: str = "", lede: str = "", text: str = "",
                         extra_ids: list | None = None, photo_file_id: str = "",
                         origin_at: float | None = None,
                         mirror_ids: list | None = None):
        with self._conn() as c:
            c.execute(
                """INSERT OR REPLACE INTO published
                   (key, message_id, thread_id, source_url, headline,
                    published_at, category, lede, text, extra_ids,
                    photo_file_id, origin_at, mirror_ids)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (key, message_id, thread_id, source_url, headline, time.time(),
                 category, lede, text, ",".join(str(i) for i in (extra_ids or [])),
                 photo_file_id, origin_at,
                 ",".join(str(i) for i in (mirror_ids or []))),
            )

    def all_published(self) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                """SELECT key, message_id, thread_id, category, headline, lede, text,
                          extra_ids, photo_file_id, origin_at, mirror_ids
                   FROM published ORDER BY published_at"""
            ).fetchall()
        return [
            {"key": r[0], "message_id": r[1], "thread_id": r[2], "category": r[3] or "",
             "headline": r[4] or "", "lede": r[5] or "", "text": r[6] or "",
             "extra_ids": [int(x) for x in (r[7] or "").split(",") if x.strip()],
             "photo_file_id": r[8] or "", "origin_at": _as_float(r[9]),
             "mirror_ids": [int(x) for x in (r[10] or "").split(",") if x.strip()]}
            for r in rows
        ]

    def update_published_ids(self, key: str, message_id: int, extra_ids: list):
        """재정렬 후 새 message_id 로 갱신."""
        with self._conn() as c:
            c.execute(
                "UPDATE published SET message_id=?, extra_ids=? WHERE key=?",
                (message_id, ",".join(str(i) for i in extra_ids), key),
            )

    def update_published_location(self, key: str, message_id: int,
                                  thread_id: int | None, category: str):
        with self._conn() as c:
            c.execute(
                "UPDATE published SET message_id=?, thread_id=?, category=? WHERE key=?",
                (message_id, thread_id, category, key),
            )

    def published_between(self, start: float, end: float) -> list[dict]:
        """구간 내 발행글 목록 (오래된 순, 다이제스트용)."""
        with self._conn() as c:
            rows = c.execute(
                """SELECT category, headline, lede, source_url, message_id, published_at
                   FROM published
                   WHERE published_at >= ? AND published_at < ?
                   ORDER BY published_at""",
                (start, end),
            ).fetchall()
        return [
            {"category": r[0] or "이슈", "headline": r[1], "lede": r[2] or "",
             "source_url": r[3] or "", "message_id": r[4], "published_at": r[5]}
            for r in rows
        ]

    def recent_for_dedup(self, hours: int = 12, limit: int = 10) -> list[dict]:
        """모델 중복 판정용 최근 발행 목록.

        헤드라인 + 한 줄 요약만 넘김 (본문까지 넣으면 토큰만 늘고 판정은 그대로).
        """
        since = time.time() - hours * 3600
        with self._conn() as c:
            rows = c.execute(
                """SELECT headline, lede, published_at, source_url
                   FROM published WHERE published_at >= ?
                   ORDER BY published_at DESC LIMIT ?""",
                (since, limit),
            ).fetchall()
        out = []
        for headline, lede, ts, url in rows:
            host = ""
            if url:
                host = url.split("//")[-1].split("/")[0].replace("www.", "")
            out.append({
                "headline": headline or "",
                "lede": lede or "",
                "when": time.strftime("%m-%d %H:%M", time.localtime(ts)),
                "source": host or "이전 발행",
            })
        return out

    def recent_headlines(self, hours: int = 24, limit: int = 400) -> list[tuple[str, str]]:
        """(탭, 헤드라인) 최근 발행 목록. eventdup 코드 중복 판정용.

        recent_for_dedup 은 모델 입력용이라 개수를 아끼지만, 여기는 코드에서만 쓰므로
        헤드라인만 수백 건 넣어도 비용 없음.
        """
        since = time.time() - hours * 3600
        with self._conn() as c:
            rows = c.execute(
                """SELECT category, headline FROM published
                   WHERE published_at >= ? AND headline IS NOT NULL
                   ORDER BY published_at DESC LIMIT ?""",
                (since, limit),
            ).fetchall()
        return [(r[0] or "", r[1]) for r in rows]

    def kv_get(self, key: str, default: str = "") -> str:
        """운영 상태값 조회 (자료검색 탭 getUpdates offset, 일일 호출 수 등)."""
        with self._conn() as c:
            c.execute("CREATE TABLE IF NOT EXISTS kv "
                      "(k TEXT PRIMARY KEY, v TEXT)")
            row = c.execute("SELECT v FROM kv WHERE k=?", (key,)).fetchone()
        return row[0] if row else default

    def kv_set(self, key: str, value: str) -> None:
        with self._conn() as c:
            c.execute("CREATE TABLE IF NOT EXISTS kv "
                      "(k TEXT PRIMARY KEY, v TEXT)")
            c.execute("INSERT INTO kv (k, v) VALUES (?,?) "
                      "ON CONFLICT(k) DO UPDATE SET v=excluded.v", (key, value))

    def add_call_counts(self, day: str, counts: dict) -> dict:
        """일일 모델 호출 수 누적. {"모델|종류": n} 형식, 누적 후 전체를 반환.

        NOTE: 무료 한도 소진 원인을 추정 말고 실제로 세려고 만든 것 (summarizer._count 참고)
        """
        import json as _json
        cur = _json.loads(self.kv_get(f"calls:{day}", "{}") or "{}")
        for k, v in (counts or {}).items():
            cur[k] = cur.get(k, 0) + int(v)
        self.kv_set(f"calls:{day}", _json.dumps(cur, ensure_ascii=False))
        return cur

    def searchable(self, limit: int = 30000) -> list[tuple]:
        """자료검색 색인(search.Index)용 발행글 목록.

        본문(text)은 제외. HTML, 이모지, 해시태그 때문에 잡음이 크고 리드로 충분함.
        원문은 message_id 로 채널 글 링크.
        """
        with self._conn() as c:
            rows = c.execute(
                """SELECT key, category, headline, lede, message_id, thread_id,
                          source_url, published_at
                   FROM published WHERE headline IS NOT NULL
                   ORDER BY published_at DESC LIMIT ?""", (limit,),
            ).fetchall()
        return [tuple(r) for r in rows]

    def all_headlines(self, limit: int = 30000) -> list[str]:
        """전체 발행 헤드라인 (IDF 학습용)."""
        with self._conn() as c:
            rows = c.execute(
                "SELECT headline FROM published WHERE headline IS NOT NULL "
                "ORDER BY published_at DESC LIMIT ?", (limit,),
            ).fetchall()
        return [r[0] for r in rows]

    def digest_done(self, scope: str, window_end: float) -> bool:
        with self._conn() as c:
            row = c.execute(
                "SELECT 1 FROM digest_log WHERE scope=? AND window_end=?",
                (scope, window_end),
            ).fetchone()
            return row is not None

    def record_digest(self, scope: str, window_end: float, message_id: int):
        with self._conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO digest_log (scope, window_end, message_id) VALUES (?,?,?)",
                (scope, window_end, message_id),
            )

    def drop_published(self, key: str):
        """발행 기록만 삭제. seen 은 남겨서 재수집 방지."""
        with self._conn() as c:
            c.execute("DELETE FROM published WHERE key=?", (key,))

    def forget(self, key: str):
        """재발행 가능하도록 이력 삭제."""
        with self._conn() as c:
            c.execute("DELETE FROM seen WHERE key=?", (key,))
            c.execute("DELETE FROM published WHERE key=?", (key,))
