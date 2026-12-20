"""
Portfolio Heatmap & Correlation Analysis
========================================
Visualizes portfolio concentration risk:
- Correlation Matrix: Heatmap of all currently held positions to identify
  clusters moving together.
- Sector Concentration: Bar chart of portfolio allocation by GICS sector.

Helps identify if you are inadvertently over-concentrated in one sector or
highly correlated assets before adding new positions.
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from typing import Optional, Dict, List
import yfinance as yf
from pathlib import Path
import sys

# Add shared module path
sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))
from nandamuri_shared.data.fmp_historical_fetcher import FMPHistoricalFetcher

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

@st.cache_data(ttl=600, show_spinner=False)
def _fetch_position_data(tickers: List[str]) -> pd.DataFrame:
    """Fetch recent price data for held positions."""
    if not tickers:
        return pd.DataFrame()

    # Use FMPHistoricalFetcher (as seen in dashboard)
    fetcher = FMPHistoricalFetcher()

    # Get historical returns for correlation matrix
    data = fetcher.fetch_price_history_batch(tickers, days=126)
    return data

def _theme() -> Dict:
    t = st.session_state.get("T") or {}
    return {
        "bg": t.get("bg", "#0B0E14"),
        "card": t.get("card", "#151B26"),
        "border": t.get("border", "#2A3340"),
        "text": t.get("text", "#E5E7EB"),
        "bright": t.get("bright", "#F9FAFB"),
        "green": t.get("green", "#3FB950"),
        "red": t.get("red", "#F85149"),
        "blue": t.get("blue", "#539BF5"),
        "plotly": t.get("plotly", "plotly_dark"),
    }

# ---------------------------------------------------------------------------
# Main Renderer
# ---------------------------------------------------------------------------

def render_portfolio_heat(portfolio: Dict[str, float], T: Optional[Dict] = None):
    """
    Render Portfolio Heatmap page.

    Args:
        portfolio: Dict {ticker: weight}
        T: Theme dict
    """
    T = T or _theme()

    st.markdown('<div class="section-title">🔥 Portfolio Concentration & Correlation</div>', unsafe_allow_html=True)
    st.caption("Identify correlation clusters and sector concentration risk before adding new positions.")

    if not portfolio:
        st.info("No positions in portfolio.")
        return

    tickers = list(portfolio.keys())

    # 1. Fetch data
    with st.spinner("Fetching portfolio data..."):
        price_df = _fetch_position_data(tickers)

    if price_df.empty:
        st.error("Failed to fetch price data for portfolio.")
        return

    # 2. Correlation Matrix
    st.markdown("### 🔗 Correlation Matrix (Rolling 126-day)")

    returns = price_df.pct_change().dropna()
    corr_matrix = returns.corr()

    fig_corr = go.Figure(go.Heatmap(
        z=corr_matrix.values,
        x=corr_matrix.columns,
        y=corr_matrix.index,
        colorscale='RdBu_r',
        zmin=-1, zmax=1,
        zmid=0,
        colorbar=dict(title="Corr"),
    ))

    fig_corr.update_layout(
        template=T.get('plotly', 'plotly_dark'),
        height=500,
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        title="Asset Correlation Heatmap"
    )
    st.plotly_chart(fig_corr, use_container_width=True, key="ph_corr")

    # 3. Sector Concentration
    st.markdown("### 🏭 Sector Concentration")

    # Simple mock sector mapping (should be replaced by real FMP data fetch)
    _sector_map = {
        'AAPL': 'Tech', 'MSFT': 'Tech', 'NVDA': 'Tech', 'GOOGL': 'Comm',
        'AMZN': 'Disc', 'JPM': 'Fin', 'JNJ': 'Health', 'V': 'Fin',
        'PG': 'Staples', 'UNH': 'Health', 'XOM': 'Energy', 'HD': 'Disc',
        'SPY': 'Market'
    }

    sector_weights = {}
    for tk, weight in portfolio.items():
        sector = _sector_map.get(tk, 'Other')
        sector_weights[sector] = sector_weights.get(sector, 0) + weight

    sector_df = pd.DataFrame.from_dict(sector_weights, orient='index', columns=['Weight'])
    sector_df = sector_df.sort_values('Weight', ascending=False)

    fig_sec = px.bar(
        sector_df,
        y='Weight',
        color=sector_df.index,
        template=T.get('plotly', 'plotly_dark')
    )
    fig_sec.update_layout(
        height=400,
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        title="Portfolio Allocation by Sector",
        showlegend=False
    )
    st.plotly_chart(fig_sec, use_container_width=True, key="ph_sector")

    # 4. Total Concentration Metric
    st.markdown("### ⚖️ Risk Assessment")
    max_corr = corr_matrix.replace(1.0, -1.0).max().max()
    st.metric("Max Pairwise Correlation", f"{max_corr:.2f}",
              help="Highest correlation between any two assets. >0.7 indicates high redundancy.")

    if max_corr > 0.7:
        st.warning("⚠️ High concentration risk detected: some assets are highly correlated.")
    else:
        st.success("✅ Portfolio correlation looks balanced.")

def render_portfolio_heat_router(page: str, portfolio: Dict[str, float], T: Optional[Dict] = None):
    render_portfolio_heat(portfolio, T)
