"""
Multi-Chart Layouts — TradingView-style grid layouts with synchronized charts.
=============================================================================
Additive module: provides layout templates and chart builders that can be
dropped into any existing tab. Does not modify existing code.

Usage:
    from multi_chart_layout import render_multi_chart_layout
    render_multi_chart_layout(df, tickers=['AAPL','MSFT'], layout='2x2')
"""

from __future__ import annotations

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from chart_theme import apply_theme, make_candlestick, enable_crosshair_sync
from typing import List, Optional, Dict, Any


LAYOUTS = {
    "1x1": {"rows": 1, "cols": 1, "title": "Single Chart"},
    "1x2": {"rows": 1, "cols": 2, "title": "Two Charts Side-by-Side"},
    "2x1": {"rows": 2, "cols": 1, "title": "Two Charts Stacked"},
    "2x2": {"rows": 2, "cols": 2, "title": "Four-Panel Grid"},
    "1x3": {"rows": 1, "cols": 3, "title": "Three Charts Row"},
    "3x1": {"rows": 3, "cols": 1, "title": "Three Charts Stacked"},
}


def render_multi_chart_layout(
    data: Dict[str, pd.DataFrame],
    layout: str = "2x2",
    theme_name: str = "dark",
    show_volume: bool = True,
    sync_group: str = "multi_chart",
) -> None:
    """Render a multi-chart grid layout.

    Args:
        data: Dict of ticker -> OHLCV DataFrame
        layout: One of LAYOUTS keys
        theme_name: 'dark' or 'light'
        show_volume: Show volume bars below each chart
        sync_group: Crosshair sync group id
    """
    if layout not in LAYOUTS:
        layout = "2x2"
    cfg = LAYOUTS[layout]
    rows, cols = cfg["rows"], cfg["cols"]
    tickers = list(data.keys())[:rows * cols]

    if not tickers:
        st.warning("No data provided for multi-chart layout.")
        return

    # Build subplots
    fig = make_subplots(
        rows=rows, cols=cols,
        shared_xaxes=True,
        shared_yaxes=False,
        vertical_spacing=0.04,
        horizontal_spacing=0.03,
        subplot_titles=tickers,
    )

    for idx, ticker in enumerate(tickers):
        r = idx // cols + 1
        c = idx % cols + 1
        df = data[ticker]
        if df is None or df.empty:
            continue

        # Candlestick
        make_candlestick(fig, df, row=r, col=c, name=ticker, theme_name=theme_name)

        # Volume
        if show_volume and "Volume" in df.columns:
            colors = ["#3FB950" if df["Close"].iloc[i] >= df["Open"].iloc[i] else "#F85149"
                      for i in range(len(df))]
            fig.add_trace(
                go.Bar(x=df.index, y=df["Volume"], marker_color=colors, name=f"{ticker} Vol",
                       showlegend=False, opacity=0.5),
                row=r, col=c,
            )

    # Apply theme + crosshair sync
    apply_theme(fig, theme_name=theme_name, enable_sync=True, sync_group=sync_group,
                height=200 * rows + 50)
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": True})


def render_layout_selector(key: str = "multi_chart_layout") -> str:
    """Render a layout selector and return the chosen layout key."""
    options = list(LAYOUTS.keys())
    labels = [f"{LAYOUTS[k]['title']} ({k})" for k in options]
    idx = st.selectbox("Layout", options=range(len(options)), format_func=lambda i: labels[i],
                       key=key, index=3)
    return options[idx]


def render_chart_popout(ticker: str, df: pd.DataFrame, theme_name: str = "dark") -> None:
    """Render a single chart in a pop-out expander for multi-monitor setups."""
    with st.expander(f"📊 {ticker} — Pop-out Chart", expanded=True):
        fig = go.Figure()
        make_candlestick(fig, df, theme_name=theme_name)
        apply_theme(fig, theme_name=theme_name, height=400)
        st.plotly_chart(fig, use_container_width=True)


def save_layout(name: str, layout: str, tickers: List[str]) -> None:
    """Save a named layout to session state for later recall."""
    if "saved_layouts" not in st.session_state:
        st.session_state["saved_layouts"] = {}
    st.session_state["saved_layouts"][name] = {"layout": layout, "tickers": tickers}


def load_layout(name: str) -> Optional[Dict[str, Any]]:
    """Load a saved layout by name."""
    return st.session_state.get("saved_layouts", {}).get(name)
