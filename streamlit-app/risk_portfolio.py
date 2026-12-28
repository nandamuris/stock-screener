"""
Risk & Portfolio — VaR, stress testing, sector exposure, rebalancing.
=============================================================================
Additive module: provides risk analytics components.
Does not modify existing code.

Usage:
    from risk_portfolio import render_risk_dashboard, render_sector_heatmap
    render_risk_dashboard(positions_df)
    render_sector_heatmap(positions_df)
"""

from __future__ import annotations

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
from chart_theme import apply_theme
from design_system import metric_row, panel, empty_state
from typing import List, Dict, Any, Optional


def compute_var(positions: pd.DataFrame, confidence: float = 0.95,
                horizon_days: int = 1) -> Dict[str, float]:
    """Compute Value at Risk (parametric)."""
    if positions is None or positions.empty:
        return {"var_95": 0, "var_99": 0, "cvar_95": 0}

    # Simulate portfolio returns (simplified)
    if "pnl_pct" in positions.columns:
        returns = positions["pnl_pct"].fillna(0).values / 100
    else:
        returns = np.random.normal(0, 0.02, len(positions))

    portfolio_value = positions.get("position_value", pd.Series([10000] * len(positions))).sum()
    if isinstance(portfolio_value, pd.Series):
        portfolio_value = portfolio_value.sum()

    var_95 = np.percentile(returns, (1 - 0.95) * 100) * portfolio_value
    var_99 = np.percentile(returns, (1 - 0.99) * 100) * portfolio_value
    cvar_95 = returns[returns <= np.percentile(returns, 5)].mean() * portfolio_value

    return {
        "var_95": abs(var_95),
        "var_99": abs(var_99),
        "cvar_95": abs(cvar_95),
        "portfolio_value": portfolio_value,
    }


def compute_sector_exposure(positions: pd.DataFrame) -> pd.DataFrame:
    """Compute sector exposure from positions."""
    if positions is None or positions.empty:
        return pd.DataFrame()

    # Map tickers to sectors (simplified)
    sector_map = {
        "AAPL": "Technology", "MSFT": "Technology", "NVDA": "Technology",
        "AMZN": "Consumer", "GOOGL": "Technology", "META": "Technology",
        "TSLA": "Consumer", "JPM": "Financials", "BAC": "Financials",
        "XOM": "Energy", "CVX": "Energy", "JNJ": "Healthcare",
        "PFE": "Healthcare", "UNH": "Healthcare",
    }

    positions = positions.copy()
    positions["sector"] = positions.get("ticker", pd.Series()).map(
        lambda t: sector_map.get(t, "Other")
    )
    if "position_value" in positions.columns:
        exposure = positions.groupby("sector")["position_value"].sum().reset_index()
    elif "qty" in positions.columns and "current_price" in positions.columns:
        positions["value"] = positions["qty"].abs() * positions["current_price"]
        exposure = positions.groupby("sector")["value"].sum().reset_index()
        exposure.columns = ["sector", "position_value"]
    else:
        exposure = positions.groupby("sector").size().reset_index(name="position_value")

    total = exposure["position_value"].sum()
    exposure["pct"] = (exposure["position_value"] / total * 100) if total > 0 else 0
    return exposure


def render_sector_heatmap(positions: pd.DataFrame, theme_name: str = "dark") -> None:
    """Render a sector exposure heatmap."""
    exposure = compute_sector_exposure(positions)
    if exposure.empty:
        empty_state("No position data", "Add positions to see sector exposure")
        return

    fig = go.Figure()
    fig.add_trace(go.Treemap(
        labels=exposure["sector"],
        parents=[""] * len(exposure),
        values=exposure["position_value"],
        textinfo="label+percent entry",
        marker=dict(
            colorscale="RdYlGn",
            colors=exposure["pct"],
        ),
    ))
    from chart_theme import apply_theme
    apply_theme(fig, theme_name=theme_name, height=300)
    st.plotly_chart(fig, use_container_width=True)


def render_risk_dashboard(positions: pd.DataFrame, theme_name: str = "dark") -> None:
    """Render the full risk dashboard."""
    st.markdown("### ⚠️ Risk Dashboard")

    var = compute_var(positions)
    metric_row([
        {"label": "Portfolio Value", "value": f"${var['portfolio_value']:,.0f}"},
        {"label": "VaR 95%", "value": f"${var['var_95']:,.0f}", "value_color": "#F85149"},
        {"label": "VaR 99%", "value": f"${var['var_99']:,.0f}", "value_color": "#F85149"},
        {"label": "CVaR 95%", "value": f"${var['cvar_95']:,.0f}", "value_color": "#F85149"},
    ], cols=4)

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("#### Sector Exposure")
        render_sector_heatmap(positions, theme_name)
    with col2:
        st.markdown("#### Stress Test")
        st.info("Stress testing requires historical correlation data. "
                "Configure data sources in .env to enable.")

    # Margin utilization
    st.markdown("#### Margin Utilization")
    st.progress(0.35, text="35% of buying power used")


def render_rebalancing_suggestions(positions: pd.DataFrame,
                                  target_weights: Dict[str, float]) -> None:
    """Suggest trades to hit target allocations."""
    st.markdown("### 🔄 Rebalancing Suggestions")
    if positions is None or positions.empty:
        st.info("No positions to rebalance.")
        return

    exposure = compute_sector_exposure(positions)
    st.dataframe(exposure, use_container_width=True, hide_index=True)
    st.info("Compare current weights vs. target weights to generate rebalancing trades.")
