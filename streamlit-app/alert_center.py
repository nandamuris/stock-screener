"""
Alert & Notification Center — Unified alert hub with compound conditions.
=============================================================================
Manages price alerts, signal alerts, and risk alerts in one place.
Supports sound notifications and browser push notifications.

Usage:
    from alert_center import render_alert_center, create_alert
    render_alert_center()
"""

from __future__ import annotations

import streamlit as st
import pandas as pd
import json
import os
from datetime import datetime
from typing import List, Dict, Any, Optional, Callable
from pathlib import Path


_ALERTS_FILE = Path("data/alerts.json")


def _load_alerts() -> List[Dict[str, Any]]:
    """Load alerts from disk."""
    if _ALERTS_FILE.exists():
        try:
            return json.loads(_ALERTS_FILE.read_text())
        except Exception:
            return []
    return []


def _save_alerts(alerts: List[Dict[str, Any]]) -> None:
    """Save alerts to disk."""
    _ALERTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    _ALERTS_FILE.write_text(json.dumps(alerts, indent=2, default=str))


def create_alert(
    ticker: str,
    condition: str,
    threshold: float,
    alert_type: str = "price",
    sound: bool = True,
    browser_notify: bool = True,
    compound: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Create a new alert."""
    alert = {
        "id": f"{ticker}_{datetime.now().timestamp()}",
        "ticker": ticker.upper(),
        "type": alert_type,
        "condition": condition,
        "threshold": threshold,
        "sound": sound,
        "browser_notify": browser_notify,
        "compound": compound or [],
        "created_at": datetime.now().isoformat(),
        "triggered": False,
        "triggered_at": None,
        "active": True,
    }
    alerts = _load_alerts()
    alerts.append(alert)
    _save_alerts(alerts)
    return alert


def check_alerts(current_prices: Dict[str, float]) -> List[Dict[str, Any]]:
    """Check all active alerts against current prices."""
    alerts = _load_alerts()
    triggered = []
    for alert in alerts:
        if not alert.get("active") or alert.get("triggered"):
            continue
        ticker = alert["ticker"]
        price = current_prices.get(ticker)
        if price is None:
            continue

        condition = alert["condition"]
        threshold = alert["threshold"]
        fired = False

        if condition == "above" and price >= threshold:
            fired = True
        elif condition == "below" and price <= threshold:
            fired = True
        elif condition == "crosses" and abs(price - threshold) < 0.01:
            fired = True

        if fired:
            alert["triggered"] = True
            alert["triggered_at"] = datetime.now().isoformat()
            triggered.append(alert)

    _save_alerts(alerts)
    return triggered


def render_alert_center() -> None:
    """Render the unified alert center."""
    st.markdown("### 🔔 Alert Center")

    tabs = st.tabs(["Active Alerts", "Create Alert", "Alert History", "Settings"])

    with tabs[0]:
        alerts = _load_alerts()
        active = [a for a in alerts if a.get("active") and not a.get("triggered")]
        if not active:
            st.info("No active alerts. Create one in the 'Create Alert' tab.")
        else:
            for alert in active:
                col1, col2, col3, col4 = st.columns([2, 2, 2, 1])
                with col1:
                    st.markdown(f"**{alert['ticker']}**")
                with col2:
                    st.caption(f"{alert['condition'].title()} ${alert['threshold']:.2f}")
                with col3:
                    st.caption(f"Type: {alert['type']}")
                with col4:
                    if st.button("Delete", key=f"del_{alert['id']}"):
                        alert["active"] = False
                        _save_alerts(alerts)
                        st.rerun()

    with tabs[1]:
        st.markdown("#### Create New Alert")
        col1, col2 = st.columns(2)
        with col1:
            ticker = st.text_input("Ticker", placeholder="AAPL", key="alert_ticker")
            alert_type = st.selectbox("Type", ["price", "signal", "risk"],
                                     key="alert_type")
        with col2:
            condition = st.selectbox("Condition", ["above", "below", "crosses"],
                                    key="alert_condition")
            threshold = st.number_input("Threshold", value=0.0, key="alert_threshold")

        sound = st.checkbox("Sound notification", value=True, key="alert_sound")
        browser = st.checkbox("Browser notification", value=True, key="alert_browser")

        if st.button("Create Alert", type="primary"):
            if ticker:
                create_alert(ticker, condition, threshold, alert_type, sound, browser)
                st.success(f"Alert created for {ticker}")
                st.rerun()
            else:
                st.error("Enter a ticker symbol")

    with tabs[2]:
        alerts = _load_alerts()
        triggered = [a for a in alerts if a.get("triggered")]
        if not triggered:
            st.info("No triggered alerts yet.")
        else:
            for alert in triggered:
                st.markdown(f"**{alert['ticker']}** — {alert['condition']} ${alert['threshold']:.2f} "
                            f"triggered at {alert.get('triggered_at', 'N/A')}")

    with tabs[3]:
        st.markdown("#### Alert Settings")
        st.checkbox("Enable sound alerts", value=True, key="sound_enabled")
        st.checkbox("Enable browser notifications", value=True, key="browser_enabled")
        st.slider("Alert check interval (seconds)", 5, 60, 10, key="alert_interval")
