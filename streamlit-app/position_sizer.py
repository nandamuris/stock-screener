"""
Position Sizer Tab — Kelly / ATR / Vol-Target / Fixed Fractional
=================================================================
Integrates with ExecutionEngine (risk_per_trade_pct, account_equity)
and Risk Budget (strategy allocations, regime multipliers).
"""
import sys
from pathlib import Path
from typing import Dict, Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

try:
    from nandamuri_shared.risk import RiskBudget, RegimeType, create_default_risk_budget
    RISK_AVAILABLE = True
except Exception:
    RISK_AVAILABLE = False

try:
    import yfinance as yf
    YF_AVAILABLE = True
except Exception:
    YF_AVAILABLE = False


# ---------------------------------------------------------------------------
# Sizing methods
# ---------------------------------------------------------------------------

def fixed_fractional(equity: float, risk_pct: float, entry: float, stop: float) -> Dict:
    """Fixed fractional: risk fixed % of equity per trade."""
    if entry <= 0 or stop <= 0 or entry == stop:
        return {"shares": 0, "position_value": 0, "risk_dollars": 0, "risk_pct": 0}
    risk_per_share = abs(entry - stop)
    risk_dollars = equity * risk_pct / 100.0
    shares = int(risk_dollars / risk_per_share)
    return {
        "shares": max(shares, 0),
        "position_value": shares * entry,
        "risk_dollars": risk_dollars,
        "risk_pct": risk_pct,
    }


def kelly_criterion(equity: float, win_rate: float, avg_win: float, avg_loss: float,
                    entry: float, stop: float, kelly_fraction: float = 0.5) -> Dict:
    """
    Kelly Criterion: f* = (p*b - q) / b where b = avg_win/avg_loss
    Uses fractional Kelly (default 0.5) for safety.
    """
    if avg_loss <= 0 or win_rate <= 0 or win_rate >= 1:
        return {"shares": 0, "position_value": 0, "risk_dollars": 0, "kelly_pct": 0}
    b = avg_win / avg_loss
    p = win_rate
    q = 1 - p
    kelly_pct = max((p * b - q) / b, 0) * 100 * kelly_fraction
    return fixed_fractional(equity, kelly_pct, entry, stop)


def atr_sizing(equity: float, atr: float, entry: float, atr_mult: float = 2.0,
               risk_pct: float = 1.0) -> Dict:
    """ATR-based stop: stop = entry - atr_mult * ATR; size to risk_pct of equity."""
    stop = entry - atr_mult * atr
    return fixed_fractional(equity, risk_pct, entry, stop)


def vol_target_sizing(equity: float, daily_vol: float, entry: float,
                      target_annual_vol: float = 0.15, lookback_days: int = 252) -> Dict:
    """
    Volatility targeting: position size such that position's annual vol = target_annual_vol.
    daily_vol = daily std dev of returns (e.g., 0.02 = 2% daily vol)
    """
    if daily_vol <= 0:
        return {"shares": 0, "position_value": 0, "risk_dollars": 0, "vol_pct": 0}
    # Annual vol of position = position_weight * daily_vol * sqrt(252)
    # position_weight = target_annual_vol / (daily_vol * sqrt(252))
    ann_vol_factor = daily_vol * np.sqrt(lookback_days)
    weight = min(target_annual_vol / ann_vol_factor, 1.0)  # cap at 100% equity
    position_value = equity * weight
    shares = int(position_value / entry) if entry > 0 else 0
    # Risk dollars not directly defined for vol targeting; use position value as proxy
    return {
        "shares": shares,
        "position_value": shares * entry,
        "risk_dollars": position_value * daily_vol * 2,  # ~2 sigma daily move
        "vol_pct": target_annual_vol * 100,
    }


def regime_adjusted_sizing(base_result: Dict, regime: str, risk_budget: Optional[RiskBudget] = None) -> Dict:
    """Adjust position size by regime multiplier from RiskBudget."""
    if risk_budget is None:
        # Default multipliers
        mult = {"Risk-On": 1.2, "Neutral": 1.0, "Risk-Off": 0.6, "High Risk": 0.3}.get(regime, 1.0)
    else:
        # RiskBudget stores adjustments in regime_adjustments dict
        adj = risk_budget.regime_adjustments.get(
            RegimeType[regime.replace("-", "_").replace(" ", "_").upper()],
            risk_budget.regime_adjustments.get(RegimeType.NEUTRAL)
        )
        mult = adj.get('budget_multiplier', 1.0)
    return {
        "shares": int(base_result["shares"] * mult),
        "position_value": base_result["position_value"] * mult,
        "risk_dollars": base_result["risk_dollars"] * mult,
        **{k: v for k, v in base_result.items() if k not in ("shares", "position_value", "risk_dollars")},
    }


# ---------------------------------------------------------------------------
# Data helpers
# ---------------------------------------------------------------------------

@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_atr_vol(ticker: str, period: str = "6mo") -> Dict:
    """Fetch ATR and daily volatility from yfinance."""
    if not YF_AVAILABLE:
        return {"atr": 2.5, "daily_vol": 0.02, "price": 150.0}
    try:
        data = yf.download(ticker, period=period, interval="1d",
                           progress=False, auto_adjust=True)
        if data is None or data.empty or len(data) < 20:
            return {"atr": 2.5, "daily_vol": 0.02, "price": 150.0}
        # ATR(14)
        high_low = data['High'] - data['Low']
        high_close = (data['High'] - data['Close'].shift()).abs()
        low_close = (data['Low'] - data['Close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = float(tr.rolling(14).mean().iloc[-1])
        # Daily volatility
        returns = data['Close'].pct_change().dropna()
        daily_vol = float(returns.std())
        price = float(data['Close'].iloc[-1])
        return {"atr": atr, "daily_vol": daily_vol, "price": price}
    except Exception:
        return {"atr": 2.5, "daily_vol": 0.02, "price": 150.0}


def _theme() -> Dict:
    t = st.session_state.get("T") or {}
    defaults = {
        "bg": "#1c2128", "card": "#22272e", "header": "#2d333b",
        "border": "#444c56", "text": "#adbac7", "bright": "#cdd9e1",
        "green": "#3fb950", "red": "#f85149", "blue": "#539bf5",
        "yellow": "#dbab09", "purple": "#a371f7", "cyan": "#39c5cf",
        "plotly": "plotly_dark", "grid": "#444c56",
    }
    defaults.update({k: v for k, v in t.items() if k in defaults})
    return defaults


# ---------------------------------------------------------------------------
# Main tab renderer
# ---------------------------------------------------------------------------

def render_position_sizer_tab(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    T = T or _theme()
    st.markdown('<div class="section-title">📐 Position Sizer (Kelly / ATR / Vol-Target)</div>', unsafe_allow_html=True)
    st.caption("Calculates share count from equity, risk parameters, and live market data. "
               "Integrates with ExecutionEngine risk settings and Risk Budget regime multipliers.")

    # --- Inputs ---
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        equity = st.number_input("Account Equity ($)", min_value=1000.0, value=100_000.0,
                                 step=1000.0, format="%.0f", key="ps_equity")
    with c2:
        ticker = st.text_input("Ticker", value="AAPL", key="ps_ticker").upper()
    with c3:
        method = st.selectbox("Sizing Method", [
            "Fixed Fractional", "Kelly Criterion", "ATR-Based", "Volatility Target"
        ], key="ps_method")
    with c4:
        regime = st.selectbox("Market Regime", ["Risk-On", "Neutral", "Risk-Off", "High Risk"],
                              index=1, key="ps_regime")

    # Method-specific params
    if method == "Fixed Fractional":
        c1, c2, c3 = st.columns(3)
        with c1:
            risk_pct = st.slider("Risk per Trade (% equity)", 0.1, 5.0, 1.0, 0.1, key="ps_risk_pct")
        with c2:
            entry = st.number_input("Entry Price", min_value=0.01, value=150.0, step=0.01, key="ps_entry")
        with c3:
            stop = st.number_input("Stop Loss", min_value=0.01, value=140.0, step=0.01, key="ps_stop")
        base = fixed_fractional(equity, risk_pct, entry, stop)

    elif method == "Kelly Criterion":
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            win_rate = st.slider("Win Rate (%)", 10, 90, 55, 1, key="ps_wr") / 100.0
        with c2:
            avg_win = st.number_input("Avg Win ($ or R)", min_value=0.01, value=2.0, step=0.1, key="ps_aw")
        with c3:
            avg_loss = st.number_input("Avg Loss ($ or R)", min_value=0.01, value=1.0, step=0.1, key="ps_al")
        with c4:
            kelly_frac = st.slider("Kelly Fraction", 0.1, 1.0, 0.5, 0.05, key="ps_kf")
        c1, c2, c3 = st.columns(3)
        with c1:
            entry = st.number_input("Entry Price", min_value=0.01, value=150.0, step=0.01, key="ps_entry_k")
        with c2:
            stop = st.number_input("Stop Loss", min_value=0.01, value=140.0, step=0.01, key="ps_stop_k")
        base = kelly_criterion(equity, win_rate, avg_win, avg_loss, entry, stop, kelly_frac)

    elif method == "ATR-Based":
        # Fetch live ATR
        with st.spinner("Fetching ATR & volatility…"):
            mkt = _fetch_atr_vol(ticker)
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            atr = st.number_input("ATR(14)", min_value=0.01, value=mkt["atr"], step=0.01, key="ps_atr")
        with c2:
            atr_mult = st.slider("ATR Multiplier (stop = entry - mult*ATR)", 1.0, 5.0, 2.0, 0.1, key="ps_atr_mult")
        with c3:
            risk_pct = st.slider("Risk per Trade (% equity)", 0.1, 5.0, 1.0, 0.1, key="ps_risk_atr")
        with c4:
            entry = st.number_input("Entry Price", min_value=0.01, value=mkt["price"], step=0.01, key="ps_entry_atr")
        base = atr_sizing(equity, atr, entry, atr_mult, risk_pct)
        st.caption(f"Implied stop: ${entry - atr_mult * atr:.2f} | Live ATR: {mkt['atr']:.2f} | Daily vol: {mkt['daily_vol']:.2%}")

    else:  # Volatility Target
        with st.spinner("Fetching volatility…"):
            mkt = _fetch_atr_vol(ticker)
        c1, c2, c3 = st.columns(3)
        with c1:
            daily_vol = st.number_input("Daily Vol (σ)", min_value=0.001, value=mkt["daily_vol"], step=0.001, format="%.4f", key="ps_dvol")
        with c2:
            target_vol = st.slider("Target Annual Vol (%)", 5, 40, 15, 1, key="ps_tvol") / 100.0
        with c3:
            entry = st.number_input("Entry Price", min_value=0.01, value=mkt["price"], step=0.01, key="ps_entry_vol")
        base = vol_target_sizing(equity, daily_vol, entry, target_vol)

    # --- Regime adjustment ---
    risk_budget = None
    if RISK_AVAILABLE:
        try:
            risk_budget = create_default_risk_budget(equity)
            regime_enum = RegimeType[regime.replace("-", "_").replace(" ", "_").upper()]
            risk_budget.set_regime(regime_enum)
        except Exception:
            risk_budget = None
    adj = regime_adjusted_sizing(base, regime, risk_budget)

    # --- Results ---
    st.markdown("---")
    st.markdown("### 📊 Results")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Shares", f"{adj['shares']:,}")
    m2.metric("Position Value", f"${adj['position_value']:,.2f}")
    m3.metric("Risk per Trade", f"${adj['risk_dollars']:,.2f}")
    if method == "Kelly Criterion":
        m4.metric("Kelly %", f"{base.get('kelly_pct', 0):.2f}%")
    elif method == "Volatility Target":
        m4.metric("Target Ann. Vol", f"{base.get('vol_pct', 0):.1f}%")
    else:
        m4.metric("Portfolio Weight", f"{adj['position_value']/equity*100:.2f}%")

    # --- Comparison chart ---
    st.markdown("### 📈 Method Comparison (same inputs)")
    methods = ["Fixed Fractional", "Kelly (0.5x)", "ATR (2x)", "Vol Target (15%)"]
    results = []
    # Use fixed fractional params as baseline
    ff_risk = risk_pct if method == "Fixed Fractional" else 1.0
    entry_ref = entry
    stop_ref = entry - 2.0 * (mkt["atr"] if 'mkt' in locals() else 2.5)
    results.append(fixed_fractional(equity, ff_risk, entry_ref, stop_ref)["position_value"])
    results.append(kelly_criterion(equity, 0.55, 2.0, 1.0, entry_ref, stop_ref, 0.5)["position_value"])
    results.append(atr_sizing(equity, mkt["atr"] if 'mkt' in locals() else 2.5, entry_ref, 2.0, ff_risk)["position_value"])
    results.append(vol_target_sizing(equity, mkt["daily_vol"] if 'mkt' in locals() else 0.02, entry_ref, 0.15)["position_value"])

    fig = go.Figure(go.Bar(x=methods, y=results, marker_color=[T["blue"], T["green"], T["cyan"], T["yellow"]],
                           text=[f"${v:,.0f}" for v in results], textposition="auto"))
    fig.update_layout(template=T["plotly"], height=350, paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(color=T["text"], size=11),
                      yaxis_title="Position Value ($)", title="Position Size by Method (same equity/entry)")
    st.plotly_chart(fig, use_container_width=True, key="ps_compare")

    # --- Strategy allocation context ---
    if risk_budget:
        st.markdown("### 🎯 Risk Budget Context")
        alloc = risk_budget.get_allocation_summary()
        st.dataframe(alloc, use_container_width=True, hide_index=True)
        # Get multiplier from regime_adjustments
        regime_enum = RegimeType[regime.replace("-", "_").replace(" ", "_").upper()]
        adj = risk_budget.regime_adjustments.get(regime_enum, {})
        mult = adj.get('budget_multiplier', 1.0)
        st.caption(f"Regime: {regime} → multiplier: {mult:.2f}x")


# Router export
def render_position_sizer_tab_router(page: str, main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    """Compatibility wrapper for sidebar routing."""
    render_position_sizer_tab(main_df, T)