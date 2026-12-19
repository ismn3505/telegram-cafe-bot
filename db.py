"""Tiny SQLite storage for orders."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

DB_PATH = "orders.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    INTEGER NOT NULL,
                name       TEXT    NOT NULL,
                phone      TEXT    NOT NULL,
                items      TEXT    NOT NULL,   -- JSON: [{"name": ..., "qty": ..., "price": ...}]
                total      REAL    NOT NULL,
                created_at TEXT    NOT NULL
            )
            """
        )


def add_order(user_id: int, name: str, phone: str, items: list[dict], total: float) -> int:
    with closing(_connect()) as conn, conn:
        cur = conn.execute(
            "INSERT INTO orders (user_id, name, phone, items, total, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                user_id,
                name,
                phone,
                json.dumps(items, ensure_ascii=False),
                total,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            ),
        )
        return cur.lastrowid


def last_orders(limit: int = 10) -> list[sqlite3.Row]:
    with closing(_connect()) as conn:
        return conn.execute(
            "SELECT * FROM orders ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
