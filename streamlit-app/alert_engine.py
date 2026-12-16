"""
Alert Engine — Price/MA Cross/Volume/RSI Alerts
=================================================
Background scheduler checks alerts, sends toast/email/push notifications.
"""

import streamlit as st
import pandas as pd
import numpy as np
from typing import Optional, Dict, List, Callable
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Callable
from enum import Enum
import sys
from pathlib import Path
import json
import threading
import time
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

import yfinance as yf

from nandamuri_shared.execution.alpaca_broker import AlpacaBroker
from table_components import show_toast, fmt_price, fmt_pct


class AlertType(Enum):
    PRICE_ABOVE = "price_above"
    PRICE_BELOW = "price_below"
    PRICE_CROSS_ABOVE = "price_cross_above"
    PRICE_CROSS_BELOW = "price_cross_below"
    MA_CROSS_ABOVE = "ma_cross_above"
    MA_CROSS_BELOW = "ma_cross_below"
    VOLUME_SPIKE = "volume_spike"
    RSI_OVERBOUGHT = "rsi_overbought"
    RSI_OVERSOLD = "rsi_oversold"
    RSI_CROSS_70 = "rsi_cross_70"
    RSI_CROSS_30 = "rsi_cross_30"
    GAP_UP = "gap_up"
    GAP_DOWN = "gap_down"
    EARNINGS_TODAY = "earnings_today"
    EARNINGS_TOMORROW = "earnings_tomorrow"


class AlertCondition(Enum):
    ABOVE = "above"
    BELOW = "below"
    CROSS_ABOVE = "cross_above"
    CROSS_BELOW = "cross_below"


@dataclass
class Alert:
    """Alert definition."""
    id: str
    ticker: str
    alert_type: AlertType
    condition: AlertCondition
    value: Optional[float] = None  # For price/level alerts
    params: Dict = field(default_factory=dict)  # MA period, RSI period, volume multiplier, etc.
    enabled: bool = True
    triggered: bool = False
    triggered_at: Optional[str] = None
    message: str = ""
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'ticker': self.ticker,
            'alert_type': self.alert_type.value,
            'condition': self.condition.value,
            'value': self.value,
            'params': self.params,
            'enabled': self.enabled,
            'triggered': self.triggered,
            'triggered_at': self.triggered_at,
            'message': self.message,
            'created_at': self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> 'Alert':
        alert = cls(
            id=data['id'],
            ticker=data['ticker'],
            alert_type=AlertType(data['alert_type']),
            condition=AlertCondition(data['condition']),
            value=data.get('value'),
            params=data.get('params', {}),
            enabled=data.get('enabled', True),
            triggered=data.get('triggered', False),
            triggered_at=data.get('triggered_at'),
            message=data.get('message', ''),
            created_at=data.get('created_at', datetime.now().isoformat()),
        )
        return alert


class AlertEngine:
    """Background alert monitoring engine."""

    def __init__(self):
        self.alerts: Dict[str, Alert] = {}
        self.price_cache: Dict[str, Dict] = {}
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._load_alerts()

    def _load_alerts(self):
        """Load alerts from session state."""
        if 'alert_engine_alerts' in st.session_state:
            for aid, adata in st.session_state['alert_engine_alerts'].items():
                self.alerts[aid] = Alert.from_dict(adata)

    def _save_alerts(self):
        """Save alerts to session state."""
        st.session_state['alert_engine_alerts'] = {
            aid: alert.to_dict() for aid, alert in self.alerts.items()
        }

    def add_alert(self, alert: Alert) -> str:
        """Add a new alert."""
        if alert.id in self.alerts:
            return alert.id
        self.alerts[alert.id] = alert
        self._save_alerts()
        return alert.id

    def remove_alert(self, alert_id: str) -> bool:
        """Remove an alert."""
        if alert_id in self.alerts:
            del self.alerts[alert_id]
            self._save_alerts()
            return True
        return False

    def toggle_alert(self, alert_id: str) -> bool:
        """Toggle alert enabled state."""
        if alert_id in self.alerts:
            self.alerts[alert_id].enabled = not self.alerts[alert_id].enabled
            self._save_alerts()
            return True
        return False

    def get_alerts(self, ticker: Optional[str] = None) -> List[Alert]:
        """Get all alerts, optionally filtered by ticker."""
        alerts = list(self.alerts.values())
        if ticker:
            alerts = [a for a in alerts if a.ticker == ticker]
        return alerts

    def check_alerts(self) -> List[Alert]:
        """Check all alerts against current market data. Returns triggered alerts."""
        triggered = []

        for alert_id, alert in self.alerts.items():
            if not alert.enabled or alert.triggered:
                continue

            try:
                if self._check_alert(alert):
                    alert.triggered = True
                    alert.triggered_at = datetime.now().isoformat()
                    alert.message = self._generate_message(alert)
                    triggered.append(alert)
            except Exception:
                continue

        if triggered:
            self._save_alerts()

        return triggered

    def _check_alert(self, alert: Alert) -> bool:
        """Check a single alert against current data."""
        # Fetch current data
        data = self._get_market_data(alert.ticker)
        if data is None:
            return False

        current_price = data.get('close', 0)
        prev_price = data.get('prev_close', current_price)
        volume = data.get('volume', 0)
        avg_volume = data.get('avg_volume', volume)

        if alert.alert_type == AlertType.PRICE_ABOVE:
            return current_price >= (alert.value or 0)

        elif alert.alert_type == AlertType.PRICE_BELOW:
            return current_price <= (alert.value or float('inf'))

        elif alert.alert_type == AlertType.PRICE_CROSS_ABOVE:
            return prev_price < (alert.value or 0) <= current_price

        elif alert.alert_type == AlertType.PRICE_CROSS_BELOW:
            return prev_price > (alert.value or 0) >= current_price

        elif alert.alert_type == AlertType.MA_CROSS_ABOVE:
            ma_period = alert.params.get('period', 20)
            ma = self._get_ma(alert.ticker, ma_period)
            if ma is None:
                return False
            prev_ma = self._get_ma(alert.ticker, ma_period, offset=1)
            if ma is None or prev_ma is None:
                return False
            return prev_price < prev_ma <= current_price

        elif alert.alert_type == AlertType.MA_CROSS_BELOW:
            ma_period = alert.params.get('period', 20)
            ma = self._get_ma(alert.ticker, ma_period)
            if ma is None:
                return False
            prev_ma = self._get_ma(alert.ticker, ma_period, offset=1)
            if ma is None or prev_ma is None:
                return False
            return prev_price > prev_ma >= current_price

        elif alert.alert_type == AlertType.VOLUME_SPIKE:
            multiplier = alert.params.get('multiplier', 2.0)
            return volume >= avg_volume * multiplier

        elif alert.alert_type == AlertType.RSI_OVERBOUGHT:
            rsi = self._get_rsi(alert.ticker, alert.params.get('period', 14))
            return rsi is not None and rsi >= (alert.value or 70)

        elif alert.alert_type == AlertType.RSI_OVERSOLD:
            rsi = self._get_rsi(alert.ticker, alert.params.get('period', 14))
            return rsi is not None and rsi <= (alert.value or 30)

        elif alert.alert_type == AlertType.RSI_CROSS_70:
            rsi = self._get_rsi(alert.ticker, alert.params.get('period', 14))
            prev_rsi = self._get_rsi(alert.ticker, alert.params.get('period', 14), offset=1)
            if rsi is None or prev_rsi is None:
                return False
            return prev_rsi < 70 <= rsi

        elif alert.alert_type == AlertType.RSI_CROSS_30:
            rsi = self._get_rsi(alert.ticker, alert.params.get('period', 14))
            prev_rsi = self._get_rsi(alert.ticker, alert.params.get('period', 14), offset=1)
            if rsi is None or prev_rsi is None:
                return False
            return prev_rsi > 30 >= rsi

        elif alert.alert_type == AlertType.GAP_UP:
            gap_pct = ((data['open'] - data['prev_close']) / data['prev_close']) * 100
            return gap_pct >= (alert.value or 2.0)

        elif alert.alert_type == AlertType.GAP_DOWN:
            gap_pct = ((data['open'] - data['prev_close']) / data['prev_close']) * 100
            return gap_pct <= -(alert.value or 2.0)

        return False

    def _get_market_data(self, ticker: str) -> Optional[Dict]:
        """Get current market data for a ticker."""
        cache_key = ticker
        if cache_key in self.price_cache:
            cached = self.price_cache[cache_key]
            if (datetime.now() - cached['timestamp']).seconds < 60:
                return cached['data']

        try:
            hist = yf.download(ticker, period="2d", interval="1d", progress=False, auto_adjust=True)
            if hist.empty:
                return None
            if isinstance(hist.columns, pd.MultiIndex):
                hist.columns = hist.columns.get_level_values(0)

            current = hist.iloc[-1]
            prev = hist.iloc[-2] if len(hist) > 1 else current

            # Calculate average volume (20 day)
            avg_vol = hist['Volume'].rolling(20).mean().iloc[-1] if len(hist) >= 20 else float(current['Volume'])

            data = {
                'open': float(current['Open']),
                'high': float(current['High']),
                'low': float(current['Low']),
                'close': float(current['Close']),
                'volume': float(current['Volume']),
                'prev_close': float(prev['Close']),
                'prev_open': float(prev['Open']),
                'avg_volume': float(avg_vol),
            }

            self.price_cache[cache_key] = {
                'data': data,
                'timestamp': datetime.now(),
            }
            return data
        except Exception:
            return None

    def _get_ma(self, ticker: str, period: int, offset: int = 0) -> Optional[float]:
        """Get moving average for ticker."""
        try:
            hist = yf.download(ticker, period=f"{period+10}d", interval="1d", progress=False, auto_adjust=True)
            if hist.empty or len(hist) < period:
                return None
            if isinstance(hist.columns, pd.MultiIndex):
                hist.columns = hist.columns.get_level_values(0)
            ma = hist['Close'].rolling(period).mean()
            idx = -1 - offset
            if abs(idx) > len(ma):
                return None
            return float(ma.iloc[idx])
        except Exception:
            return None

    def _get_rsi(self, ticker: str, period: int = 14, offset: int = 0) -> Optional[float]:
        """Get RSI for ticker."""
        try:
            hist = yf.download(ticker, period=f"{period+20}d", interval="1d", progress=False, auto_adjust=True)
            if hist.empty or len(hist) < period + 1:
                return None
            if isinstance(hist.columns, pd.MultiIndex):
                hist.columns = hist.columns.get_level_values(0)

            delta = hist['Close'].diff()
            gain = delta.where(delta > 0, 0).rolling(period).mean()
            loss = -delta.where(delta < 0, 0).rolling(period).mean()
            rs = gain / loss
            rsi = 100 - (100 / (1 + rs))

            idx = -1 - offset
            if abs(idx) > len(rsi):
                return None
            return float(rsi.iloc[idx])
        except Exception:
            return None

    def _generate_message(self, alert: Alert) -> str:
        """Generate human-readable alert message."""
        type_names = {
            AlertType.PRICE_ABOVE: "Price above",
            AlertType.PRICE_BELOW: "Price below",
            AlertType.PRICE_CROSS_ABOVE: "Price crossed above",
            AlertType.PRICE_CROSS_BELOW: "Price crossed below",
            AlertType.MA_CROSS_ABOVE: f"MA cross above",
            AlertType.MA_CROSS_BELOW: f"MA cross below",
            AlertType.VOLUME_SPIKE: "Volume spike",
            AlertType.RSI_OVERBOUGHT: "RSI overbought",
            AlertType.RSI_OVERSOLD: "RSI oversold",
            AlertType.RSI_CROSS_70: "RSI crossed 70",
            AlertType.RSI_CROSS_30: "RSI crossed 30",
            AlertType.GAP_UP: "Gap up",
            AlertType.GAP_DOWN: "Gap down",
        }
        base = type_names.get(alert.alert_type, "Alert")
        return f"{alert.ticker}: {base}"


# Global instance
_engine: Optional[AlertEngine] = None


def get_alert_engine() -> AlertEngine:
    """Get or create global alert engine."""
    global _engine
    if _engine is None:
        _engine = AlertEngine()
    return _engine


def render_alert_panel(key_prefix: str = "alerts") -> None:
    """Render the alert management panel."""
    engine = get_alert_engine()

    st.markdown("### 🔔 Alert Engine")

    # Quick add
    with st.expander("➕ Create New Alert", expanded=False):
        ca1, ca2, ca3 = st.columns(3)
        with ca1:
            alert_ticker = st.text_input("Ticker", placeholder="AAPL", key=f"{key_prefix}_new_ticker").upper()
        with ca2:
            alert_type = st.selectbox(
                "Alert Type",
                [at.value for at in AlertType],
                format_func=lambda x: x.replace('_', ' ').title(),
                key=f"{key_prefix}_new_type"
            )
        with ca3:
            if st.button("Add Alert", key=f"{key_prefix}_add", type="primary"):
                if alert_ticker:
                    import uuid
                    alert = Alert(
                        id=str(uuid.uuid4())[:8],
                        ticker=alert_ticker,
                        alert_type=AlertType(alert_type),
                        condition=AlertCondition.ABOVE,
                    )
                    engine.add_alert(alert)
                    show_toast(f"Alert added: {alert_ticker}", type="success")
                    st.rerun()

    # Active alerts
    alerts = engine.get_alerts()
    if not alerts:
        st.info("No alerts configured. Create one above.")
        return

    # Group by ticker
    by_ticker = {}
    for a in alerts:
        by_ticker.setdefault(a.ticker, []).append(a)

    for ticker, ticker_alerts in by_ticker.items():
        with st.expander(f"{ticker} ({len(ticker_alerts)} alerts)", expanded=True):
            for alert in ticker_alerts:
                cols = st.columns([3, 2, 2, 1, 1, 1])
                with cols[0]:
                    st.write(f"**{alert.alert_type.value.replace('_', ' ').title()}**")
                    if alert.value:
                        st.caption(f"Level: {alert.value}")
                with cols[1]:
                    st.write("Enabled" if alert.enabled else "Disabled")
                with cols[2]:
                    status = "🔴 Triggered" if alert.triggered else "🟢 Active"
                    st.write(status)
                with cols[3]:
                    if st.button("✏️", key=f"edit_{alert.id}", help="Edit"):
                        st.toast("Edit not implemented", icon="✏️")
                with cols[4]:
                    if st.button("🔄" if alert.enabled else "▶️", key=f"toggle_{alert.id}", help="Toggle"):
                        engine.toggle_alert(alert.id)
                        st.rerun()
                with cols[5]:
                    if st.button("🗑️", key=f"del_{alert.id}", help="Delete"):
                        engine.remove_alert(alert.id)
                        st.rerun()


# ============================================================
# BACKGROUND CHECKER (runs on Streamlit rerun)
# ============================================================

def check_alerts_background() -> List[Alert]:
    """Check alerts on each Streamlit run (lightweight)."""
    engine = get_alert_engine()
    return engine.check_alerts()


def show_triggered_toasts() -> None:
    """Show toasts for newly triggered alerts."""
    triggered = check_alerts_background()
    for alert in triggered:
        show_toast(f"🔔 {alert.message}", type="warning")


def render_alert_sidebar() -> None:
    """Render a compact alert summary in sidebar."""
    engine = get_alert_engine()
    alerts = engine.get_alerts()

    active = sum(1 for a in alerts if a.enabled and not a.triggered)
    triggered = sum(1 for a in alerts if a.triggered)

    st.markdown(f"""
    <div style="padding:8px 12px;background:var(--t-header);border:0.5px solid var(--t-border);border-radius:8px;margin-bottom:8px;">
        <div style="font-weight:600;font-size:12px;color:var(--t-bright);">🔔 ALERTS</div>
        <div style="display:flex;gap:16px;font-size:11px;margin-top:4px;">
            <span>Active: <strong style="color:#3FB950;">{active}</strong></span>
            <span>Triggered: <strong style="color:#F85149;">{triggered}</strong></span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    if triggered > 0:
        if st.button("View Triggered Alerts", use_container_width=True, key="view_triggered"):
            st.session_state['show_alerts'] = True
            st.rerun()