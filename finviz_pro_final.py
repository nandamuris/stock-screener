import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import yfinance as yf
from pathlib import Path
import json

st.set_page_config(page_title="Finviz Pro Scanner", layout="wide")
st.markdown("<style>.stApp {background-color:#0d1117; color:#e6edf3} [data-testid='metric-container'] {background-color: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 10px;}</style>", unsafe_allow_html=True)

@st.cache_data(ttl=60)
def load_all_data():
    csv_path = Path('data/daily_scans/latest_full_universe.csv')
    if not csv_path.exists(): return None
    df = pd.read_csv(csv_path)

    # Signal categorization
    df['signal'] = '🟡 HOLD'
    if 'buy_signal' in df.columns:
        df.loc[df['buy_signal'].astype(str).str.lower() == 'true', 'signal'] = '🟢 BUY'
    if 'sell_signal' in df.columns:
        df.loc[df['sell_signal'].astype(str).str.lower() == 'true', 'signal'] = '🔴 SELL'

    # Unified Score
    df['score'] = 0.0
    if 'buy_score' in df.columns: df['score'] = df['buy_score'].fillna(0)
    if 'sell_score' in df.columns: df.loc[df['signal'] == '🔴 SELL', 'score'] = df['sell_score']

    # Merge JSON details (reasons, stop loss, targets)
    json_path = Path('data/daily_scans/latest.json')
    if json_path.exists():
        with open(json_path) as f:
            d = json.load(f)
        reasons_map = {b['ticker']: " • ".join(b.get('reasons', [])) for b in d.get('buys', [])}
        reasons_map.update({s['ticker']: f"Severity: {s.get('severity')} - Breakdown: {s.get('breakdown_level')}" for s in d.get('sells', [])})
        df['reasons'] = df['ticker'].map(reasons_map).fillna('')
        df['stop_loss'] = df['ticker'].map({b['ticker']: b.get('stop_loss') for b in d.get('buys', [])})
        df['target'] = df['ticker'].map({b['ticker']: b.get('target') for b in d.get('buys', [])})
        df['rr_ratio'] = df['ticker'].map({b['ticker']: b.get('rr_ratio') for b in d.get('buys', [])})

    return df

df = load_all_data()
if df is None:
    st.error("No universe data. Run: python run_optimized_scan.py")
    st.stop()

st.title("🚀 Institutional Stock Scanner")

# Top Filters
c1, c2, c3, c4 = st.columns(4)
with c1: sig_filt = st.multiselect("Signal", ['🟢 BUY','🔴 SELL','🟡 HOLD'], default=['🟢 BUY','🔴 SELL','🟡 HOLD'])
with c2: phase_filter = st.multiselect("Phase", [1,2,3,4], default=[1,2,3,4], format_func=lambda x: {1:"Base",2:"Uptrend",3:"Top",4:"Decline"}[x])
with c3: price_range = st.slider("Price ($)", 0, 3000, (0, 3000))
with c4:
    if st.button("🔄 Refresh Data"): st.cache_data.clear(); st.rerun()

mask = df['signal'].isin(sig_filt)
if 'phase' in df.columns: mask &= df['phase'].isin(phase_filter)
if 'current_price' in df.columns:
    mask &= (df['current_price'].fillna(0) >= price_range[0]) & (df['current_price'].fillna(0) <= price_range[1])
df_filt = df[mask].sort_values('score', ascending=False)

# Metrics
m1,m2,m3,m4 = st.columns(4)
m1.metric("Total Universe", len(df))
m2.metric("🟢 BUY Signals", int((df['signal']=='🟢 BUY').sum()))
m3.metric("🔴 SELL Signals", int((df['signal']=='🔴 SELL').sum()))
m4.metric("Filtered", len(df_filt))

# Compact Market Heatmap on Main Page
with st.expander("🗺 Market Heatmap (S&P 500 Depth)", expanded=True):
    treemap_df = df_filt.copy()
    treemap_df['chg'] = pd.to_numeric(treemap_df.get('price_vs_sma50_pct', 0), errors='coerce').fillna(0)
    fig = px.treemap(treemap_df, path=['ticker'], values='current_price', color='chg',
                     color_continuous_scale='RdYlGn', title="")
    fig.update_layout(template='plotly_dark', height=320, margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig, width='stretch')

# Tabs
tab1, tab2 = st.tabs(["📋 Watchlist", "📈 Charts & News"])

with tab1:
    cols = ['ticker', 'signal', 'current_price', 'stop_loss', 'target', 'rr_ratio', 'score', 'reasons']
    avail = [c for c in cols if c in df_filt.columns]

    def style_signal(val):
        if 'BUY' in str(val): return 'background:#123524; color:#3fb950; font-weight:600'
        if 'SELL' in str(val): return 'background:#3d1418; color:#f85149; font-weight:600'
        return 'color:#d29922'

    st.dataframe(df_filt[avail].style.map(style_signal, subset=['signal']).format({
        'current_price': '${:.2f}',
        'stop_loss': '${:.2f}',
        'target': '${:.2f}',
        'rr_ratio': '{:.2f}:1'
    }, na_rep="-"), width='stretch', height=600, hide_index=True)

with tab2:
    ticker = st.selectbox("Select Ticker", df_filt['ticker'].unique(), key="chart_ticker")
    if ticker:
        cA, cB = st.columns([2, 1])
        with cA:
            # Strategy selector
            strategy = st.selectbox(
                "Strategy Horizon",
                ["Day Trading (Minutes-Hours)", "Swing Trading (Days-Weeks)", "Long-Term Investing (Months-Years)"],
                index=0,
                key="strat_horizon"
            )

            # Strategy-specific timeframe and MA settings
            if "Day Trading" in strategy:
                intervals = ["1m", "5m", "15m", "1h"]
                ma_settings = [(9, 'blue'), (20, 'cyan')]
                default_interval = "5m"
            elif "Swing Trading" in strategy:
                intervals = ["15m", "1h", "1d"]
                ma_settings = [(20, 'blue'), (50, 'gold')]
                default_interval = "1d"
            else:
                intervals = ["1d", "1wk", "1mo"]
                ma_settings = [(50, 'blue'), (200, 'red')]
                default_interval = "1wk"

            interval = st.selectbox("Interval", intervals, index=intervals.index(default_interval) if default_interval in intervals else 0, key="chart_interval")
            period_map = {"1m":"1d","5m":"5d","15m":"5d","1h":"1mo","1d":"6mo","1wk":"2y","1mo":"5y"}
            period = period_map.get(interval, "1mo")

            indicators = st.multiselect("Chart Overlays / Subplots", ["Volume", "RSI", "MACD", "Bollinger Bands", "VWAP"], default=["Volume", "RSI", "VWAP"], key="chart_indicators")

            # Fetch data
            hist = yf.download(ticker, period=period, interval=interval, progress=False, auto_adjust=True)
            if not hist.empty:
                if isinstance(hist.columns, pd.MultiIndex):
                    hist.columns = hist.columns.get_level_values(0)

                # Determine subplots needed
                has_rsi = "RSI" in indicators
                has_macd = "MACD" in indicators
                has_vol = "Volume" in indicators

                # Create Subplots
                rows = 1 + int(has_vol) + int(has_rsi) + int(has_macd)
                row_heights = [0.5] + [0.15] * (rows - 1)

                from plotly.subplots import make_subplots
                fig_c = make_subplots(rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=row_heights)

                # 1. Main Candlestick
                fig_c.add_trace(go.Candlestick(
                    x=hist.index, open=hist['Open'], high=hist['High'], low=hist['Low'], close=hist['Close'],
                    name='Price'
                ), row=1, col=1)

                # Add Buy/Sell Signal Callout
                row_data = df_filt[df_filt['ticker'] == ticker]
                if not row_data.empty:
                    signal = row_data.iloc[0].get('signal')
                    if signal == '🟢 BUY':
                        fig_c.add_annotation(x=hist.index[-1], y=hist['Close'].iloc[-1], text="BUY", showarrow=True, arrowhead=1, bgcolor="green", font=dict(color="white"), row=1, col=1)
                    elif signal == '🔴 SELL':
                        fig_c.add_annotation(x=hist.index[-1], y=hist['Close'].iloc[-1], text="SELL", showarrow=True, arrowhead=1, bgcolor="red", font=dict(color="white"), row=1, col=1)

                # Calculate Buy/Sell Crossover Signals on Historical Data
                if len(hist) > 20:
                    fast_ma = hist['Close'].ewm(span=9, adjust=False).mean() if "Day Trading" in strategy else hist['Close'].rolling(20).mean()
                    slow_ma = hist['Close'].ewm(span=21, adjust=False).mean() if "Day Trading" in strategy else hist['Close'].rolling(50).mean()
                    cross_up = (fast_ma > slow_ma) & (fast_ma.shift(1) <= slow_ma.shift(1))
                    cross_down = (fast_ma < slow_ma) & (fast_ma.shift(1) >= slow_ma.shift(1))

                    buys = hist[cross_up]
                    sells = hist[cross_down]

                    if not buys.empty:
                        fig_c.add_trace(go.Scatter(x=buys.index, y=buys['Low'], mode='markers', name='Buy Signal', marker=dict(color='limegreen', size=10, symbol='triangle-up')), row=1, col=1)
                    if not sells.empty:
                        fig_c.add_trace(go.Scatter(x=sells.index, y=sells['High'], mode='markers', name='Sell Signal', marker=dict(color='crimson', size=10, symbol='triangle-down')), row=1, col=1)

                # Moving Averages
                for m, color in ma_settings:
                    if len(hist) >= m:
                        ma_vals = hist['Close'].ewm(span=m, adjust=False).mean() if "Day Trading" in strategy else hist['Close'].rolling(m).mean()
                        fig_c.add_trace(go.Scatter(x=hist.index, y=ma_vals, name=f'MA{m}', line=dict(color=color, width=1.5)), row=1, col=1)

                # VWAP
                if "VWAP" in indicators and 'Volume' in hist.columns:
                    vwap = (hist['Volume'] * (hist['High'] + hist['Low'] + hist['Close']) / 3).cumsum() / hist['Volume'].cumsum()
                    fig_c.add_trace(go.Scatter(x=hist.index, y=vwap, name='VWAP', line=dict(color='cyan', width=1.5, dash='dash')), row=1, col=1)

                # Bollinger Bands
                if "Bollinger Bands" in indicators:
                    sma = hist['Close'].rolling(20).mean()
                    std = hist['Close'].rolling(20).std()
                    fig_c.add_trace(go.Scatter(x=hist.index, y=sma + 2*std, name='BB Upper', line=dict(color='gray', width=1)), row=1, col=1)
                    fig_c.add_trace(go.Scatter(x=hist.index, y=sma - 2*std, name='BB Lower', line=dict(color='gray', width=1), fill='tonexty', fillcolor='rgba(128,128,128,0.1)'), row=1, col=1)

                current_row = 2

                # Volume Subplot
                if has_vol:
                    colors = ['crimson' if o > c else 'limegreen' for o, c in zip(hist['Open'], hist['Close'])]
                    fig_c.add_trace(go.Bar(x=hist.index, y=hist['Volume'], name='Volume', marker_color=colors), row=current_row, col=1)
                    current_row += 1

                # RSI Subplot
                if has_rsi:
                    delta = hist['Close'].diff()
                    gain = (delta.where(delta > 0, 0)).rolling(14).mean()
                    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
                    rs = gain / loss
                    rsi = 100 - (100 / (1 + rs))
                    fig_c.add_trace(go.Scatter(x=hist.index, y=rsi, name='RSI', line=dict(color='purple', width=1.5)), row=current_row, col=1)
                    fig_c.add_hline(y=70, line_dash="dot", line_color="red", row=current_row, col=1)
                    fig_c.add_hline(y=30, line_dash="dot", line_color="green", row=current_row, col=1)
                    current_row += 1

                # MACD Subplot
                if has_macd:
                    exp1 = hist['Close'].ewm(span=12, adjust=False).mean()
                    exp2 = hist['Close'].ewm(span=26, adjust=False).mean()
                    macd = exp1 - exp2
                    signal_macd = macd.ewm(span=9, adjust=False).mean()
                    hist_macd = macd - signal_macd
                    fig_c.add_trace(go.Scatter(x=hist.index, y=macd, name='MACD', line=dict(color='blue', width=1)), row=current_row, col=1)
                    fig_c.add_trace(go.Scatter(x=hist.index, y=signal_macd, name='Signal', line=dict(color='orange', width=1)), row=current_row, col=1)
                    fig_c.add_trace(go.Bar(x=hist.index, y=hist_macd, name='Hist'), row=current_row, col=1)

                fig_c.update_layout(
                    template='plotly_dark',
                    title=f"{ticker} - {strategy} ({interval})",
                    height=750,
                    xaxis_rangeslider_visible=True,
                    xaxis=dict(showgrid=True, gridcolor='#30363d', zeroline=False),
                    yaxis=dict(showgrid=True, gridcolor='#30363d', zeroline=False),
                    hovermode='x unified',
                    dragmode='pan',
                    margin=dict(l=0, r=50, t=50, b=0)
                )
                st.plotly_chart(fig_c, use_container_width=True)
            else:
                st.warning("No price data available for selected timeframe.")

        with cB:
            st.subheader(f"Latest {ticker} News")
            try:
                for item in yf.Ticker(ticker).news[:8]:
                    title = item.get('title') or item.get('content', {}).get('title', '')
                    link = item.get('link') or item.get('content', {}).get('canonical', {}).get('url', '#')
                    if title: st.write(f"- [{title}]({link})")
            except Exception as e:
                st.info(f"Could not load news: {e}")

st.caption("📈 Pro Stock Scanner | Created for srinivasnandamuri")
