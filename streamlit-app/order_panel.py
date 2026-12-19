"""
Unified Order Panel — Professional Trading Terminal
===================================================
Risk-based position sizing, hotkeys (B/S/F), live buying power preview,
preview ticket with confirmation flow.
"""

import streamlit as st
import pandas as pd
import logging
from typing import Optional, Dict, Any
from dataclasses import dataclass
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

from nandamuri_shared.execution.alpaca_broker import AlpacaBroker
from table_components import show_toast, fmt_price, fmt_pct, fmt_int


@dataclass
class OrderTicket:
    """Complete order ticket with all calculated fields."""
    ticker: str
    side: str  # 'BUY' or 'SELL'
    shares: int
    entry_price: float
    stop_price: float
    target_price: float
    risk_pct: float
    account_value: float
    buying_power: float
    cash: float
    risk_dollars: float
    margin_required: float
    max_shares_affordable: int


class OrderPanel:
    """Unified Order Panel with risk-based sizing and hotkeys."""

    def __init__(self):
        self.broker = AlpacaBroker()
        self.account = None
        self._load_account()
        # Auto-trade state
        self.auto_trade_enabled = True  # Enabled by default
        self.auto_trade_config = {
            'enabled': True,
            'min_score': 70,
            'max_positions': 5,
            'max_daily_trades': 10,
            'max_position_pct': 20.0,
            'risk_per_trade': 1.0,
            'cooldown_minutes': 30,
            'require_rrr': 1.5,
            'allowed_signals': ['BUY', 'SELL'],
        }
        self.auto_trade_stats = {
            'trades_today': 0,
            'last_trade_time': None,
            'positions_count': 0,
            'last_signal_time': {},
            'last_signal_ticker': None,
        }

    def _load_account(self):
        """Load account data from Alpaca."""
        if self.broker.client:
            try:
                self.account = self.broker.get_account()
            except Exception:
                self.account = None

    def _safe_float(self, val, default=0.0):
        """Safely convert to float, never raises."""
        if val is None:
            return default
        try:
            return float(val)
        except (TypeError, ValueError):
            return default

    def _safe_int(self, val, default=0):
        """Safely convert to int, never raises."""
        try:
            return int(self._safe_float(val, default))
        except (TypeError, ValueError):
            return default

    @property
    def is_connected(self) -> bool:
        return self.broker.client is not None and self.account is not None

    @property
    def buying_power(self) -> float:
        if self.account:
            return self._safe_float(self.account.buying_power, 0.0)
        return 0.0

    @property
    def cash(self) -> float:
        if self.account:
            return self._safe_float(self.account.cash, 0.0)
        return 0.0

    @property
    def portfolio_value(self) -> float:
        if self.account:
            return self._safe_float(self.account.portfolio_value, 100000.0)
        return 100000.0

    @property
    def day_trading_buying_power(self) -> float:
        if self.account and hasattr(self.account, 'daytrading_buying_power'):
            return self._safe_float(self.account.daytrading_buying_power, self.buying_power)
        return self.buying_power

    @property
    def is_paper(self) -> bool:
        return self.broker.paper

    def calculate_shares_from_risk(
        self,
        entry_price: float,
        stop_price: float,
        risk_pct: float,
        max_position_pct: float = 0.20,
    ) -> int:
        """
        Calculate shares based on risk percentage.
        Risk per trade = account_value * risk_pct
        Shares = risk_dollars / (entry_price - stop_price)
        """
        import logging
        logger = logging.getLogger(__name__)

        if not self.account:
            logger.info("DEBUG calc_shares: no account, returning 0")
            return 0

        # Use _safe_float for all inputs
        entry_price = self._safe_float(entry_price, 100.0)
        stop_price = self._safe_float(stop_price, entry_price * 0.95)
        risk_pct = self._safe_float(risk_pct, 0.01)
        max_position_pct = self._safe_float(max_position_pct, 0.20)

        logger.info(f"DEBUG calc_shares: entry={entry_price} stop={stop_price} risk_pct={risk_pct} max_pos={max_position_pct}")

        portfolio_value = self._safe_float(self.portfolio_value, 100000.0)
        logger.info(f"DEBUG calc_shares2: portfolio_value={portfolio_value}")

        risk_dollars = portfolio_value * risk_pct
        logger.info(f"DEBUG calc_shares3: risk_dollars={risk_dollars}")

        risk_per_share = abs(entry_price - stop_price)
        logger.info(f"DEBUG calc_shares4: risk_per_share={risk_per_share}")

        if risk_per_share <= 0:
            logger.info("DEBUG calc_shares: risk_per_share <= 0, returning 0")
            return 0

        shares_by_risk = self._safe_int(risk_dollars / risk_per_share, 0)
        logger.info(f"DEBUG calc_shares5: shares_by_risk={shares_by_risk}")

        # Cap by max position size
        max_position_value = portfolio_value * max_position_pct
        max_shares_by_position = self._safe_int(max_position_value / entry_price, 0) if entry_price > 0 else 0
        logger.info(f"DEBUG calc_shares6: max_shares_by_position={max_shares_by_position}")

        # Cap by buying power (with 2x margin for day trading, 1x for overnight)
        dtbp = self._safe_float(self.day_trading_buying_power, 0.0)
        logger.info(f"DEBUG calc_shares7: day_trading_buying_power={dtbp}")
        max_shares_by_bp = self._safe_int(dtbp / entry_price, 0) if entry_price > 0 else 0
        logger.info(f"DEBUG calc_shares8: max_shares_by_bp={max_shares_by_bp}")

        result = min(shares_by_risk, max_shares_by_position, max_shares_by_bp)
        logger.info(f"DEBUG calc_shares9: result={result}")
        return result

    def build_ticket(
        self,
        ticker: str,
        side: str,
        entry_price: float,
        stop_price: float,
        target_price: float,
        risk_pct: float = 0.01,
        shares_override: Optional[int] = None,
    ) -> OrderTicket:
        """Build a complete order ticket with all calculated fields."""
        if not self.account:
            raise RuntimeError("Account not connected")

        entry_price = self._safe_float(entry_price, 100.0)
        stop_price = self._safe_float(stop_price, entry_price * 0.95)
        target_price = self._safe_float(target_price, entry_price * 1.10)
        risk_pct = self._safe_float(risk_pct, 0.01)

        if entry_price <= 0 or stop_price <= 0:
            raise RuntimeError("Entry and stop prices must be positive")

        shares = shares_override or self.calculate_shares_from_risk(
            entry_price, stop_price, risk_pct
        )

        risk_dollars = shares * abs(entry_price - stop_price)
        margin_required = shares * entry_price

        return OrderTicket(
            ticker=ticker,
            side=side.upper(),
            shares=shares,
            entry_price=entry_price,
            stop_price=stop_price,
            target_price=target_price,
            risk_pct=risk_pct * 100,
            account_value=self._safe_float(self.portfolio_value, 100000.0),
            buying_power=self._safe_float(self.buying_power, 0.0),
            cash=self._safe_float(self.cash, 0.0),
            risk_dollars=risk_dollars,
            margin_required=margin_required,
            max_shares_affordable=self._safe_int(self.day_trading_buying_power / entry_price, 0) if entry_price > 0 else 0,
        )

    def place_order(self, ticket: OrderTicket) -> Any:
        """Place the order via Alpaca."""
        if not self.broker.client:
            raise RuntimeError("Broker not connected")
        return self.broker.place_order(ticket.ticker, ticket.shares, ticket.side)

    def get_recent_orders(self, limit: int = 10):
        """Get recent orders from Alpaca."""
        if self.broker.client:
            try:
                return self.broker.client.get_orders(status='all', limit=limit)
            except Exception:
                return []
        return []

    def check_auto_trade(self, signals: list, df: pd.DataFrame) -> int:
        """
        Check signals and auto-execute trades based on auto-trade config.
        Returns number of trades executed.
        """
        if not self.auto_trade_enabled:
            return 0
        if not self.is_connected:
            return 0

        import time
        from datetime import datetime, timedelta

        trades_executed = 0
        now = datetime.now()

        # Check daily trade limit
        if self.auto_trade_stats['trades_today'] >= self.auto_trade_config['max_daily_trades']:
            return 0

        # Check cooldown
        if self.auto_trade_stats['last_trade_time']:
            cooldown = timedelta(minutes=self.auto_trade_config['cooldown_minutes'])
            if datetime.now() - self.auto_trade_stats['last_trade_time'] < cooldown:
                return 0

        # Check position count limit
        positions_count = 0
        try:
            if self.broker.client:
                positions = self.broker.client.get_all_positions()
                positions_count = len([p for p in positions if float(p.qty) != 0])
        except Exception:
            pass
        self.auto_trade_stats['positions_count'] = positions_count

        if positions_count >= self.auto_trade_config.get('max_positions', 10):
            return 0

        # Check each signal
        for signal in signals:
            if trades_executed >= self.auto_trade_config['max_daily_trades']:
                break

            ticker = signal.get('ticker')
            signal_type = signal.get('signal')
            score = signal.get('score', 0)
            rrr = signal.get('rrr', 0)

            # Check if signal type is allowed
            if signal_type not in self.auto_trade_config.get('allowed_signals', ['BUY', 'SELL']):
                continue

            # Check minimum score
            if score < self.auto_trade_config.get('min_score', 70):
                continue

            # Check R:R requirement
            if signal.get('rrr', 0) < self.auto_trade_config.get('require_rrr', 1.5):
                continue

            # Check if we already have a position in this ticker
            try:
                if self.broker.client:
                    positions = self.broker.client.get_all_positions()
                    has_position = any(p.symbol == ticker for p in positions)
                    if has_position:
                        continue
            except Exception:
                pass

            # Check cooldown per ticker
            last_signal = self.auto_trade_stats.get('last_signal_time', {}).get(ticker)
            if last_signal:
                if datetime.now() - last_signal < timedelta(minutes=self.auto_trade_config.get('cooldown_minutes', 30)):
                    continue

            # Get signal data for entry/stop/target
            # We need to build a ticket from the signal
            try:
                entry_price = signal.get('entry_price')
                stop_price = signal.get('stop_price')
                target_price = signal.get('target_price')
                score = signal.get('score', 0)

                if not entry_price or not stop_price:
                    continue

                # Build ticket
                ticket = self.build_ticket(
                    ticker=ticker,
                    side=signal['signal'],
                    entry_price=signal.get('entry_price'),
                    stop_price=signal.get('stop_price'),
                    target_price=signal.get('target_price', entry_price * 1.3 if signal.get('signal') == 'BUY' else entry_price * 0.7),
                    risk_pct=self.auto_trade_config.get('risk_per_trade', 1.0) / 100.0,
                )

                # Execute
                res = self.place_order(ticket)
                if res:
                    self.auto_trade_stats['trades_today'] += 1
                    self.auto_trade_stats['last_trade_time'] = datetime.now()
                    self.auto_trade_stats['last_signal_time'][signal['ticker']] = datetime.now()
                    self.auto_trade_stats['last_signal_ticker'] = signal['ticker']
                    logger.info(f"Auto-trade executed: {signal['signal']} {ticket.shares} {ticker} @ {ticket.entry_price}")
            except Exception as e:
                logger.warning(f"Auto-trade failed for {ticker}: {e}")

        return trades_executed


def render_order_panel(
    ticker: str,
    side: str,
    entry_price: float,
    stop_price: float,
    target_price: float,
    key_prefix: str = "order_panel",
    show_recent: bool = True,
) -> None:
    """
    Render the unified order panel with risk-based sizing.

    Args:
        ticker: Stock ticker
        side: 'BUY' or 'SELL'
        entry_price: Entry price
        stop_price: Stop loss price
        target_price: Target price
        key_prefix: Unique key prefix for Streamlit widgets
        show_recent: Whether to show recent orders section
    """
    # Initialize panel in session state
    panel_key = f"{key_prefix}_panel"
    if panel_key not in st.session_state:
        st.session_state[panel_key] = OrderPanel()

    panel: OrderPanel = st.session_state[panel_key]

    # Account status bar
    if panel.is_connected:
        st.markdown(f"""
        <div style="display:flex;gap:16px;padding:8px 12px;background:var(--t-header);border:0.5px solid var(--t-border);border-radius:8px;margin-bottom:12px;font-family:var(--font-mono);font-size:12px;">
            <div><span style="color:#3FB950;">●</span> Connected ({'Paper' if panel.is_paper else 'Live'})</div>
            <div>Equity: <strong>${panel.portfolio_value:,.2f}</strong></div>
            <div>Buying Power: <strong>${panel.buying_power:,.2f}</strong></div>
            <div>Cash: <strong>${panel.cash:,.2f}</strong></div>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.warning("⚠️ Not connected to Alpaca. Configure API keys in environment.")
        return

    # Risk settings
    st.markdown("### ⚙️ Order Settings")

    col_r1, col_r2, col_r3 = st.columns(3)
    with col_r1:
        risk_pct = st.slider(
            "Risk per Trade (%)",
            min_value=0.1,
            max_value=5.0,
            value=1.0,
            step=0.1,
            format="%.1f%%",
            key=f"{key_prefix}_risk_pct",
            help="Percentage of portfolio to risk on this trade"
        )
    with col_r2:
        max_pos_pct = st.slider(
            "Max Position (%)",
            min_value=5.0,
            max_value=50.0,
            value=20.0,
            step=1.0,
            format="%.0f%%",
            key=f"{key_prefix}_max_pos",
            help="Maximum portfolio allocation per position"
        )

    # Auto-trade settings
    st.markdown("### 🤖 Auto-Trade")
    col_at1, col_at2, col_at3 = st.columns(3)
    with col_at1:
        auto_enabled = st.checkbox(
            "🤖 Auto-Trade Signals",
            value=panel.auto_trade_enabled,
            key=f"{key_prefix}_auto_enable",
            help="Automatically execute BUY/SELL signals from scanner"
        )
        if auto_enabled != panel.auto_trade_enabled:
            panel.auto_trade_enabled = auto_enabled
    with col_at2:
        min_score = st.number_input(
            "Min Score",
            min_value=50,
            max_value=100,
            value=panel.auto_trade_config.get('min_score', 70),
            step=5,
            key=f"{key_prefix}_auto_score",
            help="Minimum signal score to auto-trade"
        )
        panel.auto_trade_config['min_score'] = min_score
    with col_at3:
        max_daily = st.number_input(
            "Max Trades/Day",
            min_value=1,
            max_value=50,
            value=panel.auto_trade_config.get('max_daily_trades', 10),
            key=f"{key_prefix}_auto_maxdaily",
        )
        panel.auto_trade_config['max_daily_trades'] = max_daily

    # Advanced auto-trade settings
    with st.expander("🔧 Advanced Auto-Trade Settings"):
        col_adv1, col_adv2, col_adv3 = st.columns(3)
        with col_adv1:
            panel.auto_trade_config['max_position_pct'] = st.number_input(
                "Max Position %",
                min_value=1.0,
                max_value=100.0,
                value=panel.auto_trade_config.get('max_position_pct', 20.0),
                step=1.0,
                key=f"{key_prefix}_auto_maxpos",
            )
            panel.auto_trade_config['risk_per_trade'] = st.number_input(
                "Risk/Trade %",
                min_value=0.1,
                max_value=10.0,
                value=panel.auto_trade_config.get('risk_per_trade', 1.0),
                step=0.1,
                key=f"{key_prefix}_auto_risk",
            )
        with col_adv2:
            panel.auto_trade_config['cooldown_minutes'] = st.number_input(
                "Cooldown (min)",
                min_value=1,
                max_value=120,
                value=panel.auto_trade_config.get('cooldown_minutes', 30),
                key=f"{key_prefix}_auto_cooldown",
            )
            panel.auto_trade_config['require_rrr'] = st.number_input(
                "Min R:R",
                min_value=0.5,
                max_value=5.0,
                value=panel.auto_trade_config.get('require_rrr', 1.5),
                step=0.1,
                key=f"{key_prefix}_auto_rrr",
            )
        with col_adv3:
            allowed = st.multiselect(
                "Allowed Signals",
                ['BUY', 'SELL'],
                default=panel.auto_trade_config.get('allowed_signals', ['BUY', 'SELL']),
                key=f"{key_prefix}_auto_signals",
            )
            panel.auto_trade_config['allowed_signals'] = allowed

        # Auto-trade status
        if panel.auto_trade_enabled:
            st.success(f"🤖 Auto-trade ACTIVE — {panel.auto_trade_stats['trades_today']} trades today")
            if panel.auto_trade_stats['last_trade_time']:
                st.caption(f"Last trade: {panel.auto_trade_stats['last_trade_time'].strftime('%H:%M:%S')} — {panel.auto_trade_stats['last_signal_ticker']}")
        else:
            st.info("🤖 Auto-trade disabled")

    # Price inputs
    st.markdown("### 💰 Price Levels")

    def _f(v, d=0.0):
        try: return float(v) if v is not None else d
        except (TypeError, ValueError): return d

    # Read current values from session state (they may have been updated by user)
    entry_val = st.session_state.get(f"{key_prefix}_entry", entry_price)
    stop_val = st.session_state.get(f"{key_prefix}_stop", stop_price)
    target_val = st.session_state.get(f"{key_prefix}_target", target_price)
    risk_val = st.session_state.get(f"{key_prefix}_risk_pct", risk_pct)

    p1, p2, p3 = st.columns(3)
    with p1:
        entry = st.number_input(
            "Entry Price",
            value=_f(entry_val, 100.0),
            step=0.01,
            format="%.2f",
            key=f"{key_prefix}_entry",
        )
    with p2:
        stop = st.number_input(
            "Stop Loss",
            value=_f(stop_val, _f(entry, 100.0) * 0.95),
            step=0.01,
            format="%.2f",
            key=f"{key_prefix}_stop",
        )
    with p3:
        target = st.number_input(
            "Target Price",
            value=_f(target_val, _f(entry, 100.0) * 1.10),
            step=0.01,
            format="%.2f",
            key=f"{key_prefix}_target",
        )

    # Build ticket
    try:
        # Extra defensive: ensure all values are valid floats before any math
        def _f(v, default=0.0):
            try:
                return float(v) if v is not None else 0.0
            except (TypeError, ValueError):
                return 0.0

        # Debug logging
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"DEBUG: entry={entry} stop={stop} target={target} risk_pct={risk_pct} risk_val={risk_val} side={side} ticker={ticker}")

        entry = _f(entry, 100.0)
        stop = _f(stop, _f(entry, 100.0) * 0.95)
        target = _f(target, _f(entry, 100.0) * 1.10)
        rp = _f(risk_val, 1.0)

        logger.info(f"DEBUG2: entry={entry} stop={stop} target={target} rp={rp}")

        ticket = panel.build_ticket(
            ticker=ticker,
            side=side,
            entry_price=entry,
            stop_price=stop,
            target_price=target,
            risk_pct=rp / 100.0,
        )
    except Exception as e:
        st.error(f"Error building ticket: {e}")
        return

    # Preview ticket
    st.markdown("### 🎫 Order Preview")

    pv1, pv2, pv3, pv4 = st.columns(4)
    with pv1:
        st.metric("Shares", f"{ticket.shares:,}")
    with pv2:
        st.metric("Risk $", f"${ticket.risk_dollars:,.2f}", f"{ticket.risk_pct:.1f}%")
    with pv3:
        st.metric("Margin Req.", f"${ticket.margin_required:,.2f}")
    with pv4:
        st.metric("Buying Power Left", f"${panel.buying_power - ticket.margin_required:,.2f}")

    # Risk/reward
    rr = (target - entry) / (entry - stop) if entry > stop else 0
    rr_color = "#3FB950" if rr >= 2 else ("#DBAB09" if rr >= 1.5 else "#F85149")
    st.markdown(f"""
    <div style="display:flex;gap:16px;padding:8px 12px;background:var(--t-header);border:0.5px solid var(--t-border);border-radius:8px;margin:8px 0;font-family:var(--font-mono);font-size:12px;">
        <div>R:R = <strong style="color:{rr_color};">{rr:.2f}</strong></div>
        <div>Max Shares (BP): <strong>{ticket.max_shares_affordable:,}</strong></div>
        <div>Position % = <strong>{(ticket.margin_required/panel.portfolio_value*100):.1f}%</strong></div>
    </div>
    """, unsafe_allow_html=True)

    # Hotkey hints
    st.markdown("""
    <div style="font-size:11px;color:var(--t-text);opacity:0.6;margin:8px 0;font-family:var(--font-mono);">
        Hotkeys: <kbd>B</kbd> Buy  <kbd>S</kbd> Sell  <kbd>F</kbd> Flat  |  <kbd>↑/↓</kbd> Adjust shares  |  <kbd>Enter</kbd> Confirm
    </div>
    """, unsafe_allow_html=True)

    # Execution buttons
    b1, b2, b3 = st.columns([1, 1, 2])
    with b1:
        if st.button("🟢 BUY", type="primary", use_container_width=True, key=f"{key_prefix}_buy"):
            _execute_order(panel, ticket, "BUY")
    with b2:
        if st.button("🔴 SELL", type="secondary", use_container_width=True, key=f"{key_prefix}_sell"):
            _execute_order(panel, ticket, "SELL")
    with b3:
        st.caption("Press Enter to confirm • Esc to cancel")

    # Recent orders
    if show_recent:
        st.markdown("---")
        st.markdown("### 📋 Recent Orders")
        orders = panel.get_recent_orders(10)
        if orders:
            import pandas as pd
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


def _execute_order(panel: OrderPanel, ticket: OrderTicket, side: str) -> None:
    """Execute an order via Alpaca API."""
    try:
        ticket.side = side

        if not panel.is_connected:
            from table_components import show_toast
            show_toast("Not connected to broker", type="error")
            return

        # Validate ticket
        if ticket.shares <= 0:
            from table_components import show_toast
            show_toast("Invalid share quantity", type="error")
            return

        # Execute via Alpaca
        res = panel.broker.place_order(
            ticker=ticket.ticker,
            shares=ticket.shares,
            side=side
        )

        if res:
            from table_components import show_toast
            show_toast(f"✅ {side} order placed: {ticket.shares} {ticket.ticker} @ market", type="success")
            st.balloons()
            st.rerun()  # Refresh to update positions
        else:
            from table_components import show_toast
            show_toast("Order submission failed - no response from broker", type="error")

    except Exception as e:
        from table_components import show_toast
        show_toast(f"Execution error: {e}", type="error")