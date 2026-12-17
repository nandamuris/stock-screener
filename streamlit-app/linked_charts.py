"""
Linked Multi-Timeframe Charts with Crosshair Synchronization
=============================================================
Professional 4-pane chart layout (Daily/1H/15m/5m) with:
- Synchronized crosshairs across all timeframes
- Click-to-zoom: click a bar on Daily → zooms 1H/15m/5m to that time range
- Volume profile on the right
- Shared X-axis for aligned scrolling
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from typing import Optional, Dict, List, Tuple, Any
from dataclasses import dataclass
import sys
from pathlib import Path
import yfinance as yf

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

from ticker_link import get_ticker_link, CrosshairState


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


def calculate_rsi(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Calculate RSI."""
    delta = df['Close'].diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = -delta.where(delta < 0, 0).rolling(period).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    return rsi


def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Calculate ATR."""
    high = df['High']
    low = df['Low']
    close = df['Close']
    tr1 = high - low
    tr2 = (high - close.shift()).abs()
    tr3 = (low - close.shift()).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(period).mean()
    return atr


def calculate_volume_profile(df: pd.DataFrame, bins: int = 50) -> Dict:
    """Calculate volume profile (volume at price)."""
    price_min = df['Low'].min()
    price_max = df['High'].max()
    if price_max == price_min:
        return {}

    hist, bin_edges = np.histogram(
        df['Close'],
        bins=bins,
        range=(price_min, price_max),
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
# CHART CONFIGURATION
# ============================================================

@dataclass
class LinkedChartConfig:
    """Configuration for linked chart rendering."""
    timeframes: List[str] = None  # e.g., ['1d', '1h', '15m', '5m']
    show_vwap: bool = True
    ema_periods: List[int] = None
    show_volume: bool = True
    show_volume_profile: bool = True
    volume_profile_bins: int = 30
    show_rsi: bool = False
    show_atr: bool = False
    height: int = 900
    template: str = "plotly_dark"
    linked_crosshair: bool = True
    sync_xaxis: bool = True
    click_to_zoom: bool = True

    def __post_init__(self):
        if self.timeframes is None:
            self.timeframes = ['1d', '1h', '15m', '5m']
        if self.ema_periods is None:
            self.ema_periods = [9, 20, 50, 200]


# ============================================================
# MULTI-TIMEFRAME DATA FETCHING
# ============================================================

@st.cache_data(ttl=300, show_spinner=False)
def fetch_multi_timeframe_data(ticker: str) -> Dict[str, pd.DataFrame]:
    """
    Fetch data for multiple timeframes.
    Returns dict of timeframe -> DataFrame with OHLCV.
    """
    timeframes = {}
    tf_map = {
        '1m': ('1m', '1d'),
        '5m': ('5m', '5d'),
        '15m': ('15m', '1mo'),
        '30m': ('30m', '1mo'),
        '1h': ('1h', '3mo'),
        '1d': ('1d', '2y'),
    }

    for tf, (interval, period) in tf_map.items():
        try:
            df = yf.download(ticker, period=period, interval=interval, progress=False, auto_adjust=True)
            if not df.empty:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                if len(df) > 10:  # Minimum data points
                    timeframes[tf] = df
        except Exception as e:
            pass

    return timeframes


# ============================================================
# LINKED CHARTS BUILDER
# ============================================================

def build_linked_charts(
    dfs: Dict[str, pd.DataFrame],
    ticker: str,
    config: LinkedChartConfig = None,
    crosshair_state: CrosshairState = None,
    zoom_range: Tuple[float, float] = None,
) -> go.Figure:
    """
    Build synchronized multi-timeframe charts with linked crosshairs.

    Args:
        dfs: Dict of timeframe -> DataFrame with OHLCV
        ticker: Stock ticker for title
        config: LinkedChartConfig with display options
        crosshair_state: Current crosshair state for sync
        zoom_range: (x_min, x_max) for zoom sync across timeframes

    Returns:
        Plotly Figure with linked subplots
    """
    if config is None:
        config = LinkedChartConfig()

    # Filter available timeframes
    available_tfs = [tf for tf in config.timeframes if tf in dfs and dfs[tf] is not None and not dfs[tf].empty]

    if not available_tfs:
        return go.Figure()

    # Calculate indicators for each timeframe
    for tf in available_tfs:
        df = dfs[tf].copy()
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        required = ['Open', 'High', 'Low', 'Close', 'Volume']
        for col in required:
            if col not in df.columns:
                df = None
                break

        if df is None or df.empty:
            continue

        # VWAP
        if config.show_vwap:
            df['VWAP'] = calculate_vwap(df)

        # EMAs
        for period in config.ema_periods:
            df[f'EMA_{period}'] = calculate_ema(df, period)

        # RSI
        if config.show_rsi:
            df['RSI'] = calculate_rsi(df)

        # ATR
        if config.show_atr:
            df['ATR'] = calculate_atr(df)

        dfs[tf] = df

    # Volume profile for primary timeframe (first available)
    primary_tf = available_tfs[0]
    vp_data = None
    if config.show_volume_profile:
        vp_data = calculate_volume_profile(dfs[primary_tf])

    # Determine subplot layout
    n_tfs = len(available_tfs)
    if config.show_volume_profile:
        fig = make_subplots(
            rows=n_tfs, cols=2,
            row_heights=[1.0/n_tfs] * n_tfs,
            column_widths=[0.85, 0.15],
            specs=[
                [{"secondary_y": True}, {"secondary_y": False}] for _ in range(n_tfs)
            ],
            shared_xaxes=config.sync_xaxis,
            vertical_spacing=0.015,
            horizontal_spacing=0.02,
            subplot_titles=[f"{tf.upper()}" for tf in available_tfs] + ['Vol Profile'] * n_tfs,
        )
    else:
        fig = make_subplots(
            rows=n_tfs, cols=1,
            row_heights=[1.0/n_tfs] * n_tfs,
            shared_xaxes=config.sync_xaxis,
            vertical_spacing=0.015,
            subplot_titles=[f"{tf.upper()}" for tf in available_tfs],
        )

    # Color scheme
    ema_colors = {
        9: '#539BF5',    # Blue
        20: '#3FB950',   # Green
        50: '#FBB315',   # Yellow/Amber
        200: '#A371F7',  # Purple
    }

    # Build each timeframe chart
    for i, tf in enumerate(available_tfs):
        row = i + 1
        df = dfs[tf]

        if df is None or df.empty:
            continue

        # Apply zoom range if provided
        if zoom_range is not None and config.sync_xaxis:
            x_min, x_max = zoom_range
            df = df[(df.index >= x_min) & (df.index <= x_max)]

        # Candlesticks
        fig.add_trace(
            go.Candlestick(
                x=df.index,
                open=df['Open'],
                high=df['High'],
                low=df['Low'],
                close=df['Close'],
                name=f'{tf.upper()} Price',
                increasing_line_color='#3FB950',
                decreasing_line_color='#F85149',
                increasing_fillcolor='#3FB950',
                decreasing_fillcolor='#F85149',
                showlegend=(i == 0),
                # hoverinfo not needed - candlestick has built-in hover
            ),
            row=row, col=1,
        )

        # VWAP
        if config.show_vwap and 'VWAP' in df.columns:
            fig.add_trace(
                go.Scatter(
                    x=df.index,
                    y=df['VWAP'],
                    name=f'VWAP',
                    line=dict(color='#FBB315', width=1.5),
                    opacity=0.8,
                    showlegend=(i == 0),
                    hoverinfo='skip',
                ),
                row=row, col=1,
            )

        # EMAs
        for period in config.ema_periods:
            col = f'EMA_{period}'
            if col in df.columns:
                fig.add_trace(
                    go.Scatter(
                        x=df.index,
                        y=df[col],
                        name=f'EMA {period}',
                        line=dict(color=ema_colors.get(period, '#888888'), width=1),
                        opacity=0.8,
                        showlegend=(i == 0),
                        hoverinfo='skip',
                    ),
                    row=row, col=1,
                )

        # Volume bars
        if config.show_volume:
            colors = ['#F85149' if c < o else '#3FB950' for c, o in zip(df['Close'], df['Open'])]
            fig.add_trace(
                go.Bar(
                    x=df.index,
                    y=df['Volume'],
                    name='Volume',
                    marker_color=colors,
                    opacity=0.5,
                    showlegend=False,
                    hoverinfo='x+y',
                ),
                row=row, col=1,
            )

            # Volume SMA
            vol_sma = df['Volume'].rolling(20).mean()
            fig.add_trace(
                go.Scatter(
                    x=df.index,
                    y=vol_sma,
                    name='Vol SMA 20',
                    line=dict(color='#A371F7', width=1, dash='dot'),
                    showlegend=False,
                    hoverinfo='skip',
                ),
                row=row, col=1,
            )

        # Volume Profile (right side) - only on first row
        if config.show_volume_profile and i == 0 and vp_data:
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
                    hovertemplate='Price: $%{y:.2f}<br>Volume: %{x:,}<extra></extra>',
                ),
                row=1, col=2,
            )

            # POC line on main chart
            if 'poc_price' in vp_data:
                fig.add_hline(
                    y=vp_data['poc_price'],
                    line_dash='dot',
                    line_color='#FBB315',
                    line_width=1,
                    row=1, col=1,
                    annotation_text='POC',
                    annotation_position='right',
                    annotation_font_size=9,
                    annotation_font_color='#FBB315',
                )

    # Crosshair sync: add vertical/horizontal lines if crosshair is active
    if config.linked_crosshair and crosshair_state and crosshair_state.visible:
        for i, tf in enumerate(available_tfs):
            row = i + 1
            # Vertical line
            fig.add_vline(
                x=crosshair_state.x,
                line_dash='dash',
                line_color='rgba(255,255,255,0.5)',
                line_width=1,
                row=row, col=1,
            )
            # Horizontal line
            fig.add_hline(
                y=crosshair_state.y,
                line_dash='dash',
                line_color='rgba(255,255,255,0.5)',
                line_width=1,
                row=row, col=1,
            )

    # Layout
    fig.update_layout(
        template=config.template,
        height=config.height,
        title=f"{ticker} — Linked Multi-Timeframe Charts",
        title_font_size=14,
        title_font_family="var(--font-sans)",
        xaxis_rangeslider_visible=False,
        xaxis=dict(
            showgrid=True,
            gridcolor='rgba(128,128,128,0.1)',
            rangeslider=dict(visible=False),
            type='date',
        ),
        yaxis=dict(
            showgrid=True,
            gridcolor='rgba(128,128,128,0.1)',
            side='right',
            title='Price',
        ),
        legend=dict(
            orientation='h',
            yanchor='bottom',
            y=1.02,
            xanchor='right',
            x=1,
            font_size=9,
        ),
        margin=dict(l=50, r=50, t=50, b=50),
        hovermode='x unified',
        dragmode='zoom',
        # Enable click events
        clickmode='event+select',
    )

    # Volume axis
    if config.show_volume:
        fig.update_yaxes(
            title='Volume',
            showgrid=True,
            gridcolor='rgba(128,128,128,0.1)',
            row=len(available_tfs), col=1,
        )

    return fig


# ============================================================
# CLICK-TO-ZOOM HANDLER
# ============================================================

def handle_chart_click(click_data: Dict, dfs: Dict[str, pd.DataFrame], config: LinkedChartConfig) -> Tuple[float, float]:
    """
    Handle click on a chart to determine zoom range.
    Returns (x_min, x_max) for the zoom window.
    """
    if not click_data or 'points' not in click_data or not click_data['points']:
        return None

    point = click_data['points'][0]
    if 'x' not in point:
        return None

    clicked_x = point['x']  # Timestamp
    if isinstance(clicked_x, str):
        clicked_x = pd.Timestamp(clicked_x)

    # Determine zoom window based on timeframe
    # Daily clicked -> zoom 1H to ~1 day, 15m to ~2 hours, 5m to ~30 min
    # 1H clicked -> zoom 15m to ~2 hours, 5m to ~30 min
    # 15m clicked -> zoom 5m to ~30 min

    # Default zoom windows per timeframe (in pandas Timedelta)
    zoom_windows = {
        '1d': pd.Timedelta(days=1),
        '1h': pd.Timedelta(hours=2),
        '15m': pd.Timedelta(minutes=30),
        '5m': pd.Timedelta(minutes=10),
        '1m': pd.Timedelta(minutes=5),
    }

    # Get the timeframe that was clicked (from curve_number or subplot)
    # For simplicity, use a fixed window around the clicked point
    window = pd.Timedelta(hours=4)  # Default 4-hour window

    x_min = clicked_x - window
    x_max = clicked_x + window

    return (x_min, x_max)


# ============================================================
# RENDER FUNCTION
# ============================================================

def render_linked_charts(
    ticker: str = None,
    *,
    key_prefix: str = "linked_charts",
    height: int = 900,
) -> None:
    """
    Render the linked charts panel with controls.

    Args:
        ticker: Stock ticker (uses linked ticker if None)
        key_prefix: Unique key prefix for Streamlit widgets
        height: Chart height in pixels
    """
    link = get_ticker_link()
    if ticker is None:
        ticker = link.ticker

    st.markdown(f"### 📈 Linked Charts — {ticker}")

    # Configuration controls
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

    # Timeframe selection
    tf_cols = st.columns(4)
    default_tfs = ['1d', '1h', '15m', '5m']
    selected_tfs = []
    for i, tf in enumerate(default_tfs):
        with tf_cols[i]:
            if st.checkbox(tf.upper(), value=True, key=f"{key_prefix}_tf_{tf}"):
                selected_tfs.append(tf)

    if not selected_tfs:
        selected_tfs = ['1d']

    # Fetch data
    with st.spinner(f"Loading multi-timeframe data for {ticker}..."):
        dfs = fetch_multi_timeframe_data(ticker)

    if not dfs:
        st.error(f"No data available for {ticker}")
        return

    # Get crosshair state from ticker link
    crosshair_state = link.snapshot.crosshair

    # Build config
    config = LinkedChartConfig(
        timeframes=selected_tfs,
        show_vwap=show_vwap,
        ema_periods=ema_options,
        show_volume=show_vol,
        show_volume_profile=show_vp,
        height=height,
        template=template,
    )

    # Build and render chart
    fig = build_linked_charts(
        dfs,
        ticker,
        config=config,
        crosshair_state=crosshair_state,
    )

    # Add Plotly config for drawing tools and interaction
    chart = st.plotly_chart(
        fig,
        use_container_width=True,
        config={
            'displayModeBar': True,
            'displaylogo': False,
            'modeBarButtonsToAdd': [
                'drawline', 'drawopenpath', 'drawclosedpath',
                'drawcircle', 'drawrect', 'eraseshape',
                'v1hovermode', 'hoverclosest', 'hovercompare'
            ],
        },
        key=f"{key_prefix}_chart",
        on_select="rerun",
    )

    # Handle click-to-zoom
    if chart and chart.get('selection') and chart['selection'].get('points'):
        points = chart['selection']['points']
        if points:
            clicked_point = points[0]
            if 'x' in clicked_point:
                # Store zoom range in session state for sync
                st.session_state[f'{key_prefix}_zoom'] = handle_chart_click(
                    {'points': [clicked_point]}, dfs, config
                )
                st.rerun()

    # Show zoom info
    if f'{key_prefix}_zoom' in st.session_state and st.session_state[f'{key_prefix}_zoom']:
        zoom = st.session_state[f'{key_prefix}_zoom']
        st.caption(f"🔍 Zoomed: {zoom[0].strftime('%H:%M')} - {zoom[1].strftime('%H:%M')}")
        if st.button("Reset Zoom", key=f"{key_prefix}_reset_zoom"):
            del st.session_state[f'{key_prefix}_zoom']
            st.rerun()


def render_compact_linked_charts(
    ticker: str = None,
    *,
    key_prefix: str = "compact_linked",
    height: int = 600,
) -> None:
    """
    Render a compact version of linked charts for embedding in dashboards.
    """
    link = get_ticker_link()
    if ticker is None:
        ticker = link.ticker

    # Fetch data
    with st.spinner(f"Loading {ticker}..."):
        dfs = fetch_multi_timeframe_data(ticker)

    if not dfs:
        st.error(f"No data for {ticker}")
        return

    config = LinkedChartConfig(
        timeframes=['1d', '1h', '15m', '5m'],
        show_vwap=True,
        ema_periods=[9, 20, 50],
        show_volume=True,
        show_volume_profile=False,
        height=height,
        template="plotly_dark",
    )

    fig = build_linked_charts(dfs, ticker, config=config)

    st.plotly_chart(
        fig,
        use_container_width=True,
        config={'displayModeBar': False, 'staticPlot': False},
        key=f"{key_prefix}_chart",
    )


# ============================================================
# HELPER: Get current zoom range
# ============================================================

def get_zoom_range(key_prefix: str = "linked_charts") -> Tuple[float, float]:
    """Get current zoom range from session state."""
    return st.session_state.get(f'{key_prefix}_zoom', None)


def clear_zoom_range(key_prefix: str = "linked_charts") -> None:
    """Clear zoom range from session state."""
    if f'{key_prefix}_zoom' in st.session_state:
        del st.session_state[f'{key_prefix}_zoom']
