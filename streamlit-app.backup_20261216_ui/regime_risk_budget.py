"""
Regime-Aware Risk Budget Tab — MacroRegime → RiskBudget → ExecutionEngine
==========================================================================
Connects market regime detection to automatic risk parameter adjustment.
Shows current regime, recommended risk settings, and one-click apply to ExecutionEngine.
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
    from nandamuri_shared.risk import (
        RiskBudget, RegimeType, create_default_risk_budget, REGIME_ADJUSTMENTS,
        get_snapshot_store
    )
    RISK_AVAILABLE = True
except Exception as e:
    RISK_AVAILABLE = False
    RISK_ERROR = str(e)

try:
    from nandamuri_shared.execution.execution_engine import ExecutionEngine
    EXEC_ENGINE_AVAILABLE = True
except Exception as e:
    EXEC_ENGINE_AVAILABLE = False
    EXEC_ENGINE_ERROR = str(e)

try:
    from nandamuri_shared.screening.macro_regime import get_macro_regime, analyze_macro_regime
    MACRO_REGIME_AVAILABLE = True
except Exception as e:
    MACRO_REGIME_AVAILABLE = False
    MACRO_REGIME_ERROR = str(e)

try:
    import yfinance as yf
    YF_AVAILABLE = True
except Exception:
    YF_AVAILABLE = False


# ---------------------------------------------------------------------------
# Default regime params (mirrors ExecutionEngine + RiskBudget)
# ---------------------------------------------------------------------------

DEFAULT_PARAMS = {
    "Risk-On": {
        "max_positions": 10,
        "max_portfolio_heat_pct": 5.5,
        "risk_per_trade_pct": 1.0,
        "max_position_size_pct": 30.0,
        "max_chase_pct": 4.0,
        "volume_pace_threshold": 1.3,
        "max_daily_loss_pct": 2.5,
        "max_correlation": 0.75,
        "budget_multiplier": 1.2,
    },
    "Neutral": {
        "max_positions": 8,
        "max_portfolio_heat_pct": 4.5,
        "risk_per_trade_pct": 0.75,
        "max_position_size_pct": 25.0,
        "max_chase_pct": 3.0,
        "volume_pace_threshold": 1.4,
        "max_daily_loss_pct": 2.0,
        "max_correlation": 0.70,
        "budget_multiplier": 1.0,
    },
    "Risk-Off": {
        "max_positions": 5,
        "max_portfolio_heat_pct": 3.0,
        "risk_per_trade_pct": 0.5,
        "max_position_size_pct": 15.0,
        "max_chase_pct": 2.0,
        "volume_pace_threshold": 1.5,
        "max_daily_loss_pct": 1.5,
        "max_correlation": 0.60,
        "budget_multiplier": 0.7,
    },
    "High Risk": {
        "max_positions": 3,
        "max_portfolio_heat_pct": 2.0,
        "risk_per_trade_pct": 0.3,
        "max_position_size_pct": 10.0,
        "max_chase_pct": 1.0,
        "volume_pace_threshold": 1.6,
        "max_daily_loss_pct": 1.0,
        "max_correlation": 0.50,
        "budget_multiplier": 0.5,
    },
}

PARAM_LABELS = {
    "max_positions": "Max Concurrent Positions",
    "max_portfolio_heat_pct": "Max Portfolio Heat (%)",
    "risk_per_trade_pct": "Risk per Trade (%)",
    "max_position_size_pct": "Max Position Size (% equity)",
    "max_chase_pct": "Max Chase % Above Pivot",
    "volume_pace_threshold": "Min Volume Pace (x avg)",
    "max_daily_loss_pct": "Max Daily Loss (% equity)",
    "max_correlation": "Max Position Correlation",
    "budget_multiplier": "Risk Budget Multiplier",
}

PARAM_FORMATS = {
    "max_positions": "{:.0f}",
    "max_portfolio_heat_pct": "{:.1f}%",
    "risk_per_trade_pct": "{:.2f}%",
    "max_position_size_pct": "{:.1f}%",
    "max_chase_pct": "{:.1f}%",
    "volume_pace_threshold": "{:.1f}x",
    "max_daily_loss_pct": "{:.1f}%",
    "max_correlation": "{:.2f}",
    "budget_multiplier": "{:.2f}x",
}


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


def _regime_color(regime: str, T: Dict) -> str:
    colors = {
        "Risk-On": T["green"],
        "Neutral": T["blue"],
        "Risk-Off": T["yellow"],
        "High Risk": T["red"],
    }
    return colors.get(regime, T["text"])


def _get_current_macro_regime() -> Dict:
    """Fetch current macro regime from the macro regime module."""
    if not MACRO_REGIME_AVAILABLE:
        return {"regime": "Neutral", "score": 0, "details": {}, "source": "fallback"}
    try:
        result = analyze_macro_regime()
        return {
            "regime": result.get("regime", "Neutral"),
            "score": result.get("score", 0),
            "details": result.get("details", {}),
            "source": "macro_regime_module",
        }
    except Exception:
        return {"regime": "Neutral", "score": 0, "details": {}, "source": "fallback"}


def _render_regime_banner(regime: str, score: int, T: Dict):
    c = _regime_color(regime, T)
    st.markdown(f"""
    <div style="padding:16px;border-radius:8px;background:{c}15;border:2px solid {c};
                margin:0.5rem 0;text-align:center;">
        <div style="font-size:2rem;font-weight:800;color:{c};">{regime}</div>
        <div style="font-size:1rem;color:{T['text']};margin-top:4px;">
            Composite Score: <span style="font-weight:700;color:{c};">{score}</span> / 100
        </div>
    </div>
    """, unsafe_allow_html=True)


def _render_params_table(current: Dict, recommended: Dict, T: Dict):
    """Render side-by-side comparison of current vs recommended params."""
    rows = []
    for key, label in PARAM_LABELS.items():
        cur = current.get(key, 0)
        rec = recommended.get(key, 0)
        fmt = PARAM_FORMATS.get(key, "{}")
        change = ""
        if cur != rec:
            if isinstance(cur, (int, float)) and isinstance(rec, (int, float)) and cur != 0:
                pct = (rec - cur) / abs(cur) * 100
                arrow = "↑" if pct > 0 else "↓"
                change = f" {arrow} {abs(pct):.0f}%"
            else:
                change = " →"
        rows.append({
            "Parameter": label,
            "Current": fmt.format(cur),
            "Recommended": fmt.format(rec),
            "Change": change,
        })
    df = pd.DataFrame(rows)

    def _style_change(v):
        if "↑" in str(v): return f'color:{T["green"]};font-weight:600'
        if "↓" in str(v): return f'color:{T["red"]};font-weight:600'
        return ''

    st.dataframe(df.style.map(_style_change, subset=["Change"]),
                 use_container_width=True, hide_index=True)


def _apply_to_execution_engine(params: Dict) -> bool:
    """Apply regime params to ExecutionEngine by updating its database defaults.
    In practice, this would reinitialize the engine or update a config file.
    For now, we save to session_state and a JSON config file."""
    try:
        config_path = Path(__file__).parent / "regime_engine_config.json"
        config = {
            "regime": params.get("_regime", "Neutral"),
            "params": {k: v for k, v in params.items() if k != "_regime"},
            "updated_at": pd.Timestamp.now().isoformat(),
        }
        with open(config_path, "w") as f:
            json.dump(config, f, indent=2)

        # Also store in session for immediate use
        st.session_state["regime_engine_params"] = config["params"]
        st.session_state["regime_engine_regime"] = config["regime"]

        return True
    except Exception as e:
        st.error(f"Failed to save config: {e}")
        return False


def _load_saved_config() -> Optional[Dict]:
    """Load previously saved regime config."""
    try:
        config_path = Path(__file__).parent / "regime_engine_config.json"
        if config_path.exists():
            with open(config_path) as f:
                return json.load(f)
    except Exception:
        pass
    return None


import json


def render_regime_risk_budget_tab(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    T = T or _theme()
    st.markdown('<div class="section-title">🎯 Regime-Aware Risk Budget</div>', unsafe_allow_html=True)
    st.caption("Connects Macro Regime detection → Risk Budget → Execution Engine. "
               "Auto-adjusts position limits, risk-per-trade, and portfolio heat based on regime.")

    # --- Current regime detection ---
    st.markdown("### 📊 Current Market Regime")
    regime_data = _get_current_macro_regime()
    current_regime = regime_data["regime"]
    regime_score = regime_data["score"]

    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        _render_regime_banner(current_regime, regime_score, T)
    with c2:
        if st.button("🔄 Refresh Regime", use_container_width=True, key="rrb_refresh"):
            st.rerun()
    with c3:
        manual_override = st.checkbox("Manual Override", key="rrb_manual")
        if manual_override:
            current_regime = st.selectbox("Override Regime", list(DEFAULT_PARAMS.keys()),
                                          index=list(DEFAULT_PARAMS.keys()).index(current_regime),
                                          key="rrb_override")
            regime_score = {"Risk-On": 75, "Neutral": 40, "Risk-Off": 15, "High Risk": -10}[current_regime]

    # Show regime details
    if regime_data.get("details"):
        with st.expander("📋 Regime Component Details", expanded=False):
            for comp, detail in regime_data["details"].items():
                val = detail.get("value", "N/A")
                interp = detail.get("interpretation", "")
                st.caption(f"**{comp}**: {val} — {interp}")

    st.markdown(f"*Data source: {regime_data.get('source', 'unknown')}*")

    # --- Current vs Recommended Parameters ---
    st.markdown("---")
    st.markdown("### ⚙️ Execution Engine Parameters: Current vs Recommended")

    # Get current engine params (from session or defaults)
    saved = _load_saved_config()
    if saved and "params" in saved:
        current_params = saved["params"]
        saved_regime = saved.get("regime", "Neutral")
    else:
        # Default to Neutral params
        current_params = DEFAULT_PARAMS["Neutral"].copy()
        saved_regime = "Neutral"

    recommended_params = DEFAULT_PARAMS[current_regime].copy()

    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**Current Engine Config** (`{saved_regime}`)")
        for k, v in current_params.items():
            label = PARAM_LABELS.get(k, k)
            fmt = PARAM_FORMATS.get(k, "{}")
            st.caption(f"{label}: {fmt.format(v)}")
    with c2:
        st.markdown(f"**Recommended for {current_regime}**")
        for k, v in recommended_params.items():
            label = PARAM_LABELS.get(k, k)
            fmt = PARAM_FORMATS.get(k, "{}")
            st.caption(f"{label}: {fmt.format(v)}")

    # Full comparison table
    _render_params_table(current_params, recommended_params, T)

    # --- Risk Budget Context ---
    if RISK_AVAILABLE:
        st.markdown("---")
        st.markdown("### 🎯 Risk Budget (VaR Allocation)")

        equity = st.number_input("Portfolio Equity ($)", min_value=1000.0, value=100_000.0,
                                 step=1000.0, format="%.0f", key="rrb_equity")

        risk_budget = create_default_risk_budget(equity)
        regime_enum = RegimeType[current_regime.replace("-", "_").replace(" ", "_").upper()]
        risk_budget.set_regime(regime_enum)

        alloc = risk_budget.get_allocation_summary()
        st.dataframe(alloc, use_container_width=True, hide_index=True)

        status = risk_budget.get_portfolio_status()
        mult = status.get('regime_multiplier', 1.0)
        c1, c2, c3 = st.columns(3)
        c1.metric("Total VaR Budget", f"${status['total_var_budget']:,.0f}")
        c2.metric("Regime Multiplier", f"{mult:.2f}x")
        c3.metric("Overall Status", status['overall_status'])

    # --- Apply Button ---
    st.markdown("---")
    st.markdown("### 🚀 Apply to Execution Engine")

    changes = {k: (current_params.get(k), recommended_params[k])
               for k in current_params if current_params.get(k) != recommended_params[k]}

    if changes:
        st.warning(f"**{len(changes)} parameters would change:**")
        for k, (old, new) in changes.items():
            label = PARAM_LABELS.get(k, k)
            fmt = PARAM_FORMATS.get(k, "{}")
            arrow = "↑" if new > old else "↓"
            st.caption(f"  {label}: {fmt.format(old)} → {fmt.format(new)} ({arrow})")

        c1, c2, c3 = st.columns([1, 1, 2])
        with c1:
            if st.button("✅ Apply Recommended", type="primary", use_container_width=True, key="rrb_apply"):
                to_apply = recommended_params.copy()
                to_apply["_regime"] = current_regime
                if _apply_to_execution_engine(to_apply):
                    st.success("✅ Regime parameters applied! Restart ExecutionEngine to take effect.")
                    st.rerun()
        with c2:
            if st.button("↩️ Reset to Neutral", use_container_width=True, key="rrb_reset"):
                to_apply = DEFAULT_PARAMS["Neutral"].copy()
                to_apply["_regime"] = "Neutral"
                if _apply_to_execution_engine(to_apply):
                    st.success("✅ Reset to Neutral defaults.")
                    st.rerun()
        with c3:
            st.caption("Changes persist to `streamlit-app/regime_engine_config.json`. "
                       "ExecutionEngine reads this on startup.")
    else:
        st.success("✅ Current parameters already match recommended regime settings.")

    # --- Regime Transition History ---
    if RISK_AVAILABLE:
        st.markdown("---")
        st.markdown("### 📜 Recent Regime Snapshots")
        try:
            store = get_snapshot_store()
            snapshots = store.get_recent(limit=10)
            if snapshots:
                snap_df = pd.DataFrame([{
                    "Date": s.timestamp.strftime("%Y-%m-%d %H:%M"),
                    "Regime": s.regime,
                    "Portfolio": f"${s.portfolio_value:,.0f}",
                    "VaR 95%": f"${s.var_95:,.0f}",
                    "Current DD": f"{s.current_drawdown:.2%}",
                    "Max DD": f"{s.max_drawdown:.2%}",
                    "Budget Used": f"{s.total_actual_var/s.total_var_budget*100:.0f}%" if s.total_var_budget else "N/A",
                } for s in snapshots])
                st.dataframe(snap_df, use_container_width=True, hide_index=True)
            else:
                st.caption("No risk snapshots saved yet. Save one from the Risk Dashboard.")
        except Exception:
            st.caption("Risk snapshot store not available.")


# Router export
def render_regime_risk_budget_tab_router(page: str, main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    render_regime_risk_budget_tab(main_df, T)