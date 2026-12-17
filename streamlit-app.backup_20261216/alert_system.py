"""
Alert System for Nandamuri Alpha Terminal
Price, volume, and technical alerts with browser push, webhook
"""
import streamlit as st
import pandas as pd
import json
import yfinance as yf
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from enum import Enum
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib

class AlertType(Enum):
    PRICE_ABOVE = "price_above"
    PRICE_BELOW = "price_below"
    PRICE_CHANGE_PCT = "price_change_pct"
    VOLUME_SPIKE = "volume_spike"
    VOLUME_ABOVE_AVG = "volume_above_avg"
    RSI_OVERBOUGHT = "rsi_overbought"
    RSI_OVERSOLD = "rsi_oversold"
    MACD_CROSS_UP = "macd_cross_up"
    MACD_CROSS_DOWN = "macd_cross_down"
    MA_CROSS_UP = "ma_cross_up"
    MA_CROSS_DOWN = "macd_cross_down"
    BOLLINGER_BREAKOUT = "bollinger_breakout"
    BOLLINGER_BREAKDOWN = "bollinger_breakdown"
    VWAP_RECLAIM = "vwap_reclaim"
    VWAP_LOSE = "vwap_lose"
    SUPPORT_BOUNCE = "support_bounce"
    RESISTANCE_REJECT = "resistance_reject"
    EARNINGS_DATE = "earnings_date"
    NEWS_SENTIMENT = "news_sentiment"

class AlertSeverity(Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"

@dataclass
class Alert:
    id: str
    ticker: str
    alert_type: AlertType
    severity: AlertSeverity
    message: str
    trigger_value: float
    current_value: float
    timestamp: datetime
    acknowledged: bool = False
    webhook_sent: bool = False
    push_sent: bool = False

    def to_dict(self) -> Dict:
        d = asdict(self)
        d['alert_type'] = self.alert_type.value
        d['severity'] = self.severity.value
        d['timestamp'] = self.timestamp.isoformat()
        return d

    @classmethod
    def from_dict(cls, d: Dict) -> 'Alert':
        d = d.copy()
        d['alert_type'] = AlertType(d['alert_type'])
        d['severity'] = AlertSeverity(d['severity'])
        d['timestamp'] = datetime.fromisoformat(d['timestamp'])
        return cls(**d)

@dataclass
class AlertRule:
    id: str
    ticker: str
    alert_type: AlertType
    condition: Dict
    severity: AlertSeverity
    enabled: bool = True
    cooldown_minutes: int = 60
    notify_push: bool = True
    notify_webhook: bool = False
    webhook_url: str = ""
    created_at: datetime = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now()

    def to_dict(self) -> Dict:
        d = asdict(self)
        d['alert_type'] = self.alert_type.value
        d['severity'] = self.severity.value
        d['created_at'] = self.created_at.isoformat() if self.created_at else None
        return d

    @classmethod
    def from_dict(cls, d: Dict) -> 'AlertRule':
        d = d.copy()
        d['alert_type'] = AlertType(d['alert_type'])
        d['severity'] = AlertSeverity(d['severity'])
        d['created_at'] = datetime.fromisoformat(d['created_at']) if d.get('created_at') else None
        return cls(**d)

# Storage keys
ALERT_RULES_KEY = "nandamuri_alert_rules"
ALERT_HISTORY_KEY = "nandamuri_alert_history"
PUSH_SUBSCRIPTION_KEY = "nandamuri_push_subscription"

# Default alert rules templates
DEFAULT_RULES = [
    {"ticker": "*", "alert_type": AlertType.EARNINGS_DATE, "condition": {"days_before": 1}, "severity": AlertSeverity.WARNING},
    {"ticker": "*", "alert_type": AlertType.RSI_OVERBOUGHT, "condition": {"threshold": 70}, "severity": AlertSeverity.WARNING},
    {"ticker": "*", "alert_type": AlertType.RSI_OVERSOLD, "condition": {"threshold": 30}, "severity": AlertSeverity.WARNING},
    {"ticker": "*", "alert_type": AlertType.VOLUME_SPIKE, "condition": {"multiplier": 3}, "severity": AlertSeverity.INFO},
]

# Initialize session state
def init_alert_state():
    if 'alert_rules' not in st.session_state:
        st.session_state.alert_rules = {}
    if 'alert_history' not in st.session_state:
        st.session_state.alert_history = []
    if 'alert_rules_loaded' not in st.session_state:
        load_alert_rules_from_storage()
        st.session_state.alert_rules_loaded = True

def load_alert_rules_from_storage():
    """Load alert rules from localStorage"""
    st.markdown("""
    <script>
    const stored = localStorage.getItem('nandamuri_alert_rules');
    if (stored) {
        try {
            const data = JSON.parse(stored);
            window.parent.postMessage({
                type: 'ALERT_RULES_LOADED',
                data: data
            }, '*');
        } catch (e) {
            console.error('Failed to parse alert rules:', e);
        }
    }
    </script>
    """, unsafe_allow_html=True)

def save_alert_rules_to_storage(rules: Dict):
    """Save alert rules to localStorage"""
    data = {
        'rules': {k: v.to_dict() for k, v in rules.items()},
        'updated': datetime.now().isoformat()
    }
    st.markdown(f"""
    <script>
    localStorage.setItem('nandamuri_alert_rules', JSON.stringify({json.dumps(data)}));
    console.log('Alert rules saved');
    </script>
    """, unsafe_allow_html=True)

def save_alert_history_to_storage(history: List[Alert]):
    """Save alert history to localStorage (keep last 500)"""
    data = {
        'history': [a.to_dict() for a in history[-500:]],
        'updated': datetime.now().isoformat()
    }
    st.markdown(f"""
    <script>
    localStorage.setItem('nandamuri_alert_history', JSON.stringify({json.dumps(data)}));
    </script>
    """, unsafe_allow_html=True)

def generate_alert_id() -> str:
    return hashlib.md5(f"{datetime.now().isoformat()}".encode()).hexdigest()[:12]

def create_alert_rule(ticker: str, alert_type: AlertType, condition: Dict,
                      severity: AlertSeverity = AlertSeverity.WARNING,
                      cooldown_minutes: int = 60,
                      notify_push: bool = True,
                      notify_webhook: bool = False,
                      webhook_url: str = "") -> AlertRule:
    """Create a new alert rule"""
    rule = AlertRule(
        id=generate_alert_id(),
        ticker=ticker,
        alert_type=alert_type,
        condition=condition,
        severity=severity,
        cooldown_minutes=cooldown_minutes,
        notify_push=notify_push,
        notify_webhook=notify_webhook,
        webhook_url=webhook_url
    )
    return rule

def add_alert_rule(rule: AlertRule):
    """Add alert rule"""
    init_alert_state()
    st.session_state.alert_rules[rule.id] = rule
    save_alert_rules_to_storage(st.session_state.alert_rules)

def delete_alert_rule(rule_id: str):
    """Delete alert rule"""
    init_alert_state()
    if rule_id in st.session_state.alert_rules:
        del st.session_state.alert_rules[rule_id]
        save_alert_rules_to_storage(st.session_state.alert_rules)

def toggle_alert_rule(rule_id: str):
    """Enable/disable alert rule"""
    init_alert_state()
    if rule_id in st.session_state.alert_rules:
        st.session_state.alert_rules[rule_id].enabled = not st.session_state.alert_rules[rule_id].enabled
        save_alert_rules_to_storage(st.session_state.alert_rules)

def get_active_rules(ticker: str = None) -> List[AlertRule]:
    """Get active alert rules, optionally filtered by ticker"""
    init_alert_state()
    rules = [r for r in st.session_state.alert_rules.values() if r.enabled]
    if ticker:
        rules = [r for r in rules if r.ticker == ticker or r.ticker == "*"]
    return rules

def check_price_alerts(rules: List[AlertRule], current_data: Dict[str, Dict]) -> List[Alert]:
    """Check price-based alerts against current market data"""
    alerts = []
    now = datetime.now()

    for rule in rules:
        ticker = rule.ticker if rule.ticker != "*" else None
        if ticker and ticker not in current_data:
            continue

        data = current_data.get(ticker) if ticker else None
        if not data:
            continue

        current_price = data.get('price', 0)
        current_volume = data.get('volume', 0)
        avg_volume = data.get('avg_volume', 1)
        rsi = data.get('rsi', 50)
        macd = data.get('macd', 0)
        macd_signal = data.get('macd_signal', 0)
        sma_20 = data.get('sma_20', 0)
        sma_50 = data.get('sma_50', 0)
        bb_upper = data.get('bb_upper', 0)
        bb_lower = data.get('bb_lower', 0)
        vwap = data.get('vwap', 0)

        # Check cooldown
        recent_alerts = [a for a in st.session_state.alert_history
                        if a.ticker == (ticker or rule.ticker)
                        and a.alert_type == rule.alert_type
                        and (now - a.timestamp).total_seconds() < rule.cooldown_minutes * 60]
        if recent_alerts:
            continue

        triggered = False
        message = ""
        trigger_val = 0
        current_val = 0

        cond = rule.condition

        if rule.alert_type == AlertType.PRICE_ABOVE:
            threshold = cond.get('threshold', 0)
            if current_price > threshold:
                triggered = True
                message = f"{ticker or rule.ticker} price ${current_price:.2f} above ${threshold:.2f}"
                trigger_val = threshold
                current_val = current_price

        elif rule.alert_type == AlertType.PRICE_BELOW:
            threshold = cond.get('threshold', 0)
            if current_price < threshold:
                triggered = True
                message = f"{ticker or rule.ticker} price ${current_price:.2f} below ${threshold:.2f}"
                trigger_val = threshold
                current_val = current_price

        elif rule.alert_type == AlertType.PRICE_CHANGE_PCT:
            threshold = cond.get('threshold', 0)
            change_pct = data.get('change_pct', 0)
            if abs(change_pct) >= threshold:
                triggered = True
                direction = "up" if change_pct > 0 else "down"
                message = f"{ticker or rule.ticker} {direction} {change_pct:+.2f}% (threshold: {threshold}%)"
                trigger_val = threshold
                current_val = change_pct

        elif rule.alert_type == AlertType.VOLUME_SPIKE:
            multiplier = cond.get('multiplier', 3)
            if current_volume > avg_volume * multiplier:
                triggered = True
                ratio = current_volume / avg_volume if avg_volume > 0 else 0
                message = f"{ticker or rule.ticker} volume spike {ratio:.1f}x avg (threshold: {multiplier}x)"
                trigger_val = multiplier
                current_val = ratio

        elif rule.alert_type == AlertType.RSI_OVERBOUGHT:
            threshold = cond.get('threshold', 70)
            if rsi > threshold:
                triggered = True
                message = f"{ticker or rule.ticker} RSI {rsi:.1f} overbought (threshold: {threshold})"
                trigger_val = threshold
                current_val = rsi

        elif rule.alert_type == AlertType.RSI_OVERSOLD:
            threshold = cond.get('threshold', 30)
            if rsi < threshold:
                triggered = True
                message = f"{ticker or rule.ticker} RSI {rsi:.1f} oversold (threshold: {threshold})"
                trigger_val = threshold
                current_val = rsi

        elif rule.alert_type == AlertType.MACD_CROSS_UP:
            if macd > macd_signal and data.get('macd_prev', 0) <= data.get('macd_signal_prev', 0):
                triggered = True
                message = f"{ticker or rule.ticker} MACD bullish crossover"
                trigger_val = macd_signal
                current_val = macd

        elif rule.alert_type == AlertType.MACD_CROSS_DOWN:
            if macd < macd_signal and data.get('macd_prev', 0) >= data.get('macd_signal_prev', 0):
                triggered = True
                message = f"{ticker or rule.ticker} MACD bearish crossover"
                trigger_val = macd_signal
                current_val = macd

        elif rule.alert_type == AlertType.MA_CROSS_UP:
            ma_fast = cond.get('fast', 20)
            ma_slow = cond.get('slow', 50)
            fast_val = data.get(f'sma_{ma_fast}', 0)
            slow_val = data.get(f'sma_{ma_slow}', 0)
            fast_prev = data.get(f'sma_{ma_fast}_prev', 0)
            slow_prev = data.get(f'sma_{ma_slow}_prev', 0)
            if fast_val > slow_val and fast_prev <= slow_prev:
                triggered = True
                message = f"{ticker or rule.ticker} SMA{ma_fast} crossed above SMA{ma_slow}"
                trigger_val = slow_val
                current_val = fast_val

        elif rule.alert_type == AlertType.MA_CROSS_DOWN:
            ma_fast = cond.get('fast', 20)
            ma_slow = cond.get('slow', 50)
            fast_val = data.get(f'sma_{ma_fast}', 0)
            slow_val = data.get(f'sma_{ma_slow}', 0)
            fast_prev = data.get(f'sma_{ma_fast}_prev', 0)
            slow_prev = data.get(f'sma_{ma_slow}_prev', 0)
            if fast_val < slow_val and fast_prev >= slow_prev:
                triggered = True
                message = f"{ticker or rule.ticker} SMA{ma_fast} crossed below SMA{ma_slow}"
                trigger_val = slow_val
                current_val = fast_val

        elif rule.alert_type == AlertType.BOLLINGER_BREAKOUT:
            if current_price > bb_upper:
                triggered = True
                message = f"{ticker or rule.ticker} broke above upper Bollinger Band (${bb_upper:.2f})"
                trigger_val = bb_upper
                current_val = current_price

        elif rule.alert_type == AlertType.BOLLINGER_BREAKDOWN:
            if current_price < bb_lower:
                triggered = True
                message = f"{ticker or rule.ticker} broke below lower Bollinger Band (${bb_lower:.2f})"
                trigger_val = bb_lower
                current_val = current_price

        elif rule.alert_type == AlertType.VWAP_RECLAIM:
            if current_price > vwap and data.get('prev_price', 0) <= data.get('prev_vwap', 0):
                triggered = True
                message = f"{ticker or rule.ticker} reclaimed VWAP (${vwap:.2f})"
                trigger_val = vwap
                current_val = current_price

        elif rule.alert_type == AlertType.VWAP_LOSE:
            if current_price < vwap and data.get('prev_price', 0) >= data.get('prev_vwap', 0):
                triggered = True
                message = f"{ticker or rule.ticker} lost VWAP (${vwap:.2f})"
                trigger_val = vwap
                current_val = current_price

        if triggered:
            alert = Alert(
                id=generate_alert_id(),
                ticker=ticker or rule.ticker,
                alert_type=rule.alert_type,
                severity=rule.severity,
                message=message,
                trigger_value=trigger_val,
                current_value=current_val,
                timestamp=datetime.now()
            )
            alerts.append(alert)

    return alerts


def send_push_notification(alert: Alert, subscription: Dict = None):
    """Send browser push notification"""
    # This would use the Web Push API with VAPID keys
    # For now, we'll use the browser Notification API if permission granted
    st.markdown(f"""
    <script>
    if (Notification.permission === 'granted') {{
        new Notification('🚨 {alert.ticker} Alert', {{
            body: '{alert.message}',
            icon: '/favicon.ico',
            tag: '{alert.id}'
        }});
    }} else if (Notification.permission !== 'denied') {{
        Notification.requestPermission().then(permission => {{
            if (permission === 'granted') {{
                new Notification('🚨 {alert.ticker} Alert', {{
                    body: '{alert.message}',
                    icon: '/favicon.ico'
                }});
            }}
        }});
    }}
    </script>
    """, unsafe_allow_html=True)
    st.session_state.alert_history[st.session_state.alert_history.index(alert)].push_sent = True


def send_webhook_notification(alert: Alert, webhook_url: str):
    """Send alert to webhook"""
    import requests
    try:
        payload = {
            "alert_id": alert.id,
            "ticker": alert.ticker,
            "type": alert.alert_type.value,
            "severity": alert.severity.value,
            "message": alert.message,
            "trigger_value": alert.trigger_value,
            "current_value": alert.current_value,
            "timestamp": alert.timestamp.isoformat()
        }
        response = requests.post(webhook_url, json=payload, timeout=5)
        if response.status_code == 200:
            st.session_state.alert_history[st.session_state.alert_history.index(alert)].webhook_sent = True
    except Exception as e:
        print(f"Webhook failed: {e}")


def process_alerts(alerts: List[Alert]):
    """Process new alerts - add to history, send notifications"""
    init_alert_state()
    for alert in alerts:
        st.session_state.alert_history.insert(0, alert)
        # Send notifications
        rule = None
        for r in st.session_state.alert_rules.values():
            if r.ticker == alert.ticker and r.alert_type == alert.alert_type:
                rule = r
                break
        if rule:
            if rule.notify_push:
                send_push_notification(alert)
            if rule.notify_webhook and rule.webhook_url:
                send_webhook_notification(alert, rule.webhook_url)

    # Save history
    save_alert_history_to_storage(st.session_state.alert_history)
    # Keep only last 500
    if len(st.session_state.alert_history) > 500:
        st.session_state.alert_history = st.session_state.alert_history[:500]


def fetch_market_data(tickers: List[str]) -> Dict[str, Dict]:
    """Fetch current market data for tickers"""
    data = {}
    for ticker in tickers:
        try:
            t = yf.Ticker(ticker)
            hist = t.history(period="1d", interval="1m")
            if hist.empty:
                continue
            if isinstance(hist.columns, pd.MultiIndex):
                hist.columns = hist.columns.get_level_values(0)
            current = hist.iloc[-1]
            prev = hist.iloc[-2] if len(hist) > 1 else current

            # Calculate indicators
            close_series = hist['Close']
            rsi = calculate_rsi(close_series).iloc[-1] if len(close_series) >= 14 else 50

            # MACD
            ema12 = close_series.ewm(span=12).mean()
            ema26 = close_series.ewm(span=26).mean()
            macd = ema12 - ema26
            macd_signal = macd.ewm(span=9).mean()

            # SMAs
            sma_20 = close_series.rolling(20).mean().iloc[-1] if len(close_series) >= 20 else current['Close']
            sma_50 = close_series.rolling(50).mean().iloc[-1] if len(close_series) >= 50 else current['Close']

            # Bollinger Bands
            sma_20_series = close_series.rolling(20).mean()
            std_20 = close_series.rolling(20).std()
            bb_upper = sma_20_series + 2 * std_20
            bb_lower = sma_20_series - 2 * std_20

            # VWAP
            vwap = (hist['Close'] * hist['Volume']).cumsum() / hist['Volume'].cumsum()

            data[ticker] = {
                'price': float(current['Close']),
                'prev_price': float(prev['Close']),
                'volume': int(current['Volume']),
                'avg_volume': int(hist['Volume'].rolling(20).mean().iloc[-1]),
                'change_pct': ((float(current['Close']) - float(prev['Close'])) / float(prev['Close'])) * 100,
                'rsi': float(rsi),
                'macd': float(macd.iloc[-1]),
                'macd_signal': float(macd_signal.iloc[-1]),
                'macd_prev': float(macd.iloc[-2]) if len(macd) > 1 else 0,
                'macd_signal_prev': float(macd_signal.iloc[-2]) if len(macd_signal) > 1 else 0,
                'sma_20': float(sma_20),
                'sma_50': float(sma_50),
                'sma_20_prev': float(sma_20),
                'sma_50_prev': float(sma_50),
                'bb_upper': float(bb_upper.iloc[-1]) if not bb_upper.empty else 0,
                'bb_lower': float(bb_lower.iloc[-1]) if not bb_lower.empty else 0,
                'vwap': float(vwap.iloc[-1]) if not vwap.empty else 0,
                'prev_vwap': float(vwap.iloc[-2]) if len(vwap) > 1 else 0
            }
        except Exception as e:
            print(f"Error fetching {ticker}: {e}")
    return data


def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))


def render_alert_manager(df: pd.DataFrame = None):
    """Render alert management UI"""
    init_alert_state()

    st.markdown("### 🔔 Alert System")

    # Create new rule
    with st.expander("➕ Create Alert Rule", expanded=False):
        col1, col2, col3 = st.columns(3)
        with col1:
            ticker = st.text_input("Ticker (or * for all)", value="AAPL", key="alert_ticker").upper()
        with col2:
            alert_type = st.selectbox("Alert Type", list(AlertType), format_func=lambda x: x.value.replace('_', ' ').title(), key="alert_type")
        with col3:
            severity = st.selectbox("Severity", list(AlertSeverity), format_func=lambda x: x.value.title(), key="alert_severity")

        # Dynamic condition inputs based on alert type
        condition = {}
        if st.session_state.alert_type in [AlertType.PRICE_ABOVE, AlertType.PRICE_BELOW]:
            condition['threshold'] = st.number_input("Price Threshold", value=150.0, step=0.01, key="alert_threshold")
        elif st.session_state.alert_type == AlertType.PRICE_CHANGE_PCT:
            condition['threshold'] = st.number_input("Change % Threshold", value=5.0, step=0.5, key="alert_threshold")
        elif st.session_state.alert_type == AlertType.VOLUME_SPIKE:
            condition['multiplier'] = st.number_input("Volume Multiplier", value=3.0, step=0.5, key="alert_multiplier")
        elif st.session_state.alert_type in [AlertType.RSI_OVERBOUGHT, AlertType.RSI_OVERSOLD]:
            condition['threshold'] = st.number_input("RSI Threshold", value=70 if st.session_state.alert_type == AlertType.RSI_OVERBOUGHT else 30, step=1, key="alert_threshold")
        elif st.session_state.alert_type in [AlertType.MA_CROSS_UP, AlertType.MA_CROSS_DOWN]:
            condition['fast'] = st.number_input("Fast MA", value=20, step=1, key="alert_fast")
            condition['slow'] = st.number_input("Slow MA", value=50, step=1, key="alert_slow")

        col1, col2 = st.columns(2)
        with col1:
            cooldown = st.number_input("Cooldown (minutes)", value=60, step=15, key="alert_cooldown")
        with col2:
            notify_push = st.checkbox("Push Notification", value=True, key="alert_push")
            notify_webhook = st.checkbox("Webhook", value=False, key="alert_webhook")
            webhook_url = ""
            if notify_webhook:
                webhook_url = st.text_input("Webhook URL", placeholder="https://...", key="alert_webhook_url")

        if st.button("Create Rule", key="create_alert_rule", use_container_width=True):
            rule = create_alert_rule(
                ticker=ticker,
                alert_type=st.session_state.alert_type,
                condition=condition,
                severity=st.session_state.alert_severity,
                cooldown_minutes=cooldown,
                notify_push=notify_push,
                notify_webhook=notify_webhook,
                webhook_url=webhook_url
            )
            add_alert_rule(rule)
            st.success(f"Created alert rule for {ticker}")
            st.rerun()

    # List active rules
    st.markdown("### Active Alert Rules")
    rules = list(st.session_state.alert_rules.values())
    if rules:
        for rule in rules:
            with st.container():
                col1, col2, col3, col4, col5 = st.columns([2, 3, 1, 1, 1])
                with col1:
                    st.write(f"**{rule.ticker}**")
                with col2:
                    st.write(f"{rule.alert_type.value.replace('_', ' ').title()}")
                    if rule.condition:
                        st.caption(str(rule.condition))
                with col3:
                    st.write(rule.severity.value.title())
                with col4:
                    status = "🟢" if rule.enabled else "🔴"
                    if st.button(status, key=f"toggle_{rule.id}", help="Toggle"):
                        toggle_alert_rule(rule.id)
                        st.rerun()
                with col5:
                    if st.button("🗑️", key=f"del_{rule.id}", help="Delete"):
                        delete_alert_rule(rule.id)
                        st.rerun()
    else:
        st.info("No alert rules created yet.")

    # Alert History
    st.markdown("### 📜 Alert History")
    history = st.session_state.alert_history
    if history:
        # Filter controls
        col1, col2, col3 = st.columns(3)
        with col1:
            ticker_filter = st.text_input("Filter by Ticker", key="history_ticker_filter")
        with col2:
            type_filter = st.selectbox("Filter by Type", ["All"] + [t.value for t in AlertType], key="history_type_filter")
        with col3:
            severity_filter = st.selectbox("Filter by Severity", ["All"] + [s.value.title() for s in AlertSeverity], key="history_severity_filter")

        filtered = history
        if ticker_filter:
            filtered = [a for a in filtered if ticker_filter.upper() in a.ticker]
        if type_filter != "All":
            filtered = [a for a in filtered if a.alert_type.value == type_filter]
        if severity_filter != "All":
            filtered = [a for a in filtered if a.severity.value.title() == severity_filter]

        for alert in filtered[:50]:
            severity_color = {
                AlertSeverity.INFO: "var(--t-text-secondary)",
                AlertSeverity.WARNING: "var(--t-signal-hold)",
                AlertSeverity.CRITICAL: "var(--t-signal-sell)"
            }.get(alert.severity, "var(--t-text-primary)")

            ack_status = "✅" if alert.acknowledged else "🔔"
            push_status = "📱" if alert.push_sent else ""
            webhook_status = "🔗" if alert.webhook_sent else ""

            st.markdown(f"""
            <div style="padding: 8px; margin: 4px 0; background: var(--t-bg-hover); border: 1px solid var(--t-border); border-radius: var(--radius-base); border-left: 3px solid {severity_color};">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <div>
                        <span style="font-weight: 600; color: var(--t-text-primary);">{alert.ticker}</span>
                        <span style="margin-left: 8px; color: {severity_color}; font-weight: 600;">{alert.alert_type.value.replace('_', ' ').title()}</span>
                        <span style="margin-left: 8px; font-size: 0.75rem;">{push_status} {webhook_status} {ack_status}</span>
                    </div>
                    <div style="font-size: 0.7rem; color: var(--t-text-muted);">
                        {alert.timestamp.strftime('%H:%M:%S')} | {alert.message}
                    </div>
                </div>
            </div>
            """, unsafe_allow_html=True)

            if not alert.acknowledged:
                if st.button("✅ Acknowledge", key=f"ack_{alert.id}"):
                    alert.acknowledged = True
                    st.rerun()
    else:
        st.info("No alerts triggered yet.")

    # Real-time monitoring controls
    st.markdown("---")
    st.markdown("### ⚡ Real-Time Monitoring")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("🔍 Scan Now", key="scan_alerts", use_container_width=True):
            with st.spinner("Checking alerts..."):
                # Get all tickers from active rules
                tickers = set()
                for rule in get_active_rules():
                    if rule.ticker != "*":
                        tickers.add(rule.ticker)
                if tickers:
                    market_data = fetch_market_data(list(tickers))
                    alerts = check_price_alerts(list(get_active_rules()), market_data)
                    if alerts:
                        process_alerts(alerts)
                        st.success(f"Found {len(alerts)} new alerts!")
                    else:
                        st.info("No alerts triggered")
                else:
                    st.warning("No active rules with specific tickers")
            st.rerun()

    with col2:
        auto_scan = st.checkbox("Auto-scan every 60s", key="auto_scan")
        if auto_scan:
            st.markdown("""
            <script>
            setInterval(function() {
                const btn = document.querySelector('button[key="scan_alerts"]');
                if (btn) btn.click();
            }, 60000);
            </script>
            """, unsafe_allow_html=True)


def register_alert_sidebar():
    """Call in sidebar to show alert status"""
    init_alert_state()
    active_count = len([r for r in st.session_state.alert_rules.values() if r.enabled])
    unacked = len([a for a in st.session_state.alert_history if not a.acknowledged])
    st.markdown("---")
    st.markdown("### 🔔 Alerts")
    st.markdown(f"""
    <div class="terminal-card">
        <div style="display: flex; justify-content: space-between;">
            <span>Active Rules</span><b>{active_count}</b>
        </div>
        <div style="display: flex; justify-content: space-between;">
            <span style="color: var(--t-signal-sell);">Unacknowledged</span><b style="color: var(--t-signal-sell);">{unacked}</b>
        </div>
    </div>
    """, unsafe_allow_html=True)


# Initialize
init_alert_state()