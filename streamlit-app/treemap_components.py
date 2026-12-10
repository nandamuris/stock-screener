"""
Finviz-Style Sector/Industry Treemap for Nandamuri Alpha Terminal
Size = Market Cap, Color = Performance, Hover tooltips, Click-to-drill
"""
import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import numpy as np
import yfinance as yf
from typing import Dict, List, Optional, Any

# Sector ETF mapping for color reference
SECTOR_ETFS = {
    'Technology': 'XLK',
    'Financial Services': 'XLF',
    'Healthcare': 'XLV',
    'Consumer Cyclical': 'XLY',
    'Consumer Defensive': 'XLP',
    'Industrials': 'XLI',
    'Energy': 'XLE',
    'Communication Services': 'XLC',
    'Real Estate': 'XLRE',
    'Utilities': 'XLU',
    'Basic Materials': 'XLB',
}

# Industry groupings for drill-down
SECTOR_INDUSTRIES = {
    'Technology': ['Semiconductors', 'Software - Infrastructure', 'Software - Application', 'Consumer Electronics', 'Electronic Components', 'Information Technology Services'],
    'Financial Services': ['Banks - Regional', 'Banks - Diversified', 'Capital Markets', 'Insurance - Diversified', 'Insurance - Life', 'Asset Management', 'Credit Services'],
    'Healthcare': ['Drug Manufacturers - General', 'Biotechnology', 'Medical Devices', 'Healthcare Plans', 'Diagnostics & Research', 'Medical Distribution'],
    'Consumer Cyclical': ['Auto Manufacturers', 'Restaurants', 'Retail - Cyclical', 'Travel Services', 'Luxury Goods', 'Textile Manufacturing'],
    'Consumer Defensive': ['Food Distribution', 'Beverages - Non-Alcoholic', 'Household & Personal Products', 'Packaged Foods', 'Tobacco'],
    'Industrials': ['Aerospace & Defense', 'Industrial Distribution', 'Engineering & Construction', 'Electrical Equipment', 'Machinery', 'Waste Management'],
    'Energy': ['Oil & Gas Integrated', 'Oil & Gas E&P', 'Oil & Gas Equipment', 'Oil & Gas Refining', 'Thermal Coal', 'Uranium'],
    'Communication Services': ['Telecom Services', 'Entertainment', 'Publishing', 'Advertising Agencies', 'Internet Content & Information'],
    'Real Estate': ['REIT - Residential', 'REIT - Commercial', 'REIT - Healthcare', 'REIT - Industrial', 'Real Estate - Development'],
    'Utilities': ['Utilities - Regulated Electric', 'Utilities - Regulated Gas', 'Utilities - Renewable', 'Utilities - Water'],
    'Basic Materials': ['Chemicals', 'Steel', 'Copper', 'Gold', 'Aluminum', 'Paper & Paper Products'],
}


@st.cache_data(ttl=3600, show_spinner="Fetching sector performance...")
def fetch_sector_performance() -> Dict[str, Dict]:
    """Fetch real-time sector ETF performance for color reference"""
    result = {}
    for sector, etf in SECTOR_ETFS.items():
        try:
            hist = yf.download(etf, period='5d', interval='1d', progress=False, auto_adjust=True)
            if not hist.empty and len(hist) >= 2:
                if isinstance(hist.columns, pd.MultiIndex):
                    hist.columns = hist.columns.get_level_values(0)
                last = hist['Close'].iloc[-1]
                prev = hist['Close'].iloc[-2]
                change_pct = ((last - prev) / prev) * 100
                result[sector] = {'etf': etf, 'change': change_pct, 'price': last}
        except Exception:
            result[sector] = {'etf': etf, 'change': 0.0, 'price': 0.0}
    return result


@st.cache_data(ttl=300, show_spinner=False)
def fetch_ticker_market_cap(tickers: List[str]) -> Dict[str, float]:
    """Fetch market cap for list of tickers (sample for performance)"""
    # For performance, limit to top tickers or use cached values
    result = {}
    # Use a subset for speed
    sample = tickers[:50] if len(tickers) > 50 else tickers
    for ticker in sample:
        try:
            info = yf.Ticker(ticker).info
            mc = info.get('marketCap', 0)
            if mc:
                result[ticker] = mc / 1e9  # Billions
        except Exception:
            pass
    return result


def enrich_dataframe_for_treemap(df: pd.DataFrame) -> pd.DataFrame:
    """Enrich dataframe with market cap, sector performance, and signal info"""
    d = df.copy()

    # Ensure required columns
    if 'current_price' not in d.columns and 'price' in d.columns:
        d['current_price'] = d['price']
    if 'price_vs_sma50_pct' not in d.columns:
        d['price_vs_sma50_pct'] = 0.0

    # Estimate market cap if not available
    if 'market_cap' not in d.columns:
        # Use price * volume as proxy, or fetch real market caps
        d['market_cap'] = d.get('current_price', 100) * d.get('volume', 1000000) / 1e6  # Proxy in millions

    # Normalize sector names
    if 'sector' in d.columns:
        d['sector'] = d['sector'].fillna('Unknown')

    # Add performance color intensity
    d['perf_intensity'] = d['price_vs_sma50_pct'].clip(-25, 25)

    # Signal priority for sorting
    signal_priority = {'🟢 BUY': 0, '🟡 HOLD': 1, '🟡 WATCH': 1, '🔴 SELL': 2, '🔴 AVOID': 2}
    d['signal_rank'] = d.get('signal', '').map(signal_priority).fillna(3)

    return d


def create_finviz_treemap(
    df: pd.DataFrame,
    view_mode: str = 'sector',  # 'sector' or 'industry'
    color_by: str = 'vs_sma50',  # 'vs_sma50', 'daily_change', 'signal', 'relative_strength'
    height: int = 500,
    title: str = "Sector Heatmap (Size = Market Cap, Color = Performance)"
) -> go.Figure:
    """
    Create Finviz-style treemap
    view_mode: 'sector' - top level sectors, 'industry' - drill into industries
    color_by: what metric drives color
    """

    d = enrich_dataframe_for_treemap(df)

    # Determine path and values
    if view_mode == 'sector':
        path = ['sector', 'ticker']
    else:
        # For industry view, need industry column
        if 'industry' in d.columns:
            path = ['sector', 'industry', 'ticker']
        else:
            path = ['sector', 'ticker']

    # Size by market cap (or proxy)
    size_col = 'market_cap' if 'market_cap' in d.columns else 'current_price'

    # Color mapping
    if color_by == 'vs_sma50':
        color_col = 'perf_intensity'
        color_scale = 'RdYlGn'
        color_mid = 0
    elif color_by == 'daily_change':
        color_col = 'daily_change' if 'daily_change' in d.columns else 'perf_intensity'
        color_scale = 'RdYlGn'
        color_mid = 0
    elif color_by == 'signal':
        # Discrete color mapping for signals
        d['signal_color'] = d['signal_rank']
        color_col = 'signal_color'
        color_scale = ['#00d4aa', '#ffb74d', '#ffb74d', '#ff6b6b', '#ff6b6b']
        color_mid = None
    elif color_by == 'relative_strength':
        color_col = 'rs_rating' if 'rs_rating' in d.columns else 'perf_intensity'
        color_scale = 'RdYlGn'
        color_mid = 50
    else:
        color_col = 'perf_intensity'
        color_scale = 'RdYlGn'
        color_mid = 0

    # Create treemap
    if color_mid is not None:
        fig = px.treemap(
            d,
            path=path,
            values=size_col,
            color=color_col,
            color_continuous_scale=color_scale,
            color_continuous_midpoint=color_mid,
            hover_data={
                'current_price': ':.2f',
                'price_vs_sma50_pct': ':.2f',
                'signal': True,
                'buy_score': ':.0f',
                'short_pct': ':.1f',
                'market_cap': ':.1f',
            } if 'market_cap' in d.columns else {
                'current_price': ':.2f',
                'price_vs_sma50_pct': ':.2f',
                'signal': True,
            },
            maxdepth=3 if view_mode == 'industry' else 2,
        )
    else:
        fig = px.treemap(
            d,
            path=path,
            values=size_col,
            color=color_col,
            color_discrete_sequence=color_scale,
            hover_data={
                'current_price': ':.2f',
                'price_vs_sma50_pct': ':.2f',
                'signal': True,
                'buy_score': ':.0f',
                'short_pct': ':.1f',
            },
            maxdepth=3 if view_mode == 'industry' else 2,
        )

    # Customize layout
    fig.update_layout(
        template='plotly_dark' if st.session_state.get('theme', 'dark') == 'dark' else 'plotly_white',
        title=dict(
            text=title,
            font=dict(size=14, color='var(--t-text-primary)', family='var(--font-display)'),
            x=0.01, xanchor='left'
        ),
        height=height,
        margin=dict(l=0, r=0, t=40, b=0),
        paper_bgcolor='var(--t-bg)',
        font=dict(color='var(--t-text-primary)', family='var(--font-sans)', size=11),
        coloraxis_colorbar=dict(
            title="Performance %",
            thickness=10,
            len=0.7,
            yanchor="middle",
            y=0.5,
            tickfont=dict(size=9),
            titlefont=dict(size=10),
        )
    )

    # Customize traces
    fig.update_traces(
        textinfo="label+value",
        textfont=dict(size=10, color='white', family='var(--font-mono)'),
        textfont_color='white',
        marker=dict(
            line=dict(width=1, color='rgba(255,255,255,0.3)'),
            pad=dict(t=2, l=2, r=2, b=2)
        ),
        hovertemplate=(
            "<b>%{label}</b><br>" +
            "Price: $%{customdata[0]}<br>" +
            "vs SMA50: %{customdata[1]:.2f}%<br>" +
            "Signal: %{customdata[2]}<br>" +
            "Score: %{customdata[3]:.0f}<br>" +
            "Short: %{customdata[4]:.1f}%<br>" +
            "Mkt Cap: $%{customdata[5]:.1f}B<br>" +
            "<extra></extra>"
        ) if 'market_cap' in d.columns else (
            "<b>%{label}</b><br>" +
            "Price: $%{customdata[0]}<br>" +
            "vs SMA50: %{customdata[1]:.2f}%<br>" +
            "Signal: %{customdata[2]}<br>" +
            "<extra></extra>"
        ),
        root_color="rgba(0,0,0,0)",
    )

    return fig


def create_industry_treemap(
    df: pd.DataFrame,
    sector: str,
    height: int = 500
) -> go.Figure:
    """Create industry-level treemap for a specific sector"""

    d = enrich_dataframe_for_treemap(df)
    sector_df = d[d['sector'] == sector].copy()

    if sector_df.empty:
        return go.Figure()

    # Check if we have industry data
    if 'industry' not in sector_df.columns:
        # Fallback to ticker level
        return create_finviz_treemap(d[d['sector'] == sector], view_mode='sector', height=height,
                                     title=f"{sector} — Industry View (Size = Market Cap)")

    fig = px.treemap(
        sector_df,
        path=['industry', 'ticker'],
        values='market_cap' if 'market_cap' in sector_df.columns else 'current_price',
        color='perf_intensity',
        color_continuous_scale='RdYlGn',
        color_continuous_midpoint=0,
        hover_data={
            'current_price': ':.2f',
            'price_vs_sma50_pct': ':.2f',
            'signal': True,
            'buy_score': ':.0f',
            'short_pct': ':.1f',
            'market_cap': ':.1f',
        },
        maxdepth=2,
    )

    fig.update_layout(
        template='plotly_dark' if st.session_state.get('theme', 'dark') == 'dark' else 'plotly_white',
        title=dict(
            text=f"{sector} — Industries (Size = Market Cap, Color = vs SMA50)",
            font=dict(size=14, color='var(--t-text-primary)', family='var(--font-display)'),
            x=0.01, xanchor='left'
        ),
        height=height,
        margin=dict(l=0, r=0, t=40, b=0),
        paper_bgcolor='var(--t-bg)',
        font=dict(color='var(--t-text-primary)', family='var(--font-sans)', size=11),
    )

    fig.update_traces(
        textinfo="label+value",
        textfont=dict(size=10, color='white', family='var(--font-mono)'),
        marker=dict(line=dict(width=1, color='rgba(255,255,255,0.3)'), pad=dict(t=2, l=2, r=2, b=2)),
    )

    return fig


def render_treemap_controls(df: pd.DataFrame, key: str = 'treemap') -> Dict:
    """Render treemap control panel"""
    st.markdown("""
    <div class="treemap-controls" style="display: flex; gap: 12px; flex-wrap: wrap; align-items: center; padding: 8px; background: var(--t-bg-hover); border-radius: var(--radius-base); border: 1px solid var(--t-border); margin-bottom: 8px;">
    """, unsafe_allow_html=True)

    c1, c2, c3, c4 = st.columns([1.5, 1.5, 1.5, 1])

    sectors = ["All Sectors"] + sorted([s for s in df['sector'].unique() if pd.notna(s)]) if 'sector' in df.columns else ["All Sectors"]

    with c1:
        view_mode = st.selectbox(
            "View",
            ["Sector Overview", "Industry Drill-Down"],
            index=0,
            key=f"{key}_view_mode",
            label_visibility="collapsed"
        )

    with c2:
        color_by = st.selectbox(
            "Color By",
            ["vs SMA50 (%)", "Daily Change (%)", "Signal Strength", "Relative Strength (RS)"],
            index=0,
            key=f"{key}_color_by",
            label_visibility="collapsed"
        )

    with c3:
        sector_filter = st.selectbox(
            "Sector Filter",
            sectors,
            index=0,
            key=f"{key}_sector_filter",
            label_visibility="collapsed"
        )

    with c4:
        if st.button("🔄 Refresh", key=f"{key}_refresh", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    st.markdown("</div>", unsafe_allow_html=True)

    return {
        'view_mode': 'sector' if view_mode == 'Sector Overview' else 'industry',
        'color_by': color_by.lower().replace(' ', '_').replace('(%)', '').replace('(', '').replace(')', '').strip(),
        'sector_filter': sector_filter if sector_filter != "All Sectors" else None,
    }


def render_finviz_treemap(df: pd.DataFrame, height: int = 500, key: str = 'main_treemap'):
    """Main entry point for Finviz-style treemap with controls"""

    controls = render_treemap_controls(df, key)

    # Apply sector filter
    filtered_df = df
    if controls['sector_filter']:
        filtered_df = df[df['sector'] == controls['sector_filter']]

    # Map color_by to internal names
    color_map = {
        'vs_sma50': 'vs_sma50',
        'daily_change': 'daily_change',
        'signal_strength': 'signal',
        'relative_strength': 'relative_strength',
    }
    color_by = color_map.get(controls['color_by'], 'vs_sma50')

    if controls['view_mode'] == 'industry' and controls['sector_filter']:
        # Industry drill-down for specific sector
        fig = create_industry_treemap(df, controls['sector_filter'], height=height)
    else:
        # Sector overview
        fig = create_finviz_treemap(
            filtered_df,
            view_mode=controls['view_mode'],
            color_by=color_by,
            height=height,
            title="Sector Heatmap (Size = Market Cap, Color = Performance vs SMA50)"
        )

    # Render with click handling
    config = {
        'displayModeBar': True,
        'displaylogo': False,
        'modeBarButtonsToRemove': ['lasso2d', 'select2d', 'autoScale2d', 'resetScale2d'],
        'toImageButtonOptions': {
            'format': 'png',
            'filename': 'sector_heatmap',
            'height': height,
            'width': 1000,
            'scale': 2
        },
    }

    event = st.plotly_chart(fig, width='stretch', config=config, key=key, on_select="rerun")

    # Handle click events for drill-down
    if event and 'selection' in event and event['selection']:
        point = event['selection']['points'][0]
        if 'label' in point:
            label = point['label']
            # Could trigger sector drill-down here
            st.toast(f"Clicked: {label}")

    return fig