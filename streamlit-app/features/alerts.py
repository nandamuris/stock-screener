"""
Alerts & Notifications Panel
=============================
Real-time alerts for READY candidates, gap detection, and system events.
Supports Webhook, Discord, Telegram, Email, and in-app notifications.
"""

import json
import smtplib
import requests
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import pandas as pd
import streamlit as st


@dataclass
class AlertConfig:
    """Configuration for a notification channel."""
    name: str
    enabled: bool = True
    webhook_url: str = ""
    channel_type: str = "webhook"  # webhook, discord, telegram, email
    email_to: str = ""
    email_from: str = ""
    email_password: str = ""
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    min_severity: str = "info"  # info, warning, critical
    rate_limit_seconds: int = 60


@dataclass
class Alert:
    """An alert event."""
    timestamp: str
    severity: str  # info, warning, critical
    category: str  # ready_candidate, gap_alert, kill_switch, system
    ticker: str
    title: str
    message: str
    data: Dict[str, Any]
    acknowledged: bool = False


class AlertManager:
    """Manages alert generation, delivery, and history."""

    def __init__(self, config_path: Optional[Path] = None):
        self.config_path = config_path or Path("data/alert_config.json")
        self.history_path = Path("data/alert_history.json")
        self.configs: List[AlertConfig] = []
        self.history: List[Alert] = []
        self._last_sent: Dict[str, datetime] = {}
        self._load_configs()
        self._load_history()

    def _load_configs(self):
        if self.config_path.exists():
            try:
                with open(self.config_path) as f:
                    data = json.load(f)
                self.configs = [AlertConfig(**c) for c in data]
            except Exception:
                self.configs = []

    def _save_configs(self):
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config_path, "w") as f:
            json.dump([asdict(c) for c in self.configs], f, indent=2)

    def _load_history(self):
        if self.history_path.exists():
            try:
                with open(self.history_path) as f:
                    data = json.load(f)
                self.history = [Alert(**a) for a in data[-500:]]  # Keep last 500
            except Exception:
                self.history = []

    def _save_history(self):
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.history_path, "w") as f:
            json.dump([asdict(a) for a in self.history[-500:]], f, indent=2)

    def add_config(self, config: AlertConfig):
        self.configs.append(config)
        self._save_configs()

    def update_config(self, name: str, updates: Dict[str, Any]):
        for c in self.configs:
            if c.name == name:
                for k, v in updates.items():
                    if hasattr(c, k):
                        setattr(c, k, v)
                self._save_configs()
                break

    def delete_config(self, name: str):
        self.configs = [c for c in self.configs if c.name != name]
        self._save_configs()

    def _rate_limited(self, key: str, limit_seconds: int) -> bool:
        now = datetime.now()
        if key in self._last_sent:
            if (now - self._last_sent[key]).total_seconds() < limit_seconds:
                return True
        self._last_sent[key] = now
        return False

    def _send_webhook(self, config: AlertConfig, alert: Alert) -> bool:
        try:
            payload = {
                "text": alert.message,
                "blocks": [
                    {"type": "header", "text": {"type": "plain_text", "text": f"🚨 {alert.title}"}},
                    {"type": "section", "fields": [
                        {"type": "mrkdwn", "text": f"*Ticker:* {alert.ticker}"},
                        {"type": "mrkdwn", "text": f"*Severity:* {alert.severity.upper()}"},
                        {"type": "mrkdwn", "text": f"*Category:* {alert.category}"},
                        {"type": "mrkdwn", "text": f"*Time:* {alert.timestamp}"}
                    ]},
                    {"type": "section", "text": {"type": "mrkdwn", "text": alert.message}}
                ]
            }
            if config.channel_type == "discord":
                payload = {"content": alert.message, "embeds": [{
                    "title": alert.title,
                    "description": alert.message,
                    "color": 16711680 if alert.severity == "critical" else (16776960 if alert.severity == "warning" else 65280),
                    "fields": [
                        {"name": "Ticker", "value": alert.ticker, "inline": True},
                        {"name": "Severity", "value": alert.severity.upper(), "inline": True},
                        {"name": "Category", "value": alert.category, "inline": True}
                    ],
                    "timestamp": alert.timestamp
                }]}
            elif config.channel_type == "telegram":
                payload = {"chat_id": config.telegram_chat_id, "text": f"🚨 *{alert.title}*\n{alert.message}", "parse_mode": "Markdown"}

            headers = {"Content-Type": "application/json"}
            resp = requests.post(config.webhook_url, json=payload, headers=headers, timeout=10)
            return resp.status_code < 400
        except Exception:
            return False

    def _send_email(self, config: AlertConfig, alert: Alert) -> bool:
        try:
            msg = MIMEMultipart()
            msg["From"] = config.email_from
            msg["To"] = config.email_to
            msg["Subject"] = f"🚨 Trading Alert: {alert.title} ({alert.ticker})"

            body = f"""
{alert.message}

---
Ticker: {alert.ticker}
Severity: {alert.severity.upper()}
Category: {alert.category}
Time: {alert.timestamp}
"""
            if alert.data:
                body += f"\nData: {alert.data}"

            msg.attach(MIMEText(body, "plain"))

            with smtplib.SMTP(config.smtp_server, config.smtp_port) as server:
                server.starttls()
                server.login(config.email_from, config.email_password)
                server.send_message(msg)
            return True
        except Exception:
            return False

    def send_alert(self, alert: Alert):
        """Send alert through all enabled channels."""
        alert_key = f"{alert.category}:{alert.ticker}:{alert.severity}"
        for config in self.configs:
            if not config.enabled:
                continue
            if self._rate_limited(alert_key, config.rate_limit_seconds):
                continue

            sent = False
            if config.channel_type in ("webhook", "discord", "telegram") and config.webhook_url:
                sent = self._send_webhook(config, alert)
            elif config.channel_type == "email" and config.email_to:
                sent = self._send_email(config, alert)

            if sent:
                alert.acknowledged = True

        self.history.append(alert)
        self._save_history()

    def create_ready_alert(self, ticker: str, setup: str, price: float,
                          plan: Dict, verdict: str) -> Alert:
        return Alert(
            timestamp=datetime.now().isoformat(timespec="seconds"),
            severity="warning" if verdict == "READY" else "info",
            category="ready_candidate",
            ticker=ticker,
            title=f"{verdict}: {ticker} - {setup}",
            message=(
                f"{ticker} triggered {setup} setup at ${price:.2f}\n"
                f"Entry: ${plan.get('entry', 0):.2f} | Stop: ${plan.get('stop', 0):.2f} | Target: ${plan.get('target', 0):.2f}\n"
                f"Shares: {plan.get('shares', 0)} | Risk: ${plan.get('risk_dollars', 0):.2f} | R:R {plan.get('rr', 0):.2f}"
            ),
            data={"setup": setup, "verdict": verdict, "plan": plan}
        )

    def create_gap_alert(self, ticker: str, gap_pct: float, volume_ratio: float) -> Alert:
        return Alert(
            timestamp=datetime.now().isoformat(timespec="seconds"),
            severity="critical" if abs(gap_pct) > 5 else "warning",
            category="gap_alert",
            ticker=ticker,
            title=f"Gap {gap_pct:+.1f}%: {ticker}",
            message=f"{ticker} gapped {gap_pct:+.1f}% on {volume_ratio:.1f}x volume",
            data={"gap_pct": gap_pct, "volume_ratio": volume_ratio}
        )

    def create_kill_switch_alert(self, daily_pnl: float, limit: float) -> Alert:
        return Alert(
            timestamp=datetime.now().isoformat(timespec="seconds"),
            severity="critical",
            category="kill_switch",
            ticker="PORTFOLIO",
            title="Kill Switch Triggered",
            message=f"Daily P&L ${daily_pnl:+,.2f} exceeded limit ${limit:,.2f}. New positions blocked.",
            data={"daily_pnl": daily_pnl, "limit": limit}
        )

    def get_recent_history(self, limit: int = 50) -> List[Alert]:
        return self.history[-limit:]


# Global instance
_alert_manager: Optional[AlertManager] = None

def get_alert_manager() -> AlertManager:
    global _alert_manager
    if _alert_manager is None:
        _alert_manager = AlertManager()
    return _alert_manager


def render_alerts_panel(T: Dict):
    """Render the Alerts & Notifications panel."""
    st.markdown("### 🔔 Alerts & Notifications")
    manager = get_alert_manager()

    tab_config, tab_history, tab_test = st.tabs(["⚙️ Channels", "📜 History", "🧪 Test"])

    with tab_config:
        st.markdown("#### Notification Channels")

        # Add new channel
        with st.expander("➕ Add Channel", expanded=False):
            c1, c2 = st.columns(2)
            with c1:
                name = st.text_input("Name", key="alert_name")
                channel_type = st.selectbox("Type", ["webhook", "discord", "telegram", "email"], key="alert_type")
                enabled = st.checkbox("Enabled", value=True, key="alert_enabled")
            with c2:
                webhook_url = st.text_input("Webhook URL", key="alert_webhook") if channel_type in ("webhook", "discord") else ""
                telegram_token = st.text_input("Bot Token", key="alert_telegram_token") if channel_type == "telegram" else ""
                telegram_chat = st.text_input("Chat ID", key="alert_telegram_chat") if channel_type == "telegram" else ""
                email_to = st.text_input("Email To", key="alert_email_to") if channel_type == "email" else ""
                email_from = st.text_input("Email From", key="alert_email_from") if channel_type == "email" else ""
                email_pass = st.text_input("App Password", type="password", key="alert_email_pass") if channel_type == "email" else ""
                smtp_server = st.text_input("SMTP Server", value="smtp.gmail.com", key="alert_smtp") if channel_type == "email" else ""
                smtp_port = st.number_input("SMTP Port", value=587, key="alert_smtp_port") if channel_type == "email" else 587

            if st.button("Save Channel", key="save_alert_channel"):
                config = AlertConfig(
                    name=name, enabled=enabled, channel_type=channel_type,
                    webhook_url=webhook_url, telegram_bot_token=telegram_token,
                    telegram_chat_id=telegram_chat, email_to=email_to,
                    email_from=email_from, email_password=email_pass,
                    smtp_server=smtp_server, smtp_port=smtp_port
                )
                manager.add_config(config)
                st.success(f"Channel '{name}' saved!")
                st.rerun()

        # Existing channels
        for config in manager.configs:
            with st.expander(f"{'🟢' if config.enabled else '🔴'} {config.name} ({config.channel_type})", expanded=False):
                c1, c2 = st.columns(2)
                with c1:
                    config.enabled = st.checkbox("Enabled", value=config.enabled, key=f"alert_en_{config.name}")
                    config.min_severity = st.selectbox("Min Severity", ["info", "warning", "critical"],
                                                      index=["info", "warning", "critical"].index(config.min_severity),
                                                      key=f"alert_sev_{config.name}")
                    config.rate_limit_seconds = st.number_input("Rate Limit (sec)", value=config.rate_limit_seconds, min_value=1,
                                                               key=f"alert_rl_{config.name}")
                with c2:
                    if config.channel_type in ("webhook", "discord"):
                        config.webhook_url = st.text_input("Webhook URL", value=config.webhook_url, key=f"webhook_{config.name}")
                    elif config.channel_type == "telegram":
                        config.telegram_bot_token = st.text_input("Bot Token", value=config.telegram_bot_token, key=f"tg_token_{config.name}")
                        config.telegram_chat_id = st.text_input("Chat ID", value=config.telegram_chat_id, key=f"tg_chat_{config.name}")
                    elif config.channel_type == "email":
                        config.email_to = st.text_input("Email To", value=config.email_to, key=f"email_to_{config.name}")
                        config.email_from = st.text_input("Email From", value=config.email_from, key=f"email_from_{config.name}")
                        config.email_password = st.text_input("App Password", type="password", value=config.email_password, key=f"email_pass_{config.name}")
                        config.smtp_server = st.text_input("SMTP Server", value=config.smtp_server, key=f"smtp_{config.name}")
                        config.smtp_port = st.number_input("SMTP Port", value=config.smtp_port, key=f"smtp_port_{config.name}")

                c3, c4 = st.columns(2)
                with c3:
                    if st.button("💾 Save", key=f"save_{config.name}"):
                        manager._save_configs()
                        st.success("Saved!")
                with c4:
                    if st.button("🗑️ Delete", key=f"del_{config.name}"):
                        manager.delete_config(config.name)
                        st.rerun()

    with tab_history:
        st.markdown("#### Alert History")
        history = manager.get_recent_history(100)
        if not history:
            st.info("No alerts yet")
        else:
            for alert in reversed(history):
                icon = "🔴" if alert.severity == "critical" else ("🟡" if alert.severity == "warning" else "🔵")
                ack = " ✅" if alert.acknowledged else ""
                with st.container():
                    st.markdown(f"""
                    **{icon} {alert.timestamp} | {alert.severity.upper()} | {alert.category} {ack}**
                    **{alert.title}** ({alert.ticker})
                    {alert.message}
                    """)
                    if alert.data:
                        with st.expander("Details"):
                            st.json(alert.data)
                    st.divider()

    with tab_test:
        st.markdown("#### Test Notification")
        tc1, tc2 = st.columns(2)
        with tc1:
            test_ticker = st.text_input("Ticker", "AAPL")
            test_setup = st.selectbox("Setup", ["Gap-and-go Long", "ORB Long", "VWAP Fade Long"])
            test_price = st.number_input("Price", value=150.0)
            test_verdict = st.selectbox("Verdict", ["READY", "WAIT"])
        with tc2:
            test_plan = {
                "entry": st.number_input("Entry", value=150.0),
                "stop": st.number_input("Stop", value=148.0),
                "target": st.number_input("Target", value=155.0),
                "shares": st.number_input("Shares", value=100),
                "risk_dollars": st.number_input("Risk $", value=200.0),
                "rr": st.number_input("R:R", value=2.5)
            }

        if st.button("🧪 Send Test Alert"):
            alert = manager.create_ready_alert(test_ticker, test_setup, test_price, test_plan, test_verdict)
            manager.send_alert(alert)
            st.success("Test alert sent!")


# Alert integration for Today page
def check_and_alert_ready_candidates(candidates: List[Dict], manager: AlertManager,
                                      last_alerted: Dict[str, datetime]) -> Dict[str, datetime]:
    """Check candidates and send alerts for new READY ones."""
    now = datetime.now()
    for c in candidates:
        if c.get("verdict") == "READY":
            key = f"ready:{c['ticker']}"
            if key not in last_alerted or (now - last_alerted[key]).total_seconds() > 300:
                alert = manager.create_ready_alert(
                    c["ticker"], c.get("name", ""), c.get("price", 0),
                    c.get("plan", {}), c.get("verdict", "READY")
                )
                manager.send_alert(alert)
                last_alerted[key] = now
    return last_alerted