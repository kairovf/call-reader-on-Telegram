"""
connectors/binance_rest.py — Synchronous Binance Futures REST client.
Wraps python-binance Client with convenience methods.
"""
import time
from typing import Any, Dict, List, Optional

from binance.client import Client
from binance.exceptions import BinanceAPIException

from config.settings import BINANCE_API_KEY, BINANCE_SECRET
from core.logger import logger


class BinanceREST:
    """Thin wrapper around the python-binance futures client."""

    MAX_RETRIES = 3
    RETRY_DELAY = 0.5  # seconds

    def __init__(self) -> None:
        self.client = Client(BINANCE_API_KEY, BINANCE_SECRET)
        logger.info("BinanceREST: client initialized")

    # ── Retry helper ──────────────────────────────────────
    def _retry(self, func, *args, **kwargs) -> Any:
        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                return func(*args, **kwargs)
            except BinanceAPIException as exc:
                logger.warning(
                    f"BinanceREST: API error (attempt {attempt}): "
                    f"code={exc.code} msg={exc.message}"
                )
                if attempt == self.MAX_RETRIES:
                    raise
                time.sleep(self.RETRY_DELAY * attempt)

    # ── Account ───────────────────────────────────────────
    def get_balance(self, asset: str = "USDT") -> float:
        balances = self._retry(self.client.futures_account_balance)
        for b in balances:
            if b["asset"] == asset:
                return float(b["balance"])
        return 0.0

    def get_account_info(self) -> Dict:
        return self._retry(self.client.futures_account)

    # ── Positions ─────────────────────────────────────────
    def get_position(self, symbol: str) -> Optional[Dict]:
        positions = self._retry(
            self.client.futures_position_information, symbol=symbol
        )
        for p in positions:
            if float(p["positionAmt"]) != 0:
                return p
        return None

    def get_all_positions(self) -> List[Dict]:
        positions = self._retry(self.client.futures_position_information)
        return [p for p in positions if float(p["positionAmt"]) != 0]

    # ── Market data ───────────────────────────────────────
    def get_ticker(self, symbol: str) -> Dict:
        return self._retry(self.client.futures_symbol_ticker, symbol=symbol)

    def get_mark_price(self, symbol: str) -> float:
        ticker = self._retry(self.client.futures_mark_price, symbol=symbol)
        return float(ticker["markPrice"])

    def get_orderbook(self, symbol: str, limit: int = 20) -> Dict:
        return self._retry(
            self.client.futures_order_book, symbol=symbol, limit=limit
        )

    # ── Leverage ──────────────────────────────────────────
    def set_leverage(self, symbol: str, leverage: int) -> None:
        self._retry(
            self.client.futures_change_leverage,
            symbol=symbol,
            leverage=leverage,
        )
        logger.info(f"BinanceREST: leverage set {symbol} → {leverage}x")

    # ── Orders ────────────────────────────────────────────
    def place_order(self, **kwargs) -> Dict:
        result = self._retry(self.client.futures_create_order, **kwargs)
        logger.info(
            f"BinanceREST: order placed {kwargs.get('symbol')} "
            f"{kwargs.get('side')} {kwargs.get('type')} → orderId={result.get('orderId')}"
        )
        return result

    def cancel_order(self, symbol: str, order_id: int) -> Dict:
        return self._retry(
            self.client.futures_cancel_order, symbol=symbol, orderId=order_id
        )

    def cancel_all_orders(self, symbol: str) -> None:
        self._retry(self.client.futures_cancel_all_open_orders, symbol=symbol)
        logger.info(f"BinanceREST: all orders cancelled for {symbol}")

    def get_open_orders(self, symbol: str = None) -> List[Dict]:
        kwargs = {}
        if symbol:
            kwargs["symbol"] = symbol
        return self._retry(self.client.futures_get_open_orders, **kwargs)

    # ── Listen key (for user data stream) ─────────────────
    def get_listen_key(self) -> str:
        result = self._retry(self.client.futures_stream_get_listen_key)
        return result

    def keepalive_listen_key(self) -> None:
        self._retry(self.client.futures_stream_keepalive)
