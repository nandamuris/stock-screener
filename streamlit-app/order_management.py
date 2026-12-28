"""
Order Management & Execution — Order ticket, blotter, position monitor.
=============================================================================
Additive module: provides order entry and tracking components.
Does not modify existing code.

Usage:
    from order_management import render_order_ticket, render_blotter, render_position_monitor
    render_order_ticket()
    render_blotter()
    render_position_monitor(positions_df)
"""

from __future__ import annotations

import streamlit as st
import pandas as pd
from datetime import datetime
from typing import List, Dict, Any, Optional
import json
from pathlib import Path

_ORDERS_FILE = Path("data/orders.json")
_POSITIONS_FILE = Path("data/positions.json")


def _load_json(path: Path) -> list:
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            return []
    return []


def _save_json(path: Path, data: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str))


def place_order(ticker: str, side: str, qty: int, order_type: str,
                price: Optional[float] = None, stop_price: Optional[float] = None,
                bracket: bool = False, tp_price: Optional[float] = None,
                sl_price: Optional[float] = None) -> Dict[str, Any]:
    """Place a new order (simulated)."""
    order = {
        "id": f"ORD_{datetime.now().timestamp()}",
        "ticker": ticker.upper(),
        "side": side.upper(),
        "qty": qty,
        "type": order_type,
        "price": price,
        "stop_price": stop_price,
        "bracket": bracket,
        "tp_price": tp_price,
        "sl_price": sl_price,
        "status": "PENDING",
        "filled_qty": 0,
        "avg_fill_price": None,
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
    }
    orders = _load_json(_ORDERS_FILE)
    orders.append(order)
    _save_json(_ORDERS_FILE, orders)
    return order


def get_orders(status: Optional[str] = None) -> List[Dict[str, Any]]:
    """Get orders, optionally filtered by status."""
    orders = _load_json(_ORDERS_FILE)
    if status:
        orders = [o for o in orders if o.get("status") == status]
    return orders


def cancel_order(order_id: str) -> bool:
    """Cancel a pending order."""
    orders = _load_json(_ORDERS_FILE)
    for o in orders:
        if o["id"] == order_id and o["status"] == "PENDING":
            o["status"] = "CANCELLED"
            o["updated_at"] = datetime.now().isoformat()
            _save_json(_ORDERS_FILE, orders)
            return True
    return False


def flatten_all(positions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Generate market orders to close all positions."""
    orders = []
    for pos in positions:
        side = "SELL" if pos.get("qty", 0) > 0 else "BUY"
        qty = abs(pos.get("qty", 0))
        if qty > 0:
            order = place_order(pos["ticker"], side, qty, "MARKET")
            orders.append(order)
    return orders


def render_order_ticket() -> None:
    """Render an order entry ticket."""
    st.markdown("### 📝 Order Ticket")
    col1, col2 = st.columns(2)
    with col1:
        ticker = st.text_input("Ticker", placeholder="AAPL", key="order_ticker")
        side = st.selectbox("Side", ["BUY", "SELL"], key="order_side")
        qty = st.number_input("Quantity", min_value=1, value=100, key="order_qty")
    with col2:
        order_type = st.selectbox("Type", ["MARKET", "LIMIT", "STOP", "STOP_LIMIT"],
                                 key="order_type")
        price = st.number_input("Price", value=0.0, key="order_price") if order_type in ("LIMIT", "STOP_LIMIT") else None
        stop_price = st.number_input("Stop Price", value=0.0, key="order_stop") if order_type in ("STOP", "STOP_LIMIT") else None

    bracket = st.checkbox("Bracket Order (TP + SL)", key="order_bracket")
    tp_price, sl_price = None, None
    if bracket:
        col1, col2 = st.columns(2)
        with col1:
            tp_price = st.number_input("Take Profit", value=0.0, key="order_tp")
        with col2:
            sl_price = st.number_input("Stop Loss", value=0.0, key="order_sl")

    if st.button("Submit Order", type="primary", use_container_width=True):
        if ticker:
            order = place_order(ticker, side, int(qty), order_type, price, stop_price,
                               bracket, tp_price, sl_price)
            st.success(f"Order placed: {order['id']}")
            st.rerun()
        else:
            st.error("Enter a ticker")


def render_blotter() -> None:
    """Render the order blotter."""
    st.markdown("### 📋 Order Blotter")
    status_filter = st.selectbox("Filter", ["ALL", "PENDING", "FILLED", "CANCELLED"],
                                key="blotter_filter")
    orders = get_orders(None if status_filter == "ALL" else status_filter)
    if not orders:
        st.info("No orders found.")
        return

    df = pd.DataFrame(orders)
    display_cols = ["id", "ticker", "side", "qty", "type", "status", "price", "created_at"]
    available = [c for c in display_cols if c in df.columns]
    st.dataframe(df[available], use_container_width=True, hide_index=True)


def render_position_monitor(positions: Optional[List[Dict[str, Any]]] = None) -> None:
    """Render a live position monitor with P&L."""
    st.markdown("### 📊 Position Monitor")
    if positions is None:
        positions = _load_json(_POSITIONS_FILE)

    if not positions:
        st.info("No open positions.")
        return

    df = pd.DataFrame(positions)
    if "qty" in df.columns:
        df["side"] = df["qty"].apply(lambda x: "LONG" if x > 0 else "SHORT")
        df["abs_qty"] = df["qty"].abs()

    display_cols = ["ticker", "side", "abs_qty", "entry_price", "current_price",
                    "pnl_dollar", "pnl_pct", "stop_loss", "target"]
    available = [c for c in display_cols if c in df.columns]
    st.dataframe(df[available], use_container_width=True, hide_index=True)

    # One-click flatten
    if st.button("🚨 Flatten All Positions", type="secondary", use_container_width=True):
        orders = flatten_all(positions)
        st.warning(f"Flattening {len(orders)} positions...")
        st.rerun()
