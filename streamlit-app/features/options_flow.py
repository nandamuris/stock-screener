"""
Options Flow / Unusual Activity Panel
======================================
Unusual call/put volume for READY tickers,
Gamma exposure / dealer positioning for key levels,
Put/call skew for earnings plays.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf


@st.cache_data(ttl=300)
def fetch_options_chain(ticker: str) -> Optional[pd.DataFrame]:
    """Fetch options chain for a ticker."""
    try:
        t = yf.Ticker(ticker)
        exps = t.options
        if not exps:
            return None

        # Get nearest 3 expirations
        today = datetime.now().date()
        valid_exps = [e for e in exps if datetime.strptime(e, "%Y-%m-%d").date() >= today]
        valid_exps = sorted(valid_exps)[:3]

        all_chains = []
        for exp in valid_exps:
            try:
                chain = t.option_chain(exp)
                calls = chain.calls.copy()
                puts = chain.puts.copy()
                calls["type"] = "call"
                puts["type"] = "put"
                calls["expiration"] = exp
                puts["expiration"] = exp
                all_chains.append(calls)
                all_chains.append(puts)
            except Exception:
                continue

        if all_chains:
            return pd.concat(all_chains, ignore_index=True)
    except Exception:
        pass
    return None


@st.cache_data(ttl=300)
def fetch_unusual_activity(tickers: List[str], min_oi_ratio: float = 2.0,
                           min_volume: int = 500) -> pd.DataFrame:
    """Detect unusual options activity for a list of tickers."""
    unusual = []

    for ticker in tickers:
        try:
            chain = fetch_options_chain(ticker)
            if chain is None or chain.empty:
                continue

            # Calculate unusual metrics
            chain["oi_change"] = chain.get("openInterest", 0) - chain.get("openInterest", 0).shift(1)
            chain["volume_oi_ratio"] = chain["volume"] / chain["openInterest"].replace(0, np.nan)
            chain["iv_rank"] = (chain["impliedVolatility"] - chain["impliedVolatility"].min()) / \
                              (chain["impliedVolatility"].max() - chain["impliedVolatility"].min())

            # Filter unusual
            unusual_candidates = chain[
                (chain["volume"] >= min_volume) &
                (chain["volume_oi_ratio"] >= min_oi_ratio) &
                (chain["openInterest"] > 0)
            ].copy()

            for _, row in unusual_candidates.iterrows():
                unusual.append({
                    "ticker": row.get("contractSymbol", "")[:row.get("contractSymbol", "").find(str(row.get("strike", "")))] if "contractSymbol" in row else "",
                    "expiration": row.get("expiration", ""),
                    "strike": row.get("strike", 0),
                    "type": row.get("type", ""),
                    "volume": int(row.get("volume", 0)),
                    "openInterest": int(row.get("openInterest", 0)),
                    "vol_oi_ratio": row.get("volume_oi_ratio", 0),
                    "iv": row.get("impliedVolatility", 0),
                    "lastPrice": row.get("lastPrice", 0),
                    "bid": row.get("bid", 0),
                    "ask": row.get("ask", 0),
                    "delta": row.get("delta", 0) if "delta" in row else None
                })
        except Exception:
            continue

    return pd.DataFrame(unusual)


def calculate_gamma_exposure(ticker: str, spot_price: float) -> Dict:
    """Calculate gamma exposure (GEX) for key strikes."""
    try:
        chain = fetch_options_chain(ticker)
        if chain is None or chain.empty:
            return {}

        # Simplified GEX calculation
        # GEX = sum(gamma * open_interest * 100 * spot_price) for each strike
        chain = chain.copy()
        chain["gamma_exposure"] = chain.get("gamma", 0) * chain.get("openInterest", 0) * 100 * chain.get("underlyingPrice", 0)

        # Aggregate by strike
        gex_by_strike = chain.groupby("strike")["gamma_exposure"].sum()

        # Total GEX
        total_gex = gex_by_strike.sum()

        # Find zero gamma level
        calls_gex = gex_by_strike[gex_by_strike > 0].sum() if (gex_by_strike > 0).any() else 0
        puts_gex = gex_by_strike[gex_by_strike < 0].sum() if (gex_by_strike < 0).any() else 0
        net_gex = calls_gex + puts_gex

        return {
            "total_gex": net_gex,
            "calls_gex": calls_gex,
            "puts_gex": puts_gex,
            "gex_by_strike": gex_by_strike.to_dict(),
            "zero_gamma": spot_price  # Simplified
        }
    except Exception:
        return {}


def calculate_put_call_skew(ticker: str) -> Dict:
    """Calculate put/call skew for earnings plays."""
    try:
        chain = fetch_options_chain(ticker)
        if chain is None or chain.empty:
            return {}

        # Get ATM IV for calls and puts
        spot = None
        try:
            hist = yf.download(ticker, period="1d", progress=False)
            if not hist.empty:
                spot = float(hist["Close"].iloc[-1])
        except Exception:
            pass

        if not spot:
            return {}

        # Find ATM strikes
        chain["strike_dist"] = abs(chain["strike"] - spot)
        atm_calls = chain[(chain["type"] == "call") & (chain["strike_dist"] < spot * 0.05)]
        atm_puts = chain[(chain["type"] == "put") & (chain["strike_dist"] < spot * 0.05)]

        call_iv = atm_calls["impliedVolatility"].mean() if not atm_calls.empty else 0
        put_iv = atm_puts["impliedVolatility"].mean() if not atm_puts.empty else 0

        skew = put_iv - call_iv

        return {
            "spot": spot,
            "atm_call_iv": call_iv,
            "atm_put_iv": put_iv,
            "skew": skew,
            "skew_pct": (skew / call_iv * 100) if call_iv > 0 else 0
        }
    except Exception:
        return {}


def render_options_flow(T: Dict):
    """Render the Options Flow panel."""
    st.markdown("### 📊 Options Flow & Unusual Activity")

    tab_unusual, tab_gex, tab_skew, tab_chain = st.tabs([
        "🚨 Unusual Activity", "🎯 Gamma Exposure", "📊 Put/Call Skew", "📋 Option Chain"
    ])

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        ticker = st.text_input("Ticker", value="SPY", key="opt_ticker").upper()
    with c2:
        min_oi = st.number_input("Min Vol/OI Ratio", 1.0, 10.0, 2.0, 0.5)
    with c3:
        min_vol = st.number_input("Min Volume", 100, 5000, 500, 100)
    with c4:
        if st.button("🔄 Refresh", key="opt_refresh"):
            st.cache_data.clear()
            st.rerun()

    with tab_unusual:
        st.markdown("#### 🚨 Unusual Options Activity")
        st.caption("Filters: Volume/OI ratio ≥ threshold, Volume ≥ threshold")

        # Single ticker
        col_t1, col_t2 = st.columns([1, 3])
        with col_t1:
            scan_ticker = st.text_input("Scan Ticker", value=ticker, key="unusual_ticker")
        with col_t2:
            if st.button("Scan Unusual", key="scan_unusual"):
                with st.spinner(f"Scanning {scan_ticker}..."):
                    chain = fetch_options_chain(scan_ticker)
                    if chain is not None and not chain.empty:
                        chain["volume_oi_ratio"] = chain["volume"] / chain["openInterest"].replace(0, np.nan)
                        unusual = chain[
                            (chain["volume"] >= min_vol) &
                            (chain["volume"] / chain["openInterest"].replace(0, np.nan) >= min_oi) &
                            (chain["openInterest"] > 0)
                        ].copy()
                        st.session_state["unusual_results"] = unusual
                    else:
                        st.session_state["unusual_results"] = pd.DataFrame()

        unusual = st.session_state.get("unusual_results", pd.DataFrame())
        if not unusual.empty:
            display_cols = ["contractSymbol", "expiration", "strike", "type", "volume", "openInterest", "volume_oi_ratio", "impliedVolatility", "lastPrice"]
            available = [c for c in display_cols if c in unusual.columns]
            st.dataframe(
                unusual[available].sort_values("volume", ascending=False).head(50),
                use_container_width=True, hide_index=True,
                column_config={
                    "volume": st.column_config.NumberColumn("Vol", format="%,d"),
                    "openInterest": st.column_config.NumberColumn("OI", format="%,d"),
                    "volume_oi_ratio": st.column_config.NumberColumn("Vol/OI", format="%.2f"),
                    "impliedVolatility": st.column_config.NumberColumn("IV", format="%.1%"),
                }
            )
        else:
            st.info("No unusual activity found for current filters")

    with tab_gex:
        st.markdown("#### 🎯 Gamma Exposure (GEX)")
        st.caption("Net gamma exposure by strike. Positive = dealers long gamma (stabilizing), Negative = dealers short gamma (destabilizing)")

        if st.button("Calculate GEX", key="calc_gex"):
            with st.spinner(f"Calculating GEX for {ticker}..."):
                # Get spot price
                try:
                    hist = yf.download(ticker, period="1d", progress=False)
                    spot = float(hist["Close"].iloc[-1]) if not hist.empty else 0
                except Exception:
                    spot = 0

                gex_data = calculate_gamma_exposure(ticker, spot)
                st.session_state["gex_data"] = gex_data

        gex = st.session_state.get("gex_data", {})
        if gex:
            m1, m2, m3 = st.columns(3)
            with m1:
                st.metric("Total GEX", f"${gex.get('total_gex', 0):,.0f}")
            with m2:
                st.metric("Calls GEX", f"${gex.get('calls_gex', 0):,.0f}")
            with m3:
                st.metric("Puts GEX", f"${gex.get('puts_gex', 0):,.0f}")

            gex_by_strike = gex.get("gex_by_strike", {})
            if gex_by_strike:
                strikes = sorted(gex_by_strike.keys())
                values = [gex_by_strike[s] for s in strikes]

                fig = go.Figure()
                colors = ["#F85149" if v < 0 else "#3FB950" for v in values]
                fig.add_trace(go.Bar(
                    x=strikes, y=values, marker_color=colors,
                    name="GEX"
                ))
                fig.update_layout(
                    height=400, template="plotly_dark",
                    xaxis_title="Strike", yaxis_title="Gamma Exposure ($)",
                    title="Gamma Exposure by Strike"
                )
                st.plotly_chart(fig, use_container_width=True)

    with tab_skew:
        st.markdown("#### 📊 Put/Call Skew")
        st.caption("Positive skew = puts more expensive (fear/hedging), Negative = calls more expensive (speculation)")

        if st.button("Calculate Skew", key="calc_skew"):
            with st.spinner(f"Calculating skew for {ticker}..."):
                skew_data = calculate_put_call_skew(ticker)
                st.session_state["skew_data"] = skew_data

        skew = st.session_state.get("skew_data", {})
        if skew:
            c1, c2, c3, c4 = st.columns(4)
            with c1:
                st.metric("Spot", f"${skew.get('spot', 0):.2f}")
            with c2:
                st.metric("Call IV", f"{skew.get('atm_call_iv', 0):.1%}")
            with c3:
                st.metric("Put IV", f"{skew.get('atm_put_iv', 0):.1%}")
            with c4:
                skew_val = skew.get("skew", 0)
                color = "🔴" if skew_val > 0.05 else ("🟡" if skew_val > 0 else "🟢")
                st.metric("Skew (Put-Call)", f"{skew_val:+.1%}", f"{color}")

            st.markdown("**Interpretation:**")
            if skew.get("skew", 0) > 0.03:
                st.warning("🔴 High positive skew: Puts expensive → market fear / downside hedging")
            elif skew.get("skew", 0) < -0.03:
                st.success("🟢 Negative skew: Calls expensive → bullish speculation")
            else:
                st.info("🟡 Near-zero skew: Balanced options pricing")

    with tab_chain:
        st.markdown("#### 📋 Full Option Chain")
        if st.button("Load Chain", key="load_chain"):
            chain = fetch_options_chain(ticker)
            st.session_state["full_chain"] = chain

        chain = st.session_state.get("full_chain")
        if chain is not None and not chain.empty:
            # Filter controls
            c1, c2, c3 = st.columns(3)
            with c1:
                exp_filter = st.selectbox("Expiration", ["All"] + sorted(chain["expiration"].unique().tolist()), key="chain_exp")
            with c2:
                type_filter = st.selectbox("Type", ["All", "call", "put"], key="chain_type")
            with c3:
                strike_range = st.slider("Strike Range % from Spot", 0, 50, 10, key="chain_range")

            filtered = chain.copy()
            if exp_filter != "All":
                filtered = filtered[filtered["expiration"] == exp_filter]
            if type_filter != "All":
                filtered = filtered[filtered["type"] == type_filter]

            # Get spot for strike range
            try:
                hist = yf.download(ticker, period="1d", progress=False)
                if not hist.empty:
                    spot = float(hist["Close"].iloc[-1])
                    if strike_range > 0:
                        filtered = filtered[
                            (filtered["strike"] >= spot * (1 - strike_range/100)) &
                            (filtered["strike"] <= spot * (1 + strike_range/100))
                        ]
            except Exception:
                pass

            display_cols = ["expiration", "type", "strike", "lastPrice", "bid", "ask", "volume", "openInterest", "impliedVolatility", "delta"]
            available = [c for c in display_cols if c in filtered.columns]
            st.dataframe(
                filtered[available].sort_values(["expiration", "strike"]).head(200),
                use_container_width=True, hide_index=True,
                column_config={
                    "volume": st.column_config.NumberColumn("Vol", format="%,d"),
                    "openInterest": st.column_config.NumberColumn("OI", format="%,d"),
                    "impliedVolatility": st.column_config.NumberColumn("IV", format="%.1%"),
                    "delta": st.column_config.NumberColumn("Delta", format="%.3f"),
                }
            )


def render_options_flow_tab(T: Dict):
    render_options_flow(T)