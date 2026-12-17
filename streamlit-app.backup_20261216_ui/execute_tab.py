"""
Execute Tab - One-Click Broker Execution
=========================================
Dedicated page for one-click order execution via Alpaca.
Shows trusted signals with one-click order placement.
"""
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

# Import trusted signals at module level (no alpaca dependency)
try:
    from trusted_signals import render_trusted_signals_tab as _render_trusted
    TRUSTED_AVAILABLE = True
except Exception as e:
    TRUSTED_AVAILABLE = False
    TRUSTED_ERROR = str(e)

# Alpaca import will be done lazily inside the function to avoid module-level issues
ALPACA_AVAILABLE = False
ALPACA_ERROR = ""


def _theme() -> Dict:
    t = st.session_state.get("T") or {}
    defaults = {
        "bg": "#1c2128", "card": "#22272e", "header": "#2d333b",
        "border": "#444c56", "text": "#adbac7", "bright": "#cdd9e1",
        "green": "#3fb950", "red": "#f85149", "blue": "#539bf5",
        "yellow": "#dbab09", "purple": "#a371f7", "cyan": "#39c5cf",
        "plotly": "plotly_dark", "grid": "#444c56",
    }
    defaults.update({k: v for k, v in t.items() if k in defaults})
    return defaults


def render_execute_tab(main_df: pd.DataFrame = None, T: Optional[Dict] = None):
    """Render the Execute tab - One-click broker execution panel."""
    T = T or _theme()
    st.markdown('<div class="section-title">🚀 Execute — One-Click Broker Orders</div>', unsafe_allow_html=True)
    st.caption("Select a trusted signal and execute instantly via Alpaca. Requires ALPACA_API_KEY and ALPACA_SECRET_KEY in environment.")

    if not main_df is not None and not main_df.empty:
        st.error("No screener data available.")
        return

    # Reuse the trusted signals logic to get trusted signals
    # We'll replicate the key parts here for the execution panel

        # First, show account status if Alpaca is configured
    # Import Alpaca lazily to avoid module-level issues
    try:
        from nandamuri_shared.execution.alpaca_broker import AlpacaBroker
        ALPACA_AVAILABLE = True
    except Exception as e:
        ALPACA_AVAILABLE = False
        ALPACA_ERROR = str(e)

    if ALPACA_AVAILABLE:
        try:
            broker = AlpacaBroker()
            if broker.client:
                account = broker.get_account()
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Account Value", f"${float(account.portfolio_value):,.2f}")
                c2.metric("Buying Power", f"${float(account.buying_power):,.2f}")
                c3.metric("Cash", f"${float(account.cash):,.2f}")
                c4.metric("Status", "✅ Connected" if account.status.value == "ACTIVE" else f"⚠️ {account.status.value}")
            else:
                st.warning("⚠️ Alpaca not configured. Add ALPACA_API_KEY and ALPACA_SECRET_KEY to environment.")
        except Exception as e:
            st.error(f"Alpaca connection error: {e}")
    else:
        st.warning("⚠️ Alpaca SDK not available. Install alpaca-py: pip install alpaca-py")

    st.markdown("---")

    # Get trusted signals from the main dataframe
    if main_df is None or main_df.empty:
        st.error("No screener data available.")
        return

    # Replicate the trusted signals logic to get trusted BUY signals
    # We need to replicate the key logic from trusted_signals.py

    # For now, show a simple execution panel based on BUY signals in the main df
    signal_col = None
    for col in ['signal', 'Signal', 'SIGNAL', 'buy_sell_signal', 'action']:
        if col in main_df.columns:
            signal_col = col
            break

    if signal_col is None:
        st.warning("No signal column found in data.")
        return

    # Filter BUY signals
    buy_signals = main_df[main_df[signal_col] == '🟢 BUY'].copy()
    if buy_signals.empty:
        st.info("No BUY signals in current scan.")
        return

    # Show available BUY signals for execution
    st.markdown("### 🎯 Available BUY Signals for Execution")

    # Select which signal to execute
    exec_cols = st.columns([2, 1, 1, 1, 1, 1])
    with exec_cols[0]:
        exec_ticker = st.selectbox("Select Ticker", buy_signals['ticker'].tolist(), key="exec_ticker")
    with exec_cols[1]:
        row = buy_signals[buy_signals['ticker'] == exec_ticker].iloc[0]
        exec_shares = int(row.get('Shares', row.get('shares', 0)))
        st.write(f"**Shares:** {exec_shares:,}")
    with exec_cols[2]:
        entry = row.get('Entry', row.get('entry_price', row.get('entry', 0)))
        st.write(f"**Entry:** ${entry:.2f}")
    with exec_cols[3]:
        stop = row.get('Stop', row.get('stop_loss', row.get('stop', 0)))
        st.write(f"**Stop:** ${stop:.2f}")
    with exec_cols[4]:
        risk = row.get('Risk $', row.get('risk_dollars', row.get('risk', 0)))
        st.write(f"**Risk:** ${risk:,.0f}")
    with exec_cols[5]:
        setup = row.get('Setup', row.get('top_reason', row.get('name', 'Unknown')))
        st.write(f"**Setup:** {setup}")

    # Get the selected row data
    row_data = buy_signals[buy_signals['ticker'] == exec_ticker].iloc[0]
    exec_side = "BUY" if row_data.get('Signal', row_data.get('signal', '')) == '🟢 BUY' else "SELL"
    exec_shares = int(row_data.get('Shares', row_data.get('shares', 0)))
    exec_ticker = row_data['ticker']

    st.markdown("---")

    # Execution button
    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        st.write(f"**Ready to execute:** {exec_side} {exec_shares:,} shares of **{exec_ticker}**")
    with col2:
        if ALPACA_AVAILABLE:
            if st.button("🚀 Execute via Alpaca", type="primary", use_container_width=True, key="exec_btn"):
                try:
                    from nandamuri_shared.execution.alpaca_broker import AlpacaBroker
                    broker = AlpacaBroker()
                    if not broker.client:
                        st.error("Alpaca broker not configured. Add ALPACA_API_KEY and ALPACA_SECRET_KEY to your environment.")
                    else:
                        res = broker.place_order(exec_ticker, exec_shares, exec_side)
                        if res:
                            st.success(f"✅ Successfully placed {exec_side} order for {exec_shares} shares of {exec_ticker}!")
                            st.balloons()
                        else:
                            st.error("Order submission failed. Check logs.")
                except Exception as e:
                    st.error(f"Execution error: {e}")
        else:
            st.button("🚀 Execute via Alpaca", disabled=True, use_container_width=True, help="Alpaca SDK not installed")

    # Show recent orders if available
    if ALPACA_AVAILABLE:
        try:
            broker = AlpacaBroker()
            if broker.client:
                st.markdown("---")
                st.markdown("### 📋 Recent Orders")
                try:
                    orders = broker.client.get_orders(status='all', limit=10)
                except Exception as oe:
                    st.error(f"Alpaca connection error: {oe} | broker: {broker.fingerprint}")
                    orders = []
                if orders:
                    order_data = []
                    for o in orders:
                        order_data.append({
                            'Symbol': o.symbol,
                            'Side': o.side.value,
                            'Qty': o.qty,
                            'Type': o.order_type.value,
                            'Status': o.status.value,
                            'Filled': f"${float(o.filled_avg_price):.2f}" if o.filled_avg_price else "—",
                            'Submitted': o.submitted_at.strftime('%H:%M:%S') if o.submitted_at else "—"
                        })
                    st.dataframe(pd.DataFrame(order_data), use_container_width=True, hide_index=True)
                else:
                    st.info("No recent orders")
        except Exception as e:
            st.caption(f"Could not load orders: {e}")


# Router export
def render_execute_tab_router(page: str, main_df: pd.DataFrame = None, T: Dict = None):
    from execute_tab import render_execute_tab
    render_execute_tab(main_df, T)