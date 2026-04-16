"""
config/settings.py — Centralized configuration.
All values sourced from environment variables with sane defaults.
"""
import os


# ── Telegram ──────────────────────────────────────────────
TELEGRAM_TOKEN: str = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID: int = int(os.getenv("TELEGRAM_CHAT_ID", "0"))

# ── Binance ───────────────────────────────────────────────
BINANCE_API_KEY: str = os.getenv("BINANCE_API_KEY", "")
BINANCE_SECRET: str = os.getenv("BINANCE_SECRET", "")
BINANCE_WS_BASE: str = "wss://fstream.binance.com"
BINANCE_REST_BASE: str = "https://fapi.binance.com"

# ── Database ──────────────────────────────────────────────
DB_HOST: str = os.getenv("DB_HOST", "localhost")
DB_NAME: str = os.getenv("DB_NAME", "trading")
DB_USER: str = os.getenv("DB_USER", "postgres")
DB_PASSWORD: str = os.getenv("DB_PASSWORD", "postgres")
DB_PORT: int = int(os.getenv("DB_PORT", "5432"))

# ── Risk ──────────────────────────────────────────────────
RISK_PER_TRADE: float = float(os.getenv("RISK_PER_TRADE", "0.01"))
MAX_TRADES: int = int(os.getenv("MAX_TRADES", "3"))
LEVERAGE: int = int(os.getenv("LEVERAGE", "10"))

# ── Execution ─────────────────────────────────────────────
ENTRY_SPLITS: int = 5
MAX_SLIPPAGE: float = 0.002
MAX_SIGNAL_AGE: int = 120  # seconds

# ── Trailing / BreakEven ──────────────────────────────────
TRAILING_DISTANCE: float = float(os.getenv("TRAILING_DISTANCE", "0.003"))
BREAKEVEN_TRIGGER_PCT: float = 0.005  # 0.5% profit triggers BE

# ── Monitoring ────────────────────────────────────────────
MIN_VOLUME_24H: int = 50_000_000
RECONNECT_DELAY: int = 5
HEALTH_CHECK_INTERVAL: int = 30  # seconds
WS_PING_INTERVAL: int = 20
WS_PING_TIMEOUT: int = 10
