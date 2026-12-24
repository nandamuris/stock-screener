"""
Short Locate / Borrow Cost Integration
=======================================
Real-time borrow availability & cost for short setups,
Hard-to-borrow flag in the gates.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf


@st.cache_data(ttl=300)
def fetch_short_interest(ticker: str) -> Dict:
    """Fetch short interest data from yfinance."""
    try:
        t = yf.Ticker(ticker)
        info = t.info

        short_pct = info.get("shortPercentOfFloat", 0) * 100 if info.get("shortPercentOfFloat") else 0
        short_ratio = info.get("shortRatio", 0)  # Days to cover
        shares_short = info.get("sharesShort", 0)
        float_shares = info.get("floatShares", 0)
        short_prior = info.get("shortPercentOfFloat", 0)

        return {
            "ticker": ticker,
            "short_pct_float": short_pct,
            "days_to_cover": short_ratio,
            "shares_short": shares_short,
            "float_shares": float_shares,
            "short_pct_prior": short_prior * 100 if short_prior else 0,
            "hard_to_borrow": short_pct > 20 or short_ratio > 5
        }
    except Exception:
        return {"ticker": ticker, "error": "Failed to fetch"}


@st.cache_data(ttl=300)
def fetch_borrow_rates(tickers: List[str]) -> pd.DataFrame:
    """Fetch borrow rate estimates (using short interest as proxy)."""
    # Note: Real borrow rates require broker API (IBKR, etc.)
    # This uses short interest as a proxy for borrow cost/availability
    results = []

    for ticker in tickers:
        try:
            data = fetch_short_interest(ticker)
            if "error" not in data:
                # Estimate borrow fee from short interest
                # High short % + low float = expensive/hard to borrow
                short_pct = data.get("short_pct_float", 0)
                days_cover = data.get("days_to_cover", 0)
                float_shares = data.get("float_shares", 1)

                # Estimate annual borrow fee (rough heuristic)
                if days_cover > 10:
                    est_fee = 5.0 + (days_cover - 10) * 0.5  # 5% + 0.5% per extra day
                elif short_pct > 30:
                    est_fee = 10.0 + (short_pct - 30) * 0.3
                elif short_pct > 10:
                    est_fee = 2.0 + (short_pct - 10) * 0.2
                else:
                    est_fee = 0.5 + short_pct * 0.1  # Base 0.5% + 0.1% per %

                availability = "Easy"
                if short_pct > 20 or days_cover > 5:
                    availability = "Hard"
                elif short_pct > 10 or days_cover > 3:
                    availability = "Moderate"

                results.append({
                    "ticker": ticker,
                    "short_pct": short_pct,
                    "days_to_cover": days_to_cover,
                    "est_annual_fee_pct": round(est_fee, 2),
                    "availability": availability,
                    "hard_to_borrow": short_pct > 20 or days_cover > 5,
                    "float_m": round(data.get("float_shares", 0) / 1e6, 1),
                    "shares_short_m": round(data.get("shares_short", 0) / 1e6, 1)
                })
        except Exception:
            continue

    return pd.DataFrame(results)


def render_short_locate(T: Dict):
    """Render the Short Locate / Borrow Cost panel."""
    st.markdown("### 📉 Short Locate & Borrow Cost")

    tab_scan, tab_watchlist, tab_gate = st.tabs([
        "🔍 Scan Ticker", "👁️ Watchlist", "⚙️ Gate Settings"
    ])

    with tab_scan:
        st.markdown("#### 🔍 Scan Single Ticker")
        c1, c2 = st.columns([1, 3])
        with c1:
            ticker = st.text_input("Ticker", value="TSLA", key="sl_ticker").upper()
        with c2:
            if st.button("🔍 Check Borrow", key="sl_check"):
                with st.spinner(f"Checking {ticker}..."):
                    data = fetch_short_interest(ticker)
                    st.session_state["sl_data"] = data

        sl_data = st.session_state.get("sl_data", {})
        if sl_data and "error" not in sl_data:
            m1, m2, m3, m4 = st.columns(4)
            with m1:
                st.metric("Short % Float", f"{sl_data.get('short_pct_float', 0):.1f}%")
            with m2:
                st.metric("Days to Cover", f"{sl_data.get('days_to_cover', 0):.1f}")
            with m3:
                st.metric("Shares Short", f"{sl_data.get('shares_short', 0):,.0f}")
            with m4:
                st.metric("Float", f"{sl_data.get('float_shares', 0):,.0f}")

            if sl_data.get("hard_to_borrow"):
                st.error("🔴 HARD TO BORROW — Short gate will BLOCK")
            else:
                st.success("🟢 Easy to borrow — Short gate PASSES")

            # Estimate borrow fee
            short_pct = sl_data.get("short_pct_float", 0)
            days_cover = sl_data.get("days_to_cover", 0)

            if days_cover > 10:
                est_fee = 5.0 + (days_cover - 10) * 0.5
            elif short_pct > 30:
                est_fee = 10.0 + (short_pct - 30) * 0.3
            elif short_pct > 10:
                est_fee = 2.0 + (short_pct - 10) * 0.2
            else:
                est_fee = 0.5 + short_pct * 0.1

            st.metric("Est. Annual Borrow Fee", f"{est_fee:.1f}%")

    with tab_watchlist:
        st.markdown("#### 👁️ Watchlist Borrow Scan")
        c1, c2 = st.columns([3, 1])
        with c1:
            watchlist = st.text_area(
                "Tickers (comma-separated)",
                value="TSLA, GME, AMC, NVDA, AMC, PLTR, MSTR, COIN, RIOT, MARA",
                key="sl_watchlist"
            )
        with c2:
            if st.button("🔍 Scan All", key="sl_scan_all"):
                tickers = [t.strip().upper() for t in watchlist.split(",") if t.strip()]
                with st.spinner(f"Scanning {len(tickers)} tickers..."):
                    df = fetch_borrow_rates(tickers)
                    st.session_state["sl_watchlist_df"] = df

        df = st.session_state.get("sl_watchlist_df")
        if df is not None and not df.empty:
            # Highlight hard-to-borrow
            def highlight_hard(row):
                return ["background-color: #F8514933" if row["availability"] == "Hard" else "" for _ in row]

            st.dataframe(
                df.style.apply(highlight_hard, axis=1),
                use_container_width=True, hide_index=True,
                column_config={
                    "short_pct": st.column_config.NumberColumn("Short %", format="%.1f%%"),
                    "days_to_cover": st.column_config.NumberColumn("Days Cover", format="%.1f"),
                    "est_annual_fee_pct": st.column_config.NumberColumn("Est Fee %", format="%.2f%%"),
                    "availability": st.column_config.TextColumn("Availability"),
                    "float_m": st.column_config.NumberColumn("Float (M)", format="%.1f"),
                    "shares_short_m": st.column_config.NumberColumn("Short (M)", format="%.1f"),
                }
            )

            # Summary
            hard_count = len(df[df["availability"] == "Hard"])
            mod_count = len(df[df["availability"] == "Moderate"])
            easy_count = len(df[df["availability"] == "Easy"])

            c1, c2, c3 = st.columns(3)
            c1.metric("🔴 Hard", hard_count)
            c2.metric("🟡 Moderate", mod_count)
            c3.metric("🟢 Easy", easy_count)

    with tab_gate:
        st.markdown("#### ⚙️ Short Gate Configuration")
        st.markdown("Configure when the short gate should BLOCK trades.")

        c1, c2 = st.columns(2)
        with c1:
            st.session_state.setdefault("sl_gate_max_short_pct", 20.0)
            st.session_state.setdefault("sl_gate_max_days_cover", 5.0)
            st.session_state.setdefault("sl_gate_max_fee_pct", 10.0)

            st.session_state["sl_gate_max_short_pct"] = st.number_input(
                "Max Short % Float", 5.0, 50.0, st.session_state["sl_gate_max_short_pct"], 0.5,
                help="Block if short interest exceeds this"
            )
            st.session_state["sl_gate_max_days_cover"] = st.number_input(
                "Max Days to Cover", 1.0, 20.0, st.session_state["sl_gate_max_days_cover"], 0.5,
                help="Block if days to cover exceeds this"
            )
            st.session_state["sl_gate_max_fee_pct"] = st.number_input(
                "Max Est. Annual Fee %", 1.0, 50.0, st.session_state["sl_gate_max_fee_pct"], 0.5,
                help="Block if estimated borrow fee exceeds this"
            )

        with c2:
            st.session_state.setdefault("sl_gate_enabled", True)
            st.session_state["sl_gate_enabled"] = st.checkbox(
                "Enable Short Gate", value=st.session_state["sl_gate_enabled"]
            )
            st.session_state.setdefault("sl_gate_block_hard_only", True)
            st.session_state["sl_gate_block_hard_only"] = st.checkbox(
                "Only Block 'Hard' Availability", value=st.session_state["sl_gate_block_hard_only"],
                help="If unchecked, also blocks based on numeric thresholds"
            )

        # Test gate
        st.markdown("#### 🧪 Test Short Gate")
        test_ticker = st.text_input("Test Ticker", value="TSLA", key="gate_test_ticker")
        if st.button("Test Gate", key="test_gate"):
            data = fetch_short_interest(test_ticker)
            if "error" not in data:
                short_pct = data.get("short_pct_float", 0)
                days_cover = data.get("days_to_cover", 0)
                hard = data.get("hard_to_borrow", False)

                # Estimate fee
                short_pct = data.get("short_pct_float", 0)
                days_cover = data.get("days_to_cover", 0)
                if days_cover > 10:
                    est_fee = 5.0 + (days_cover - 10) * 0.5
                elif short_pct > 30:
                    est_fee = 10.0 + (short_pct - 30) * 0.3
                elif short_pct > 10:
                    est_fee = 2.0 + (short_pct - 10) * 0.2
                else:
                    est_fee = 0.5 + short_pct * 0.1

                blocked = False
                reasons = []

                if st.session_state.get("sl_gate_enabled", True):
                    if st.session_state.get("sl_gate_block_hard_only", True):
                        if hard:
                            blocked = True
                            reasons.append("Hard to borrow")
                    else:
                        if short_pct > st.session_state.get("sl_gate_max_short_pct", 20):
                            blocked = True
                            reasons.append(f"Short % ({short_pct:.1f}%) > max ({st.session_state['sl_gate_max_short_pct']}%)")
                        if days_cover > st.session_state.get("sl_gate_max_days_cover", 5):
                            blocked = True
                            reasons.append(f"Days to cover ({days_cover:.1f}) > max ({st.session_state['sl_gate_max_days_cover']})")
                        if est_fee > st.session_state.get("sl_gate_max_fee_pct", 10):
                            blocked = True
                            reasons.append(f"Est fee ({est_fee:.1f}%) > max ({st.session_state['sl_gate_max_fee_pct']}%)")

                if blocked:
                    st.error(f"🚫 SHORT GATE BLOCKED: {'; '.join(reasons)}")
                else:
                    st.success("✅ Short gate PASSED")

                st.json({
                    "short_pct": data.get("short_pct_float", 0),
                    "days_to_cover": data.get("days_to_cover", 0),
                    "est_fee": f"{est_fee:.1f}%",
                    "hard_to_borrow": hard,
                    "blocked": blocked,
                    "reasons": reasons
                })


def render_short_locate_tab(T: Dict):
    render_short_locate(T)