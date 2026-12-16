#!/usr/bin/env python3
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime
import yfinance as yf
import json
from pathlib import Path

st.set_page_config(page_title="Minervini Screener", page_icon="📈", layout="wide")

st.markdown("""
<style>
    .main { background-color: #0d1117; color: #e6edf3; }
    .stApp { background-color: #0d1117; }
    h1, h2, h3 { color: #f0f6fc !important; }
    [data-testid="metric-container"] { background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 12px; }
</style>
""", unsafe_allow_html=True)

@st.cache_data(ttl=60)
def load_latest_scan():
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
            files = [f for f in files if not f.name.startswith('index') and not f.name.startswith('latest')]
            if files:
                latest = max(files, key=lambda f: f.stat().st_mtime)
                try:
                    if latest.suffix == '.csv':
                        return pd.read_csv(latest)
                    elif latest.suffix == '.json':
                        with open(latest, 'r') as f:
                            data = json.load(f)
                        rows = []
                        # Process buys
                        for b in data.get('buys', []):
                            row = b.copy()
                            row['signal'] = '🟢 BUY'
                            rows.append(row)
                        # Process sells
                        for s in data.get('sells', []):
                            row = s.copy()
                            row['signal'] = '🔴 SELL'
                            # Add missing fields for sells
                            row['current_price'] = s.get('breakdown_level', 0)
                            row['stop_loss'] = s.get('breakdown_level', 0)
                            row['entry_quality'] = s.get('severity', 'N/A').capitalize()
                            row['rr_ratio'] = 0
                            row['target'] = 0
                            row['rs_slope'] = None
                            row['volume_ratio'] = None
                            row['reasons'] = [f"Severity: {s.get('severity', 'N/A')}", f"Breakdown: ${s.get('breakdown_level', 0):.2f}"]
                            rows.append(row)
                        if rows:
                            df = pd.DataFrame(rows)
                            if 'score' in df.columns:
                                df['rs_rating'] = df['score']
                            # Add current_price
                            if 'current_price' not in df.columns:
                                if 'breakout' in df.columns and df['breakout'].notna().any():
                                    df['current_price'] = df['breakout']
                                elif 'stop_loss' in df.columns and 'risk_amount' in df.columns:
                                    df['current_price'] = df['stop_loss'] + df['risk_amount']
                                elif 'target' in df.columns and 'reward_amount' in df.columns:
                                    df['current_price'] = df['target'] - df['reward_amount']
                                elif 'breakdown_level' in df.columns:
                                    df['current_price'] = df['breakdown_level']
                            if 'volume' not in df.columns and 'volume_ratio' in df.columns:
                                df['volume'] = df['volume_ratio']
                            if 'entry_quality' not in df.columns:
                                df['entry_quality'] = 'N/A'
                            if 'rr_ratio' not in df.columns:
                                df['rr_ratio'] = 0
                            if 'stop_loss' not in df.columns and 'breakdown_level' in df.columns:
                                df['stop_loss'] = df['breakdown_level']
                            if 'target' not in df.columns:
                                df['target'] = 0
                            if 'phase' not in df.columns:
                                df['phase'] = 0
                            # DEBUG
                            st.sidebar.write(f"DEBUG: Loaded {len(df)} rows")
                            st.sidebar.write(f"DEBUG: Signals: {df['signal'].value_counts().to_dict()}")
                            st.sidebar.write(f"DEBUG: Phases: {df['phase'].value_counts().to_dict()}")
                            return df
                except Exception as e:
                    st.sidebar.error(f"Error: {e}")
                    pass
    return None

@st.cache_data(ttl=300)
def fetch_stock_chart(ticker, period="6mo"):
    try:
        df = yf.download(ticker, period=period, interval="1d", progress=False, auto_adjust=True)
        if df.empty: return None
        df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
        for ma in [50, 150, 200]:
            df[f'SMA_{ma}'] = df['Close'].rolling(ma).mean()
        return df
    except:
        return None

def create_chart(df, ticker):
    fig = go.Figure()
    fig.add_trace(go.Candlestick(x=df.index, open=df['Open'], high=df['High'], low=df['Low'], close=df['Close'],
        increasing_line_color='#2ea043', decreasing_line_color='#f85149', name=ticker))
    for ma, color, name in [(50, '#58a6ff', 'SMA 50'), (150, '#a371f7', 'SMA 150'), (200, '#f7816e', 'SMA 200')]:
        fig.add_trace(go.Scatter(x=df.index, y=df[f'SMA_{ma}'], line=dict(color=color, width=1.5), name=name))
    fig.update_layout(template='plotly_dark', paper_bgcolor='#0d1117', plot_bgcolor='#0d1117', font_color='#e6edf3',
        xaxis_rangeslider_visible=False, height=500, margin=dict(l=0, r=0, t=30, b=0),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    return fig

# Sidebar
with st.sidebar:
    st.title("📈 Minervini Screener")
    st.caption("Trend Template Scanner")
    
    # Auto-refresh
    auto_refresh = st.checkbox("🔄 Auto-refresh", value=False)
    refresh_interval = st.selectbox("Interval", [30, 60, 300, 600], index=1, format_func=lambda x: f"{x//60} min" if x >= 60 else f"{x} sec")
    
    if st.button("🔄 Refresh Now", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    
    st.caption(f"Updated: {datetime.now().strftime('%H:%M:%S')}")
    
    # Auto-refresh logic
    if auto_refresh:
        import time
        time.sleep(refresh_interval)
        st.cache_data.clear()
        st.rerun()

# Load data
df = load_latest_scan()

if df is None:
    st.warning("No scan data found. Run `python run_optimized_scan.py` first.")
    st.stop()

# Filter
phase_filter = st.sidebar.multiselect("Phase", [1,2,3,4], default=[1,2,3,4],
    format_func=lambda x: {1:"🟢 Stage 1",2:"🟢 Stage 2",3:"🟡 Stage 3",4:"🔴 Stage 4"}[x])
signal_filter = st.sidebar.multiselect("Signal", sorted(df['signal'].unique()) if 'signal' in df.columns else [],
    default=sorted(df['signal'].unique()) if 'signal' in df.columns else [])

if 'phase' in df.columns and phase_filter:
    df = df[df['phase'].isin(phase_filter)]
if 'signal' in df.columns and signal_filter:
    df = df[df['signal'].isin(signal_filter)]

# Metrics
c1,c2,c3,c4,c5 = st.columns(5)
c1.metric("Total", len(df))
c2.metric("🟢 BUY", len(df[df['signal']=='🟢 BUY']) if 'signal' in df.columns else 0)
c3.metric("🔴 SELL", len(df[df['signal']=='🔴 SELL']) if 'signal' in df.columns else 0)
c4.metric("Avg R/R", f"{df['rr_ratio'].mean():.2f}" if 'rr_ratio' in df.columns else "0")
c5.metric("Avg Score", f"{df['rs_rating'].mean():.0f}" if 'rs_rating' in df.columns else "0")

# Tabs
tab1, tab2, tab3 = st.tabs(["📊 Signals", "📈 Charts", "🎯 Phase Analysis"])

with tab1:
    cols = ['ticker', 'current_price', 'phase', 'score', 'entry_quality', 'stop_loss', 'target', 'rr_ratio', 'signal', 'rs_slope', 'volume_ratio', 'reasons']
    avail = [c for c in cols if c in df.columns]
    st.dataframe(df[avail].style.format({'current_price':'${:.2f}','stop_loss':'${:.2f}','target':'${:.2f}','rr_ratio':'{:.2f}'}), use_container_width=True, height=600)

with tab2:
    tickers = df['ticker'].tolist() if 'ticker' in df.columns else []
    sel = st.selectbox("Ticker", tickers)
    if sel:
        chart_df = fetch_stock_chart(sel)
        if chart_df is not None:
            st.plotly_chart(create_chart(chart_df, sel), use_container_width=True)
        row = df[df['ticker']==sel].iloc[0]
        for k,v in row.items():
            # Skip lists, dicts, and None values
            if isinstance(v, (list, dict)) or v is None:
                continue
            # Format numbers
            if isinstance(v, float):
                st.metric(k, f"{v:.2f}")
            elif isinstance(v, int):
                st.metric(k, v)
            else:
                st.write(f"**{k}**: {v}")

with tab3:
    if 'phase' in df.columns:
        pc = df['phase'].value_counts().sort_index()
        labels = {1:"Stage 1",2:"Stage 2",3:"Stage 3",4:"Stage 4"}
        colors = {1:'#58a6ff',2:'#2ea043',3:'#d29922',4:'#f85149'}
        fig = go.Figure(go.Bar(x=[labels.get(i,str(i)) for i in pc.index], y=pc.values,
            marker_color=[colors.get(i,'#888') for i in pc.index]))
        fig.update_layout(template='plotly_dark', paper_bgcolor='#0d1117', height=400)
        st.plotly_chart(fig, use_container_width=True)
        for p in [2,1,3,4]:
            pdf = df[df['phase']==p]
            if len(pdf)>0:
                with st.expander(f"{labels[p]} ({len(pdf)})", expanded=p==2):
                    st.dataframe(pdf[['ticker','current_price','score','rr_ratio','signal']].head(10))

st.caption("📈 Minervini Screener | Not financial advice")
