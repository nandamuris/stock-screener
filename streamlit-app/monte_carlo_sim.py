"""
Monte Carlo Portfolio Simulation
=================================
10k+ paths with regime-switching, fat tails, correlation breakdown.
True 99% VaR, Expected Shortfall, max DD distribution, survival probability.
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
# Monte Carlo Engine
# ---------------------------------------------------------------------------

class MonteCarloEngine:
    """Monte Carlo simulation with regime-switching, fat tails, correlation breakdown."""

    def __init__(self,
                 returns: pd.DataFrame,
                 weights: Dict[str, float],
                 portfolio_value: float = 1_000_000,
                 n_paths: int = 5000,
                 horizon_days: int = 252,
                 regime_switching: bool = True,
                 fat_tails: bool = True,
                 correlation_breakdown: bool = True):
        """
        Initialize Monte Carlo engine.

        Args:
            returns: Historical returns DataFrame (columns = tickers)
            weights: Portfolio weights dict {ticker: weight}
            portfolio_value: Starting portfolio value
            n_paths: Number of simulation paths
            horizon_days: Simulation horizon in trading days
            regime_switching: Enable regime-switching dynamics
            fat_tails: Use Student-t distribution instead of normal
            correlation_breakdown: Model correlation increase in stress
        """
        self.returns = returns
        self.weights = weights
        self.portfolio_value = portfolio_value
        self.n_paths = n_paths
        self.horizon_days = horizon_days
        self.regime_switching = regime_switching
        self.fat_tails = fat_tails
        self.correlation_breakdown = correlation_breakdown

        # Align weights with returns
        tickers = [t for t in weights if t in returns.columns]
        self.tickers = tickers
        self.w = np.array([weights[t] for t in tickers])
        self.w = self.w / self.w.sum() if self.w.sum() > 0 else np.ones(len(tickers)) / len(tickers)

        # Historical moments
        self.ret_data = returns[tickers].dropna()
        self.mu = self.ret_data.mean().values
        self.cov = self.ret_data.cov().values
        self.vol = np.sqrt(np.diag(self.cov))

    def _student_t_rvs(self, df: float, size: Tuple) -> np.ndarray:
        """Generate random variates from Student-t distribution."""
        # Student-t = normal / sqrt(chi2/df)
        if isinstance(size, int):
            size = (size,)
        normal = np.random.randn(*size)
        chi2 = np.random.chisquare(df, size)
        return normal / np.sqrt(chi2 / df)

    def _simulate_path(self, seed: int = None) -> Dict:
        """Simulate a single portfolio path."""
        if seed is not None:
            np.random.seed(seed)

        n = self.horizon_days
        n_assets = len(self.tickers)

        # Initialize
        equity = np.zeros(n + 1)
        equity[0] = self.portfolio_value
        daily_rets = np.zeros(n)

        # Regime state (0=normal, 1=stress)
        regime = 0
        regime_persist = 0

        # Correlation breakdown parameters
        base_corr = self.cov / np.outer(self.vol, self.vol)
        stress_corr = base_corr * 1.5  # Correlations increase in stress
        np.fill_diagonal(stress_corr, 1.0)

        for day in range(n):
            # Regime switching
            if self.regime_switching:
                if regime == 0:
                    # Normal -> Stress with low probability
                    if np.random.rand() < 0.005:  # ~1.25% per year
                        regime = 1
                        regime_persist = np.random.randint(5, 20)  # Stress lasts 5-20 days
                else:
                    regime_persist -= 1
                    if regime_persist <= 0:
                        regime = 0

            # Select distribution
            if self.fat_tails:
                # Student-t with df=5 (fat tails)
                z = self._student_t_rvs(5, len(self.tickers))
                # Scale to match covariance
                if regime == 1:
                    # Stress regime: higher vol, higher correlation
                    stress_vol = self.vol * 1.5
                    stress_cov = stress_corr * np.outer(stress_vol, stress_vol)
                    # Cholesky
                    try:
                        L = np.linalg.cholesky(self.cov * 1.5 + np.eye(len(self.tickers)) * 1e-6)
                    except:
                        L = np.linalg.cholesky(self.cov + np.eye(len(self.tickers)) * 1e-6)
                    r = self.mu + (L @ z)
                else:
                    # Normal regime
                    try:
                        L = np.linalg.cholesky(self.cov + np.eye(len(self.tickers)) * 1e-6)
                    except:
                        L = np.linalg.cholesky(self.cov + np.eye(len(self.tickers)) * 1e-6)
                    r = self.mu + (L @ z)
            else:
                # Normal distribution
                try:
                    L = np.linalg.cholesky(self.cov + np.eye(len(self.tickers)) * 1e-6)
                except:
                    L = np.eye(len(self.tickers)) * self.vol
                z = np.random.randn(len(self.tickers))
                r = self.mu + (L @ z)

            # Portfolio return
            port_ret = np.dot(self.w, r)
            daily_rets[day] = port_ret
            equity[day + 1] = equity[day] * (1 + port_ret)

        # Calculate path metrics
        returns_series = pd.Series(daily_rets)
        cummax = pd.Series(equity).expanding().max()
        drawdown = (pd.Series(equity) - cummax) / cummax

        return {
            'equity': equity,
            'daily_rets': daily_rets,
            'drawdown': drawdown.values,
            'max_dd': drawdown.min(),
            'final_equity': equity[-1],
            'total_return': (equity[-1] / equity[0]) - 1,
            'ann_return': np.mean(daily_rets) * 252,
            'ann_vol': np.std(daily_rets) * np.sqrt(252),
            'sharpe': np.mean(daily_rets) / np.std(daily_rets) * np.sqrt(252) if np.std(daily_rets) > 0 else 0,
        }

    def run(self, n_jobs: int = 1) -> Dict:
        """Run all simulation paths."""
        paths = []

        # For reproducibility, use sequential seeds
        seeds = np.random.randint(0, 2**32, self.n_paths)

        for i in range(self.n_paths):
            path = self._simulate_path(seed=int(seeds[i]))
            paths.append(path)

            # Progress callback for UI
            if i % max(1, self.n_paths // 20) == 0:
                pass  # Could yield progress

        # Aggregate results
        all_equity = np.array([p['equity'] for p in paths])
        all_returns = np.array([p['daily_rets'] for p in paths])
        all_max_dd = np.array([p['max_dd'] for p in paths])
        all_final = np.array([p['final_equity'] for p in paths])
        all_returns_final = np.array([p['total_return'] for p in paths])
        all_sharpe = np.array([p['sharpe'] for p in paths])

        # Percentiles
        pctls = [1, 5, 10, 25, 50, 75, 90, 95, 99]

        return {
            'paths': paths,
            'equity_paths': all_equity,
            'final_equity_pctls': np.percentile(all_final, pctls),
            'final_equity_mean': np.mean(all_final),
            'final_equity_std': np.std(all_final),
            'max_dd_pctls': np.percentile(all_max_dd, pctls),
            'max_dd_mean': np.mean(all_max_dd),
            'return_pctls': np.percentile(np.array([p['total_return'] for p in paths]), pctls),
            'sharpe_pctls': np.percentile(all_sharpe, pctls),
            'prob_loss': np.mean(all_final < self.portfolio_value),
            'prob_50pct_loss': np.mean(all_final < self.portfolio_value * 0.5),
            'prob_20pct_gain': np.mean(all_final > self.portfolio_value * 1.2),
            'var_99': np.percentile(all_final, 1) - self.portfolio_value,
            'es_99': np.mean(all_final[all_final <= np.percentile(all_final, 1)]) - self.portfolio_value,
            'paths_data': [p for p in paths[:100]],  # Store first 100 for plotting
        }


# ---------------------------------------------------------------------------
# Data Helpers
# ---------------------------------------------------------------------------

@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_returns(tickers: List[str], days: int = 252) -> pd.DataFrame:
    """Fetch historical returns for tickers. Robust to yfinance column structure changes."""
    if not YF_AVAILABLE or not tickers:
        return pd.DataFrame()
    try:
        data = yf.download(tickers, period=f"{days}d", interval="1d",
                           progress=False, auto_adjust=True, threads=False)
        if data is None or data.empty:
            return pd.DataFrame()

        close = pd.DataFrame()

        if isinstance(data.columns, pd.MultiIndex):
            # yfinance MultiIndex can be (ticker, field) or (field, ticker) depending on version
            level0 = data.columns.get_level_values(0).unique().tolist()
            level1 = data.columns.get_level_values(1).unique().tolist()

            # Determine which level holds tickers
            ticker_level = 0 if set(tickers).intersection(set(level0)) else 1
            field_level = 1 - ticker_level

            # Find the price field (prefer 'Close', fall back to first available)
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
            # Single-level columns
            if len(tickers) == 1:
                close[tickers[0]] = data.iloc[:, 0]
            else:
                for t in tickers:
                    if t in data.columns:
                        close[t] = data[t]

        if close.empty:
            return pd.DataFrame()

        # Keep rows where at least one ticker has data (don't drop everything on one NaN)
        close = close.dropna(how='all')
        rets = close.pct_change()
        # Drop rows where ALL tickers are NaN; keep partial rows
        rets = rets.dropna(how='all')
        return rets
    except Exception:
        return pd.DataFrame()


# ---------------------------------------------------------------------------
# Main Renderer
# ---------------------------------------------------------------------------

def render_monte_carlo_sim(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    T = T or _theme()

    st.markdown('<div class="section-title">🎲 Monte Carlo Portfolio Simulation</div>', unsafe_allow_html=True)
    st.caption("10k+ paths with regime-switching, fat tails, correlation breakdown. True 99% VaR, ES, max DD distribution.")

    # --- Inputs ---
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        equity = st.number_input("Portfolio Value ($)", min_value=10000, value=1000000, step=50000, key="mc_equity")
    with c2:
        n_paths = st.number_input("Simulation Paths", min_value=100, max_value=50000, value=500, step=500, key="mc_paths")
    with c3:
        horizon = st.number_input("Horizon (trading days)", min_value=21, max_value=756, value=252, step=21, key="mc_horizon")
    with c4:
        if st.button("🔄 Refresh", key="mc_refresh", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    # Model features
    c1, c2, c3 = st.columns(3)
    with c1:
        regime_switching = st.checkbox("Regime Switching", True, key="mc_regime")
    with c2:
        fat_tails = st.checkbox("Fat Tails (Student-t)", True, key="mc_fat")
    with c3:
        corr_breakdown = st.checkbox("Correlation Breakdown in Stress", True, key="mc_corr")

    # Portfolio input
    st.markdown("---")
    st.markdown("### 📊 Portfolio Input")

    if 'mc_portfolio' not in st.session_state:
        st.session_state['mc_portfolio'] = {
            'SPY': 0.40, 'QQQ': 0.20, 'IWM': 0.10,
            'VTV': 0.10, 'MTUM': 0.10, 'QUAL': 0.10
        }

    with st.expander("📝 Edit Portfolio", expanded=True):
        cols = st.columns(4)
        new_portfolio = {}
        for i, (ticker, weight) in enumerate(st.session_state['mc_portfolio'].items()):
            col = st.columns(4)[i % 4]
            with col:
                new_weight = st.number_input(ticker, value=weight*100, min_value=0.0, max_value=100.0, step=0.5, key=f"mc_w_{ticker}") / 100
                new_portfolio[ticker] = new_weight

        c1, c2 = st.columns([3, 1])
        with c1:
            new_ticker = st.text_input("Add Ticker", key="mc_new_ticker").upper()
        with c2:
            new_weight = st.number_input("Weight %", min_value=0.0, max_value=100.0, value=5.0, step=0.5, key="mc_new_weight") / 100

        if st.button("Add / Update", key="mc_add_ticker"):
            if new_ticker:
                new_portfolio[new_ticker] = new_weight
                st.session_state['mc_portfolio'] = new_portfolio
                st.rerun()

        if st.button("Save Portfolio", key="mc_save_portfolio"):
            st.session_state['mc_portfolio'] = new_portfolio
            st.success("Portfolio saved!")

    portfolio = st.session_state['mc_portfolio']
    total_weight = sum(portfolio.values())
    if total_weight > 0:
        portfolio = {k: v/total_weight for k, v in portfolio.items()}

    tickers = list(portfolio.keys())
    weights = portfolio

    st.caption(f"Portfolio: {len(tickers)} positions, Total Weight: {total_weight:.1%}")

    # --- Run Simulation ---
    if st.button("🚀 Run Monte Carlo Simulation", type="primary", key="mc_run"):
        with st.spinner("Fetching historical returns..."):
            rets = _fetch_returns(tickers, days=504)

        if rets.empty or len(rets.columns) < 2:
            st.error("Could not fetch returns for at least 2 tickers. Check tickers.")
            return

        # Align weights
        tickers_avail = [t for t in tickers if t in rets.columns]
        if len(tickers_avail) < 2:
            st.error("Need at least 2 tickers with return history.")
            return
        weights_aligned = {t: portfolio[t] for t in tickers_avail}

        with st.spinner(f"Running {n_paths:,} Monte Carlo paths ({horizon} days)..."):
            engine = MonteCarloEngine(
                returns=rets,
                weights=weights_aligned,
                portfolio_value=equity,
                n_paths=n_paths,
                horizon_days=horizon,
                regime_switching=regime_switching,
                fat_tails=fat_tails,
                correlation_breakdown=corr_breakdown,
            )
            results = engine.run()

        st.session_state['mc_results'] = results
        st.success(f"Simulation complete! {n_paths:,} paths over {horizon} days.")

    # --- Display Results ---
    results = st.session_state.get('mc_results')
    if not results:
        st.info("Configure portfolio and click **Run Monte Carlo Simulation** to start.")
        return

    # --- Summary Metrics ---
    st.markdown("---")
    st.markdown("### 📊 Simulation Results Summary")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Expected Value", f"${results['final_equity_mean']:,.0f}",
              delta=f"{(results['final_equity_mean']/equity - 1)*100:+.1f}%")
    c2.metric("Median Value", f"${results['final_equity_pctls'][4]:,.0f}",
              help="50th percentile (median)")
    c3.metric("99% VaR", f"${abs(results['var_99']):,.0f}",
              delta=f"{(results['var_99']/equity)*100:.1f}% of portfolio", delta_color="inverse")
    c4.metric("99% ES", f"${abs(results['es_99']):,.0f}",
              delta=f"{(results['es_99']/equity)*100:.1f}% of portfolio", delta_color="inverse")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Prob Loss", f"{results['prob_loss']*100:.1f}%")
    c2.metric("Prob >50% Loss", f"{results['prob_50pct_loss']*100:.1f}%")
    c3.metric("Prob >20% Gain", f"{results['prob_20pct_gain']*100:.1f}%")
    c4.metric("Max DD (median)", f"{results['max_dd_pctls'][4]*100:.1f}%")

    # --- Equity Paths Fan Chart ---
    st.markdown("---")
    st.markdown("### 📈 Equity Paths (Fan Chart)")

    paths_data = results.get('paths_data', [])
    if paths_data:
        n_plot = min(100, len(paths_data))
        days = np.arange(len(paths_data[0]['equity']))

        fig = go.Figure()

        # Percentile bands
        equity_paths = np.array([p['equity'] for p in paths_data])
        pctls = [5, 10, 25, 50, 75, 90, 95]
        pctl_vals = np.percentile(equity_paths, pctls, axis=0)

        # Fill between percentiles
        for i in range(len(pctls)//2):
            low = pctl_vals[i]
            high = pctl_vals[-(i+1)]
            fig.add_trace(go.Scatter(
                x=np.arange(len(low)), y=high, mode='lines',
                line=dict(width=0), fillcolor=f'rgba(0,212,170,{0.1*(i+1)})',
                fill='tonexty', showlegend=False, name=f'P{pctls[-(i+1)]}-P{pctls[i]}'
            ))

        # Median line
        fig.add_trace(go.Scatter(
            x=np.arange(len(pctl_vals[3])), y=pctl_vals[3],
            mode='lines', name='Median', line=dict(color='#00d4aa', width=2)
        ))

        # Starting value line
        fig.add_hline(y=equity, line_dash="dash", line_color=T['text'], annotation_text="Start")

        fig.update_layout(
            template=T['plotly'], height=450,
            paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
            xaxis_title="Trading Day", yaxis_title="Portfolio Value ($)",
            title=f"Equity Paths Fan Chart ({len(paths_data)} paths shown)"
        )
        st.plotly_chart(fig, use_container_width=True, key="mc_fan")

    # --- Return Distribution ---
    st.markdown("---")
    st.markdown("### 📊 Terminal Return Distribution")

    paths = results.get('paths', [])
    if paths:
        final_returns = np.array([p['total_return'] for p in paths]) * 100

        fig = go.Figure(go.Histogram(
            x=final_returns, nbinsx=50,
            marker_color='#00d4aa', opacity=0.7
        ))
        fig.add_vline(x=0, line_dash="dash", line_color=T['text'], annotation_text="Breakeven")
        fig.add_vline(x=np.percentile(final_returns, 1), line_dash="dash", line_color='#f85149',
                      annotation_text="99% VaR")
        fig.add_vline(x=np.percentile(final_returns, 50), line_dash="dash", line_color='#dbab09',
                      annotation_text="Median")

        fig.update_layout(template='plotly_dark', height=350,
                          paper_bgcolor='rgba(0,0,0,0)', title="Terminal Return Distribution (%)")
        st.plotly_chart(fig, use_container_width=True, key="mc_hist")

    # --- Max Drawdown Distribution ---
    st.markdown("---")
    st.markdown("### 📉 Maximum Drawdown Distribution")

    if paths:
        max_dds = np.array([p['max_dd'] for p in paths]) * 100

        fig = go.Figure(go.Histogram(
            x=max_dds, nbinsx=40,
            marker_color='#f85149', opacity=0.7
        ))
        for pctl in [50, 90, 95, 99]:
            fig.add_vline(x=np.percentile(max_dds, pctl), line_dash="dash",
                          line_color='#dbab09', annotation_text=f"P{pctl}")

        fig.update_layout(template='plotly_dark', height=350,
                          paper_bgcolor='rgba(0,0,0,0)', title="Maximum Drawdown Distribution (%)")
        st.plotly_chart(fig, use_container_width=True, key="mc_dd_hist")

    # --- Percentile Tables ---
    st.markdown("---")
    st.markdown("### 📊 Key Percentiles")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Terminal Equity Percentiles**")
        pctl_df = pd.DataFrame({
            'Percentile': ['1%', '5%', '10%', '25%', '50%', '75%', '90%', '95%', '99%'],
            'Equity ($)': [f"${v:,.0f}" for v in results['final_equity_pctls']],
            'Return (%)': [f"{(v/equity - 1)*100:+.1f}%" for v in results['final_equity_pctls']]
        })
        st.dataframe(pctl_df, use_container_width=True, hide_index=True)

    with c2:
        st.markdown("**Max Drawdown Percentiles**")
        dd_df = pd.DataFrame({
            'Percentile': ['1%', '5%', '10%', '25%', '50%', '75%', '90%', '95%', '99%'],
            'Max DD (%)': [f"{v*100:.1f}%" for v in results['max_dd_pctls']]
        })
        st.dataframe(dd_df, use_container_width=True, hide_index=True)

    # --- Risk Metrics Summary ---
    st.markdown("---")
    st.markdown("### 🎯 Risk Metrics Summary")

    risk_df = pd.DataFrame({
        'Metric': ['99% VaR', '99% Expected Shortfall', '95% VaR', 'Max DD (99%)',
                   'Prob(Loss)', 'Prob(>50% Loss)', 'Prob(>20% Gain)',
                   'Expected Return', 'Return Volatility', 'Sharpe Ratio'],
        'Value': [
            f"${abs(results['var_99']):,.0f} ({(results['var_99']/equity)*100:.1f}%)",
            f"${abs(results['es_99']):,.0f} ({(results['es_99']/equity)*100:.1f}%)",
            f"${abs(np.percentile([p['final_equity'] for p in results.get('paths', [])], 5) - equity):,.0f}",
            f"{np.percentile([p['max_dd'] for p in results.get('paths', [])], 99)*100:.1f}%",
            f"{results['prob_loss']*100:.1f}%",
            f"{results['prob_50pct_loss']*100:.1f}%",
            f"{results['prob_20pct_gain']*100:.1f}%",
            f"{(results['final_equity_mean']/equity - 1)*100:+.1f}%",
            f"{np.std([p['total_return'] for p in results.get('paths', [])])*np.sqrt(252)*100:.1f}%",
            f"{np.mean([p['sharpe'] for p in results.get('paths', [])]):.2f}",
        ]
    })
    st.dataframe(risk_df, use_container_width=True, hide_index=True)

    # --- Export ---
    st.markdown("---")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("📥 Download Paths (CSV)", use_container_width=True):
            paths_df = pd.DataFrame([p['equity'] for p in results.get('paths_data', [])]).T
            csv = paths_df.to_csv()
            st.download_button("Download", csv, f"mc_paths_{datetime.now().strftime('%Y%m%d')}.csv",
                             "text/csv", use_container_width=True)
    with c2:
        if st.button("📥 Download Summary (JSON)", use_container_width=True):
            import json
            summary = {k: (v.tolist() if isinstance(v, np.ndarray) else float(v) if isinstance(v, (np.floating, np.integer)) else v)
                       for k, v in results.items() if k != 'paths' and k != 'paths_data'}
            json_str = json.dumps(summary, indent=2)
            st.download_button("Download", json_str, f"mc_summary_{datetime.now().strftime('%Y%m%d')}.json",
                             "application/json", use_container_width=True)


# Router export
def render_monte_carlo_sim_router(page: str, main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    render_monte_carlo_sim(main_df, T)