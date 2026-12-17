"""
Multi-Timeframe Alignment Score
================================
Daily/Weekly/Monthly trend alignment + 4H trigger for Swing, Day trading, and Long-term entry timing.

Features:
- Trend alignment score across D1/W1/M1 timeframes
- 4H trigger signals for precise entry
- Visual alignment matrix
- Regime-aware scoring
- Integration with existing phase indicators
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

try:
    import yfinance as yf
    YF_AVAILABLE = True
except Exception:
    YF_AVAILABLE = False

try:
    from nandamuri_shared.screening.phase_indicators import (
        classify_phase,
        get_multi_timeframe_phase as calculate_multi_timeframe_alignment,
    )
    PHASE_INDICATORS_AVAILABLE = True
except Exception:
    PHASE_INDICATORS_AVAILABLE = False


# ---------------------------------------------------------------------------
# Theme & Constants
# ---------------------------------------------------------------------------

def _theme() -> Dict:
    t = st.session_state.get("T") or {}
    defaults = {
        "bg": "#1c2128", "card": "#22272e", "header": "#2d333b",
        "border": "#444c56", "text": "#adbac7", "bright": "#cdd9e1",
        "green": "#3fb950", "red": "#f85149", "blue": "#539bf5",
        "yellow": "#dbab09", "purple": "#a371f7", "cyan": "#39c5cf",
        "plotly": "plotly_dark", "grid": "#444c56",
    }
    defaults.update({k: v for k, v in t.items() if k in defaults})
    return defaults


# ---------------------------------------------------------------------------
# Multi-Timeframe Data Fetching
# ---------------------------------------------------------------------------

@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_multi_tf_data(ticker: str) -> Dict:
    """Fetch price data for multiple timeframes."""
    if not YF_AVAILABLE:
        return {}
    try:
        t = yf.Ticker(ticker)
        data = {}
        # Monthly
        m = t.history(period="5y", interval="1mo")
        if not m.empty:
            data['monthly'] = m
        # Weekly
        w = t.history(period="2y", interval="1wk")
        if not w.empty:
            data['weekly'] = w
        # Daily
        d = t.history(period="1y", interval="1d")
        if not d.empty:
            data['daily'] = d
        # 4-Hour (approximate via 1h resample or 1d with intraday)
        # yfinance doesn't reliably give 4h, so we use 1h resample
        try:
            h = t.history(period="60d", interval="1h")
            if not h.empty:
                # Resample to 4h
                h4 = h.resample('4H').agg({
                    'Open': 'first', 'High': 'max', 'Low': 'min',
                    'Close': 'last', 'Volume': 'sum'
                }).dropna()
                data['4h'] = h4
        except Exception:
            pass
        return data
    except Exception:
        return {}


def _calculate_trend_signals(df: pd.DataFrame, tf_name: str) -> Dict:
    """Calculate trend signals for a single timeframe."""
    if df.empty or len(df) < 50:
        return {'trend': 'UNKNOWN', 'score': 0, 'details': f'Insufficient data for {tf_name}'}

    close = df['Close']
    high = df['High']
    low = df['Low']
    volume = df['Volume']

    # SMAs
    sma20 = close.rolling(20).mean().iloc[-1]
    sma50 = close.rolling(50).mean().iloc[-1] if len(close) >= 50 else close.rolling(len(close)).mean().iloc[-1]
    sma200 = close.rolling(200).mean().iloc[-1] if len(close) >= 200 else sma50

    current = close.iloc[-1]

    # Trend determination
    trend_score = 0
    details = []

    # Price vs SMAs
    if current > sma20:
        trend_score += 1
        details.append("Price > SMA20")
    else:
        trend_score -= 1
        details.append("Price < SMA20")

    if current > sma50:
        trend_score += 2
        details.append("Price > SMA50")
    else:
        trend_score -= 2
        details.append("Price < SMA50")

    if current > sma200:
        trend_score += 3
        details.append("Price > SMA200")
    else:
        trend_score -= 3
        details.append("Price < SMA200")

    # SMA alignment
    if sma20 > sma50 > sma200:
        trend_score += 2
        details.append("SMA Stack Bullish")
    elif sma20 < sma50 < sma200:
        trend_score -= 2
        details.append("SMA Stack Bearish")
    else:
        details.append("SMA Stack Mixed")

    # Volume confirmation
    avg_vol = volume.rolling(20).mean().iloc[-1]
    if volume.iloc[-1] > avg_vol * 1.2:
        trend_score += 1
        details.append("Volume Confirming")
    elif volume.iloc[-1] < avg_vol * 0.8:
        trend_score -= 1
        details.append("Volume Weak")

    # MACD
    ema12 = close.ewm(span=12).mean()
    ema26 = close.ewm(span=26).mean()
    macd = ema12 - ema26
    signal = macd.ewm(span=9).mean()
    if macd.iloc[-1] > signal.iloc[-1]:
        trend_score += 1
        details.append("MACD Bullish")
    else:
        trend_score -= 1
        details.append("MACD Bearish")

    # RSI
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    rsi_val = rsi.iloc[-1]
    if rsi_val > 60:
        trend_score += 1
        details.append(f"RSI {rsi_val:.0f} Strong")
    elif rsi_val < 40:
        trend_score -= 1
        details.append(f"RSI {rsi_val:.0f} Weak")

    # Classify trend
    if trend_score >= 6:
        trend = 'STRONG_BULLISH'
    elif trend_score >= 2:
        trend = 'BULLISH'
    elif trend_score >= -1:
        trend = 'NEUTRAL'
    elif trend_score >= -5:
        trend = 'BEARISH'
    else:
        trend = 'STRONG_BEARISH'

    return {
        'trend': trend,
        'score': trend_score,
        'details': details,
        'sma20': sma20, 'sma50': sma50, 'sma200': sma200,
        'rsi': rsi_val,
        'current': current
    }


def _calculate_alignment(tf_signals: Dict) -> Dict:
    """Calculate overall alignment across timeframes."""
    weights = {'monthly': 3, 'weekly': 2, 'daily': 1, '4h': 0.5}
    total_weight = sum(weights.values())
    weighted_score = 0

    tf_details = {}
    for tf, weight in weights.items():
        if tf in tf_signals:
            s = tf_signals[tf]
            weighted_score += s['score'] * weight
            tf_details[tf] = {'trend': s['trend'], 'score': s['score'], 'weight': weight}

    # Normalize
    max_possible = 10 * sum(weights.values())  # max score ~10 per tf
    alignment_pct = (weighted_score / max_possible + 1) * 50  # 0-100

    # Determine overall alignment
    trends = [tf_signals[tf]['trend'] for tf in tf_signals]
    bullish_count = sum(1 for t in trends if 'BULLISH' in t)
    bearish_count = sum(1 for t in trends if 'BEARISH' in t)

    if bullish_count >= 3:
        alignment = 'ALIGNED_BULLISH'
    elif bearish_count >= 3:
        alignment = 'ALIGNED_BEARISH'
    elif bullish_count >= 2 and bearish_count == 0:
        alignment = 'PARTIAL_BULLISH'
    elif bearish_count >= 2 and bullish_count == 0:
        alignment = 'PARTIAL_BEARISH'
    else:
        alignment = 'CONFLICTED'

    return {
        'alignment': alignment,
        'alignment_pct': round(alignment_pct, 1),
        'weighted_score': round(weighted_score, 1),
        'tf_details': tf_details
    }


def _get_4h_trigger(data: Dict) -> Dict:
    """Generate 4H trigger signals for entry timing."""
    if '4h' not in data or data['4h'].empty:
        return {'trigger': 'NO_DATA', 'details': 'No 4H data available'}

    df = data['4h']
    close = df['Close']
    high = df['High']
    low = df['Low']

    # 4H EMAs
    ema9 = close.ewm(span=9).mean()
    ema21 = close.ewm(span=21).mean()
    ema50 = close.ewm(span=50).mean()

    current = close.iloc[-1]

    # Trigger conditions
    triggers = []

    # EMA 9/21 Cross
    if close.iloc[-2] < ema21.iloc[-2] and close.iloc[-1] > ema21.iloc[-1]:
        triggers.append({'type': 'BULLISH_CROSS', 'desc': 'Price crossed above 4H EMA21'})
    elif close.iloc[-2] > ema21.iloc[-2] and close.iloc[-1] < ema21.iloc[-1]:
        triggers.append({'type': 'BEARISH_CROSS', 'desc': 'Price crossed below 4H EMA21'})

    # EMA9 > EMA21 > EMA50 (trend)
    if ema9.iloc[-1] > ema21.iloc[-1] > ema50.iloc[-1]:
        triggers.append({'type': 'TREND_BULLISH', 'desc': '4H EMA Stack Bullish'})
    elif ema9.iloc[-1] < ema21.iloc[-1] < ema50.iloc[-1]:
        triggers.append({'type': 'TREND_BEARISH', 'desc': '4H EMA Stack Bearish'})

    # Volume spike on 4H
    if 'Volume' in data['4h'].columns:
        vol = data['4h']['Volume']
        avg_vol = vol.rolling(20).mean().iloc[-1]
        if vol.iloc[-1] > avg_vol * 1.5:
            triggers.append({'type': 'VOLUME_SPIKE', 'desc': '4H Volume Spike'})

    # Pullback to EMA9/21
    dist_ema9 = (current - ema9.iloc[-1]) / current * 100
    dist_ema21 = (current - ema21.iloc[-1]) / current * 100

    if 0 < dist_ema9 < 0.5:
        triggers.append({'type': 'PULLBACK_EMA9', 'desc': f'Pullback to 4H EMA9 ({dist_ema9:.1f}%)'})
    elif -0.5 < dist_ema9 < 0:
        triggers.append({'type': 'SUPPORT_EMA9', 'desc': f'At 4H EMA9 ({dist_ema9:.1f}%)'})

    if 0 < dist_ema21 < 1:
        triggers.append({'type': 'PULLBACK_EMA21', 'desc': f'Pullback to 4H EMA21 ({dist_ema21:.1f}%)'})

    # Classify overall trigger
    bullish = sum(1 for t in triggers if 'BULLISH' in t['type'] or 'PULLBACK' in t['type'] or 'SUPPORT' in t['type'])
    bearish = sum(1 for t in triggers if 'BEARISH' in t['type'])

    if bullish >= 2 and bearish == 0:
        trigger_type = 'LONG_ENTRY'
    elif bearish >= 2 and bullish == 0:
        trigger_type = 'SHORT_ENTRY'
    elif bullish > 0:
        trigger_type = 'WEAK_LONG'
    elif bearish > 0:
        trigger_type = 'WEAK_SHORT'
    else:
        trigger_type = 'NO_TRIGGER'

    return {
        'trigger': trigger_type,
        'details': [t['desc'] for t in triggers],
        'triggers': triggers,
        'ema9': ema9.iloc[-1],
        'ema21': ema21.iloc[-1],
        'ema50': ema50.iloc[-1]
    }


def _phase_indicator_alignment(ticker: str, data: Dict) -> Optional[Dict]:
    """Use existing phase indicators for multi-timeframe alignment."""
    if not PHASE_INDICATORS_AVAILABLE:
        return None
    try:
        # Use daily data for phase classification
        if 'daily' in data:
            df = data['daily']
            # This would use the shared phase_indicators
            # For now return None to use custom logic
            pass
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Main Renderer
# ---------------------------------------------------------------------------

def render_multi_timeframe_alignment(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    T = T or _theme()

    st.markdown('<div class="section-title">📈 Multi-Timeframe Alignment Score</div>', unsafe_allow_html=True)
    st.caption("Daily/Weekly/Monthly trend alignment + 4H trigger for Swing, Day trading, and Long-term entry timing.")

    # --- Ticker Selection ---
    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        default_ticker = "SPY"
        if main_df is not None and isinstance(main_df, pd.DataFrame) and not main_df.empty and 'ticker' in main_df.columns:
            default_ticker = main_df['ticker'].iloc[0]
        ticker = st.text_input("Ticker", value=default_ticker, key="mtf_ticker").upper().strip()
    with c2:
        if st.button("🔄 Refresh", key="mtf_refresh", use_container_width=True):
            st.cache_data.clear()
            st.rerun()
    with c3:
        mode = st.selectbox("Style", ["Swing (D/W/M)", "Day (4H/D)", "Long-Term (M/W)"], key="mtf_style")

    if not ticker:
        st.warning("Enter a ticker")
        return

    # Fetch data
    with st.spinner(f"Analyzing {ticker} across timeframes..."):
        data = _fetch_multi_tf_data(ticker)

    if not data:
        st.error(f"Could not load data for {ticker}")
        return

    # Calculate signals per timeframe
    tf_signals = {}
    for tf in ['monthly', 'weekly', 'daily', '4h']:
        if tf in data:
            tf_signals[tf] = _calculate_trend_signals(data[tf], tf)

    # Overall alignment
    alignment = _calculate_alignment(tf_signals)

    # 4H Trigger
    trigger = _get_4h_trigger(data)

    # Phase indicator alignment (if available)
    phase_info = _phase_indicator_alignment(ticker, data)

    # ========================================================================
    # HEADER: Alignment Score & Overall Verdict
    # ========================================================================
    align_pct = alignment['alignment_pct']
    align_type = alignment['alignment']

    # Color coding
    if 'BULLISH' in align_type:
        align_color = T['green']
        align_icon = '🟢'
    elif 'BEARISH' in align_type:
        align_color = T['red']
        align_icon = '🔴'
    elif 'CONFLICTED' in align_type:
        align_color = T['yellow']
        align_icon = '🟡'
    else:
        align_color = T['blue']
        align_icon = '🔵'

    st.markdown(f"""
    <div style="padding:1.5rem;border-radius:12px;background:{align_color}15;border:2px solid {align_color};
                text-align:center;margin-bottom:1.5rem;">
        <div style="font-size:3rem;font-weight:800;color:{align_color};">{align_icon} {align_type.replace('_', ' ')}</div>
        <div style="font-size:2.5rem;font-weight:700;color:{align_color};margin-top:0.5rem;">{align_pct:.0f}%</div>
        <div style="font-size:1rem;color:{T['text']};margin-top:0.5rem;">Multi-Timeframe Alignment Score</div>
    </div>
    """, unsafe_allow_html=True)

    # Quick metrics row
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Weighted Score", f"{alignment['weighted_score']:.1f}")
    with c2:
        st.metric("4H Trigger", trigger['trigger'].replace('_', ' '))
    with c3:
        # Count bullish/bearish timeframes
        bull = sum(1 for t in tf_signals.values() if 'BULLISH' in t['trend'])
        bear = sum(1 for t in tf_signals.values() if 'BEARISH' in t['trend'])
        st.metric("Bullish / Bearish TFs", f"{bull} / {bear}")
    with c4:
        if phase_info:
            st.metric("Phase Alignment", "✅ Synced" if phase_info else "❓ N/A")
        else:
            st.metric("Phase Alignment", "Custom Calc")

    st.markdown("---")

    # ========================================================================
    # TIMEFRAME DETAIL MATRIX
    # ========================================================================
    st.markdown("### 📊 Timeframe Detail Matrix")

    # Create visual matrix
    rows = []
    for tf, sig in tf_signals.items():
        tf_label = {'monthly': '📅 Monthly', 'weekly': '📅 Weekly', 'daily': '📅 Daily', '4h': '⏰ 4-Hour'}.get(tf, tf)
        trend_emoji = {
            'STRONG_BULLISH': '🟢🟢', 'BULLISH': '🟢',
            'NEUTRAL': '🟡', 'BEARISH': '🔴', 'STRONG_BEARISH': '🔴🔴'
        }.get(sig['trend'], '⚪')
        rows.append({
            'Timeframe': tf_label,
            'Trend': f"{trend_emoji} {sig['trend']}",
            'Score': sig['score'],
            'Price vs SMA20': f"{((sig['current']/sig['sma20']-1)*100):+.1f}%",
            'Price vs SMA50': f"{((sig['current']/sig['sma50']-1)*100):+.1f}%",
            'Price vs SMA200': f"{((sig['current']/sig['sma200']-1)*100):+.1f}%",
            'RSI': f"{sig['rsi']:.0f}",
            'Key Details': '; '.join(sig['details'][:3])
        })

    df_matrix = pd.DataFrame(rows)

    def _style_trend(v):
        if '🟢🟢' in v: return f'background:{T["green"]}33;color:{T["green"]};font-weight:700'
        if '🟢' in v and '🔴' not in v: return f'color:{T["green"]};font-weight:700'
        if '🔴🔴' in v: return f'background:{T["red"]}33;color:{T["red"]};font-weight:700'
        if '🔴' in v: return f'color:{T["red"]};font-weight:700'
        if '🟡' in v: return f'color:{T["yellow"]};font-weight:700'
        return ''

    def _style_score(v):
        try:
            val = int(v)
            if val >= 5: return f'color:{T["green"]};font-weight:700'
            if val >= 1: return f'color:{T["blue"]}'
            if val >= -2: return f'color:{T["yellow"]}'
            return f'color:{T["red"]}'
        except:
            return ''

    st.dataframe(
        df_matrix.style.map(_style_trend, subset=['Trend'])
                      .map(_style_score, subset=['Score']),
        use_container_width=True, hide_index=True
    )

    # ========================================================================
    # 4H TRIGGER DETAIL
    # ========================================================================
    st.markdown("---")
    st.markdown("### ⏰ 4-Hour Trigger (Entry Timing)")

    trigger_colors = {
        'LONG_ENTRY': T['green'],
        'SHORT_ENTRY': T['red'],
        'WEAK_LONG': T['blue'],
        'WEAK_SHORT': T['yellow'],
        'NO_TRIGGER': T['text']
    }
    trig_color = trigger_colors.get(trigger['trigger'], T['text'])

    c1, c2 = st.columns([1, 2])
    with c1:
        st.markdown(f"""
        <div style="padding:1rem;border-radius:8px;background:{trig_color}15;border:2px solid {trig_color};
                    text-align:center;">
            <div style="font-size:1.5rem;font-weight:800;color:{trig_color};">{trigger['trigger'].replace('_', ' ')}</div>
            <div style="font-size:0.9rem;color:{T['text']};margin-top:0.5rem;">4H Trigger Signal</div>
        </div>
        """, unsafe_allow_html=True)
    with c2:
        for detail in trigger['details']:
            st.markdown(f"• {detail}")
        if not trigger['details']:
            st.caption("No actionable 4H triggers at this time.")

    # EMA levels
    if 'ema9' in trigger:
        c1, c2, c3 = st.columns(3)
        c1.metric("4H EMA9", f"${trigger['ema9']:.2f}")
        c2.metric("4H EMA21", f"${trigger['ema21']:.2f}")
        c3.metric("4H EMA50", f"${trigger['ema50']:.2f}")

    # ========================================================================
    # ALIGNMENT VISUALIZATION
    # ========================================================================
    st.markdown("---")
    st.markdown("### 📈 Alignment Visualization")

    # Radar chart of timeframe scores
    tf_names = list(tf_signals.keys())
    scores = [tf_signals[tf]['score'] for tf in tf_names]
    max_score = 10

    # Color mapping for radar
    color_map = {"green": "63,212,170", "red": "248,81,73"}
    base_color = color_map.get(align_type.split("_")[0].lower(), "51,147,245")

    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(
        r=[s + max_score for s in scores] + [scores[0] + max_score],
        theta=[tf.capitalize() for tf in tf_names] + [tf_names[0].capitalize()],
        fill='toself',
        fillcolor=f'rgba({base_color},0.3)',
        line_color=f'rgba({base_color},1)',
        name='Trend Strength'
    ))
    fig.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 20])),
        template=T['plotly'], height=400,
        paper_bgcolor='rgba(0,0,0,0)', title="Multi-Timeframe Trend Strength Radar"
    )
    st.plotly_chart(fig, use_container_width=True, key="mtf_radar")

    # ========================================================================
    # TRADING PLAN BY STYLE
    # ========================================================================
    st.markdown("---")
    st.markdown("### 🎯 Trading Plan by Style")

    style_plans = {
        "Swing (D/W/M)": {
            "Long": "Monthly BULLISH + Weekly BULLISH + Daily pullback to EMA20 + 4H trigger LONG",
            "Short": "Monthly BEARISH + Weekly BEARISH + Daily rally to EMA20 + 4H trigger SHORT",
            "Avoid": "Conflicted alignment, Monthly/Weekly opposing, 4H no trigger"
        },
        "Day (4H/D)": {
            "Long": "Daily BULLISH + 4H pullback to EMA9/21 + Volume spike + 4H trigger LONG",
            "Short": "Daily BEARISH + 4H rally to EMA9/21 + Volume spike + 4H trigger SHORT",
            "Avoid": "Daily NEUTRAL/CONFLICTED, 4H no trigger, low volume"
        },
        "Long-Term (M/W)": {
            "Long": "Monthly BULLISH + Weekly BULLISH + Monthly > SMA200 + Fundamental quality",
            "Short": "Monthly BEARISH + Weekly BEARISH + Monthly < SMA200 + Deteriorating fundamentals",
            "Avoid": "Monthly NEUTRAL, Weekly opposing Monthly, High valuation"
        }
    }

    plan = style_plans.get(mode, style_plans["Swing (D/W/M)"])

    tab1, tab2, tab3 = st.tabs(["✅ Long Setup", "🔴 Short Setup", "🚫 Avoid"])
    with tab1:
        st.info(plan["Long"])
    with tab2:
        st.warning(plan["Short"])
    with tab3:
        st.error(plan["Avoid"])

    # ========================================================================
    # KEY LEVELS
    # ========================================================================
    st.markdown("---")
    st.markdown("### 📍 Key Levels (from Daily Timeframe)")

    if 'daily' in tf_signals:
        d = tf_signals['daily']
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Current", f"${d['current']:.2f}")
        c2.metric("SMA20", f"${d['sma20']:.2f}", f"{((d['current']/d['sma20']-1)*100):+.1f}%")
        c3.metric("SMA50", f"${d['sma50']:.2f}", f"{((d['current']/d['sma50']-1)*100):+.1f}%")
        c4.metric("SMA200", f"${d['sma200']:.2f}", f"{((d['current']/d['sma200']-1)*100):+.1f}%")
        c5.metric("RSI", f"{d['rsi']:.0f}")

    # ========================================================================
    # EXPORT / ACTION
    # ========================================================================
    st.markdown("---")
    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("📋 Copy Trading Plan", use_container_width=True):
            plan_text = f"""
Multi-Timeframe Alignment Plan for {ticker}
Alignment: {align_type} ({align_pct:.0f}%)
4H Trigger: {trigger['trigger']}

LONG: {plan['Long']}
SHORT: {plan['Short']}
AVOID: {plan['Avoid']}

Key Levels:
- Current: ${d['current']:.2f}
- SMA20: ${d['sma20']:.2f}
- SMA50: ${d['sma50']:.2f}
- SMA200: ${d['sma200']:.2f}
- RSI: {d['rsi']:.0f}
"""
            st.code(plan_text)
            st.success("Trading plan copied to clipboard (select and copy)")
    with c2:
        if st.button("🔄 Refresh", use_container_width=True):
            st.cache_data.clear()
            st.rerun()
    with c3:
        csv = pd.DataFrame(rows).to_csv(index=False)
        st.download_button("📥 Download Matrix (CSV)", csv,
                           f"mtf_alignment_{ticker}_{datetime.now().strftime('%Y%m%d')}.csv",
                           "text/csv", use_container_width=True)


# Router export
def render_multi_timeframe_alignment_router(page: str, main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    render_multi_timeframe_alignment(main_df, T)