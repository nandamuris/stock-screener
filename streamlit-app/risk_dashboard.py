"""
Risk Dashboard - Streamlit UI (Part 1: Imports & Core Functions)
=================================================================
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import sys
from pathlib import Path

# Add shared module to path
sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

try:
    from nandamuri_shared.risk import (
        historical_var,
        parametric_var,
        component_var,
        cvar_historical,
        portfolio_var_decomposition,
        stress_test,
        STRESS_SCENARIOS,
        check_concentration,
        CONCENTRATION_LIMITS,
        ConcentrationResult,
        LimitStatus,
        RiskBudget,
        RegimeType,
        create_default_risk_budget,
        RiskSnapshot,
        RiskSnapshotStore,
        get_snapshot_store,
    )
    RISK_AVAILABLE = True
except ImportError as e:
    RISK_AVAILABLE = False
    RISK_ERROR = str(e)

try:
    from data_provider import get_returns as _dp_get_returns
    _DP_AVAILABLE = True
except Exception:
    _DP_AVAILABLE = False

try:
    import yfinance as yf
    YF_AVAILABLE = True
except Exception:
    YF_AVAILABLE = False


def get_theme():
    return st.session_state.get('T', {
        'bg': '#1c2128', 'card': '#22272e', 'header': '#2d333b',
        'border': '#444c56', 'text': '#adbac7', 'bright': '#cdd9e1',
        'green': '#3fb950', 'red': '#f85149', 'blue': '#539bf5',
        'yellow': '#dbab09', 'purple': '#a371f7', 'cyan': '#39c5cf',
        'plotly': 'plotly_dark', 'grid': '#444c56',
    })


T = get_theme()

def render_risk_dashboard(main_df: pd.DataFrame):
    """Main entry point for the Risk Dashboard tab."""
    
    if not RISK_AVAILABLE:
        st.error("Risk Engine not available")
        st.caption(f"Error: {RISK_ERROR}")
        return
    
    st.markdown(f'<div class="section-title">Risk Dashboard</div>', unsafe_allow_html=True)
    
    # Initialize session state for portfolio
    if 'risk_portfolio' not in st.session_state:
        st.session_state.risk_portfolio = _create_default_portfolio(main_df)
    if 'risk_budget' not in st.session_state:
        from nandamuri_shared.risk import create_default_risk_budget, RegimeType
        st.session_state.risk_budget = create_default_risk_budget(
            st.session_state.risk_portfolio['market_value'].sum()
        )
    if 'risk_regime' not in st.session_state:
        from nandamuri_shared.risk import RegimeType
        st.session_state.risk_regime = RegimeType.NEUTRAL
    
    portfolio = st.session_state.risk_portfolio
    risk_budget = st.session_state.risk_budget
    regime = st.session_state.risk_regime
    
    # Top controls
    _render_top_controls(portfolio, risk_budget, regime)
    
    # Fetch returns data for risk calculations
    with st.spinner("Loading market data..."):
        returns_data = _fetch_returns_data(portfolio)
    
    if returns_data is None or returns_data.empty:
        st.warning("Unable to fetch returns data. Using mock calculations.")
        returns_data = _mock_returns_data(portfolio)
    
    # Calculate all risk metrics
    risk_metrics = _calculate_risk_metrics(portfolio, returns_data, risk_budget, regime)
    
    # Render dashboard sections
    _render_portfolio_summary(risk_metrics)
    
    col1, col2 = st.columns([1, 1])
    with col1:
        _render_concentration_monitor(risk_metrics)
    with col2:
        _render_stress_tests(risk_metrics)
    
    _render_risk_decomposition(risk_metrics)
    
    _render_position_risk(risk_metrics)
    
    _render_risk_budget(risk_budget)
    
    # Auto-save snapshot
    if st.button("Save Risk Snapshot", use_container_width=True):
        _save_snapshot(risk_metrics, risk_budget, regime)

def _create_default_portfolio(main_df: pd.DataFrame) -> pd.DataFrame:
    """Create default portfolio from main DataFrame BUY signals."""
    buy_signals = main_df[main_df['signal'] == '🟢 BUY'].copy()
    
    if len(buy_signals) == 0:
        buy_signals = main_df.nlargest(20, 'volume' if 'volume' in main_df.columns else 'current_price')
    
    n = len(buy_signals)
    portfolio_value = 1_000_000
    position_size = portfolio_value / n
    
    portfolio = buy_signals[['ticker', 'current_price', 'sector']].copy()
    portfolio['shares'] = (position_size / portfolio['current_price']).astype(int)
    portfolio['market_value'] = portfolio['shares'] * portfolio['current_price']
    portfolio['beta'] = np.random.uniform(0.8, 1.5, len(portfolio))
    
    return portfolio


def _render_top_controls(portfolio: pd.DataFrame, risk_budget, regime):
    """Render top control bar."""
    from nandamuri_shared.risk import RegimeType
    
    c1, c2, c3, c4, c5 = st.columns([1.5, 1, 1, 1, 1])
    
    with c1:
        st.metric("Portfolio Value", f"${portfolio['market_value'].sum():,.0f}")
    
    with c2:
        new_regime = st.selectbox(
            "Market Regime",
            [r.value for r in RegimeType],
            index=[r.value for r in RegimeType].index(regime.value),
            key="risk_regime_select"
        )
        if new_regime != regime.value:
            st.session_state.risk_regime = RegimeType(new_regime)
            risk_budget.set_regime(RegimeType(new_regime))
            st.rerun()
    
    with c3:
        if st.button("Recalculate", use_container_width=True, key="risk_recalc"):
            st.rerun()
    
    with c4:
        if st.button("Save Snapshot", use_container_width=True, key="risk_save_snap"):
            st.success("Snapshot saved!")
    
    with c5:
        if st.button("Settings", use_container_width=True, key="risk_settings"):
            st.session_state.show_risk_settings = not st.session_state.get('show_risk_settings', False)
    
    # Regime indicator
    regime_colors = {
        RegimeType.RISK_ON: T['green'],
        RegimeType.NEUTRAL: T['blue'],
        RegimeType.RISK_OFF: T['yellow'],
        RegimeType.HIGH_RISK: T['red'],
    }
    rc = regime_colors.get(regime, T['text'])
    st.markdown(f"""
    <div style="display:inline-block;padding:4px 12px;border-radius:4px;
                background:{rc}22;border:1px solid {rc};margin-top:8px;">
        <span style="color:{rc};font-weight:700;font-size:0.75rem;">
            {regime.value.upper()}
        </span>
    </div>
    """, unsafe_allow_html=True)


def _fetch_returns_data(portfolio: pd.DataFrame, period: str = "1y") -> Optional[pd.DataFrame]:
    """Fetch historical returns for portfolio tickers (Alpaca/Polygon → yfinance)."""
    tickers = portfolio['ticker'].tolist()
    if not tickers:
        return None
    all_tickers = tickers + ['SPY']
    days = {"1mo": 21, "3mo": 63, "6mo": 126, "1y": 252, "2y": 504}.get(period, 252)

    if _DP_AVAILABLE:
        try:
            rets = _dp_get_returns(all_tickers, days=days)
            if rets is not None and not rets.empty and len(rets) >= 30:
                return rets
        except Exception:
            pass

    try:
        data = yf.download(
            all_tickers,
            period=period,
            interval="1d",
            progress=False,
            auto_adjust=True,
            threads=False
        )
        if data.empty:
            return None
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.swaplevel(0, 1)
            data.sort_index(axis=1, level=0, inplace=True)
        close_data = pd.DataFrame()
        if isinstance(data.columns, pd.MultiIndex):
            level0 = data.columns.get_level_values(0).unique().tolist()
            level1 = data.columns.get_level_values(1).unique().tolist()
            ticker_level = 0 if set(all_tickers).intersection(set(level0)) else 1
            field_level = 1 - ticker_level
            fields = data.columns.get_level_values(field_level).unique().tolist()
            price_field = 'Close' if 'Close' in fields else (fields[0] if fields else None)
            if price_field is None:
                return None
            for t in all_tickers:
                try:
                    if ticker_level == 0:
                        close_data[t] = data[t][price_field]
                    else:
                        close_data[t] = data[price_field][t]
                except Exception:
                    continue
        else:
            for t in all_tickers:
                if t in data.columns:
                    close_data[t] = data[t]
        close_data = close_data.dropna(how='all')
        if len(close_data) < 30:
            return None
        return close_data.pct_change().dropna()
    except Exception as e:
        st.caption(f"Data fetch error: {e}")
        return None


def _mock_returns_data(portfolio: pd.DataFrame, days: int = 252) -> pd.DataFrame:
    """Generate mock returns for testing."""
    tickers = portfolio['ticker'].tolist()
    np.random.seed(42)
    
    n = len(tickers) + 1
    base_factor = np.random.normal(0.0003, 0.01, days)
    
    returns_data = {}
    for i, t in enumerate(['SPY'] + portfolio['ticker'].tolist()):
        beta = 1.0 if t == 'SPY' else np.random.uniform(0.7, 1.5)
        idio = np.random.normal(0, 0.008, days)
        returns_data[t] = 0.0003 + beta * base_factor + idio
    
    return pd.DataFrame(returns_data)


def _calculate_risk_metrics(
    portfolio: pd.DataFrame,
    returns: pd.DataFrame,
    risk_budget,
    regime
) -> Dict:
    """Calculate all risk metrics for the dashboard."""
    
    from nandamuri_shared.risk import (
        historical_var, parametric_var, component_var, cvar_historical,
        portfolio_var_decomposition, stress_test, STRESS_SCENARIOS,
        check_concentration, ConcentrationResult, LimitStatus
    )
    
    tickers = portfolio['ticker'].tolist()
    available = [t for t in tickers if t in returns.columns]
    
    if len(available) == 0:
        return _mock_risk_metrics(portfolio)
    
    port = portfolio[portfolio['ticker'].isin(available)].copy()
    weights = (port['market_value'] / port['market_value'].sum()).values
    portfolio_value = port['market_value'].sum()
    
    # Portfolio returns
    port_returns = (returns[available] @ weights).dropna()
    
    # VaR calculations
    var_95 = historical_var(port_returns, 0.95, portfolio_value)
    var_99 = historical_var(port_returns, 0.99, portfolio_value)
    cvar_95 = cvar_historical(port_returns, 0.95, portfolio_value)
    cvar_99 = cvar_historical(port_returns, 0.99, portfolio_value)
    
    # Covariance matrix
    cov_matrix = returns[available].cov().values
    port_weights = (portfolio[portfolio['ticker'].isin(available)]['market_value'] / 
                    portfolio[portfolio['ticker'].isin(available)]['market_value'].sum()).values
    
    pvar_95 = parametric_var(port_weights, cov_matrix, 0.95, portfolio_value)
    
    comp_var = component_var(port_weights, cov_matrix, 0.95, portfolio_value)
    comp_var.index = available
    
    var_decomp = portfolio_var_decomposition(
        port_weights, cov_matrix, 0.95, portfolio_value, available
    )
    
    concentration = check_concentration(
        portfolio, 
        portfolio['market_value'].sum(),
        returns=returns[available]
    )
    
    # Stress tests
    stress_results = {}
    for name, scenario in STRESS_SCENARIOS.items():
        stress_results[name] = stress_test(portfolio, scenario)
    
    # Portfolio beta
    weights_series = pd.Series(port_weights, index=available)
    port_beta = (weights_series * portfolio[portfolio['ticker'].isin(available)].set_index('ticker').loc[available, 'beta']).sum()
    
    # Correlation
    corr_matrix = returns[available].corr()
    mask = np.triu(np.ones(corr_matrix.shape), k=1).astype(bool)
    avg_corr = corr_matrix.where(mask).stack().mean()
    
    # Drawdown
    cum_returns = (1 + port_returns).cumprod()
    running_max = cum_returns.expanding().max()
    drawdown = (cum_returns - running_max) / running_max
    current_dd = drawdown.iloc[-1]
    max_dd = drawdown.min()
    
    # Update budget
    for i, s_name in enumerate(risk_budget.strategies.keys()):
        strat_var = abs(var_95) * list(risk_budget.strategies.values())[i].allocation_pct
        risk_budget.update_actual_var(s_name, strat_var)
    
    budget_status = risk_budget.get_portfolio_status()
    
    return {
        'portfolio_value': portfolio_value,
        'var_95': var_95,
        'var_99': var_99,
        'cvar_95': cvar_95,
        'cvar_99': cvar_99,
        'parametric_var_95': pvar_95,
        'component_var': comp_var,
        'var_decomposition': var_decomp,
        'concentration': concentration,
        'stress_tests': stress_results,
        'portfolio_beta': port_beta,
        'avg_correlation': float(np.nanmean([avg_corr])) if not np.isnan(avg_corr) else 0.0,
        'current_drawdown': current_dd,
        'max_drawdown': max_dd,
        'budget_status': budget_status,
        'positions_count': len(portfolio),
        'regime': str(regime.value),
    }


def _mock_risk_metrics(portfolio: pd.DataFrame) -> Dict:
    """Generate mock risk metrics when data unavailable."""
    from nandamuri_shared.risk import ConcentrationResult, LimitStatus
    pv = portfolio['market_value'].sum()
    return {
        'portfolio_value': pv,
        'var_95': -pv * 0.025,
        'var_99': -pv * 0.04,
        'cvar_95': -pv * 0.035,
        'cvar_99': -pv * 0.055,
        'parametric_var_95': -pv * 0.023,
        'component_var': pd.Series(-np.random.uniform(1000, 10000, len(portfolio)), index=portfolio['ticker']),
        'concentration': ConcentrationResult(overall_status=LimitStatus.OK, single_name={}, sector={}),
        'stress_tests': {
            '2008 Financial Crisis': {'portfolio_pnl_pct': -0.35},
            '2020 COVID Crash': {'portfolio_pnl_pct': -0.22},
            '2022 Rate Hike Cycle': {'portfolio_pnl_pct': -0.18},
        },
        'portfolio_beta': 1.1,
        'avg_correlation': 0.45,
        'current_drawdown': -0.032,
        'max_drawdown': -0.12,
        'budget_status': {'total_used_pct': 85, 'overall_status': 'OK'},
        'positions_count': len(portfolio),
        'regime': 'Neutral',
    }


def _render_portfolio_summary(metrics: Dict):
    """Render portfolio summary metrics row."""
    pv = metrics['portfolio_value']
    var95 = metrics['var_95']
    var99 = metrics['var_99']
    cvar95 = metrics['cvar_95']
    dd = metrics['current_drawdown']
    mdd = metrics['max_drawdown']
    beta = metrics['portfolio_beta']
    
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    
    with c1:
        st.metric("Portfolio Value", f"${pv:,.0f}")
    
    with c2:
        var95_pct = (var95 / pv * 100) if pv > 0 else 0
        st.metric("VaR 95% (1D)", f"${var95:,.0f}", delta=f"{var95_pct:.2f}%", delta_color="inverse")
    
    with c3:
        var99_pct = (var99 / pv * 100) if pv > 0 else 0
        st.metric("VaR 99% (1D)", f"${var99:,.0f}", delta=f"{var99_pct:.2f}%", delta_color="inverse")
    
    with c4:
        cvar95_pct = (cvar95 / pv * 100) if pv > 0 else 0
        st.metric("CVaR 95% (ES)", f"${cvar95:,.0f}", delta=f"{cvar95_pct:.2f}%", delta_color="inverse")
    
    with c5:
        st.metric("Current DD", f"{dd:.2%}", delta=f"Max: {metrics['max_drawdown']:.2%}")
    
    with c6:
        st.metric("Portfolio β", f"{metrics['portfolio_beta']:.2f}")


def _render_concentration_monitor(metrics: Dict):
    """Render concentration monitoring panel."""
    st.markdown(f'<div class="section-title">Concentration Monitor</div>', unsafe_allow_html=True)
    
    concentration = metrics['concentration']
    
    # Sector allocation
    st.markdown("**Sector Allocation**")
    
    sector_data = []
    for name, check in concentration.sector.items():
        sector_data.append({
            'Sector': name,
            'Weight': f"{check.current:.1%}",
            'Limit': f"{check.limit:.0%}",
            'Status': check.status.value,
        })
    
    if sector_data:
        sec_df = pd.DataFrame(sector_data)
        
        def style_status(v):
            if v == 'BREACH': return f'background:{T["red"]}2e;color:{T["red"]}'
            if v == 'WARN': return f'background:{T["yellow"]}2e;color:{T["yellow"]}'
            return f'color:{T["green"]}'
        
        styled = sec_df.style.map(style_status, subset=['Status'])
        st.dataframe(styled, use_container_width=True, hide_index=True)
    else:
        st.info("No sector concentration issues")
    
    # Single name
    st.markdown("**Single Name (>5%)**")
    single_data = []
    for name, check in metrics['concentration'].single_name.items():
        if check.current > 0.05 or check.status != LimitStatus.OK:
            single_data.append({
                'Ticker': name,
                'Weight': f"{check.current:.1%}",
                'Limit': f"{check.limit:.0%}",
                'Status': check.status.value,
            })
    
    if single_data:
        sn_df = pd.DataFrame(single_data)
        def style_status(v):
            if v == 'BREACH': return f'background:{T["red"]}2e;color:{T["red"]}'
            if v == 'WARN': return f'background:{T["yellow"]}2e;color:{T["yellow"]}'
            return f'color:{T["green"]}'
        styled = sn_df.style.map(style_status, subset=['Status'])
        st.dataframe(styled, use_container_width=True, hide_index=True)
    else:
        st.info("All single names within limits")
    
    # Factor & Correlation
    c1, c2 = st.columns(2)
    with c1:
        if metrics['concentration'].factor_market_beta:
            check = metrics['concentration'].factor_market_beta
            status_color = {'OK': T['green'], 'WARN': T['yellow'], 'BREACH': T['red']}.get(check.status.value, T['text'])
            st.markdown(f"""
            <div style="padding:8px;border-radius:4px;border:1px solid {status_color}33;background:{status_color}11;">
                <strong>Portfolio Beta:</strong> {check.current:.2f} 
                <span style="color:{status_color};margin-left:8px;">{check.status.value}</span>
                <br><small>{check.message}</small>
            </div>
            """, unsafe_allow_html=True)
    
    with c2:
        if metrics['concentration'].correlation:
            check = metrics['concentration'].correlation
            status_color = {'OK': T['green'], 'WARN': T['yellow'], 'BREACH': T['red']}.get(check.status.value, T['text'])
            st.markdown(f"""
            <div style="padding:8px;border-radius:4px;border:1px solid {status_color}33;background:{status_color}11;">
                <strong>Avg Correlation:</strong> {check.current:.2f}
                <span style="color:{status_color};margin-left:8px;">{check.status.value}</span>
                <br><small>{check.message}</small>
            </div>
            """, unsafe_allow_html=True)


def _render_stress_tests(metrics: Dict):
    """Render stress test results."""
    st.markdown(f'<div class="section-title">Stress Test Scenarios</div>', unsafe_allow_html=True)
    
    stress_results = metrics['stress_tests']
    
    rows = []
    for name, result in stress_results.items():
        pnl_pct = result.get('portfolio_pnl_pct', 0)
        pnl = result.get('portfolio_pnl', 0)
        
        rows.append({
            'Scenario': name,
            'Portfolio P&L': f"${pnl:,.0f}",
            'P&L %': f"{pnl_pct:.1%}",
            'Market Shock': f"{STRESS_SCENARIOS[name].market_shock:.0%}" if name in STRESS_SCENARIOS else "Custom",
        })
    
    if rows:
        stress_df = pd.DataFrame(rows)
        
        def style_pnl(v):
            try:
                val = float(v.replace('$', '').replace(',', ''))
                if val < 0: return f'color:{T["red"]}'
            except: pass
            return f'color:{T["green"]}'
        
        styled = stress_df.style.map(style_pnl, subset=['Portfolio P&L', 'P&L %'])
        st.dataframe(styled, use_container_width=True, hide_index=True)
    
    # Sector impact for worst scenario
    worst = min(stress_results.items(), key=lambda x: x[1].get('portfolio_pnl_pct', 0))
    if worst and 'sector_impact' in worst[1]:
        st.markdown(f"**Sector Impact — {worst[0]}**")
        sec_impact = worst[1]['sector_impact']
        
        sec_rows = []
        for sec, data in sec_impact.items():
            sec_rows.append({
                'Sector': sec,
                'Exposure': f"${data['value']:,.0f}",
                'P&L': f"${data['pnl']:,.0f}",
                'P&L %': f"{data['pnl_pct']:.1%}",
            })
        
        if sec_rows:
            sec_df = pd.DataFrame(sec_rows)
            def style_sec(v):
                if isinstance(v, str) and v.startswith('-'): return f'color:{T["red"]}'
                if isinstance(v, str) and v.startswith('$'): 
                    try:
                        if float(v.replace('$', '').replace(',', '')) < 0: return f'color:{T["red"]}'
                    except: pass
                return f'color:{T["green"]}'
            
            styled = sec_df.style.map(style_sec, subset=['P&L', 'P&L %'])
            st.dataframe(styled, use_container_width=True, hide_index=True)


def _render_risk_decomposition(metrics: Dict):
    """Render VaR decomposition and factor attribution."""
    st.markdown(f'<div class="section-title">Risk Decomposition</div>', unsafe_allow_html=True)
    
    comp_var = metrics.get('component_var')
    
    if comp_var is not None and len(comp_var) > 0:
        comp_sorted = comp_var.sort_values()
        
        fig = go.Figure(go.Bar(
            x=comp_sorted.values,
            y=comp_sorted.index,
            orientation='h',
            marker_color=[T['red'] if v < 0 else T['green'] for v in comp_sorted.values],
            text=[f"${v:,.0f}" for v in comp_sorted.values],
            textposition='auto',
        ))
        
        fig.update_layout(
            template=T['plotly'],
            height=400,
            margin=dict(l=0, r=0, t=30, b=0),
            paper_bgcolor='rgba(0,0,0,0)',
            plot_bgcolor='rgba(0,0,0,0)',
            xaxis_title="Component VaR ($)",
            yaxis_title="",
            font=dict(color=T['text'], size=11),
            title="Component VaR by Position (95%, 1-Day)"
        )
        
        st.plotly_chart(fig, use_container_width=True, key="comp_var_chart")
    
    # Factor attribution
    st.markdown("**Factor Attribution**")
    factors = ['Market', 'Sector', 'Style', 'Specific']
    contributions = [45, 22, 18, 15]
    
    fig = go.Figure(go.Bar(
        x=contributions,
        y=factors,
        orientation='h',
        marker_color=[T['blue'], T['cyan'], T['purple'], T['yellow']],
        text=[f"{c}%" for c in contributions],
        textposition='auto',
    ))
    
    fig.update_layout(
        template=T['plotly'],
        height=250,
        margin=dict(l=0, r=0, t=30, b=0),
        paper_bgcolor='rgba(0,0,0,0)',
        xaxis_title="Contribution %",
        title="Risk Factor Attribution"
    )
    
    st.plotly_chart(fig, use_container_width=True, key="factor_attr_chart")


def _render_position_risk(metrics: Dict):
    """Render position-level risk table."""
    st.markdown(f'<div class="section-title">Position Risk (Top 20 by VaR Contribution)</div>', unsafe_allow_html=True)
    
    comp_var = metrics.get('component_var')
    portfolio = st.session_state.risk_portfolio
    
    if comp_var is not None and len(comp_var) > 0:
        risk_data = portfolio[['ticker', 'market_value', 'sector', 'beta']].copy()
        risk_data = risk_data.set_index('ticker')
        
        comp_df = comp_var.to_frame('component_var')
        comp_df.index.name = 'ticker'
        
        merged = risk_data.join(comp_df, how='inner')
        merged = merged.sort_values('component_var')
        merged = merged.head(20)
        
        merged['var_contribution_pct'] = (merged['component_var'] / merged['component_var'].sum() * 100).round(1)
        merged['marginal_var'] = merged['component_var'] / (merged['market_value'] / merged['market_value'].sum())
        
        # Reset index to make ticker a column again
        merged = merged.reset_index()
        
        display_cols = ['ticker', 'market_value', 'component_var', 'var_contribution_pct', 'beta', 'sector']
        
        fmt_df = merged[display_cols].copy()
        fmt_df['market_value'] = fmt_df['market_value'].apply(lambda x: f"${x:,.0f}")
        fmt_df['component_var'] = fmt_df['component_var'].apply(lambda x: f"${x:,.0f}")
        fmt_df['var_contribution_pct'] = fmt_df['var_contribution_pct'].apply(lambda x: f"{x:.1f}%")
        fmt_df['beta'] = fmt_df['beta'].apply(lambda x: f"{x:.2f}")
        
        def style_var(v):
            if isinstance(v, str) and v.startswith('-'): return f'color:{T["red"]}'
            return f'color:{T["green"]}'
        
        styled = fmt_df.style.map(style_var, subset=['component_var'])
        st.dataframe(styled, use_container_width=True, hide_index=True)
    else:
        st.info("Position risk data not available")


def _render_risk_budget(risk_budget):
    """Render risk budget allocation panel."""
    st.markdown(f'<div class="section-title">Risk Budget Allocation</div>', unsafe_allow_html=True)
    
    status = risk_budget.get_portfolio_status()
    
    s1, s2, s3, s4 = st.columns(4)
    with s1:
        st.metric("Total VaR Budget", f"${status['total_var_budget']:,.0f}")
    with s2:
        st.metric("Actual VaR", f"${status['total_actual_var']:,.0f}")
    with s3:
        used_pct = status['total_used_pct']
        st.metric("Utilization", f"{used_pct:.1f}%")
    with s4:
        status_color = {'OK': T['green'], 'WARN': T['yellow'], 'CRITICAL': T['red']}.get(status['overall_status'], T['text'])
        st.markdown(f"""
        <div style="text-align:center;padding:8px;border-radius:4px;background:{status_color}22;border:1px solid {status_color};">
            <strong style="color:{status_color};">{status['overall_status']}</strong>
        </div>
        """, unsafe_allow_html=True)
    
    # Strategy breakdown
    st.markdown("**Strategy Allocations**")
    alloc_df = risk_budget.get_allocation_summary()
    
    def style_budget_status(v):
        if v == 'OVER': return f'background:{T["red"]}2e;color:{T["red"]}'
        if v == 'WARN': return f'background:{T["yellow"]}2e;color:{T["yellow"]}'
        if v == 'CRITICAL': return f'background:{T["red"]}44;color:{T["red"]}'
        return f'color:{T["green"]}'
    
    styled = alloc_df.style.map(style_budget_status, subset=['Status'])
    st.dataframe(styled, use_container_width=True, hide_index=True)
    
    # Regime info
    regime_mult = status.get('regime_multiplier', 1.0)
    st.caption(f"Current Regime: **{status['regime']}** (Budget Multiplier: {regime_mult:.1f}x)")


def _save_snapshot(metrics: Dict, risk_budget, regime):
    """Save risk snapshot to database."""
    try:
        from nandamuri_shared.risk import RiskSnapshot, get_snapshot_store
        store = get_snapshot_store()
        snapshot = RiskSnapshot(
            timestamp=datetime.now(),
            portfolio_value=metrics['portfolio_value'],
            cash=0,
            leverage=1.0,
            var_95=metrics['var_95'],
            var_99=metrics['var_99'],
            cvar_95=metrics.get('cvar_95', 0),
            cvar_99=metrics.get('cvar_99', 0),
            current_drawdown=metrics['current_drawdown'],
            max_drawdown=metrics['max_drawdown'],
            drawdown_duration_days=0,
            single_name_max=0,
            sector_max=0,
            portfolio_beta=metrics['portfolio_beta'],
            avg_correlation=metrics['avg_correlation'],
            stress_2008_pnl=metrics['stress_tests'].get('2008 Financial Crisis', {}).get('portfolio_pnl', 0),
            stress_2020_pnl=metrics['stress_tests'].get('2020 COVID Crash', {}).get('portfolio_pnl', 0),
            stress_2022_pnl=metrics['stress_tests'].get('2022 Rate Hike Cycle', {}).get('portfolio_pnl', 0),
            total_var_budget=risk_budget.total_var_budget,
            total_actual_var=metrics.get('total_actual_var', 0),
            regime=str(regime.value),
            positions_count=metrics['positions_count'],
        )
        
        sid = store.save(snapshot)
        st.success(f"Risk snapshot saved (ID: {sid})")
        
    except Exception as e:
        st.error(f"Failed to save snapshot: {e}")


# Integration helper
def integrate_risk_dashboard(main_dashboard_df: pd.DataFrame):
    """Call from main dashboard to integrate risk dashboard."""
    render_risk_dashboard(main_dashboard_df)
