"""
dashboard/dashboard.py — Streamlit trading dashboard.

Run with:
    streamlit run dashboard/dashboard.py

Displays:
  • Open trades
  • Closed trades
  • PnL summary
  • Trade count metrics
  • Recent fills
"""
import os
import sys

import pandas as pd
import streamlit as st

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.db import get_db


def load_data():
    """Load all data from the database."""
    db = get_db()

    trades = db.fetchall("SELECT * FROM trades ORDER BY id DESC")
    orders = db.fetchall("SELECT * FROM orders ORDER BY id DESC LIMIT 100")
    fills = db.fetchall("SELECT * FROM fills ORDER BY id DESC LIMIT 100")

    return trades, orders, fills


def main():
    st.set_page_config(page_title="Crypto Signal Bot", layout="wide")
    st.title("Crypto Signal Bot — Dashboard")

    # Auto-refresh
    refresh = st.sidebar.checkbox("Auto-refresh (10s)", value=False)
    if refresh:
        st.rerun()

    try:
        trades, orders, fills = load_data()
    except Exception as exc:
        st.error(f"Database connection failed: {exc}")
        return

    trades_df = pd.DataFrame(trades) if trades else pd.DataFrame()
    orders_df = pd.DataFrame(orders) if orders else pd.DataFrame()
    fills_df = pd.DataFrame(fills) if fills else pd.DataFrame()

    # ── Metrics Row ───────────────────────────────────────
    col1, col2, col3, col4 = st.columns(4)

    if not trades_df.empty:
        open_trades = trades_df[trades_df["status"] == "OPEN"]
        closed_trades = trades_df[trades_df["status"] == "CLOSED"]
        total_pnl = closed_trades["pnl"].sum() if not closed_trades.empty else 0

        col1.metric("Open Trades", len(open_trades))
        col2.metric("Closed Trades", len(closed_trades))
        col3.metric("Total PnL", f"${total_pnl:,.2f}")
        col4.metric("Total Trades", len(trades_df))
    else:
        col1.metric("Open Trades", 0)
        col2.metric("Closed Trades", 0)
        col3.metric("Total PnL", "$0.00")
        col4.metric("Total Trades", 0)

    st.divider()

    # ── Open Trades ───────────────────────────────────────
    st.subheader("Open Trades")
    if not trades_df.empty:
        open_df = trades_df[trades_df["status"] == "OPEN"]
        if not open_df.empty:
            st.dataframe(
                open_df[["id", "symbol", "side", "entry_price", "size", "open_time"]],
                use_container_width=True,
            )
        else:
            st.info("No open trades")
    else:
        st.info("No trades yet")

    # ── Closed Trades ─────────────────────────────────────
    st.subheader("Closed Trades")
    if not trades_df.empty:
        closed_df = trades_df[trades_df["status"] == "CLOSED"]
        if not closed_df.empty:
            st.dataframe(
                closed_df[["id", "symbol", "side", "entry_price", "size", "pnl", "close_time"]],
                use_container_width=True,
            )

            # PnL chart
            st.subheader("Cumulative PnL")
            closed_sorted = closed_df.sort_values("close_time")
            closed_sorted["cum_pnl"] = closed_sorted["pnl"].cumsum()
            st.line_chart(closed_sorted.set_index("close_time")["cum_pnl"])
        else:
            st.info("No closed trades")

    # ── Recent Orders ─────────────────────────────────────
    with st.expander("Recent Orders"):
        if not orders_df.empty:
            st.dataframe(orders_df, use_container_width=True)
        else:
            st.info("No orders recorded")

    # ── Recent Fills ──────────────────────────────────────
    with st.expander("Recent Fills"):
        if not fills_df.empty:
            st.dataframe(fills_df, use_container_width=True)
        else:
            st.info("No fills recorded")


if __name__ == "__main__":
    main()
