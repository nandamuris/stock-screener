#!/usr/bin/env python3
"""
Robinhood/Fidelity-style Dashboard for Minervini Stock Screener
Run: streamlit run screener_dashboard.py
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timedelta
import yfinance as yf
import json
import os
from pathlib import Path

# Import new engine modules
try:
    from shared.src.nandamuri_shared.screening.streamlit_integration import (
        render_engine_tabs,
        render_active_engine_section,
        ENGINE_AVAILABLE,
        IMPORT_ERROR,
    )
    ENGINE_AVAILABLE = True
except ImportError as e:
    ENGINE_AVAILABLE = False
    IMPORT_ERROR = str(e)

# Page config
st.set_page_config(
    page_title="Minervini Screener Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for Robinhood/Fidelity feel
st.markdown("""
<style>
    .main { background-color: #0d1117; color: #e6edf3; }
    .stApp { background-color: #0d1117; }
    .metric-card {
        background: #161b22; border: 1px solid #30363d;
        border-radius: 8px; padding: 16px; margin: 8px 0;
    }
    .buy-signal { background: #1a3a2e; border-color: #2ea043; }
    .watch-signal { background: #3d3117; border-color: #d29922; }
    .avoid-signal { background: #3a1a1a; border-color: #f85149; }
    .phase-badge {
        display: inline-block; padding: 4px 10px; border-radius: 12px;
        font-size: 12px; font-weight: 600; margin: 2px;
    }
    .phase-2 { background: #2ea043; color: white; }
    .phase-1 { background: #58a6ff; color: white; }
    .phase-3 { background: #d29922; color: black; }
    .phase-4 { background: #f85149; color: white; }
    .stDataFrame { background: #161b22; }
    .sidebar .stSelectbox > div > div { background: #161b22; }
    h1, h2, h3 { color: #f0f6fc !important; }
    .stMetric { background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 12px; }
    [data-testid="metric-container"] { background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 12px; }
</style>
""", unsafe_allow_html=True)

# ========== DATA LOADING ==========
@st.cache_data(ttl=3600)
def load_latest_scan():
    """Load latest scan results from the screener output."""
    possible_paths = [
        Path("~/stock-screener/data/daily_scans").expanduser(),
        Path("~/stock-screener/data/output").expanduser(),
        Path("~/stock-screener/output").expanduser(),
        Path("~/stock-screener/data").expanduser(),
        Path("data/daily_scans"),
        Path("data/output"),
        Path("output"),
        Path("data"),
    ]

    for base in possible_paths:
        if base.exists():
            files = list(base.glob("*.csv")) + list(base.glob("*.json"))
            # Skip index.json and latest.json
            files = [f for f in files if not f.name.startswith('index') and not f.name.startswith('latest')]
            if files:
                latest = max(files, key=lambda f: f.stat().st_mtime)
                try:
                    if latest.suffix == '.csv':
                        return pd.read_csv(latest)
                    elif latest.suffix == '.json':
                        import json
                        with open(latest, 'r') as f:
                            data = json.load(f)
                        rows = []
                        for b in data.get('buys', []):
                            row = b.copy()
                            row['signal'] = '🟢 BUY'
                            rows.append(row)
                        for s in data.get('sells', []):
                            row = s.copy()
                            row['signal'] = '🔴 SELL'
                            rows.append(row)
                        if rows:
                            df = pd.DataFrame(rows)
                            # Map columns for dashboard compatibility
                            if 'score' in df.columns:
                                df['rs_rating'] = df['score']
                            # Add current_price (estimate from breakout or stop_loss)
                            if 'current_price' not in df.columns:
                                if 'breakout' in df.columns and df['breakout'].notna().any():
                                    df['current_price'] = df['breakout']
                                elif 'stop_loss' in df.columns and 'rr_ratio' in df.columns and 'risk_amount' in df.columns:
                                    df['current_price'] = df['stop_loss'] + df['risk_amount']
                                elif 'target' in df.columns and 'reward_amount' in df.columns:
                                    df['current_price'] = df['target'] - df['reward_amount']
                                elif 'breakdown_level' in df.columns:
                                    df['current_price'] = df['breakdown_level']  # For sells
                            # Add volume column
                            if 'volume' not in df.columns and 'volume_ratio' in df.columns:
                                df['volume'] = df['volume_ratio']
                            # Fill missing columns for sells
                            if 'signal' not in df.columns:
                                df['signal'] = '🔴 SELL'  # Default, will be overridden by buys
                            if 'entry_quality' not in df.columns:
                                df['entry_quality'] = 'N/A'
                            if 'rr_ratio' not in df.columns:
                                df['rr_ratio'] = 0
                            if 'stop_loss' not in df.columns and 'breakdown_level' in df.columns:
                                df['stop_loss'] = df['breakdown_level']
                            if 'target' not in df.columns:
                                df['target'] = 0
                            return df
                except Exception as e:
                    print(f"Error loading {latest}: {e}")
                    pass
    return None

@st.cache_data(ttl=300)
def fetch_stock_chart(ticker, period="6mo"):
    """Fetch price data for charting."""
    try:
        df = yf.download(ticker, period=period, interval="1d", progress=False, auto_adjust=True)
        if df.empty:
            return None
        df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
        return df
    except:
        return None

def create_candlestick_chart(df, ticker):
    """Create a Robinhood-style candlestick chart with MAs."""
    fig = go.Figure()

    fig.add_trace(go.Candlestick(
        x=df.index,
        open=df['Open'], high=df['High'],
        low=df['Low'], close=df['Close'],
        name=ticker,
        increasing_line_color='#2ea043',
        decreasing_line_color='#f85149'
    ))

    for ma, color, name in [(50, '#58a6ff', 'SMA 50'), (150, '#a371f7', 'SMA 150'), (200, '#f7816e', 'SMA 200')]:
        if f'SMA_{ma}' not in df.columns:
            df[f'SMA_{ma}'] = df['Close'].rolling(ma).mean()
        fig.add_trace(go.Scatter(
            x=df.index, y=df[f'SMA_{ma}'],
            line=dict(color=color, width=1.5),
            name=name, opacity=0.8
        ))

    fig.update_layout(
        template='plotly_dark',
        paper_bgcolor='#0d1117',
        plot_bgcolor='#0d1117',
        font_color='#e6edf3',
        xaxis_rangeslider_visible=False,
        height=500,
        margin=dict(l=0, r=0, t=30, b=0),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        yaxis_title="Price ($)",
        hovermode='x unified'
    )
    return fig

# ========== SIDEBAR ==========
with st.sidebar:
    st.title("📈 Minervini Screener")
    st.caption("Trend Template Scanner")

    data_source = st.radio(
        "Data Source",
        ["Latest Scan Results", "Live Scan (Quick)", "Custom Tickers"],
        index=0
    )

    st.divider()
    st.subheader("Filters")
    phase_filter = st.multiselect(
        "Phase",
        [1, 2, 3, 4],
        default=[1, 2],
        format_func=lambda x: {1: "🟢 Stage 1 (Base)", 2: "🟢 Stage 2 (Uptrend)",
                                3: "🟡 Stage 3 (Top)", 4: "🔴 Stage 4 (Decline)"}[x]
    )
    min_rs = st.slider("Min RS Rating", 0, 99, 70)
    min_rr = st.slider("Min Risk/Reward", 0.0, 5.0, 1.5, 0.1)

    st.divider()
    if st.button("🔄 Refresh Data", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.caption(f"Last updated: {datetime.now().strftime('%H:%M:%S')}")

# ========== MAIN CONTENT ==========
df = load_latest_scan()

if df is not None:
    df.columns = df.columns.str.lower().str.replace(' ', '_')

    # Filter safely
    if 'phase' in df.columns:
        df = df[df['phase'].isin(phase_filter)]
    if 'rs_rating' in df.columns:
        df = df[df['rs_rating'] >= min_rs]
    if 'rr_ratio' in df.columns:
        df = df[df['rr_ratio'] >= min_rr]

    sort_col = 'rs_rating' if 'rs_rating' in df.columns else ('score' if 'score' in df.columns else df.columns[0])
    df = df.sort_values(sort_col, ascending=False)

    # ========== METRICS ROW ==========
    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.metric("Total Scanned", len(df))
    with col2:
        buys = len(df[df['signal'] == '🟢 BUY']) if 'signal' in df.columns else 0
        st.metric("🟢 BUY Signals", buys)
    with col3:
        sells = len(df[df['signal'] == '🔴 SELL']) if 'signal' in df.columns else 0
        st.metric("🔴 SELL Signals", sells)
    with col4:
        avg_rr = df['rr_ratio'].mean() if 'rr_ratio' in df.columns else 0
        st.metric("Avg R/R", f"{avg_rr:.2f}")
    with col5:
        avg_rs = df['rs_rating'].mean() if 'rs_rating' in df.columns else (df['score'].mean() if 'score' in df.columns else 0)
        st.metric("Avg RS/Score", f"{avg_rs:.0f}")

    st.divider()

    # ========== TABS ==========
    # Get watchlist tickers for engine tabs
    watchlist_tickers = df['ticker'].tolist() if 'ticker' in df.columns else []

    # Get engine sections if available
    if ENGINE_AVAILABLE:
        engine_sections = render_engine_tabs(T={}, df=df)  # T dict for colors, can be empty
    else:
        engine_sections = []

    # Build tab list with engine sections
    tab_names = ["📊 Signals Table", "📈 Charts", "🎯 Phase Analysis", "⚙️ Criteria Breakdown"]
    for name, _ in engine_sections:
        tab_names.append(name)

    tabs = st.tabs(tab_names)
    tab1, tab2, tab3, tab4 = tabs[0], tabs[1], tabs[2], tabs[3]

    with tab1:
        display_cols = ['ticker', 'price', 'phase', 'passed', 'rs_rating', 'stop_loss', 'target', 'rr_ratio', 'signal']
        available_cols = [c for c in display_cols if c in df.columns]

        if available_cols:
            display_df = df[available_cols].copy()

            if 'price' in display_df.columns:
                display_df['price'] = display_df['price'].apply(lambda x: f"${x:.2f}")
            if 'stop_loss' in display_df.columns:
                display_df['stop_loss'] = display_df['stop_loss'].apply(lambda x: f"${x:.2f}")
            if 'target' in display_df.columns:
                display_df['target'] = display_df['target'].apply(lambda x: f"${x:.2f}")
            if 'rr_ratio' in display_df.columns:
                display_df['rr_ratio'] = display_df['rr_ratio'].apply(lambda x: f"{x:.2f}")
            if 'phase' in display_df.columns:
                phase_map = {1: "1️⃣ Base", 2: "2️⃣ Uptrend", 3: "3️⃣ Top", 4: "4️⃣ Decline"}
                display_df['phase'] = display_df['phase'].map(phase_map).fillna(display_df['phase'])

            def style_signal(val):
                if '🟢' in str(val): return 'background-color: #1a3a2e; color: #2ea043; font-weight: 600'
                if '🟡' in str(val): return 'background-color: #3d3117; color: #d29922; font-weight: 600'
                if '🔴' in str(val): return 'background-color: #3a1a1a; color: #f85149; font-weight: 600'
                return ''

            styled = display_df.style.map(style_signal, subset=['signal']) if 'signal' in display_df.columns else display_df.style
            st.dataframe(styled, use_container_width=True, hide_index=True, height=600)
        else:
            st.warning("No matching columns found in data.")
            st.write("Available columns:", list(df.columns))

    with tab2:
        st.subheader("📈 Interactive Charts")
        tickers = df['ticker'].tolist() if 'ticker' in df.columns else []
        selected = st.selectbox("Select Ticker", tickers, index=0 if tickers else None)

        if selected:
            col_chart, col_info = st.columns([3, 1])

            with col_chart:
                with st.spinner(f"Loading {selected}..."):
                    chart_df = fetch_stock_chart(selected)
                    if chart_df is not None:
                        for ma in [50, 150, 200]:
                            chart_df[f'SMA_{ma}'] = chart_df['Close'].rolling(ma).mean()
                        fig = create_candlestick_chart(chart_df, selected)
                        st.plotly_chart(fig, use_container_width=True)
                    else:
                        st.error("Could not load chart data")

            with col_info:
                row = df[df['ticker'] == selected].iloc[0] if 'ticker' in df.columns else None
                if row is not None:
                    st.markdown(f"### {selected}")
                    metrics = [
                        ("Price", f"${row.get('price', 0):.2f}"),
                        ("Phase", f"{row.get('phase', 'N/A')}"),
                        ("Criteria Passed", row.get('passed', 'N/A')),
                        ("RS Rating", f"{row.get('rs_rating', 'N/A')}"),
                        ("Stop Loss", f"${row.get('stop_loss', 0):.2f}"),
                        ("Target", f"${row.get('target', 0):.2f}"),
                        ("Risk/Reward", f"{row.get('rr_ratio', 0):.2f}"),
                        ("Signal", row.get('signal', 'N/A')),
                    ]
                    for label, val in metrics:
                        st.metric(label, val)

                    if any(c in row.index for c in ['c1_px_gt_ma', 'c2_ma_stack', 'c3_ma200_up', 'c4_px_gt_50', 'c5_above_low', 'c6_near_high', 'c7_volume', 'c8_rs']):
                        st.divider()
                        st.markdown("**Criteria Checklist**")
                        criteria_labels = {
                            'c1_px_gt_ma': 'Price > 150 > 200 MA',
                            'c2_ma_stack': '150 MA > 200 MA',
                            'c3_ma200_up': '200 MA Trending Up',
                            'c4_px_gt_50': 'Price > 50 MA',
                            'c5_above_low': '30% Above 52w Low',
                            'c6_near_high': 'Within 25% of 52w High',
                            'c7_volume': 'Volume > 1.2x Avg',
                            'c8_rs': 'RS Rating ≥ 70',
                        }
                        for key, label in criteria_labels.items():
                            if key in row.index:
                                passed = row[key]
                                icon = "✅" if passed else "❌"
                                st.write(f"{icon} {label}")

    with tab3:
        st.subheader("🎯 Phase Distribution")
        if 'phase' in df.columns:
            phase_counts = df['phase'].value_counts().sort_index()
            phase_labels = {1: "Stage 1: Base", 2: "Stage 2: Uptrend", 3: "Stage 3: Top", 4: "Stage 4: Decline"}
            phase_colors = {1: '#58a6ff', 2: '#2ea043', 3: '#d29922', 4: '#f85149'}

            col_pie, col_bar = st.columns(2)
            with col_pie:
                fig = px.pie(
                    values=phase_counts.values,
                    names=[phase_labels.get(i, str(i)) for i in phase_counts.index],
                    color=phase_counts.index,
                    color_discrete_map=phase_colors,
                    hole=0.4
                )
                fig.update_layout(template='plotly_dark', paper_bgcolor='#0d1117', height=400)
                st.plotly_chart(fig, use_container_width=True)

            with col_bar:
                fig = px.bar(
                    x=[phase_labels.get(i, str(i)) for i in phase_counts.index],
                    y=phase_counts.values,
                    color=phase_counts.index,
                    color_discrete_map=phase_colors,
                    labels={'x': 'Phase', 'y': 'Count'}
                )
                fig.update_layout(template='plotly_dark', paper_bgcolor='#0d1117', height=400, showlegend=False)
                st.plotly_chart(fig, use_container_width=True)

            for phase_num in [2, 1, 3, 4]:
                phase_df = df[df['phase'] == phase_num]
                if len(phase_df) > 0:
                    with st.expander(f"{phase_labels[phase_num]} ({len(phase_df)} stocks)", expanded=(phase_num==2)):
                        cols = ['ticker', 'price', 'rs_rating', 'rr_ratio', 'signal']
                        avail = [c for c in cols if c in phase_df.columns]
                        st.dataframe(phase_df[avail].head(10), use_container_width=True, hide_index=True)

    with tab4:
        st.subheader("⚙️ Criteria Pass Rates")
        criteria_cols = [c for c in df.columns if c.startswith('c') and c[1] == '_']
        if criteria_cols:
            criteria_labels = {
                'c1_px_gt_ma': 'Price > 150 > 200 MA',
                'c2_ma_stack': '150 MA > 200 MA',
                'c3_ma200_up': '200 MA Trending Up',
                'c4_px_gt_50': 'Price > 50 MA',
                'c5_above_low': '30% Above 52w Low',
                'c6_near_high': 'Within 25% of 52w High',
                'c7_volume': 'Volume > 1.2x Avg',
                'c8_rs': 'RS Rating ≥ 70',
            }
            pass_rates = {}
            for col in criteria_cols:
                if col in df.columns:
                    rate = (df[col].sum() / len(df)) * 100
                    pass_rates[criteria_labels.get(col, col)] = rate
            if pass_rates:
                rates_df = pd.DataFrame(list(pass_rates.items()), columns=['Criteria', 'Pass Rate %'])
                rates_df = rates_df.sort_values('Pass Rate %', ascending=True)
                fig = px.bar(rates_df, x='Pass Rate %', y='Criteria', orientation='h',
                             color='Pass Rate %', color_continuous_scale='RdYlGn', range_color=[0, 100])
                fig.update_layout(template='plotly_dark', paper_bgcolor='#0d1117', height=400)
                st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Criteria breakdown not available in current data format")

else:
    st.warning("📭 No scan data found. Run the screener first:")
    st.code("cd ~/stock-screener\npython run_optimized_scan.py", language="bash")

    st.markdown("### Expected Output Locations")
    st.markdown("- `~/stock-screener/data/output/*.csv`")
    st.markdown("- `~/stock-screener/output/*.csv`")
    st.markdown("- `~/stock-screener/data/*.json`")

    if st.button("🧪 Generate Sample Data", use_container_width=True):
        sample = pd.DataFrame({
            'ticker': ['NVDA', 'META', 'AVGO', 'AAPL', 'MSFT', 'GOOGL', 'AMD', 'CRM', 'JPM', 'LLY'],
            'price': [485.20, 312.50, 1180.45, 175.30, 345.20, 142.80, 138.90, 265.40, 198.70, 720.10],
            'phase': [2, 2, 2, 1, 1, 1, 1, 1, 3, 2],
            'passed': ['8/8', '7/8', '7/8', '5/8', '5/8', '5/8', '5/8', '5/8', '4/8', '7/8'],
            'rs_rating': [98, 94, 91, 72, 68, 65, 70, 71, 55, 88],
            'stop_loss': [446.38, 287.50, 1086.01, 161.28, 317.58, 131.38, 127.79, 244.17, 182.80, 662.49],
            'target': [512.40, 350.00, 1250.00, 195.00, 380.00, 160.00, 160.00, 300.00, 210.00, 780.00],
            'rr_ratio': [3.21, 2.84, 2.95, 2.12, 2.28, 2.35, 2.56, 2.67, 1.45, 3.12],
            'signal': ['🟢 BUY', '🟢 BUY', '🟢 BUY', '🟡 WATCH', '🟡 WATCH', '🟡 WATCH', '🟡 WATCH', '🟡 WATCH', '🔴 AVOID', '🟢 BUY'],
            'c1_px_gt_ma': [True]*10,
            'c2_ma_stack': [True]*10,
            'c3_ma200_up': [True, True, True, True, True, True, True, True, False, True],
            'c4_px_gt_50': [True]*10,
            'c5_above_low': [True]*10,
            'c6_near_high': [True, True, True, False, False, False, False, False, False, True],
            'c7_volume': [True, True, True, True, True, True, True, True, False, True],
            'c8_rs': [True, True, True, True, False, False, True, True, False, True],
        })
        output_dir = Path("~/stock-screener/data/output").expanduser()
        output_dir.mkdir(parents=True, exist_ok=True)
        sample.to_csv(output_dir / f"scan_{datetime.now().strftime('%Y%m%d')}.csv", index=False)
        st.success(f"Sample data saved to {output_dir}")
        st.rerun()

# ========== ENGINE TABS (New Advanced Modules) ==========
if ENGINE_AVAILABLE and df is not None:
    st.divider()
    st.subheader("🚀 Advanced Engine Modules")

    # Color theme dict for engine tabs
    T = {
        'green': '#2ea043',
        'yellow': '#d29922',
        'red': '#f85149',
        'blue': '#58a6ff',
        'purple': '#a371f7',
        'bright': '#e6edf3',
        'bg': '#0d1117',
        'plotly': 'plotly_dark',
    }

    # Render each engine tab in an expander
    for section_name, section_key in engine_sections:
        with st.expander(section_name, expanded=False):
            render_active_engine_section(T, df, section_key, watchlist_tickers)
elif ENGINE_AVAILABLE and df is None:
    st.info("📊 Advanced engine modules available — run a scan to activate them")

if not ENGINE_AVAILABLE:
    st.divider()
    st.warning(f"⚠️ Advanced engine modules not available: {IMPORT_ERROR}")
    st.caption("Ensure `shared/src/nandamuri_shared` is in your Python path")

st.divider()
st.caption("📈 Minervini Trend Template Screener Dashboard | Not financial advice")
