"""
Setup Performance Dashboard
============================
Win rate / expectancy by: setup type, time of day, market regime, sector.
MAE/MFE distributions, R-multiple distribution analysis.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import streamlit as st


@st.cache_data(ttl=300)
def fetch_trade_journal() -> pd.DataFrame:
    """Fetch trade journal from SQLite or CSV."""
    try:
        # Try the main trade journal
        import trade_journal as tj
        tj.init_journal()
        df = tj.get_trades()
        if not df.empty:
            return df
    except Exception:
        pass

    # Fallback to CSV
    try:
        df = pd.read_csv("data/today_journal.csv")
        if not df.empty:
            return df
    except Exception:
        pass

    return pd.DataFrame()


def calculate_mae_mfe(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate MAE/MFE if not present."""
    if df.empty:
        return df

    # If MAE/MFE not present, estimate from available data
    if "mae" not in df.columns or "mfe" not in df.columns:
        # Estimate from entry/exit/stop/target if available
        pass
    return df


def render_setup_performance(T: Dict):
    """Render the Setup Performance Dashboard."""
    st.markdown("### 📊 Setup Performance Dashboard")

    tab_overview, tab_by_setup, tab_by_time, tab_by_regime, tab_mae_mfe, tab_rmult = st.tabs([
        "📊 Overview", "🎯 By Setup", "🕐 By Time", "🌡️ By Regime", "📉 MAE/MFE", "📏 R-Multiple"
    ])

    df = fetch_trade_journal()

    if df.empty:
        st.info("No trade data available. Execute some trades to see performance stats.")
        return

    # Ensure required columns
    df = calculate_mae_mfe(df)

    with tab_overview:
        st.markdown("#### Portfolio Performance Snapshot")

        # Filter closed trades
        closed = df[df["exit_price"].notna() & (df["exit_price"] > 0)].copy()
        if closed.empty:
            st.info("No closed trades yet.")
            return

        # P&L calculation
        if "pnl" not in closed.columns:
            closed["pnl"] = np.where(
                closed["direction"] == "LONG",
                (closed["exit_price"] - closed["entry_price"]) * closed["shares"],
                (closed["entry_price"] - closed["exit_price"]) * closed["shares"]
            )

        # Key metrics
        total_trades = len(closed)
        wins = closed[closed["pnl"] > 0]
        losses = closed[closed["pnl"] < 0]
        win_count = len(wins)
        loss_count = len(losses)
        win_rate = win_count / total_trades * 100 if total_trades > 0 else 0

        avg_win = wins["pnl"].mean() if win_count > 0 else 0
        avg_loss = losses["pnl"].mean() if loss_count > 0 else 0
        gross_profit = wins["pnl"].sum() if win_count > 0 else 0
        gross_loss = abs(losses["pnl"].sum()) if loss_count > 0 else 0
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')

        expectancy = (win_rate / 100 * avg_win) - ((1 - win_rate / 100) * abs(avg_loss))

        # Display metrics
        m1, m2, m3, m4, m5, m6 = st.columns(6)
        m1.metric("Total Trades", total_trades)
        m2.metric("Win Rate", f"{win_rate:.1f}%")
        m3.metric("Profit Factor", f"{profit_factor:.2f}")
        m4.metric("Expectancy", f"${expectancy:,.2f}")
        m5.metric("Avg Win", f"${avg_win:,.2f}")
        m6.metric("Avg Loss", f"${avg_loss:,.2f}")

        # Equity curve
        closed_sorted = closed.sort_values("exit_date")
        closed_sorted["cum_pnl"] = closed_sorted["pnl"].cumsum()

        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=closed_sorted["exit_date"], y=closed_sorted["cum_pnl"],
            mode="lines", name="Equity Curve",
            line=dict(color="#3FB950", width=2)
        ))
        fig.update_layout(height=300, template="plotly_dark",
                         yaxis_title="Cumulative P&L ($)")
        st.plotly_chart(fig, use_container_width=True)

        # Drawdown
        closed_sorted["peak"] = closed_sorted["cum_pnl"].cummax()
        closed_sorted["dd"] = closed_sorted["cum_pnl"] - closed_sorted["peak"]
        max_dd = closed_sorted["dd"].min()

        st.metric("Max Drawdown", f"${max_dd:,.2f}")

    with tab_by_setup:
        st.markdown("#### Performance by Setup Type")

        if "setup" in closed.columns:
            setup_stats = closed.groupby("setup").agg(
                trades=("pnl", "count"),
                wins=("pnl", lambda x: (x > 0).sum()),
                win_rate=("pnl", lambda x: (x > 0).mean() * 100),
                avg_pnl=("pnl", "mean"),
                total_pnl=("pnl", "sum"),
                avg_win=("pnl", lambda x: x[x > 0].mean() if (x > 0).any() else 0),
                avg_loss=("pnl", lambda x: x[x < 0].mean() if (x < 0).any() else 0),
            ).round(2)

            setup_stats["profit_factor"] = setup_stats.apply(
                lambda r: abs(r["avg_win"] * r["wins"] / (r["avg_loss"] * (r["trades"] - r["wins"])))
                if (r["trades"] - r["wins"]) > 0 and r["avg_loss"] != 0 else float('inf'),
                axis=1
            )
            setup_stats["expectancy"] = (setup_stats["win_rate"] / 100 * setup_stats["avg_win"]) - (
                (1 - setup_stats["win_rate"] / 100) * abs(setup_stats["avg_loss"])
            )

            st.dataframe(setup_stats.sort_values("total_pnl", ascending=False),
                        use_container_width=True)

            # Visual: Win rate vs Expectancy
            fig = px.scatter(
                setup_stats.reset_index(), x="win_rate", y="expectancy",
                size="trades", color="setup", hover_name="setup",
                labels={"win_rate": "Win Rate %", "expectancy": "Expectancy ($)"},
                title="Setup Performance: Win Rate vs Expectancy"
            )
            fig.update_layout(template="plotly_dark", height=400)
            st.plotly_chart(fig, use_container_width=True)

    with tab_by_time:
        st.markdown("#### Performance by Time of Day")

        if "entry_date" in closed.columns:
            closed["entry_hour"] = pd.to_datetime(closed["entry_date"]).dt.hour
            closed["entry_minute"] = pd.to_datetime(closed["entry_date"]).dt.minute
            closed["entry_time"] = closed["entry_hour"] + closed["entry_minute"] / 60

            # Bin by hour
            hourly = closed.groupby("entry_hour").agg(
                trades=("pnl", "count"),
                win_rate=("pnl", lambda x: (x > 0).mean() * 100),
                avg_pnl=("pnl", "mean"),
                total_pnl=("pnl", "sum")
            ).round(2).reset_index()

            if not hourly.empty:
                fig = go.Figure()
                fig.add_trace(go.Bar(
                    x=hourly["entry_hour"], y=hourly["total_pnl"],
                    name="Total P&L", marker_color="#539BF5"
                ))
                fig.add_trace(go.Scatter(
                    x=hourly["entry_hour"], y=hourly["win_rate"],
                    mode="lines+markers", name="Win Rate %",
                    yaxis="y2", line=dict(color="#3FB950", width=3)
                ))
                fig.update_layout(
                    height=400, template="plotly_dark",
                    yaxis=dict(title="Total P&L ($)"),
                    yaxis2=dict(title="Win Rate %", overlaying="y", side="right"),
                    xaxis_title="Entry Hour (ET)"
                )
                st.plotly_chart(fig, use_container_width=True)

                # Session analysis
                closed["session"] = pd.cut(closed["entry_hour"],
                    bins=[-1, 9, 11, 14, 16, 24],
                    labels=["Pre-Market", "Open (9-11)", "Midday (11-14)", "Afternoon (14-16)", "After Hours"])
                session_stats = closed.groupby("session", observed=True).agg(
                    trades=("pnl", "count"),
                    win_rate=("pnl", lambda x: (x > 0).mean() * 100),
                    avg_pnl=("pnl", "mean"),
                    total_pnl=("pnl", "sum")
                ).round(2)
                st.dataframe(session_stats, use_container_width=True)

    with tab_by_regime:
        st.markdown("#### Performance by Market Regime")
        st.info("Market regime data requires regime classification at trade time. "
                "Add regime tag when logging trades to enable this analysis.")

        # Placeholder for regime analysis
        if "regime" in closed.columns:
            regime_stats = closed.groupby("regime").agg(
                trades=("pnl", "count"),
                win_rate=("pnl", lambda x: (x > 0).mean() * 100),
                avg_pnl=("pnl", "mean"),
                total_pnl=("pnl", "sum")
            ).round(2)
            st.dataframe(regime_stats, use_container_width=True)

    with tab_mae_mfe:
        st.markdown("#### MAE / MFE Analysis")

        if "mae" in closed.columns and "mfe" in closed.columns:
            mae_data = closed[closed["mae"].notna()].copy()
            mfe_data = closed[closed["mfe"].notna()].copy()

            if not mae_data.empty:
                c1, c2 = st.columns(2)
                with c1:
                    st.metric("Avg MAE", f"${mae_data['mae'].mean():.2f}")
                    st.metric("Max MAE", f"${mae_data['mae'].max():.2f}")
                with c2:
                    st.metric("Avg MFE", f"${mfe_data['mfe'].mean():.2f}")
                    st.metric("Max MFE", f"${mfe_data['mfe'].max():.2f}")

                # MAE/MFE Ratio
                ratio = abs(mae_data['mae'].mean()) / mfe_data['mfe'].mean() if mfe_data['mfe'].mean() != 0 else 0
                st.metric("MAE/MFE Ratio", f"{ratio:.2f}")

                # Scatter
                fig = px.scatter(
                    closed, x="mae", y="mfe", color="pnl",
                    color_continuous_scale="RdYlGn",
                    title="MAE vs MFE",
                    hover_data=["ticker", "pnl", "setup"]
                )
                fig.add_trace(go.Scatter(
                    x=[0, closed["mfe"].max()], y=[0, closed["mfe"].max()],
                    mode="lines", line=dict(dash="dash", color="gray"),
                    showlegend=False
                ))
                fig.update_layout(template="plotly_dark", height=400)
                st.plotly_chart(fig, use_container_width=True)

                # MAE/MFE by setup
                if "setup" in closed.columns:
                    setup_mae = closed.groupby("setup").agg(
                        avg_mae=("mae", "mean"),
                        avg_mfe=("mfe", "mean")
                    ).round(2)
                    setup_mae["ratio"] = abs(setup_mae["avg_mae"]) / setup_mae["avg_mfe"]
                    st.dataframe(setup_mae.sort_values("ratio"), use_container_width=True)
        else:
            st.info("MAE/MFE data not available. Record MAE/MFE when closing trades.")

    with tab_rmult:
        st.markdown("#### R-Multiple Distribution")

        if "rr" in closed.columns or ("entry_price" in closed.columns and "stop_price" in closed.columns):
            closed["realized_r"] = closed.apply(
                lambda r: abs(r["exit_price"] - r["entry_price"]) / abs(r["entry_price"] - r["stop_price"])
                if r.get("stop_price") and r["entry_price"] != r["stop_price"] else 0, axis=1
            )

            r_data = closed[closed["realized_r"] > 0].copy()

            if not r_data.empty:
                c1, c2, c3, c4 = st.columns(4)
                with c1:
                    st.metric("Avg R", f"{r_data['realized_r'].mean():.2f}")
                with c2:
                    st.metric("Median R", f"{r_data['realized_r'].median():.2f}")
                with c3:
                    st.metric("Max R", f"{r_data['realized_r'].max():.2f}")
                with c4:
                    gt2 = len(r_data[r_data["realized_r"] >= 2]) / len(r_data) * 100
                    st.metric("% ≥ 2R", f"{gt2:.1f}%")

                # Histogram
                fig = go.Figure()
                fig.add_trace(go.Histogram(
                    x=r_data["realized_r"], nbinsx=20,
                    marker_color="#539BF5", opacity=0.7
                ))
                fig.add_vline(x=1, line_dash="dash", line_color="white", annotation_text="1R")
                fig.add_vline(x=2, line_dash="dash", line_color="#3FB950", annotation_text="2R")
                fig.add_vline(x=3, line_dash="dash", line_color="#DBAB09", annotation_text="3R")
                fig.update_layout(
                    height=350, template="plotly_dark",
                    xaxis_title="R-Multiple", yaxis_title="Frequency",
                    bargap=0.1
                )
                st.plotly_chart(fig, use_container_width=True)

                # By setup
                if "setup" in r_data.columns:
                    r_by_setup = r_data.groupby("setup")["realized_r"].mean().sort_values(ascending=False)
                    fig = px.bar(
                        x=r_by_setup.values, y=r_by_setup.index,
                        orientation="h", title="Avg R-Multiple by Setup"
                    )
                    fig.update_layout(template="plotly_dark", height=300)
                    st.plotly_chart(fig, use_container_width=True)

                # R-multiple vs win/loss
                r_data["outcome"] = np.where(r_data["pnl"] > 0, "Win", "Loss")
                fig = px.box(r_data, x="outcome", y="realized_r", color="outcome",
                            color_discrete_map={"Win": "#3FB950", "Loss": "#F85149"})
                fig.update_layout(template="plotly_dark", height=350)
                st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("R-multiple data requires stop_price and exit_price. Log these when closing trades.")


def render_setup_performance_tab(T: Dict):
    render_setup_performance(T)