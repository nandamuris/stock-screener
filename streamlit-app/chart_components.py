"""
TradingView-Style Professional Chart Panel for Nandamuri Alpha Terminal
Multi-pane: Price + Volume + RSI/MACD + Custom indicators
Drawing tools: Trendlines, Fib retracements, annotations (persisted to localStorage)
Timeframes: 1m, 5m, 15m, 1h, 4h, 1d, 1w, 1M buttons
Overlays: VWAP, Bollinger, Keltner, Volume Profile
Sync: Click ticker in AG Grid → chart updates instantly
"""
import streamlit as st
from pathlib import Path
import plotly.graph_objects as go
from plotly.subplots import make_subgraphs
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import json
from pathlib import Path

# Plotly figure creation
from plotly.subplots import make_subplots

# Technical indicator parameters
INDICATOR_PARAMS = {
    'rsi': {'period': 14, 'overbought': 70, 'oversold': 30},
    'stochastic': {'k_period': 14, 'd_period': 3, 'overbought': 80, 'oversold': 20},
    'macd': {'fast': 12, 'slow': 26, 'signal': 9},
    'bbands': {'period': 20, 'std': 2.0},
    'atr': {'period': 14},
    'obv': {'period': 14},
}

# Timeframe configurations
TIMEFRAMES = {
    '1m': {'period': '1d', 'interval': '1m', 'label': '1M', 'days': 1},
    '5m': {'period': '5d', 'interval': '5m', 'label': '5M', 'days': 5},
    '15m': {'period': '5d', 'interval': '15m', 'label': '15M', 'days': 5},
    '1h': {'period': '1mo', 'interval': '1h', 'label': '1H', 'days': 30},
    '4h': {'period': '3mo', 'interval': '4h', 'label': '4H', 'days': 90},
    '1d': {'period': '6mo', 'interval': '1d', 'label': '1D', 'days': 180},
    '1w': {'period': '2y', 'interval': '1wk', 'label': '1W', 'days': 730},
    '1M': {'period': '5y', 'interval': '1mo', 'label': '1M', 'days': 1825},
}

DEFAULT_TIMEFRAME_ORDER = ['1m', '5m', '15m', '1h', '4h', '1d', '1w', '1M']


def calculate_keltner_channels(hist: pd.DataFrame, period: int = 20, mult: float = 2.0) -> Dict[str, pd.Series]:
    """Calculate Keltner Channels (EMA + ATR bands)"""
    ema = hist['Close'].ewm(span=period, adjust=False).mean()
    high_low = hist['High'] - hist['Low']
    high_close = abs(hist['High'] - hist['Close'].shift(1))
    low_close = abs(hist['Low'] - hist['Close'].shift(1))
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    atr = tr.ewm(span=period, adjust=False).mean()
    upper = ema + (mult * atr)
    lower = ema - (mult * atr)
    return {'ema': ema, 'upper': upper, 'lower': lower, 'atr': atr}


def calculate_volume_profile(hist: pd.DataFrame, bins: int = 50) -> Dict[str, Any]:
    """Calculate Volume Profile (volume at price levels)"""
    if len(hist) < 20:
        return {}

    # Clean NaN values first
    clean = hist.dropna(subset=['Low', 'High', 'Volume'])
    if len(clean) < 20:
        return {}

    price_min = float(clean['Low'].min())
    price_max = float(clean['High'].max())

    # Handle flat/no-range data
    if not np.isfinite(price_min) or not np.isfinite(price_max) or price_max <= price_min:
        return {}

    price_bins = np.linspace(price_min, price_max, bins + 1)

    volume_at_price = np.zeros(bins)

    span = price_max - price_min
    for _, row in clean.iterrows():
        # Distribute volume across the day's range
        day_low_idx = max(0, min(bins - 1, int((row['Low'] - price_min) / span * bins)))
        day_high_idx = max(0, min(bins - 1, int((row['High'] - price_min) / span * bins)))
        if day_high_idx >= day_low_idx:
            vol_per_bin = row['Volume'] / (day_high_idx - day_low_idx + 1)
            volume_at_price[day_low_idx:day_high_idx + 1] += vol_per_bin

    # Find POC (Point of Control) - price level with highest volume
    poc_idx = np.argmax(volume_at_price)
    poc_price = (price_bins[poc_idx] + price_bins[poc_idx + 1]) / 2

    # Value Area (70% of volume)
    total_vol = volume_at_price.sum()
    target_vol = total_vol * 0.7
    sorted_indices = np.argsort(volume_at_price)[::-1]
    cumsum = 0
    va_indices = []
    for idx in sorted_indices:
        cumsum += volume_at_price[idx]
        va_indices.append(idx)
        if cumsum >= target_vol:
            break

    va_high = max(price_bins[i + 1] for i in va_indices)
    va_low = min(price_bins[i] for i in va_indices)

    return {
        'price_bins': price_bins,
        'volume_at_price': volume_at_price,
        'poc': poc_price,
        'va_high': va_high,
        'va_low': va_low,
    }


def calculate_bollinger_bands(hist: pd.DataFrame, period: int = 20, std: float = 2.0) -> Dict[str, pd.Series]:
    """Calculate Bollinger Bands"""
    if hist is None or hist.empty or 'Close' not in hist.columns or len(hist) < period:
        empty = pd.Series(dtype=float, index=hist.index if hist is not None else None)
        return {'sma': empty, 'upper': empty, 'lower': empty, 'std': empty}
    sma = hist['Close'].rolling(window=period).mean()
    std_dev = hist['Close'].rolling(window=period).std(ddof=0)
    upper = sma + (std * std_dev)
    lower = sma - (std * std_dev)
    # NaN-safe: replace infinities
    for s in (sma, std_dev, upper, lower):
        s.replace([np.inf, -np.inf], np.nan, inplace=True)
    return {'sma': sma, 'upper': upper, 'lower': lower, 'std': std_dev}


def calculate_stochastic(hist: pd.DataFrame, k_period: int = 14, d_period: int = 3) -> Dict[str, pd.Series]:
    """Calculate Stochastic Oscillator (K and D lines)"""
    if hist is None or hist.empty or 'High' not in hist.columns or 'Low' not in hist.columns or 'Close' not in hist.columns or len(hist) < k_period:
        empty = pd.Series(dtype=float)
        return {'k': empty, 'd': empty}
    lowest_low = hist['Low'].rolling(window=k_period).min()
    highest_high = hist['High'].rolling(window=k_period).max()
    k = 100 * (hist['Close'] - lowest_low) / (highest_high - lowest_low)
    d = k.rolling(window=d_period).mean()
    # NaN-safe: replace infinities
    for s in (k, d):
        s.replace([np.inf, -np.inf], np.nan, inplace=True)
    return {'k': k, 'd': d}


def calculate_atr(hist: pd.DataFrame, period: int = 14) -> pd.Series:
    """Calculate Average True Range (ATR)"""
    if hist is None or hist.empty or 'High' not in hist.columns or 'Low' not in hist.columns or 'Close' not in hist.columns:
        return pd.Series(dtype=float, index=hist.index if hist is not None else None)
    high = hist['High']
    low = hist['Low']
    close_prev = hist['Close'].shift(1)
    tr = pd.concat([high - low, (high - close_prev).abs(), (low - close_prev).abs()], axis=1).max(axis=1)
    atr = tr.ewm(span=period, adjust=False).mean()
    # NaN-safe
    atr.replace([np.inf, -np.inf], np.nan, inplace=True)
    return atr


def calculate_obv(hist: pd.DataFrame, period: int = 14) -> pd.Series:
    """Calculate On-Balance Volume (OBV)"""
    if hist is None or hist.empty or 'Close' not in hist.columns or 'Volume' not in hist.columns:
        return pd.Series(dtype=float, index=hist.index if hist is not None else None)
    price_change = hist['Close'].diff()
    obv = (price_change.fillna(0).apply(lambda x: x if x > 0 else 0) * hist['Volume']).cumsum()
    # NaN-safe
    obv.replace([np.inf, -np.inf], np.nan, inplace=True)
    return obv


def get_chart_state(ticker: str) -> Dict:
    """Get persisted chart state (drawings, annotations) from localStorage"""
    # This would be populated via JavaScript postMessage from frontend
    return st.session_state.get(f'chart_state_{ticker}', {
        'drawings': [],
        'annotations': [],
        'timeframe': '1d',
        'indicators': ['Volume', 'RSI', 'MACD', 'Bollinger Bands'],
    })


def save_chart_state(ticker: str, state: Dict):
    """Save chart state to session state (will persist to localStorage via JS)"""
    st.session_state[f'chart_state_{ticker}'] = state


def render_timeframe_selector(current_tf: str = '1d', key: str = 'chart_tf') -> str:
    """Render TradingView-style timeframe buttons"""
    cols = st.columns(len(DEFAULT_TIMEFRAME_ORDER))
    selected = current_tf

    for i, tf in enumerate(DEFAULT_TIMEFRAME_ORDER):
        with cols[i]:
            tf_config = TIMEFRAMES[tf]
            is_active = tf == current_tf
            btn_style = "primary" if is_active else "secondary"
            if st.button(
                tf_config['label'],
                key=f"{key}_{tf}",
                type=btn_style,
                use_container_width=True
            ):
                selected = tf

    return selected


def render_indicator_toggles(current_indicators: List[str], key: str = 'chart_inds') -> List[str]:
    """Render indicator toggle checkboxes"""
    all_indicators = {
        'Volume': '📊 Volume',
        'RSI': '📈 RSI (14)',
        'MACD': '📉 MACD (12,26,9)',
        'Bollinger Bands': '📊 Bollinger (20,2)',
        'Keltner Channels': '📊 Keltner (20,2)',
        'VWAP': '📍 VWAP',
        'VWAP Bands': '📊 VWAP Bands',
        'RS Line': '📈 RS vs SPY',
        'Pivot Points': '📍 Pivot Points',
        'Supply/Demand Zones': '📦 Supply/Demand',
        'Momentum Signals': '⚡ Momentum',
        'Volume Profile': '📊 Vol Profile',
        'Stochastic': '📈 Stochastic (14,3)',
        'ATR': '📉 ATR (14)',
        'OBV': '📊 OBV',
    }

    selected = list(current_indicators)
    cols = st.columns(4)

    for i, (ind_key, ind_label) in enumerate(all_indicators.items()):
        with cols[i % 4]:
            is_checked = ind_key in current_indicators
            if st.checkbox(ind_label, value=is_checked, key=f"{key}_{ind_key}"):
                if ind_key not in selected:
                    selected.append(ind_key)
            else:
                if ind_key in selected:
                    selected.remove(ind_key)

    return selected


def render_chart_toolbar():
    """Render chart toolbar with drawing tools"""
    st.markdown("""
    <div class="chart-toolbar" style="display: flex; gap: 8px; padding: 8px; background: var(--t-bg-hover); border-radius: var(--radius-base); margin-bottom: 8px; border: 1px solid var(--t-border);">
        <span style="font-size: 0.65rem; color: var(--t-text-muted); margin-right: 8px;">Tools:</span>
        <button class="chart-tool" data-tool="trendline" title="Trendline (T)" style="background: transparent; border: 1px solid var(--t-border); border-radius: 3px; padding: 4px 8px; color: var(--t-text-secondary); font-size: 0.7rem; cursor: pointer;">↗ Trend</button>
        <button class="chart-tool" data-tool="horizontal" title="Horizontal Line (H)" style="background: transparent; border: 1px solid var(--t-border); border-radius: 3px; padding: 4px 8px; color: var(--t-text-secondary); font-size: 0.7rem; cursor: pointer;">— Horizontal</button>
        <button class="chart-tool" data-tool="vertical" title="Vertical Line (V)" style="background: transparent; border: 1px solid var(--t-border); border-radius: 3px; padding: 4px 8px; color: var(--t-text-secondary); font-size: 0.7rem; cursor: pointer;">| Vertical</button>
        <button class="chart-tool" data-tool="fib" title="Fib Retracement (F)" style="background: transparent; border: 1px solid var(--t-border); border-radius: 3px; padding: 4px 8px; color: var(--t-text-secondary); font-size: 0.7rem; cursor: pointer;">📐 Fib</button>
        <button class="chart-tool" data-tool="text" title="Text Annotation (A)" style="background: transparent; border: 1px solid var(--t-border); border-radius: 3px; padding: 4px 8px; color: var(--t-text-secondary); font-size: 0.7rem; cursor: pointer;">📝 Text</button>
        <button class="chart-tool" data-tool="measure" title="Measure (M)" style="background: transparent; border: 1px solid var(--t-border); border-radius: 3px; padding: 4px 8px; color: var(--t-text-secondary); font-size: 0.7rem; cursor: pointer;">📏 Measure</button>
        <button class="chart-tool" data-tool="clear" title="Clear Drawings (Del)" style="background: transparent; border: 1px solid var(--t-border); border-radius: 3px; padding: 4px 8px; color: var(--t-signal-sell); font-size: 0.7rem; cursor: pointer;">🗑 Clear</button>
    </div>
    """, unsafe_allow_html=True)


def load_chart_state(ticker: str) -> Dict[str, Any]:
    """Load saved chart preferences from memory.

    Persists: indicators, timeframe, signal display settings.
    Falls back to sensible defaults if no saved state exists.
    """
    memory_dir = Path(__import__("os").path.expanduser("~/Library/Application Support/Claude-3p/local-agent-mode-sessions/c1fa41d0/00000000/memory"))
    memory_dir.mkdir(parents=True, exist_ok=True)
    state_file = memory_dir / f"chart_state_{ticker}.json"

    if state_file.exists():
        try:
            with open(state_file) as f:
                data = json.load(f)
            # Validate required keys
            if "indicators" in data and "timeframe" in data:
                return data
        except Exception:
            pass

    # Return default state
    return {
        "indicators": ["Volume", "RSI", "MACD", "Bollinger Bands"],
        "timeframe": "1d",
        "show_signals": True,
    }


def render_professional_chart(
    ticker: str,
    df: pd.DataFrame,
    strategy: str = "Swing Trading",
    timeframe: str = "1d",
    indicators: List[str] = None,
    height: int = 800,
    key: str = "main_chart"
):
    """
    Render TradingView-style professional chart with:
    - Multi-pane layout (Price, Volume, RSI, MACD)
    - Drawing tools support
    - Timeframe selector
    - Indicator toggles
    - Overlays: VWAP, Bollinger, Keltner, Volume Profile
    """

    if indicators is None:
        indicators = ['Volume', 'RSI', 'MACD', 'Bollinger Bands']

    # Get chart state — persist indicator preferences across sessions
    chart_state = load_chart_state(ticker)

    # Timeframe selector
    tf_cols = st.columns([3, 1, 1])
    with tf_cols[0]:
        selected_tf = render_timeframe_selector(timeframe, key=f"{key}_tf")
    with tf_cols[1]:
        if st.button("🔄 Refresh", key=f"{key}_refresh", use_container_width=True):
            st.rerun()
    with tf_cols[2]:
        if st.button("💾 Save Layout", key=f"{key}_save", use_container_width=True):
            save_chart_state(ticker, {**chart_state, 'timeframe': selected_tf, 'indicators': indicators})
            st.toast("Layout saved!")

    # Indicator toggles (collapsible)
    with st.expander("📊 Indicators & Overlays", expanded=False):
        selected_indicators = render_indicator_toggles(indicators, key=f"{key}_indicators")

    # Chart toolbar
    render_chart_toolbar()

    # Fetch data for selected timeframe
    tf_config = TIMEFRAMES.get(selected_tf, TIMEFRAMES['1d'])

    @st.cache_data(ttl=60, show_spinner=False)
    def fetch_chart_data(symbol: str, period: str, interval: str) -> pd.DataFrame:
        hist = yf.download(symbol, period=period, interval=interval, progress=False, auto_adjust=True)
        if hist.empty:
            return pd.DataFrame()
        if isinstance(hist.columns, pd.MultiIndex):
            hist.columns = hist.columns.get_level_values(0)
        return hist

    with st.spinner(f"Loading {ticker} {selected_tf}..."):
        hist = fetch_chart_data(ticker, tf_config['period'], tf_config['interval'])
        spy = fetch_chart_data('SPY', tf_config['period'], tf_config['interval'])

    if hist.empty:
        st.error(f"No data available for {ticker}")
        return None

    # Get company name — df may be price history (no 'ticker' column) or the universe df
    if 'ticker' in df.columns:
        row = df[df['ticker'] == ticker]
        comp_name = row.iloc[0].get('name', ticker) if not row.empty else ticker
        signal = row.iloc[0].get('signal', '') if not row.empty else ''
    else:
        comp_name = ticker
        signal = ''

    # Calculate indicators
    has_vol = 'Volume' in selected_indicators
    has_rsi = 'RSI' in selected_indicators
    has_macd = 'MACD' in selected_indicators
    has_rs = 'RS Line' in selected_indicators
    has_bb = 'Bollinger Bands' in selected_indicators
    has_kc = 'Keltner Channels' in selected_indicators
    has_vwap = 'VWAP' in selected_indicators
    has_vwap_bands = 'VWAP Bands' in selected_indicators
    has_pivot = 'Pivot Points' in selected_indicators
    show_sd = 'Supply/Demand Zones' in selected_indicators
    show_momentum = 'Momentum Signals' in selected_indicators
    has_vp = 'Volume Profile' in selected_indicators

    # Calculate indicator data
    indicator_data = {}

    if has_bb:
        indicator_data['bb'] = calculate_bollinger_bands(hist)

    if has_kc:
        indicator_data['kc'] = calculate_keltner_channels(hist)

    if has_vwap_bands and tf_config['interval'] in ['1m', '5m', '15m', '1h']:
        from screener_dashboard_final import calculate_vwap_bands
        indicator_data['vwap'] = calculate_vwap_bands(hist)

    if has_pivot and tf_config['interval'] in ['1d', '1wk', '1mo'] and len(hist) >= 2:
        from screener_dashboard_final import calculate_pivot_points
        prev_high = hist['High'].iloc[-2]
        prev_low = hist['Low'].iloc[-2]
        prev_close = hist['Close'].iloc[-2]
        indicator_data['pivots'] = calculate_pivot_points(prev_high, prev_low, prev_close)

    if has_vp:
        indicator_data['vp'] = calculate_volume_profile(hist)

    # RSI
    if has_rsi:
        delta = hist['Close'].diff()
        g = delta.where(delta > 0, 0).rolling(14).mean()
        l = (-delta.where(delta < 0, 0)).rolling(14).mean()
        # NaN-safe: guard division by zero
        rs = g / l.replace(0, np.nan)
        rsi_val = 100 - 100 / (1 + rs)
        indicator_data['rsi'] = rsi_val.replace([np.inf, -np.inf], np.nan)

    # MACD
    if has_macd:
        e1 = hist['Close'].ewm(span=12, adjust=False).mean()
        e2 = hist['Close'].ewm(span=26, adjust=False).mean()
        macd = e1 - e2
        macd_signal = macd.ewm(span=9, adjust=False).mean()
        macd_hist = macd - macd_signal
        indicator_data['macd'] = macd.replace([np.inf, -np.inf], np.nan)
        indicator_data['macd_signal'] = macd_signal.replace([np.inf, -np.inf], np.nan)
        indicator_data['macd_hist'] = macd_hist.replace([np.inf, -np.inf], np.nan)

    # Determine row layout
    rows = 1  # Price
    pane_heights = [0.5]
    pane_names = ['Price']

    if has_vol:
        rows += 1
        pane_heights.append(0.15)
        pane_names.append('Volume')

    indicator_panes = []
    if has_rsi:
        indicator_panes.append(('RSI', 0.12))
    if has_macd:
        indicator_panes.append(('MACD', 0.12))
    if has_rs and not spy.empty:
        indicator_panes.append(('RS vs SPY', 0.1))

    rows += len(indicator_panes)
    for name, h in indicator_panes:
        pane_heights.append(h)
        pane_names.append(name)

    # Normalize heights
    total_h = sum(pane_heights)
    pane_heights = [h / total_h for h in pane_heights]

    # Create subplots
    fig = make_subplots(
        rows=rows, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.02,
        row_heights=pane_heights,
        subplot_titles=None
    )

    # ==================== PANE 1: PRICE ====================
    fig.add_trace(go.Candlestick(
        x=hist.index,
        open=hist['Open'], high=hist['High'],
        low=hist['Low'], close=hist['Close'],
        name='Price',
        increasing_line_color='#00d4aa',
        decreasing_line_color='#ff6b6b',
        increasing_fillcolor='#00d4aa',
        decreasing_fillcolor='#ff6b6b',
    ), row=1, col=1)

    # Signal annotation (universe stores signals as '[GREEN] BUY' / '[RED] SELL')
    sig_upper = str(signal).upper() if signal else ''
    if 'BUY' in sig_upper:
        fig.add_annotation(
            x=hist.index[-1], y=hist['Close'].iloc[-1],
            text="🟢 BUY", showarrow=True, arrowhead=1,
            bgcolor='#00d4aa', font=dict(color='white', size=10),
            row=1, col=1
        )
    elif 'SELL' in sig_upper:
        fig.add_annotation(
            x=hist.index[-1], y=hist['Close'].iloc[-1],
            text="🔴 SELL", showarrow=True, arrowhead=1,
            bgcolor='#ff6b6b', font=dict(color='white', size=10),
            row=1, col=1
        )

    # Buy/Sell signal markers on price pane
    signal_buy_dates = []
    signal_buy_prices = []
    signal_sell_dates = []
    signal_sell_prices = []

    # Use universe signal if available
    if 'ticker' in df.columns and not row.empty:
        if 'BUY' in sig_upper:
            signal_buy_dates.append(hist.index[-1])
            signal_buy_prices.append(hist['Close'].iloc[-1])
        elif 'SELL' in sig_upper:
            signal_sell_dates.append(hist.index[-1])
            signal_sell_prices.append(hist['Close'].iloc[-1])

    # Detect price-action signals: close crossing above/below MA20
    if len(hist) >= 21:
        ma20 = hist['Close'].rolling(20).mean()
        prev_close = hist['Close'].iloc[-2]
        curr_close = hist['Close'].iloc[-1]
        prev_ma20 = ma20.iloc[-2]
        curr_ma20 = ma20.iloc[-1]
        # Bullish cross: price crossed above MA20
        if pd.notna(prev_ma20) and pd.notna(curr_ma20) and prev_close <= prev_ma20 and curr_close > curr_ma20:
            signal_buy_dates.append(hist.index[-1])
            signal_buy_prices.append(curr_close)
        # Bearish cross: price crossed below MA20
        if pd.notna(prev_ma20) and pd.notna(curr_ma20) and prev_close >= prev_ma20 and curr_close < curr_ma20:
            signal_sell_dates.append(hist.index[-1])
            signal_sell_prices.append(curr_close)

    # Draw buy markers (green triangles pointing up)
    if signal_buy_dates:
        fig.add_trace(go.Scatter(
            x=signal_buy_dates,
            y=signal_buy_prices,
            mode='markers',
            name='Buy Signal',
            marker=dict(symbol='triangle-up', size=14, color='#00d4aa',
                       line=dict(color='#005544', width=1)),
        ), row=1, col=1)

    # Draw sell markers (red triangles pointing down)
    if signal_sell_dates:
        fig.add_trace(go.Scatter(
            x=signal_sell_dates,
            y=signal_sell_prices,
            mode='markers',
            name='Sell Signal',
            marker=dict(symbol='triangle-down', size=14, color='#ff6b6b',
                       line=dict(color='#7a0000', width=1)),
        ), row=1, col=1)

    # Strategy MAs
    if "Day" in strategy:
        mas = [(9, '#58a6ff'), (20, '#39c5cf')]
    elif "Swing" in strategy:
        mas = [(20, '#58a6ff'), (50, '#dbab09')]
    else:
        mas = [(50, '#58a6ff'), (200, '#f7816e')]

    for m, col in mas:
        if len(hist) >= m:
            v = hist['Close'].ewm(span=m, adjust=False).mean() if "Day" in strategy else hist['Close'].rolling(m).mean()
            fig.add_trace(go.Scatter(
                x=hist.index, y=v, name=f'MA{m}',
                line=dict(color=col, width=1.5),
                opacity=0.8
            ), row=1, col=1)

    # Bollinger Bands
    if has_bb and 'bb' in indicator_data:
        bb = indicator_data['bb']
        fig.add_trace(go.Scatter(
            x=hist.index, y=bb['upper'], name='BB Upper',
            line=dict(color='#00d4aa', width=1, dash='dot'), opacity=0.6
        ), row=1, col=1)
        fig.add_trace(go.Scatter(
            x=hist.index, y=bb['lower'], name='BB Lower',
            line=dict(color='#ff6b6b', width=1, dash='dot'),
            fill='tonexty', fillcolor='rgba(0,212,170,0.05)',
            opacity=0.6
        ), row=1, col=1)
        fig.add_trace(go.Scatter(
            x=hist.index, y=bb['sma'], name='BB Mid (20)',
            line=dict(color='#58a6ff', width=1), opacity=0.5
        ), row=1, col=1)

    # Keltner Channels
    if has_kc and 'kc' in indicator_data:
        kc = indicator_data['kc']
        fig.add_trace(go.Scatter(
            x=hist.index, y=kc['upper'], name='KC Upper',
            line=dict(color='#ffb74d', width=1, dash='dot'), opacity=0.5
        ), row=1, col=1)
        fig.add_trace(go.Scatter(
            x=hist.index, y=kc['lower'], name='KC Lower',
            line=dict(color='#ffb74d', width=1, dash='dot'),
            fill='tonexty', fillcolor='rgba(255,183,77,0.03)',
            opacity=0.5
        ), row=1, col=1)
        fig.add_trace(go.Scatter(
            x=hist.index, y=kc['ema'], name='KC EMA (20)',
            line=dict(color='#ff9800', width=1), opacity=0.5
        ), row=1, col=1)

    # VWAP Bands
    if has_vwap_bands and 'vwap' in indicator_data and indicator_data['vwap']:
        vwap = indicator_data['vwap']
        fig.add_trace(go.Scatter(x=hist.index, y=vwap['vwap'], name='VWAP', line=dict(color='#ffd600', width=1.5)), row=1, col=1)
        fig.add_trace(go.Scatter(x=hist.index, y=vwap['upper_1'], name='VWAP +1σ', line=dict(color='#00d4aa', width=1, dash='dot')), row=1, col=1)
        fig.add_trace(go.Scatter(x=hist.index, y=vwap['lower_1'], name='VWAP -1σ', line=dict(color='#ff6b6b', width=1, dash='dot'), fill='tonexty', fillcolor='rgba(0,212,170,0.05)'), row=1, col=1)
        fig.add_trace(go.Scatter(x=hist.index, y=vwap['upper_2'], name='VWAP +2σ', line=dict(color='#00d4aa', width=1, dash='dash')), row=1, col=1)
        fig.add_trace(go.Scatter(x=hist.index, y=vwap['lower_2'], name='VWAP -2σ', line=dict(color='#ff6b6b', width=1, dash='dash')), row=1, col=1)

    # Pivot Points
    if has_pivot and 'pivots' in indicator_data:
        for level_name, level_val in indicator_data['pivots'].items():
            color = '#00d4aa' if 'R' in level_name else ('#ff6b6b' if 'S' in level_name else '#ffd600')
            fig.add_hline(
                y=level_val, line_dash="dash", line_color=color, line_width=1,
                annotation_text=f"{level_name}: {level_val:.2f}", annotation_position="right",
                row=1, col=1
            )

    # Supply/Demand Zones
    if show_sd:
        window = 10
        hist['swing_high'] = hist['High'].rolling(window, center=True).max() == hist['High']
        hist['swing_low'] = hist['Low'].rolling(window, center=True).min() == hist['Low']
        avg_vol = hist['Volume'].rolling(20).mean()
        hist['high_vol'] = hist['Volume'] > avg_vol * 1.2
        hist['low_vol'] = hist['Volume'] > avg_vol * 1.2

        supply_zones = hist[(hist['swing_high']) & (hist['high_vol'])]
        for idx, row_data in supply_zones.iterrows():
            zone_top = row_data['High']
            zone_bottom = row_data['Close'] if row_data['Close'] < row_data['Open'] else row_data['Open']
            fig.add_shape(type="rect", x0=idx, x1=hist.index[-1], y0=zone_bottom, y1=zone_top,
                          fillcolor="rgba(248, 81, 73, 0.1)", line=dict(color="rgba(248, 81, 73, 0.4)", width=1),
                          row=1, col=1)

        demand_zones = hist[(hist['swing_low']) & (hist['low_vol'])]
        for idx, row_data in demand_zones.iterrows():
            zone_top = row_data['Close'] if row_data['Close'] > row_data['Open'] else row_data['Open']
            zone_bottom = row_data['Low']
            fig.add_shape(type="rect", x0=idx, x1=hist.index[-1], y0=zone_bottom, y1=zone_top,
                          fillcolor="rgba(63, 185, 80, 0.1)", line=dict(color="rgba(63, 185, 80, 0.4)", width=1),
                          row=1, col=1)

    # Momentum Signals
    if show_momentum:
        # MACD crosses
        if 'macd' in indicator_data and 'macd_signal' in indicator_data:
            macd = indicator_data['macd']
            macd_signal = indicator_data['macd_signal']
            macd_bearish = (macd.shift(1) > macd_signal.shift(1)) & (macd <= macd_signal)
            macd_bullish = (macd.shift(1) < macd_signal.shift(1)) & (macd >= macd_signal)

            for idx in macd_bearish[macd_bearish].index[-5:]:
                fig.add_annotation(x=idx, y=hist.loc[idx, 'High'], text="🔴 MACD Sell",
                                   showarrow=True, arrowhead=2, arrowcolor='#ff6b6b',
                                   bgcolor="rgba(255,107,107,0.8)", font=dict(color="white", size=8), row=1, col=1)
            for idx in macd_bullish[macd_bullish].index[-5:]:
                fig.add_annotation(x=idx, y=hist.loc[idx, 'Low'], text="🟢 MACD Buy",
                                   showarrow=True, arrowhead=2, arrowcolor='#00d4aa',
                                   bgcolor="rgba(0,212,170,0.8)", font=dict(color="white", size=8), row=1, col=1)

        # RSI reversals
        if 'rsi' in indicator_data:
            rsi = indicator_data['rsi']
            rsi_ob = (rsi.shift(1) > 70) & (rsi <= 70)
            rsi_os = (rsi.shift(1) < 30) & (rsi >= 30)
            for idx in rsi_ob[rsi_ob].index[-5:]:
                fig.add_annotation(x=idx, y=hist.loc[idx, 'High'], text="🔴 RSI Rev",
                                   showarrow=True, arrowhead=2, arrowcolor='#ff6b6b',
                                   bgcolor="rgba(255,107,107,0.8)", font=dict(color="white", size=8), row=1, col=1)
            for idx in rsi_os[rsi_os].index[-5:]:
                fig.add_annotation(x=idx, y=hist.loc[idx, 'Low'], text="🟢 RSI Buy",
                                   showarrow=True, arrowhead=2, arrowcolor='#00d4aa',
                                   bgcolor="rgba(0,212,170,0.8)", font=dict(color="white", size=8), row=1, col=1)

    # ==================== SUBSEQUENT PANES ====================
    current_row = 2

    # Volume Pane
    if has_vol:
        cols = ['#ff6b6b' if o > c else '#00d4aa' for o, c in zip(hist['Open'], hist['Close'])]
        fig.add_trace(go.Bar(
            x=hist.index, y=hist['Volume'], name='Volume',
            marker_color=cols, opacity=0.7
        ), row=current_row, col=1)
        # Volume SMA
        vol_sma = hist['Volume'].rolling(20).mean()
        fig.add_trace(go.Scatter(
            x=hist.index, y=vol_sma, name='Vol SMA20',
            line=dict(color='#ffd600', width=1.5)
        ), row=current_row, col=1)
        current_row += 1

    # RS Line
    if has_rs and not spy.empty:
        common_idx = hist.index.intersection(spy.index)
        if len(common_idx) > 0:
            rs_ratio = (hist.loc[common_idx, 'Close'] / spy.loc[common_idx, 'Close']) * 100
            fig.add_trace(go.Scatter(
                x=common_idx, y=rs_ratio, name='RS vs SPY',
                line=dict(color='#39c5cf', width=1.5)
            ), row=current_row, col=1)
            current_row += 1

    # RSI Pane
    if has_rsi and 'rsi' in indicator_data:
        rsi = indicator_data['rsi']
        fig.add_trace(go.Scatter(
            x=hist.index, y=rsi, name='RSI (14)',
            line=dict(color='#a371f7', width=1.3)
        ), row=current_row, col=1)
        fig.add_hline(y=70, line_dash="dot", line_color='#ff6b6b', line_width=1, row=current_row, col=1)
        fig.add_hline(y=50, line_dash="dash", line_color='#58a6ff', line_width=0.5, row=current_row, col=1)
        fig.add_hline(y=30, line_dash="dot", line_color='#00d4aa', line_width=1, row=current_row, col=1)
        current_row += 1

    # MACD Pane
    if has_macd and 'macd' in indicator_data:
        macd = indicator_data['macd']
        macd_signal = indicator_data['macd_signal']
        macd_hist = indicator_data['macd_hist']
        fig.add_trace(go.Scatter(x=hist.index, y=macd, name='MACD', line=dict(color='#58a6ff', width=1.2)), row=current_row, col=1)
        fig.add_trace(go.Scatter(x=hist.index, y=macd_signal, name='Signal', line=dict(color='#ffd600', width=1.2)), row=current_row, col=1)
        colors = ['#00d4aa' if v >= 0 else '#ff6b6b' for v in macd_hist]
        fig.add_trace(go.Bar(x=hist.index, y=macd_hist, name='Histogram', marker_color=colors, opacity=0.6), row=current_row, col=1)

    # Layout
    fig.update_layout(
        template='plotly_dark' if st.session_state.get('theme', 'dark') == 'dark' else 'plotly_white',
        title=dict(
            text=f"{ticker} — {comp_name} | {strategy} ({TIMEFRAMES[selected_tf]['label']})",
            font=dict(size=14, color='var(--t-text-primary)', family='var(--font-display)'),
            x=0.01, xanchor='left'
        ),
        height=height,
        xaxis_rangeslider_visible=True,
        hovermode='x unified',
        dragmode='pan',
        margin=dict(l=0, r=60, t=40, b=0),
        paper_bgcolor='var(--t-bg)',
        plot_bgcolor='var(--t-bg)',
        font=dict(color='var(--t-text-primary)', family='var(--font-sans)'),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            font=dict(size=10),
            bgcolor='rgba(0,0,0,0)',
            bordercolor='rgba(0,0,0,0)'
        ),
        xaxis=dict(
            gridcolor='var(--t-border)',
            showgrid=True,
            rangeslider=dict(visible=True, thickness=0.05, bgcolor='var(--t-bg-hover)', bordercolor='var(--t-border)'),
            type='date',
        ),
        yaxis=dict(
            gridcolor='var(--t-border)',
            showgrid=True,
            side='right',
            fixedrange=False,
        ),
    )

    # Update all y-axes
    for i in range(1, rows + 1):
        fig.update_yaxes(
            gridcolor='var(--t-border)',
            showgrid=True,
            side='right',
            fixedrange=False,
            row=i, col=1
        )

    # Render chart with config for drawing tools
    config = {
        'displayModeBar': True,
        'displaylogo': False,
        'modeBarButtonsToAdd': [
            'drawline', 'drawopenpath', 'drawclosedpath', 'drawcircle', 'drawrect', 'eraseshape'
        ],
        'modeBarButtonsToRemove': ['lasso2d', 'select2d', 'autoScale2d', 'resetScale2d'],
        'toImageButtonOptions': {
            'format': 'png',
            'filename': f'{ticker}_chart',
            'height': height,
            'width': 1200,
            'scale': 2
        },
        'scrollZoom': True,
        'doubleClick': 'reset',
        'showTips': False,
    }

    chart_key = f"{key}_{ticker}_{selected_tf}"
    event = st.plotly_chart(fig, width='stretch', config=config, key=chart_key, on_select="rerun")

    # Handle chart interactions (selection, relayout)
    if event and 'selection' in event:
        # Could capture drawing events here
        pass

    return fig


def render_chart_sync_handler():
    """
    JavaScript handler for AG Grid → Chart sync
    Add this to the main app to enable click-to-chart functionality
    """
    st.markdown("""
    <script>
    // Listen for AG Grid cell clicks and ticker selection
    window.addEventListener('message', function(event) {
        if (event.data.type === 'OPEN_CHART') {
            const ticker = event.data.ticker;
            // Find and click the chart ticker selectbox
            const select = document.querySelector('select[aria-label="Chart ticker"]');
            if (select) {
                // Set value and trigger change
                select.value = ticker;
                select.dispatchEvent(new Event('change', { bubbles: true }));
            }
            // Also try data-baseweb select
            const bwSelect = document.querySelector('[data-baseweb="select"] input');
            if (bwSelect) {
                bwSelect.value = ticker;
                bwSelect.dispatchEvent(new Event('input', { bubbles: true }));
            }
        }
        if (event.data.type === 'ADD_WATCHLIST') {
            console.log('Add to watchlist:', event.data.ticker);
            // Could trigger a backend call or localStorage update
        }
    });

    // Also listen for direct AG Grid events (if using streamlit-aggrid with JS events)
    document.addEventListener('agGridCellClicked', function(e) {
        if (e.detail && e.detail.data && e.detail.data.ticker) {
            window.parent.postMessage({type: 'OPEN_CHART', ticker: e.detail.data.ticker}, '*');
        }
    });
    </script>
    """, unsafe_allow_html=True)