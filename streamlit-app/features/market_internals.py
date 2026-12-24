"""
Market Internals Panel (Breadth/Tape)
=====================================
NYSE/NASDAQ TICK, ADD line, TRIN, Advancers/Decliners,
Up/Down volume ratio, Real-time VIX / VIX term structure.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
import yfinance as yf


@st.cache_data(ttl=60)
def fetch_market_internals() -> Dict:
    """Fetch market internals from various sources."""
    internals = {}

    # VIX and VIX term structure
    try:
        vix_tickers = ["^VIX", "^VIX9D", "^VIX3M", "^VIX6M", "^VIX1Y"]
        vix_data = {}
        for t in vix_tickers:
            try:
                hist = yf.download(t, period="1d", interval="1m", progress=False)
                if not hist.empty:
                    vix_data[t] = float(hist["Close"].iloc[-1])
            except Exception:
                pass
        internals["vix"] = vix_data
    except Exception:
        internals["vix"] = {}

    # SPY for breadth proxy (advance/decline from sector ETFs)
    try:
        sector_etfs = ["XLK", "XLF", "XLV", "XLE", "XLY", "XLP", "XLI", "XLU", "XLB", "XLRE", "XLC"]
        advances = 0
        declines = 0
        adv_vol = 0
        dec_vol = 0
        for etf in sector_etfs:
            try:
                hist = yf.download(etf, period="1d", interval="1m", progress=False)
                if not hist.empty and len(hist) > 1:
                    last = hist["Close"].iloc[-1]
                    prev = hist["Close"].iloc[-2]
                    vol = hist["Volume"].iloc[-1] if "Volume" in hist.columns else 0
                    if last > prev:
                        advances += 1
                        adv_vol += vol
                    else:
                        declines += 1
                        dec_vol += vol
            except Exception:
                pass
        internals["breadth"] = {
            "advances": advances,
            "declines": declines,
            "adv_vol": adv_vol,
            "dec_vol": dec_vol,
            "total": advances + declines
        }
    except Exception:
        internals["breadth"] = {"advances": 0, "declines": 0, "adv_vol": 0, "dec_vol": 0, "total": 0}

    # SPY price for context
    try:
        spy = yf.download("SPY", period="1d", interval="1m", progress=False)
        if not spy.empty:
            internals["spy"] = {
                "last": float(spy["Close"].iloc[-1]),
                "change": ((spy["Close"].iloc[-1] - spy["Close"].iloc[-2]) / spy["Close"].iloc[-2] * 100) if len(spy) > 1 else 0
            }
    except Exception:
        internals["spy"] = {}

    # Dollar index (DXY) - use UUP as proxy
    try:
        uup = yf.download("UUP", period="1d", interval="1m", progress=False)
        if not uup.empty:
            internals["dxy"] = {
                "last": float(uup["Close"].iloc[-1]),
                "change": ((uup["Close"].iloc[-1] - uup["Close"].iloc[-2]) / uup["Close"].iloc[-2] * 100) if len(uup) > 1 else 0
            }
    except Exception:
        internals["dxy"] = {}

    # TNX (10-year yield) - use ^TNX
    try:
        tnx = yf.download("^TNX", period="1d", interval="1m", progress=False)
        if not tnx.empty:
            internals["tnx"] = {
                "last": float(tnx["Close"].iloc[-1]),
                "change": ((tnx["Close"].iloc[-1] - tnx["Close"].iloc[-2]) / tnx["Close"].iloc[-2] * 100) if len(tnx) > 1 else 0
            }
    except Exception:
        internals["tnx"] = {}

    return internals


@st.cache_data(ttl=300)
def fetch_trin() -> Optional[float]:
    """Fetch TRIN (Arms Index) - approximation using available data."""
    # True TRIN = (advances/declines) / (adv_vol/dec_vol)
    # We approximate using sector ETFs
    try:
        sector_etfs = ["XLK", "XLF", "XLV", "XLE", "XLY", "XLP", "XLI", "XLU", "XLB", "XLRE", "XLC"]
        advances = 0
        declines = 0
        adv_vol = 0
        dec_vol = 0
        for etf in sector_etfs:
            try:
                hist = yf.download(etf, period="1d", interval="1m", progress=False)
                if not hist.empty and len(hist) > 1:
                    last = hist["Close"].iloc[-1]
                    prev = hist["Close"].iloc[-2]
                    vol = hist["Volume"].iloc[-1] if "Volume" in hist.columns else 0
                    if last > prev:
                        advances += 1
                        adv_vol += vol
                    else:
                        declines += 1
                        dec_vol += vol
            except Exception:
                pass

        if declines > 0 and dec_vol > 0:
            trin = (advances / declines) / (adv_vol / dec_vol)
            return trin
    except Exception:
        pass
    return None


@st.cache_data(ttl=60)
def fetch_tick_data() -> Dict:
    """Fetch NYSE TICK and ADD line approximation."""
    # NYSE TICK = upticking stocks - downticking stocks
    # Approximate using SPY 1-min changes
    tick_data = {"tick": 0, "add": 0}
    try:
        spy = yf.download("SPY", period="1d", interval="1m", progress=False)
        if not spy.empty and len(spy) > 20:
            # TICK: count of upticks vs downticks in last 20 mins
            changes = spy["Close"].diff().dropna()
            upticks = (changes > 0).sum()
            downticks = (changes < 0).sum()
            tick_data["tick"] = upticks - downticks
            tick_data["add"] = (spy["Close"].diff() > 0).sum() - (spy["Close"].diff() < 0).sum()
    except Exception:
        pass
    return tick_data


def render_market_internals(T: Dict):
    """Render the Market Internals panel."""
    st.markdown("### 📊 Market Internals")

    # Auto-refresh
    col_refresh1, col_refresh2 = st.columns([1, 4])
    with col_refresh1:
        if st.button("🔄 Refresh", key="internals_refresh"):
            st.cache_data.clear()
            st.rerun()
    with col_refresh2:
        auto_refresh = st.checkbox("Auto-refresh (60s)", value=True, key="internals_auto")
        if auto_refresh:
            import time
            time.sleep(0.1)
            st.rerun()

    internals = fetch_market_internals()
    trin = fetch_trin()
    tick = fetch_tick_data()

    # Top row - Key metrics
    st.markdown("#### 📈 Key Indicators")
    m1, m2, m3, m4, m5, m6 = st.columns(6)

    spy = internals.get("spy", {})
    vix = internals.get("vix", {})
    breadth = internals.get("breadth", {})

    with m1:
        spy_last = spy.get("last", 0)
        spy_chg = spy.get("change", 0)
        color = "#3FB950" if spy_chg >= 0 else "#F85149"
        st.metric("SPY", f"${spy_last:,.2f}", f"{spy_chg:+.2f}%")

    with m2:
        vix_val = vix.get("^VIX", 0)
        st.metric("VIX", f"{vix_val:.2f}")

    with m3:
        vix9d = vix.get("^VIX9D", 0)
        st.metric("VIX9D", f"{vix9d:.2f}")

    with m4:
        trin_val = trin if trin else 1.0
        trin_color = "#3FB950" if trin_val < 1 else "#F85149"
        st.metric("TRIN (Arms)", f"{trin_val:.2f}")

    with m5:
        adv = breadth.get("advances", 0)
        dec = breadth.get("declines", 0)
        total = breadth.get("total", 1)
        breadth_pct = (adv / total * 100) if total > 0 else 50
        st.metric("Adv/Dec", f"{adv}/{dec}", f"{breadth_pct:.0f}%")

    with m6:
        tick_val = tick.get("tick", 0)
        tick_color = "#3FB950" if tick_val > 0 else "#F85149"
        st.metric("NYSE TICK", f"{tick_val}")

    # VIX Term Structure
    st.markdown("---")
    st.markdown("#### 📉 VIX Term Structure")
    vix = internals.get("vix", {})
    if vix:
        vix_df = pd.DataFrame([
            {"Tenor": "VIX (30d)", "Value": vix.get("^VIX", 0)},
            {"Tenor": "VIX9D", "Value": vix.get("^VIX9D", 0)},
            {"Tenor": "VIX3M", "Value": vix.get("^VIX3M", 0)},
            {"Tenor": "VIX6M", "Value": vix.get("^VIX6M", 0)},
            {"Tenor": "VIX1Y", "Value": vix.get("^VIX1Y", 0)},
        ])
        vix_df = vix_df[vix_df["Value"] > 0]

        if not vix_df.empty:
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=vix_df["Tenor"], y=vix_df["Value"],
                mode="lines+markers", name="VIX",
                line=dict(color="#539BF5", width=3),
                marker=dict(size=10)
            ))
            fig.add_hline(y=vix_df["Value"].iloc[0] if len(vix_df) > 0 else 20,
                         line_dash="dash", line_color="gray")
            fig.update_layout(
                height=300, template="plotly_dark",
                margin=dict(l=0, r=0, t=20, b=0),
                yaxis_title="VIX Level"
            )
            st.plotly_chart(fig, use_container_width=True)

    # Breadth & Volume
    st.markdown("---")
    col_b1, col_b2 = st.columns(2)

    with col_b1:
        st.markdown("#### 📊 Advance/Decline Breadth")
        adv = breadth.get("advances", 0)
        dec = breadth.get("declines", 0)
        total = breadth.get("total", 1)
        if total > 0:
            fig = go.Figure(data=[go.Pie(
                labels=["Advances", "Declines", "Unchanged"],
                values=[breadth.get("advances", 0), breadth.get("declines", 0),
                        max(0, breadth.get("total", 0) - breadth.get("advances", 0) - breadth.get("declines", 0))],
                hole=0.5,
                marker_colors=["#3FB950", "#F85149", "#DBAB09"]
            )])
            fig.update_layout(height=300, template="plotly_dark", showlegend=True)
            st.plotly_chart(fig, use_container_width=True)

    with col_b2:
        st.markdown("#### 📈 NYSE TICK & ADD Line")
        # Simulate intraday TICK/ADD
        try:
            spy = yf.download("SPY", period="1d", interval="1m", progress=False)
            if not spy.empty and len(spy) > 10:
                tick_history = []
                add_history = []
                for i in range(max(1, len(spy) - 50), len(spy)):
                    if i > 0:
                        chg = spy["Close"].iloc[i] - spy["Close"].iloc[i-1]
                        tick_val = 1 if chg > 0 else (-1 if chg < 0 else 0)
                        tick_history.append(tick_val)
                        add_history.append(sum(tick_history))
                    else:
                        tick_history.append(0)
                        add_history.append(0)

                    fig = go.Figure()
                    fig.add_trace(go.Scatter(
                        x=list(range(len(tick_history))), y=tick_history,
                        mode="lines", name="TICK", line=dict(color="#539BF5", width=1)
                    ))
                    fig.add_trace(go.Scatter(
                        x=list(range(len(add_history))), y=add_history,
                        mode="lines", name="ADD", line=dict(color="#DBAB09", width=1),
                        yaxis="y2"
                    ))
                    fig.update_layout(
                        height=300, template="plotly_dark",
                        yaxis=dict(title="TICK"),
                        yaxis2=dict(title="ADD", overlaying="y", side="right"),
                        xaxis_title="Minutes"
                    )
                    st.plotly_chart(fig, use_container_width=True)
        except Exception:
            st.info("Loading tick data...")

    # VIX + Market Context
    st.markdown("---")
    st.markdown("#### 📊 Market Context")
    c1, c2, col3, c4 = st.columns(4)

    dxy = internals.get("dxy", {})
    tnx = internals.get("tnx", {})

    with c1:
        dxy_val = dxy.get("last", 0)
        dxy_chg = dxy.get("change", 0)
        st.metric("DXY (Dollar)", f"{dxy_val:.2f}", f"{dxy_chg:+.2f}%")

    with c2:
        tnx_val = tnx.get("last", 0)
        tnx_chg = tnx.get("change", 0)
        st.metric("10Y Yield (TNX)", f"{tnx_val:.2f}%", f"{tnx_chg:+.2f}%")

    with col3:
        st.metric("VIX/VIX9D Ratio", f"{vix.get('^VIX', 0) / max(vix.get('^VIX9D', 1), 0.01):.2f}")

    with c4:
        vix_term = vix.get("^VIX3M", 0) - vix.get("^VIX", 0) if vix.get("^VIX3M") and vix.get("^VIX") else 0
        contango = "Contango" if vix_term > 0 else "Backwardation"
        st.metric("VIX Term", contango, f"{vix_term:+.2f}")

    # TRIN Interpretation
    st.markdown("---")
    st.markdown("#### 📋 TRIN & Breadth Interpretation")
    trin_val = trin if trin else 1.0
    adv = breadth.get("advances", 0)
    dec = breadth.get("declines", 0)

    interp = []
    if trin_val < 0.8:
        interp.append("🟢 TRIN < 0.8: Overbought (bullish breadth)")
    elif trin_val > 1.2:
        interp.append("🔴 TRIN > 1.2: Oversold (bearish breadth)")
    else:
        interp.append("🟡 TRIN 0.8-1.2: Neutral")

    if adv > dec * 2:
        interp.append("🟢 2:1 Adv/Dec: Strong bullish breadth")
    elif dec > adv * 2:
        interp.append("🔴 1:2 Adv/Dec: Strong bearish breadth")

    for i, text in enumerate(interp):
        st.markdown(f"{i+1}. {text}")

    # Auto-refresh note
    st.caption(f"Last updated: {datetime.now().strftime('%H:%M:%S')} ET | Auto-refreshes every 60s")