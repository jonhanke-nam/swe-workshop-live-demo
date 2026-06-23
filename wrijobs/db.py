"""SQLite storage with FTS5 full-text search over WRI job postings."""

import sqlite3
from contextlib import contextmanager
from datetime import date
from typing import Iterator, Optional

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    slug         TEXT PRIMARY KEY,   -- stable id from the job URL path
    title        TEXT NOT NULL,
    url          TEXT NOT NULL,
    location     TEXT,
    pubdate      TEXT,               -- as shown on the listing (free text)
    description  TEXT,               -- full text from the detail page
    status       TEXT NOT NULL DEFAULT 'open',  -- 'open' | 'closed'
    first_seen   TEXT NOT NULL,      -- ISO date first catalogued
    last_seen    TEXT NOT NULL,      -- ISO date last present on the board
    closed_on    TEXT                -- ISO date it disappeared from the board
);

-- Full-text index. Mirrors rows in `jobs`, keyed by slug via `content_rowid`
-- is not used (slug is text); instead we store slug as an unindexed column.
CREATE VIRTUAL TABLE IF NOT EXISTS jobs_fts USING fts5(
    title,
    location,
    description,
    slug UNINDEXED,
    tokenize = 'porter unicode61'
);
"""


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    config.ensure_dirs()
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def _reindex_fts(conn: sqlite3.Connection, slug: str) -> None:
    conn.execute("DELETE FROM jobs_fts WHERE slug = ?;", (slug,))
    row = conn.execute(
        "SELECT title, location, description, slug FROM jobs WHERE slug = ?;",
        (slug,),
    ).fetchone()
    if row is not None:
        conn.execute(
            "INSERT INTO jobs_fts (title, location, description, slug) "
            "VALUES (?, ?, ?, ?);",
            (row["title"], row["location"], row["description"], row["slug"]),
        )


def upsert_job(
    conn: sqlite3.Connection,
    *,
    slug: str,
    title: str,
    url: str,
    location: Optional[str],
    pubdate: Optional[str],
    description: Optional[str],
    today: str,
) -> bool:
    """Insert or update a job seen on the board today.

    Returns True if the job is newly catalogued (first time we've seen it).
    """
    existing = conn.execute(
        "SELECT slug FROM jobs WHERE slug = ?;", (slug,)
    ).fetchone()

    if existing is None:
        conn.execute(
            "INSERT INTO jobs "
            "(slug, title, url, location, pubdate, description, status, "
            " first_seen, last_seen, closed_on) "
            "VALUES (?, ?, ?, ?, ?, ?, 'open', ?, ?, NULL);",
            (slug, title, url, location, pubdate, description, today, today),
        )
        is_new = True
    else:
        conn.execute(
            "UPDATE jobs SET title=?, url=?, location=?, pubdate=?, "
            "description=COALESCE(?, description), status='open', "
            "last_seen=?, closed_on=NULL WHERE slug=?;",
            (title, url, location, pubdate, description, today, slug),
        )
        is_new = False

    _reindex_fts(conn, slug)
    return is_new


def mark_missing_as_closed(
    conn: sqlite3.Connection, present_slugs: set[str], today: str
) -> int:
    """Mark any currently-open job not seen today as closed. Returns count."""
    rows = conn.execute("SELECT slug FROM jobs WHERE status = 'open';").fetchall()
    closed = 0
    for row in rows:
        if row["slug"] not in present_slugs:
            conn.execute(
                "UPDATE jobs SET status='closed', closed_on=? WHERE slug=?;",
                (today, row["slug"]),
            )
            closed += 1
    return closed


def search_jobs(
    query: str = "",
    status: str = "open",
    new_since: Optional[str] = None,
) -> list[sqlite3.Row]:
    """Return jobs, optionally filtered by FTS query, status, and recency.

    `status` is one of 'open', 'closed', or 'all'.
    `new_since` (ISO date) restricts to jobs first_seen on/after that date.
    """
    clauses: list[str] = []
    params: list[object] = []
    has_query = bool(query.strip())

    if has_query:
        # bm25() weights columns (title, location, description, slug). Title and
        # location are weighted far above description so that boilerplate shared
        # across every posting can't outrank a genuine title/location hit.
        base = (
            "SELECT j.*, bm25(jobs_fts, 10.0, 6.0, 1.0, 0.0) AS rank "
            "FROM jobs j JOIN jobs_fts f ON f.slug = j.slug"
        )
        clauses.append("jobs_fts MATCH ?")
        params.append(_fts_query(query))
    else:
        base = "SELECT j.* FROM jobs j"

    if status in ("open", "closed"):
        clauses.append("j.status = ?")
        params.append(status)

    if new_since:
        clauses.append("j.first_seen >= ?")
        params.append(new_since)

    sql = base
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    if has_query:
        # Most relevant first (lower bm25 = better), open jobs above closed.
        sql += " ORDER BY (j.status='open') DESC, rank ASC;"
    else:
        # No query: newest postings first; closed ones sink below open ones.
        sql += " ORDER BY (j.status='open') DESC, j.first_seen DESC, j.title ASC;"

    with connect() as conn:
        return conn.execute(sql, params).fetchall()


def get_job(slug: str) -> Optional[sqlite3.Row]:
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM jobs WHERE slug = ?;", (slug,)
        ).fetchone()


def counts() -> dict[str, int]:
    with connect() as conn:
        open_n = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE status='open';"
        ).fetchone()[0]
        closed_n = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE status='closed';"
        ).fetchone()[0]
        today = date.today().isoformat()
        new_n = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE status='open' AND first_seen=?;",
            (today,),
        ).fetchone()[0]
    return {"open": open_n, "closed": closed_n, "new_today": new_n}


def _fts_query(raw: str) -> str:
    """Turn a user query into a safe FTS5 MATCH expression.

    Each whitespace-separated term is quoted (so punctuation can't be read as
    FTS syntax) and ANDed together. Terms are matched on their stem (the index
    uses the porter stemmer), so 'intern' matches 'interns'/'interning' but not
    unrelated words like 'international'. Results are then ordered by relevance.
    """
    terms = [t for t in raw.split() if t]
    quoted = []
    for t in terms:
        safe = t.replace('"', '')
        if safe:
            quoted.append(f'"{safe}"')
    return " AND ".join(quoted) if quoted else '""'
