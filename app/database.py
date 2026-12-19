import os
import sqlite3
import ssl
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import pg8000.dbapi
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

RAW_DB_URL = os.environ.get("DATABASE_URL", "").strip()
USE_POSTGRES = bool(RAW_DB_URL)
IS_EPHEMERAL_DB = bool(os.environ.get("VERCEL") and not USE_POSTGRES)


class DBClient:
    """Lightweight database wrapper supporting both local SQLite and cloud PostgreSQL."""

    def __init__(self, conn: Any, is_postgres: bool):
        self.conn = conn
        self.is_postgres = is_postgres

    def _adapt_sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.is_postgres else sql

    def execute(self, sql: str, params: tuple = ()) -> Any:
        cur = self.conn.cursor()
        cur.execute(self._adapt_sql(sql), params)
        return cur

    def fetchall_dicts(self, sql: str, params: tuple = ()) -> list[dict]:
        cur = self.execute(sql, params)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        cur.close()
        return [dict(zip(cols, row)) for row in rows]

    def fetchone_dict(self, sql: str, params: tuple = ()) -> dict | None:
        cur = self.execute(sql, params)
        cols = [d[0] for d in cur.description]
        row = cur.fetchone()
        cur.close()
        return dict(zip(cols, row)) if row else None

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


def _connect_postgres(db_url: str) -> Any:
    parsed = urlparse(db_url)
    query = parse_qs(parsed.query)
    ssl_mode = query.get("sslmode", ["require"])[0]
    ssl_ctx = None
    if ssl_mode != "disable":
        ssl_ctx = ssl.create_default_context()

    return pg8000.dbapi.connect(
        user=unquote(parsed.username or ""),
        password=unquote(parsed.password or ""),
        host=parsed.hostname or "localhost",
        port=parsed.port or 5432,
        database=(parsed.path or "/").lstrip("/"),
        ssl_context=ssl_ctx,
    )


def get_connection() -> DBClient:
    """Create a database connection for the current environment."""
    if USE_POSTGRES:
        conn = _connect_postgres(RAW_DB_URL)
        return DBClient(conn, is_postgres=True)

    db_path = Path("/tmp/cafe_temp.db") if os.environ.get("VERCEL") else (BASE_DIR / "cafe_local.db")
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    return DBClient(conn, is_postgres=False)


def init_db() -> None:
    """Create the transactions table if it does not already exist."""
    db = get_connection()
    try:
        if db.is_postgres:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS transactions (
                    id SERIAL PRIMARY KEY,
                    tx_date DATE NOT NULL,
                    tx_type VARCHAR(20) NOT NULL,
                    category VARCHAR(50) NOT NULL,
                    payment_method VARCHAR(50) NOT NULL DEFAULT '現金',
                    amount INTEGER NOT NULL,
                    note VARCHAR(255) DEFAULT '',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
        else:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tx_date TEXT NOT NULL,
                    tx_type TEXT NOT NULL,
                    category TEXT NOT NULL,
                    payment_method TEXT NOT NULL DEFAULT '現金',
                    amount INTEGER NOT NULL,
                    note TEXT DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
        db.execute("CREATE INDEX IF NOT EXISTS idx_tx_date ON transactions (tx_date);")
        db.commit()
    finally:
        db.close()


def get_db():
    """FastAPI dependency yielding a DBClient and closing it after the request."""
    db = get_connection()
    try:
        yield db
    finally:
        db.close()
