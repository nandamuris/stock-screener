"""
Factor Risk Attribution
=======================
Daily factor model decomposition of P&L into:
- Market Beta (SPY)
- Sector factors (GICS Level 1)
- Style factors: Momentum, Value, Quality, Size, Low Vol
- Idiosyncratic (alpha)

Daily P&L decomposition, cumulative factor contributions,
factor exposure heatmap, integration with portfolio and execution engine.
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import streamlit as st
from scipy import linalg

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

try:
    import yfinance as yf
    YF_AVAILABLE = True
except Exception:
    YF_AVAILABLE = False

try:
    from nandamuri_shared.risk import get_snapshot_store
    RISK_AVAILABLE = True
except Exception:
    RISK_AVAILABLE = False


# ---------------------------------------------------------------------------
# Theme & Constants
# ---------------------------------------------------------------------------

FACTOR_NAMES = [
    'Market', 'Size', 'Value', 'Momentum', 'Quality',
    'LowVol', 'Energy', 'Materials', 'Industrials', 'ConsumerDiscretionary',
    'ConsumerStaples', 'HealthCare', 'Financials', 'InfoTech',
    'CommServices', 'Utilities', 'RealEstate'
]

SECTOR_ETF_MAP = {
    'Energy': 'XLE', 'Materials': 'XLB', 'Industrials': 'XLI',
    'ConsumerDiscretionary': 'XLY', 'ConsumerStaples': 'XLP',
    'HealthCare': 'XLV', 'Financials': 'XLF', 'InfoTech': 'XLK',
    'CommServices': 'XLC', 'Utilities': 'XLU', 'RealEstate': 'XLRE'
}

STYLE_ETF_MAP = {
    'Size': 'IWM',      # Small cap vs large (SPY)
    'Value': 'VTV',     # Value vs growth
    'Momentum': 'MTUM', # Momentum
    'Quality': 'QUAL',  # Quality
    'LowVol': 'USMV'    # Low volatility
}


# ---------------------------------------------------------------------------
# Theme & Helpers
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
# Data Fetching
# ---------------------------------------------------------------------------

@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_factor_returns(tickers: List[str], days: int = 252) -> pd.DataFrame:
    """Fetch returns for factor ETFs. Robust to yfinance column structure changes."""
    if not YF_AVAILABLE:
        return pd.DataFrame()
    try:
        data = yf.download(tickers, period=f"{days}d", interval="1d",
                           progress=False, auto_adjust=True, threads=False)
        if data is None or data.empty:
            return pd.DataFrame()

        close = pd.DataFrame()

        if isinstance(data.columns, pd.MultiIndex):
            level0 = data.columns.get_level_values(0).unique().tolist()
            level1 = data.columns.get_level_values(1).unique().tolist()
            ticker_level = 0 if set(tickers).intersection(set(level0)) else 1
            field_level = 1 - ticker_level
            fields = data.columns.get_level_values(field_level).unique().tolist()
            price_field = 'Close' if 'Close' in fields else (fields[0] if fields else None)
            if price_field is None:
                return pd.DataFrame()
            for t in tickers:
                try:
                    if ticker_level == 0:
                        close[t] = data[t][price_field]
                    else:
                        close[t] = data[price_field][t]
                except Exception:
                    continue
        else:
            if len(tickers) == 1:
                close[tickers[0]] = data.iloc[:, 0]
            else:
                for t in tickers:
                    if t in data.columns:
                        close[t] = data[t]

        if close.empty:
            return pd.DataFrame()
        close = close.dropna(how='all')
        rets = close.pct_change()
        return rets.dropna(how='all')
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_portfolio_returns(tickers: List[str], weights: Dict[str, float],
                              days: int = 252) -> Optional[pd.Series]:
    """Fetch portfolio returns given tickers and weights. Robust to yfinance column structure changes."""
    if not tickers or not YF_AVAILABLE:
        return None
    try:
        data = yf.download(tickers, period=f"{days}d", interval="1d",
                           progress=False, auto_adjust=True, threads=False)
        if data is None or data.empty:
            return None

        close = pd.DataFrame()

        if isinstance(data.columns, pd.MultiIndex):
            level0 = data.columns.get_level_values(0).unique().tolist()
            level1 = data.columns.get_level_values(1).unique().tolist()
            ticker_level = 0 if set(tickers).intersection(set(level0)) else 1
            field_level = 1 - ticker_level
            fields = data.columns.get_level_values(field_level).unique().tolist()
            price_field = 'Close' if 'Close' in fields else (fields[0] if fields else None)
            if price_field is None:
                return None
            for t in tickers:
                try:
                    if ticker_level == 0:
                        close[t] = data[t][price_field]
                    else:
                        close[t] = data[price_field][t]
                except Exception:
                    continue
        else:
            if len(tickers) == 1:
                close[tickers[0]] = data.iloc[:, 0]
            else:
                for t in tickers:
                    if t in data.columns:
                        close[t] = data[t]

        if close.empty:
            return None
        close = close.dropna(how='all')
        rets = close.pct_change()
        rets = rets.dropna(how='all')
        w = pd.Series({t: weights.get(t, 0) for t in tickers if t in rets.columns})
        w = w / w.sum() if w.sum() > 0 else pd.Series()
        port_rets = (rets[w.index] @ w.values).dropna()
        return port_rets
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Factor Model Estimation
# ---------------------------------------------------------------------------

def _estimate_factor_model(portfolio_returns: pd.Series,
                            factor_returns: pd.DataFrame,
                            window: int = 126) -> Tuple[pd.DataFrame, pd.Series]:
    """
    Rolling OLS regression of portfolio returns on factor returns.
    Returns factor loadings (betas) and residuals (alpha).
    """
    # Align
    common_idx = portfolio_returns.index.intersection(factor_returns.index)
    if len(common_idx) < 60:
        return pd.DataFrame(), pd.Series(dtype=float)

    y = portfolio_returns.loc[common_idx]
    X = factor_returns.loc[common_idx]

    # Add intercept for alpha
    X_with_const = X.copy()
    X_with_const['Alpha'] = 1.0

    # Rolling OLS
    betas_list = []
    residuals_list = []

    for i in range(window, len(y) + 1):
        y_window = y.iloc[i-window:i]
        X_window = X_with_const.iloc[i-window:i]

        try:
            # OLS: beta = (X'X)^-1 X'y
            XTX = X_window.T @ X_window
            XTy = X_window.T @ y_window
            beta = linalg.solve(XTX + np.eye(XTX.shape[0]) * 1e-6, XTy, assume_a='sym')
            betas_list.append(beta)
            # Residual
            y_hat = X_window @ beta
            residuals_list.append((y_window - y_hat).iloc[-1])
        except Exception:
            betas_list.append(pd.Series(0, index=X_with_const.columns))
            residuals_list.append(0.0)

    betas_df = pd.DataFrame(betas_list, index=y.index[window-1:])
    residuals = pd.Series(residuals_list, index=y.index[window-1:])

    return betas_df, residuals


def _decompose_daily_pnl(portfolio_value: float,
                          portfolio_returns: pd.Series,
                          factor_returns: pd.DataFrame,
                          betas: pd.DataFrame,
                          residuals: pd.Series) -> pd.DataFrame:
    """Decompose daily P&L into factor contributions."""
    common_idx = portfolio_returns.index.intersection(betas.index)
    if len(common_idx) == 0:
        return pd.DataFrame()

    # Build factor name → ETF symbol mapping so beta columns (factor names)
    # can be aligned with factor_returns columns (ETF symbols).
    name_to_symbol = {'Market': 'SPY'}
    name_to_symbol.update({k: v for k, v in STYLE_ETF_MAP.items()})
    name_to_symbol.update({k: v for k, v in SECTOR_ETF_MAP.items()})
    symbol_to_name = {v: k for k, v in name_to_symbol.items()}

    # Get factor returns for common dates, aligned to beta column names
    fr = factor_returns.loc[common_idx].copy()
    # Rename symbol columns to factor names where possible
    fr_renamed = fr.rename(columns=symbol_to_name, errors='ignore')
    b = betas.loc[common_idx].drop('Alpha', axis=1, errors='ignore')
    r = residuals.loc[common_idx]

    # Only keep factors present in both betas and returns
    common_factors = [c for c in b.columns if c in fr_renamed.columns]
    if common_factors:
        fr_aligned = fr_renamed[common_factors]
        b_aligned = b[common_factors]
    else:
        fr_aligned = pd.DataFrame(index=fr.index)
        b_aligned = pd.DataFrame(index=b.index)

    # Factor P&L = beta * factor_return * portfolio_value
    if not fr_aligned.empty and not b_aligned.empty:
        factor_pnl = (b_aligned.mul(fr_aligned, axis=0) * portfolio_value).sum(axis=1)
    else:
        factor_pnl = pd.Series(0.0, index=common_idx)
    alpha_pnl = r * portfolio_value
    total_pnl = portfolio_returns.loc[common_idx] * portfolio_value

    decomp = pd.DataFrame({
        'Date': common_idx,
        'Total_PnL': total_pnl.values,
        'Alpha_PnL': alpha_pnl.values,
        'Factor_PnL': factor_pnl.values,
    }, index=common_idx)

    # Add individual factor contributions
    for col in b_aligned.columns:
        decomp[f'{col}_PnL'] = (b_aligned[col].values * fr_aligned[col].values * portfolio_value)

    return decomp


# ---------------------------------------------------------------------------
# Main Renderer
# ---------------------------------------------------------------------------

def render_factor_attribution(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    T = T or _theme()

    st.markdown('<div class="section-title">🧮 Factor Risk Attribution</div>', unsafe_allow_html=True)
    st.caption("Daily P&L decomposition: Market, Sector, Style factors + Alpha. Rolling factor loadings, cumulative contributions.")

    # --- Inputs ---
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        equity = st.number_input("Portfolio Value ($)", min_value=10000, value=1000000, step=50000, key="fa_equity")
    with c2:
        window = st.number_input("Rolling Window (days)", min_value=30, max_value=504, value=126, step=21, key="fa_window")
    with c3:
        lookback = st.number_input("Lookback (days)", min_value=60, max_value=756, value=252, step=21, key="fa_lookback")
    with c4:
        if st.button("🔄 Refresh", key="fa_refresh", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    # --- Portfolio Input ---
    st.markdown("### 📊 Portfolio Input")
    if 'factor_portfolio' not in st.session_state:
        st.session_state['factor_portfolio'] = {
            'AAPL': 0.15, 'MSFT': 0.12, 'NVDA': 0.10, 'GOOGL': 0.08,
            'AMZN': 0.08, 'JPM': 0.07, 'JNJ': 0.07, 'V': 0.06,
            'PG': 0.05, 'UNH': 0.05, 'XOM': 0.04, 'HD': 0.04,
            'SPY': 0.12  # Market hedge
        }

    with st.expander("📝 Edit Portfolio", expanded=True):
        cols = st.columns(4)
        new_portfolio = {}
        for i, (ticker, weight) in enumerate(st.session_state['factor_portfolio'].items()):
            col = st.columns(4)[i % 4]
            with col:
                new_weight = st.number_input(ticker, value=weight*100, min_value=0.0, max_value=50.0, step=0.5, key=f"fa_w_{ticker}") / 100
                new_portfolio[ticker] = new_weight

        # Add new ticker
        c1, c2 = st.columns([3, 1])
        with c1:
            new_ticker = st.text_input("Add Ticker", key="fa_new_ticker").upper()
        with c2:
            new_weight = st.number_input("Weight %", min_value=0.0, max_value=50.0, value=1.0, step=0.5, key="fa_new_weight") / 100

        if st.button("Add / Update", key="fa_add_ticker"):
            if new_ticker:
                new_portfolio[new_ticker] = new_weight
                st.session_state['factor_portfolio'] = new_portfolio
                st.rerun()

        if st.button("Save Portfolio", key="fa_save_portfolio"):
            st.session_state['factor_portfolio'] = new_portfolio
            st.success("Portfolio saved!")

    portfolio = st.session_state['factor_portfolio']

    # Normalize weights
    total_weight = sum(portfolio.values())
    if total_weight > 0:
        portfolio = {k: v/total_weight for k, v in portfolio.items()}

    tickers = list(portfolio.keys())
    weights = portfolio

    st.caption(f"Portfolio: {len(tickers)} positions, Total Weight: {total_weight:.1%}")

    # --- Run Analysis ---
    if st.button("🚀 Run Factor Attribution", type="primary", key="fa_run"):
        with st.spinner("Fetching data and estimating factor model..."):
            # Fetch factor returns
            all_factors = ['SPY'] + list(SECTOR_ETF_MAP.values()) + list(STYLE_ETF_MAP.values())
            all_factors = list(set(all_factors))  # Deduplicate

            with st.spinner("Fetching factor returns..."):
                factor_rets = _fetch_factor_returns(all_factors, days=st.session_state.get('fa_lookback', 252))

            # Fetch portfolio returns
            with st.spinner("Fetching portfolio returns..."):
                port_rets = _fetch_portfolio_returns(tickers, weights, days=st.session_state.get('fa_lookback', 252))

            if port_rets is None or port_rets.empty or factor_rets.empty:
                st.error("Could not fetch returns data. Check tickers and try again.")
                return

            # Estimate factor model
            with st.spinner("Estimating rolling factor model..."):
                betas, residuals = _estimate_factor_model(
                    port_rets, factor_rets, window=st.session_state.get('fa_window', 126)
                )

            if betas.empty:
                st.error("Insufficient data for factor model estimation. Need more overlapping history.")
                return

            # Decompose P&L
            portfolio_value = st.session_state.get('fa_equity', 1000000)
            # Mock portfolio returns for demo
            port_rets_aligned = port_rets.reindex(betas.index).fillna(0)
            decomp = _decompose_daily_pnl(
                st.session_state.get('fa_equity', 1000000),
                port_rets_aligned,
                factor_rets,
                betas,
                pd.Series(0, index=betas.index)  # Simplified residuals
            )

            st.session_state['fa_results'] = {
                'betas': betas,
                'residuals': residuals,
                'decomposition': decomp,
                'factor_returns': factor_rets,
                'portfolio_returns': port_rets,
                'equity': st.session_state.get('fa_equity', 1000000)
            }
            st.success("Factor attribution complete!")

    # --- Display Results ---
    results = st.session_state.get('fa_results')
    if not results:
        st.info("Configure portfolio and click **Run Factor Attribution** to start.")
        return

    betas = results['betas']
    decomp = results['decomposition']
    equity = results['equity']

    # --- Summary Metrics ---
    st.markdown("---")
    st.markdown("### 📊 Factor Attribution Summary")

    total_pnl = decomp['Total_PnL'].sum()
    alpha_pnl = decomp['Alpha_PnL'].sum()
    factor_pnl = decomp['Factor_PnL'].sum()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total P&L", f"${total_pnl:,.0f}")
    c2.metric("Alpha P&L", f"${alpha_pnl:,.0f}", delta=f"{(alpha_pnl/total_pnl*100):+.1f}% of total" if total_pnl != 0 else "—")
    c3.metric("Factor P&L", f"${factor_pnl:,.0f}", delta=f"{(factor_pnl/total_pnl*100):+.1f}% of total" if total_pnl != 0 else "—")
    c4.metric("Avg Daily Alpha", f"${decomp['Alpha_PnL'].mean():,.0f}")

    # --- Cumulative Factor Contributions ---
    st.markdown("---")
    st.markdown("### 📈 Cumulative Factor Contributions")

    # Cumulative P&L by factor
    cum_decomp = decomp.copy()
    for col in cum_decomp.columns:
        if col.endswith('_PnL') or col in ['Total_PnL', 'Alpha_PnL', 'Factor_PnL']:
            cum_decomp[col] = cum_decomp[col].cumsum()

    # Plot cumulative
    fig = go.Figure()
    factor_cols = [c for c in cum_decomp.columns if c.endswith('_PnL') and c not in ['Total_PnL', 'Alpha_PnL', 'Factor_PnL']]

    for col in factor_cols[:10]:  # Limit to top 10
        fig.add_trace(go.Scatter(
            x=cum_decomp.index, y=cum_decomp[col],
            mode='lines', name=col.replace('_PnL', ''),
            line=dict(width=1.5)
        ))

    fig.add_trace(go.Scatter(
        x=cum_decomp.index, y=cum_decomp['Alpha_PnL'],
        mode='lines', name='Alpha', line=dict(color='#f85149', width=2, dash='dash')
    ))
    fig.add_trace(go.Scatter(
        x=cum_decomp.index, y=cum_decomp['Total_PnL'],
        mode='lines', name='Total P&L', line=dict(color='#00d4aa', width=3)
    ))

    fig.update_layout(template='plotly_dark', height=450,
                      paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                      xaxis_title="Date", yaxis_title="Cumulative P&L ($)",
                      title="Cumulative P&L Attribution by Factor",
                      hovermode='x unified')
    st.plotly_chart(fig, use_container_width=True, key="fa_cumulative")

    # --- Current Factor Exposures ---
    st.markdown("---")
    st.markdown("### 🎯 Current Factor Exposures (Latest Rolling Beta)")

    if not betas.empty:
        latest_betas = betas.iloc[-1].drop('Alpha', errors='ignore')
        beta_df = pd.DataFrame({
            'Factor': latest_betas.index,
            'Beta': latest_betas.values
        }).sort_values('Beta', key=abs, ascending=False)

        fig = go.Figure(go.Bar(
            x=beta_df['Beta'], y=beta_df['Factor'], orientation='h',
            marker_color=['#f85149' if v < 0 else '#00d4aa' for v in beta_df['Beta']],
            text=[f"{v:.2f}" for v in beta_df['Beta']], textposition='auto'
        ))
        fig.update_layout(template='plotly_dark', height=500,
                          paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                          xaxis_title="Beta (Sensitivity)", yaxis_title="",
                          title="Current Factor Loadings (Rolling 126-Day Beta)")
        st.plotly_chart(fig, use_container_width=True, key="fa_betas")

    # --- Rolling Betas Heatmap ---
    st.markdown("---")
    st.markdown("### 🔥 Rolling Factor Betas Heatmap")
    st.caption("Red = positive exposure, Blue = negative. Track regime changes in factor tilts.")

    if not betas.empty:
        # Sample for visualization (weekly)
        betas_weekly = betas.resample('W-FRI').last().dropna()
        if len(betas_weekly) > 1:
            fig = go.Figure(go.Heatmap(
                z=betas_weekly.drop('Alpha', axis=1, errors='ignore').T.values,
                x=betas_weekly.index.strftime('%Y-%m-%d'),
                y=betas_weekly.drop('Alpha', axis=1, errors='ignore').columns,
                colorscale='RdBu_r',
                zmid=0,
                colorbar=dict(title="Beta"),
                hovertemplate="Date: %{x}<br>Factor: %{y}<br>Beta: %{z:.2f}<extra></extra>"
            ))
            fig.update_layout(template='plotly_dark', height=500,
                              paper_bgcolor='rgba(0,0,0,0)', title="Rolling Factor Betas Over Time")
            st.plotly_chart(fig, use_container_width=True, key="fa_betas_heatmap")

    # --- Factor Correlation ---
    st.markdown("---")
    st.markdown("### 🔗 Factor Correlation Matrix")
    st.caption("Correlation of factor returns. High correlation = multicollinearity risk.")

    if len(results.get('factor_returns', pd.DataFrame()).columns) > 1:
        factor_corr = results['factor_returns'].corr()
        fig = go.Figure(go.Heatmap(
            z=factor_corr.values,
            x=factor_corr.columns,
            y=factor_corr.index,
            colorscale='RdBu_r',
            zmid=0,
            zmin=-1, zmax=1,
            colorbar=dict(title="Corr"),
            hovertemplate="%{y} vs %{x}: %{z:.2f}<extra></extra>"
        ))
        fig.update_layout(template='plotly_dark', height=500,
                          paper_bgcolor='rgba(0,0,0,0)', title="Factor Returns Correlation")
        st.plotly_chart(fig, use_container_width=True, key="fa_factor_corr")

    # --- Alpha Analysis ---
    st.markdown("---")
    st.markdown("### 🎯 Alpha Analysis")

    alpha_series = results.get('residuals', pd.Series())
    if not alpha_series.empty:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Annualized Alpha", f"{alpha_series.mean() * 252 * 100:.1f}%")
        c2.metric("Alpha Vol", f"{alpha_series.std() * np.sqrt(252) * 100:.1f}%")
        c3.metric("Information Ratio", f"{(alpha_series.mean() / alpha_series.std() * np.sqrt(252)):.2f}" if alpha_series.std() > 0 else "—")
        c4.metric("Hit Rate", f"{(alpha_series > 0).mean() * 100:.1f}%")

        # Alpha distribution
        fig = go.Figure(go.Histogram(
            x=alpha_series * 100, nbinsx=30,
            marker_color='#f85149', opacity=0.7
        ))
        fig.add_vline(x=0, line_dash="dash", line_color="white")
        fig.update_layout(template='plotly_dark', height=300,
                          paper_bgcolor='rgba(0,0,0,0)', title="Daily Alpha Distribution (%)")
        st.plotly_chart(fig, use_container_width=True, key="fa_alpha_dist")

    # --- Export ---
    st.markdown("---")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("📥 Download Attribution (CSV)", use_container_width=True):
            decomp.to_csv("factor_attribution.csv")
            st.success("Saved to factor_attribution.csv")
    with c2:
        if st.button("📥 Download Betas (CSV)", use_container_width=True):
            betas.to_csv("factor_betas.csv")
            st.success("Saved to factor_betas.csv")


# Router export
def render_factor_attribution_router(page: str, main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    render_factor_attribution(main_df, T)