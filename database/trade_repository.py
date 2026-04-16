"""
database/trade_repository.py — Data access layer for trades, orders, and fills.
"""
from datetime import datetime, timezone
from typing import Dict, List, Optional

from database.db import get_db
from core.logger import logger


class TradeRepository:
    """Repository pattern over the trades/orders/fills tables."""

    def __init__(self) -> None:
        self.db = get_db()

    # ── Trades ────────────────────────────────────────────
    def insert_trade(
        self,
        symbol: str,
        side: str,
        entry_price: float,
        size: float,
        signal_time: Optional[datetime] = None,
    ) -> int:
        """Insert a new trade and return its id."""
        now = datetime.now(timezone.utc)
        row = self.db.fetchone(
            """
            INSERT INTO trades (symbol, side, entry_price, size, status, signal_time, open_time)
            VALUES (%s, %s, %s, %s, 'OPEN', %s, %s)
            RETURNING id
            """,
            (symbol, side, entry_price, size, signal_time or now, now),
        )
        trade_id = row["id"]
        logger.info(f"TradeRepo: inserted trade #{trade_id} {symbol} {side} size={size}")
        return trade_id

    def update_trade_status(self, trade_id: int, status: str) -> None:
        self.db.execute(
            "UPDATE trades SET status = %s WHERE id = %s", (status, trade_id)
        )

    def close_trade(self, trade_id: int, pnl: float) -> None:
        now = datetime.now(timezone.utc)
        self.db.execute(
            """
            UPDATE trades SET status = 'CLOSED', pnl = %s, close_time = %s
            WHERE id = %s
            """,
            (pnl, now, trade_id),
        )
        logger.info(f"TradeRepo: closed trade #{trade_id} pnl={pnl:.4f}")

    def close_trade_by_symbol(self, symbol: str, pnl: float) -> None:
        now = datetime.now(timezone.utc)
        self.db.execute(
            """
            UPDATE trades SET status = 'CLOSED', pnl = %s, close_time = %s
            WHERE symbol = %s AND status = 'OPEN'
            """,
            (pnl, now, symbol),
        )
        logger.info(f"TradeRepo: closed trade {symbol} pnl={pnl:.4f}")

    def get_open_trades(self) -> List[Dict]:
        return self.db.fetchall("SELECT * FROM trades WHERE status = 'OPEN' ORDER BY open_time")

    def get_closed_trades(self) -> List[Dict]:
        return self.db.fetchall(
            "SELECT * FROM trades WHERE status = 'CLOSED' ORDER BY close_time DESC"
        )

    def get_all_trades(self) -> List[Dict]:
        return self.db.fetchall("SELECT * FROM trades ORDER BY id DESC")

    def get_trade_by_symbol(self, symbol: str) -> Optional[Dict]:
        return self.db.fetchone(
            "SELECT * FROM trades WHERE symbol = %s AND status = 'OPEN' LIMIT 1",
            (symbol,),
        )

    def symbol_has_open_trade(self, symbol: str) -> bool:
        row = self.db.fetchone(
            "SELECT COUNT(*) as cnt FROM trades WHERE symbol = %s AND status = 'OPEN'",
            (symbol,),
        )
        return row["cnt"] > 0

    def count_open_trades(self) -> int:
        row = self.db.fetchone("SELECT COUNT(*) as cnt FROM trades WHERE status = 'OPEN'")
        return row["cnt"]

    def total_pnl(self) -> float:
        row = self.db.fetchone("SELECT COALESCE(SUM(pnl), 0) as total FROM trades WHERE status = 'CLOSED'")
        return row["total"]

    # ── Orders ────────────────────────────────────────────
    def insert_order(
        self,
        trade_id: int,
        symbol: str,
        order_id: str,
        client_order_id: str,
        side: str,
        order_type: str,
        price: float,
        quantity: float,
    ) -> None:
        self.db.execute(
            """
            INSERT INTO orders (trade_id, symbol, order_id, client_order_id, side, order_type, price, quantity)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (trade_id, symbol, order_id, client_order_id, side, order_type, price, quantity),
        )

    def update_order_status(self, order_id: str, status: str, filled_qty: float) -> None:
        now = datetime.now(timezone.utc)
        self.db.execute(
            "UPDATE orders SET status = %s, filled_qty = %s, updated_at = %s WHERE order_id = %s",
            (status, filled_qty, now, order_id),
        )

    # ── Fills ─────────────────────────────────────────────
    def insert_fill(
        self,
        order_id: str,
        trade_id: Optional[int],
        symbol: str,
        side: str,
        price: float,
        quantity: float,
        commission: float = 0,
        realized_pnl: float = 0,
    ) -> None:
        self.db.execute(
            """
            INSERT INTO fills (order_id, trade_id, symbol, side, price, quantity, commission, realized_pnl)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (order_id, trade_id, symbol, side, price, quantity, commission, realized_pnl),
        )

    # ── Signals ───────────────────────────────────────────
    def insert_signal(self, raw_text: str, symbol: str, entry_low: float,
                      entry_high: float, stop_loss: float, targets: str) -> int:
        row = self.db.fetchone(
            """
            INSERT INTO signals (raw_text, symbol, entry_low, entry_high, stop_loss, targets)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (raw_text, symbol, entry_low, entry_high, stop_loss, targets),
        )
        return row["id"]

    def mark_signal_executed(self, signal_id: int) -> None:
        self.db.execute("UPDATE signals SET executed = TRUE WHERE id = %s", (signal_id,))
