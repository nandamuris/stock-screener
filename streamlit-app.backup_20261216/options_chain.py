"""
Options Chain Panel for Nandamuri Alpha Terminal
Greeks, IV, OI, flow data integrated into chart panel
"""
import streamlit as st
import plotly.graph_objects as go
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
import math
from scipy.stats import norm

@dataclass
class OptionContract:
    symbol: str
    strike: float
    expiry: str
    right: str  # 'call' or 'put'
    last_price: float
    bid: float
    ask: float
    volume: int
    open_interest: int
    implied_vol: float
    delta: float
    gamma: float
    theta: float
    vega: float
    rho: float
    last_trade_date: str

@st.cache_data(ttl=300, show_spinner=False)
def fetch_options_chain(ticker: str) -> Dict:
    """Fetch full options chain for a ticker"""
    try:
        t = yf.Ticker(ticker)
        expirations = t.options
        if not expirations:
            return {'error': 'No options available', 'expirations': []}

        # Get current stock price for ATM reference
        hist = t.history(period="1d")
        if hist.empty:
            return {'error': 'No price data', 'expirations': []}
        current_price = float(hist['Close'].iloc[-1])

        chain_data = {}
        for exp in expirations[:8]:  # Limit to first 8 expirations
            try:
                opt = t.option_chain(exp)
                calls = opt.calls
                puts = opt.puts

                # Add computed fields
                for right_name, df in [('call', calls), ('put', puts)]:
                    df['mid'] = (df['bid'] + df['ask']) / 2
                    df['spread'] = df['ask'] - df['bid']
                    df['spread_pct'] = (df['spread'] / df['mid'] * 100).replace([np.inf, -np.inf], 0)
                    df['moneyness'] = (df['strike'] / current_price - 1) * 100
                    # Initialize greeks (yfinance doesn't provide them reliably)
                    for greek in ['delta', 'gamma', 'theta', 'vega']:
                        df[greek] = 0.0

                chain_data[exp] = {
                    'calls': calls,
                    'puts': puts,
                    'current_price': current_price
                }
            except Exception as e:
                print(f"Error fetching {exp}: {e}")

        return {
            'ticker': ticker,
            'current_price': current_price,
            'expirations': list(chain_data.keys()),
            'chain': chain_data
        }
    except Exception as e:
        return {'error': str(e), 'expirations': []}

@st.cache_data(ttl=60, show_spinner=False)
def fetch_option_greeks(ticker: str, expiry: str, strike: float, right: str) -> Dict:
    """Calculate Greeks using Black-Scholes approximation"""
    try:
        t = yf.Ticker(ticker)
        hist = t.history(period="1mo")
        if hist.empty:
            return {}

        current_price = float(hist['Close'].iloc[-1])
        # Estimate IV from ATM options
        chain = t.option_chain(right)
        if right == 'call':
            opt_chain = t.option_chain(right).calls
        else:
            opt_chain = t.option_chain(right).puts

        atm_row = opt_chain.iloc[(opt_chain['strike'] - chain['current_price']).abs().argsort()[:1]]
        iv = float(atm_row['impliedVolatility'].iloc[0]) if not atm_row.empty else 0.3

        # Time to expiry
        exp_date = datetime.strptime(right, '%Y-%m-%d')
        T = (exp_date - datetime.now()).days / 365.0
        if T <= 0:
            return {}

        # Black-Scholes Greeks
        S = chain['current_price']
        K = float(strike)
        r = 0.05  # risk-free rate approximation
        sigma = iv

        d1 = (math.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * math.sqrt(T))
        d2 = d1 - sigma * math.sqrt(T)

        from scipy.stats import norm
        if right == 'call':
            delta = norm.cdf(d1)
            theta = (-S * sigma * norm.pdf(d1) / (2 * math.sqrt(T)) - r * K * math.exp(-r * T) * norm.cdf(d2)) / 365
        else:
            delta = norm.cdf(d1) - 1
            theta = (-S * sigma * norm.pdf(d1) / (2 * math.sqrt(T)) + r * K * math.exp(-r * T) * norm.cdf(-d2)) / 365

        gamma = norm.pdf(d1) / (S * sigma * math.sqrt(T))
        vega = S * norm.pdf(d1) * math.sqrt(T) / 100
        rho = K * T * math.exp(-r * T) * norm.cdf(d2 if right == 'call' else -d2) / 100

        return {
            'delta': round(delta, 4),
            'gamma': round(gamma, 4),
            'theta': round(theta, 4),
            'vega': round(vega, 4),
            'rho': round(rho, 4),
            'iv': round(iv * 100, 1)
        }
    except Exception:
        return {}

def render_options_chain_panel(ticker: str = None):
    """Render options chain panel in chart area"""
    if not ticker:
        st.info("Select a ticker to view options chain")
        return

    st.markdown("### 📊 Options Chain")

    # Fetch chain
    with st.spinner(f"Loading options for {ticker}..."):
        chain_data = fetch_options_chain(ticker)

    if 'error' in chain_data:
        st.error(chain_data['error'])
        return

    if not chain_data.get('expirations'):
        st.warning("No options data available")
        return

    current_price = chain_data['current_price']
    expirations = chain_data['expirations']

    # Expiry selector
    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        selected_exp = st.selectbox(
            "Expiration",
            chain_data['expirations'],
            index=0,
            key=f"opt_exp_{ticker}"
        )
    with col2:
        show_greeks = st.checkbox("Show Greeks", value=True, key=f"show_greeks_{ticker}")
    with col3:
        if st.button("🔄 Refresh", key=f"refresh_opt_{ticker}"):
            st.cache_data.clear()
            st.rerun()

    exp_data = chain_data['chain'].get(selected_exp, {})
    calls = exp_data.get('calls', pd.DataFrame())
    puts = exp_data.get('puts', pd.DataFrame())

    # Days to expiry
    exp_date = datetime.strptime(selected_exp, '%Y-%m-%d')
    days_to_exp = (datetime.strptime(selected_exp, '%Y-%m-%d') - datetime.now()).days

    # Header
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Current Price", f"${current_price:.2f}")
    with col2:
        st.metric("Expiration", f"{selected_exp} ({days_to_exp} days)")
    with col3:
        put_call_ratio = len(puts) / len(calls) if len(calls) > 0 else 0
        st.metric("Put/Call Ratio", f"{put_call_ratio:.2f}")
    with col3:
        total_vol = calls['volume'].sum() + puts['volume'].sum()
        total_oi = calls['openInterest'].sum() + puts['openInterest'].sum()
        st.metric("Total Vol/OI", f"{int(total_vol):,}/{int(total_oi):,}")

    # Strikes filter
    strike_min, strike_max = st.slider(
        "Strike Range (% of spot)",
        -50, 50, (-20, 20),
        key=f"strike_range_{ticker}"
    )
    strike_low = current_price * (1 + strike_min / 100)
    strike_high = current_price * (1 + strike_max / 100)

    # Filter strikes
    calls_filtered = calls[(calls['strike'] >= strike_low) & (calls['strike'] <= strike_high)].copy()
    puts_filtered = puts[(puts['strike'] >= strike_low) & (puts['strike'] <= strike_high)].copy()

    # Display options table
    tab1, tab2 = st.tabs(["📞 Calls", "📉 Puts"])

    with tab1:
        if not calls_filtered.empty:
            display_cols = ['strike', 'lastPrice', 'bid', 'ask', 'volume', 'openInterest', 'impliedVolatility']
            if show_greeks:
                display_cols += ['delta', 'gamma', 'theta', 'vega']

            display_df = calls_filtered[[c for c in display_cols if c in calls_filtered.columns]].copy()
            display_df.columns = [c.replace('impliedVolatility', 'IV').replace('openInterest', 'OI').replace('lastPrice', 'Last').replace('openInterest', 'OI').title() for c in display_df.columns]

            # Format
            for col in display_df.columns:
                if 'Price' in col or 'Bid' in col or 'Ask' in col or 'Strike' in col:
                    display_df[col] = display_df[col].apply(lambda x: f"${x:.2f}" if pd.notna(x) else "—")
                elif col in ['Volume', 'OI']:
                    display_df[col] = display_df[col].apply(lambda x: f"{int(x):,}" if pd.notna(x) else "—")
                elif col == 'IV':
                    display_df[col] = display_df[col].apply(lambda x: f"{x*100:.1f}%" if pd.notna(x) else "—")
                elif col in ['Delta', 'Gamma', 'Vega']:
                    display_df[col] = display_df[col].apply(lambda x: f"{x:.3f}" if pd.notna(x) else "—")
                elif col == 'Theta':
                    display_df[col] = display_df[col].apply(lambda x: f"{x:.4f}" if pd.notna(x) else "—")

            # Highlight ATM
            def highlight_atm(row):
                try:
                    # Handle formatted string or raw float
                    strike_val = row['Strike']
                    if isinstance(strike_val, str):
                        strike_val = float(strike_val.replace('$', '').replace(',', ''))
                    if abs(strike_val - chain_data['current_price']) < (chain_data['current_price'] * 0.01):
                        return ['background-color: rgba(0,212,170,0.15)'] * len(row)
                except:
                    pass
                return [''] * len(row)

            st.dataframe(
                display_df.style.apply(highlight_atm, axis=1),
                width='stretch',
                hide_index=True,
                height=400
            )
        else:
            st.info("No calls in range")

    with tab2:
        if not puts_filtered.empty:
            display_cols = ['strike', 'lastPrice', 'bid', 'ask', 'volume', 'openInterest', 'impliedVolatility']
            if show_greeks:
                display_cols += ['delta', 'gamma', 'theta', 'vega']

            display_df = puts_filtered[[c for c in display_cols if c in puts_filtered.columns]].copy()
            display_df.columns = [c.replace('impliedVolatility', 'IV').replace('openInterest', 'OI').replace('lastPrice', 'Last').replace('openInterest', 'OI').title() for c in display_df.columns]

            for col in display_df.columns:
                if 'Price' in col or 'Bid' in col or 'Ask' in col or 'Strike' in col:
                    display_df[col] = display_df[col].apply(lambda x: f"${x:.2f}" if pd.notna(x) else "—")
                elif col in ['Volume', 'OI']:
                    display_df[col] = display_df[col].apply(lambda x: f"{int(x):,}" if pd.notna(x) else "—")
                elif col == 'IV':
                    display_df[col] = display_df[col].apply(lambda x: f"{x*100:.1f}%" if pd.notna(x) else "—")
                elif col in ['Delta', 'Gamma', 'Vega']:
                    display_df[col] = display_df[col].apply(lambda x: f"{x:.3f}" if pd.notna(x) else "—")
                elif col == 'Theta':
                    display_df[col] = display_df[col].apply(lambda x: f"{x:.4f}" if pd.notna(x) else "—")

            def highlight_atm(row):
                try:
                    strike_val = row['Strike']
                    if isinstance(strike_val, str):
                        strike_val = float(strike_val.replace('$', '').replace(',', ''))
                    if abs(strike_val - chain_data['current_price']) < (chain_data['current_price'] * 0.01):
                        return ['background-color: rgba(255,107,107,0.15)'] * len(row)
                except:
                    pass
                return [''] * len(row)

            st.dataframe(
                display_df.style.apply(highlight_atm, axis=1),
                width='stretch',
                hide_index=True,
                height=400
            )
        else:
            st.info("No puts in range")

    # IV Smile chart
    if not calls.empty and not puts.empty:
        st.markdown("### 📈 IV Smile")
        fig = go.Figure()

        # Calls IV
        calls_iv = calls[['strike', 'impliedVolatility']].dropna()
        if not calls_iv.empty:
            fig.add_trace(go.Scatter(
                x=calls_iv['strike'], y=calls_iv['impliedVolatility'] * 100,
                mode='lines+markers', name='Calls IV',
                line=dict(color='#00d4aa', width=2),
                marker=dict(size=4)
            ))

        # Puts IV
        puts_iv = puts[['strike', 'impliedVolatility']].dropna()
        if not puts_iv.empty:
            fig.add_trace(go.Scatter(
                x=puts_iv['strike'], y=puts_iv['impliedVolatility'] * 100,
                mode='lines+markers', name='Puts IV',
                line=dict(color='#ff6b6b', width=2),
                marker=dict(size=4)
            ))

        # Current price line
        fig.add_vline(x=current_price, line_dash="dash", line_color="var(--t-text-muted)",
                      annotation_text=f"Spot: {current_price:.2f}")

        fig.update_layout(
            template='plotly_dark' if st.session_state.get('theme', 'dark') == 'dark' else 'plotly_white',
            title=f"IV Smile - {selected_exp}",
            xaxis_title="Strike",
            yaxis_title="Implied Volatility (%)",
            height=300,
            paper_bgcolor='var(--t-bg)',
            font=dict(color='var(--t-text-primary)')
        )
        st.plotly_chart(fig, width='stretch', key=f"iv_smile_{ticker}_{selected_exp}")

def render_options_sidebar(ticker: str = None):
    """Render options summary in sidebar"""
    if not ticker:
        return

    st.markdown("---")
    st.markdown("### 📊 Options Summary")

    chain_data = fetch_options_chain(ticker)
    if 'error' in chain_data or not chain_data.get('expirations'):
        st.info("No options data")
        return

    exp = chain_data['expirations'][0]
    exp_data = chain_data['chain'].get(exp, {})
    calls = exp_data.get('calls', pd.DataFrame())
    puts = exp_data.get('puts', pd.DataFrame())

    if calls.empty or puts.empty:
        return

    # Key metrics
    atm_strike = round(chain_data['current_price'])
    atm_call = calls[calls['strike'] == atm_strike]
    atm_put = puts[puts['strike'] == atm_strike]

    col1, col2 = st.columns(2)
    with col1:
        if not atm_call.empty:
            iv = atm_call['impliedVolatility'].iloc[0]
            st.metric("ATM Call IV", f"{iv*100:.1f}%")
    with col2:
        if not atm_put.empty:
            iv = atm_put['impliedVolatility'].iloc[0]
            st.metric("ATM Put IV", f"{iv*100:.1f}%")

    # Put/Call ratio
    pcr = puts['volume'].sum() / calls['volume'].sum() if calls['volume'].sum() > 0 else 0
    st.metric("Put/Call Vol Ratio", f"{pcr:.2f}")

    # Max pain (strike with max OI * abs)
    combined = pd.concat([calls[['strike', 'openInterest']].assign(type='call'),
                          puts[['strike', 'openInterest']].assign(type='put')])
    if not combined.empty:
        max_pain = combined.groupby('strike')['openInterest'].sum().idxmax()
        st.metric("Max Pain", f"${max_pain:.0f}")