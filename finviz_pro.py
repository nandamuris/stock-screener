import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import yfinance as yf
from pathlib import Path
import json

# Setup page
st.set_page_config(page_title="Finviz Pro Screener", layout="wide", initial_sidebar_state="collapsed")

# Professional Dark Theme CSS
st.markdown("""
<style>
    .stApp { background-color: #0d1117; color: #e6edf3; }
    [data-testid="metric-container"] { 
        background-color: #161b22; 
        border: 1px solid #30363d; 
        border-radius: 8px; 
        padding: 10px; 
    }
    .stDataFrame { border: 1px solid #30363d; border-radius: 8px; }
    h1, h2, h3 { color: #f0f6fc !important; margin-bottom: 0.5rem !important; }
    .filter-container { background-color: #161b22; padding: 15px; border-radius: 8px; border: 1px solid #30363d; margin-bottom: 20px; }
</style>
""", unsafe_allow_html=True)

@st.cache_data(ttl=60)
def load_and_merge_data():
    # 1. Load the Full Universe (all S&P stocks)
    csv_path = Path('data/daily_scans/latest_full_universe.csv')
    if not csv_path.exists():
        return None
    
    df = pd.read_csv(csv_path)
    
    # Ensure signal column based on scan flags
    df['signal'] = '🟡 HOLD'
    if 'sell_signal' in df.columns:
        df.loc[df['sell_signal'].astype(str).str.lower() == 'true', 'signal'] = '🔴 SELL'
    if 'buy_signal' in df.columns:
        df.loc[df['buy_signal'].astype(str).str.lower() == 'true', 'signal'] = '🟢 BUY'
    
    # Set display score
    df['display_score'] = 0
    if 'buy_score' in df.columns:
        df['display_score'] = df['buy_score'].fillna(0)
    if 'sell_score' in df.columns:
        df.loc[df['signal'] == '🔴 SELL', 'display_score'] = df['sell_score']

    # 2. Merge details from JSON (Reasons, Stop Loss, Target)
    json_path = Path('data/daily_scans/latest.json')
    if json_path.exists():
        with open(json_path) as f:
            d = json.load(f)
        
        # Create mapping dicts for efficiency
        reasons_map = {}
        sl_map = {}
        tg_map = {}
        rr_map = {}
        quality_map = {}
        
        # Pull from buys
        for b in d.get('buys', []):
            ticker = b['ticker']
            reasons_map[ticker] = " • ".join(b.get('reasons', []))
            sl_map[ticker] = b.get('stop_loss')
            tg_map[ticker] = b.get('target')
            rr_map[ticker] = b.get('rr_ratio')
            quality_map[ticker] = b.get('entry_quality')
            
        # Pull from sells
        for s in d.get('sells', []):
            ticker = s['ticker']
            reasons_map[ticker] = f"Severity: {s.get('severity', 'N/A')} • Breakdown: ${s.get('breakdown_level', 0):.2f}"
            quality_map[ticker] = s.get('severity', '').capitalize()

        # Apply maps to dataframe
        df['reasons'] = df['ticker'].map(reasons_map).fillna('')
        df['stop_loss'] = df['ticker'].map(sl_map)
        df['target'] = df['ticker'].map(tg_map)
        df['rr_ratio'] = df['ticker'].map(rr_map)
        df['entry_quality'] = df['ticker'].map(quality_map).fillna('N/A')

    return df

df = load_and_merge_data()

if df is None:
    st.error("No universe data found. Please run the scanner first: `python run_optimized_scan.py`")
    st.stop()

# Header
st.title("📊 Professional Stock Screener")

# Top Grid Filters (Finviz Style)
with st.container():
    st.markdown('<div class="filter-container">', unsafe_allow_html=True)
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        sig_filter = st.multiselect("Signal Type", ['🟢 BUY', '🔴 SELL', '🟡 HOLD'], default=['🟢 BUY', '🔴 SELL', '🟡 HOLD'])
    with c2:
        phase_filter = st.multiselect("Market Phase", [1, 2, 3, 4], default=[1, 2, 3, 4], format_func=lambda x: {1:"1: Base", 2:"2: Uptrend", 3:"3: Top", 4:"4: Decline"}[x])
    with c3:
        price_range = st.slider("Price Range ($)", 0, 3000, (0, 3000))
    with c4:
        min_score = st.slider("Min Signal Score", 0, 150, 0)
    with c5:
        if st.button("🔄 Refresh Data", use_container_width=True):
            st.cache_data.clear()
            st.rerun()
    st.markdown('</div>', unsafe_allow_html=True)

# Apply logical filtering
mask = df['signal'].isin(sig_filter)
if 'phase' in df.columns:
    mask &= df['phase'].isin(phase_filter)
if 'current_price' in df.columns:
    mask &= (df['current_price'].fillna(0) >= price_range[0]) & (df['current_price'].fillna(0) <= price_range[1])
mask &= (df['display_score'] >= min_score)

df_filt = df[mask].sort_values('display_score', ascending=False)

# Quick Metrics Row
m1, m2, m3, m4 = st.columns(4)
m1.metric("Universe", f"{len(df)} Stocks")
m2.metric("🟢 BUY", len(df[df['signal'] == '🟢 BUY']))
m3.metric("🔴 SELL", len(df[df['signal'] == '🔴 SELL']))
m4.metric("Filtered Result", len(df_filt))

# Content Tabs
tab1, tab2 = st.tabs(["📋 Watchlist Table", "📈 Charts & News"])

with tab1:
    # Formatted column list for the professional look
    cols = ['ticker', 'current_price', 'phase', 'display_score', 'signal', 'reasons', 'rs_slope', 'volume_ratio', 'stop_loss', 'target', 'rr_ratio']
    avail = [c for c in cols if c in df_filt.columns]
    
    def style_signal(val):
        if 'BUY' in str(val): return 'background-color: #1a3a2e; color: #2ea043; font-weight: bold'
        if 'SELL' in str(val): return 'background-color: #3a1a1a; color: #f85149; font-weight: bold'
        if 'HOLD' in str(val): return 'color: #8b949e'
        return ''

    # Handle pandas styling (map vs applymap based on version)
    styler = df_filt[avail].style
    try:
        styler = styler.map(style_signal, subset=['signal'])
    except:
        styler = styler.applymap(style_signal, subset=['signal'])
        
    st.dataframe(styler.format({'current_price': '${:.2f}', 'stop_loss': '${:.2f}', 'target': '${:.2f}', 'rr_ratio': '{:.2f}'}), 
                 use_container_width=True, height=800, hide_index=True)

with tab2:
    ticker = st.selectbox("Select Ticker to Analyze", df_filt['ticker'].unique())
    if ticker:
        col_c, col_n = st.columns([2, 1])
        with col_c:
            # Chart
            hist = yf.download(ticker, period='1y', interval='1d', progress=False)
            fig = go.Figure(data=[go.Candlestick(x=hist.index, open=hist['Open'], high=hist['High'], low=hist['Low'], close=hist['Close'])])
            fig.update_layout(template='plotly_dark', title=f"{ticker} - 1 Year History", height=550, xaxis_rangeslider_visible=False)
            st.plotly_chart(fig, use_container_width=True)
        with col_n:
            st.subheader(f"Latest {ticker} News")
            try:
                for item in yf.Ticker(ticker).news[:8]:
                    st.markdown(f"- [{item['title']}]({item['link']})")
            except:
                st.info("No live news available for this ticker.")

st.caption("📈 Pro Stock Screener | Powered by Minervini Trend Template & yfinance")
