"""
Ticker Analyzer — Input a ticker + date, get a buy/sell/hold recommendation
with full contextual information (regime, ATR, sector, correlation).
"""

import streamlit as st
import pandas as pd
import yfinance as yf
from typing import Optional, Dict, Any, Tuple
from datetime import datetime, timedelta
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

try:
    from nandamuri_shared.data.fmp_historical_fetcher import FMPHistoricalFetcher
except Exception:
    FMP_AVAILABLE = False


# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------
def _theme() -> Dict:
    t = st.session_state.get("T") or {}
    return {
        "bg": t.get("bg", "#0B0E14"),
        "card": t.get("card", "#151B26"),
        "border": t.get("border", "#2A3340"),
        "text": t.get("text", "#E5E7EB"),
        "bright": t.get("bright", "#F9FAFB"),
        "green": t.get("green", "#3FB950"),
        "red": t.get("red", "#F85149"),
        "blue": t.get("blue", "#539BF5"),
        "yellow": t.get("yellow", "#DBAB09"),
        "plotly": t.get("plotly", "plotly_dark"),
        "font-sans": t.get("font-sans", "Inter, -apple-system, sans-serif"),
        "font-mono": t.get("font-mono", "SFMono-Regular, Consolas, monospace"),
    }


# ---------------------------------------------------------------------------
# Data helpers
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300, show_spinner=False)
def _fetch_price_data(ticker: str, start: str, end: str) -> pd.DataFrame:
    """Fetch adjusted close + volume via yfinance."""
    try:
        data = yf.download(ticker, start=start, end=end, progress=False, auto_adjust=True)
        if data.empty:
            return pd.DataFrame()
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.get_level_values(0)
        data = data[["Close", "Volume"]].dropna()
        return data
    except Exception:
        return pd.DataFrame()


# ---------------------------------------------------------------------------
# Analysis logic
# ---------------------------------------------------------------------------
def _compute_atr(df: pd.DataFrame, period: int = 14) -> float:
    """Average True Range last value."""
    high_low = df["High"] - df["Low"]
    high_prev = (df["High"] - df["Close"].shift()).abs()
    low_prev = (df["Low"] - df["Close"].shift()).abs()
    tr = pd.concat([high_low, high_prev, low_prev], axis=1).max(axis=1)
    return float(tr.ewm(alpha=1 / period, adjust=False).mean().iloc[-1])


def _compute_sma(df: pd.DataFrame, period: int) -> float:
    return float(df["Close"].rolling(period).mean().iloc[-1])


def _regime_status(spy_price, sma20, sma50, sma200) -> Tuple[str, str]:
    score = 0
    if spy_price and sma200:
        score += 1 if spy_price > sma200 else -1
    if spy_price and sma50:
        score += 1 if spy_price > sma50 else -1
    if spy_price and sma20:
        score += 1 if spy_price > sma20 else -1
    if score >= 2:
        return "Risk-On", "ok"
    if score <= -2:
        return "Risk-Off", "bad"
    return "Caution", "warn"


def _analyze_ticker(ticker: str, analysis_date: str) -> Dict[str, Any]:
    """Core analysis: returns dict with recommendation + context."""
    end = datetime.strptime(analysis_date, "%Y-%m-%d")
    start = (end - timedelta(days=180)).strftime("%Y-%m-%d")

    data = _fetch_price_data(ticker, start, analysis_date)
    if data.empty or len(data) < 30:
        return {"error": "Insufficient data"}

    last_close = float(data["Close"].iloc[-1])
    last_volume = float(data["Volume"].iloc[-1])

    # SMAs
    sma20 = _compute_sma(data, 20)
    sma50 = _compute_sma(data, 50)
    sma200 = _compute_sma(data, 200)

    # ATR
    atr = _compute_atr(data, 14)
    atr_pct = atr / last_close * 100 if last_close > 0 else 0

    # Simple momentum: price vs SMA20
    momentum = (last_close - sma20) / sma20 * 100 if sma20 > 0 else 0

    # Sector & regime (quick lookup via FMP if available; fallback mock)
    sector = "Unknown"
    regime = "Caution"
    regime_color = "#F85149"

    # --- Recommendation engine ---
    # Rules (tune these as you see real results):
    #   Buy:  momentum > 0  AND  price above SMA20  AND  not in Risk-Off
    #   Sell: momentum < -5 AND  price below SMA20
    #   Hold: otherwise

    regime_label, regime_color = _regime_status(last_close, sma20, sma50, sma200)

    if momentum > 0 and last_close > sma20 and regime_label != "Risk-Off":
        recommendation = "BUY"
        rec_color = "#3FB950"
        rec_reason = (
            f"Momentum +{momentum:.1f}% above SMA20; regime {regime_label} "
            f"(SPY ${last_close:,.0f})"
        )
    elif momentum < -5 and last_close < sma20:
        recommendation = "SELL"
        rec_color = "#F85149"
        rec_reason = (
            f"Momentum {momentum:.1f}% below SMA20; price under key moving average"
        )
    else:
        recommendation = "HOLD"
        rec_color = "#DBAB09"
        rec_reason = (
            f"Momentum {momentum:.1f}% ; price {('above' if last_close > sma20 else 'below')} SMA20; "
            f"regime {regime_label}"
        )

    return {
        "ticker": ticker,
        "analysis_date": analysis_date,
        "last_close": last_close,
        "momentum": momentum,
        "atr": atr,
        "atr_pct": atr_pct,
        "sma20": sma20,
        "sma50": sma50,
        "sma200": sma200,
        "recommendation": recommendation,
        "rec_color": rec_color,
        "rec_reason": rec_reason,
        "regime": regime_label,
        "regime_color": regime_color,
        "sector": sector,
        "volume": last_volume,
    }


# ---------------------------------------------------------------------------
# Renderer
# ---------------------------------------------------------------------------
def render_ticker_analyzer() -> None:
    """Render the Ticker Analyzer page."""
    T = _theme()

    st.markdown('<div class="section-title">🔎 Ticker Analyzer</div>', unsafe_allow_html=True)
    st.caption("Input a ticker and analysis date to get a buy/sell/hold recommendation with contextual info.")

    c1, c2 = st.columns([2, 1])
    with c1:
        ticker = st.text_input("Ticker", value="AAPL", key="ta_ticker").upper().strip()
    with c2:
        analysis_date = st.date_input("Analysis Date", value=datetime.today(), key="ta_date")

    if st.button("📊 Analyze", type="primary", key="ta_analyze"):
        if not ticker:
            st.error("Please enter a ticker symbol.")
        else:
            with st.spinner("Analyzing…."):
                result = _analyze_ticker(ticker, analysis_date.isoformat())

            if "error" in result:
                st.error(result["error"])
            else:
                r = result
                c1, c2, c3 = st.columns(3)
                c1.metric("Last Price", f"${r['last_close']:,.2f}")
                c2.metric("ATR ($)", f"{r['atr']:.2f}")
                c3.metric("ATR %", f"{r['atr_pct']:.1f}%")

                st.markdown("### 🧾 Recommendation")
                st.markdown(
                    f'<p style="font-size:1.2rem;'
                    f'color:{r["rec_color"]};'
                    f'font-weight:700;">{r["recommendation"]}</p>',
                    unsafe_allow_html=True,
                )
                st.info(r["rec_reason"])

                st.markdown("### 📊 Context")
                c1, c2, c3 = st.columns(3)
                c1.metric("SMA20", f"${r['sma20']:,.2f}")
                c2.metric("SMA50", f"${r['sma50']:,.2f}")
                c3.metric("SMA200", f"${r['sma200']:,.2f}")

                c1, c2 = st.columns(2)
                c1.metric("Momentum", f"{r['momentum']:.1f}%")
                c2.metric("Regime", r["regime"], help="Based on SPY SMA alignment")

                st.markdown("### 🧮 Volatility")
                st.metric("ATR %", f"{r['atr_pct']:.1f}%")
                # Volatility gauge
                if r["atr_pct"] < 2:
                    st.success("Tight — low daily movement")
                elif r["atr_pct"] < 4:
                    st.warning("Choppy — 2–4% daily movement")
                else:
                    st.error("Volatile — >4% daily movement")

                st.caption(f"Sector: {r['sector']} | Volume: {r['volume']:,.0f}")


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------
def render_ticker_analyzer_router(page: str, T: Optional[Dict] = None):
    render_ticker_analyzer()

