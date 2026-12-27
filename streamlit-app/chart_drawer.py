"""
Multi-Timeframe Linked Charts with Crosshair Sync
===================================================
Professional charting component with linked crosshairs across timeframes,
click-to-zoom, and synchronized tooltips.
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from typing import Optional, Dict, List, Tuple
from dataclasses import dataclass
import sys
from pathlib import Path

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


def calculate_rsi(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Calculate RSI."""
    delta = df['Close'].diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = -delta.where(delta < 0, 0).rolling(period).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    return rsi


def calculate_macd(df: pd.DataFrame, fast: int = 12, slow: int = 26, signal: int = 9):
    """Return (macd_line, signal_line, histogram) Series."""
    ema_fast = df['Close'].ewm(span=fast, adjust=False).mean()
    ema_slow = df['Close'].ewm(span=slow, adjust=False).mean()
    macd = ema_fast - ema_slow
    sig = macd.ewm(span=signal, adjust=False).mean()
    hist = macd - sig
    return macd, sig, hist


def calculate_bollinger(df: pd.DataFrame, period: int = 20, std: float = 2.0):
    """Return (middle, upper, lower) Series."""
    mid = df['Close'].rolling(period).mean()
    sd = df['Close'].rolling(period).std()
    upper = mid + std * sd
    lower = mid - std * sd
    return mid, upper, lower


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
# CHART BUILDING
# ============================================================

def build_chart(
    df: pd.DataFrame,
    ticker: str,
    *,
    config: Optional['ChartConfig'] = None,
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

    # Use config if provided
    if config is not None:
        show_vwap = config.show_vwap
        ema_periods = config.ema_periods
        show_volume = config.show_volume
        show_volume_profile = config.show_volume_profile
        volume_profile_bins = config.volume_profile_bins
        height = config.height
        template = config.template

    # Default EMAs
    if ema_periods is None:
        ema_periods = [9, 20, 50, 200]

    # Normalize: when no config passed, use the explicit kwargs/defaults.
    if config is None:
        # Keep keyword arguments authoritative; fall back to ChartConfig
        # defaults for anything not supplied, so callers may omit config.
        config = ChartConfig(
            show_vwap=show_vwap,
            ema_periods=ema_periods or [9, 20, 50, 200],
            show_volume=show_volume,
            show_volume_profile=show_volume_profile,
            volume_profile_bins=volume_profile_bins,
            height=height,
            template=template,
        )

    # Calculate indicators
    if config.show_vwap:
        df['VWAP'] = calculate_vwap(df)

    for period in config.ema_periods:
        df[f'EMA_{period}'] = calculate_ema(df, period)

    # Stochastic Oscillator
    if config.show_stochastic:
        stoch = calculate_stochastic(df, k_period=14, d_period=3)
        df['STOCH_K'] = stoch['k']
        df['STOCH_D'] = stoch['d']

    # ATR
    if config.show_atr:
        df['ATR'] = calculate_atr(df, period=14)

    # OBV
    if config.show_obv:
        df['OBV'] = calculate_obv(df, period=14)

    # Volume profile
    vp_data = None
    if config.show_volume_profile:
        vp_data = calculate_volume_profile(df, bins=volume_profile_bins)

    # Determine subplot layout
    if config.show_volume_profile:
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
    if config.show_vwap and 'VWAP' in df.columns:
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

    # --- Stochastic Oscillator ---
    if config.show_stochastic and 'STOCH_K' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df.index,
                y=df['STOCH_K'],
                name='Stoch K',
                line=dict(color='#FFB90F', width=1),
                secondary_y=True,
            ),
            row=1, col=1,
        )
    if config.show_stochastic and 'STOCH_D' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df.index,
                y=df['STOCH_D'],
                name='Stoch D',
                line=dict(color='#00D4AA', width=1),
                secondary_y=True,
            ),
            row=1, col=1,
        )

    # --- ATR ---
    if config.show_atr and 'ATR' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df.index,
                y=df['ATR'],
                name='ATR',
                line=dict(color='#FF6B6B', width=1),
                secondary_y=True,
            ),
            row=1, col=1,
        )

    # --- OBV ---
    if config.show_obv and 'OBV' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df.index,
                y=df['OBV'],
                name='OBV',
                line=dict(color='#7778DA', width=1),
                secondary_y=True,
            ),
            row=1, col=1,
        )

    # --- EMAs ---
@dataclass
class ChartConfig:
    """Configuration for chart rendering."""
    show_vwap: bool = True
    ema_periods: List[int] = None
    show_volume: bool = True
    show_volume_profile: bool = True
    volume_profile_bins: int = 30
    show_rsi: bool = False
    show_stochastic: bool = False
    show_atr: bool = False
    show_obv: bool = False
    height: int = 800
    template: str = "plotly_dark"
    linked_crosshair: bool = True
    sync_xaxis: bool = True

    def __post_init__(self):
        if self.ema_periods is None:
            self.ema_periods = [9, 20, 50, 200]


def build_multi_timeframe_chart(
    dfs: Dict[str, pd.DataFrame],
    ticker: str,
    config: ChartConfig = None,
    ticker_state: Dict = None,
) -> go.Figure:
    """
    Build synchronized multi-timeframe charts.

    Args:
        dfs: Dict of timeframe -> DataFrame with OHLCV
        ticker: Stock ticker for title
        config: ChartConfig with display options
        ticker_state: Shared state dict for crosshair sync

    Returns:
        Plotly Figure with linked subplots
    """
    if config is None:
        config=ChartConfig()

    # Define timeframes and their order
    timeframes = ['1d', '1h', '15m', '5m', '1m']
    available_tfs = [tf for tf in timeframes if tf in dfs and dfs[tf] is not None and not dfs[tf].empty]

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

    # Volume profile for primary timeframe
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
            vertical_spacing=0.02,
            horizontal_spacing=0.02,
            subplot_titles=[f"{tf}" for tf in available_tfs] + ['Vol Profile'] * n_tfs,
        )
    else:
        fig = make_subplots(
            rows=n_tfs, cols=1,
            row_heights=[1.0/n_tfs] * n_tfs,
            shared_xaxes=config.sync_xaxis,
            vertical_spacing=0.02,
            subplot_titles=[f"{tf}" for tf in available_tfs],
        )

    # Color scheme
    ema_colors = {
        9: '#539BF5',    # Blue
        20: '#3FB950',   # Green
        50: '#FBB315',   # Yellow/Amber
        200: '#A371F7',  # Purple
    }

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
                ),
                row=1, col=1,
            )

    # --- Volume Bars ---
    if config.show_volume:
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
    if config.show_volume_profile and vp_data:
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
        template=config.template,
        height=config.height,
        title=f"{ticker} — Professional Chart",
    )

    # Build each timeframe chart
    for i, tf in enumerate(available_tfs):
        row = i + 1
        df = dfs[tf]

        if df is None or df.empty:
            continue

        # Candlesticks
        fig.add_trace(
            go.Candlestick(
                x=df.index,
                open=df['Open'],
                high=df['High'],
                low=df['Low'],
                close=df['Close'],
                name=f'{tf} Price',
                increasing_line_color='#3FB950',
                decreasing_line_color='#F85149',
                increasing_fillcolor='#3FB950',
                decreasing_fillcolor='#F85149',
                showlegend=(i == 0),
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
                    marker_color=['#F85149' if c < o else '#3FB950' for c, o in zip(df['Close'], df['Open'])],
                    opacity=0.5,
                    showlegend=False,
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
                ),
                row=row, col=1,
            )

        # Volume Profile (right side)
        if config.show_volume_profile and i == 0:  # Only on first row for now
            vp_data = calculate_volume_profile(dfs[primary_tf])
            if vp_data:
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

        # RSI subplot (if enabled)
        if config.show_rsi and 'RSI' in dfs[tf].columns:
            fig.add_trace(
                go.Scatter(
                    x=df.index,
                    y=df['RSI'],
                    name='RSI',
                    line=dict(color='#A371F7', width=1),
                    yaxis=f'y{rsi_axis}' if (rsi_axis := row + n_tfs) else 'y',
                ),
                row=row, col=1,
            )

    # Layout
    fig.update_layout(
        template=config.template,
        height=config.height,
        title=f"{ticker} — Multi-Timeframe Charts",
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
    if config.show_volume:
        fig.update_yaxes(
            title='Volume',
            showgrid=True,
            gridcolor='rgba(128,128,128,0.1)',
            row=len(available_tfs), col=1,
        )

    # Volume profile axis
    if config.show_volume_profile and vp_data:
        fig.update_yaxes(
            visible=False,
            row=1, col=2,
        )
        fig.update_xaxes(
            title='Vol',
            showgrid=False,
            row=len(available_tfs), col=1,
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
# QUICK CHART (for embedding)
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
    fig = build_multi_timeframe_chart(
        { '1d': df },
        ticker,
        config=ChartConfig(
            height=400,
            show_vwap=show_vwap,
            ema_periods=ema_periods or [9, 20, 50, 200],
            show_volume=True,
            show_volume_profile=False,
        ),
    )
    return fig


# ============================================================
# CHART RENDERER WITH CONTROLS
# ============================================================

def render_chart_drawer(
    ticker: str,
    *,
    period: str = "6mo",
    interval: str = "1d",
    key_prefix: str = "chart",
    height: int = 700,
    multi_timeframe: bool = True,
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

    # Fetch data for multiple timeframes
    @st.cache_data(ttl=300)
    def fetch_multi_tf_data(tk, per, intv):
        timeframes = {}
        tf_map = {
            '1m': ('1m', '1d'),
            '5m': ('5m', '5d'),
            '15m': ('15m', '1mo'),
            '1h': ('1h', '3mo'),
            '1d': ('1d', '2y'),
        }

        for tf, (intv, per) in tf_map.items():
            try:
                df = yf.download(tk, period=per, interval=intv, progress=False, auto_adjust=True)
                if not df.empty:
                    if isinstance(df.columns, pd.MultiIndex):
                        df.columns = df.columns.get_level_values(0)
                    if len(df) > 10:  # Minimum data points
                        timeframes[tf] = df
            except Exception:
                pass
        return timeframes

    if multi_timeframe:
        with st.spinner(f"Loading multi-timeframe data for {ticker}..."):
            dfs = fetch_multi_tf_data(ticker, period, interval)
    else:
        # Single timeframe
        try:
            df = yf.download(ticker, period=period, interval=interval, progress=False, auto_adjust=True)
            if df.empty:
                st.error(f"No data available for {ticker}")
                return
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            dfs = {'1d': df}
        except Exception:
            st.error(f"Error fetching data for {ticker}")
            return

    if not dfs:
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

    # Drawing tools info
    st.markdown("""
    <div style="font-size:12px;color:var(--t-text);opacity:0.7;margin:8px 0;">
        💡 <b>Interactive:</b> Scroll to zoom • Drag to pan • Double-click to reset •
        Hover for crosshair • <b>Shift+Click</b> to measure
    </div>
    """, unsafe_allow_html=True)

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

    # Build chart config
    chart_config = ChartConfig(
        show_vwap=show_vwap,
        ema_periods=ema_options or [9, 20, 50, 200],
        show_volume=show_vol,
        show_volume_profile=show_vp,
        height=height,
        template=template,
    )
    fig = build_chart(
        df,
        ticker,
        config=chart_config
    )
    fig = build_multi_timeframe_chart(
        dfs,
        ticker,
        config=chart_config
    )
    # Build chart config

    # Add Plotly config for drawing tools
    st.plotly_chart(fig, use_container_width=True, config={
        'displayModeBar': True,
        'displaylogo': False,
        'modeBarButtonsToAdd': [
            'drawline', 'drawopenpath', 'drawclosedpath',
            'drawcircle', 'drawrect', 'eraseshape',
            'v1hovermode', 'hoverclosest', 'hovercompare'
        ],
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
# TICKER LINKING HELPER
# ============================================================

def init_ticker_link() -> str:
    """Initialize shared ticker state for cross-component linking."""
    if 'linked_ticker' not in st.session_state:
        st.session_state['linked_ticker'] = 'AAPL'
    return st.session_state['linked_ticker']


def get_linked_ticker() -> str:
    """Get current linked ticker."""
    return st.session_state.get('linked_ticker', 'AAPL')


def set_linked_ticker(ticker: str) -> None:
    """Set linked ticker and trigger rerun."""
    st.session_state['linked_ticker'] = ticker.upper()
    st.rerun()
