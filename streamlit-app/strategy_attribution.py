"""
Strategy Attribution Tab — Per-Strategy Performance Analysis
=============================================================
Groups paper trades by strategy (phase, entry_reason, exit_type) and computes:
win rate, avg R, expectancy, Sharpe, max DD, trade count, MAE/MFE.
Shows equity curve per strategy, rolling metrics, and actionable recommendations.
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

try:
    from nandamuri_shared.trading.paper_trading import PaperTradingTracker, paper_tracker
    PAPER_TRADING_AVAILABLE = True
except Exception as e:
    PAPER_TRADING_AVAILABLE = False
    PAPER_TRADING_ERROR = str(e)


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


def _load_trades_df() -> pd.DataFrame:
    """Load all trades (open + closed) as DataFrame."""
    if not PAPER_TRADING_AVAILABLE:
        return pd.DataFrame()

    tracker = paper_tracker
    all_trades = tracker.trades
    if not all_trades:
        return pd.DataFrame()

    rows = []
    for t in all_trades:
        d = t.to_dict()
        rows.append(d)
    return pd.DataFrame(rows)


def _compute_metrics(df: pd.DataFrame) -> Dict:
    """Compute performance metrics for a trade subset."""
    closed = df[df['status'] == 'closed'].copy()
    if closed.empty:
        return {
            'trades': 0, 'wins': 0, 'losses': 0, 'win_rate': 0,
            'avg_r': 0, 'expectancy': 0, 'profit_factor': 0,
            'total_pnl': 0, 'total_r': 0, 'sharpe': 0,
            'max_dd': 0, 'avg_mae': 0, 'avg_mfe': 0,
            'avg_hold_days': 0, 'best_r': 0, 'worst_r': 0,
        }

    closed['pnl'] = pd.to_numeric(closed['pnl_dollar'], errors='coerce')
    closed['r'] = pd.to_numeric(closed['r_multiple'], errors='coerce')

    wins = closed[closed['pnl'] > 0]
    losses = closed[closed['pnl'] < 0]

    win_rate = len(wins) / len(closed) * 100
    avg_win = wins['pnl'].mean() if not wins.empty else 0
    avg_loss = losses['pnl'].mean() if not losses.empty else 0
    avg_r = closed['r'].mean()
    total_r = closed['r'].sum()

    # Expectancy = win_rate * avg_win + (1-win_rate) * avg_loss
    expectancy = (win_rate/100 * avg_win) + ((1 - win_rate/100) * avg_loss)

    gross_profit = wins['pnl'].sum() if not wins.empty else 0
    gross_loss = abs(losses['pnl'].sum()) if not losses.empty else 0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else np.inf

    # Sharpe on R-multiples
    sharpe = closed['r'].mean() / closed['r'].std() * np.sqrt(252/closed['r'].count()) if closed['r'].std() > 0 else 0

    # Max drawdown on cumulative R
    cum_r = closed['r'].cumsum()
    running_max = cum_r.expanding().max()
    dd = (cum_r - running_max)
    max_dd = dd.min()

    # MAE/MFE
    mae_vals = pd.to_numeric(closed['max_adverse_excursion'], errors='coerce').dropna()
    mfe_vals = pd.to_numeric(closed['max_favorable_excursion'], errors='coerce').dropna()
    avg_mae = mae_vals.mean() if not mae_vals.empty else 0
    avg_mfe = mfe_vals.mean() if not mfe_vals.empty else 0

    # Avg hold days
    hold_days = []
    for _, row in closed.iterrows():
        try:
            d1 = datetime.strptime(str(row['entry_date']), '%Y-%m-%d')
            d2 = datetime.strptime(str(row['exit_date']), '%Y-%m-%d')
            hold_days.append((d2 - d1).days)
        except Exception:
            pass
    avg_hold = np.mean(hold_days) if hold_days else 0

    return {
        'trades': len(closed),
        'wins': len(wins),
        'losses': len(losses),
        'win_rate': round(win_rate, 1),
        'avg_r': round(avg_r, 2),
        'expectancy': round(expectancy, 2),
        'profit_factor': round(profit_factor, 2) if profit_factor != np.inf else 99.9,
        'total_pnl': round(closed['pnl'].sum(), 2),
        'total_r': round(total_r, 2),
        'sharpe': round(sharpe, 2),
        'max_dd': round(max_dd, 2),
        'avg_mae': round(avg_mae, 1),
        'avg_mfe': round(avg_mfe, 1),
        'avg_hold_days': round(avg_hold, 1),
        'best_r': round(closed['r'].max(), 2),
        'worst_r': round(closed['r'].min(), 2),
    }


def _get_strategy_key(row: pd.Series, group_by: str) -> str:
    """Extract strategy grouping key from a trade row."""
    if group_by == 'Phase':
        return f"Phase {row.get('phase', '?')}"
    elif group_by == 'Entry Reason':
        return str(row.get('entry_reason', 'Unknown'))
    elif group_by == 'Exit Type':
        return str(row.get('exit_type', 'Unknown'))
    elif group_by == 'Phase + Reason':
        return f"P{row.get('phase', '?')}: {row.get('entry_reason', 'Unknown')}"
    elif group_by == 'Ticker':
        return str(row.get('ticker', 'Unknown'))
    elif group_by == 'Setup Type':
        return str(row.get('setup', 'Unknown'))
    return 'All'


def _recommendation(metrics: Dict, min_trades: int = 5) -> Dict:
    """Generate actionable recommendation based on metrics."""
    if metrics['trades'] < min_trades:
        return {'action': '⏳ SAMPLE', 'text': f'Need {min_trades}+ trades (have {metrics["trades"]})', 'color': 'blue'}

    if metrics['expectancy'] > 0 and metrics['profit_factor'] > 1.5 and metrics['win_rate'] > 50:
        return {'action': '🚀 SCALE UP', 'text': 'Strong edge — increase allocation', 'color': 'green'}
    elif metrics['expectancy'] > 0 and metrics['profit_factor'] > 1.0:
        return {'action': '✅ KEEP', 'text': 'Positive expectancy — maintain size', 'color': 'green'}
    elif metrics['expectancy'] > 0:
        return {'action': '🔧 OPTIMIZE', 'text': 'Edge exists but noisy — tighten entry/exit', 'color': 'yellow'}
    elif metrics['profit_factor'] > 1.0:
        return {'action': '🔧 OPTIMIZE', 'text': 'Profitable but low expectancy — improve win rate or R:R', 'color': 'yellow'}
    else:
        return {'action': '🛑 KILL', 'text': 'Negative expectancy — stop trading this setup', 'color': 'red'}


def render_strategy_attribution_tab(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    T = T or _theme()
    st.markdown('<div class="section-title">📊 Strategy Attribution</div>', unsafe_allow_html=True)
    st.caption("Performance broken down by strategy (Phase, Entry Reason, Exit Type). "
               "Data from PaperTradingTracker (paper_trades.json).")

    if not PAPER_TRADING_AVAILABLE:
        st.error(f"Paper trading module unavailable: {PAPER_TRADING_ERROR}")
        return

    df = _load_trades_df()
    if df.empty:
        st.info("No paper trades recorded yet. Create trades from the Paper Trading page or Trade Plan page.")
        return

    # --- Controls ---
    c1, c2, c3 = st.columns(3)
    with c1:
        group_by = st.selectbox("Group By", [
            "Phase + Reason", "Phase", "Entry Reason", "Exit Type", "Ticker", "Setup Type"
        ], index=0, key="sa_group_by")
    with c2:
        status_filter = st.selectbox("Status", ["Closed Only", "All Trades"], index=0, key="sa_status")
    with c3:
        min_trades = st.number_input("Min trades for recommendation", min_value=1, value=5, step=1, key="sa_min")

    if status_filter == "Closed Only":
        work_df = df[df['status'] == 'closed'].copy()
    else:
        work_df = df.copy()

    if work_df.empty:
        st.warning("No trades match the selected filters.")
        return

    # --- Group and compute ---
    work_df['strategy'] = work_df.apply(lambda r: _get_strategy_key(r, group_by), axis=1)

    strategy_metrics = []
    for strat, group in work_df.groupby('strategy'):
        m = _compute_metrics(group)
        m['strategy'] = strat

        # Add avg_win and avg_loss from the closed trades in this group
        closed = group[group['status'] == 'closed'].copy()
        if not closed.empty:
            closed['pnl'] = pd.to_numeric(closed['pnl_dollar'], errors='coerce')
            wins = closed[closed['pnl'] > 0]
            losses = closed[closed['pnl'] < 0]
            m['avg_win'] = wins['pnl'].mean() if not wins.empty else 0
            m['avg_loss'] = losses['pnl'].mean() if not losses.empty else 0
        else:
            m['avg_win'] = 0
            m['avg_loss'] = 0

        rec = _recommendation(m, min_trades)
        m['action'] = rec['action']
        m['rec_text'] = rec['text']
        m['rec_color'] = rec['color']
        strategy_metrics.append(m)

    metrics_df = pd.DataFrame(strategy_metrics).sort_values('expectancy', ascending=False)

    # --- Summary metrics ---
    total_closed = len(work_df[work_df['status'] == 'closed'])
    total_open = len(work_df[work_df['status'] == 'open'])

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Total Trades", f"{len(work_df)}", delta=f"{total_open} open")
    m2.metric("Closed Trades", f"{total_closed}")
    overall = _compute_metrics(work_df[work_df['status'] == 'closed']) if total_closed else {}
    m3.metric("Overall Win Rate", f"{overall.get('win_rate', 0):.1f}%")
    m4.metric("Overall Expectancy", f"${overall.get('expectancy', 0):.2f}")
    m5.metric("Overall Profit Factor", f"{overall.get('profit_factor', 0):.2f}")

    # --- Strategy table ---
    st.markdown("### 📋 Strategy Performance")

    display_cols = ['strategy', 'trades', 'win_rate', 'avg_r', 'expectancy',
                    'profit_factor', 'sharpe', 'max_dd', 'avg_mae', 'avg_mfe',
                    'avg_hold_days', 'action', 'rec_text', 'avg_win', 'avg_loss']

    def _style_action(v):
        if 'SCALE' in str(v): return f'background:{T["green"]}2e;color:{T["green"]};font-weight:700'
        if 'KEEP' in str(v): return f'color:{T["green"]};font-weight:700'
        if 'OPTIMIZE' in str(v): return f'background:{T["yellow"]}2e;color:{T["yellow"]};font-weight:700'
        if 'KILL' in str(v): return f'background:{T["red"]}2e;color:{T["red"]};font-weight:700'
        if 'SAMPLE' in str(v): return f'color:{T["blue"]}'
        return ''

    def _style_wr(v):
        try:
            if float(v) >= 60: return f'color:{T["green"]}'
            if float(v) >= 50: return f'color:{T["yellow"]}'
            return f'color:{T["red"]}'
        except: return ''

    def _style_exp(v):
        try:
            if float(v) > 0: return f'color:{T["green"]}'
            return f'color:{T["red"]}'
        except: return ''

    styled = metrics_df[display_cols].style.map(_style_action, subset=['action']) \
        .map(_style_wr, subset=['win_rate']) \
        .map(_style_exp, subset=['expectancy'])

    st.dataframe(styled, use_container_width=True, hide_index=True,
                 column_config={
                     'strategy': 'Strategy',
                     'trades': '# Trades',
                     'win_rate': 'Win %',
                     'avg_r': 'Avg R',
                     'expectancy': 'Expectancy ($)',
                     'profit_factor': 'Profit Factor',
                     'sharpe': 'Sharpe',
                     'max_dd': 'Max DD (R)',
                     'avg_mae': 'Avg MAE %',
                     'avg_mfe': 'Avg MFE %',
                     'avg_hold_days': 'Avg Hold (d)',
                     'avg_win': 'Avg Win ($)',
                     'avg_loss': 'Avg Loss ($)',
                     'action': 'Action',
                     'rec_text': 'Recommendation',
                 })

    # --- Setup Type Summary Chart ---
    st.markdown("### 📊 Setup Type Performance")

    # Show bar chart of win rate and profit factor by setup type if we have setup type data
    if 'Setup Type' in group_by or group_by == 'Setup Type':
        closed_df = work_df[work_df['status'] == 'closed'].copy()
        if not closed_df.empty:
            # Compute metrics per setup type
            setup_stats = []
            for setup, group in closed_df.groupby(
                lambda r: str(r.get('setup', 'Unknown'))
            ):
                pnl = pd.to_numeric(group['pnl_dollar'], errors='coerce')
                r_vals = pd.to_numeric(group['r_multiple'], errors='coerce')
                wins = group[pnl > 0]
                losses = group[pnl < 0]
                win_rate = len(wins) / len(group) * 100 if len(group) > 0 else 0
                gross_profit = wins['pnl'].sum() if not wins.empty else 0
                gross_loss = abs(losses['pnl'].sum()) if not losses.empty else 0
                profit_factor = gross_profit / gross_loss if gross_loss > 0 else np.inf
                avg_r = r_vals.mean() if not r_vals.empty else 0
                setup_stats.append({
                    'setup': setup,
                    'trades': len(group),
                    'win_rate': round(win_rate, 1),
                    'avg_r': round(avg_r, 2),
                    'profit_factor': round(profit_factor, 2) if profit_factor != np.inf else 99.9,
                })

            if setup_stats:
                st_df = pd.DataFrame(setup_stats).sort_values('profit_factor', ascending=False)

                # Bar chart: Win Rate by Setup Type
                fig = go.Figure()
                fig.add_trace(go.Bar(
                    x=st_df['setup'], y=st_df['win_rate'],
                    name='Win Rate %', marker_color='#3FB950'
                ))
                fig.add_trace(go.Bar(
                    x=st_df['setup'], y=st_df['profit_factor'],
                    name='Profit Factor', marker_color='#539BF5'
                ))
                fig.update_layout(
                    template="plotly_dark", height=350,
                    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                    font=dict(color="#adbac7", size=11),
                    xaxis_title="Setup Type", yaxis_title="Rate",
                    barmode='group', legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0)
                )
                st.plotly_chart(fig, use_container_width=True, key="sa_setup_chart")

                # Download CSV button
                csv = st_df.to_csv(index=False).encode('utf-8')
                st.download_button(
                    label="⬇️ Download Setup Stats as CSV",
                    data=csv,
                    file_name="setup_attribution_stats.csv",
                    mime="text/csv",
                    key="sa_download_csv",
                )

    # --- Equity curves per strategy ---
    st.markdown("### 📈 Equity Curves (Cumulative R)")
    closed_df = work_df[work_df['status'] == 'closed'].copy()
    if not closed_df.empty:
        closed_df['r'] = pd.to_numeric(closed_df['r_multiple'], errors='coerce')
        closed_df = closed_df.dropna(subset=['r'])
        closed_df['entry_date'] = pd.to_datetime(closed_df['entry_date'], errors='coerce')
        closed_df = closed_df.dropna(subset=['entry_date']).sort_values('entry_date')

        fig = go.Figure()
        for strat in closed_df['strategy'].unique():
            subset = closed_df[closed_df['strategy'] == strat].copy()
            subset['cum_r'] = subset['r'].cumsum()
            fig.add_trace(go.Scatter(
                x=subset['entry_date'], y=subset['cum_r'],
                mode='lines+markers', name=strat,
                line=dict(width=2), marker=dict(size=4)
            ))
        fig.update_layout(template=T["plotly"], height=400,
                          paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          font=dict(color=T["text"], size=11),
                          xaxis_title="Date", yaxis_title="Cumulative R",
                          title="Cumulative R by Strategy",
                          hovermode='x unified')
        st.plotly_chart(fig, use_container_width=True, key="sa_equity")

    # --- Rolling metrics ---
    st.markdown("### 📊 Rolling Metrics (20-trade window)")
    if len(closed_df) >= 10:
        closed_df = closed_df.sort_values('entry_date')
        closed_df['rolling_wr'] = (closed_df['r'] > 0).rolling(20, min_periods=5).mean() * 100
        closed_df['rolling_avg_r'] = closed_df['r'].rolling(20, min_periods=5).mean()
        closed_df['rolling_sharpe'] = (closed_df['r'].rolling(20, min_periods=5).mean() /
                                        closed_df['r'].rolling(20, min_periods=5).std() * np.sqrt(252/20))

        fig2 = go.Figure()
        fig2.add_trace(go.Scatter(x=closed_df['entry_date'], y=closed_df['rolling_wr'],
                                   mode='lines', name='Win Rate %', line=dict(color=T['blue'])))
        fig2.add_trace(go.Scatter(x=closed_df['entry_date'], y=closed_df['rolling_avg_r'],
                                   mode='lines', name='Avg R', line=dict(color=T['green']),
                                   yaxis='y2'))
        fig2.add_trace(go.Scatter(x=closed_df['entry_date'], y=closed_df['rolling_sharpe'],
                                   mode='lines', name='Sharpe', line=dict(color=T['purple']),
                                   yaxis='y3'))
        fig2.update_layout(template=T["plotly"], height=350,
                           paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                           font=dict(color=T["text"], size=11),
                           xaxis_title="Date",
                           yaxis=dict(title="Win Rate %", side="left"),
                           yaxis2=dict(title="Avg R", side="right", overlaying="y", showgrid=False),
                           yaxis3=dict(title="Sharpe", side="right", overlaying="y", showgrid=False, anchor="free", position=1.0),
                           title="Rolling 20-Trade Metrics",
                           hovermode='x unified')
        st.plotly_chart(fig2, use_container_width=True, key="sa_rolling")

    # --- MAE/MFE scatter ---
    st.markdown("### 🎯 MAE vs MFE (Closed Trades)")
    if not closed_df.empty:
        closed_df['mae'] = pd.to_numeric(closed_df['max_adverse_excursion'], errors='coerce')
        closed_df['mfe'] = pd.to_numeric(closed_df['max_favorable_excursion'], errors='coerce')
        scatter_df = closed_df.dropna(subset=['mae', 'mfe', 'r'])
        if not scatter_df.empty:
            fig3 = go.Figure(go.Scatter(
                x=scatter_df['mae'], y=scatter_df['mfe'],
                mode='markers',
                marker=dict(
                    size=10,
                    color=scatter_df['r'],
                    colorscale='RdYlGn',
                    cmin=-3, cmax=3,
                    colorbar=dict(title="R Multiple"),
                    showscale=True
                ),
                text=[f"{row['ticker']}<br>R: {row['r']:.2f}<br>MAE: {row['mae']:.1f}%<br>MFE: {row['mfe']:.1f}%"
                      for _, row in scatter_df.iterrows()],
                hovertemplate="%{text}<extra></extra>"
            ))
            fig3.add_shape(type="line", x0=0, y0=0, x1=scatter_df['mae'].max()*1.1,
                           y1=scatter_df['mae'].max()*1.1, line=dict(dash="dash", color=T["text"]))
            fig3.update_layout(template=T["plotly"], height=400,
                               paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                               font=dict(color=T["text"], size=11),
                               xaxis_title="MAE % (Adverse Excursion)",
                               yaxis_title="MFE % (Favorable Excursion)",
                               title="MAE vs MFE — Color = R Multiple")
            st.plotly_chart(fig3, use_container_width=True, key="sa_mae_mfe")

    # --- Exit type breakdown ---
    st.markdown("### 🔚 Exit Type Breakdown")
    if not closed_df.empty:
        exit_stats = closed_df.groupby('exit_type').agg(
            count=('r', 'size'),
            win_rate=('r', lambda x: (x > 0).mean() * 100),
            avg_r=('r', 'mean'),
            total_r=('r', 'sum'),
        ).round(2).reset_index()
        exit_stats.columns = ['Exit Type', 'Count', 'Win %', 'Avg R', 'Total R']
        st.dataframe(exit_stats, use_container_width=True, hide_index=True)

    # --- Conditional expectancy (Phase 2) ---
    st.markdown("### 🔬 Conditional Expectancy — which conditions work?")
    st.caption("Expectancy bucketed by entry conditions. Only trade the buckets that pay.")

    if not closed_df.empty and 'r' in closed_df.columns:
        cond_df = closed_df.copy()
        cond_df['r'] = pd.to_numeric(cond_df['r'], errors='coerce')
        cond_df = cond_df.dropna(subset=['r'])

        def _bucket_stats(series: pd.Series, name: str) -> pd.DataFrame:
            g = cond_df.groupby(series, dropna=False).agg(
                trades=('r', 'size'),
                win_pct=('r', lambda x: (x > 0).mean() * 100),
                avg_r=('r', 'mean'),
                expectancy_r=('r', 'mean'),
                total_r=('r', 'sum'),
            ).round(2).reset_index().rename(columns={series.name: name})
            return g

        cond_tabs = st.tabs(["Signal Score", "Hold Duration", "MAE Bucket", "Calendar Quarter"])
        with cond_tabs[0]:
            if 'signal_score' in cond_df.columns:
                sc = pd.to_numeric(cond_df['signal_score'], errors='coerce')
                # Normalise 0-1 vs 0-100
                sc = np.where(sc <= 1, sc * 100, sc)
                buckets = pd.cut(sc, bins=[-1, 40, 55, 70, 85, 101],
                                 labels=['<40', '40-55', '55-70', '70-85', '85+'])
                st.dataframe(_bucket_stats(pd.Series(buckets, index=cond_df.index, name='Signal Score'),
                                           'Signal Score'), use_container_width=True, hide_index=True)
            else:
                st.caption("No signal_score recorded on trades.")
        with cond_tabs[1]:
            try:
                hold = (pd.to_datetime(cond_df['exit_date'], errors='coerce') -
                        pd.to_datetime(cond_df['entry_date'], errors='coerce')).dt.days
                hb = pd.cut(hold, bins=[-1, 2, 5, 10, 20, 10_000],
                            labels=['≤2d', '3-5d', '6-10d', '11-20d', '20d+'])
                st.dataframe(_bucket_stats(pd.Series(hb, index=cond_df.index, name='Hold'),
                                           'Hold Duration'), use_container_width=True, hide_index=True)
            except Exception:
                st.caption("Entry/exit dates unavailable for hold buckets.")
        with cond_tabs[2]:
            if 'max_adverse_excursion' in cond_df.columns:
                mae = pd.to_numeric(cond_df['max_adverse_excursion'], errors='coerce')
                mb = pd.cut(mae, bins=[-1, 2, 4, 6, 10, 1_000],
                            labels=['<2%', '2-4%', '4-6%', '6-10%', '10%+'])
                st.dataframe(_bucket_stats(pd.Series(mb, index=cond_df.index, name='MAE'),
                                           'MAE Bucket'), use_container_width=True, hide_index=True)
                st.caption("If your winners rarely survive >4-6% MAE, looser stops are hurting you — "
                           "tighten entries to lower-MAE setups instead of widening stops.")
            else:
                st.caption("MAE not recorded on trades yet.")
        with cond_tabs[3]:
            try:
                q = pd.to_datetime(cond_df['entry_date'], errors='coerce').dt.quarter
                qlabel = 'Q' + q.astype('Int64').astype(str)
                st.dataframe(_bucket_stats(pd.Series(qlabel.values, index=cond_df.index, name='Quarter'),
                                           'Calendar Quarter'), use_container_width=True, hide_index=True)
                st.caption("Seasonality check only — small samples per quarter are noisy. "
                           "Prefer regime/size-based conditioning over calendar effects.")
            except Exception:
                st.caption("Entry dates unavailable.")


# Router export
def render_strategy_attribution_tab_router(page: str, main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    render_strategy_attribution_tab(main_df, T)