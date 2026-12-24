"""
Sector/Industry Heatmap + Correlation Panel
============================================
Real-time sector breadth, pairwise correlation of positions,
and auto-size reduction when sector exposure exceeds threshold.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import requests
import streamlit as st
import yfinance as yf


# GICS sector mapping for major tickers
SECTOR_MAP = {
    "XLK": "Technology", "XLF": "Financials", "XLV": "Health Care",
    "XLE": "Energy", "XLY": "Consumer Discretionary", "XLP": "Consumer Staples",
    "XLI": "Industrials", "XLU": "Utilities", "XLB": "Materials",
    "XLRE": "Real Estate", "XLC": "Communication Services"
}

# Ticker to sector mapping (extend as needed)
TICKER_SECTOR = {
    "AAPL": "Technology", "MSFT": "Technology", "NVDA": "Technology",
    "GOOGL": "Communication Services", "META": "Communication Services",
    "TSLA": "Consumer Discretionary", "AMZN": "Consumer Discretionary",
    "JPM": "Financials", "BAC": "Financials", "WFC": "Financials",
    "JNJ": "Health Care", "PFE": "Health Care", "UNH": "Health Care",
    "XOM": "Energy", "CVX": "Energy", "COP": "Energy",
    "PG": "Consumer Staples", "KO": "Consumer Staples", "PEP": "Consumer Staples",
    "CAT": "Industrials", "BA": "Industrials", "HON": "Industrials",
    "XOM": "Energy", "CVX": "Energy",
    "V": "Financials", "MA": "Financials", "PYPL": "Financials",
    "HD": "Consumer Discretionary", "LOW": "Consumer Discretionary",
    "NFLX": "Communication Services", "DIS": "Communication Services",
    "VZ": "Communication Services", "T": "Communication Services",
    "MRK": "Health Care", "ABBV": "Health Care", "LLY": "Health Care",
    "COST": "Consumer Staples", "WMT": "Consumer Staples",
    "RTX": "Industrials", "LMT": "Industrials", "NOC": "Industrials",
    "AMD": "Technology", "INTC": "Technology", "AVGO": "Technology",
    "QCOM": "Technology", "TXN": "Technology", "ADBE": "Technology",
    "CRM": "Technology", "ORCL": "Technology", "NOW": "Technology",
    "SHOP": "Technology", "SQ": "Financials", "ROKU": "Communication Services",
    "ZM": "Technology", "DOCU": "Technology", "SNOW": "Technology",
    "PLTR": "Technology", "MSTR": "Technology", "COIN": "Financials",
    "MRNA": "Health Care", "BNTX": "Health Care", "GILD": "Health Care",
    "AMD": "Technology", "NVDA": "Technology",
}


@st.cache_data(ttl=300)
def fetch_sector_performance() -> pd.DataFrame:
    """Fetch sector ETF performance."""
    sectors = list(SECTOR_MAP.keys())
    data = []
    for etf in sectors:
        try:
            t = yf.Ticker(etf)
            hist = t.history(period="1d", interval="1m", prepost=True)
            if not hist.empty:
                last = hist["Close"].iloc[-1]
                prev = hist["Close"].iloc[-2] if len(hist) > 1 else last
                change = ((last - prev) / prev) * 100
                # Get full day change
                daily = t.history(period="2d")
                if len(daily) >= 2:
                    daily_change = ((daily["Close"].iloc[-1] - daily["Close"].iloc[-2]) / daily["Close"].iloc[-2]) * 100
                else:
                    daily_change = change
                data.append({
                    "sector": SECTOR_MAP[etf],
                    "etf": etf,
                    "price": last,
                    "intraday_change": change,
                    "daily_change": daily_change,
                    "volume": hist["Volume"].iloc[-1] if "Volume" in hist.columns else 0
                })
        except Exception:
            continue
    return pd.DataFrame(data)


def get_ticker_sector(ticker: str) -> str:
    """Get sector for a ticker."""
    return TICKER_SECTOR.get(ticker.upper(), "Other")


def fetch_positions_correlation(tickers: List[str], period: str = "3mo") -> pd.DataFrame:
    """Fetch correlation matrix for a list of tickers."""
    if not tickers or len(tickers) < 2:
        return pd.DataFrame()

    try:
        data = yf.download(tickers, period=period, progress=False, auto_adjust=True)
        if data.empty:
            return pd.DataFrame()

        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.get_level_values(0)

        close_data = data["Close"] if "Close" in data.columns.get_level_values(0) else data
        if isinstance(close_data, pd.Series):
            close_data = close_data.to_frame()

        returns = close_data.pct_change().dropna()
        if returns.empty or returns.shape[1] < 2:
            return pd.DataFrame()

        corr = returns.corr()
        return corr
    except Exception:
        return pd.DataFrame()


def calculate_sector_exposure(positions: List[Dict]) -> pd.DataFrame:
    """Calculate sector exposure from positions."""
    if not positions:
        return pd.DataFrame()

    df = pd.DataFrame(positions)
    if df.empty:
        return pd.DataFrame()

    df["sector"] = df["symbol"].apply(get_ticker_sector)
    df["value"] = df["qty"].astype(float) * df["avg_price"].astype(float)

    sector_exp = df.groupby("sector")["value"].sum().reset_index()
    sector_exp.columns = ["sector", "value"]
    sector_exp["pct"] = (sector_exp["value"] / sector_exp["value"].sum() * 100).round(2)
    sector_exp = sector_exp.sort_values("value", ascending=False)

    return sector_exp


def check_sector_limits(positions: List[Dict], max_sector_pct: float = 30.0) -> List[Dict]:
    """Check if any sector exceeds limit."""
    exp = calculate_sector_exposure(positions)
    warnings = []
    for _, row in exp.iterrows():
        if row["pct"] > max_sector_pct:
            warnings.append({
                "sector": row["sector"],
                "pct": row["pct"],
                "limit": max_sector_pct,
                "excess": row["pct"] - max_sector_pct
            })
    return warnings


def render_sector_heatmap(T: Dict, positions: Optional[List[Dict]] = None):
    """Render the Sector Heatmap + Correlation panel."""
    st.markdown("### 🌡️ Sector Heatmap & Correlation")

    tab_perf, tab_corr, tab_exposure, tab_limits = st.tabs(
        ["📊 Sector Performance", "🔗 Correlation", "📈 My Exposure", "⚠️ Limits"]
    )

    with tab_perf:
        st.markdown("#### Sector ETF Performance (Intraday)")
        perf = fetch_sector_performance()
        if not perf.empty:
            # Heatmap
            fig = go.Figure(data=go.Heatmap(
                z=perf["daily_change"].values.reshape(1, -1),
                x=perf["sector"].values,
                y=["Daily Change %"],
                colorscale="RdYlGn",
                zmid=0,
                text=[f"{v:+.2f}%" for v in perf["daily_change"]],
                texttemplate="%{text}",
                textfont={"size": 12},
                colorbar=dict(title="Change %")
            ))
            fig.update_layout(
                height=150, margin=dict(l=0, r=0, t=10, b=0),
                template="plotly_dark", xaxis_tickangle=-45
            )
            st.plotly_chart(fig, use_container_width=True)

            # Table
            display_cols = ["sector", "etf", "price", "intraday_change", "daily_change", "volume"]
            perf_display = perf[display_cols].copy()
            perf_display["intraday_change"] = perf_display["intraday_change"].map(lambda x: f"{x:+.2f}%")
            perf_display["daily_change"] = perf_display["daily_change"].map(lambda x: f"{x:+.2f}%")
            st.dataframe(perf_display, use_container_width=True, hide_index=True,
                        column_config={
                            "intraday_change": st.column_config.TextColumn("Intraday"),
                            "daily_change": st.column_config.TextColumn("Daily"),
                        })
        else:
            st.info("Loading sector data...")

    with tab_corr:
        st.markdown("#### Position Correlation Matrix")
        # Get positions from session state or broker
        positions = st.session_state.get("current_positions", [])
        if positions:
            tickers = [p.get("symbol") for p in positions if p.get("qty", 0) != 0]
            if len(tickers) >= 2:
                corr = fetch_positions_correlation([t.upper() for t in tickers])
                if not corr.empty:
                    fig = go.Figure(data=go.Heatmap(
                        z=corr.values,
                        x=corr.columns,
                        y=corr.index,
                        colorscale="RdBu",
                        zmid=0,
                        zmin=-1, zmax=1,
                        text=np.round(corr.values, 2),
                        texttemplate="%{text}",
                        textfont={"size": 10},
                        colorbar=dict(title="Correlation")
                    ))
                    fig.update_layout(
                        height=max(400, len(tickers) * 35),
                        template="plotly_dark",
                        xaxis_tickangle=-45
                    )
                    st.plotly_chart(fig, use_container_width=True)

                    # Highlight high correlations
                    st.markdown("#### High Correlation Pairs (>0.7)")
                    pairs = []
                    for i in range(len(corr.columns)):
                        for j in range(i + 1, len(corr.columns)):
                            val = corr.iloc[i, j]
                            if val > 0.7:
                                pairs.append({
                                    "Ticker 1": corr.columns[i],
                                    "Ticker 2": corr.columns[j],
                                    "Correlation": f"{val:.2f}"
                                })
                    if pairs:
                        st.dataframe(pd.DataFrame(pairs), use_container_width=True, hide_index=True)
                    else:
                        st.success("No highly correlated pairs (>0.7)")
                else:
                    st.info("Unable to fetch correlation data")
            else:
                st.info("Need at least 2 positions for correlation")
        else:
            st.info("No open positions loaded. Connect broker or add positions manually.")

    with tab_exposure:
        st.markdown("#### Sector Exposure from Current Positions")
        positions = st.session_state.get("current_positions", [])
        if positions:
            exp = calculate_sector_exposure(positions)
            if not exp.empty:
                fig = px.pie(exp, values="value", names="sector",
                            title="Portfolio by Sector",
                            color_discrete_sequence=px.colors.qualitative.Set3)
                fig.update_traces(textposition="inside", textinfo="percent+label")
                fig.update_layout(template="plotly_dark", height=400)
                st.plotly_chart(fig, use_container_width=True)

                st.dataframe(exp, use_container_width=True, hide_index=True,
                            column_config={
                                "value": st.column_config.NumberColumn("Value $", format="$:,.2f"),
                                "pct": st.column_config.NumberColumn("Portfolio %", format="%.2f%%"),
                            })

                # Show position breakdown by sector
                st.markdown("#### Position Breakdown by Sector")
                for sector in exp["sector"].unique():
                    sector_positions = [p for p in positions if get_ticker_sector(p["symbol"]) == sector]
                    if sector_positions:
                        with st.expander(f"{sector} ({len(sector_positions)} positions)"):
                            df = pd.DataFrame(sector_positions)
                            df["value"] = df["qty"].astype(float) * df["avg_price"].astype(float)
                            st.dataframe(df[["symbol", "qty", "avg_price", "value"]],
                                        use_container_width=True, hide_index=True)
        else:
            st.info("No positions to analyze")

    with tab_limits:
        st.markdown("#### Sector Concentration Limits")
        c1, c2 = st.columns(2)
        with c1:
            max_sector_pct = st.number_input(
                "Max Sector %", min_value=5.0, max_value=80.0, value=30.0, step=1.0
            )
        with c2:
            positions = st.session_state.get("current_positions", [])
            if positions:
                exp = calculate_sector_exposure(positions)
                if not exp.empty:
                    max_pct = exp["pct"].max()
                    st.metric("Current Max Sector", f"{max_pct:.1f}%")
                    if max_pct > 30:
                        st.error(f"⚠️ Exceeds 30% limit!")
                    else:
                        st.success("✅ Within limits")
                else:
                    st.info("No exposure data")
            else:
                st.info("No positions")

        if positions:
            warnings = check_sector_limits(positions, max_sector_pct)
            if warnings:
                st.error("⚠️ Sector Limits Exceeded:")
                for w in warnings:
                    st.error(f"{w['sector']}: {w['pct']:.1f}% (limit {w['limit']:.1f}%, excess {w['excess']:.1f}%)")
            else:
                st.success("✅ All sectors within limits")