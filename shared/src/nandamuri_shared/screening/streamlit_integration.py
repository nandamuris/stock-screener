"""
Streamlit Integration Module for Nandamuri Alpha Terminal.

This module provides UI components that connect the new engine features to the
Streamlit dashboard:
- Multi-timeframe Phase Confirmation
- Sector-Relative Strength Analysis
- Macro Regime Dashboard
- Adaptive Thresholds Panel
- Walk-Forward Backtest Runner
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

# Import engine modules
IMPORT_ERROR = None
try:
    from nandamuri_shared.screening.phase_indicators import (
        get_multi_timeframe_phase,
        get_sector_etf,
        calculate_sector_relative_strength,
        classify_phase,
    )
    from nandamuri_shared.screening.macro_regime import (
        get_macro_regime,
        get_regime_adjusted_params,
        fetch_macro_data,
        calculate_yield_curve,
        calculate_credit_spread,
        calculate_vix_term_structure,
        calculate_dollar_index,
        calculate_spy_rsi_weekly,
    )
    from nandamuri_shared.screening.signal_engine import (
        score_buy_signal,
        get_regime_adjusted_params as signal_get_regime_params,
    )
    from nandamuri_shared.screening.backtest import (
        run_backtest,
        format_backtest_results,
        BacktestEngine,
    )
    from nandamuri_shared.data.fetcher import YahooFinanceFetcher
    from nandamuri_shared.data.fundamentals_fetcher import fetch_quarterly_financials, analyze_fundamentals_for_signal
    from nandamuri_shared.screening.phase_indicators import (
        calculate_relative_strength,
        calculate_sma,
        detect_vcp_pattern,
    )
    ENGINE_AVAILABLE = True
except ImportError as e:
    ENGINE_AVAILABLE = False
    IMPORT_ERROR = str(e)


def render_multiframe_phase_tab(T, df, watchlist_tickers: List[str]):
    """Render Multi-Timeframe Phase Confirmation tab."""
    st.markdown('<div class="section-title">📊 Multi-Timeframe Phase Alignment</div>', unsafe_allow_html=True)

    if not ENGINE_AVAILABLE:
        st.error(f"Engine not available: {IMPORT_ERROR}")
        return

    if not watchlist_tickers:
        st.info("Add tickers to watchlist to analyze multi-timeframe phase")
        return

    fetcher = YahooFinanceFetcher()

    col1, col2 = st.columns([1, 3])
    with col1:
        selected_ticker = st.selectbox("Select Ticker", watchlist_tickers, key="mtf_ticker")
        analyze_btn = st.button("Analyze Multi-Timeframe", type="primary", key="mtf_analyze")

    if analyze_btn or 'mtf_result' in st.session_state:
        with st.spinner("Fetching daily/weekly/monthly data..."):
            if analyze_btn:
                mtf_result = get_multi_timeframe_phase(fetcher, selected_ticker)
                st.session_state['mtf_result'] = mtf_result
            else:
                mtf_result = st.session_state['mtf_result']

        if mtf_result:
            # Alignment Score Display
            alignment_score = mtf_result.get('alignment_score', 0)
            score_color = T['green'] if alignment_score >= 80 else (T['yellow'] if alignment_score >= 50 else T['red'])

            with col2:
                st.markdown(f"""
                <div style="text-align:center; padding:1rem; background:var(--t-card); border-radius:8px; border:2px solid {score_color};">
                    <h2 style="color:{score_color}; margin:0;">Alignment Score: {alignment_score}/100</h2>
                    <p style="margin:0.5rem 0;">Daily: {mtf_result['daily_phase']} | Weekly: {mtf_result['weekly_phase']} | Monthly: {mtf_result['monthly_phase']}</p>
                </div>
                """, unsafe_allow_html=True)

            # Phase Details Table
            tf_data = mtf_result.get('timeframes', {})
            rows = []
            for tf_name in ['daily', 'weekly', 'monthly']:
                tf = tf_data.get(tf_name, {})
                if tf.get('phase', 0) > 0:
                    phase_map = {1: '🟡 Base', 2: '🟢 Uptrend', 3: '🟡 Distribution', 4: '🔴 Downtrend'}
                    rows.append({
                        'Timeframe': tf_name.capitalize(),
                        'Phase': phase_map.get(tf['phase'], f"Phase {tf['phase']}"),
                        'Confidence': f"{tf.get('confidence', 0):.0f}%",
                        '50 SMA': fmt_price(tf.get('sma_50')) if tf.get('sma_50') else "—",
                        '200 SMA': fmt_price(tf.get('sma_200')) if tf.get('sma_200') else "—",
                        'Slope 50': fmt_slope(tf.get('slope_50')) if tf.get('slope_50') is not None else "—",
                        'Dist 50 SMA': fmt_pct(tf.get('distance_from_50sma')) if tf.get('distance_from_50sma') is not None else "—",
                    })

            if rows:
                tf_df = pd.DataFrame(rows)
                st.dataframe(tf_df, width='stretch', hide_index=True)

            # Interpretation
            st.markdown("---")
            if mtf_result.get('strong_alignment'):
                st.success("✅ **Strong Alignment**: Daily Phase 2 + Weekly Phase 2 = High conviction uptrend")
            elif mtf_result.get('weak_alignment'):
                st.warning("⚠️ **Weak Alignment**: Daily Phase 2 + Weekly Phase 1 = Breakout attempt from base")
            elif mtf_result.get('conflict'):
                st.error(f"❌ **Conflict**: Daily Phase 2 but Weekly Phase {mtf_result['weekly_phase']} = Short-term bounce in downtrend")
            else:
                st.info("ℹ️ **Mixed**: Daily not in Phase 2 - wait for clearer setup")

            if mtf_result.get('monthly_bullish'):
                st.success("📈 Monthly context: Bullish (supports long)")
            elif mtf_result.get('monthly_bearish'):
                st.warning("📉 Monthly context: Bearish (caution on longs)")


def render_sector_rs_tab(T, df, watchlist_tickers: List[str]):
    """Render Sector-Relative Strength tab."""
    st.markdown('<div class="section-title">🏭 Sector-Relative Strength (vs Sector ETF)</div>', unsafe_allow_html=True)

    if not ENGINE_AVAILABLE:
        st.error(f"Engine not available: {IMPORT_ERROR}")
        return

    fetcher = YahooFinanceFetcher()

    col1, col2 = st.columns([1, 3])
    with col1:
        selected_ticker = st.selectbox("Select Ticker", watchlist_tickers, key="sector_rs_ticker")
        analyze_btn = st.button("Analyze Sector RS", type="primary", key="sector_rs_analyze")

    if analyze_btn or 'sector_rs_result' in st.session_state:
        # Get sector from dataframe
        sector = None
        if 'sector' in df.columns:
            mask = df['ticker'] == selected_ticker
            if mask.any():
                sector = df[mask]['sector'].values[0]

        if not sector:
            st.warning(f"No sector data for {selected_ticker}")
            return

        # Get price data
        price_data = fetcher.fetch_price_history(selected_ticker, period='2y', interval='1d')
        if price_data.empty:
            st.error(f"No price data for {selected_ticker}")
            return

        current_price = price_data['Close'].iloc[-1]

        with st.spinner(f"Analyzing {selected_ticker} ({sector}) vs sector ETF..."):
            if analyze_btn:
                sector_rs = calculate_sector_relative_strength(
                    fetcher, selected_ticker, sector, current_price, price_data
                )
                st.session_state['sector_rs_result'] = {'sector_rs': sector_rs, 'sector': sector}
            else:
                sector_rs = st.session_state['sector_rs_result']['sector_rs']
                sector = st.session_state['sector_rs_result']['sector']

        if sector_rs:
            sector_etf = sector_rs.get('sector_etf', 'SPY')
            slope = sector_rs.get('sector_rs_slope')
            leads_sector = sector_rs.get('leads_sector', False)
            sector_leads_spy = sector_rs.get('sector_leads_spy', False)
            double_leadership = sector_rs.get('double_leadership', False)

            with col2:
                st.markdown(f"**Sector**: {sector} | **Sector ETF**: {sector_etf}")

                if double_leadership:
                    st.success(f"⭐ **DOUBLE LEADERSHIP**: {selected_ticker} leads {sector} AND {sector} leads SPY")
                elif leads_sector:
                    st.success(f"✅ **Leads Sector**: {selected_ticker} outperforming {sector} (RS slope: {slope:.3f})")
                else:
                    st.info(f"ℹ️ Not leading sector (RS slope: {slope:.3f})")

                if sector_leads_spy:
                    st.success(f"✅ **Sector Leads SPY**: {sector} outperforming market")
                else:
                    st.warning(f"⚠️ Sector lagging SPY")

            # Show sector ETF performance
            st.markdown("---")
            sector_perf = fetcher.fetch_price_history(sector_etf, period='6mo', interval='1d')
            spy_perf = fetcher.fetch_price_history('SPY', period='6mo', interval='1d')

            if not sector_perf.empty and not spy_perf.empty:
                fig = go.Figure()

                # Normalize to 100
                sector_norm = sector_perf['Close'] / sector_perf['Close'].iloc[0] * 100
                spy_norm = spy_perf['Close'] / spy_perf['Close'].iloc[0] * 100

                # Align dates
                common_idx = sector_norm.index.intersection(spy_norm.index)
                if len(common_idx) > 0:
                    fig.add_trace(go.Scatter(
                        x=common_idx, y=sector_norm.loc[common_idx],
                        name=f'{sector} ({sector_etf})', line=dict(color=T['blue'], width=2)
                    ))
                    fig.add_trace(go.Scatter(
                        x=common_idx, y=spy_norm.loc[common_idx],
                        name='SPY', line=dict(color=T['yellow'], width=2)
                    ))
                    fig.add_trace(go.Scatter(
                        x=common_idx, y=(sector_norm.loc[common_idx] / spy_norm.loc[common_idx]) * 100,
                        name='RS Ratio (×100)', line=dict(color=T['purple'], width=1.5),
                        yaxis='y2'
                    ))

                    fig.update_layout(
                        template=T['plotly'], height=400,
                        yaxis=dict(title='Normalized (Base=100)'),
                        yaxis2=dict(title='RS Ratio', overlaying='y', side='right', showgrid=False),
                        hovermode='x unified',
                        paper_bgcolor=T['bg'], font=dict(color=T['bright'])
                    )
                    st.plotly_chart(fig, width='stretch', key="sector_rs_chart")


def render_macro_regime_tab(T):
    """Render Macro Regime Dashboard tab."""
    st.markdown('<div class="section-title">🌍 Macro Regime Dashboard</div>', unsafe_allow_html=True)

    if not ENGINE_AVAILABLE:
        st.error(f"Engine not available: {IMPORT_ERROR}")
        return

    fetcher = YahooFinanceFetcher()

    if st.button("🔄 Refresh Macro Regime", type="primary", key="macro_refresh"):
        st.cache_data.clear()
        if 'macro_regime' in st.session_state:
            del st.session_state['macro_regime']

    if 'macro_regime' not in st.session_state:
        with st.spinner("Fetching macro data (VIX, Yields, Dollar, Credit, SPY)..."):
            macro = get_macro_regime(fetcher)
            st.session_state['macro_regime'] = macro
    else:
        macro = st.session_state['macro_regime']

    if macro and 'error' not in macro:
        # Regime Header
        regime = macro.get('regime', 'Unknown')
        net_score = macro.get('net_score', 0)

        regime_colors = {
            'RISK-ON (Strong)': T['green'],
            'RISK-ON (Moderate)': T['green'],
            'TRANSITIONAL / Mixed': T['yellow'],
            'RISK-OFF (Moderate)': T['red'],
            'RISK-OFF (Strong)': T['red'],
        }
        regime_color = regime_colors.get(regime, T['text'])

        st.markdown(f"""
        <div style="text-align:center; padding:1.5rem; background:var(--t-card); border-radius:8px; border:2px solid {regime_color}; margin-bottom:1rem;">
            <h1 style="color:{regime_color}; margin:0;">{regime}</h1>
            <p style="margin:0.5rem 0; font-size:1.2rem;">Net Score: {net_score:+d} (Risk-On: {macro.get('risk_on_signals', 0)} | Risk-Off: {macro.get('risk_off_signals', 0)})</p>
            <p style="margin:0; font-size:0.8rem; opacity:0.7;">Updated: {macro.get('timestamp', '')[:19]}</p>
        </div>
        """, unsafe_allow_html=True)

        # Key Indicators Grid
        col1, col2, col3, col4, col5 = st.columns(5)

        # Yield Curve
        yc = macro.get('yield_curve', {})
        with col1:
            spread = yc.get('spread_10y_2y', 0)
            inverted = yc.get('inverted', False)
            recession = yc.get('recession_signal', False)
            color = T['red'] if inverted else (T['yellow'] if spread < 0.5 else T['green'])
            st.markdown(f"""
            <div class="terminal-card" style="text-align:center;">
                <div class="terminal-card-title">Yield Curve (10Y-2Y)</div>
                <div class="terminal-card-body" style="font-size:1.5rem; font-weight:700; color:{color};">
                    {spread:+.2f}%
                </div>
                <div style="font-size:0.7rem; color:{color};">
                    {'🔴 INVERTED' if inverted else ('🟡 Flat' if spread < 0.5 else '🟢 Normal')} {' | ⚠️ Recession Signal' if recession else ''}
                </div>
            </div>
            """, unsafe_allow_html=True)

        # Credit Spreads
        cs = macro.get('credit_spread', {})
        with col2:
            ratio = cs.get('hyg_lqd_ratio', 0)
            risk = cs.get('risk_appetite', 'neutral')
            trend = cs.get('ratio_trend', 'unknown')
            risk_colors = {'risk_on': T['green'], 'neutral': T['yellow'], 'risk_off': T['red']}
            st.markdown(f"""
            <div class="terminal-card" style="text-align:center;">
                <div class="terminal-card-title">Credit Spread (HYG/LQD)</div>
                <div class="terminal-card-body" style="font-size:1.5rem; font-weight:700; color:{risk_colors.get(risk, T['text'])};">
                    {ratio:.4f}
                </div>
                <div style="font-size:0.7rem; color:{risk_colors.get(risk, T['text'])};">
                    {risk.replace('_', ' ').title()} | {trend.title()}
                </div>
            </div>
            """, unsafe_allow_html=True)

        # VIX Term Structure
        vix = macro.get('vix_term_structure', {})
        with col3:
            vix_spot = vix.get('vix', 0)
            vix_3m = vix.get('vix_3m', 0)
            term = vix.get('term_structure', 'unknown')
            fear = vix.get('fear_level', 'unknown')
            fear_colors = {'low': T['green'], 'medium': T['yellow'], 'high': T['red'], 'extreme': T['red']}
            term_color = T['red'] if term == 'backwardation' else T['green']
            st.markdown(f"""
            <div class="terminal-card" style="text-align:center;">
                <div class="terminal-card-title">VIX Term Structure</div>
                <div class="terminal-card-body" style="font-size:1.5rem; font-weight:700; color:{fear_colors.get(fear, T['text'])};">
                    {vix_spot:.1f}
                </div>
                <div style="font-size:0.7rem; color:{term_color};">
                    {term.title()} | {fear.title()} Fear
                </div>
            </div>
            """, unsafe_allow_html=True)

        # Dollar Index
        dx = macro.get('dollar_index', {})
        with col4:
            dxy = dx.get('dxy', 0)
            trend = dx.get('dxy_trend', 'unknown')
            regime_dx = dx.get('dollar_regime', 'neutral')
            dx_colors = {'strong': T['red'], 'neutral': T['yellow'], 'weak': T['green']}
            st.markdown(f"""
            <div class="terminal-card" style="text-align:center;">
                <div class="terminal-card-title">Dollar Index (DXY)</div>
                <div class="terminal-card-body" style="font-size:1.5rem; font-weight:700; color:{dx_colors.get(regime_dx, T['text'])};">
                    {dxy:.1f}
                </div>
                <div style="font-size:0.7rem; color:{dx_colors.get(regime_dx, T['text'])};">
                    {regime_dx.title()} | {trend.title()}
                </div>
            </div>
            """, unsafe_allow_html=True)

        # SPY Weekly RSI
        rsi = macro.get('spy_weekly_rsi', {})
        with col5:
            rsi_val = rsi.get('spy_weekly_rsi', 0)
            signal = rsi.get('rsi_signal', 'neutral')
            rsi_colors = {'oversold': T['green'], 'neutral': T['yellow'], 'overbought': T['red']}
            st.markdown(f"""
            <div class="terminal-card" style="text-align:center;">
                <div class="terminal-card-title">SPY Weekly RSI</div>
                <div class="terminal-card-body" style="font-size:1.5rem; font-weight:700; color:{rsi_colors.get(signal, T['text'])};">
                    {rsi_val:.1f}
                </div>
                <div style="font-size:0.7rem; color:{rsi_colors.get(signal, T['text'])};">
                    {signal.title()}
                </div>
            </div>
            """, unsafe_allow_html=True)

        # Detailed Charts
        st.markdown("---")

        # Yield Curve Chart
        macro_data = fetch_macro_data(fetcher, period='2y')

        chart_cols = st.columns(2)

        with chart_cols[0]:
            # Yield curve over time
            tnx = macro_data.get('yield_10y')
            irx = macro_data.get('yield_2y')
            if tnx is not None and not tnx.empty and irx is not None and not irx.empty:
                common = tnx.index.intersection(irx.index)
                if len(common) > 0:
                    spread_series = (tnx.loc[common, 'Close'] - irx.loc[common, 'Close'])
                    fig = go.Figure()
                    fig.add_trace(go.Scatter(x=common, y=spread_series, name='10Y-2Y Spread', line=dict(color=T['blue'], width=2)))
                    fig.add_hline(y=0, line_dash="dash", line_color=T['red'], annotation_text="Inversion")
                    fig.add_hline(y=0.5, line_dash="dot", line_color=T['yellow'], annotation_text="Warning")
                    fig.update_layout(template=T['plotly'], height=300, title="10Y-2Y Yield Spread", paper_bgcolor=T['bg'])
                    st.plotly_chart(fig, width='stretch', key="yield_curve_chart")

        with chart_cols[1]:
            # Credit spread over time
            hyg = macro_data.get('hyg')
            lqd = macro_data.get('lqd')
            if hyg is not None and not hyg.empty and lqd is not None and not lqd.empty:
                common = hyg.index.intersection(lqd.index)
                if len(common) > 0:
                    ratio_series = hyg.loc[common, 'Close'] / lqd.loc[common, 'Close']
                    fig = go.Figure()
                    fig.add_trace(go.Scatter(x=common, y=ratio_series, name='HYG/LQD Ratio', line=dict(color=T['green'], width=2)))
                    fig.update_layout(template=T['plotly'], height=300, title="Credit Spread (HYG/LQD)", paper_bgcolor=T['bg'])
                    st.plotly_chart(fig, width='stretch', key="credit_spread_chart")

        chart_cols2 = st.columns(2)
        with chart_cols2[0]:
            # VIX
            vix_data = macro_data.get('vix')
            if vix_data is not None and not vix_data.empty:
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=vix_data.index, y=vix_data['Close'], name='VIX', line=dict(color=T['red'], width=2)))
                fig.add_hline(y=20, line_dash="dot", line_color=T['green'], annotation_text="Low Fear")
                fig.add_hline(y=30, line_dash="dot", line_color=T['yellow'], annotation_text="Elevated")
                fig.add_hline(y=40, line_dash="dash", line_color=T['red'], annotation_text="Panic")
                fig.update_layout(template=T['plotly'], height=300, title="VIX Spot", paper_bgcolor=T['bg'])
                st.plotly_chart(fig, width='stretch', key="vix_chart")

        with chart_cols2[1]:
            # DXY
            dxy_data = macro_data.get('dxy')
            if dxy_data is not None and not dxy_data.empty:
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=dxy_data.index, y=dxy_data['Close'], name='DXY', line=dict(color=T['blue'], width=2)))
                fig.update_layout(template=T['plotly'], height=300, title="Dollar Index (DXY)", paper_bgcolor=T['bg'])
                st.plotly_chart(fig, width='stretch', key="dxy_chart")

        # Regime-adapted parameters
        st.markdown("---")
        st.markdown('<div class="section-title">⚙️ Regime-Adapted Trading Parameters</div>', unsafe_allow_html=True)

        params = get_regime_adjusted_params(regime)
        param_cols = st.columns(4)
        with param_cols[0]:
            st.metric("Min Score", params['min_score'])
            st.metric("Min R/R", params['min_rr'])
        with param_cols[1]:
            st.metric("Max Position", f"{params['max_position_size']:.0%}")
            st.metric("Trail Stop", f"{params['trailing_stop_pct']:.0%}")
        with param_cols[2]:
            st.metric("Breakouts", "✅" if params['allow_breakouts'] else "❌")
            st.metric("Pullbacks", "✅" if params['allow_pullbacks'] else "❌")
        with param_cols[3]:
            st.metric("Partial Profit", "✅" if params['partial_profit_taking'] else "❌")
            st.metric("Max Portfolio Risk", f"{params['max_portfolio_risk']:.0%}")


def render_adaptive_thresholds_tab(T, df, watchlist_tickers: List[str]):
    """Render Adaptive Thresholds panel showing regime-adjusted scoring."""
    st.markdown('<div class="section-title">🎯 Adaptive Thresholds & Signal Scoring</div>', unsafe_allow_html=True)

    if not ENGINE_AVAILABLE:
        st.error(f"Engine not available: {IMPORT_ERROR}")
        return

    fetcher = YahooFinanceFetcher()

    col1, col2 = st.columns([1, 3])
    with col1:
        selected_ticker = st.selectbox("Select Ticker", watchlist_tickers, key="adaptive_ticker")
        show_details = st.checkbox("Show Score Breakdown", value=True, key="adaptive_details")
        analyze_btn = st.button("Score with Adaptive Thresholds", type="primary", key="adaptive_analyze")

    if analyze_btn or 'adaptive_result' in st.session_state:
        # Get sector
        sector = None
        if 'sector' in df.columns:
            mask = df['ticker'] == selected_ticker
            if mask.any():
                sector = df[mask]['sector'].values[0]

        price_data = fetcher.fetch_price_history(selected_ticker, period='2y', interval='1d')
        if price_data.empty:
            st.error(f"No price data for {selected_ticker}")
            return

        current_price = price_data['Close'].iloc[-1]

        # Get macro regime for adaptive params
        macro = get_macro_regime(fetcher)
        regime = macro.get('regime', 'RISK-OFF (Strong)')
        params = get_regime_adjusted_params(regime)

        with st.spinner("Scoring with adaptive thresholds..."):
            if analyze_btn:
                # Get fundamentals
                try:
                    quarterly = fetch_quarterly_financials(selected_ticker)
                    fundamentals = analyze_fundamentals_for_signal(quarterly)
                except:
                    fundamentals = {}

                # Phase info
                phase_info = classify_phase(price_data, current_price)

                # RS vs SPY
                spy_data = fetcher.fetch_price_history('SPY', period='2y', interval='1d')
                rs_series = calculate_relative_strength(price_data['Close'], spy_data['Close'], period=63)

                # VCP
                vcp_data = detect_vcp_pattern(price_data, current_price, phase_info)

                signal = score_buy_signal(
                    ticker=selected_ticker,
                    price_data=price_data,
                    current_price=current_price,
                    phase_info=phase_info,
                    rs_series=rs_series,
                    fundamentals=fundamentals,
                    vcp_data=vcp_data,
                    account_equity=100000,
                    risk_per_trade=0.01,
                    max_position_size=params['max_position_size'],
                )
                signal['macro_regime'] = regime
                signal['regime_params'] = params
                st.session_state['adaptive_result'] = signal
            else:
                signal = st.session_state['adaptive_result']

        if signal:
            is_buy = signal.get('is_buy', False)
            score = signal.get('score', 0)
            min_score = params['min_score']

            with col2:
                # Signal status
                if is_buy:
                    st.success(f"✅ **BUY SIGNAL** — Score: {score:.1f} (Threshold: {min_score})")
                else:
                    st.error(f"❌ **NO SIGNAL** — Score: {score:.1f} (Need: {min_score})")

                st.metric("Current Price", fmt_price(current_price))
                st.metric("Regime", regime)
                st.metric("Regime Min Score", min_score)
                st.metric("Regime Min R/R", params['min_rr'])
                st.metric("Max Position Size", f"{params['max_position_size']:.0%}")

            if show_details:
                st.markdown("---")
                details = signal.get('details', {})
                reasons = signal.get('reasons', [])

                # Score breakdown
                st.markdown("### Score Breakdown")
                breakdown_data = []

                score_components = {
                    'Technical Trend': details.get('trend_score', 0),
                    'Fundamentals': details.get('fundamental_score', 0),
                    'Volume': details.get('volume_score', 0),
                    'Relative Strength (SPY)': details.get('rs_score', 0),
                    'Risk/Reward': details.get('rr_score', 0),
                    'Entry Quality': details.get('entry_score', 0),
                    'VCP Bonus': details.get('vcp_bonus', 0),
                    'Multi-Timeframe': details.get('mtf_bonus', 0),
                    'Sector Leadership': details.get('sector_bonus', 0),
                }

                for name, val in score_components.items():
                    breakdown_data.append({'Component': name, 'Score': f"{val:.1f}"})

                if breakdown_data:
                    st.dataframe(pd.DataFrame(breakdown_data), width='stretch', hide_index=True)

                # Rationale
                if reasons:
                    st.markdown("### Rationale")
                    for r in reasons:
                        st.write(f"• {r}")

                # Position sizing
                pos = signal.get('position_sizing')
                if pos:
                    st.markdown("### Position Sizing")
                    pcol1, pcol2, pcol3, pcol4 = st.columns(4)
                    pcol1.metric("Shares", f"{pos['shares']:.2f}")
                    pcol2.metric("Position Value", fmt_price(pos['position_value']))
                    pcol3.metric("Risk $", fmt_price(pos['risk_dollar']))
                    pcol4.metric("Risk % Equity", f"{pos['risk_pct_of_equity']:.2f}%")
                    if pos.get('capped'):
                        st.warning(f"⚠️ Capped: {pos['reason']}")


def render_backtest_tab(T):
    """Render Walk-Forward Backtest Runner tab."""
    st.markdown('<div class="section-title">🧪 Walk-Forward Backtest Framework</div>', unsafe_allow_html=True)

    if not ENGINE_AVAILABLE:
        st.error(f"Engine not available: {IMPORT_ERROR}")
        return

    # Configuration
    col1, col2, col3 = st.columns(3)
    with col1:
        tickers_input = st.text_area(
            "Tickers (comma-separated)",
            value="AAPL,MSFT,NVDA,GOOGL,AMZN,META,JPM,V,UNH,JNJ,XOM,CVX,CAT,DE",
            key="bt_tickers",
            height=80
        )
        start_date = st.date_input("Start Date", value=datetime(2022, 1, 1), key="bt_start")
        end_date = st.date_input("End Date", value=datetime(2024, 12, 31), key="bt_end")

    with col2:
        initial_capital = st.number_input("Initial Capital", value=100000, step=10000, key="bt_capital")
        risk_per_trade = st.slider("Risk per Trade (%)", 0.5, 3.0, 1.0, 0.1, key="bt_risk") / 100
        max_position = st.slider("Max Position Size (%)", 5, 30, 20, 1, key="bt_maxpos") / 100
        min_score = st.slider("Min Signal Score", 50, 80, 60, 1, key="bt_minscore")

    with col3:
        train_window = st.number_input("Train Window (days)", value=252, step=21, key="bt_train")
        test_window = st.number_input("Test Window (days)", value=63, step=21, key="bt_test")
        step = st.number_input("Step Forward (days)", value=21, step=7, key="bt_step")
        monte_carlo = st.checkbox("Run Monte Carlo (1000 sims)", value=True, key="bt_mc")

    run_btn = st.button("🚀 Run Walk-Forward Backtest", type="primary", key="bt_run")

    if run_btn:
        tickers = [t.strip().upper() for t in tickers_input.split(',') if t.strip()]

        if len(tickers) < 2:
            st.error("Need at least 2 tickers")
            return

        with st.spinner(f"Running walk-forward backtest on {len(tickers)} tickers..."):
            try:
                results = run_backtest(
                    tickers=tickers,
                    start_date=start_date.strftime('%Y-%m-%d'),
                    end_date=end_date.strftime('%Y-%m-%d'),
                    initial_capital=initial_capital,
                    risk_per_trade=risk_per_trade,
                    max_position_size=max_position,
                    train_window=train_window,
                    test_window=test_window,
                    step=step,
                    min_score=min_score,
                    monte_carlo=monte_carlo,
                )

                if 'error' in results:
                    st.error(results['error'])
                    return

                st.session_state['backtest_results'] = results
                st.success("Backtest completed!")

            except Exception as e:
                st.error(f"Backtest failed: {e}")
                import traceback
                st.code(traceback.format_exc())

    # Display results
    if 'backtest_results' in st.session_state:
        results = st.session_state['backtest_results']
        s = results['summary']

        # Summary metrics
        st.markdown("---")
        st.markdown('<div class="section-title">📊 Backtest Summary</div>', unsafe_allow_html=True)

        mcol1, mcol2, mcol3, mcol4, mcol5, mcol6 = st.columns(6)
        mcol1.metric("Total Return", f"{s['total_return_pct']:+.2f}%")
        mcol2.metric("CAGR", f"{s['cagr_pct']:+.2f}%")
        mcol3.metric("Win Rate", f"{s['win_rate_pct']:.1f}%")
        mcol4.metric("Avg R-Multiple", f"{s['avg_r_multiple']:.2f}")
        mcol5.metric("Profit Factor", f"{s['profit_factor']:.2f}")
        mcol6.metric("Max DD", f"{s['max_drawdown_pct']:.2f}%")

        mcol7, mcol8, mcol9, mcol10 = st.columns(4)
        mcol7.metric("Sharpe", f"{s['sharpe_ratio']:.2f}")
        mcol8.metric("Calmar", f"{s['calmar_ratio']:.2f}")
        mcol9.metric("Expectancy", fmt_price(s['expectancy']))
        mcol10.metric("Total Trades", s['total_trades'])

        # Exit reasons
        st.markdown("### Exit Reasons")
        exit_df = pd.DataFrame(list(s['exit_reasons'].items()), columns=['Reason', 'Count'])
        st.dataframe(exit_df, width='stretch', hide_index=True)

        # Regime metrics
        if results.get('regime_metrics'):
            st.markdown("### Regime-Stratified Performance")
            regime_data = []
            for regime, metrics in results['regime_metrics'].items():
                regime_data.append({
                    'Regime': regime,
                    'Trades': metrics['trades'],
                    'Win Rate': f"{metrics['win_rate']*100:.0f}%",
                    'Avg R': f"{metrics['avg_r']:.2f}",
                    'Total P&L': fmt_price(metrics['total_pnl']),
                })
            st.dataframe(pd.DataFrame(regime_data), width='stretch', hide_index=True)

        # Equity curve
        if results.get('equity_curve'):
            eq_df = pd.DataFrame(results['equity_curve'])
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=eq_df['date'], y=eq_df['equity'],
                name='Equity', line=dict(color=T['green'], width=2)
            ))
            fig.add_trace(go.Scatter(
                x=eq_df['date'], y=eq_df['cash'],
                name='Cash', line=dict(color=T['blue'], width=1, dash='dot')
            ))
            fig.update_layout(
                template=T['plotly'], height=400, title="Equity Curve",
                paper_bgcolor=T['bg'], font=dict(color=T['bright'])
            )
            st.plotly_chart(fig, width='stretch', key="bt_equity_curve")

        # Monte Carlo
        if monte_carlo and results.get('monte_carlo'):
            st.markdown("---")
            st.markdown('<div class="section-title">🎲 Monte Carlo Confidence Intervals</div>', unsafe_allow_html=True)

            mc = results['monte_carlo']['confidence_intervals']

            mc_cols = st.columns(4)
            metrics_labels = ['total_return', 'max_dd', 'sharpe', 'win_rate']
            metric_names = ['Total Return (%)', 'Max DD (%)', 'Sharpe Ratio', 'Win Rate (%)']

            for i, (metric, name) in enumerate(zip(metrics_labels, metric_names)):
                with mc_cols[i]:
                    m = mc[metric]
                    st.metric(
                        name,
                        f"{m['median']:.2f}",
                        f"5%-95%: {m['p5']:.1f} to {m['p95']:.1f}"
                    )

            # Distribution chart
            if 'total_return' in mc:
                fig = go.Figure()
                fig.add_vline(x=mc['total_return']['p5'], line_dash="dash", line_color=T['red'], annotation_text="5%")
                fig.add_vline(x=mc['total_return']['median'], line_dash="solid", line_color=T['green'], annotation_text="Median")
                fig.add_vline(x=mc['total_return']['p95'], line_dash="dash", line_color=T['green'], annotation_text="95%")
                fig.update_layout(template=T['plotly'], height=300, title="Total Return Distribution (Monte Carlo)", paper_bgcolor=T['bg'])
                st.plotly_chart(fig, width='stretch', key="bt_mc_dist")

        # Full formatted output
        with st.expander("📄 Full Text Report", expanded=False):
            st.code(format_backtest_results(results))


# Formatting helpers
def fmt_price(x): return f"${x:,.2f}" if pd.notna(x) else "—"
def fmt_ratio(x): return f"{x:.2f}" if pd.notna(x) else "—"
def fmt_slope(x): return f"{x:.3f}" if pd.notna(x) else "—"
def fmt_pct(x): return f"{x:+.2f}%" if pd.notna(x) else "—"


# Main integration function
def render_engine_tabs(T, df):
    """Render all new engine tabs in the Streamlit sidebar/app."""
    # Get watchlist tickers
    watchlist_tickers = []
    if 'ticker' in df.columns:
        # Prioritize BUY/SELL signals, then top by volume
        signal_tickers = df[df['signal'].isin(['🟢 BUY', '🔴 SELL'])]['ticker'].tolist()
        other_tickers = df[~df['ticker'].isin(signal_tickers)]['ticker'].tolist()
        watchlist_tickers = signal_tickers + other_tickers[:50]

    # Define new sections to add to sidebar
    ENGINE_SECTIONS = [
        ("📊 Multi-Timeframe Phase", "multiframe_phase"),
        ("🏭 Sector Relative Strength", "sector_rs"),
        ("🌍 Macro Regime Dashboard", "macro_regime"),
        ("🎯 Adaptive Thresholds", "adaptive_thresholds"),
        ("🧪 Walk-Forward Backtest", "backtest_engine"),
    ]

    return ENGINE_SECTIONS


def render_active_engine_section(T, df, active_section, watchlist_tickers):
    """Render the content for an active engine section."""
    if active_section == 'multiframe_phase':
        render_multiframe_phase_tab(T, df, watchlist_tickers)
    elif active_section == 'sector_rs':
        render_sector_rs_tab(T, df, watchlist_tickers)
    elif active_section == 'macro_regime':
        render_macro_regime_tab(T)
    elif active_section == 'adaptive_thresholds':
        render_adaptive_thresholds_tab(T, df, watchlist_tickers)
    elif active_section in ('backtest', 'backtest_engine'):
        render_backtest_tab(T)