"""
Webhook Alerts Panel (Discord/Email/Telegram)
==============================================
READY candidate notifications with plan attached,
Kill-switch triggered notification, Daily summary at close.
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
class WebhookConfig:
    """Configuration for a webhook/notification channel."""
    name: str
    enabled: bool = True
    url: str = ""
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
    template: str = "default"  # default, compact, detailed


class WebhookAlertManager:
    """Manages webhook/email/telegram alerts for trading events."""

    def __init__(self, config_path: Optional[Path] = None):
        self.config_path = Path("data/webhook_config.json")
        self.history_path = Path("data/webhook_history.json")
        self.configs: List[Dict] = []
        self.history: List[Dict] = []
        self._last_sent: Dict[str, datetime] = {}
        self._load_configs()
        self._load_history()

    def _load_configs(self):
        if self.config_path.exists():
            try:
                with open(self.config_path) as f:
                    self.configs = json.load(f)
            except Exception:
                self.configs = []

    def _save_configs(self):
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config_path, "w") as f:
            json.dump(self.configs, f, indent=2)

    def _load_history(self):
        if self.history_path.exists():
            try:
                with open(self.history_path) as f:
                    self.history = json.load(f)[-500:]
            except Exception:
                self.history = []

    def _save_history(self):
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.history_path, "w") as f:
            json.dump(self.history[-500:], f, indent=2)

    def add_config(self, config: Dict):
        self.configs.append(config)
        self._save_configs()

    def update_config(self, name: str, updates: Dict):
        for c in self.configs:
            if c["name"] == name:
                c.update(updates)
                self._save_configs()
                break

    def delete_config(self, name: str):
        self.configs = [c for c in self.configs if c["name"] != name]
        self._save_configs()

    def _rate_limited(self, key: str, limit_seconds: int) -> bool:
        now = datetime.now()
        if key in self._last_sent:
            if (now - self._last_sent[key]).total_seconds() < limit_seconds:
                return True
        self._last_sent[key] = now
        return False

    def _send_webhook(self, config: Dict, payload: Dict) -> bool:
        try:
            headers = {"Content-Type": "application/json"}
            if config["channel_type"] == "discord":
                # Transform for Discord
                discord_payload = {
                    "embeds": [{
                        "title": payload.get("title", "Trading Alert"),
                        "description": payload.get("message", ""),
                        "color": 16711680 if payload.get("severity") == "critical" else (16776960 if payload.get("severity") == "warning" else 65280),
                        "fields": [
                            {"name": "Ticker", "value": payload.get("ticker", "N/A"), "inline": True},
                            {"name": "Severity", "value": payload.get("severity", "info").upper(), "inline": True},
                            {"name": "Category", "value": payload.get("category", "system"), "inline": True}
                        ],
                        "timestamp": payload.get("timestamp", datetime.now().isoformat())
                    }]
                }
                resp = requests.post(config["url"], json=discord_payload, headers={"Content-Type": "application/json"}, timeout=10)
            elif config["channel_type"] == "telegram":
                telegram_payload = {
                    "chat_id": config.get("telegram_chat_id"),
                    "text": f"🚨 *{payload.get('title')}*\n{payload.get('message')}",
                    "parse_mode": "Markdown"
                }
                url = f"https://api.telegram.org/bot{config.get('telegram_bot_token')}/sendMessage"
                resp = requests.post(url, json=telegram_payload, timeout=10)
            else:
                resp = requests.post(config["url"], json=payload, headers={"Content-Type": "application/json"}, timeout=10)
            return resp.status_code < 400
        except Exception as e:
            st.error(f"Webhook error: {e}")
            return False

    def _send_email(self, config: Dict, alert: Dict) -> bool:
        try:
            msg = MIMEMultipart()
            msg["From"] = config["email_from"]
            msg["To"] = config["email_to"]
            msg["Subject"] = f"🚨 Trading Alert: {alert['title']} ({alert['ticker']})"

            body = f"""
{alert['message']}

---
Ticker: {alert['ticker']}
Severity: {alert['severity'].upper()}
Category: {alert['category']}
Time: {alert['timestamp']}
"""
            msg.attach(MIMEText(body, "plain"))

            with smtplib.SMTP(config["smtp_server"], config["smtp_port"]) as server:
                server.starttls()
                server.login(config["email_from"], config["email_password"])
                server.send_message(msg)
            return True
        except Exception:
            return False

    def send(self, alert: Dict):
        """Send alert through all enabled channels."""
        alert_key = f"{alert['category']}:{alert['ticker']}:{alert['severity']}"

        for config in self.configs:
            if not config.get("enabled", True):
                continue
            if self._rate_limited(alert_key, config.get("rate_limit_seconds", 60)):
                continue

            sent = False
            if config["channel_type"] in ("webhook", "discord") and config.get("url"):
                sent = self._send_webhook(config, alert)
            elif config["channel_type"] == "telegram" and config.get("telegram_bot_token"):
                sent = self._send_webhook(config, alert)
            elif config["channel_type"] == "email" and config.get("email_to"):
                sent = self._send_email(config, alert)

            if sent:
                alert["acknowledged"] = True

        alert["sent_at"] = datetime.now().isoformat()
        self.history.append(alert)
        self._save_history()

    def create_ready_alert(self, ticker: str, setup: str, price: float,
                          plan: Dict, verdict: str) -> Dict:
        return {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "severity": "warning" if verdict == "READY" else "info",
            "category": "ready_candidate",
            "ticker": ticker,
            "title": f"{verdict}: {ticker} - {setup}",
            "message": (
                f"{ticker} triggered {setup} setup at ${price:.2f}\n"
                f"Entry: ${plan.get('entry', 0):.2f} | Stop: ${plan.get('stop', 0):.2f} | Target: ${plan.get('target', 0):.2f}\n"
                f"Shares: {plan.get('shares', 0)} | Risk: ${plan.get('risk_dollars', 0):.2f} | R:R {plan.get('rr', 0):.2f}"
            ),
            "data": {"setup": setup, "verdict": verdict, "plan": plan}
        }

    def create_gap_alert(self, ticker: str, gap_pct: float, volume_ratio: float) -> Dict:
        return {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "severity": "critical" if abs(gap_pct) > 5 else "warning",
            "category": "gap_alert",
            "ticker": ticker,
            "title": f"Gap {gap_pct:+.1f}%: {ticker}",
            "message": f"{ticker} gapped {gap_pct:+.1f}% on {volume_ratio:.1f}x volume",
            "data": {"gap_pct": gap_pct, "volume_ratio": volume_ratio}
        }

    def create_kill_switch_alert(self, daily_pnl: float, limit: float) -> Dict:
        return {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "severity": "critical",
            "category": "kill_switch",
            "ticker": "PORTFOLIO",
            "title": "Kill Switch Triggered",
            "message": f"Daily P&L ${daily_pnl:+,.2f} exceeded limit ${limit:,.2f}. New positions blocked.",
            "data": {"daily_pnl": daily_pnl, "limit": limit}
        }

    def create_daily_summary(self, stats: Dict) -> Dict:
        return {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "severity": "info",
            "category": "daily_summary",
            "ticker": "PORTFOLIO",
            "title": f"Daily Summary - {datetime.now().strftime('%Y-%m-%d')}",
            "message": (
                f"Trades: {stats.get('trades', 0)} | "
                f"Win Rate: {stats.get('win_rate', 0):.1f}% | "
                f"P&L: ${stats.get('pnl', 0):+,.2f} | "
                f"Expectancy: ${stats.get('expectancy', 0):.2f}"
            ),
            "data": stats
        }

    def get_recent_history(self, limit: int = 50) -> List[Dict]:
        return self.history[-limit:]


# Global instance
_webhook_manager = None

def get_webhook_manager() -> 'WebhookAlertManager':
    global _webhook_manager
    if _webhook_manager is None:
        _webhook_manager = WebhookAlertManager()
    return _webhook_manager


def render_webhook_alerts(T: Dict):
    """Render the Webhook Alerts panel."""
    st.markdown("### 🔔 Webhook Alerts (Discord/Email/Telegram)")
    manager = get_webhook_manager()

    tab_config, tab_history, tab_templates, tab_test = st.tabs([
        "⚙️ Channels", "📜 History", "📝 Templates", "🧪 Test"
    ])

    with tab_config:
        st.markdown("#### Notification Channels")

        # Add new channel
        with st.expander("➕ Add Channel", expanded=False):
            c1, c2 = st.columns(2)
            with c1:
                name = st.text_input("Name", key="wh_name")
                channel_type = st.selectbox("Type", ["webhook", "discord", "telegram", "email"], key="wh_type")
                enabled = st.checkbox("Enabled", value=True, key="wh_enabled")
            with c2:
                url = st.text_input("Webhook URL", key="wh_url") if channel_type in ("webhook", "discord") else ""
                telegram_token = st.text_input("Bot Token", key="wh_telegram_token") if channel_type == "telegram" else ""
                telegram_chat = st.text_input("Chat ID", key="wh_telegram_chat") if channel_type == "telegram" else ""
                email_to = st.text_input("Email To", key="wh_email_to") if channel_type == "email" else ""
                email_from = st.text_input("Email From", key="wh_email_from") if channel_type == "email" else ""
                email_pass = st.text_input("App Password", type="password", key="wh_email_pass") if channel_type == "email" else ""
                smtp_server = st.text_input("SMTP Server", value="smtp.gmail.com", key="wh_smtp") if channel_type == "email" else ""
                smtp_port = st.number_input("SMTP Port", value=587, key="wh_smtp_port") if channel_type == "email" else 587

            if st.button("Save Channel", key="save_wh_channel"):
                config = {
                    "name": name, "enabled": enabled, "channel_type": channel_type,
                    "url": url, "telegram_bot_token": telegram_token,
                    "telegram_chat_id": telegram_chat, "email_to": email_to,
                    "email_from": email_from, "email_password": email_pass,
                    "smtp_server": smtp_server, "smtp_port": smtp_port,
                    "rate_limit_seconds": 60, "template": "default"
                }
                manager.configs.append(config)
                manager._save_configs()
                st.success(f"Channel '{name}' saved!")
                st.rerun()

        # Existing channels
        for config in manager.configs:
            with st.expander(f"{'🟢' if config['enabled'] else '🔴'} {config['name']} ({config['channel_type']})", expanded=False):
                c1, c2 = st.columns(2)
                with c1:
                    config["enabled"] = st.checkbox("Enabled", value=config["enabled"], key=f"wh_en_{config['name']}")
                    config["min_severity"] = st.selectbox("Min Severity", ["info", "warning", "critical"],
                                                          index=["info", "warning", "critical"].index(config.get("min_severity", "info")),
                                                          key=f"wh_sev_{config['name']}")
                    config["rate_limit_seconds"] = st.number_input("Rate Limit (sec)", value=config.get("rate_limit_seconds", 60), min_value=1,
                                                                  key=f"wh_rl_{config['name']}")
                with c2:
                    if config["channel_type"] in ("webhook", "discord"):
                        config["url"] = st.text_input("Webhook URL", value=config.get("url", ""), key=f"wh_url_{config['name']}")
                    elif config["channel_type"] == "telegram":
                        config["telegram_bot_token"] = st.text_input("Bot Token", value=config.get("telegram_bot_token", ""), key=f"wh_tg_token_{config['name']}")
                        config["telegram_chat_id"] = st.text_input("Chat ID", value=config.get("telegram_chat_id", ""), key=f"wh_tg_chat_{config['name']}")
                    elif config["channel_type"] == "email":
                        config["email_to"] = st.text_input("Email To", value=config.get("email_to", ""), key=f"wh_email_to_{config['name']}")
                        config["email_from"] = st.text_input("Email From", value=config.get("email_from", ""), key=f"wh_email_from_{config['name']}")
                        config["email_password"] = st.text_input("App Password", type="password", value=config.get("email_password", ""), key=f"wh_email_pass_{config['name']}")
                        config["smtp_server"] = st.text_input("SMTP Server", value=config.get("smtp_server", "smtp.gmail.com"), key=f"wh_smtp_{config['name']}")
                        config["smtp_port"] = st.number_input("SMTP Port", value=config.get("smtp_port", 587), key=f"wh_smtp_port_{config['name']}")

                c3, c4 = st.columns(2)
                with c3:
                    if st.button("💾 Save", key=f"wh_save_{config['name']}"):
                        manager._save_configs()
                        st.success("Saved!")
                with c4:
                    if st.button("🗑️ Delete", key=f"wh_del_{config['name']}"):
                        manager.configs = [c for c in manager.configs if c["name"] != config["name"]]
                        manager._save_configs()
                        st.rerun()

    with tab_history:
        st.markdown("#### Alert History")
        history = manager.history[-100:]
        if not history:
            st.info("No alerts sent yet")
        else:
            for alert in reversed(history):
                icon = "🔴" if alert["severity"] == "critical" else ("🟡" if alert["severity"] == "warning" else "🔵")
                ack = " ✅" if alert.get("acknowledged") else ""
                with st.container():
                    st.markdown(f"""
                    **{icon} {alert['timestamp']} | {alert['severity'].upper()} | {alert['category']} {ack}**
                    **{alert['title']}** ({alert['ticker']})
                    {alert['message']}
                    """)
                    if alert.get("data"):
                        with st.expander("Details"):
                            st.json(alert["data"])
                    st.divider()

    with tab_templates:
        st.markdown("#### Alert Templates")
        st.markdown("Customize alert message formats for different channels.")

        template_name = st.selectbox("Template", ["default", "compact", "detailed"], key="template_select")

        if template_name == "compact":
            st.code("""
{title}
{ticker} | {setup} | {verdict}
Entry: {entry} | Stop: {stop} | Target: {target}
Shares: {shares} | Risk: ${risk:.2f} | R:R {rr:.1f}
            """, language="text")
        elif template_name == "detailed":
            st.code("""
🚨 {title}
{message}

Plan:
- Entry: ${entry:.2f}
- Stop: ${stop:.2f} (${risk:.2f} risk)
- Target: ${target:.2f} (R:R {rr:.1f})
- Shares: {shares}
- Setup: {setup}
- Verdict: {verdict}

Time: {timestamp}
            """, language="text")
        else:
            st.code("""
🚨 {title}
{message}
Time: {timestamp}
            """, language="text")

        st.markdown("#### Template Variables")
        st.code("""
Available: {title}, {ticker}, {setup}, {verdict}, {message}
Plan: {entry}, {stop}, {target}, {shares}, {risk}, {rr}
System: {timestamp}, {severity}, {category}
            """, language="text")

    with tab_test:
        st.markdown("#### Test Notification")
        tc1, tc2 = st.columns(2)
        with tc1:
            test_ticker = st.text_input("Ticker", "AAPL", key="test_ticker")
            test_setup = st.selectbox("Setup", ["Gap-and-go Long", "ORB Long", "VWAP Fade Long"], key="test_setup")
            test_price = st.number_input("Price", value=150.0, key="test_price")
            test_verdict = st.selectbox("Verdict", ["READY", "WAIT"], key="test_verdict")
        with tc2:
            test_plan = {
                "entry": st.number_input("Entry", value=150.0, key="test_entry"),
                "stop": st.number_input("Stop", value=148.0, key="test_stop"),
                "target": st.number_input("Target", value=155.0, key="test_target"),
                "shares": st.number_input("Shares", value=100, key="test_shares"),
                "risk_dollars": st.number_input("Risk $", value=200.0, key="test_risk"),
                "rr": st.number_input("R:R", value=2.5, key="test_rr")
            }

        if st.button("🧪 Send Test Alert", key="send_test_webhook"):
            manager = get_webhook_manager()
            alert = manager.create_ready_alert(test_ticker, test_setup, test_price, test_plan, test_verdict)
            manager.send(alert)
            st.success("Test alert sent to all enabled channels!")


def render_webhook_alerts_tab(T: Dict):
    render_webhook_alerts(T)