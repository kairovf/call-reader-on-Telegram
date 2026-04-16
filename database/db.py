"""
database/db.py — PostgreSQL connection manager with connection pooling.
"""
import time
from typing import Optional

import psycopg2
import psycopg2.pool
from psycopg2.extras import RealDictCursor

from config.settings import DB_HOST, DB_NAME, DB_USER, DB_PASSWORD, DB_PORT
from core.logger import logger


class Database:
    """
    Manages a PostgreSQL connection pool.
    Retries on initial connection to handle Docker startup ordering.
    """

    MAX_RETRIES = 15
    RETRY_DELAY = 2  # seconds

    def __init__(self, min_conn: int = 2, max_conn: int = 10) -> None:
        self._pool: Optional[psycopg2.pool.ThreadedConnectionPool] = None
        self._connect_with_retry(min_conn, max_conn)

    def _connect_with_retry(self, min_conn: int, max_conn: int) -> None:
        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                self._pool = psycopg2.pool.ThreadedConnectionPool(
                    min_conn,
                    max_conn,
                    host=DB_HOST,
                    port=DB_PORT,
                    database=DB_NAME,
                    user=DB_USER,
                    password=DB_PASSWORD,
                )
                logger.info(
                    f"Database: connected to {DB_HOST}:{DB_PORT}/{DB_NAME} "
                    f"(pool {min_conn}-{max_conn})"
                )
                return
            except psycopg2.OperationalError as exc:
                logger.warning(
                    f"Database: connection attempt {attempt}/{self.MAX_RETRIES} failed → {exc}"
                )
                if attempt == self.MAX_RETRIES:
                    raise
                time.sleep(self.RETRY_DELAY)

    # ── Connection management ─────────────────────────────
    def get_conn(self):
        """Get a connection from the pool."""
        conn = self._pool.getconn()
        conn.autocommit = True
        return conn

    def put_conn(self, conn) -> None:
        """Return a connection to the pool."""
        self._pool.putconn(conn)

    def cursor(self, dict_cursor: bool = False):
        """Shortcut: get a connection and return a cursor."""
        conn = self.get_conn()
        if dict_cursor:
            return conn.cursor(cursor_factory=RealDictCursor), conn
        return conn.cursor(), conn

    def execute(self, query: str, params: tuple = None):
        """Execute a query and return the cursor."""
        conn = self.get_conn()
        try:
            cur = conn.cursor()
            cur.execute(query, params)
            return cur
        finally:
            self.put_conn(conn)

    def fetchall(self, query: str, params: tuple = None) -> list:
        conn = self.get_conn()
        try:
            cur = conn.cursor(cursor_factory=RealDictCursor)
            cur.execute(query, params)
            return cur.fetchall()
        finally:
            self.put_conn(conn)

    def fetchone(self, query: str, params: tuple = None):
        conn = self.get_conn()
        try:
            cur = conn.cursor(cursor_factory=RealDictCursor)
            cur.execute(query, params)
            return cur.fetchone()
        finally:
            self.put_conn(conn)

    def close(self) -> None:
        if self._pool:
            self._pool.closeall()
            logger.info("Database: all connections closed")


# ── Singleton ─────────────────────────────────────────────
_db_instance: Optional[Database] = None


def get_db() -> Database:
    global _db_instance
    if _db_instance is None:
        _db_instance = Database()
    return _db_instance
