"""SQLite helpers: connections, schema setup, upserts and the sync log.

Each call opens its own short-lived connection. That keeps things simple and
safe when the background sync thread and web requests run at the same time.
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings

SCHEMA_FILE = Path(__file__).with_name("schema.sql")


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    path = Path(settings.db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")  # lets reads happen while a sync writes
    return conn


@contextmanager
def get_db():
    """`with get_db() as conn:` commits on success, rolls back on error."""
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_db() as conn:
        conn.executescript(SCHEMA_FILE.read_text())
        _migrate(conn)


# Columns added after a table was first created: (table, column, type, (league, dataset) to refill).
# CREATE TABLE IF NOT EXISTS won't add them to an existing DB, so add them here. If a
# finished season was "saved for good" without them, clear that flag so the next
# refresh downloads it once more and fills the new columns.
_ADDED_COLUMNS = [
    ("nba_team_ratings", "paint_allowed", "REAL", ("nba", "team_ratings")),
]


def _migrate(conn: sqlite3.Connection) -> None:
    for table, col, typ, refill in _ADDED_COLUMNS:
        have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        if col not in have:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
            conn.execute("UPDATE sync_log SET is_complete = 0 WHERE league = ? AND dataset = ?", refill)


def upsert(conn: sqlite3.Connection, table: str, rows: list[dict], key_cols: list[str],
           update_cols: list[str] | None = None) -> int:
    """Insert rows; if the key already exists, update the other columns.

    `update_cols` limits which columns get overwritten on conflict (default: all non-key).
    """
    if not rows:
        return 0
    cols = list(rows[0].keys())
    updates = update_cols if update_cols is not None else [c for c in cols if c not in key_cols]
    on_conflict = (
        "UPDATE SET " + ", ".join(f"{c}=excluded.{c}" for c in updates) if updates else "NOTHING"
    )
    sql = (
        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))}) "
        f"ON CONFLICT({', '.join(key_cols)}) DO {on_conflict}"
    )
    conn.executemany(sql, [tuple(r[c] for c in cols) for r in rows])
    return len(rows)


# ───────────── sync_log ─────────────

def log_sync(league: str, dataset: str, season: str, *, ok: bool, message: str = "",
             rows: int = 0, complete: bool = False) -> None:
    now = utcnow()
    with get_db() as conn:
        conn.execute(
            """INSERT INTO sync_log (league, dataset, season, last_attempt_at, last_success_at,
                                     status, message, rows, is_complete)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(league, dataset, season) DO UPDATE SET
                 last_attempt_at = excluded.last_attempt_at,
                 last_success_at = COALESCE(excluded.last_success_at, sync_log.last_success_at),
                 status = excluded.status,
                 message = excluded.message,
                 rows = CASE WHEN excluded.status = 'ok' THEN excluded.rows ELSE sync_log.rows END,
                 is_complete = MAX(sync_log.is_complete, excluded.is_complete)""",
            (league, dataset, season, now, now if ok else None,
             "ok" if ok else "error", message, rows, int(complete)),
        )


def sync_entries(league: str) -> list[dict]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM sync_log WHERE league = ? ORDER BY dataset, season", (league,)
        ).fetchall()
    return [dict(r) for r in rows]


def is_complete(league: str, dataset: str, season: str) -> bool:
    with get_db() as conn:
        row = conn.execute(
            "SELECT is_complete FROM sync_log WHERE league=? AND dataset=? AND season=?",
            (league, dataset, season),
        ).fetchone()
    return bool(row and row["is_complete"])
