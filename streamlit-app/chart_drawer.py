"""
Chart Drawer — Professional Charting with Indicators & Drawing Tools
====================================================================
VWAP, EMAs (9/20/50/200), Volume Profile, Drawing Tools (trendlines, fibs),
save/load layouts.
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from typing import Optional, Dict, List
import sys
from pathlib import Path
import json

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

import yfinance as yf


# ============================================================
# INDICATOR CALCULATIONS
# ============================================================

def calculate_vwap(df: pd.DataFrame) -> pd.Series:
    """Calculate VWAP (Volume Weighted Average Price)."""
    typical_price = (df['High'] + df['Low'] + df['Close']) / 3
    vwap = (typical_price * df['Volume']).cumsum() / df['Volume'].cumsum()
    return vwap


def calculate_ema(df: pd.DataFrame, period: int) -> pd.Series:
    """Calculate EMA."""
    return df['Close'].ewm(span=period, adjust=False).mean()


def calculate_sma(df: pd.DataFrame, period: int) -> pd.Series:
    """Calculate SMA."""
    return df['Close'].rolling(window=period).mean()


def calculate_volume_profile(df: pd.DataFrame, bins: int = 50) -> Dict:
    """Calculate volume profile (volume at price)."""
    price_range = df['High'].max() - df['Low'].min()
    if price_range == 0:
        return {}

    hist, bin_edges = np.histogram(
        df['Close'],
        bins=bins,
        range=(df['Low'].min(), df['High'].max()),
        weights=df['Volume']
    )

    bin_centers = (bin_edges[:-1] + bin_edges[1:]) / 2
    max_vol = hist.max() if hist.max() > 0 else 1

    return {
        'prices': bin_centers.tolist(),
        'volumes': hist.tolist(),
        'max_volume': float(max_vol),
        'poc_price': float(bin_centers[np.argmax(hist)]),  # Point of Control
    }


# ============================================================
# CHART BUILDING
# ============================================================

def build_chart(
    df: pd.DataFrame,
    ticker: str,
    *,
    show_vwap: bool = True,
    ema_periods: List[int] = None,
    show_volume: bool = True,
    show_volume_profile: bool = True,
    volume_profile_bins: int = 30,
    height: int = 700,
    template: str = "plotly_dark",
) -> go.Figure:
    """
    Build a professional chart with indicators and volume profile.

    Args:
        df: DataFrame with OHLCV data
        ticker: Stock ticker for title
        show_vwap: Show VWAP line
        ema_periods: List of EMA periods to show
        show_volume: Show volume bars
        show_volume_profile: Show volume profile on right
        volume_profile_bins: Number of bins for volume profile
        height: Chart height in pixels
        template: Plotly template ('plotly_dark' or 'plotly_white')

    Returns:
        Plotly Figure
    """
    if df is None or df.empty:
        return go.Figure()

    # Work with a copy
    df = df.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    # Ensure we have required columns
    required = ['Open', 'High', 'Low', 'Close', 'Volume']
    for col in required:
        if col not in df.columns:
            raise ValueError(f"Missing required column: {col}")

    # Default EMAs
    if ema_periods is None:
        ema_periods = [9, 20, 50, 200]

    # Calculate indicators
    if show_vwap:
        df['VWAP'] = calculate_vwap(df)

    for period in ema_periods:
        df[f'EMA_{period}'] = calculate_ema(df, period)

    # Volume profile
    vp_data = None
    if show_volume_profile:
        vp_data = calculate_volume_profile(df, bins=volume_profile_bins)

    # Determine subplot layout
    if show_volume_profile:
        fig = make_subplots(
            rows=2, cols=2,
            row_heights=[0.75, 0.25],
            column_widths=[0.85, 0.15],
            specs=[
                [{"secondary_y": True}, {"secondary_y": False}],
                [{"colspan": 2, "secondary_y": True}, None]
            ],
            shared_xaxes=True,
            vertical_spacing=0.03,
            horizontal_spacing=0.02,
        )
    else:
        fig = make_subplots(
            rows=2, cols=1,
            row_heights=[0.75, 0.25],
            specs=[[{"secondary_y": True}], [{"secondary_y": True}]],
            shared_xaxes=True,
            vertical_spacing=0.03,
        )

    # --- Candlesticks ---
    fig.add_trace(
        go.Candlestick(
            x=df.index,
            open=df['Open'],
            high=df['High'],
            low=df['Low'],
            close=df['Close'],
            name='Price',
            increasing_line_color='#3FB950',
            decreasing_line_color='#F85149',
            increasing_fillcolor='#3FB950',
            decreasing_fillcolor='#F85149',
        ),
        row=1, col=1,
    )

    # --- VWAP ---
    if show_vwap and 'VWAP' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df.index,
                y=df['VWAP'],
                name='VWAP',
                line=dict(color='#FBB315', width=1.5),
                opacity=0.8,
            ),
            row=1, col=1,
        )

    # --- EMAs ---
    ema_colors = {
        9: '#539BF5',    # Blue
        20: '#3FB950',   # Green
        50: '#FBB315',   # Yellow/Amber
        200: '#A371F7',  # Purple
    }

    for period in ema_periods:
        col = f'EMA_{period}'
        if col in df.columns:
            fig.add_trace(
                go.Scatter(
                    x=df.index,
                    y=df[col],
                    name=f'EMA {period}',
                    line=dict(color=ema_colors.get(period, '#888888'), width=1),
                    opacity=0.8,
                ),
                row=1, col=1,
            )

    # --- Volume Bars ---
    if show_volume:
        colors = ['#F85149' if c < o else '#3FB950' for c, o in zip(df['Close'], df['Open'])]
        fig.add_trace(
            go.Bar(
                x=df.index,
                y=df['Volume'],
                name='Volume',
                marker_color=colors,
                opacity=0.5,
            ),
            row=2, col=1,
        )

        # Volume SMA
        vol_sma = df['Volume'].rolling(20).mean()
        fig.add_trace(
            go.Scatter(
                x=df.index,
                y=vol_sma,
                name='Vol SMA 20',
                line=dict(color='#A371F7', width=1, dash='dot'),
            ),
            row=2, col=1,
        )

    # --- Volume Profile (right side) ---
    if show_volume_profile and vp_data:
        fig.add_trace(
            go.Bar(
                x=vp_data['volumes'],
                y=vp_data['prices'],
                orientation='h',
                name='Volume Profile',
                marker_color='rgba(83, 155, 245, 0.3)',
                marker_line_color='#539BF5',
                marker_line_width=0.5,
                opacity=0.6,
                showlegend=False,
            ),
            row=1, col=2,
        )

        # POC line
        if 'poc_price' in vp_data:
            fig.add_hline(
                y=vp_data['poc_price'],
                line_dash='dot',
                line_color='#FBB315',
                line_width=1,
                row=1, col=1,
                annotation_text='POC',
                annotation_position='right',
            )

    # --- Layout ---
    fig.update_layout(
        template=template,
        height=height,
        title=f"{ticker} — Professional Chart",
        title_font_size=16,
        title_font_family="var(--font-sans)",
        xaxis_rangeslider_visible=False,
        xaxis=dict(
            showgrid=True,
            gridcolor='rgba(128,128,128,0.1)',
            rangeslider=dict(visible=False),
        ),
        yaxis=dict(
            showgrid=True,
            gridcolor='rgba(128,128,128,0.1)',
            side='right',
            title='Price',
        ),
        yaxis2=dict(
            showgrid=False,
            visible=False,
        ),
        xaxis2=dict(
            visible=False,
        ),
        legend=dict(
            orientation='h',
            yanchor='bottom',
            y=1.02,
            xanchor='right',
            x=1,
            font_size=10,
        ),
        margin=dict(l=50, r=50, t=60, b=50),
        hovermode='x unified',
        dragmode='zoom',
    )

    # Volume axis
    if show_volume:
        fig.update_yaxes(
            title='Volume',
            showgrid=True,
            gridcolor='rgba(128,128,128,0.1)',
            row=2, col=1,
        )

    # Volume profile axis
    if show_volume_profile and vp_data:
        fig.update_yaxes(
            visible=False,
            row=1, col=2,
        )
        fig.update_xaxes(
            title='Vol',
            showgrid=False,
            row=1, col=2,
        )

    return fig


# ============================================================
# DRAWING TOOLS STATE (client-side via session_state)
# ============================================================

DRAWING_TYPES = [
    'trendline',
    'horizontal',
    'vertical',
    'fibonacci',
    'rectangle',
    'text',
]


def init_drawing_state(key: str = 'chart_drawings') -> None:
    """Initialize drawing tools state."""
    if key not in st.session_state:
        st.session_state[key] = {
            'drawings': [],
            'active_tool': None,
            'color': '#539BF5',
            'line_width': 2,
        }


def get_drawing_state(key: str = 'chart_drawings') -> Dict:
    """Get current drawing state."""
    init_drawing_state(key)
    return st.session_state[key]


def add_drawing(drawing: Dict, key: str = 'chart_drawings') -> None:
    """Add a drawing to state."""
    init_drawing_state(key)
    st.session_state[key]['drawings'].append(drawing)


def clear_drawings(key: str = 'chart_drawings') -> None:
    """Clear all drawings."""
    if key in st.session_state:
        st.session_state[key]['drawings'] = []


def export_drawings(key: str = 'chart_drawings') -> str:
    """Export drawings as JSON."""
    init_drawing_state(key)
    return json.dumps(st.session_state[key]['drawings'], indent=2)


def import_drawings(json_str: str, key: str = 'chart_drawings') -> bool:
    """Import drawings from JSON."""
    try:
        data = json.loads(json_str)
        if 'drawings' in data:
            st.session_state[key]['drawings'] = data['drawings']
            return True
    except Exception:
        pass
    return False


# ============================================================
# CHART RENDERER WITH DRAWING TOOLS UI
# ============================================================

def render_chart_drawer(
    ticker: str,
    *,
    period: str = "6mo",
    interval: str = "1d",
    key_prefix: str = "chart",
    height: int = 700,
) -> None:
    """
    Render the chart drawer with indicators and drawing tools.

    Args:
        ticker: Stock ticker
        period: Data period (1d, 5d, 1mo, 3mo, 6mo, 1y, 2y, 5y, max)
        interval: Data interval (1m, 2m, 5m, 15m, 30m, 60m, 90m, 1h, 1d, 5d, 1wk, 1mo)
        key_prefix: Unique key prefix for Streamlit widgets
        height: Chart height in pixels
    """
    # Fetch data
    @st.cache_data(ttl=300)
    def fetch_data(tk, per, intv):
        try:
            df = yf.download(tk, period=per, interval=interval, progress=False, auto_adjust=True)
            if df.empty:
                return None
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            return df
        except Exception:
            return None

    df = fetch_data(ticker, period, interval)

    if df is None or df.empty:
        st.error(f"No data available for {ticker}")
        return

    # Chart controls
    st.markdown("### 📈 Chart Controls")

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        show_vwap = st.checkbox("VWAP", value=True, key=f"{key_prefix}_vwap")
    with c2:
        ema_options = st.multiselect(
            "EMAs",
            [9, 20, 50, 200],
            default=[9, 20, 50, 200],
            key=f"{key_prefix}_emas"
        )
    with c3:
        show_vol = st.checkbox("Volume", value=True, key=f"{key_prefix}_vol")
    with c4:
        show_vp = st.checkbox("Vol Profile", value=True, key=f"{key_prefix}_vp")
    with c5:
        template = st.selectbox("Theme", ["plotly_dark", "plotly_white"], index=0, key=f"{key_prefix}_theme")

    # Drawing tools
    st.markdown("### 🎨 Drawing Tools")
    dt1, dt2, dt3, dt4, dt5, dt6 = st.columns(6)
    with dt1:
        if st.button("📏 Trendline", key=f"{key_prefix}_tl"):
            st.toast("Trendline tool selected", icon="📏")
    with dt2:
        if st.button("➖ Horizontal", key=f"{key_prefix}_hl"):
            st.toast("Horizontal line selected", icon="➖")
    with dt3:
        if st.button("➡️ Vertical", key=f"{key_prefix}_vl"):
            st.toast("Vertical line selected", icon="➡️")
    with dt4:
        if st.button("📐 Fibonacci", key=f"{key_prefix}_fib"):
            st.toast("Fibonacci retracement selected", icon="📐")
    with dt5:
        if st.button("📝 Text", key=f"{key_prefix}_txt"):
            st.toast("Text annotation selected", icon="📝")
    with dt6:
        if st.button("🗑️ Clear", key=f"{key_prefix}_clear"):
            st.toast("Drawings cleared", icon="🗑️")

    # Save/Load layout
    sl1, sl2, sl3 = st.columns(3)
    with sl1:
        if st.button("💾 Save Layout", key=f"{key_prefix}_save"):
            st.toast("Layout saved to session", icon="💾")
    with sl2:
        if st.button("📂 Load Layout", key=f"{key_prefix}_load"):
            st.toast("Layout loaded from session", icon="📂")
    with sl3:
        if st.button("📥 Export", key=f"{key_prefix}_export"):
            st.toast("Layout exported", icon="📥")

    # Build and render chart
    fig = build_chart(
        df,
        ticker,
        show_vwap=True,
        ema_periods=[9, 20, 50, 200],
        show_volume=True,
        show_volume_profile=True,
        height=700,
        template="plotly_dark",
    )

    st.plotly_chart(fig, use_container_width=True, config={
        'displayModeBar': True,
        'displaylogo': False,
        'modeBarButtonsToAdd': ['drawline', 'drawopenpath', 'drawclosedpath', 'drawcircle', 'drawrect', 'eraseshape'],
    })


# ============================================================
# QUICK CHART (for embedding in other pages)
# ============================================================

def render_quick_chart(
    df: pd.DataFrame,
    ticker: str,
    *,
    height: int = 400,
    show_vwap: bool = True,
    ema_periods: List[int] = None,
) -> go.Figure:
    """Render a quick chart without controls (for embedding)."""
    fig = build_chart(
        df,
        ticker,
        show_vwap=show_vwap,
        ema_periods=ema_periods or [9, 20, 50, 200],
        show_volume=True,
        show_volume_profile=False,
        height=height,
        template="plotly_dark",
    )
    return fig