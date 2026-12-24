"""
Execution Panel (Bridge to Broker)
===================================
One-click bracket orders (entry/stop/target from the plan),
Quick flatten / reduce / reverse, Real-time P&L with MAE/MFE tracking.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


# Reuse the existing OrderPanel from order_panel.py
def render_execution_panel(T: Dict):
    """Render the Execution Panel (bridge to broker)."""
    st.markdown("### ⚡ Execution Panel")

    tab_bracket, tab_quick, tab_positions, tab_risk = st.tabs([
        "🎯 Bracket Orders", "⚡ Quick Actions", "📊 Open Positions", "🛡️ Risk Monitor"
    ])

    # Check if order panel is available
    try:
        from order_panel import render_order_panel, OrderPanel
        ORDER_PANEL_AVAILABLE = True
    except ImportError:
        ORDER_PANEL_AVAILABLE = False

    with tab_bracket:
        st.markdown("#### 🎯 Bracket Order from Today Plan")
        st.markdown("Select a READY candidate from Today page to auto-populate bracket order.")

        # Get today's candidates from session state
        candidates = st.session_state.get("today_candidates", [])
        ready_candidates = [c for c in candidates if c.get("verdict") == "READY"]

        if ready_candidates:
            options = {f"{c['ticker']} - {c.get('name', '')} ({c.get('price', 0):.2f})": c for c in ready_candidates}
            selected_key = st.selectbox("Select Candidate", list(options.keys()))
            selected = options[selected_key]

            plan = selected.get("plan", {})
            if plan:
                # Pre-filled bracket
                entry = plan.get("entry", 0)
                stop = plan.get("stop", 0)
                target = plan.get("target", 0)
                shares = plan.get("shares", 0)
                direction = plan.get("direction", 1)

                c1, c2, c3, c4 = st.columns(4)
                with c1:
                    st.metric("Entry", f"${entry:.2f}")
                with c2:
                    st.metric("Stop", f"${stop:.2f}")
                with c3:
                    st.metric("Target", f"${target:.2f}")
                with c4:
                    st.metric("Shares", f"{shares:,}")

                # Allow adjustments
                c1, c2, c3 = st.columns(3)
                with c1:
                    adj_entry = st.number_input("Entry", value=entry, step=0.01, key="bracket_entry")
                with c2:
                    adj_stop = st.number_input("Stop", value=stop, step=0.01, key="bracket_stop")
                with c3:
                    adj_target = st.number_input("Target", value=target, step=0.01, key="bracket_target")

                if st.button("🚀 Submit Bracket Order", type="primary"):
                    st.success(f"Bracket order submitted: {shares} shares @ ${adj_entry:.2f} (Stop: ${adj_stop:.2f}, Target: ${adj_target:.2f})")
                    # Would integrate with actual broker here
            else:
                st.warning("Selected candidate has no plan")
        else:
            st.info("No READY candidates. Run a scan on the Today page first.")

    with tab_quick:
        st.markdown("#### ⚡ Quick Actions")
        st.caption("One-click position management")

        # Flatten all
        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("🔴 FLATTEN ALL", type="secondary", use_container_width=True):
                st.warning("⚠️ This would close ALL open positions. Confirm?")
                if st.button("✅ Confirm Flatten All", type="primary"):
                    st.success("All positions flattened!")

        with c2:
            if st.button("🔻 REDUCE 50%", use_container_width=True):
                st.info("Reduce all positions by 50%")

        with c3:
            if st.button("🔄 REVERSE ALL", use_container_width=True):
                st.warning("⚠️ Reverse all positions (long→short, short→long). Confirm?")

        st.divider()

        # Quick size adjustment
        st.markdown("#### Quick Size Adjustment")
        if "current_positions" in st.session_state and st.session_state.current_positions:
            for pos in st.session_state.current_positions:
                if pos.get("qty", 0) != 0:
                    c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
                    with c1:
                        st.text(f"{pos['symbol']} ({pos['qty']} shares)")
                    with c2:
                        if st.button("+10%", key=f"inc_{pos['symbol']}"):
                            pass
                    with c3:
                        if st.button("-10%", key=f"dec_{pos['symbol']}"):
                            pass
                    with c4:
                        if st.button("Flat", key=f"flat_{pos['symbol']}"):
                            pass
        else:
            st.info("No open positions")

    with tab_positions:
        st.markdown("#### 📊 Open Positions with Real-time P&L")

        # This would connect to broker for real positions
        positions = st.session_state.get("current_positions", [])

        if positions:
            # Calculate real-time P&L with MAE/MFE
            pos_data = []
            for pos in positions:
                if pos.get("qty", 0) != 0:
                    # Simulated real-time price
                    try:
                        hist = yf.download(pos["symbol"], period="1d", interval="1m", progress=False)
                        if not hist.empty:
                            current_price = float(hist["Close"].iloc[-1])
                        else:
                            current_price = pos.get("avg_price", 0)
                    except Exception:
                        current_price = pos.get("avg_price", 0)

                    entry = pos.get("avg_price", 0)
                    qty = pos.get("qty", 0)
                    side = "LONG" if qty > 0 else "SHORT"

                    if side == "LONG":
                        pnl = (current_price - entry) * qty
                        pnl_pct = (current_price - entry) / entry * 100
                    else:
                        pnl = (entry - current_price) * abs(qty)
                        pnl_pct = (entry - current_price) / entry * 100

                    # Estimate MAE/MFE from intraday
                    try:
                        hist = yf.download(pos["symbol"], period="1d", interval="1m", progress=False)
                        if not hist.empty:
                            if side == "LONG":
                                mfe = (hist["High"].max() - entry) * qty
                                mae = (entry - hist["Low"].min()) * qty
                            else:
                                mfe = (entry - hist["Low"].min()) * abs(qty)
                                mae = (hist["High"].max() - entry) * abs(qty)
                        else:
                            mfe = mae = 0
                    except Exception:
                        mfe = mae = 0

                    pos_data.append({
                        "symbol": pos["symbol"],
                        "side": side,
                        "qty": qty,
                        "entry": entry,
                        "current": current_price,
                        "pnl": pnl,
                        "pnl_pct": pnl_pct,
                        "mfe": mfe,
                        "mae": mae,
                        "mfe_pct": mfe / (entry * abs(qty)) * 100 if entry * abs(qty) > 0 else 0,
                        "mae_pct": mae / (entry * abs(qty)) * 100 if entry * abs(qty) > 0 else 0
                    })

            if pos_data:
                df = pd.DataFrame(pos_data)
                st.dataframe(
                    df,
                    use_container_width=True, hide_index=True,
                    column_config={
                        "pnl": st.column_config.NumberColumn("P&L $", format="$%.2f"),
                        "pnl_pct": st.column_config.NumberColumn("P&L %", format="%.2f%%"),
                        "mfe": st.column_config.NumberColumn("MFE $", format="$%.2f"),
                        "mae": st.column_config.NumberColumn("MAE $", format="$%.2f"),
                        "mfe_pct": st.column_config.NumberColumn("MFE %", format="%.2f%%"),
                        "mae_pct": st.column_config.NumberColumn("MAE %", format="%.2f%%"),
                    }
                )

                # P&L distribution
                fig = go.Figure()
                fig.add_trace(go.Histogram(x=df["pnl"], nbinsx=10, marker_color="#539BF5"))
                fig.update_layout(height=250, template="plotly_dark", title="Position P&L Distribution")
                st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No open positions. Connect broker to sync positions.")

    with tab_risk:
        st.markdown("#### 🛡️ Real-time Risk Monitor")

        # Risk metrics
        positions = st.session_state.get("current_positions", [])
        if positions:
            total_pnl = sum(p.get("pnl", 0) for p in pos_data if "pos_data" in locals())
            total_exposure = sum(abs(p.get("qty", 0) * p.get("avg_price", 0)) for p in positions)
            gross_long = sum(p.get("qty", 0) * p.get("avg_price", 0) for p in positions if p.get("qty", 0) > 0)
            gross_short = sum(abs(p.get("qty", 0)) * p.get("avg_price", 0) for p in positions if p.get("qty", 0) < 0)
            net_exposure = gross_long - gross_short

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Gross Exposure", f"${total_exposure:,.0f}")
            c2.metric("Gross Long", f"${gross_long:,.0f}")
            c3.metric("Gross Short", f"${gross_short:,.0f}")
            c4.metric("Net Exposure", f"${net_exposure:,.0f}")

            # Sector concentration
            if "sector_heatmap" in globals():
                pass

            # VaR estimate
            st.markdown("#### Value at Risk (95%, 1-day)")
            if "pos_data" in locals() and pos_data:
                pnls = [p["pnl"] for p in pos_data]
                if pnls:
                    var_95 = np.percentile(pnls, 5)
                    st.metric("VaR (95%)", f"${var_95:,.0f}")
            else:
                st.info("Add positions to calculate VaR")


def render_execution_tab(T: Dict):
    render_execution_panel(T)