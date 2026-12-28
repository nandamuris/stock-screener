"""
Performance Analytics Dashboard — Equity curve, risk metrics, trade distribution.
=============================================================================
Additive module: provides analytics components that can be dropped into any
existing tab. Does not modify existing code.

Usage:
    from performance_analytics import render_performance_dashboard
    render_performance_dashboard(trades_df)
"""

from __future__ import annotations

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
from chart_theme import apply_theme
from design_system import panel, metric_row, empty_state
from typing import List, Optional, Dict, Any


def compute_risk_metrics(trades_df: pd.DataFrame) -> Dict[str, Any]:
    """Compute risk and performance metrics from a trades DataFrame."""
    if trades_df is None or trades_df.empty:
        return {}

    pnl = trades_df.get("pnl_dollar", pd.Series(dtype=float)).fillna(0)
    r_mult = trades_df.get("r_multiple", pd.Series(dtype=float)).fillna(0)

    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    total_trades = len(pnl)
    win_rate = len(wins) / total_trades * 100 if total_trades > 0 else 0

    gross_profit = wins.sum() if len(wins) > 0 else 0
    gross_loss = abs(losses.sum()) if len(losses) > 0 else 0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else float("inf")

    avg_win = wins.mean() if len(wins) > 0 else 0
    avg_loss = losses.mean() if len(losses) > 0 else 0
    avg_r = r_mult.mean() if len(r_mult) > 0 else 0

    # Equity curve
    equity = pnl.cumsum()
    peak = equity.cummax()
    drawdown = equity - peak
    max_dd = drawdown.min() if len(drawdown) > 0 else 0
    max_dd_pct = (max_dd / peak.max() * 100) if peak.max() > 0 else 0

    # Sharpe ratio (annualized, assuming daily trades)
    if pnl.std() > 0:
        sharpe = (pnl.mean() / pnl.std()) * np.sqrt(252)
    else:
        sharpe = 0

    # Sortino ratio
    downside = pnl[pnl < 0]
    if len(downside) > 0 and downside.std() > 0:
        sortino = (pnl.mean() / downside.std()) * np.sqrt(252)
    else:
        sortino = 0

    # Win/loss streaks
    signs = (pnl > 0).astype(int)
    streaks = signs.groupby((signs != signs.shift()).cumsum()).cumsum()
    max_win_streak = streaks[signs == 1].max() if (signs == 1).any() else 0
    max_loss_streak = streaks[signs == 0].max() if (signs == 0).any() else 0

    return {
        "total_trades": total_trades,
        "win_rate": win_rate,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "profit_factor": profit_factor,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "avg_r": avg_r,
        "total_pnl": pnl.sum(),
        "max_drawdown": max_dd,
        "max_drawdown_pct": max_dd_pct,
        "sharpe": sharpe,
        "sortino": sortino,
        "max_win_streak": int(max_win_streak),
        "max_loss_streak": int(max_loss_streak),
        "best_trade": pnl.max() if len(pnl) > 0 else 0,
        "worst_trade": pnl.min() if len(pnl) > 0 else 0,
    }


def render_equity_curve(trades_df: pd.DataFrame, theme_name: str = "dark") -> None:
    """Render an equity curve with drawdown overlay."""
    if trades_df is None or trades_df.empty:
        empty_state("No trades", "Close some trades to see your equity curve")
        return

    pnl = trades_df.get("pnl_dollar", pd.Series(dtype=float)).fillna(0)
    equity = pnl.cumsum()
    peak = equity.cummax()
    drawdown = equity - peak

    fig = go.Figure()
    # Equity curve
    fig.add_trace(go.Scatter(
        x=list(range(len(equity))),
        y=equity,
        mode="lines",
        name="Equity",
        line=dict(color="#3FB950", width=2),
        fill="tozeroy",
        fillcolor="rgba(63,185,80,0.1)",
    ))
    # Peak line
    fig.add_trace(go.Scatter(
        x=list(range(len(peak))),
        y=peak,
        mode="lines",
        name="Peak",
        line=dict(color="#539BF5", width=1, dash="dot"),
    ))
    # Drawdown
    fig.add_trace(go.Scatter(
        x=list(range(len(drawdown))),
        y=drawdown,
        mode="lines",
        name="Drawdown",
        line=dict(color="#F85149", width=1),
        fill="tozeroy",
        fillcolor="rgba(248,81,73,0.1)",
        yaxis="y2",
    ))

    fig.update_layout(
        yaxis=dict(title="Equity ($)", side="left"),
        yaxis2=dict(title="Drawdown ($)", side="right", overlaying="y"),
        hovermode="x unified",
    )
    apply_theme(fig, theme_name=theme_name, height=350, enable_sync=True, sync_group="perf")
    st.plotly_chart(fig, use_container_width=True)


def render_r_multiple_distribution(trades_df: pd.DataFrame, theme_name: str = "dark") -> None:
    """Render a histogram of R-multiples."""
    if trades_df is None or trades_df.empty or "r_multiple" not in trades_df.columns:
        empty_state("No R-multiple data", "Need closed trades with R-multiple")
        return

    r_vals = trades_df["r_multiple"].dropna()
    fig = go.Figure()
    fig.add_trace(go.Histogram(
        x=r_vals,
        nbinsx=20,
        marker_color="#539BF5",
        opacity=0.75,
    ))
    fig.add_vline(x=0, line_dash="dash", line_color="#8B949E")
    fig.add_vline(x=r_vals.mean(), line_dash="solid", line_color="#3FB950",
                  annotation_text=f"Mean: {r_vals.mean():.2f}R")

    apply_theme(fig, theme_name=theme_name, height=250)
    fig.update_layout(xaxis_title="R-Multiple", yaxis_title="Count")
    st.plotly_chart(fig, use_container_width=True)


def render_time_of_day_analysis(trades_df: pd.DataFrame, theme_name: str = "dark") -> None:
    """Render a time-of-day P&L bar chart."""
    if trades_df is None or trades_df.empty:
        empty_state("No trade data", "Close some trades to see time-of-day analysis")
        return

    if "entry_date" not in trades_df.columns:
        empty_state("No entry date data", "Trades need entry_date for time analysis")
        return

    trades_df = trades_df.copy()
    trades_df["hour"] = pd.to_datetime(trades_df["entry_date"]).dt.hour
    hourly = trades_df.groupby("hour")["pnl_dollar"].sum().reset_index()

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=hourly["hour"],
        y=hourly["pnl_dollar"],
        marker_color=["#3FB950" if v >= 0 else "#F85149" for v in hourly["pnl_dollar"]],
    ))
    apply_theme(fig, theme_name=theme_name, height=250)
    fig.update_layout(xaxis_title="Hour (ET)", yaxis_title="P&L ($)",
                     xaxis=dict(tickmode="linear", dtick=1))
    st.plotly_chart(fig, use_container_width=True)


def render_performance_dashboard(trades_df: pd.DataFrame, theme_name: str = "dark") -> None:
    """Render the full performance analytics dashboard."""
    st.markdown("### 📊 Performance Analytics")
    metrics = compute_risk_metrics(trades_df)

    if not metrics:
        empty_state("No trade data", "Close some trades to see performance analytics")
        return

    # Metric cards
    metric_row([
        {"label": "Total Trades", "value": str(metrics["total_trades"])},
        {"label": "Win Rate", "value": f"{metrics['win_rate']:.1f}%"},
        {"label": "Profit Factor", "value": f"{metrics['profit_factor']:.2f}"},
        {"label": "Total P&L", "value": f"${metrics['total_pnl']:,.2f}",
         "value_color": "#3FB950" if metrics["total_pnl"] >= 0 else "#F85149"},
    ], cols=4)

    metric_row([
        {"label": "Avg Win", "value": f"${metrics['avg_win']:,.2f}"},
        {"label": "Avg Loss", "value": f"${metrics['avg_loss']:,.2f}"},
        {"label": "Avg R", "value": f"{metrics['avg_r']:.2f}R"},
        {"label": "Max Drawdown", "value": f"${metrics['max_drawdown']:,.2f}"},
    ], cols=4)

    metric_row([
        {"label": "Sharpe Ratio", "value": f"{metrics['sharpe']:.2f}"},
        {"label": "Sortino Ratio", "value": f"{metrics['sortino']:.2f}"},
        {"label": "Max Win Streak", "value": str(metrics["max_win_streak"])},
        {"label": "Max Loss Streak", "value": str(metrics["max_loss_streak"])},
    ], cols=4)

    # Charts
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("#### Equity Curve")
        render_equity_curve(trades_df, theme_name)
    with col2:
        st.markdown("#### R-Multiple Distribution")
        render_r_multiple_distribution(trades_df, theme_name)

    st.markdown("#### Time-of-Day P&L")
    render_time_of_day_analysis(trades_df, theme_name)
