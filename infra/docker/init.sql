-- ============================================================
-- CRYPTO SIGNAL BOT — INSTITUTIONAL DATABASE SCHEMA
-- ============================================================

CREATE TABLE IF NOT EXISTS trades (
    id              SERIAL PRIMARY KEY,
    symbol          TEXT NOT NULL,
    side            TEXT NOT NULL DEFAULT 'BUY',
    entry_price     DOUBLE PRECISION,
    size            DOUBLE PRECISION,
    status          TEXT NOT NULL DEFAULT 'PENDING',
    signal_time     TIMESTAMP,
    open_time       TIMESTAMP,
    close_time      TIMESTAMP,
    pnl             DOUBLE PRECISION DEFAULT 0,
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_trades_symbol ON trades(symbol);
CREATE INDEX IF NOT EXISTS idx_trades_status ON trades(status);

CREATE TABLE IF NOT EXISTS signals (
    id              SERIAL PRIMARY KEY,
    raw_text        TEXT NOT NULL,
    symbol          TEXT,
    entry_low       DOUBLE PRECISION,
    entry_high      DOUBLE PRECISION,
    stop_loss       DOUBLE PRECISION,
    targets         TEXT,
    parsed_at       TIMESTAMP DEFAULT NOW(),
    executed        BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS orders (
    id              SERIAL PRIMARY KEY,
    trade_id        INTEGER REFERENCES trades(id),
    symbol          TEXT NOT NULL,
    order_id        TEXT,
    client_order_id TEXT,
    side            TEXT NOT NULL,
    order_type      TEXT NOT NULL,
    price           DOUBLE PRECISION,
    quantity        DOUBLE PRECISION,
    filled_qty      DOUBLE PRECISION DEFAULT 0,
    status          TEXT DEFAULT 'NEW',
    created_at      TIMESTAMP DEFAULT NOW(),
    updated_at      TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_orders_trade_id ON orders(trade_id);
CREATE INDEX IF NOT EXISTS idx_orders_symbol ON orders(symbol);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);

CREATE TABLE IF NOT EXISTS fills (
    id              SERIAL PRIMARY KEY,
    order_id        TEXT,
    trade_id        INTEGER REFERENCES trades(id),
    symbol          TEXT NOT NULL,
    side            TEXT NOT NULL,
    price           DOUBLE PRECISION,
    quantity        DOUBLE PRECISION,
    commission      DOUBLE PRECISION DEFAULT 0,
    realized_pnl    DOUBLE PRECISION DEFAULT 0,
    fill_time       TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_fills_order_id ON fills(order_id);

CREATE TABLE IF NOT EXISTS system_health (
    id              SERIAL PRIMARY KEY,
    component       TEXT NOT NULL,
    status          TEXT NOT NULL,
    last_heartbeat  TIMESTAMP DEFAULT NOW(),
    details         TEXT
);
