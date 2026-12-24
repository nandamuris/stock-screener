"""
Technical Indicators — Coppock Curve, Chaos Theory (Williams), Volume Profile
=============================================================================
Professional indicator library integrated with the existing scanner framework.

Indicators:
- Coppock Curve: Long-term buy signal oscillator (WMA of ROC sums)
- Williams Fractal (Chaos Theory): Swing high/low detection for structure
- Williams Alligator: Trend smoothing with 3 balanced lines
- Awesome Oscillator: Market momentum measure
- Accelerator Oscillator: Momentum acceleration
- Enhanced Volume Profile: POC, Value Area (VAH/VAL), HVN/LVN nodes
- Market Facilitation Index (MFI): Volume/price efficiency
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field


# ============================================================
# COPPOCK CURVE
# ============================================================

def calculate_coppock(df: pd.DataFrame, roc1: int = 14, roc2: int = 11, wma_period: int = 10) -> pd.Series:
    """
    Coppock Curve — long-term momentum oscillator for buy signals.

    Formula: WMA(period) of [ROC(roc1) + ROC(roc2)]
    Signal: Curve turns up from below zero = potential buy.
    Best used on weekly/monthly timeframes.
    """
    close = df['Close']
    roc1_series = close.pct_change(roc1) * 100
    roc2_series = close.pct_change(roc2) * 100
    coppock_raw = roc1_series + roc2_series
    return coppock_raw.rolling(window=wma_period).mean()


def coppock_signal(df: pd.DataFrame) -> Dict:
    """
    Analyze Coppock Curve for buy/sell signals.

    Returns:
        dict with 'value', 'signal' ('BUY_SETUP', 'TURNING_UP', 'BEARISH', 'NEUTRAL'),
        'turning_up' (bool), 'crossed_above_zero' (bool)
    """
    copp = calculate_coppock(df)
    if copp is None or copp.empty or copp.dropna().empty:
        return {'value': None, 'signal': 'NEUTRAL', 'turning_up': False, 'crossed_above_zero': False}

    current = copp.iloc[-1]
    prev = copp.iloc[-2] if len(copp) > 1 else current

    turning_up = current > prev
    crossed_zero = prev < 0 <= current

    if turning_up and crossed_zero:
        signal = 'BUY_SETUP'
    elif turning_up and current < 0:
        signal = 'TURNING_UP'
    elif current < 0 and not turning_up:
        signal = 'BEARISH'
    else:
        signal = 'NEUTRAL'

    return {
        'value': round(float(current), 4),
        'signal': signal,
        'turning_up': bool(turning_up),
        'crossed_above_zero': bool(crossed_zero),
    }


# ============================================================
# CHAOS THEORY — WILLIAMS FRACTALS & ALLIGATOR
# ============================================================

def williams_fractals(df: pd.DataFrame, period: int = 2) -> pd.DataFrame:
    """
    Williams Fractal — identifies swing highs/lows (Chaos Theory structure points).

    A fractal high = high with `period` lower highs on both sides.
    A fractal low  = low  with `period` higher lows on both sides.

    Returns df with 'fractal_high' and 'fractal_low' boolean columns.
    """
    out = df.copy()
    out['fractal_high'] = False
    out['fractal_low'] = False

    highs = out['High'].values
    lows = out['Low'].values

    for i in range(period, len(out) - period):
        # Fractal high
        window_high = highs[i - period:i + period + 1]
        if highs[i] == max(window_high) and (window_high == highs[i]).sum() == 1:
            out.iloc[out.index[i], out.columns.get_loc('fractal_high')] = True

        # Fractal low
        window_low = lows[i - period:i + period + 1]
        if lows[i] == min(window_low) and (window_low == lows[i]).sum() == 1:
            out.iloc[out.index[i], out.columns.get_loc('fractal_low')] = True

    return out


def williams_alligator(df: pd.DataFrame) -> pd.DataFrame:
    """
    Williams Alligator — three smoothed balanced moving averages.

    Jaw  = smoothed midprice, 13 periods, shifted 8
    Teeth = smoothed midprice, 8 periods, shifted 5
    Lips  = smoothed midprice, 5 periods, shifted 3

    Midprice = (High + Low) / 2, smoothed via SMMA (Wilder-style).
    """
    out = df.copy()
    midprice = (out['High'] + out['Low']) / 2

    def smma(series: pd.Series, period: int) -> pd.Series:
        return series.ewm(alpha=1.0 / period, adjust=False).mean()

    out['alligator_jaw'] = smma(midprice, 13).shift(8)
    out['alligator_teeth'] = smma(midprice, 8).shift(5)
    out['alligator_lips'] = smma(midprice, 5).shift(3)
    return out


def awesome_oscillator(df: pd.DataFrame, fast: int = 5, slow: int = 34) -> pd.Series:
    """
    Awesome Oscillator (AO) — Williams' market momentum measure.

    AO = SMA(midprice, fast) - SMA(midprice, slow)
    Positive = bullish momentum; Saucer/twin-peaks patterns signal entries.
    """
    midprice = (df['High'] + df['Low']) / 2
    return midprice.rolling(fast).mean() - midprice.rolling(slow).mean()


def accelerator_oscillator(df: pd.DataFrame) -> pd.Series:
    """
    Accelerator Oscillator (AC) = AO - SMA(AO, 5).

    Measures momentum acceleration; green above zero = acceleration up.
    """
    ao = awesome_oscillator(df)
    return ao - ao.rolling(5).mean()


def market_facilitation_index(df: pd.DataFrame) -> pd.Series:
    """
    Market Facilitation Index (BW MFI) = (High - Low) / Volume.

    High MFI + high volume = new money entering (trend). Low MFI + low volume = lull.
    """
    vol = df['Volume'].replace(0, np.nan)
    return (df['High'] - df['Low']) / vol


def chaos_analysis(df: pd.DataFrame) -> Dict:
    """
    Full Chaos Theory analysis combining fractals, Alligator, AO, AC, and MFI.

    Returns dict with structure info and trend state.
    """
    enriched = williams_alligator(df)
    enriched = williams_fractals(enriched)
    ao = awesome_oscillator(df)
    ac = accelerator_oscillator(df)
    mfi = market_facilitation_index(df)

    jaw = enriched['alligator_jaw'].iloc[-1]
    teeth = enriched['alligator_teeth'].iloc[-1]
    lips = enriched['alligator_lips'].iloc[-1]
    price = df['Close'].iloc[-1]

    # Alligator state
    if lips > teeth > jaw and price > lips:
        alligator_state = 'AWAKE_BULLISH'   # Alligator eating (uptrend)
    elif lips < teeth < jaw and price < lips:
        alligator_state = 'AWAKE_BEARISH'   # Alligator eating (downtrend)
    elif abs(lips - teeth) / max(abs(teeth), 0.01) < 0.01:
        alligator_state = 'SLEEPING'        # Alligator asleep (range)
    else:
        alligator_state = 'TRANSITIONING'

    # Recent fractals
    recent_highs = enriched[enriched['fractal_high']].tail(3)
    recent_lows = enriched[enriched['fractal_low']].tail(3)

    last_ao = ao.iloc[-1] if not ao.dropna().empty else 0
    last_ac = ac.iloc[-1] if not ac.dropna().empty else 0
    last_mfi = mfi.iloc[-1] if not mfi.dropna().empty else 0

    ao_rising = ao.iloc[-1] > ao.iloc[-2] if len(ao.dropna()) > 1 else False
    ac_rising = ac.iloc[-1] > ac.iloc[-2] if len(ac.dropna()) > 1 else False

    return {
        'alligator_state': alligator_state,
        'alligator': {'jaw': round(float(jaw), 2), 'teeth': round(float(teeth), 2), 'lips': round(float(lips), 2)},
        'fractal_high': float(recent_highs['High'].iloc[-1]) if not recent_highs.empty else None,
        'fractal_low': float(recent_lows['Low'].iloc[-1]) if not recent_lows.empty else None,
        'awesome_osc': round(float(last_ao), 4),
        'ao_rising': bool(ao_rising),
        'accel_osc': round(float(last_ac), 4),
        'ac_rising': bool(ac_rising),
        'bw_mfi': round(float(last_mfi), 8),
    }


# ============================================================
# ENHANCED VOLUME PROFILE
# ============================================================

@dataclass
class VolumeProfileResult:
    """Complete volume profile analysis."""
    poc: float = 0.0                 # Point of Control price
    vah: float = 0.0                 # Value Area High
    val: float = 0.0                 # Value Area Low
    hvn: List[float] = field(default_factory=list)   # High Volume Nodes
    lvn: List[float] = field(default_factory=list)   # Low Volume Nodes
    bin_prices: np.ndarray = field(default_factory=lambda: np.array([]))
    volumes: np.ndarray = field(default_factory=lambda: np.array([]))
    total_volume: float = 0.0
    in_value_area: bool = False
    above_poc: bool = False
    profile_shape: str = 'unknown'   # 'b-shaped', 'p-shaped', 'balanced'


def enhanced_volume_profile(
    df: pd.DataFrame,
    bins: int = 60,
    value_area_pct: float = 0.70,
    hvn_threshold: float = 0.6,
    lvn_threshold: float = 0.3,
) -> Optional[VolumeProfileResult]:
    """
    Enhanced Volume Profile with POC, Value Area, HVN/LVN detection.

    Args:
        df: OHLCV DataFrame
        bins: Number of price bins
        value_area_pct: Fraction of volume in value area (default 70%)
        hvn_threshold: Fraction of max volume to qualify as HVN
        lvn_threshold: Fraction of max volume to qualify as LVN

    Returns:
        VolumeProfileResult or None if insufficient data
    """
    if df is None or df.empty or len(df) < 20 or 'Volume' not in df.columns:
        return None

    clean = df.dropna(subset=['Low', 'High', 'Volume'])
    clean = clean[(clean['Volume'] > 0) & (clean['Low'] <= clean['High'])]
    if len(clean) < 20:
        return None

    price_min = float(clean['Low'].min())
    price_max = float(clean['High'].max())
    if not np.isfinite(price_min) or not np.isfinite(price_max) or price_max <= price_min:
        return None

    price_bins = np.linspace(price_min, price_max, bins + 1)
    volume_at_price = np.zeros(bins)
    span = price_max - price_min

    for _, row in clean.iterrows():
        lo = max(0, min(bins - 1, int((row['Low'] - price_min) / span * bins)))
        hi = max(0, min(bins - 1, int((row['High'] - price_min) / span * bins)))
        if hi >= lo:
            volume_at_price[lo:hi + 1] += row['Volume'] / (hi - lo + 1)

    total_vol = volume_at_price.sum()
    if total_vol <= 0:
        return None

    # POC
    poc_idx = int(np.argmax(volume_at_price))
    poc_price = (price_bins[poc_idx] + price_bins[poc_idx + 1]) / 2

    # Value Area: expand from POC until 70% volume covered
    target = total_vol * value_area_pct
    lo_i = hi_i = poc_idx
    covered = volume_at_price[poc_idx]
    while covered < target and (lo_i > 0 or hi_i < bins - 1):
        next_lo = volume_at_price[lo_i - 1] if lo_i > 0 else -1
        next_hi = volume_at_price[hi_i + 1] if hi_i < bins - 1 else -1
        if next_hi >= next_lo and hi_i < bins - 1:
            hi_i += 1
            covered += volume_at_price[hi_i]
        elif lo_i > 0:
            lo_i -= 1
            covered += volume_at_price[lo_i]
        else:
            break

    vah = float(price_bins[hi_i + 1]) if hi_i < bins else float(price_bins[bins])
    val = float(price_bins[lo_i])

    # HVN / LVN detection
    max_vol = volume_at_price.max()
    hvn_idx = np.where(volume_at_price >= hvn_threshold * max_vol)[0]
    lvn_idx = np.where(volume_at_price <= lvn_threshold * max_vol)[0]

    hvn = [round(float((price_bins[i] + price_bins[i + 1]) / 2), 2) for i in hvn_idx]
    lvn = [round(float((price_bins[i] + price_bins[i + 1]) / 2), 2) for i in lvn_idx]

    # Current price context
    current_price = float(clean['Close'].iloc[-1])
    in_value_area = val <= current_price <= vah
    above_poc = current_price > poc_price

    # Profile shape heuristic: compare volume above vs below POC
    above_vol = volume_at_price[poc_idx:].sum()
    below_vol = total_vol - above_vol
    ratio = above_vol / max(below_vol, 1)
    if ratio > 1.5:
        shape = 'b-shaped'     # More volume above = acceptance higher
    elif ratio < 0.67:
        shape = 'p-shaped'     # More volume below = acceptance lower
    else:
        shape = 'balanced'

    return VolumeProfileResult(
        poc=round(poc_price, 2),
        vah=round(vah, 2),
        val=round(val, 2),
        hvn=hvn,
        lvn=lvn,
        bin_prices=price_bins,
        volumes=volume_at_price,
        total_volume=float(total_vol),
        in_value_area=in_value_area,
        above_poc=above_poc,
        profile_shape=shape,
    )


# ============================================================
# COMPOSITE INDICATOR SCORE
# ============================================================

def composite_indicator_score(df: pd.DataFrame) -> Dict:
    """
    Composite score combining all new indicators into a single signal.

    Returns dict with 'score' (0-100), 'components', and 'summary'.
    """
    components = {}
    points = 0
    max_points = 0

    # Coppock (weight 25)
    copp = coppock_signal(df)
    components['coppock'] = copp
    max_points += 25
    if copp['signal'] == 'BUY_SETUP':
        points += 25
    elif copp['signal'] == 'TURNING_UP':
        points += 15
    elif copp['signal'] == 'NEUTRAL':
        points += 5

    # Chaos / Alligator (weight 25)
    chaos = chaos_analysis(df)
    components['chaos'] = chaos
    max_points += 25
    if chaos['alligator_state'] == 'AWAKE_BULLISH':
        points += 25
    elif chaos['alligator_state'] == 'TRANSITIONING':
        points += 10
    elif chaos['alligator_state'] == 'SLEEPING':
        points += 5

    # Awesome Oscillator (weight 20)
    max_points += 20
    if chaos['ao_rising'] and chaos['awesome_osc'] > 0:
        points += 20
    elif chaos['ao_rising']:
        points += 12
    elif chaos['awesome_osc'] > 0:
        points += 8

    # Accelerator (weight 15)
    max_points += 15
    if chaos['ac_rising'] and chaos['accel_osc'] > 0:
        points += 15
    elif chaos['ac_rising']:
        points += 8

    # Volume Profile position (weight 15)
    vp = enhanced_volume_profile(df)
    components['volume_profile'] = {
        'poc': vp.poc if vp else None,
        'vah': vp.vah if vp else None,
        'val': vp.val if vp else None,
        'shape': vp.profile_shape if vp else None,
        'in_value_area': vp.in_value_area if vp else None,
        'above_poc': vp.above_poc if vp else None,
    }
    max_points += 15
    if vp:
        if vp.above_poc and vp.in_value_area:
            points += 15
        elif vp.above_poc:
            points += 10
        elif vp.in_value_area:
            points += 8

    score = round((points / max_points) * 100, 1) if max_points > 0 else 0

    if score >= 75:
        summary = 'STRONG BUY SETUP — multiple indicators aligned'
    elif score >= 55:
        summary = 'MODERATE BUY — partial alignment'
    elif score >= 35:
        summary = 'NEUTRAL — mixed signals'
    else:
        summary = 'BEARISH / NO SETUP — avoid longs'

    return {'score': score, 'components': components, 'summary': summary}
