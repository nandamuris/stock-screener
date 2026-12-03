import streamlit as st
import pandas as pd
import yfinance as yf
from pathlib import Path

st.set_page_config(page_title="Finviz Screener", layout="wide", initial_sidebar_state="collapsed")
st.markdown("<style>html,body,.stApp{background:#1c1c1e;color:#e6edf3} table.dataframe{border:1px solid #444}</style>", unsafe_allow_html=True)
st.title("📊 Finviz-Style Stock Screener")

@st.cache_data(ttl=300)
def load_universe():
    csv_path = Path('data/daily_scans/latest_full_universe.csv')
    if csv_path.exists():
        return pd.read_csv(csv_path)
    return None

df = load_universe()
if df is None:
    st.error("No data. Run scan first.")
    st.stop()

# Finviz top filters (always visible)
st.markdown("### Filters")
col1,col2,col3,col4,col5,col6 = st.columns(6)
with col1: price = st.slider("Price",0,500, (50,500))
with col2: signal = st.multiselect("Signal",["🟢 Buy","🔴 Sell","🟡 Hold"],default=["🟢 Buy","🔴 Sell"])
with col3: phase = st.multiselect("Phase",["2 Uptrend","4 Decline","1 Base","3 Top"],default=["2 Uptrend","4 Decline"])
with col4: rsg = st.slider("RS >=",0,100,70)
with col5: score = st.slider("Score >=",0,150,80)
with col6: if st.button("🔍 Scan"): st.cache_data.clear()

# Apply filters
if 'current_price' in df.columns: df = df[(df.current_price>=price[0]) & (df.current_price<=price[1])]
if 'signal' in df.columns: df = df[df.signal.isin(signal)]
if 'phase' in df.columns: df = df[df.phase.isin([1,2,3,4])]
if 'rs_slope' in df.columns: df = df[df.rs_slope >= rsg]
if 'score' in df.columns: df = df[df.score >= score]

# Finviz-style results table
st.markdown("---")
cols = ['ticker','current_price','phase','score','entry_quality','stop_loss','rr_ratio','signal','rs_slope','volume_ratio']
avail = [c for c in cols if c in df.columns]
st.dataframe(df[avail], use_container_width=True, height=700)
