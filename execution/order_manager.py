"""
execution/order_manager.py — Handles order placement on Binance Futures.
Splits entries across a price range, places stops and take-profits.
"""
import json
from typing import Dict, List, Optional

import numpy as np

from config.settings import ENTRY_SPLITS, LEVERAGE
from connectors.binance_rest import BinanceREST
from database.trade_repository import TradeRepository
from core.logger import logger


class OrderManager:
    """
    Places a full order set for a signal:
      1. Set leverage
      2. Place split limit entry orders
      3. Place stop-market
      4. Place take-profit limit orders
    Records all orders in the database.
    """

    def __init__(self) -> None:
        self._rest = BinanceREST()
        self._repo = TradeRepository()

    # ── Full execution flow ───────────────────────────────
    def execute_signal(self, signal: Dict, size: float) -> Optional[int]:
        """
        Execute a parsed signal: leverage, entries, stop, TPs.
        Returns the trade_id on success, None on failure.
        """
        symbol = signal["symbol"]
        side = signal["side"]
        close_side = "SELL" if side == "BUY" else "BUY"
        entry_low = signal["entry_low"]
        entry_high = signal["entry_high"]
        stop = signal["stop"]
        targets = signal.get("targets", [])

        try:
            # 1. Leverage
            self._rest.set_leverage(symbol, LEVERAGE)

            # 2. Record trade
            entry_mid = (entry_low + entry_high) / 2.0
            trade_id = self._repo.insert_trade(
                symbol=symbol, side=side, entry_price=entry_mid, size=size
            )

            # 3. Entry orders (split across price range)
            self._place_entries(trade_id, symbol, side, entry_low, entry_high, size)

            # 4. Stop loss
            self._place_stop(trade_id, symbol, close_side, stop)

            # 5. Take profits
            if targets:
                self._place_take_profits(trade_id, symbol, close_side, targets, size)

            logger.info(
                f"OrderManager: signal executed for {symbol} — "
                f"trade #{trade_id}, size={size}"
            )
            return trade_id

        except Exception as exc:
            logger.error(f"OrderManager: execution failed for {symbol} → {exc}")
            return None

    # ── Entry orders ──────────────────────────────────────
    def _place_entries(
        self,
        trade_id: int,
        symbol: str,
        side: str,
        entry_low: float,
        entry_high: float,
        total_qty: float,
    ) -> None:
        prices = np.linspace(entry_low, entry_high, ENTRY_SPLITS)
        portion = round(total_qty / ENTRY_SPLITS, 3)

        for price in prices:
            price = round(float(price), 6)
            try:
                result = self._rest.place_order(
                    symbol=symbol,
                    side=side,
                    type="LIMIT",
                    price=price,
                    quantity=portion,
                    timeInForce="GTC",
                )
                self._repo.insert_order(
                    trade_id=trade_id,
                    symbol=symbol,
                    order_id=str(result["orderId"]),
                    client_order_id=result.get("clientOrderId", ""),
                    side=side,
                    order_type="LIMIT",
                    price=price,
                    quantity=portion,
                )
            except Exception as exc:
                logger.error(f"OrderManager: entry order failed {symbol} @{price} → {exc}")

    # ── Stop loss ─────────────────────────────────────────
    def _place_stop(
        self, trade_id: int, symbol: str, side: str, stop_price: float
    ) -> None:
        try:
            result = self._rest.place_order(
                symbol=symbol,
                side=side,
                type="STOP_MARKET",
                stopPrice=round(stop_price, 6),
                closePosition=True,
            )
            self._repo.insert_order(
                trade_id=trade_id,
                symbol=symbol,
                order_id=str(result["orderId"]),
                client_order_id=result.get("clientOrderId", ""),
                side=side,
                order_type="STOP_MARKET",
                price=stop_price,
                quantity=0,
            )
        except Exception as exc:
            logger.error(f"OrderManager: stop order failed {symbol} → {exc}")

    # ── Take profits ──────────────────────────────────────
    def _place_take_profits(
        self,
        trade_id: int,
        symbol: str,
        side: str,
        targets: List[float],
        total_qty: float,
    ) -> None:
        portion = round(total_qty / len(targets), 3)

        for target in targets:
            target = round(float(target), 6)
            try:
                result = self._rest.place_order(
                    symbol=symbol,
                    side=side,
                    type="LIMIT",
                    price=target,
                    quantity=portion,
                    timeInForce="GTC",
                )
                self._repo.insert_order(
                    trade_id=trade_id,
                    symbol=symbol,
                    order_id=str(result["orderId"]),
                    client_order_id=result.get("clientOrderId", ""),
                    side=side,
                    order_type="TAKE_PROFIT",
                    price=target,
                    quantity=portion,
                )
            except Exception as exc:
                logger.error(f"OrderManager: TP order failed {symbol} @{target} → {exc}")
