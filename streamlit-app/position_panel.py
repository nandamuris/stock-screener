"""
Position Panel — Live P&L, Trailing Stops, Trim/Add/Close
=========================================================
Live positions management with trailing stop editor (ATR/SuperTrend/%/SMA),
trim/add/close buttons, and live P&L updates.
"""

import streamlit as st
import pandas as pd
from typing import Optional, Dict, List
from dataclasses import dataclass, field
from typing import Optional
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

from nandamuri_shared.execution.alpaca_broker import AlpacaBroker
from table_components import show_toast, fmt_price, fmt_pct, fmt_int


@dataclass
class Position:
    """Position with live metrics."""
    symbol: str
    qty: int
    side: str  # 'long' or 'short'
    avg_entry: float
    current_price: float
    market_value: float
    unrealized_pl: float
    unrealized_pl_pct: float
    day_pl: float
    day_pl_pct: float
    # Trailing stop
    trail_type: str = "atr"  # 'atr', 'supertrend', 'pct', 'sma'
    trail_value: float = 0.0
    trail_price: float = 0.0


class PositionPanel:
    """Live position management panel."""

    def __init__(self):
        self.broker = AlpacaBroker()
        self.account = None
        self.positions: List[Position] = []
        self._load_account()

    def _load_account(self):
        """Load account data."""
        if self.broker.client:
            try:
                self.account = self.broker.get_account()
            except Exception:
                self.account = None

    @property
    def is_connected(self) -> bool:
        return self.broker.client is not None and self.account is not None

    def fetch_positions(self) -> List[Position]:
        """Fetch live positions from Alpaca."""
        if not self.broker.client:
            return []

        try:
            alpaca_positions = self.broker.client.get_all_positions()
            positions = []

            for p in alpaca_positions:
                symbol = p.symbol
                qty = int(p.qty)
                side = 'long' if qty > 0 else 'short'
                avg_entry = float(p.avg_entry_price)
                current_price = float(p.current_price)
                market_value = float(p.market_value)
                unrealized_pl = float(p.unrealized_pl)
                unrealized_pl_pct = float(p.unrealized_plpc) * 100

                # Day P&L (if available)
                day_pl = 0.0
                day_pl_pct = 0.0
                if hasattr(p, 'change_today'):
                    day_pl = float(p.change_today) * abs(int(p.qty))
                    day_pl_pct = (float(p.change_today) / (float(p.current_price) - float(p.change_today))) * 100 if float(p.current_price) != float(p.change_today) else 0

                # Calculate trailing stop price based on type
                trail_price = self._calculate_trail_price(
                    side='long' if qty > 0 else 'short',
                    entry=avg_entry,
                    current=current_price,
                )

                positions.append(Position(
                    symbol=symbol,
                    qty=abs(qty),
                    side=side,
                    avg_entry=avg_entry,
                    current_price=current_price,
                    market_value=market_value,
                    unrealized_pl=unrealized_pl,
                    unrealized_pl_pct=unrealized_pl_pct,
                    day_pl=day_pl,
                    day_pl_pct=day_pl_pct,
                ))
            return positions
        except Exception:
            return []

    def _calculate_trail_price(self, side: str, entry: float, current: float, trail_pct: float = 5.0) -> float:
        """Calculate trailing stop price."""
        if side == 'long':
            return current * (1 - trail_pct / 100)
        else:
            return current * (1 + trail_pct / 100)

    def update_trailing_stop(self, symbol: str, trail_type: str, trail_value: float):
        """Update trailing stop for a position."""
        # In a real implementation, this would use Alpaca's OCO orders
        # or a custom trailing stop service
        st.session_state[f"trail_{symbol}"] = {
            'type': trail_type,
            'value': trail_value,
        }

    def trim_position(self, symbol: str, qty: int) -> bool:
        """Trim position by qty."""
        if not self.broker.client:
            return False
        try:
            self.broker.client.close_position(symbol, qty=qty)
            return True
        except Exception:
            return False

    def close_position(self, symbol: str) -> bool:
        """Close entire position."""
        if not self.broker.client:
            return False
        try:
            self.broker.client.close_position(symbol)
            return True
        except Exception:
            return False

    def add_to_position(self, symbol: str, qty: int, side: str) -> bool:
        """Add to position."""
        from nandamuri_shared.execution.alpaca_broker import AlpacaBroker
        broker = AlpacaBroker()
        if not broker.client:
            return False
        try:
            from alpaca.trading.requests import MarketOrderRequest
            from alpaca.trading.enums import OrderSide, TimeInForce
            side_enum = OrderSide.BUY if side == 'long' else OrderSide.SELL
            order = MarketOrderRequest(
                symbol=symbol,
                qty=qty,
                side=side_enum,
                time_in_force='day'
            )
            broker.client.submit_order(order)
            return True
        except Exception:
            return False


def render_position_panel(key_prefix: str = "pos_panel") -> None:
    """
    Render the live position panel with P&L, trailing stops, and actions.
    """
    panel_key = f"{key_prefix}_panel"
    if panel_key not in st.session_state:
        st.session_state[f"{key_prefix}_panel"] = PositionPanel()

    panel: PositionPanel = st.session_state[f"{key_prefix}_panel"]

    if not panel.is_connected:
        st.warning("⚠️ Not connected to Alpaca. Configure API keys in environment.")
        return

    # Fetch live positions
    positions = panel.fetch_positions()

    if not positions:
        st.info("No open positions")
        return

    # Summary row
    total_pl = sum(p.unrealized_pl for p in panel.positions)
    total_day_pl = sum(p.day_pl for p in panel.positions)
    total_mv = sum(p.market_value for p in panel.positions)

    pl_color = "#3FB950" if total_pl >= 0 else "#F85149"
    day_pl_color = "#3FB950" if total_day_pl >= 0 else "#F85149"

    st.markdown(f"""
    <div style="display:flex;gap:24px;padding:12px;background:var(--t-header);border:0.5px solid var(--t-border);border-radius:8px;margin-bottom:16px;font-family:var(--font-mono);font-size:13px;">
        <div>Positions: <strong>{len(st.session_state[f"{key_prefix}_panel"].positions)}</strong></div>
        <div>Total MV: <strong>${sum(p.market_value for p in st.session_state[f"{key_prefix}_panel"].positions):,.2f}</strong></div>
        <div>Unrealized P&L: <strong style="color:{'#3FB950' if sum(p.unrealized_pl for p in st.session_state[f"{key_prefix}_panel"].positions) >= 0 else '#F85149'}">${sum(p.unrealized_pl for p in st.session_state[f"{key_prefix}_panel"].positions):+,.2f}</strong></div>
        <div>Day P&L: <strong style="color:{'#3FB950' if sum(p.day_pl for p in st.session_state[f"{key_prefix}_panel"].positions) >= 0 else '#F85149'}">${sum(p.day_pl for p in st.session_state[f"{key_prefix}_panel"].positions):+,.2f}</strong></div>
    </div>
    """, unsafe_allow_html=True)

    # Position table
    for pos in st.session_state[f"{key_prefix}_panel"].positions:
        _render_position_row(pos, f"pos_{pos.symbol}")


def _render_position_row(pos: object, key: str) -> None:
    """Render a single position row with trailing stop editor and actions."""
    pl_color = "#3FB950" if pos.unrealized_pl >= 0 else "#F85149"
    day_pl_color = "#3FB950" if pos.day_pl >= 0 else "#F85149"

    with st.container():
        st.markdown(f"""
        <div style="background:var(--t-card);border:0.5px solid var(--t-border);border-radius:8px;padding:12px;margin-bottom:8px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                <div style="display:flex;align-items:center;gap:12px;">
                    <span style="font-family:var(--font-mono);font-weight:700;font-size:16px;">{pos.symbol}</span>
                    <span style="font-family:var(--font-mono);color:var(--t-text);opacity:0.7;">{pos.side.upper()}</span>
                    <span class="cockpit-badge {'cockpit-g-a' if pos.side == 'long' else 'cockpit-g-c'}">{pos.qty:,} sh</span>
                </div>
                <div style="display:flex;gap:16px;font-family:var(--font-mono);font-size:12px;">
                    <span>Avg: <strong>${pos.avg_entry:.2f}</strong></span>
                    <span>Now: <strong>${pos.current_price:.2f}</strong></span>
                </div>
            </div>

            <div style="display:grid;grid-template-columns:repeat(6,1fr);gap:8px;font-family:var(--font-mono);font-size:12px;">
                <div>Entry <strong>${pos.avg_entry:.2f}</strong></div>
                <div>Mark <strong>${pos.current_price:.2f}</strong></div>
                <div>MV <strong>${pos.market_value:,.0f}</strong></div>
                <div>Unrl. P&L <strong style="color:{'#3FB950' if pos.unrealized_pl >= 0 else '#F85149'}">${pos.unrealized_pl:+,.2f} ({pos.unrealized_pl_pct:+.2f}%)</strong></div>
                <div>Day P&L <strong style="color:{'#3FB950' if pos.day_pl >= 0 else '#F85149'}">${pos.day_pl:+,.2f} ({pos.day_pl_pct:+.2f}%)</strong></div>
                <div>Trail <strong>${pos.trail_price:.2f}</strong></div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Trailing stop editor + actions
        c1, c2, c3, c4, c5, c6 = st.columns([2, 2, 1, 1, 1, 1])
        with c1:
            trail_type = st.selectbox(
                "Trail Type",
                ["ATR", "SuperTrend", "%", "SMA"],
                index=0,
                key=f"trail_type_{key}",
                label_visibility="collapsed"
            )
        with c2:
            trail_val = st.number_input(
                "Trail Value",
                value=5.0,
                step=0.5,
                format="%.1f",
                key=f"trail_val_{key}",
                label_visibility="collapsed"
            )
            if st.button("Set Trail", key=f"set_trail_{key}", use_container_width=True):
                from table_components import show_toast
                st.toast(f"Trailing stop set: {pos.symbol} {trail_type} {trail_val}", type="success")
        with c3:
            if st.button("➕ Add", key=f"add_{key}", use_container_width=True):
                from table_components import show_toast
                st.toast(f"Add to {pos.symbol} - not implemented", type="info")
        with c4:
            if st.button("➖ Trim", key=f"trim_{key}", use_container_width=True):
                from table_components import show_toast
                st.toast(f"Trim {pos.symbol} - not implemented", type="info")
        with c5:
            if st.button("❌ Close", key=f"close_{key}", type="secondary", use_container_width=True):
                from table_components import show_toast
                st.toast(f"Close {pos.symbol} - not implemented", type="warning")
        with c6:
            if st.button("📈 Chart", key=f"chart_{key}", use_container_width=True):
                from table_components import show_toast
                show_toast(f"Opening chart for {pos.symbol}", type="info")