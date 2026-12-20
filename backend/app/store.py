from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

from app.config import settings


def _conn() -> sqlite3.Connection:
    db_path: Path = settings.sqlite_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS brief_usage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_hash TEXT NOT NULL,
                day_utc TEXT NOT NULL,
                hub_id TEXT NOT NULL,
                season TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_brief_usage_day ON brief_usage(day_utc)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_brief_usage_client ON brief_usage(client_hash, day_utc)"
        )


def hash_client(client_ip: str, user_agent: str) -> str:
    raw = f"{client_ip}|{user_agent}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:32]


def get_brief_quota(client_hash: str) -> Dict[str, int]:
    init_db()
    day_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _conn() as conn:
        user_used = int(
            conn.execute(
                "SELECT COUNT(*) FROM brief_usage WHERE client_hash = ?",
                (client_hash,),
            ).fetchone()[0]
        )
        global_used = int(
            conn.execute(
                "SELECT COUNT(*) FROM brief_usage WHERE day_utc = ?",
                (day_utc,),
            ).fetchone()[0]
        )
    return {
        "user_used": user_used,
        "user_limit": settings.brief_user_limit,
        "user_remaining": max(0, settings.brief_user_limit - user_used),
        "global_used": global_used,
        "global_limit": settings.brief_global_daily_limit,
        "global_remaining": max(0, settings.brief_global_daily_limit - global_used),
    }


def record_brief_usage(client_hash: str, hub_id: str, season: str) -> None:
    init_db()
    now = datetime.now(timezone.utc)
    with _conn() as conn:
        conn.execute(
            """
            INSERT INTO brief_usage (client_hash, day_utc, hub_id, season, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (client_hash, now.strftime("%Y-%m-%d"), hub_id, season, now.isoformat()),
        )
