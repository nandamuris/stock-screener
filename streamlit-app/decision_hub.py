"""
Decision Hub — Nandamuri Alpha Terminal
=======================================

Single-ticker trade decision support: Enter a ticker, get a BUY/SELL/HOLD
verdict with mean-reversion & breakout signal logic, 5-10% profit targets,
5% stop-loss (ATR-based), estimated hold time, and a news/sentiment pulse.

Designed to be imported by screener_dashboard_final.py.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict, field
from datetime import datetime
from typing import Any, Dict, List

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

# Optional shared helpers
try:
    from chart_drawer import render_quick_chart
    _CHART_AVAILABLE = True
except Exception:
    _CHART_AVAILABLE = False

try:
    from news_sentiment import analyze_news_df
    _NEWS_AVAILABLE = True
except Exception:
    _NEWS_AVAILABLE = False


# --------------------------------------------------------------------------- #
# Signal definitions
# --------------------------------------------------------------------------- #
SIGNAL_LABELS = {
    "BUY_MR": "Buy — Mean Reversion",
    "BUY_BO": "Buy — Breakout",
    "BUY_PB": "Buy — Pullback (Trend)",
    "SELL": "Sell / Exit",
    "HOLD": "Hold / No Action",
}


@dataclass
class DecisionReport:
    ticker: str
    signal: str
    signal_label: str
    confidence: int  # 0-100
    entry: float
    target: float
    stop: float
    risk_reward: float
    expected_hold_days: int
    profit_pct: float
    stop_pct: float
    reasons: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)
    mr_score: int = 0
    bo_score: int = 0
    sell_score: int = 0
    news_sentiment: float = 0.0
    bull_count: int = 0
    bear_count: int = 0
    atr: float = 0.0
    rsi: float = 50.0
    price_vs_200: float = 0.0  # % above/below 200 SMA
    ts: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------- #
# Data fetchers
# --------------------------------------------------------------------------- #
@st.cache_data(ttl=300, show_spinner=False)
def fetch_ohlcv(ticker: str, period: str = "1y", interval: str = "1d") -> pd.DataFrame:
    try:
        df = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=True)
        if df is None or df.empty:
            return pd.DataFrame()
        return df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=300, show_spinner=False)
def fetch_news_df(ticker: str, limit: int = 12) -> pd.DataFrame:
    try:
        t = yf.Ticker(ticker)
        news = t.news or []
        rows = []
        for item in news[:limit]:
            rows.append({
                "ticker": ticker,
                "title": item.get("title", ""),
                "publisher": item.get("publisher", ""),
                "link": item.get("link", ""),
                "published": pd.to_datetime(item.get("providerPublishTime", 0), unit="s")
                if item.get("providerPublishTime") else pd.NaT,
                "summary": (item.get("summary") or "")[:200],
            })
        return pd.DataFrame(rows)
    except Exception:
        return pd.DataFrame()


# --------------------------------------------------------------------------- #
# Indicator helpers
# --------------------------------------------------------------------------- #
def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - (100 / (1 + rs))).fillna(50)


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    hl = df["High"] - df["Low"]
    hc = (df["High"] - df["Close"].shift()).abs()
    lc = (df["Low"] - df["Close"].shift()).abs()
    tr = pd.concat([hl, hc, lc], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()

def fetch_weekly_trend(ticker: str) -> dict:
    """Weekly EMA alignment for multi-timeframe confirmation."""
    try:
        df = yf.Ticker(ticker).history(period="2y", interval="1wk", auto_adjust=True)
        if df is None or df.empty or len(df) < 20:
            return {"available": False}
        close = df["Close"]
        last = float(close.iloc[-1])
        ema20w = float(ema(close, 20).iloc[-1])
        ema50w = float(ema(close, 50).iloc[-1]) if len(df) >= 50 else float(close.rolling(len(df)).mean().iloc[-1])
        rsi_w = float(rsi(close, 14).iloc[-1])
        above_20w = last > ema20w
        above_50w = last > ema50w
        ema_stack = ema20w > ema50w
        if above_20w and above_50w and ema_stack:
            verdict = "BULLISH"
        elif (not above_20w) and (not above_50w) and (not ema_stack):
            verdict = "BEARISH"
        else:
            verdict = "MIXED"
        return {
            "available": True, "verdict": verdict, "last": round(last, 2),
            "ema20w": round(ema20w, 2), "ema50w": round(ema50w, 2),
            "rsi_w": round(rsi_w, 1), "above_20w": above_20w,
            "above_50w": above_50w, "ema_stack": ema_stack,
        }
    except Exception:
        return {"available": False}



# --------------------------------------------------------------------------- #
# Core analysis engine
# --------------------------------------------------------------------------- #
def analyze_ticker(ticker: str, profit_target_pct: float = 8.0, max_loss_pct: float = 5.0) -> DecisionReport:
    """Run full decision analysis for a single ticker."""
    ticker = ticker.upper().strip()
    df = fetch_ohlcv(ticker, period="1y", interval="1d")

    report = DecisionReport(
        ticker=ticker,
        signal="HOLD",
        signal_label=SIGNAL_LABELS["HOLD"],
        confidence=0,
        entry=0.0,
        target=0.0,
        stop=0.0,
        risk_reward=0.0,
        expected_hold_days=0,
        profit_pct=profit_target_pct,
        stop_pct=max_loss_pct,
        ts=datetime.now().strftime("%Y-%m-%d %H:%M"),
    )

    if df.empty or len(df) < 60:
        report.risks.append("Insufficient price history (need >= 60 bars).")
        return report

    close = df["Close"]
    last = float(close.iloc[-1])

    # Indicators
    rsi_series = rsi(close, 14)
    rsi_val = float(rsi_series.iloc[-1])
    atr_series = atr(df, 14)
    atr_val = float(atr_series.iloc[-1])
    if np.isnan(atr_val) or atr_val <= 0:
        atr_val = last * 0.02
    sma50 = float(close.rolling(50).mean().iloc[-1])
    sma200 = float(close.rolling(200).mean().iloc[-1]) if len(df) >= 200 else float(close.rolling(len(df)).mean().iloc[-1])
    ema20 = float(ema(close, 20).iloc[-1])
    ema50 = float(ema(close, 50).iloc[-1])
    pct_vs_200 = (last / sma200 - 1) * 100 if sma200 else 0.0
    vol_mean = df["Volume"].rolling(20).mean().iloc[-1]
    vol_ratio = float(df["Volume"].iloc[-1] / vol_mean) if vol_mean else 1.0

    # 52-week range
    hi52 = float(close.tail(252).max())
    lo52 = float(close.tail(252).min())
    pct_from_hi = (last / hi52 - 1) * 100
    pct_from_lo = (last / lo52 - 1) * 100

    report.atr = round(atr_val, 2)
    report.rsi = round(rsi_val, 1)
    report.price_vs_200 = round(pct_vs_200, 1)

    # ---- Mean Reversion signals ----
    mr_score = 0
    mr_reasons = []
    if rsi_val < 30:
        mr_score += 25
        mr_reasons.append(f"RSI oversold ({rsi_val:.0f})")
    if rsi_val < 40 and pct_from_hi < -15:
        mr_score += 15
        mr_reasons.append(f"Down {abs(pct_from_hi):.1f}% from 52-wk high")
    if last < sma50 and last > sma200 * 0.95:
        mr_score += 15
        mr_reasons.append("Price below 50-SMA but near long-term support")
    if last < ema20 * 0.97:
        mr_score += 10
        mr_reasons.append("Price stretched below 20-EMA (reversion setup)")
    if vol_ratio > 1.3 and close.iloc[-1] > close.iloc[-2]:
        mr_score += 10
        mr_reasons.append("Volume spike on up day (accumulation)")

    # ---- Breakout signals ----
    bo_score = 0
    bo_reasons = []
    if last > hi52 * 0.98:
        bo_score += 20
        bo_reasons.append("Near/above 52-week high (breakout zone)")
    if last > ema20 and ema20 > ema50:
        bo_score += 15
        bo_reasons.append("Price above rising 20/50 EMAs (trend up)")
    if vol_ratio > 1.5:
        bo_score += 20
        bo_reasons.append(f"Volume {vol_ratio:.1f}x average (breakout volume)")
    if 55 < rsi_val < 75:
        bo_score += 10
        bo_reasons.append(f"RSI in momentum zone ({rsi_val:.0f})")
    if last > sma50 and sma50 > sma200:
        bo_score += 15
        bo_reasons.append("Price above 50 & 200 SMA (bullish structure)")
    if pct_vs_200 > 0:
        bo_score += 5
        bo_reasons.append(f"{pct_vs_200:+.1f}% above 200-SMA")

    # ---- Pullback-in-uptrend (Buy the dip in a trend) ----
    pb_score = 0
    pb_reasons = []
    if pct_vs_200 > 0:
        pb_score += 15
        pb_reasons.append(f"Uptrend intact: {pct_vs_200:+.1f}% above 200-SMA")
    if last < ema20 * 1.02 and last > ema20 * 0.95:
        pb_score += 20
        pb_reasons.append("Price pulled back to 20-EMA zone (buy zone)")
    if 30 < rsi_val < 50:
        pb_score += 15
        pb_reasons.append(f"RSI in pullback zone ({rsi_val:.0f}) — not overbought")
    if last > sma50:
        pb_score += 10
        pb_reasons.append("Price above 50-SMA (trend support holds)")
    if sma50 > sma200:
        pb_score += 10
        pb_reasons.append("50-SMA above 200-SMA (golden cross structure)")
    if ema20 > ema50:
        pb_score += 5
        pb_reasons.append("20-EMA above 50-EMA (short-term trend up)")
    if vol_ratio < 1.2:
        pb_score += 5
        pb_reasons.append("Low volume on pullback (healthy — no panic selling)")

    # ---- News sentiment ----
    sentiment = 0.0
    bull_n = bear_n = 0
    if _NEWS_AVAILABLE:
        ndf = fetch_news_df(ticker, limit=12)
        if not ndf.empty:
            try:
                scored = analyze_news_df(ndf)
                sentiment = float(scored["score"].mean())
                bull_n = int((scored["label"] == "Bullish").sum())
                bear_n = int((scored["label"] == "Bearish").sum())
                if sentiment > 0.15:
                    bo_score += 8
                    mr_reasons.append(f"News sentiment bullish ({sentiment:+.2f})")
                elif sentiment < -0.15:
                    bo_score -= 8
                    report.risks.append(f"News sentiment bearish ({sentiment:+.2f})")
            except Exception:
                pass
    report.news_sentiment = round(sentiment, 2)
    report.bull_count = bull_n
    report.bear_count = bear_n

    # ---- Decide ----
    # Thresholds: breakout >= 40, mean reversion >= 35.
    # Lower these if you want more signals; raise them if you want only the best setups.
    report.mr_score = mr_score
    report.bo_score = bo_score

    if bo_score >= 40 and bo_score >= mr_score:
        report.signal = "BUY_BO"
        report.signal_label = SIGNAL_LABELS["BUY_BO"]
        report.confidence = min(95, bo_score)
        report.reasons = list(dict.fromkeys(bo_reasons + mr_reasons))
    elif pb_score >= 40 and pb_score >= mr_score:
        report.signal = "BUY_PB"
        report.signal_label = SIGNAL_LABELS["BUY_PB"]
        report.confidence = min(95, pb_score)
        report.reasons = list(dict.fromkeys(pb_reasons + mr_reasons))
    elif mr_score >= 35:
        report.signal = "BUY_MR"
        report.signal_label = SIGNAL_LABELS["BUY_MR"]
        report.confidence = min(95, mr_score)
        report.reasons = list(dict.fromkeys(mr_reasons + bo_reasons))
    else:
        # Sell / exit conditions
        sell_reasons = []
        sell_score = 0
        if rsi_val > 75:
            sell_score += 25
            sell_reasons.append(f"RSI overbought ({rsi_val:.0f})")
        if pct_from_hi > -2 and vol_ratio < 0.8:
            sell_score += 15
            sell_reasons.append("Near highs on low volume (exhaustion)")
        if last < sma50 and sma50 < sma200:
            sell_score += 20
            sell_reasons.append("Price below declining 50/200 SMAs (downtrend)")
        if sentiment < -0.25:
            sell_score += 15
            sell_reasons.append("Negative news sentiment")
        report.sell_score = sell_score
        if sell_score >= 35:
            report.signal = "SELL"
            report.signal_label = SIGNAL_LABELS["SELL"]
            report.confidence = min(90, sell_score)
            report.reasons = sell_reasons
        else:
            report.signal = "HOLD"
            report.signal_label = SIGNAL_LABELS["HOLD"]
            report.confidence = max(20, 100 - max(mr_score, bo_score, sell_score))
            report.reasons = [
                "No clear edge — wait for better setup",
                f"Mean-reversion score {mr_score}/100, Breakout score {bo_score}/100",
            ]

    # ---- Risk management / targets ----
    if report.signal.startswith("BUY"):
        stop_distance = max(atr_val * 1.5, last * (max_loss_pct / 100.0))
        report.stop = round(last - stop_distance, 2)
        report.entry = round(last, 2)
        report.target = round(last * (1 + profit_target_pct / 100.0), 2)
        risk = last - report.stop
        reward = report.target - last
        report.risk_reward = round(reward / risk, 2) if risk > 0 else 0.0
        daily_move = atr_val if atr_val > 0 else last * 0.015
        days = int(np.ceil((report.target - last) / daily_move)) if daily_move > 0 else 7
        report.expected_hold_days = max(2, min(days, 30))
        if atr_val / last > 0.04:
            report.risks.append(f"High volatility (ATR {atr_val/last*100:.1f}% of price) — size smaller")
        if vol_ratio < 0.7:
            report.risks.append("Below-average volume — confirm with volume on entry")
        if sentiment < -0.1:
            report.risks.append("Mixed/negative news — wait for catalyst confirmation")
    elif report.signal == "SELL":
        report.entry = round(last, 2)
        report.stop = round(last * (1 - max_loss_pct / 100.0), 2)
        report.target = round(last * (1 - profit_target_pct / 100.0), 2)
        report.expected_hold_days = 0
        report.risk_reward = 0.0
    else:
        report.entry = round(last, 2)
        report.stop = round(last * (1 - max_loss_pct / 100.0), 2)
        report.target = round(last * (1 + profit_target_pct / 100.0), 2)
        report.expected_hold_days = 0
        report.risk_reward = round(profit_target_pct / max_loss_pct, 2)

    if not report.risks:
        report.risks.append("No major red flags detected — standard position sizing applies")

    # Append context
    extra = [
        f"RSI {rsi_val:.0f} | ATR ${atr_val:.2f} | Vol {vol_ratio:.1f}x avg",
        f"52-wk: {pct_from_hi:+.1f}% from high, {pct_from_lo:+.1f}% from low",
        f"vs 200-SMA: {pct_vs_200:+.1f}%",
    ]
    for e in extra:
        if e not in report.reasons:
            report.reasons.append(e)

    return report


# --------------------------------------------------------------------------- #
# Rendering helpers
# --------------------------------------------------------------------------- #
def render_signal_card(report: DecisionReport) -> None:
    color = {"BUY_MR": "#3fb950", "BUY_BO": "#58a6ff", "BUY_PB": "#a5a5ff", "SELL": "#f85149", "HOLD": "#8b949e"}[report.signal]
    icon = {"BUY_MR": "🟢", "BUY_BO": "🔵", "BUY_PB": "🟡", "SELL": "🔴", "HOLD": "⚪"}[report.signal]
    st.markdown(
        f"""
        <div style="background:var(--t-card);border:2px solid {color};border-radius:12px;padding:18px;margin:8px 0;">
            <div style="display:flex;justify-content:space-between;align-items:center;">
                <div>
                    <div style="font-size:0.7rem;color:var(--t-text);text-transform:uppercase;letter-spacing:1px;">Decision</div>
                    <div style="font-size:1.6rem;font-weight:800;color:{color};">{icon} {report.signal_label}</div>
                </div>
                <div style="text-align:right;">
                    <div style="font-size:0.7rem;color:var(--t-text);">Confidence</div>
                    <div style="font-size:1.6rem;font-weight:800;color:var(--t-bright);">{report.confidence}%</div>
                </div>
            </div>
            <div style="margin-top:12px;display:grid;grid-template-columns:repeat(4,1fr);gap:8px;">
                <div style="background:rgba(0,0,0,0.2);padding:8px;border-radius:6px;text-align:center;">
                    <div style="font-size:0.6rem;color:var(--t-text);">ENTRY</div>
                    <div style="font-weight:700;color:var(--t-bright);">${report.entry:,.2f}</div>
                </div>
                <div style="background:rgba(0,0,0,0.2);padding:8px;border-radius:6px;text-align:center;">
                    <div style="font-size:0.6rem;color:var(--t-text);">TARGET (+{report.profit_pct:.0f}%)</div>
                    <div style="font-weight:700;color:#3fb950;">${report.target:,.2f}</div>
                </div>
                <div style="background:rgba(0,0,0,0.2);padding:8px;border-radius:6px;text-align:center;">
                    <div style="font-size:0.6rem;color:var(--t-text);">STOP (-{report.stop_pct:.0f}%)</div>
                    <div style="font-weight:700;color:#f85149;">${report.stop:,.2f}</div>
                </div>
                <div style="background:rgba(0,0,0,0.2);padding:8px;border-radius:6px;text-align:center;">
                    <div style="font-size:0.6rem;color:var(--t-text);">R:R</div>
                    <div style="font-weight:700;color:var(--t-bright);">{report.risk_reward:.2f}</div>
                </div>
            </div>
            <div style="margin-top:10px;font-size:0.75rem;color:var(--t-text);">
                Est. hold: <b>{report.expected_hold_days} days</b> &nbsp;|&nbsp; ATR ${report.atr:.2f} &nbsp;|&nbsp;
                News sentiment: <b style="color:{'#3fb950' if report.news_sentiment>0 else '#f85149' if report.news_sentiment<0 else '#8b949e'};">{report.news_sentiment:+.2f}</b>
                ({report.bull_count} bullish / {report.bear_count} bearish)
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_reasons(report: DecisionReport) -> None:
    st.markdown("**Why this signal:**")
    for r in report.reasons:
        st.markdown(f"- {r}")
    if report.risks:
        st.markdown("**Risks to watch:**")
        for r in report.risks:
            st.markdown(f"- ⚠️ {r}")


def render_mini_chart(ticker: str, report: DecisionReport) -> None:
    df = fetch_ohlcv(ticker, period="3mo", interval="1d")
    if df.empty:
        st.info("No chart data available.")
        return
    try:
        if _CHART_AVAILABLE:
            fig = render_quick_chart(df, ticker, height=420, ema_periods=[9, 20, 50])
        else:
            fig = None
    except Exception as e:
        fig = None

    if fig is None:
        # Robust fallback: plain candlestick + moving averages
        try:
            fig = go.Figure()
            fig.add_trace(go.Candlestick(
                x=df.index, open=df["Open"], high=df["High"],
                low=df["Low"], close=df["Close"], name=ticker,
            ))
            fig.add_trace(go.Scatter(x=df.index, y=ema(df["Close"], 20),
                                     name="EMA20", line=dict(width=1)))
            fig.add_trace(go.Scatter(x=df.index, y=ema(df["Close"], 50),
                                     name="EMA50", line=dict(width=1)))
            fig.update_layout(template="plotly_dark", height=420,
                              xaxis_rangeslider_visible=False)
        except Exception as e2:
            st.warning(f"Chart unavailable: {e2}")
            return
    for price, color, name in [(report.entry, "#ffffff", "Entry"), (report.target, "#3fb950", "Target"), (report.stop, "#f85149", "Stop")]:
        fig.add_hline(y=price, line_dash="dash", line_color=color, annotation_text=name, annotation_position="right")
    st.plotly_chart(fig, use_container_width=True, key=f"dh_chart_{ticker}")


def render_news_block(ticker: str) -> None:
    ndf = fetch_news_df(ticker, limit=10)
    if ndf.empty:
        st.info("No recent news found.")
        return
    if _NEWS_AVAILABLE:
        try:
            ndf = analyze_news_df(ndf)
        except Exception:
            pass
    for _, row in ndf.head(10).iterrows():
        lab = row.get("label", "Neutral") if "label" in ndf.columns else "Neutral"
        col = {"Bullish": "#3fb950", "Bearish": "#f85149", "Neutral": "#8b949e"}.get(lab, "#8b949e")
        pub_str = row["published"].strftime("%m/%d %H:%M") if pd.notna(row.get("published")) else ""
        st.markdown(
            f"""
            <div style="background:var(--t-card);border:1px solid var(--t-border);border-left:3px solid {col};
                        padding:8px;margin-bottom:6px;border-radius:4px;">
                <div style="display:flex;justify-content:space-between;font-size:0.65rem;">
                    <span style="color:{col};font-weight:700;">{lab}</span>
                    <span style="color:var(--t-text);">{pub_str}</span>
                </div>
                <div style="font-weight:600;color:var(--t-bright);margin-top:2px;font-size:0.85rem;">{row['title']}</div>
                <div style="font-size:0.65rem;color:var(--t-text);margin-top:2px;">{row.get('publisher','')}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


# --------------------------------------------------------------------------- #
# Main render
# --------------------------------------------------------------------------- #
def render_trend_alignment(report: DecisionReport) -> None:
    st.markdown("**🌍 Multi-timeframe alignment (Weekly vs Daily)**")
    wk = fetch_weekly_trend(report.ticker)
    if not wk.get("available"):
        st.caption("Weekly data unavailable for this ticker.")
        return
    verdict = wk["verdict"]
    icon = {"BULLISH": "🟢", "BEARISH": "🔴", "MIXED": "🟡"}[verdict]
    verdict_color = {"BULLISH": "#3fb950", "BEARISH": "#f85149", "MIXED": "#d29922"}[verdict]
    st.markdown(
        f"""
        <div style="background:var(--t-card);border:1px solid var(--t-border);border-radius:8px;padding:12px;margin:8px 0;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                <div style="font-weight:700;color:var(--t-bright);">Weekly trend: {icon} {verdict}</div>
                <div style="font-size:0.7rem;color:var(--t-text);">Weekly RSI {wk['rsi_w']:.0f}</div>
            </div>
            <div style="display:flex;gap:16px;font-size:0.8rem;color:var(--t-text);">
                <div>Price: <b>${wk['last']:,.2f}</b></div>
                <div>20-EMA: ${wk['ema20w']:,.2f}</div>
                <div>50-EMA: ${wk['ema50w']:,.2f}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    daily_buy = report.signal.startswith("BUY")
    if verdict == "BULLISH" and daily_buy:
        st.markdown("✅ **Aligned** — weekly bullish, daily pullback in uptrend. Strongest setup.")
    elif verdict == "BEARISH" and daily_buy:
        st.markdown("⚠️ **Counter-trend** — buying against the weekly trend. Consider half size or skip.")
    elif verdict == "BULLISH" and not daily_buy:
        st.caption("Weekly bullish but no daily signal — watch for pullback entry.")
    elif verdict == "BEARISH" and not daily_buy:
        st.caption("Both bearish — avoid longs, look for short/exit setups.")
    else:
        st.caption("Mixed weekly trend — stand aside or trade with reduced risk.")


def render_correlation_check(ticker: str) -> None:
    st.markdown("**🔗 Correlation & concentration check**")
    st.caption("How correlated is this ticker with its peers? High correlation means one big bet, not diversification.")
    try:
        tickers = ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META"]
        other = [t for t in tickers if t.upper() != ticker.upper()]
        cols = [ticker.upper()] + other
        px = yf.download(cols, period="1y", auto_adjust=True, progress=False)["Close"]
        if px is None or px.empty:
            st.caption("Correlation data unavailable.")
            return
        corr = px.corr()
        if ticker.upper() not in corr.index:
            st.caption("Correlation data unavailable.")
            return
        peer_corr = corr.loc[ticker.upper(), other].dropna()
        if peer_corr.empty:
            st.caption("Not enough peer data.")
            return
        avg_corr = float(peer_corr.mean())
        highest = peer_corr.idxmax()
        high_val = float(peer_corr.max())
        if avg_corr >= 0.7:
            risk = "🔴 High concentration — these names move together. One trade, not several."
            risk_color = "#f85149"
        elif avg_corr >= 0.5:
            risk = "🟡 Moderate — some diversification but still correlated."
            risk_color = "#d29922"
        else:
            risk = "🟢 Lower correlation — more genuine diversification."
            risk_color = "#3fb950"
        st.markdown(
            f"""
            <div style="background:var(--t-card);border:1px solid var(--t-border);border-radius:8px;padding:12px;margin:8px 0;">
                <div style="font-size:0.85rem;color:var(--t-text);">
                    Avg correlation with tech peers: <b>{avg_corr:.2f}</b><br>
                    Most correlated: <b>{highest}</b> ({high_val:.2f})<br>
                </div>
                <div style="font-size:0.85rem;color:{risk_color};margin-top:6px;">{risk}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    except Exception:
        st.caption("Correlation check unavailable.")


def render_trailing_stop_guide(report: DecisionReport) -> None:
    st.markdown("**🐍 Trailing stop & exit plan**")
    st.caption("Suggested exit management once the trade is in profit (not for the initial stop).")
    atr = report.atr
    if atr <= 0:
        atr = (report.entry - report.stop)
    trail_dist = atr * 2
    risk_per_share = report.entry - report.stop if report.entry > report.stop else (report.entry - report.stop)
    at_1r = report.entry + (report.entry - report.stop) * 1.0 if report.entry > report.stop else report.entry * 1.08
    at_2r = report.entry + (report.entry - report.stop) * 2.0 if report.entry > report.stop else report.entry * 1.16
    st.markdown(
        f"""
        <div style="background:var(--t-card);border:1px solid var(--t-border);border-radius:8px;padding:12px;margin:8px 0;">
            <div style="font-size:0.85rem;color:var(--t-text);line-height:1.7;">
                • Initial stop: <b style="color:#f85149;">${report.stop:,.2f}</b> (fixed, 1R = ${risk_per_share:,.2f})<br>
                • Break-even stop: move to <b>${report.entry:,.2f}</b> when price reaches <b>${at_1r:,.2f}</b> (1R)<br>
                • Trail at 2× ATR (${trail_dist:,.2f}) once above 1R<br>
                • Target: <b style="color:#3fb950;">${report.target:,.2f}</b> (+{report.profit_pct:.0f}%)<br>
                • Suggested: take 50% at 1R, move stop to break-even, trail the rest<br>
                • 2R level (for reference): ${at_2r:,.2f}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_decision_hub(df: Optional[pd.DataFrame] = None, T: Any = None) -> None:
    st.markdown('<div class="section-title">🎯 Decision Hub — Trade Analyzer</div>', unsafe_allow_html=True)
    st.caption("Enter any ticker. Get a BUY / SELL / HOLD verdict with targets, stop-loss, hold time, mini-chart, and news pulse.")

    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        ticker_input = st.text_input("Ticker", value="", placeholder="e.g. AAPL, NVDA, TSLA", key="dh_ticker").upper().strip()
    with c2:
        profit_target = st.number_input("Profit target %", min_value=3.0, max_value=25.0, value=8.0, step=0.5, key="dh_profit")
    with c3:
        max_loss = st.number_input("Max loss %", min_value=1.0, max_value=15.0, value=5.0, step=0.5, key="dh_loss")

    if not ticker_input:
        st.info("👆 Enter a ticker above to run the analysis.")
        return

    with st.spinner(f"Analyzing {ticker_input}..."):
        report = analyze_ticker(ticker_input, profit_target_pct=profit_target, max_loss_pct=max_loss)

    render_signal_card(report)
    st.divider()

    left, right = st.columns([1, 1])
    with left:
        render_reasons(report)
    with right:
        st.markdown("**Mini Chart**")
        render_mini_chart(ticker_input, report)

    st.divider()
    st.markdown("**Recent News & Sentiment**")
    render_news_block(ticker_input)

    # ----------------------------------------------------------------------- #
    # Trade-off / risk disclosure (collapsible, shown on every analysis)
    # ----------------------------------------------------------------------- #
    with st.expander("⚖️ Trade-offs & risk check — read before acting", expanded=False):
        r = report.risk_reward if report.risk_reward > 0 else (profit_target / max_loss)
        be_win = round(100 * max_loss / (profit_target + max_loss), 1)
        st.markdown(
            f"""
            <div style="background:rgba(248,81,73,0.08);border:1px solid rgba(248,81,73,0.3);
                        border-radius:8px;padding:14px;margin:10px 0;">
                <div style="font-weight:700;color:#f85149;margin-bottom:8px;">What these numbers really mean</div>
                <div style="font-size:0.8rem;color:var(--t-text);line-height:1.5;">
                    <b>• Break-even win rate ~{be_win}%</b> — With a {profit_target:.0f}% target and {max_loss:.0f}% stop, your reward-to-risk is
                    ~{r:.2f}:1. You only need to win about {be_win}% of trades to break even <i>before</i> slippage and fees. That sounds easy,
                    but real-world fill slippage on entries/exits erodes that edge fast.<br>
                    <b>• HOLD is a decision, not a failure</b> — If both scores sit at 20–40, the edge is thin. Forcing those trades turns
                    the system into a coin-flip machine that bleeds on commissions.<br>
                    <b>• Confidence is not a guarantee</b> — 80% confidence still means a 1-in-5 chance the trade hits the stop. Size every
                    position so a {max_loss:.0f}% stop equals only ~1–2% of your account.<br>
                    <b>• Gap risk through the stop</b> — The stop is a fixed price. If a stock gaps down overnight through your stop, you can
                    lose more than {max_loss:.0f}%. Never risk more than you're willing to lose on a single name.<br>
                    <b>• News is a screen, not a catalyst</b> — Headline sentiment is scored from public articles that may be hours old. If the
                    sentiment conflicts with the price action, let price win and skip the trade.<br>
                    <b>• Mean reversion can keep reverting</b> — A stock can stay "oversold" for weeks in a downtrend. Don't catch falling knives
                    on RSI < 30 alone; wait for a volume spike or a close back above the 20-EMA.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ----------------------------------------------------------------------- #
    # Score breakdown (why HOLD? which conditions fired?)
    # ----------------------------------------------------------------------- #
    with st.expander("🔍 Score breakdown — why this signal?", expanded=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            st.metric("Mean-reversion score", f"{report.mr_score}/100")
        with c2:
            st.metric("Breakout score", f"{report.bo_score}/100")
        with c3:
            st.metric("Sell/exit score", f"{report.sell_score}/100")
        st.caption("BUY fires when breakout ≥ 40 or mean-reversion ≥ 35. Sell fires at ≥ 35.")
        st.markdown("**Conditions that fired:**")
        for r in report.reasons:
            st.markdown(f"- ✅ {r}")
        if report.risks:
            st.markdown("**Risk flags:**")
            for r in report.risks:
                st.markdown(f"- ⚠️ {r}")

    # ----------------------------------------------------------------------- #
    # Multi-timeframe alignment (weekly vs daily)
    # ----------------------------------------------------------------------- #
    render_trend_alignment(report)

    # ----------------------------------------------------------------------- #
    # Correlation & concentration check
    # ----------------------------------------------------------------------- #
    render_correlation_check(ticker_input)

    # ----------------------------------------------------------------------- #
    # Trailing stop / exit management guide
    # ----------------------------------------------------------------------- #
    if report.signal.startswith("BUY"):
        render_trailing_stop_guide(report)

    # Persist last analysis
    st.session_state["last_decision_report"] = report.to_dict()

    # --------------------------------------------------------------------- #
    # ----------------------------------------------------------------------- #
    # Historical backtest
    # ----------------------------------------------------------------------- #
    with st.expander("📊 Historical Backtest — does this signal actually work?", expanded=False):
        bt_years = st.slider("Years of history", min_value=1, max_value=3, value=2, key="dh_bt_years")
        bt_result = render_backtest(ticker_input, years=bt_years, profit_target_pct=profit_target, max_loss_pct=max_loss_loss) if False else render_backtest(ticker_input, years=bt_years, profit_target_pct=profit_target, max_loss_pct=max_loss)
        st.session_state["dh_backtest_result"] = bt_result
        if bt_result is not None:
            render_trade_off_gate(bt_result, ticker_input)


    # Pre-trade readiness check — gates the Confirm Trade button
    # --------------------------------------------------------------------- #
    st.divider()
    st.markdown("**⚖️ Trade Readiness Check — all must pass before you place this trade**")

    risk_reward_display = report.risk_reward if report.risk_reward > 0 else (profit_target / max_loss)
    risk_per_share = report.entry - report.stop if report.entry > report.stop else 0.0

    # Account sizing inputs
    acct_c1, acct_c2, acct_c3 = st.columns([2, 1, 1])
    with acct_c1:
        account_value = st.number_input(
            "Account value ($)",
            min_value=0.0,
            value=100000.0,
            step=10000.0,
            key="dh_account_value",
            help="Total account equity. Used to calculate position size.",
        )
    with acct_c2:
        risk_pct = st.number_input(
            "Risk per trade (%)",
            min_value=0.1,
            max_value=3.0,
            value=1.0,
            step=0.1,
            key="dh_position_risk_pct",
            help="How much of your account you lose if the stop hits.",
        )
    with acct_c3:
        st.markdown("<br>", unsafe_allow_html=True)
        calc_shares = st.button("Calculate shares", key="dh_calc_shares")

    # Auto-compute position size
    risk_dollars = account_value * (risk_pct / 100.0) if account_value else 0.0
    shares = int(risk_dollars / risk_per_share) if risk_per_share > 0 else 0
    position_value = shares * report.entry if shares > 0 else 0.0
    actual_risk = shares * risk_per_share if shares > 0 else 0.0
    actual_risk_pct = (actual_risk / account_value * 100.0) if account_value else 0.0

    st.markdown(
        f"""
        <div style="background:var(--t-card);border:1px solid var(--t-border);border-radius:8px;padding:12px;margin:8px 0;">
            <div style="font-weight:700;color:var(--t-bright);margin-bottom:6px;">Position size calculator</div>
            <div style="font-size:0.85rem;color:var(--t-text);line-height:1.6;">
                • Risk per share: <b style="color:#f85149;">${risk_per_share:.2f}</b> (entry ${report.entry:.2f} − stop ${report.stop:.2f})<br>
                • Risk dollars: <b>${risk_dollars:,.2f}</b> ({risk_pct:.1f}% of ${account_value:,.0f})<br>
                • Shares to buy: <b style="color:#3fb950;">{shares:,}</b><br>
                • Position value: <b>${position_value:,.2f}</b><br>
                • Actual risk: <b style="color:#f85149;">${actual_risk:,.2f}</b> ({actual_risk_pct:.2f}% of account)<br>
                • If stop hits: you lose <b>${actual_risk:,.2f}</b> — and nothing more.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    ready_checks = {}

    c1, c2 = st.columns(2)
    with c1:
        ready_checks["confidence"] = st.checkbox(
            f"Confidence ≥ 70% (current: {report.confidence}%)",
            value=(report.confidence >= 70),
            disabled=True,
            key="dh_check_conf",
        )
        ready_checks["risk_reward"] = st.checkbox(
            f"R:R ≥ 1.5 (current: {risk_reward_display:.2f})",
            value=(risk_reward_display >= 1.5),
            disabled=True,
            key="dh_check_rr",
        )
        ready_checks["not_into_earnings"] = st.checkbox(
            "Not trading into earnings / Fed / CPI this week",
            value=False,
            key="dh_check_events",
            help="If there's a scheduled event for this ticker soon, skip the trade.",
        )
    with c2:
        ready_checks["stop_defined"] = st.checkbox(
            f"Stop price set at ${report.stop:.2f} (-{max_loss:.0f}%)",
            value=True,
            disabled=True,
            key="dh_check_stop",
        )
        position_ok = (
            shares > 0
            and 0.5 <= actual_risk_pct <= 2.0
        )
        ready_checks["position_size"] = st.checkbox(
            f"Position sized ({shares:,} shares = risk {actual_risk_pct:.2f}% of account)",
            value=position_ok,
            disabled=True,
            key="dh_check_size",
            help="Calculated from your account value and risk %. Auto-checks when shares are within 0.5–2% risk.",
        )
        ready_checks["daily_loss_limit"] = st.checkbox(
            "Today's loss limit not already hit (2% of account)",
            value=False,
            key="dh_check_daily",
            help="If you're down 2% today, stop trading and come back tomorrow.",
        )

    # Backtest gate: must pass to allow Confirm Trade
    bt_gate_pass = None
    bt_result = st.session_state.get("dh_backtest_result")
    if bt_result is not None:
        _s = bt_result["summary"]
        _weak = _s["win_rate"] < 40 or _s["profit_factor"] < 1.3
        bt_gate_pass = not _weak

    ready_checks["backtest_gate"] = st.checkbox(
        f"Backtest gate passed (win rate ≥ 40% AND profit factor ≥ 1.3)" +
        (f" — current: {_s['win_rate']}% / {_s['profit_factor']:.2f}" if bt_result is not None else " — run backtest above"),
        value=(bt_gate_pass if bt_gate_pass is not None else False),
        disabled=True,
        key="dh_check_bt",
        help="Run the Historical Backtest expander first. If win rate < 40% or profit factor < 1.3, this fails.",
    )

    all_ready = (
        report.confidence >= 70
        and risk_reward_display >= 1.5
        and bt_gate_pass is not None
        and bt_gate_pass
        and all(ready_checks.values())
    )

    # --------------------------------------------------------------------- #
    # Confirm Trade → pipe into Order Panel
    # --------------------------------------------------------------------- #
    if report.signal.startswith("BUY"):
        st.divider()
        st.markdown("**Ready to trade?**")
        try:
            from order_panel import render_order_panel
            _order_ok = True
        except Exception:
            _order_ok = False

        if st.button(
            "✅ Confirm Trade → Open Order Panel",
            key="dh_confirm",
            type="primary",
            disabled=not all_ready,
            help=("All readiness checks must pass before confirming."
                  if not all_ready else None),
        ):
            st.session_state["dh_trade_ticker"] = report.ticker
            st.session_state["dh_trade_side"] = "BUY"
            st.session_state["dh_trade_entry"] = report.entry
            st.session_state["dh_trade_stop"] = report.stop
            st.session_state["dh_trade_target"] = report.target
            st.session_state["dh_trade_shares"] = shares
            st.session_state["dh_trade_account_value"] = account_value
            st.session_state["dh_trade_risk_pct"] = risk_pct
            st.success(
                f"Trade queued: BUY {report.ticker} @ ${report.entry:.2f}, "
                f"stop ${report.stop:.2f}, target ${report.target:.2f}, "
                f"{shares:,} shares, risk ${actual_risk:,.2f} ({actual_risk_pct:.2f}%)"
            )
            st.info("Go to the **Order Panel** tab to review and execute.")
        if _order_ok:
            with st.expander("Preview order panel (risk-based sizing)", expanded=False):
                render_order_panel(
                    ticker=report.ticker,
                    side="BUY",
                    entry_price=report.entry,
                    stop_price=report.stop,
                    target_price=report.target,
                    key_prefix="dh",
                )



# Backtest section to be inserted into decision_hub.py before render_decision_hub

def _score_bar(df, idx, profit_target_pct, max_loss_pct):
    """Evaluate signal at bar idx (0-based, inclusive). Returns dict with signal info or None."""
    if idx < 60:
        return None
    sub = df.iloc[:idx+1]
    close = sub["Close"]
    last = float(close.iloc[-1])
    rsi_series = rsi(close, 14)
    rsi_val = float(rsi_series.iloc[-1])
    atr_series = atr(sub, 14)
    atr_val = float(atr_series.iloc[-1])
    if np.isnan(atr_val) or atr_val <= 0:
        atr_val = last * 0.02
    sma50 = float(close.rolling(50).mean().iloc[-1])
    sma200 = float(close.rolling(200).mean().iloc[-1]) if len(sub) >= 200 else float(close.rolling(len(sub)).mean().iloc[-1])
    ema20 = float(ema(close, 20).iloc[-1])
    ema50 = float(ema(close, 50).iloc[-1])
    pct_vs_200 = (last / sma200 - 1) * 100 if sma200 else 0.0
    vol_mean = sub["Volume"].rolling(20).mean().iloc[-1]
    vol_ratio = float(sub["Volume"].iloc[-1] / vol_mean) if vol_mean else 1.0
    hi52 = float(close.tail(252).max())
    pct_from_hi = (last / hi52 - 1) * 100

    mr_score = 0
    if rsi_val < 30: mr_score += 25
    if rsi_val < 40 and pct_from_hi < -15: mr_score += 15
    if last < sma50 and last > sma200 * 0.95: mr_score += 15
    if last < ema20 * 0.97: mr_score += 10
    if vol_ratio > 1.3 and close.iloc[-1] > close.iloc[-2]: mr_score += 10

    bo_score = 0
    if last > hi52 * 0.98: bo_score += 20
    if last > ema20 and ema20 > ema50: bo_score += 15
    if vol_ratio > 1.5: bo_score += 20
    if 55 < rsi_val < 75: bo_score += 10
    if last > sma50 and sma50 > sma200: bo_score += 15
    if pct_vs_200 > 0: bo_score += 5

    pb_score = 0
    if pct_vs_200 > 0: pb_score += 15
    if last < ema20 * 1.02 and last > ema20 * 0.95: pb_score += 20
    if 30 < rsi_val < 50: pb_score += 15
    if last > sma50: pb_score += 10
    if sma50 > sma200: pb_score += 10
    if ema20 > ema50: pb_score += 5
    if vol_ratio < 1.2: pb_score += 5

    sell_score = 0
    if rsi_val > 75: sell_score += 25
    if pct_from_hi > -2 and vol_ratio < 0.8: sell_score += 15
    if last < sma50 and sma50 < sma200: sell_score += 20

    # Decide
    signal = "HOLD"
    if bo_score >= 40 and bo_score >= mr_score and bo_score >= pb_score:
        signal = "BUY_BO"
    elif pb_score >= 40 and pb_score >= mr_score:
        signal = "BUY_PB"
    elif mr_score >= 35:
        signal = "BUY_MR"
    elif sell_score >= 35:
        signal = "SELL"

    if signal.startswith("BUY"):
        stop = round(last - max(atr_val * 1.5, last * (max_loss_pct / 100.0)), 2)
        target = round(last * (1 + profit_target_pct / 100.0), 2)
        return {"signal": signal, "entry": last, "stop": stop, "target": target,
                "atr": atr_val, "rsi": rsi_val, "bo": bo_score, "mr": mr_score,
                "pb": pb_score, "sell": sell_score}
    return None


def backtest_ticker(ticker, years=2, profit_target_pct=8.0, max_loss_pct=5.0):
    """Run historical backtest. Returns dict with trades list and summary stats."""
    df = fetch_ohlcv(ticker, period=f"{years+1}y", interval="1d")
    if df.empty or len(df) < 80:
        return None
    trades = []
    i = 60
    n = len(df)
    while i < n - 1:
        info = _score_bar(df, i, profit_target_pct, max_loss_pct)
        if info is None:
            i += 1
            continue
        # Enter at next bar's open (approx by close of current + small slippage)
        entry_idx = i + 1
        if entry_idx >= n:
            break
        entry_price = float(df["Open"].iloc[entry_idx]) if "Open" in df.columns else float(df["Close"].iloc[entry_idx])
        if entry_price <= 0:
            entry_price = float(df["Close"].iloc[entry_idx])
        stop = info["stop"]
        target = info["target"]
        # Simulate forward
        outcome = None
        exit_idx = None
        exit_price = None
        for j in range(entry_idx, min(entry_idx + 30, n)):
            lo = float(df["Low"].iloc[j])
            hi = float(df["High"].iloc[j])
            if lo <= stop:
                outcome = "loss"
                exit_idx = j
                exit_price = stop
                break
            if hi >= target:
                outcome = "win"
                exit_idx = j
                exit_price = target
                break
        if outcome is None:
            # timeout - exit at close of last bar
            outcome = "timeout"
            exit_idx = min(entry_idx + 29, n - 1)
            exit_price = float(df["Close"].iloc[exit_idx])
        hold_days = exit_idx - entry_idx + 1
        pnl_pct = (exit_price / entry_price - 1) * 100
        r_multiple = (exit_price - entry_price) / (entry_price - stop) if (entry_price - stop) != 0 else 0
        trades.append({
            "entry_date": df.index[entry_idx].strftime("%Y-%m-%d"),
            "exit_date": df.index[exit_idx].strftime("%Y-%m-%d"),
            "signal": info["signal"],
            "entry": round(entry_price, 2),
            "exit": round(exit_price, 2),
            "stop": stop,
            "target": target,
            "outcome": outcome,
            "hold_days": hold_days,
            "pnl_pct": round(pnl_pct, 2),
            "r_multiple": round(r_multiple, 2),
            "rsi": round(info["rsi"], 1),
            "confidence": info["bo"] + info["pb"] if False else max(info["bo"], info["pb"], info["mr"]),
        })
        # Skip ahead to avoid overlapping trades
        i = exit_idx + 1 if exit_idx else i + 1

    if not trades:
        return None

    wins = [t for t in trades if t["outcome"] == "win"]
    losses = [t for t in trades if t["outcome"] == "loss"]
    timeouts = [t for t in trades if t["outcome"] == "timeout"]
    total_pnl = sum(t["pnl_pct"] for t in trades)
    gross_win = sum(t["pnl_pct"] for t in wins) if wins else 0
    gross_loss = abs(sum(t["pnl_pct"] for t in losses)) if losses else 0
    profit_factor = (gross_win / gross_loss) if gross_loss > 0 else float("inf")
    win_rate = len(wins) / len(trades) * 100 if trades else 0
    avg_r = np.mean([t["r_multiple"] for t in trades]) if trades else 0
    avg_hold = np.mean([t["hold_days"] for t in trades]) if trades else 0
    # max drawdown on cumulative
    cum = 0
    peak = 0
    max_dd = 0
    for t in trades:
        cum += t["pnl_pct"]
        peak = max(peak, cum)
        max_dd = min(max_dd, cum - peak)

    # Per-signal breakdown
    by_signal = {}
    for sig in ["BUY_BO", "BUY_PB", "BUY_MR"]:
        sub = [t for t in trades if t["signal"] == sig]
        if not sub:
            continue
        w = [t for t in sub if t["outcome"] == "win"]
        by_signal[sig] = {
            "count": len(sub),
            "wins": len(w),
            "win_rate": round(len(w) / len(sub) * 100, 1),
            "avg_pnl": round(np.mean([t["pnl_pct"] for t in sub]), 2),
            "avg_r": round(np.mean([t["r_multiple"] for t in sub]), 2),
            "avg_hold": round(np.mean([t["hold_days"] for t in sub]), 1),
        }

    return {
        "ticker": ticker,
        "years": years,
        "trades": trades,
        "summary": {
            "total_trades": len(trades),
            "wins": len(wins),
            "losses": len(losses),
            "timeouts": len(timeouts),
            "win_rate": round(win_rate, 1),
            "profit_factor": round(profit_factor, 2) if profit_factor != float("inf") else 999.0,
            "total_pnl_pct": round(total_pnl, 2),
            "avg_r": round(float(avg_r), 2),
            "avg_hold_days": round(float(avg_hold), 1),
            "max_drawdown_pct": round(max_dd, 2),
            "gross_win_pct": round(gross_win, 2),
            "gross_loss_pct": round(gross_loss, 2),
        },
        "by_signal": by_signal,
    }


def render_backtest(ticker, years=2, profit_target_pct=8.0, max_loss_pct=5.0):
    st.markdown("**📊 Historical Backtest**")
    st.caption(f"Replays the signal logic on {years} years of daily data. Trades entered next-day open, exited on stop/target/timeout (max 30 days).")
    with st.spinner(f"Backtesting {ticker}..."):
        res = backtest_ticker(ticker, years=years, profit_target_pct=profit_target_pct, max_loss_pct=max_loss_pct)
    if res is None:
        st.warning("Not enough data to backtest.")
        return
    s = res["summary"]
    # KPI row
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Trades", s["total_trades"])
    k2.metric("Win rate", f"{s['win_rate']}%")
    k3.metric("Profit factor", f"{s['profit_factor']:.2f}")
    k4.metric("Avg R", f"{s['avg_r']:+.2f}")
    k5.metric("Max drawdown", f"{s['max_drawdown_pct']:.1f}%")
    # Second row
    k6, k7, k8, k9 = st.columns(4)
    k6.metric("Total P&L", f"{s['total_pnl_pct']:+.1f}%")
    k7.metric("Wins / Losses", f"{s['wins']} / {s['losses']}")
    k8.metric("Timeouts", s["timeouts"])
    k9.metric("Avg hold", f"{s['avg_hold_days']:.1f} days")

    # Per-signal breakdown
    if res["by_signal"]:
        st.markdown("**By signal type:**")
        bt_df = pd.DataFrame(res["by_signal"]).T
        bt_df.index.name = "Signal"
        bt_df = bt_df.rename(columns={"count": "Trades", "wins": "Wins", "win_rate": "Win %",
                                     "avg_pnl": "Avg P&L %", "avg_r": "Avg R", "avg_hold": "Avg Hold"})
        st.dataframe(bt_df, use_container_width=True)

    # Trade log
    with st.expander(f"Trade log ({len(res['trades'])} trades)", expanded=False):
        tdf = pd.DataFrame(res["trades"])
        st.dataframe(tdf, use_container_width=True, hide_index=True)

    # Honest caveat
    st.caption(
        "⚠️ Backtest uses next-day open entry and assumes fills at exact stop/target prices — "
        "real slippage and commissions will reduce these numbers. Past performance is not predictive."
    )
    return res


def render_trade_off_gate(res, ticker: str) -> None:
    """Show risk trade-off and block the Confirm Trade button if backtest metrics are weak."""
    if res is None:
        st.info("No backtest available — cannot evaluate risk gate.")
        return
    s = res["summary"]
    st.markdown("**⚖️ Backtest trade-off & buy/sell gate**")
    st.caption("Decision rules: if win rate < 40% OR profit factor < 1.3 over 2–3 years, the signal is NOT actionable. "
               "Review the backtest results above before you trust any BUY.")
    weak = []
    if s["win_rate"] < 40:
        weak.append(f"Win rate {s['win_rate']}% is below 40% (min 40% required)")
    if s["profit_factor"] < 1.3:
        pf = f"{s['profit_factor']:.2f}" if s["profit_factor"] != 999.0 else "inf"
        weak.append(f"Profit factor {pf} is below 1.3 (min 1.3 required)")
    if weak:
        st.warning("**⚠️ RISK: This signal fails your backtest gate — do NOT buy.**")
        for w in weak:
            st.markdown(f"- ❌ {w}")
        st.markdown("The live signal may still show a BUY, but the historical evidence does not support a reliable edge. "
                   "Wait for a name that passes the gate, or run a longer backtest.")
    else:
        st.success("✅ **Backtest gate PASSED** — historical evidence supports this signal type.")
        st.markdown(f"- Win rate {s['win_rate']}% (≥ 40%)")
        pf = f"{s['profit_factor']:.2f}" if s["profit_factor"] != 999.0 else "inf"
        st.markdown(f"- Profit factor {pf} (≥ 1.3)")
        st.markdown(f"- Avg R {s['avg_r']:+.2f} across {s['total_trades']} trades")

    # Additional risk framing
    st.caption(
        "Note: backtest metrics assume no slippage/commissions and exact stop/target fills. "
        "Real-world results will be worse. Even a passing backtest is not a guarantee — size positions so a 5% stop equals 1–2% of account."
    )


# Compatibility aliases
render_decision_hub_tab = render_decision_hub