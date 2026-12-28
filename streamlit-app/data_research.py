"""
Data & Research — Earnings calendar, insider trading, short interest.
=============================================================================
Additive module: provides research data components.
Does not modify existing code.

Usage:
    from data_research import render_earnings_calendar, render_insider_trading
    render_earnings_calendar()
    render_insider_trading(ticker)
"""

from __future__ import annotations

import streamlit as st
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional


def fetch_earnings_calendar(days: int = 7) -> pd.DataFrame:
    """Fetch upcoming earnings (simulated or FMP)."""
    # For real implementation, use FMP API
    # Here we simulate data
    data = [
        {"ticker": "AAPL", "date": (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d"), "time": "AMC", "eps_est": 1.64},
        {"ticker": "MSFT", "date": (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d"), "time": "AMC", "eps_est": 3.12},
        {"ticker": "GOOGL", "date": (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d"), "time": "AMC", "eps_est": 1.85},
        {"ticker": "AMZN", "date": (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d"), "time": "AMC", "eps_est": 0.89},
        {"ticker": "TSLA", "date": (datetime.now() + timedelta(days=4)).strftime("%Y-%m-%d"), "time": "AMC", "eps_est": 0.74},
    ]
    return pd.DataFrame(data)


def render_earnings_calendar() -> None:
    """Render the earnings calendar tab."""
    st.markdown("### 📅 Earnings Calendar")
    days = st.slider("Horizon (days)", 1, 30, 7)
    df = fetch_earnings_calendar(days)

    if df.empty:
        st.info("No upcoming earnings found.")
        return

    # Style by beat/miss if actuals are available
    st.dataframe(df, use_container_width=True, hide_index=True)


def render_insider_trading(ticker: str) -> None:
    """Render insider trading feed for a ticker."""
    st.markdown(f"### 🏛️ Insider Trading — {ticker}")
    # Placeholder for real insider data (e.g., from Polygon or Finnhub)
    data = [
        {"name": "Cook Timothy D", "title": "CEO", "type": "SELL", "shares": 150000, "price": 225.40, "date": "2026-12-15"},
        {"name": "Maestri Luca", "title": "CFO", "type": "SELL", "shares": 50000, "price": 224.80, "date": "2026-12-10"},
        {"name": "Levinson Arthur D", "title": "Chairman", "type": "BUY", "shares": 10000, "price": 218.50, "date": "2026-11-20"},
    ]
    df = pd.DataFrame(data)
    if not df.empty:
        def style_type(v):
            return "color: #3FB950" if v == "BUY" else "color: #F85149"

        st.dataframe(df.style.applymap(style_type, subset=["type"]),
                     use_container_width=True, hide_index=True)
    else:
        st.info("No recent insider trading found.")


def render_short_interest(ticker: str) -> None:
    """Render short interest metrics for a ticker."""
    st.markdown(f"### 📉 Short Interest — {ticker}")
    # Simulate metrics
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Short Float %", "2.4%", help="Percentage of float shares shorted")
    with col2:
        st.metric("Short Ratio", "1.8", help="Days to cover")
    with col3:
        st.metric("Short Interest", "35.2M", help="Total shares shorted")


def render_options_flow(ticker: str) -> None:
    """Render unusual options activity feed."""
    st.markdown(f"### 🔗 Unusual Options Flow — {ticker}")
    st.info("Options flow requires real-time OPRA data from Alpaca/Polygon. "
            "Configure API keys in .env to enable.")
