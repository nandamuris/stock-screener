"""
Trading Signal Generator — Professional Trade Selection Framework
====================================================================
Generates trade signals with full contextual information and integrates
with the trade journal for expectancy tracking.

Professional traders don't take signals blindly — they verify expectancy,
manage risk, and track performance. This module provides the framework
to do exactly that.
"""

import streamlit as st
import pandas as pd
import yfinance as yf
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime, timedelta
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

from trade_journal import add_trade, get_trades, compute_expectancy, init_journal
from ticker_analyzer import _analyze_ticker, _fmt_money, _fmt_pct

# ---------------------------------------------------------------------------
# Theme & Constants
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Signal Engine
# ---------------------------------------------------------------------------

def _fetch_price_data(ticker: str, days: int = 180) -> pd.DataFrame:
    """Fetch historical price data for signal generation."""
    try:
        data = yf.download(ticker, period=f"{days}d", interval="1d",
                           progress=False, auto_adjust=True)
        if data.empty:
            return pd.DataFrame()
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.get_level_values(0)
        data = data[["Close", "Volume"]].dropna()
        return data
    except Exception:
        return pd.DataFrame()


def _compute_signals(ticker: str, analysis_date: str) -> Dict[str, Any]:
    """Core signal computation with full contextual info."""
    end = datetime.strptime(analysis_date, "%Y-%m-%d")
    start = (end - timedelta(days=180)).strftime("%Y-%m-%d")

    data = _fetch_price_data(ticker, days=180)
    if data.empty or len(data) < 50:
        return {"error": "Insufficient data"}

    last_close = float(data["Close"].iloc[-1])
    last_volume = float(data["Volume"].iloc[-1])
    last_ret = float(data["Close"].pct_change().iloc[-1])

    # SMAs
    sma20 = float(data["Close"].rolling(20).mean().iloc[-1])
    sma50 = float(data["Close"].rolling(50).mean().iloc[-1])
    sma200 = float(data["Close"].rolling(200).mean().iloc[-1])

    # ATR
    high_low = data["High"] - data["Low"]
    high_prev = (data["High"] - data["Close"].shift()).abs()
    low_prev = (data["Low"] - data["Close"].shift()).abs()
    tr = pd.concat([high_low, high_prev, low_prev], axis=1).max(axis=1)
    atr = float(tr.ewm(alpha=1/14, adjust=False).mean().iloc[-1])
    atr_pct = atr / last_close * 100 if last_close > 0 else 0

    # Momentum
    momentum = float(data["Close"].pct_change().iloc[-1] * 100)

    # Regime (quick check via SPY approximate)
    # In a full system, would call SPY analysis; using simplified rule-based
    regime = "Caution"  # simplified
    regime_color = "#F85149"

    # --- Signal Logic (Professional Rules) ---
    # Rule 1: Buy — momentum > 0 AND price above SMA20 AND not extreme volatility
    # Rule 2: Sell — momentum < -5 AND price below SMA20
    # Rule 3: Hold — otherwise

    recommendation = "HOLD"
    rec_color = "#DBAB09"
    rec_reason = ""

    if momentum > 0 and last_close > sma20 and atr_pct < 4:
        recommendation = "BUY"
        rec_color = "#3FB950"
        rec_reason = (f"Momentum +{momentum:.1f}% above SMA20; "
                      f"ATR {atr_pct:.1f}% — normal volatility; "
                      f"regime Caution")
    elif momentum < -5 and last_close < sma20:
        recommendation = "SELL"
        rec_color = "#F85149"
        rec_reason = (f"Momentum {momentum:.1f}% below SMA20; "
                      f"price under key moving average; "
                      f"ATR {atr_pct:.1f}%")
    else:
        rec_reason = (f"Momentum {momentum:.1f}% ; price {'above' if last_close > sma20 else 'below'} SMA20; "
                      f"ATR {atr_pct:.1f}% — {'normal' if atr_pct < 2 else 'choppy' if atr_pct < 4 else 'volatile'} volatility")

    return {
        "ticker": ticker,
        "analysis_date": analysis_date,
        "last_close": last_close,
        "momentum": momentum,
        "atr": atr,
        "atr_pct": atr_pct,
        "sma20": sma20,
        "sma50": float(data["Close"].rolling(50).mean().iloc[-1]),
        "sma200": float(data["Close"].rolling(200).mean().iloc[-1]),
        "recommendation": recommendation,
        "rec_color": rec_color,
        "rec_reason": rec_reason,
        "regime": regime,
        "volume": last_volume,
    }


# ---------------------------------------------------------------------------
# Signal Generator UI
# ---------------------------------------------------------------------------

def render_signal_generator() -> None:
    """Render the Trading Signal Generator page."""
    T = _theme()

    st.markdown('<div class="section-title">📡 Signal Generator</div>', unsafe_allow_html=True)
    st.caption("Generate trade signals with full contextual information. "
               "Verify expectancy in the Trade Journal before risking capital.")

    # --- Strategy Inputs ---
    st.markdown("### 📋 Strategy Parameters")

    c1, c2, c3 = st.columns(3)
    with c1:
        ticker = st.text_input("Ticker", value="AAPL", key="sg_ticker").upper().strip()
    with c2:
        analysis_date = st.date_input("Analysis Date", value=datetime.today(), key="sg_date")
    with c3:
        min_momentum = st.slider("Min Momentum %", -10, 10, 0, key="sg_momentum")
        min_volatility = st.slider("Max ATR %", 1, 10, 4, key="sg_volatility")

    if st.button("🔍 Generate Signal", type="primary", key="sg_analyze"):
        if not ticker:
            st.error("Please enter a ticker symbol.")
        else:
            with st.spinner("Analyzing…."):
                result = _analyze_ticker(ticker, analysis_date.isoformat())

            if "error" in result:
                st.error(result["error"])
            else:
                r = result

                # --- Signal Card ---
                st.markdown("### 📈 Signal Recommendation")
                st.markdown(
                    f'<p style="font-size:1.5rem;'
                    f'color:{r["rec_color"]};'
                    f'font-weight:700;'
                    f'text-align:center;">{r["recommendation"]}</p>',
                    unsafe_allow_html=True,
                )
                st.info(r["rec_reason"])

                # --- Context Card ---
                st.markdown("### 📊 Context Overview")
                c1, c2, c3 = st.columns(3)
                c1.metric("Last Price", f"${r['last_close']:,.2f}")
                c2.metric("ATR %", f"{r['atr_pct']:.1f}%")
                c3.metric("Momentum %", f"{r['momentum']:.1f}%")

                c1, c2, c3 = st.columns(3)
                c1.metric("SMA20", f"${r['sma20']:,.2f}")
                c2.metric("SMA50", f"${r['sma50']:,.2f}")
                c3.metric("SMA200", f"${r['sma200']:,.2f}")

                c1, c2 = st.columns(2)
                c1.metric("Regime", r["regime"])
                c2.metric("Volume", f"{r['volume']:,.0f}")

                # --- Volatility Gauge ---
                st.markdown("### 📉 Volatility Assessment")
                if r["atr_pct"] < 2:
                    st.success("Tight — low daily movement. Good for mean reversion strategies.")
                elif r["atr_pct"] < 4:
                    st.warning("Choppy — 2–4% daily movement. Watch for false breaks.")
                else:
                    st.error("Volatile — >4% daily movement. Reduce position size.")

                # --- Action Section ---
                st.markdown("### 🎯 Action")
                col_a, col_b, col_c = st.columns(3)

                with col_a:
                    if st.button("📝 Log Trade", type="secondary", key="sg_log"):
                        # Pre-populate with signal data
                        # Note: This requires the trade journal to be initialized
                        # and would need exit_date/price from user later
                        st.info("Use the Trade Journal (📓 tab) to log this trade with full details.")

                with col_b:
                    st.metric("Suggested R:R", "2.0", help="Minimum R:R to consider the trade")

                with col_c:
                    st.metric("Suggested Size", "1%", help="% of account risk per trade — adjust based on portfolio heat")

                # --- Journal Integration ---
                st.markdown("### 📓 Link to Trade Journal")
                st.caption("Before risking capital, verify this signal has positive expectancy. "
                          "Log past signals in the Trade Journal and compute expectancy. "
                          "Only trade signals with profit factor > 1.5 and win rate > 40%.")

    # --- Historical Context ---
    st.markdown("---")
    st.markdown("### 📜 Historical Context (Last 10 Signals)")
    # In a full system, this would query a signal log database
    st.info("Historical signal tracking available in the Trade Journal module. "
            "Log signals there to build expectancy statistics over time.")


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------

def render_signal_generator_router(*args, **kwargs):
    render_signal_generator()

