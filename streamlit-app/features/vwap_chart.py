"""
VWAP / Anchored VWAP Chart
===========================
Session VWAP + standard deviation bands, pre-market VWAP anchor,
prior day VWAP anchor, volume profile / TPO overlay.
"""

from datetime import datetime, timedelta, time as dtime
from typing import Dict, List, Optional, Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf


@st.cache_data(ttl=60)
def fetch_intraday(ticker: str, period: str = "1d", interval: str = "5m") -> pd.DataFrame:
    """Fetch intraday data with pre/post market."""
    try:
        hist = yf.download(ticker, period=period, interval=interval,
                          progress=False, auto_adjust=True, prepost=True)
        if hist.empty:
            return pd.DataFrame()
        if isinstance(hist.columns, pd.MultiIndex):
            hist.columns = hist.columns.get_level_values(0)
        return hist.dropna()
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=3600)
def fetch_daily(ticker: str, days: int = 20) -> pd.DataFrame:
    """Fetch daily data for prior day anchors."""
    try:
        hist = yf.download(ticker, period=f"{days}d", interval="1d",
                          progress=False, auto_adjust=True)
        if hist.empty:
            return pd.DataFrame()
        if isinstance(hist.columns, pd.MultiIndex):
            hist.columns = hist.columns.get_level_values(0)
        return hist.dropna()
    except Exception:
        return pd.DataFrame()


def calculate_vwap(df: pd.DataFrame) -> pd.Series:
    """Calculate session VWAP (cumulative)."""
    if df.empty:
        return pd.Series()
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    vol = df["Volume"].replace(0, np.nan)
    vwap = (tp * vol).cumsum() / vol.cumsum()
    return vwap


def calculate_anchored_vwap(df: pd.DataFrame, anchor_time: datetime) -> pd.Series:
    """Calculate VWAP anchored to a specific time."""
    if df.empty:
        return pd.Series()
    # Filter to data after anchor
    mask = df.index >= anchor_time
    if not mask.any():
        return pd.Series(index=df.index, dtype=float)
    anchored = df[mask].copy()
    tp = (anchored["High"] + anchored["Low"] + anchored["Close"]) / 3
    vol = anchored["Volume"].replace(0, np.nan)
    vwap = (tp * vol).cumsum() / vol.cumsum()
    # Reindex to full dataframe
    result = pd.Series(index=df.index, dtype=float)
    result.loc[mask] = vwap
    return result


def calculate_vwap_bands(df: pd.DataFrame, num_std: float = 1.0) -> Dict[str, pd.Series]:
    """Calculate VWAP standard deviation bands."""
    vwap = calculate_vwap(df)
    if vwap.empty:
        return {}

    # Rolling std of price around VWAP
    price = df["Close"]
    # Use expanding std of (price - vwap) for session VWAP
    deviation = (price - vwap).abs()
    # Expanding std
    rolling_std = deviation.expanding().std()

    bands = {}
    for n in [1, 2, 3]:
        bands[f"upper_{n}"] = vwap + n * rolling_std
        bands[f"lower_{n}"] = vwap - n * rolling_std
    return bands


def calculate_volume_profile(df: pd.DataFrame, bins: int = 50) -> Dict:
    """Calculate volume profile (TPO-style)."""
    if df.empty:
        return {"prices": [], "volumes": [], "poc": 0}

    # Price range
    low = df["Low"].min()
    high = df["High"].max()
    price_bins = np.linspace(low, high, bins + 1)

    volumes = np.zeros(bins)
    for _, row in df.iterrows():
        # Distribute volume across price range of the bar
        bar_low = row["Low"]
        bar_high = row["High"]
        vol = row["Volume"]
        if vol <= 0 or bar_high <= bar_low:
            continue

        # Find overlapping bins
        for i in range(bins):
            bin_low = price_bins[i]
            bin_high = price_bins[i + 1]
            overlap_low = max(bar_low, bin_low)
            overlap_high = min(bar_high, bin_high)
            if overlap_high > overlap_low:
                overlap_ratio = (overlap_high - overlap_low) / (bar_high - bar_low)
                volumes[i] += vol * overlap_ratio

    # Find POC (Point of Control)
    poc_idx = np.argmax(volumes)
    poc_price = (price_bins[poc_idx] + price_bins[poc_idx + 1]) / 2

    return {
        "prices": (price_bins[:-1] + price_bins[1:]) / 2,
        "volumes": volumes,
        "poc": poc_price
    }


def render_vwap_chart(T: Dict):
    """Render the VWAP / Anchored VWAP Chart panel."""
    st.markdown("### 📈 VWAP / Anchored VWAP Chart")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        ticker = st.text_input("Ticker", value="SPY", key="vwap_ticker").upper()
    with c2:
        interval = st.selectbox("Interval", ["1m", "5m", "15m"], index=1, key="vwap_interval")
    with c3:
        period = st.selectbox("Period", ["1d", "5d"], index=0, key="vwap_period")
    with c4:
        if st.button("🔄 Refresh", key="vwap_refresh"):
            st.cache_data.clear()
            st.rerun()

    # Fetch data
    df = fetch_intraday(ticker, period=st.session_state.vwap_period, interval=st.session_state.vwap_interval)
    daily = fetch_daily(ticker, 20)

    if df.empty:
        st.error(f"No data for {ticker}")
        return

    # Calculate VWAP and bands
    vwap = calculate_vwap(df)
    bands = calculate_vwap_bands(df)
    vol_profile = calculate_volume_profile(df)

    # Anchor options
    st.markdown("#### 🎯 VWAP Anchors")
    now = datetime.now()
    today_open = datetime.now().replace(hour=9, minute=30, second=0, microsecond=0)
    pre_open = datetime.now().replace(hour=4, minute=0, second=0, microsecond=0)

    col_a1, col_a2, col_a3 = st.columns(3)
    with col_a1:
        show_session = st.checkbox("Session VWAP", value=True)
    with col_a2:
        show_pre = st.checkbox("Pre-market VWAP (4:00 ET)", value=False)
    with col_a3:
        show_prior = st.checkbox("Prior Day VWAP", value=False)

    # Prior day VWAP
    prior_vwap = None
    if show_prior and not daily.empty and len(daily) >= 2:
        prior_day = daily.iloc[-2]
        tp = (prior_day["High"] + prior_day["Low"] + prior_day["Close"]) / 3
        vol = prior_day["Volume"]
        if vol > 0:
            prior_vwap = tp  # Single price, but can show as horizontal line

    # Calculate anchored VWAPs
    pre_vwap = None
    if show_pre:
        pre_vwap = calculate_anchored_vwap(df, pre_open)

    # Create chart
    fig = go.Figure()

    # Candlesticks
    fig.add_trace(go.Candlestick(
        x=df.index, open=df["Open"], high=df["High"],
        low=df["Low"], close=df["Close"],
        name="Price", increasing_line_color="#3FB950", decreasing_line_color="#F85149"
    ))

    # Session VWAP
    if show_session and not vwap.empty:
        fig.add_trace(go.Scatter(
            x=df.index, y=vwap, name="Session VWAP",
            line=dict(color="#539BF5", width=2, dash="dash")
        ))

        # Bands
        for n in [1, 2]:
            upper_key = f"upper_{n}"
            lower_key = f"lower_{n}"
            if upper_key in bands and lower_key in bands:
                fig.add_trace(go.Scatter(
                    x=df.index, y=bands[f"upper_{n}"], name=f"VWAP +{n}σ",
                    line=dict(color="rgba(83,155,245,0.3)", width=1), showlegend=False
                ))
                fig.add_trace(go.Scatter(
                    x=df.index, y=bands[f"lower_{n}"], name=f"VWAP -{n}σ",
                    line=dict(color="rgba(83,155,245,0.3)", width=1),
                    fill="tonexty", fillcolor="rgba(83,155,245,0.05)", showlegend=False
                ))

    # Pre-market VWAP
    if show_pre:
        pre_vwap = calculate_anchored_vwap(df, datetime.now().replace(hour=4, minute=0, second=0, microsecond=0))
        if not pre_vwap.empty:
            fig.add_trace(go.Scatter(
                x=df.index, y=pre_vwap, name="Pre-market VWAP",
                line=dict(color="#DBAB09", width=2, dash="dot")
            ))

    # Prior day VWAP
    if prior_vwap:
        fig.add_hline(y=prior_vwap, line_dash="dot", line_color="#A371F7",
                     annotation_text="Prior Day VWAP", annotation_position="right")

    # Current price
    if not df.empty:
        last_price = df["Close"].iloc[-1]
        fig.add_hline(y=last_price, line_dash="solid", line_color="#F9FAFB",
                     annotation_text=f"Last: ${last_price:.2f}", annotation_position="right")

    fig.update_layout(
        height=600, template="plotly_dark",
        xaxis_rangeslider_visible=False,
        xaxis_title="Time (ET)", yaxis_title="Price",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=0, r=0, t=10, b=0)
    )
    fig.update_xaxes(showgrid=True, gridcolor="#2A3340")
    fig.update_yaxes(showgrid=True, gridcolor="#2A3340")

    st.plotly_chart(fig, use_container_width=True)

    # Volume Profile (right side)
    col_chart, col_profile = st.columns([3, 1])
    with col_chart:
        # Main chart already shown above
        pass

    with col_profile:
        st.markdown("#### 📊 Volume Profile")
        vp = calculate_volume_profile(df)
        if vp["volumes"].sum() > 0:
            # Horizontal bar chart for volume profile
            fig_vp = go.Figure(go.Bar(
                x=vp["volumes"], y=vp["prices"],
                orientation="h", marker_color="rgba(83,155,245,0.5)",
                name="Volume"
            ))
            # POC line
            fig_vp.add_hline(y=vp["poc"], line_dash="dash", line_color="#F85149",
                            annotation_text=f"POC: ${vp['poc']:.2f}")
            fig_vp.update_layout(
                height=400, template="plotly_dark",
                xaxis_title="Volume", yaxis_title="Price",
                margin=dict(l=0, r=0, t=10, b=0),
                yaxis=dict(autorange="reversed")
            )
            st.plotly_chart(fig_vp, use_container_width=True)

    # Key levels
    st.markdown("#### 🎯 Key Levels")
    if not df.empty:
        last = df.iloc[-1]
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.metric("Current", f"${df['Close'].iloc[-1]:.2f}")
        with c2:
            if not vwap.empty:
                st.metric("Session VWAP", f"${vwap.iloc[-1]:.2f}")
        with c3:
            if prior_vwap:
                st.metric("Prior Day VWAP", f"${prior_vwap:.2f}")
        with c4:
            # Distance from VWAP
            if not vwap.empty:
                dist = ((df["Close"].iloc[-1] - vwap.iloc[-1]) / vwap.iloc[-1]) * 100
                st.metric("Dist from VWAP", f"{dist:+.2f}%")

    # TPO / Time Price Opportunity
    st.markdown("---")
    st.markdown("#### ⏰ TPO / Time-Price Analysis")
    if len(df) > 10:
        # 30-min TPO profile
        df_tpo = df.resample("30T").agg({
            "High": "max", "Low": "min", "Close": "last", "Volume": "sum"
        }).dropna()

        if len(df_tpo) > 2:
            fig_tpo = go.Figure()
            for i, (idx, row) in enumerate(df_tpo.iterrows()):
                color = "#3FB950" if row["Close"] > row["Open"] else "#F85149"
                fig_tpo.add_trace(go.Scatter(
                    x=[i, i], y=[row["Low"], row["High"]],
                    mode="lines", line=dict(color=color, width=8),
                    showlegend=False, hoverinfo="skip"
                ))
            fig_tpo.update_layout(
                height=300, template="plotly_dark",
                xaxis_title="30-min Periods", yaxis_title="Price",
                margin=dict(l=0, r=0, t=10, b=0)
            )
            st.plotly_chart(fig_tpo, use_container_width=True)


def render_vwap_chart_tab(T: Dict):
    """Entry point for the VWAP chart tab."""
    render_vwap_chart(T)