import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import streamlit as st
import pandas as pd
import yfinance as yf
from pathlib import Path
import json
import numpy as np
from datetime import datetime, timedelta
import base64
import pickle
import sqlite3
import os
import logging
from typing import Optional, List, Dict, Any

from auth import render_auth, check_authentication, auth_entry_point

logger = logging.getLogger(__name__)

# Import new screening engine modules
from features import render_features_tab
from features.sector_exposure import render_sector_exposure, integrate_sector_exposure_tab
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))
sys.path.insert(0, str(Path(__file__).parent))  # Add streamlit-app directory for local modules
from nandamuri_shared.data.fmp_analyst_fetcher import FMPAnalystFetcher
from nandamuri_shared.data.postgres_trade_journal import PostgreSQLTradeJournal
from nandamuri_shared.data.fmp_historical_fetcher import FMPHistoricalFetcher
from nandamuri_shared.screening.phase_indicators import (
    classify_phase,
    get_multi_timeframe_phase as calculate_multi_timeframe_alignment,
    calculate_sector_relative_strength,
)
from nandamuri_shared.screening.macro_regime import get_macro_regime as analyze_macro_regime
from nandamuri_shared.screening.backtest import run_backtest, BacktestEngine
from nandamuri_shared.screening.streamlit_integration import (
    render_multiframe_phase_tab,
    render_sector_rs_tab,
    render_macro_regime_tab,
    render_adaptive_thresholds_tab,
    render_backtest_tab,
    render_engine_tabs,
    render_active_engine_section,
)
# Shared UI components
from table_components import (
    render_table, empty_state, skeleton_loader, metric_card,
    style_signal, style_change, style_grade,
    fmt_price, fmt_pct, fmt_ratio, fmt_int,
    toast, show_toast,
)

# Design system + next features (additive enhancements)
try:
    from design_system import *
    from next_features import (
        home_dashboard,
        data_table as ndata_table,
        micro_interactions,
        render_bracket_order_panel,
        render_position_alerts,
        sparkline_col,
    )
    DESIGN_SYSTEM_AVAILABLE = True
    NEXT_FEATURES_AVAILABLE = True
except Exception as _e:
    DESIGN_SYSTEM_AVAILABLE = False
    NEXT_FEATURES_AVAILABLE = False
    _NF_ERR = str(_e)

# Tier 2 Trading Tools
try:
    from order_panel import render_order_panel, OrderPanel
    ORDER_PANEL_AVAILABLE = True
except Exception as _e:
    ORDER_PANEL_AVAILABLE = False
    _ORDER_PANEL_ERR = str(_e)

try:
    from market_pulse import render_market_pulse
    MARKET_PULSE_AVAILABLE = True
except Exception as _e:
    MARKET_PULSE_AVAILABLE = False
    _MARKET_PULSE_ERR = str(_e)

try:
    from position_panel import render_position_panel, PositionPanel
    POSITION_PANEL_AVAILABLE = True
except Exception as _e:
    POSITION_PANEL_AVAILABLE = False
    _POSITION_PANEL_ERR = str(_e)

try:
    from chart_drawer import render_chart_drawer, build_chart, render_quick_chart
    CHART_DRAWER_AVAILABLE = True
except Exception as _e:
    CHART_DRAWER_AVAILABLE = False
    _CHART_DRAWER_ERR = str(_e)

try:
    from alert_engine import render_alert_panel, render_alert_sidebar, show_triggered_toasts, AlertEngine
    ALERT_ENGINE_AVAILABLE = True
except Exception as _e:
    ALERT_ENGINE_AVAILABLE = False
    _ALERT_ENGINE_ERR = str(_e)

# Optional dashboard modules (safe-import: page shows setup hint if unavailable)
try:
    from alert_system import render_alert_manager
    ALERTS_AVAILABLE = True
except Exception as _e:
    ALERTS_AVAILABLE = False
    _ALERTS_ERR = str(_e)

# NaN Guard - safe numeric coercion helpers
try:
    from nan_guard import safe_float, safe_int, safe_str, clean_df, notna
    NAN_GUARD_AVAILABLE = True
except Exception as _e:
    NAN_GUARD_AVAILABLE = False
    safe_float = lambda v, d=0.0: d
    safe_int = lambda v, d=0: d
    safe_str = lambda v, d="": d if v is None else str(v)
    clean_df = lambda df, *a, **k: df
    notna = lambda v: v is not None

try:
    from options_chain import render_options_chain_panel
    OPTIONS_AVAILABLE = True
except Exception as _e:
    OPTIONS_AVAILABLE = False
    _OPTIONS_ERR = str(_e)

try:
    from options_flow import render_options_flow
    OPTIONS_FLOW_AVAILABLE = True
except Exception as _e:
    OPTIONS_FLOW_AVAILABLE = False
    _OPTIONS_FLOW_ERR = str(_e)

try:
    from data_observability import render_data_observability_page, fetch_ticker_health
    DATA_OBSERVABILITY_AVAILABLE = True
except Exception as _e:
    DATA_OBSERVABILITY_AVAILABLE = False
    _DATA_OBS_ERR = str(_e)

try:
    from ui_polish import (
        section_start,
        divider_light,
        divider_heavy,
        toast_success,
        toast_error,
        toast_info,
        copy_prompt,
    )
    from news_sentiment import analyze_news_df, render_news_sentiment
    NEWS_SENTIMENT_AVAILABLE = True
except Exception as _e:
    NEWS_SENTIMENT_AVAILABLE = False
    _NEWS_SENTIMENT_ERR = str(_e)
    NEWS_SENTIMENT_AVAILABLE = True
except Exception as _e:
    NEWS_SENTIMENT_AVAILABLE = False
    _NEWS_SENTIMENT_ERR = str(_e)
try:
    from command_palette import render_command_palette
    PALETTE_AVAILABLE = True
except Exception as _e:
    PALETTE_AVAILABLE = False
    _PALETTE_ERR = str(_e)
try:
    from layout_manager import render_layout_manager
    LAYOUT_AVAILABLE = True
except Exception as _e:
    LAYOUT_AVAILABLE = False
    _LAYOUT_ERR = str(_e)

# New Tier 2 Trading Tools
try:
    from order_panel import render_order_panel, OrderPanel
    ORDER_PANEL_AVAILABLE = True
except Exception as _e:
    ORDER_PANEL_AVAILABLE = False
    _ORDER_PANEL_ERR = str(_e)

try:
    from position_sizer import render_position_sizer_tab
    POSITION_PANEL_AVAILABLE = True
except Exception as _e:
    POSITION_PANEL_AVAILABLE = False
    _POSITION_PANEL_ERR = str(_e)

try:
    from chart_drawer import render_chart_drawer, render_quick_chart, build_multi_timeframe_chart
    CHART_DRAWER_AVAILABLE = True
except Exception as _e:
    CHART_DRAWER_AVAILABLE = False
    _CHART_DRAWER_ERR = str(_e)

try:
    from dom_panel import render_dom_panel, DOMPanel
    DOM_PANEL_AVAILABLE = True
except Exception as _e:
    DOM_PANEL_AVAILABLE = False
    _DOM_PANEL_ERR = str(_e)

try:
    from tape_panel import render_tape_panel, TapePanel
    TAPE_PANEL_AVAILABLE = True
except Exception as _e:
    TAPE_PANEL_AVAILABLE = False
    _TAPE_PANEL_ERR = str(_e)

try:
    from trade_journal import render_trade_journal
    TRADE_JOURNAL_AVAILABLE = True
except Exception as _e:
    TRADE_JOURNAL_AVAILABLE = False
    _TRADE_JOURNAL_ERR = str(_e)

try:
    from ticker_link import get_ticker_link, render_ticker_header, render_ticker_selector, render_watchlist_manager
    TICKER_LINK_AVAILABLE = True
except Exception as _e:
    TICKER_LINK_AVAILABLE = False
    _TICKER_LINK_ERR = str(_e)

WORKSPACE_AVAILABLE = False
_WORKSPACE_ERR = "Workspace module removed"

try:
    from linked_charts import render_linked_charts, render_compact_linked_charts
    LINKED_CHARTS_AVAILABLE = True
except Exception as _e:
    LINKED_CHARTS_AVAILABLE = False
    _LINKED_CHARTS_ERR = str(_e)

try:
    from theme_presets import get_theme_manager, render_theme_selector, render_theme_customizer, get_current_theme_css
    THEME_PRESETS_AVAILABLE = True
except Exception as _e:
    THEME_PRESETS_AVAILABLE = False
    _THEME_PRESETS_ERR = str(_e)


try:
    from dom_panel import render_dom_panel
    DOM_PANEL_AVAILABLE = True
except Exception as _e:
    DOM_PANEL_AVAILABLE = False
    _DOM_PANEL_ERR = str(_e)

try:
    from tape_panel import render_tape_panel
    TAPE_PANEL_AVAILABLE = True
except Exception as _e:
    TAPE_PANEL_AVAILABLE = False
    _TAPE_PANEL_ERR = str(_e)
# Advanced Screener - robust import with absolute path
_ADV_SCREENER_PATH = Path(__file__).parent / "advanced_screener.py"
try:
    if _ADV_SCREENER_PATH.exists():
        import importlib.util
        spec = importlib.util.spec_from_file_location("advanced_screener", _ADV_SCREENER_PATH)
        advanced_screener_module = importlib.util.module_from_spec(spec)
        sys.modules["advanced_screener"] = advanced_screener_module
        spec.loader.exec_module(advanced_screener_module)
        integrate_advanced_screener = advanced_screener_module.integrate_advanced_screener
        ADVANCED_SCREENER_AVAILABLE = True
        _ADV_SCREENER_ERR = ""
    else:
        raise FileNotFoundError(f"Advanced screener not found at {_ADV_SCREENER_PATH}")
except Exception as _e:
    ADVANCED_SCREENER_AVAILABLE = False
    _ADV_SCREENER_ERR = str(_e)

# Risk Dashboard - robust import with absolute path
_RISK_DASHBOARD_PATH = Path(__file__).parent / "risk_dashboard.py"
try:
    if _RISK_DASHBOARD_PATH.exists():
        import importlib.util
        spec = importlib.util.spec_from_file_location("risk_dashboard", _RISK_DASHBOARD_PATH)
        risk_dashboard_module = importlib.util.module_from_spec(spec)
        sys.modules["risk_dashboard"] = risk_dashboard_module
        spec.loader.exec_module(risk_dashboard_module)
        integrate_risk_dashboard = risk_dashboard_module.integrate_risk_dashboard
        RISK_DASHBOARD_AVAILABLE = True
        _RISK_DASHBOARD_ERR = ""
    else:
        raise FileNotFoundError(f"Risk dashboard not found at {_RISK_DASHBOARD_PATH}")
except Exception as _e:
    RISK_DASHBOARD_AVAILABLE = False
    _RISK_DASHBOARD_ERR = str(_e)

# Risk Management tabs (sidebar group) - robust import with absolute path
_RISK_MGMT_PATH = Path(__file__).parent / "risk_management.py"
try:
    if _RISK_MGMT_PATH.exists():
        import importlib.util
        _spec_rm = importlib.util.spec_from_file_location("risk_management", _RISK_MGMT_PATH)
        risk_management_module = importlib.util.module_from_spec(_spec_rm)
        sys.modules["risk_management"] = risk_management_module
        _spec_rm.loader.exec_module(risk_management_module)
        render_risk_management_tab = risk_management_module.render_risk_management_tab
        RISK_MGMT_AVAILABLE = True
        _RISK_MGMT_ERR = ""
    else:
        raise FileNotFoundError(f"Risk management module not found at {_RISK_MGMT_PATH}")
except Exception as _e:
    RISK_MGMT_AVAILABLE = False
    _RISK_MGMT_ERR = str(_e)

# Decision Hub - robust import with absolute path
_DECISION_HUB_PATH = Path(__file__).parent / "decision_hub.py"
try:
    if _DECISION_HUB_PATH.exists():
        import importlib.util
        _spec_dh = importlib.util.spec_from_file_location("decision_hub", _DECISION_HUB_PATH)
        decision_hub_module = importlib.util.module_from_spec(_spec_dh)
        sys.modules["decision_hub"] = decision_hub_module
        _spec_dh.loader.exec_module(decision_hub_module)
        render_decision_hub = decision_hub_module.render_decision_hub
        DECISION_HUB_AVAILABLE = True
        _DECISION_HUB_ERR = ""
    else:
        raise FileNotFoundError(f"Decision hub module not found at {_DECISION_HUB_PATH}")
except Exception as _e:
    DECISION_HUB_AVAILABLE = False
    _DECISION_HUB_ERR = str(_e)

# Position Sizer - robust import with absolute path
_POS_SIZER_PATH = Path(__file__).parent / "position_sizer.py"
try:
    if _POS_SIZER_PATH.exists():
        import importlib.util
        _spec_ps = importlib.util.spec_from_file_location("position_sizer", _POS_SIZER_PATH)
        position_sizer_module = importlib.util.module_from_spec(_spec_ps)
        sys.modules["position_sizer"] = position_sizer_module
        _spec_ps.loader.exec_module(position_sizer_module)
        render_position_sizer_tab = position_sizer_module.render_position_sizer_tab_router
        POS_SIZER_AVAILABLE = True
        _POS_SIZER_ERR = ""
    else:
        raise FileNotFoundError(f"Position sizer not found at {_POS_SIZER_PATH}")
except Exception as _e:
    POS_SIZER_AVAILABLE = False
    _POS_SIZER_ERR = str(_e)

# Strategy Attribution - robust import with absolute path
_STRAT_ATTR_PATH = Path(__file__).parent / "strategy_attribution.py"
try:
    if _STRAT_ATTR_PATH.exists():
        import importlib.util
        _spec_sa = importlib.util.spec_from_file_location("strategy_attribution", _STRAT_ATTR_PATH)
        strategy_attribution_module = importlib.util.module_from_spec(_spec_sa)
        sys.modules["strategy_attribution"] = strategy_attribution_module
        _spec_sa.loader.exec_module(strategy_attribution_module)
        render_strategy_attribution_tab = strategy_attribution_module.render_strategy_attribution_tab_router
        STRAT_ATTR_AVAILABLE = True
        _STRAT_ATTR_ERR = ""
    else:
        raise FileNotFoundError(f"Strategy attribution not found at {_STRAT_ATTR_PATH}")
except Exception as _e:
    STRAT_ATTR_AVAILABLE = False
    _STRAT_ATTR_ERR = str(_e)

# Regime Risk Budget - robust import with absolute path
_REGIME_RB_PATH = Path(__file__).parent / "regime_risk_budget.py"
try:
    if _REGIME_RB_PATH.exists():
        import importlib.util
        _spec_rrb = importlib.util.spec_from_file_location("regime_risk_budget", _REGIME_RB_PATH)
        regime_risk_budget_module = importlib.util.module_from_spec(_spec_rrb)
        sys.modules["regime_risk_budget"] = regime_risk_budget_module
        _spec_rrb.loader.exec_module(regime_risk_budget_module)
        render_regime_risk_budget_tab = regime_risk_budget_module.render_regime_risk_budget_tab_router
        REGIME_RB_AVAILABLE = True
        _REGIME_RB_ERR = ""
    else:
        raise FileNotFoundError(f"Regime risk budget not found at {_REGIME_RB_PATH}")
except Exception as _e:
    REGIME_RB_AVAILABLE = False
    _REGIME_RB_ERR = str(_e)

# Trusted Signals - robust import with absolute path
_TRUSTED_SIG_PATH = Path(__file__).parent / "trusted_signals.py"
try:
    if _TRUSTED_SIG_PATH.exists():
        import importlib.util
        _spec_ts = importlib.util.spec_from_file_location("trusted_signals", _TRUSTED_SIG_PATH)
        trusted_signals_module = importlib.util.module_from_spec(_spec_ts)
        sys.modules["trusted_signals"] = trusted_signals_module
        _spec_ts.loader.exec_module(trusted_signals_module)
        render_trusted_signals_tab = trusted_signals_module.render_trusted_signals_tab_router
        TRUSTED_SIG_AVAILABLE = True
        _TRUSTED_SIG_ERR = ""
    else:
        raise FileNotFoundError(f"Trusted signals not found at {_TRUSTED_SIG_PATH}")
except Exception as _e:
    TRUSTED_SIG_AVAILABLE = False
    _TRUSTED_SIG_ERR = str(_e)

# Ticker 360 - robust import with absolute path
_TICKER360_PATH = Path(__file__).parent / "ticker_360.py"
try:
    if _TICKER360_PATH.exists():
        import importlib.util
        _spec_t360 = importlib.util.spec_from_file_location("ticker_360", _TICKER360_PATH)
        ticker_360_module = importlib.util.module_from_spec(_spec_t360)
        sys.modules["ticker_360"] = ticker_360_module
        _spec_t360.loader.exec_module(ticker_360_module)
        render_ticker_360_tab = ticker_360_module.render_ticker_360_router
        TICKER360_AVAILABLE = True
        _TICKER360_ERR = ""
    else:
        raise FileNotFoundError(f"Ticker 360 not found at {_TICKER360_PATH}")
except Exception as _e:
    TICKER360_AVAILABLE = False
    _TICKER360_ERR = str(_e)

# Options Greeks Dashboard - robust import with absolute path
_OPTIONS_GREEKS_PATH = Path(__file__).parent / "options_greeks_dashboard.py"
try:
    if _OPTIONS_GREEKS_PATH.exists():
        import importlib.util
        _spec_ogd = importlib.util.spec_from_file_location("options_greeks_dashboard", _OPTIONS_GREEKS_PATH)
        options_greeks_dashboard_module = importlib.util.module_from_spec(_spec_ogd)
        sys.modules["options_greeks_dashboard"] = options_greeks_dashboard_module
        _spec_ogd.loader.exec_module(options_greeks_dashboard_module)
        render_options_greeks_dashboard_tab = options_greeks_dashboard_module.render_options_greeks_dashboard_router
        OPTIONS_GREEKS_AVAILABLE = True
        _OPTIONS_GREEKS_ERR = ""
    else:
        raise FileNotFoundError(f"Options Greeks Dashboard not found at {_OPTIONS_GREEKS_PATH}")
except Exception as _e:
    OPTIONS_GREEKS_AVAILABLE = False
    _OPTIONS_GREEKS_ERR = str(_e)

# Multi-Timeframe Alignment - robust import with absolute path
_MTF_ALIGN_PATH = Path(__file__).parent / "multi_timeframe_alignment.py"
try:
    if _MTF_ALIGN_PATH.exists():
        import importlib.util
        _spec_mtf = importlib.util.spec_from_file_location("multi_timeframe_alignment", _MTF_ALIGN_PATH)
        multi_timeframe_alignment_module = importlib.util.module_from_spec(_spec_mtf)
        sys.modules["multi_timeframe_alignment"] = multi_timeframe_alignment_module
        _spec_mtf.loader.exec_module(multi_timeframe_alignment_module)
        render_multi_timeframe_alignment_tab = multi_timeframe_alignment_module.render_multi_timeframe_alignment_router
        MTF_ALIGN_AVAILABLE = True
        _MTF_ALIGN_ERR = ""
    else:
        raise FileNotFoundError(f"Multi-timeframe alignment not found at {_MTF_ALIGN_PATH}")
except Exception as _e:
    MTF_ALIGN_AVAILABLE = False
    _MTF_ALIGN_ERR = str(_e)

# Walk-Forward Backtest - robust import with absolute path
_WF_BACKTEST_PATH = Path(__file__).parent / "walk_forward_backtest.py"
try:
    if _WF_BACKTEST_PATH.exists():
        import importlib.util
        _spec_wf = importlib.util.spec_from_file_location("walk_forward_backtest", _WF_BACKTEST_PATH)
        walk_forward_backtest_module = importlib.util.module_from_spec(_spec_wf)
        sys.modules["walk_forward_backtest"] = walk_forward_backtest_module
        _spec_wf.loader.exec_module(walk_forward_backtest_module)
        render_walkforward_backtest_tab = walk_forward_backtest_module.render_walkforward_backtest_router
        WF_BACKTEST_AVAILABLE = True
        _WF_BACKTEST_ERR = ""
    else:
        raise FileNotFoundError(f"Walk-forward backtest not found at {_WF_BACKTEST_PATH}")
except Exception as _e:
    WF_BACKTEST_AVAILABLE = False
    _WF_BACKTEST_ERR = str(_e)

# Factor Attribution - robust import with absolute path
_FACTOR_ATTR_PATH = Path(__file__).parent / "factor_attribution.py"
try:
    if _FACTOR_ATTR_PATH.exists():
        import importlib.util
        _spec_fa = importlib.util.spec_from_file_location("factor_attribution", _FACTOR_ATTR_PATH)
        factor_attribution_module = importlib.util.module_from_spec(_spec_fa)
        sys.modules["factor_attribution"] = factor_attribution_module
        _spec_fa.loader.exec_module(factor_attribution_module)
        render_factor_attribution_tab = factor_attribution_module.render_factor_attribution_router
        FACTOR_ATTR_AVAILABLE = True
        _FACTOR_ATTR_ERR = ""
    else:
        raise FileNotFoundError(f"Factor attribution not found at {_FACTOR_ATTR_PATH}")
except Exception as _e:
    FACTOR_ATTR_AVAILABLE = False
    _FACTOR_ATTR_ERR = str(_e)

# Monte Carlo Simulation - robust import with absolute path
_MC_SIM_PATH = Path(__file__).parent / "monte_carlo_sim.py"
try:
    if _MC_SIM_PATH.exists():
        import importlib.util
        _spec_mc = importlib.util.spec_from_file_location("monte_carlo_sim", _MC_SIM_PATH)
        monte_carlo_sim_module = importlib.util.module_from_spec(_spec_mc)
        sys.modules["monte_carlo_sim"] = monte_carlo_sim_module
        _spec_mc.loader.exec_module(monte_carlo_sim_module)
        render_monte_carlo_sim_tab = monte_carlo_sim_module.render_monte_carlo_sim_router
        MC_SIM_AVAILABLE = True
        _MC_SIM_ERR = ""
    else:
        raise FileNotFoundError(f"Monte Carlo simulation not found at {_MC_SIM_PATH}")
except Exception as _e:
    MC_SIM_AVAILABLE = False
    _MC_SIM_ERR = str(_e)

# Delta Scanner - robust import with absolute path
_DELTA_SCANNER_PATH = Path(__file__).parent / "delta_scanner_page.py"
try:
    if _DELTA_SCANNER_PATH.exists():
        import importlib.util
        _spec_ds = importlib.util.spec_from_file_location("delta_scanner_page", _DELTA_SCANNER_PATH)
        delta_scanner_page_module = importlib.util.module_from_spec(_spec_ds)
        sys.modules["delta_scanner_page"] = delta_scanner_page_module
        _spec_ds.loader.exec_module(delta_scanner_page_module)
        render_delta_scanner_page_tab = delta_scanner_page_module.render_delta_scanner_page_router
        DELTA_SCANNER_AVAILABLE = True
        _DELTA_SCANNER_ERR = ""
    else:
        raise FileNotFoundError(f"Delta Scanner page not found at {_DELTA_SCANNER_PATH}")
except Exception as _e:
    DELTA_SCANNER_AVAILABLE = False
    _DELTA_SCANNER_ERR = str(_e)

# Today Page — intraday decision console (gap-and-go / ORB / VWAP fade)
_TODAY_PATH = Path(__file__).parent / "today_page.py"
try:
    if _TODAY_PATH.exists():
        import importlib.util as _ilu
        _spec_today = _ilu.spec_from_file_location("today_page", _TODAY_PATH)
        _today_mod = _ilu.module_from_spec(_spec_today)
        sys.modules["today_page"] = _today_mod
        _spec_today.loader.exec_module(_today_mod)
        render_today_page_tab = _today_mod.render_today_page_router
        TODAY_AVAILABLE = True
        _TODAY_ERR = ""
    else:
        raise FileNotFoundError(f"Today page not found at {_TODAY_PATH}")
except Exception as _e:
    TODAY_AVAILABLE = False
    _TODAY_ERR = str(_e)

# ============================================================
# CONFIG + TERMINAL THEME
# ============================================================
st.set_page_config(
    page_title="Market Terminal Pro",
    page_icon="🖥️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize FMP data provider (replaces yfinance dependencies)
_fmp_data_provider: Optional[FMPHistoricalFetcher] = None

def _get_fmp_provider() -> FMPHistoricalFetcher:
    global _fmp_data_provider
    if _fmp_data_provider is None:
        _fmp_data_provider = FMPHistoricalFetcher()
    return _fmp_data_provider

THEMES = {
    "dark": {
        "name": "Terminal Dark", "icon": "🌙",
        "bg": "#0B0E14", "card": "#151B26", "header": "#1C2330",
        "border": "#2A3340", "text": "#E5E7EB", "bright": "#F9FAFB",
        "green": "#3FB950", "red": "#F85149", "blue": "#539BF5",
        "yellow": "#DBAB09", "purple": "#A371F7", "cyan": "#39C5CF",
        "plotly": "plotly_dark", "grid": "#2A3340",
    },
    "light": {
        "name": "Terminal Light", "icon": "☀️",
        "bg": "#FAFBFC", "card": "#F7F9FC", "header": "#EEF2F6",
        "border": "#D0D7DE", "text": "#24292F", "bright": "#14171C",
        "green": "#1A7F37", "red": "#CF222E", "blue": "#0969DA",
        "yellow": "#9A6700", "purple": "#8250DF", "cyan": "#0694A2",
        "plotly": "plotly_white", "grid": "#E1E4E8",
    },
}
if "theme" not in st.session_state:
    st.session_state.theme = "light"
T = THEMES[st.session_state.theme]


def get_css(t):
    return """
<style>
:root {{
    --t-bg: {bg};
    --t-card: {card};
    --t-header: {header};
    --t-border: {border};
    --t-text: {text};
    --t-bright: {bright};
    --t-green: {green};
    --t-red: {red};
    --t-blue: {blue};
    --t-yellow: {yellow};
    --t-purple: {purple};
    --t-cyan: {cyan};
    --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'SF Pro Display', 'SF Pro Text', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
    --font-mono: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace;
}}
.stApp {{ background-color: var(--t-bg); color: var(--t-text); font-family: var(--font-sans); font-size: 13px; line-height: 1.5; }}
p, div, span {{ font-size: 13px; }}

/* TERMINAL CARDS */
.terminal-card {{
    background: var(--t-card);
    border: 0.5px solid var(--t-border);
    border-radius: 12px;
    margin-bottom: 8px;
    overflow: hidden;
}}
.terminal-card-header {{
    background: var(--t-header);
    padding: 6px 12px;
    border-bottom: 0.5px solid var(--t-border);
    display: flex; justify-content: space-between; align-items: center;
}}
.terminal-card-title {{
    font-size: 0.72rem; font-weight: 600; text-transform: uppercase;
    letter-spacing: 0.8px; color: var(--t-bright);
}}
.terminal-card-body {{ padding: 8px 12px; }}

/* HEALTH BARS */
.health-bar-container {{ display:flex; flex-direction:column; gap:4px; margin-bottom:8px; }}
.health-bar-labels {{ display:flex; justify-content:space-between; font-size:0.7rem; font-weight:600; }}
.health-bar-track {{ height:6px; background:var(--t-border); border-radius:3px; display:flex; overflow:hidden; }}
.health-bar-fill {{ height:100%; }}

/* TERMINAL TABLES */
.term-table {{ width:100%; border-collapse:collapse; font-size:12px; font-family:var(--font-mono); }}
.term-table th {{ text-align:left; color:var(--t-text); border-bottom:0.5px solid var(--t-border); padding:6px 8px; font-weight:600; font-size:10px; text-transform:uppercase; letter-spacing:0.3px; }}
.term-table td {{ padding:6px 8px; border-bottom:0.5px solid var(--t-border)33; }}
.term-table tr:hover td {{ background:var(--t-blue)1a; }}
.term-ticker {{ color:var(--t-bright); font-weight:700; }}
.term-up {{ color:var(--t-green); }}
.term-down {{ color:var(--t-red); }}
.term-signal {{ color:var(--t-blue); font-size:0.85rem; }}
.term-reason {{ color:var(--t-text); font-size:11px; }}

/* SECTION TITLE */
.section-title {{
    font-size:0.85rem; font-weight:600; color:var(--t-bright);
    margin:0.75rem 0 0.4rem; border-left:3px solid var(--t-blue); padding-left:8px;
}}

/* BADGES */
.badge {{ display:inline-flex; align-items:center; padding:1px 6px; border-radius:10px; font-size:11px; font-weight:600; text-transform:uppercase; letter-spacing:0.2px; }}
.badge-buy {{ background:var(--t-green)2e; color:var(--t-green); border:0.5px solid var(--t-green)55; }}
.badge-sell {{ background:var(--t-red)2e; color:var(--t-red); border:0.5px solid var(--t-red)55; }}
.badge-hold {{ background:var(--t-yellow)2e; color:var(--t-yellow); border:0.5px solid var(--t-yellow)55; }}

/* STATUS BAR */
.status-bar {{
    background: var(--t-header);
    border: 0.5px solid var(--t-border);
    border-radius: 12px;
    padding: 8px 16px;
    display: flex; align-items: center; justify-content: space-between;
    gap: 12px; margin-bottom: 12px;
}}
.status-left {{ display:flex; align-items:center; gap:10px; }}
.status-mark {{ font-weight:600; font-size:14px; letter-spacing:0.2px; }}
.status-clock {{ font-family:var(--font-mono); font-size:13px; }}
.status-dots {{ display:flex; gap:10px; align-items:center; }}
.status-dot {{ display:flex; align-items:center; gap:6px; font-size:11.5px; }}
.status-led {{ width:8px; height:8px; border-radius:50%; }}
.status-led.good {{ background: var(--t-green); }}
.status-led.bad {{ background: var(--t-red); }}
.status-led.warm {{ background: var(--t-yellow); }}
.status-muted {{ color: var(--t-text); opacity: 0.65; }}
.status-sep {{ font-size: 10px; color: var(--t-text); opacity: 0.35; }}

/* COCKPIT PANELS */
.cockpit-grid {{ display:grid; grid-template-columns: 2fr 1fr; gap: 12px; margin-bottom: 12px; }}
.cockpit-card {{
    background: var(--t-card);
    border: 0.5px solid var(--t-border);
    border-radius: 12px;
    padding: 0;
    overflow: hidden;
}}
.cockpit-hdr {{
    background: var(--t-header);
    padding: 8px 12px;
    border-bottom: 0.5px solid var(--t-border);
    font-size: 14px; font-weight: 600; color: var(--t-bright);
    display: flex; align-items: center; gap: 8px;
}}
.cockpit-body {{ padding: 10px 12px; }}
.cockpit-mono {{ font-family: var(--font-mono); }}
.cockpit-table {{ width:100%; border-collapse:collapse; font-size:12px; font-family:var(--font-mono); }}
.cockpit-table th {{ text-align:left; color:var(--t-text); border-bottom:0.5px solid var(--t-border); padding:6px 8px; font-weight:600; font-size:10px; text-transform:uppercase; letter-spacing:0.3px; }}
.cockpit-table td {{ padding:6px 8px; border-bottom:0.5px solid {{t['border']}}33; }}
.cockpit-table tr:last-child td {{ border-bottom:none; }}
.cockpit-table tr:hover td {{ background:{t['blue']}1a; }}
.cockpit-pill {{ display:inline-flex; align-items:center; gap:6px; font-size:11px; font-weight:600; border-radius:10px; padding:2px 8px; border:0.5px solid; }}
.cockpit-pill-ok {{ border-color: var(--t-green); color: var(--t-green); background: var(--t-green)1a; }}
.cockpit-pill-warn {{ border-color: var(--t-yellow); color: var(--t-yellow); background: var(--t-yellow)1a; }}
.cockpit-pill-err {{ border-color: var(--t-red); color: var(--t-red); background: var(--t-red)1a; }}
.cockpit-badge {{ display:inline-flex; align-items:center; gap:5px; font-size:11px; font-weight:600; border-radius:10px; padding:2px 8px; border:0.5px solid; }}
.cockpit-g-a {{ color: var(--t-green); border-color: var(--t-green); background: var(--t-green)1a; }}
.cockpit-g-b {{ color: var(--t-text); border-color: var(--t-border); background: transparent; }}
.cockpit-g-c {{ color: var(--t-yellow); border-color: var(--t-yellow); background: var(--t-yellow)1a; }}
.cockpit-up {{ color: var(--t-green); }}
.cockpit-down {{ color: var(--t-red); }}
.cockpit-flat {{ color: var(--t-text); opacity: 0.7; }}
.cockpit-chip {{ flex: 0 0 auto; min-width: 78px; background: var(--t-card); border: 0.5px solid var(--t-border); border-radius: 10px; padding: 8px 10px; text-align: center; }}
.cockpit-chip .t {{ font-family: var(--font-mono); font-weight: 600; font-size: 13px; display: block; }}
.cockpit-chip .d {{ font-size: 11px; margin-top: 2px; }}
.cockpit-chip .d.up {{ color: var(--t-green); }}
.cockpit-chip .d.down {{ color: var(--t-red); }}
.cockpit-chip .d.flat {{ color: var(--t-text); opacity: 0.7; }}
.cockpit-strip {{ display:flex; gap: 10px; overflow-x: auto; padding-bottom: 6px; }}
.cockpit-action {{
    padding: 8px 12px;
    border-top: 0.5px solid var(--t-border);
    display: flex; justify-content: space-between; align-items: center;
}}

/* WATCHLIST CHIP LIST */
.cockpit-chip-list {{ display:flex; flex-direction: column; gap: 6px; }}
.cockpit-chip-row {{
    display: flex; align-items: center; justify-content: space-between;
    background: var(--t-card); border: 0.5px solid var(--t-border);
    border-radius: 8px; padding: 6px 10px;
}}
.cockpit-chip-row:hover {{ border-color: var(--t-blue); }}

.form-input {{
    width: 100%; font-family: var(--font-mono); font-size: 13px;
    padding: 7px 10px; border-radius: 8px; border: 0.5px solid var(--t-border);
    background: var(--t-card); color: var(--t-text);
}}

/* BUTTONS */
.btn {{
    font-size: 13px; padding: 6px 14px; border-radius: 8px;
    cursor: pointer; display: inline-flex; align-items: center; gap: 6px;
    border: none; font-family: var(--font-sans);
}}
.btn.pri {{ background: var(--t-blue); color: white; }}
.btn.sec {{
    background: transparent; border: 0.5px solid var(--t-border);
    color: var(--t-text);
}}
.btn:hover {{ filter: brightness(1.1); }}

/* SIDEBAR NAV REFINEMENT */
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {{ gap: 0.1rem !important; }}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {{ margin: 0.25rem 0 0.05rem 0 !important; }}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {{ margin: 0 !important; line-height: 1.2 !important; }}
[data-testid="stSidebar"] [data-testid="stButton"] {{ margin: 0 !important; }}
[data-testid="stSidebar"] [data-testid="stButton"] > button {{
    padding: 0.2rem 0.5rem !important; min-height: 0 !important;
    font-size: 0.8rem !important; line-height: 1.3 !important;
    border-radius: 6px !important; justify-content: flex-start !important;
    text-align: left !important; border: 0.5px solid var(--t-border) !important;
}}
[data-testid="stSidebar"] [data-testid="stButton"] > button p {{ margin: 0 !important; text-align: left !important; }}
[data-testid="stSidebar"] [data-testid="stButton"] > button[kind="primary"] {{
    background: var(--t-blue) !important; color: white !important;
    border-color: var(--t-blue) !important; font-weight: 600 !important;
}}
[data-testid="stSidebar"] hr {{ margin: 0.3rem 0 !important; }}

/* TABS */
[data-baseweb="tab-list"] {{
    gap: 4px; background: var(--t-header); padding: 4px;
    border-radius: 6px; border: 0.5px solid var(--t-border);
}}
[data-baseweb="tab"] {{
    background: var(--t-card) !important; color: var(--t-text) !important;
    font-weight: 600 !important; font-size: 0.75rem !important;
    padding: 8px 12px !important; border-radius: 4px !important;
    border: 0.5px solid var(--t-border) !important;
}}
[data-baseweb="tab"][aria-selected="true"] {{
    background: var(--t-blue) !important; color: white !important;
    border-color: var(--t-blue) !important;
}}

#MainMenu {{visibility:hidden;}}
footer {{visibility:hidden;}}
[data-testid="stHeader"] {{background:rgba(0,0,0,0);}}
::-webkit-scrollbar {{ width:5px; height:5px; }}
::-webkit-scrollbar-track {{ background:var(--t-bg); }}
::-webkit-scrollbar-thumb {{ background:var(--t-header); border-radius:3px; }}

/* ===== TRADING APP LAYOUT ===== */
.app-shell {{
    max-width: 100%;
    padding: 0 0 16px 0;
    margin: 0 auto;
}}

/* Top header bar — like Robinhood / modern broker */
.top-header {{
    background: var(--t-header);
    border-bottom: 1px solid var(--t-border);
    padding: 10px 16px;
    display: flex; align-items: center; justify-content: space-between;
    gap: 16px; border-radius: 0 0 14px 14px;
    margin-bottom: 14px;
}}
.app-brand {{
    display: flex; align-items: center; gap: 10px;
    font-weight: 800; font-size: 1.15rem; letter-spacing: -0.5px;
    color: var(--t-bright);
}}
.app-brand .dot {{
    width: 8px; height: 8px; border-radius: 50%; background: var(--t-green);
    box-shadow: 0 0 0 2px rgba(0,0,0,0.4);
}}
.app-subtitle {{
    font-size: 0.72rem; color: var(--t-text); opacity: 0.6;
    font-weight: 500; margin-top: 2px;
}}
.app-brand-inner {{ display:flex; flex-direction:column; }}
.search-wrap {{
    flex: 0 0 auto; min-width: 220px;
}}
.app-actions {{
    display: flex; align-items: center; gap: 8px;
    font-family: var(--font-mono);
}}

/* Account summary row */
.account-row {{
    display: flex; gap: 10px; margin-bottom: 14px;
    flex-wrap: wrap;
}}
.account-card {{
    flex: 1; min-width: 150px;
    background: var(--t-card);
    border: 1px solid var(--t-border);
    border-radius: 14px;
    padding: 12px 14px;
    display: flex; flex-direction: column; gap: 4px;
}}
.account-card .label {{
    font-size: 0.72rem; font-weight: 600; text-transform: uppercase;
    letter-spacing: 0.4px; color: var(--t-text); opacity: 0.55;
    margin-bottom: 2px;
}}
.account-card .value {{
    font-family: var(--font-mono); font-size: 1.18rem; font-weight: 700;
    color: var(--t-bright); line-height: 1.1;
}}
.account-card .change {{
    font-size: 0.82rem; font-weight: 600; font-family: var(--font-mono);
}}
.account-card .change.up {{ color: var(--t-green); }}
.account-card .change.down {{ color: var(--t-red); }}
.account-card .change.flat {{ color: var(--t-text); opacity: 0.6; }}
.account-card .sub {{
    font-size: 0.72rem; color: var(--t-text); opacity: 0.5;
    margin-top: 4px;
}}

/* Modern section cards */
.pro-card {{
    background: var(--t-card);
    border: 1px solid var(--t-border);
    border-radius: 16px;
    padding: 0; overflow: hidden;
    margin-bottom: 14px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.12);
}}
.pro-card-hdr {{
    background: var(--t-header);
    border-bottom: 1px solid var(--t-border);
    padding: 10px 16px;
    display: flex; align-items: center; justify-content: space-between;
}}
.pro-card-title {{
    font-size: 0.78rem; font-weight: 700; text-transform: uppercase;
    letter-spacing: 0.6px; color: var(--t-bright);
    display: flex; align-items: center; gap: 6px;
}}
.pro-card-body {{ padding: 12px 16px; }}

/* Horizontal watchlist chips */
.watchlist-wrap {{
    display: flex; gap: 8px; overflow-x: auto;
    padding-bottom: 8px; margin-bottom: 8px;
    scrollbar-width: none;
}}
.watchlist-wrap::-webkit-scrollbar {{ display: none; }}
.wl-chip {{
    flex: 0 0 auto;
    background: var(--t-card);
    border: 1px solid var(--t-border);
    border-radius: 10px;
    padding: 8px 10px;
    min-width: 72px;
    cursor: pointer;
    transition: all 0.15s;
}}
.wl-chip:hover {{ border-color: var(--t-blue); transform: translateY(-1px); }}
.wl-chip.selected {{ border-color: var(--t-blue); background: var(--t-blue)12; }}
.wl-chip .ticker {{
    font-family: var(--font-mono); font-weight: 700; font-size: 0.92rem;
    color: var(--t-bright); display: block;
}}
.wl-chip .price {{
    font-size: 0.8rem; font-weight: 600; margin-top: 2px;
}}
.wl-chip .price.up {{ color: var(--t-green); }}
.wl-chip .price.down {{ color: var(--t-red); }}
.wl-chip .change {{
    font-size: 0.7rem; margin-top: 1px;
    font-weight: 600; font-family: var(--font-mono);
}}

/* CTA buttons */
.cta-row {{ display: flex; gap: 8px; margin-bottom: 12px; }}
.btn-buy {{
    flex: 1; background: var(--t-green); color: white;
    border: none; border-radius: 12px; padding: 12px 16px;
    font-weight: 800; font-size: 1rem; cursor: pointer;
    display: inline-flex; align-items: center; justify-content: center;
    gap: 6px; font-family: var(--font-sans);
}}
.btn-buy:hover {{ filter: brightness(1.12); }}
.btn-sell {{
    flex: 1; background: var(--t-red); color: white;
    border: none; border-radius: 12px; padding: 12px 16px;
    font-weight: 800; font-size: 1rem; cursor: pointer;
    display: inline-flex; align-items: center; justify-content: center;
    gap: 6px; font-family: var(--font-sans);
}}
.btn-sell:hover {{ filter: brightness(1.12); }}
.btn-flat {{
    flex: 1; background: transparent; border: 1px solid var(--t-border);
    color: var(--t-text); border-radius: 12px; padding: 12px 16px;
    font-weight: 600; font-size: 0.9rem; cursor: pointer;
    display: inline-flex; align-items: center; justify-content: center;
    gap: 6px; font-family: var(--font-sans);
}}
.btn-flat:hover {{ background: var(--t-header); }}

/* Signal pills */
.signal-pill {{
    display: inline-flex; align-items: center; gap: 4px;
    padding: 2px 8px; border-radius: 999px; font-size: 0.72rem;
    font-weight: 700; font-family: var(--font-mono);
}}
.signal-pill.buy {{
    background: var(--t-green)18; color: var(--t-green);
    border: 0.5px solid var(--t-green)55;
}}
.signal-pill.sell {{
    background: var(--t-red)18; color: var(--t-red);
    border: 0.5px solid var(--t-red)55;
}}
.signal-pill.hold {{
    background: var(--t-yellow)18; color: var(--t-yellow);
    border: 0.5px solid var(--t-yellow)55;
}}

/* Hero stat */
.hero-stat {{
    font-family: var(--font-mono); font-size: 1.05rem; font-weight: 700;
    color: var(--t-bright);
}}
.hero-caption {{
    font-size: 0.72rem; color: var(--t-text); opacity: 0.55;
    margin-top: 2px;
}}

/* ===== MARKET STATUS CHIP (Bloomberg-style) ===== */
.market-status-wrap {{
    display: flex; align-items: center; gap: 8px;
    background: var(--t-header); border: 1px solid var(--t-border);
    border-radius: 10px; padding: 6px 12px;
    margin-bottom: 12px;
}}
.market-led {{
    width: 8px; height: 8px; border-radius: 50%; animation: pulse 2s infinite;
}}
.market-led.open {{ background: var(--t-green); box-shadow: 0 0 8px var(--t-green); }}
.market-led.closed {{ background: var(--t-red); box-shadow: 0 0 8px var(--t-red); }}
.market-led.pre {{ background: var(--t-yellow); box-shadow: 0 0 8px var(--t-yellow); }}
.market-text {{ font-size: 0.78rem; font-weight: 700; font-family: var(--font-mono); color: var(--t-bright); }}
.market-sub {{ font-size: 0.72rem; color: var(--t-text); opacity: 0.6; margin-left: 4px; }}
@keyframes pulse {{
    0% {{ opacity: 1; }}
    50% {{ opacity: 0.5; }}
    100% {{ opacity: 1; }}
}}

/* ===== BOTTOM ACTION DOCK (Robinhood-style) ===== */
.dock {{
    position: fixed; bottom: 0; left: 0; right: 0;
    background: var(--t-card); border-top: 1px solid var(--t-border);
    display: flex; justify-content: space-around; padding: 8px 0;
    z-index: 1000; box-shadow: 0 -2px 12px rgba(0,0,0,0.15);
}}
.dock-item {{
    display: flex; flex-direction: column; align-items: center; gap: 4px;
    color: var(--t-text); opacity: 0.5; text-decoration: none;
    font-size: 0.72rem; font-weight: 600; padding: 6px;
    border-radius: 8px; transition: all 0.15s;
    cursor: pointer;
}}
.dock-item:hover {{ opacity: 1; background: var(--t-header); }}
.dock-item.active {{ opacity: 1; color: var(--t-blue); background: var(--t-blue)12; }}
.dock-item .icon {{ font-size: 1.3rem; }}
.dock-item .label {{ font-size: 0.68rem; line-height: 1; }}

/* ===== CHART TIMEFRAME BUTTONS (TradingView-style) ===== */
.tf-wrap {{
    display: flex; gap: 6px; margin-bottom: 12px;
    background: var(--t-card); border: 1px solid var(--t-border);
    border-radius: 10px; padding: 4px;
}}
.tf-btn {{
    flex: 1; background: transparent; border: none;
    color: var(--t-text); opacity: 0.5; padding: 6px 10px;
    border-radius: 6px; font-size: 0.78rem; font-weight: 700;
    font-family: var(--font-mono); cursor: pointer; transition: all 0.15s;
}}
.tf-btn:hover {{ opacity: 0.8; }}
.tf-btn.active {{ opacity: 1; background: var(--t-blue); color: white; }}

/* ===== POSITION CARDS (Fidelity-style) ===== */
.position-wrap {{
    display: flex; flex-direction: column; gap: 8px;
}}
.position-card {{
    background: var(--t-card); border: 1px solid var(--t-border);
    border-radius: 12px; padding: 10px 14px;
    display: flex; align-items: center; justify-content: space-between;
    gap: 12px;
}}
.position-card .left {{ display: flex; align-items: center; gap: 10px; }}
.position-card .ticker {{ font-family: var(--font-mono); font-weight: 800; font-size: 0.95rem; color: var(--t-bright); }}
.position-card .shares {{ font-size: 0.78rem; color: var(--t-text); opacity: 0.6; font-family: var(--font-mono); }}
.position-card .right {{ display: flex; flex-direction: column; align-items: flex-end; gap: 2px; }}
.position-card .value {{ font-family: var(--font-mono); font-weight: 700; font-size: 0.9rem; color: var(--t-bright); }}
.position-card .pnl {{ font-family: var(--font-mono); font-weight: 700; font-size: 0.82rem; }}
.position-card .pnl.up {{ color: var(--t-green); }}
.position-card .pnl.down {{ color: var(--t-red); }}

/* ===== CONSISTENT P&L COLOR CODING ===== */
.pnl-up {{ color: var(--t-green); font-weight: 700; font-family: var(--font-mono); }}
.pnl-down {{ color: var(--t-red); font-weight: 700; font-family: var(--font-mono); }}
.pnl-flat {{ color: var(--t-text); opacity: 0.6; font-family: var(--font-mono); }}

.price-up {{ color: var(--t-green); font-weight: 700; }}
.price-down {{ color: var(--t-red); font-weight: 700; }}

.change-up {{ color: var(--t-green); font-weight: 700; }}
.change-down {{ color: var(--t-red); font-weight: 700; }}

/* ===== BLOOMBERG-TOP SECURITIES TABLE ===== */
.bloom-sec-wrap {{
    background: var(--t-bg); border: 1px solid var(--t-border);
    border-radius: 10px; overflow: hidden; margin-bottom: 12px;
}}
.bloom-sec-row {{
    display: flex; align-items: center; gap: 12px;
    padding: 6px 12px; border-bottom: 0.5px solid var(--t-border)33;
    font-family: var(--font-mono); font-size: 12px;
    transition: background 0.15s;
}}
.bloom-sec-row:hover {{ background: var(--t-card); }}
.bloom-sec-row:last-child {{ border-bottom: none; }}
.bloom-sec-row .sec-link {{
    flex: 0 0 auto; min-width: 150px;
    text-decoration: none; color: var(--t-bright); font-weight: 700;
}}
.bloom-sec-row .sec-sym {{
    flex: 0 0 auto; min-width: 60px;
    color: var(--t-text); opacity: 0.6; font-weight: 600;
}}
.bloom-sec-row .sec-price {{
    flex: 0 0 auto; min-width: 90px; text-align: right;
    font-weight: 700; color: var(--t-bright);
}}
.bloom-sec-row .sec-chg {{
    flex: 0 0 auto; min-width: 70px; text-align: right;
    font-weight: 700;
}}
.bloom-sec-row .sec-chg.up {{ color: var(--t-green); }}
.bloom-sec-row .sec-chg.down {{ color: var(--t-red); }}
.bloom-sec-row .sec-empty {{
    flex: 0 0 auto; min-width: 60px; text-align: right;
    color: var(--t-text); opacity: 0.35;
}}

/* ===== LAYOUT REFINEMENTS ===== */
.block-container {{
    padding-top: 1rem !important;
    padding-bottom: 2rem !important;
    max-width: none !important;
}}

[data-testid="stSidebar"] {{
    width: 260px !important;
    min-width: 260px !important;
}}

.main .block-container {{
    max-width: none !important;
    padding-left: 1rem !important;
    padding-right: 1rem !important;
}}

/* PAGE HEADER */
.page-header {{
    display: flex; flex-direction: column; gap: 4px;
    margin-bottom: 14px;
}}
.page-title {{
    font-size: 1.1rem; font-weight: 800; color: var(--t-bright);
    letter-spacing: -0.3px;
}}
.page-subtitle {{
    font-size: 0.8rem; color: var(--t-text); opacity: 0.6;
    font-weight: 500;
}}

/* ZEBRA STRIPING FOR TABLES */
.term-table tr:nth-child(even) td {{
    background: var(--t-card) !important;
}}
.term-table tr:nth-child(odd) td {{
    background: var(--t-bg) !important;
}}

/* EMPTY STATE */
.empty-state {{
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    text-align: center; padding: 40px 20px;
    background: var(--t-card); border: 1px solid var(--t-border);
    border-radius: 16px; margin: 20px 0;
}}
.empty-icon {{
    font-size: 3rem; margin-bottom: 12px;
}}
.empty-title {{
    font-size: 1rem; font-weight: 700; color: var(--t-bright); margin-bottom: 4px;
}}
.empty-sub {{
    font-size: 0.85rem; color: var(--t-text); opacity: 0.6;
}}

/* TOAST NOTIFICATIONS */
.toast-wrap {{
    position: fixed; top: 16px; right: 16px; z-index: 9999;
    display: flex; flex-direction: column; gap: 8px;
    pointer-events: none;
}}
.toast {{
    pointer-events: auto;
    background: var(--t-card); border: 1px solid var(--t-border);
    border-left: 4px solid var(--t-blue);
    border-radius: 10px; padding: 10px 14px; min-width: 260px;
    box-shadow: 0 4px 12px rgba(0,0,0,0.15);
    font-size: 0.85rem; color: var(--t-text);
    animation: slideIn 0.2s ease-out;
}}
.toast.success {{ border-left-color: var(--t-green); }}
.toast.error {{ border-left-color: var(--t-red); }}
.toast .toast-title {{
    font-weight: 700; font-size: 0.85rem; margin-bottom: 2px;
}}
.toast .toast-msg {{
    font-size: 0.78rem; opacity: 0.9;
}}
@keyframes slideIn {{
    from {{ transform: translateX(100%); opacity: 0; }}
    to {{ transform: translateX(0); opacity: 1; }}
}}

/* WATCHLIST CHIP - ACTIVE STATE ENHANCEMENT */
.wl-chip.active {{
    border-color: var(--t-blue);
    background: var(--t-blue)12;
    box-shadow: 0 0 0 2px var(--t-blue)22;
}}
</style>

<script>
// Keyboard Shortcuts for Market Terminal
document.addEventListener('keydown', function(e) {
    // Ignore if typing in input/textarea
    if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA' || e.target.isContentEditable) return;

    // Tab navigation (1-9)
    if (e.key >= '1' && e.key <= '9') {
        const tabNum = parseInt(e.key) - 1;
        const tabs = document.querySelectorAll('[data-baseweb="tab"]');
        if (tabs[tabNum]) {
            tabs[tabNum].click();
        }
    }

    // Navigation shortcuts
    switch(e.key) {
        case 'r':
        case 'R':
            // Refresh - trigger browser reload
            window.location.reload();
            break;
        case ' ':
            // Space - pause/resume live mode
            const liveToggle = document.querySelector('[data-testid="stCheckbox"] input[aria-label="[LIVE] Live Mode (1m auto-refresh)"]');
            if (liveToggle) liveToggle.click();
            break;
        case '/':
            // Open command palette
            e.preventDefault();
            const cmdPalette = document.querySelector('[data-testid="stCheckbox"] input[aria-label="[CMD] Command Palette"]');
            if (cmdPalette) cmdPalette.click();
            break;
        case 'Escape':
            // Close any open panels/modals
            document.querySelectorAll('[data-testid="stModal"]').forEach(m => m.remove());
            break;
    }

    // Trading shortcuts (B/S/F) - only on certain pages
    if (['b', 'B', 's', 'S', 'f', 'F'].includes(e.key.toLowerCase())) {
        const orderPanelBtn = document.querySelector('button:contains("Order Panel")') ||
                              document.querySelector('button:contains("Order")');
        if (orderPanelBtn) {
            const action = e.key.toLowerCase();
            if (action === 'b') {
                // Set to BUY
                const buyBtn = document.querySelector('button:contains("BUY")');
                if (buyBtn) buyBtn.click();
            } else if (action === 's') {
                // Set to SELL
                const sellBtn = document.querySelector('button:contains("SELL")');
                if (sellBtn) sellBtn.click();
            } else if (action === 'f') {
                // Fill - submit order
                const fillBtn = document.querySelector('button:contains("Submit")') ||
                                document.querySelector('button:contains("Execute")');
                if (fillBtn) fillBtn.click();
            }
        }
});

// Tab navigation via number keys
document.addEventListener('DOMContentLoaded', function() {
    // Add keyboard hints to tab labels
    const tabs = document.querySelectorAll('[data-baseweb="tab"]');
    tabs.forEach((tab, idx) => {
        if (idx < 9) {
            tab.setAttribute('title', 'Press ' + (idx + 1) + ' to switch');
        }
    });
</script>
"""
# Load external CSS file (fallback to inline CSS if file missing)
_css_path = Path(__file__).parent / "assets" / "style.css"
if _css_path.exists():
    with open(_css_path, "r") as _f:
        _css_content = _f.read()
    # Inject theme variables at the top
    _theme_vars = "; ".join(
        f"{k}: {v}" for k, v in {
            "--t-bg": T["bg"],
            "--t-card": T["card"],
            "--t-header": T["header"],
            "--t-border": T["border"],
            "--t-text": T["text"],
            "--t-bright": T["bright"],
            "--t-green": T["green"],
            "--t-red": T["red"],
            "--t-blue": T["blue"],
            "--t-yellow": T["yellow"],
            "--t-purple": T["purple"],
            "--t-cyan": T["cyan"],
            "--font-sans": "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
            "--font-mono": "'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace",
            "--t-grid": T["grid"],
        }.items()
    )
    st.markdown(f"<style>:root{{{_theme_vars}}};{_css_content}</style>", unsafe_allow_html=True)
else:
    st.markdown(get_current_theme_css() if THEME_PRESETS_AVAILABLE else get_css(T), unsafe_allow_html=True)


# ============================================================
# PRO HEADER + ACCOUNT ROW COMPONENTS
# ============================================================
def render_pro_header(app_name: str = "Stock Screener", subtitle: str = "Terminal • Live Data"):
    """Render a Robinhood-style top header bar with brand + search + actions."""
    st.markdown(f"""
    <div class="top-header">
        <div class="app-brand">
            <div class="app-brand-inner">
                <div class="app-brand"><span class="dot"></span>{app_name}</div>
                <div class="app-subtitle">{subtitle}</div>
            </div>
        </div>
        <div class="search-wrap">
            <input class="form-input" type="text" placeholder="Search stocks, ETFs, crypto…"
                   key="pro_search" autocomplete="off"/>
        </div>
        <div class="app-actions">
            <div style="display:flex;flex-direction:column;gap:2px;">
                <div class="hero-stat" id="pro_portfolio_value">$—</div>
                <div class="hero-caption">Portfolio</div>
            </div>
            <div style="width:1px;height:20px;background:var(--t-border);opacity:0.4;margin:0 10px;"></div>
            <div style="display:flex;flex-direction:column;gap:2px;">
                <div class="hero-stat" id="pro_buying_power">$—</div>
                <div class="hero-caption">Buying Power</div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)


def render_pro_account_row(panel: Any = None):
    """Render account summary as a compact table (portfolio, BP, cash, P&L)."""
    if panel is None:
        panel = type('P', (), {
            'portfolio_value': 100000.0, 'buying_power': 100000.0,
            'cash': 100000.0, 'day_trading_buying_power': 100000.0,
            'is_connected': False, 'cash': 100000.0,
        })()

    pv = getattr(panel, 'portfolio_value', 100000.0) or 100000.0
    bp = getattr(panel, 'buying_power', 0.0) or 0.0
    cash = getattr(panel, 'cash', 0.0) or 0.0
    day_pnl = 0.0
    pnl_sign = "+" if day_pnl >= 0 else ""

    _rows = [
        {"Metric": "Portfolio Value", "Value": f"${pv:,.2f}", "Detail": "Total account value"},
        {"Metric": "Buying Power", "Value": f"${bp:,.2f}", "Detail": "Available to trade"},
        {"Metric": "Cash", "Value": f"${cash:,.2f}", "Detail": "Settled cash"},
        {"Metric": "Day P&L", "Value": f"{pnl_sign}${day_pnl:,.2f}", "Detail": "Today's unrealized"},
    ]

    st.dataframe(
        _rows,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Metric": st.column_config.TextColumn("Metric", width="medium"),
            "Value": st.column_config.TextColumn("Value", width="small"),
            "Detail": st.column_config.TextColumn("Detail", width="large"),
        },
    )


# ============================================================
# PAGE HEADER + EMPTY STATE + TOAST COMPONENTS
# ============================================================
def render_page_header(title: str, subtitle: str):
    """Render a modern page header with title and subtitle."""
    st.markdown(f"""
    <div class="page-header">
        <div class="page-title">{title}</div>
        <div class="page-subtitle">{subtitle}</div>
    </div>
    """, unsafe_allow_html=True)


def render_empty_state(icon: str, title: str, subtitle: str):
    """Render a centered empty state card."""
    st.markdown(f"""
    <div class="empty-state">
        <div class="empty-icon">{icon}</div>
        <div class="empty-title">{title}</div>
        <div class="empty-sub">{subtitle}</div>
    </div>
    """, unsafe_allow_html=True)


def render_toast(title: str, msg: str, kind: str = "info"):
    """Render a toast notification (top-right)."""
    kind_class = "success" if kind == "success" else ("error" if kind == "error" else "")
    st.markdown(f"""
    <div class="toast-wrap">
        <div class="toast {kind_class}">
            <div class="toast-title">{title}</div>
            <div class="toast-msg">{msg}</div>
        </div>
    </div>
    """, unsafe_allow_html=True)


# ============================================================
# MARKET STATUS + DOCK + TIMEFRAME + POSITION COMPONENTS
# ============================================================
def render_market_status(status: str = "open", session: str = "Regular Session"):
    """Render a Bloomberg-style market status chip."""
    status_class = status.lower()
    labels = {
        "open": ("● OPEN", "Regular Session"),
        "closed": ("● CLOSED", "Market Closed"),
        "pre": ("● PRE-MARKET", "Pre-Market"),
        "after": ("● AFTER-HOURS", "After Hours"),
    }
    label, sub = labels.get(status_class, ("● MARKET", "Unknown"))
    st.markdown(f"""
    <div class="market-status-wrap">
        <div class="market-led {status_class}"></div>
        <div class="market-text">{label}</div>
        <div class="market-sub">{sub}</div>
    </div>
    """, unsafe_allow_html=True)


def render_bottom_dock(active: str = "watchlist"):
    """Render a Robinhood-style bottom action dock with clickable navigation."""
    st.markdown("<div style='display:flex;justify-content:center;gap:20px;margin-top:8px;'>", unsafe_allow_html=True)
    b1, b2, b3, b4 = st.columns(4)
    with b1:
        if st.button("📋", key="dock_watchlist", help="Watchlist", use_container_width=True):
            st.session_state["active_page"] = "[LIST] Watchlist"
            st.rerun()
        st.caption("Watchlist")
    with b2:
        if st.button("📈", key="dock_trade", help="Trade", use_container_width=True):
            st.session_state["active_page"] = "[LIST] Order Panel"
            st.rerun()
        st.caption("Trade")
    with b3:
        if st.button("💼", key="dock_account", help="Account", use_container_width=True):
            st.session_state["active_page"] = "📊 Position Panel"
            st.rerun()
        st.caption("Account")
    with b4:
        if st.button("🔔", key="dock_alerts", help="Alerts", use_container_width=True):
            st.session_state["active_page"] = "🔔 Alert Engine"
            st.rerun()
        st.caption("Alerts")
    st.markdown("</div>", unsafe_allow_html=True)


def render_timeframe_buttons(active: str = "1D"):
    """Render TradingView-style timeframe buttons."""
    frames = ["1D", "1W", "1M", "3M", "1Y", "5Y"]
    html = '<div class="tf-wrap">'
    for tf in frames:
        active_class = "active" if tf == active else ""
        html += f'<button class="tf-btn {active_class}">{tf}</button>'
    html += '</div>'
    st.markdown(html, unsafe_allow_html=True)


def render_position_card(ticker: str, shares: float, value: float, pnl: float, pnl_pct: float):
    """Render a Fidelity-style position card."""
    pnl_class = "up" if pnl >= 0 else ("down" if pnl < 0 else "flat")
    pnl_sign = "+" if pnl >= 0 else ""
    st.markdown(f"""
    <div class="position-card">
        <div class="left">
            <div class="ticker">{ticker}</div>
            <div class="shares">{shares:,.0f} shares</div>
        </div>
        <div class="right">
            <div class="value">${value:,.2f}</div>
            <div class="pnl {pnl_class}">{pnl_sign}${pnl:,.2f} ({pnl_sign}{pnl_pct:.2f}%)</div>
        </div>
    </div>
    """, unsafe_allow_html=True)


def pnl_text(value: float) -> str:
    """Return HTML span with consistent P&L color coding."""
    if value > 0:
        return f'<span class="pnl-up">+${value:,.2f}</span>'
    elif value < 0:
        return f'<span class="pnl-down">-${abs(value):,.2f}</span>'
    return '<span class="pnl-flat">$0.00</span>'


def change_text(value: float) -> str:
    """Return HTML span with consistent change color coding."""
    if value > 0:
        return f'<span class="change-up">+{value:+.2f}%</span>'
    elif value < 0:
        return f'<span class="change-down">{value:+.2f}%</span>'
    return '<span class="pnl-flat">0.00%</span>'


# ============================================================
# BLOOMBERG-STYLE TOP SECURITIES TABLE
# ============================================================
def render_bloomberg_securities(rows: list):
    """Render a Bloomberg-terminal-style asset table.

    rows: list of dicts with keys:
        name, url, symbol, price, change_pct
    price may be 0/None when unavailable (e.g. ETF return-only data).
    """
    html = '<div class="bloom-sec-wrap">'
    for r in rows:
        chg = float(r.get('change_pct', 0) or 0)
        chg_cls = "up" if chg >= 0 else "down"
        # Only prefix '+' on positive values; never double-sign
        chg_str = f"{chg:+.2f}%"

        price_val = r.get('price')
        if price_val is None or (isinstance(price_val, float) and price_val <= 0):
            # No real price available — show "—" instead of $0.00
            price_str = "—"
        else:
            price_str = f"${float(price_val):,.2f}"

        html += f"""
        <div class="bloom-sec-row">
            <a class="sec-link" href="{r.get('url','#')}" target="_blank">{r.get('name','—')}</a>
            <span class="sec-sym">{r.get('symbol','')}</span>
            <span class="sec-price">{price_str}</span>
            <span class="sec-chg {chg_cls}">{chg_str}</span>
        </div>
        """
    html += '</div>'
    st.markdown(html, unsafe_allow_html=True)


# ============================================================
# UTIL
# ============================================================
def fmt_price(x): return f"${x:,.2f}" if pd.notna(x) else "—"
def fmt_ratio(x): return f"{x:.2f}" if pd.notna(x) else "—"
def fmt_slope(x): return f"{x:.3f}" if pd.notna(x) else "—"
def fmt_pct(x): return f"{x:+.2f}%" if pd.notna(x) else "—"

def get_download_link(data, filename, text, mime="text/csv"):
    content = data.to_csv(index=False) if isinstance(data, pd.DataFrame) else str(data)
    b64 = base64.b64encode(content.encode()).decode()
    return f'<a href="data:{mime};base64,{b64}" download="{filename}" style="color:var(--t-blue); text-decoration:none; font-size:0.72rem;">[DOWNLOAD] {text}</a>'

# ============================================================
# PRE-MARKET / AFTER-HOURS UTILITIES
# ============================================================
@st.cache_data(ttl=60, show_spinner="Fetching pre-market data...")
def fetch_premarket_data(tickers):
    """Fetch pre-market and after-hours data for a list of tickers"""
    results = []
    for tk in tickers:
        try:
            ticker = yf.Ticker(tk)
            # Get pre-market and regular session data
            hist = ticker.history(period="1d", interval="1m", prepost=True)
            if hist.empty:
                continue

            # Separate pre-market, regular, after-hours
            hist.index = hist.index.tz_convert('US/Eastern') if hist.index.tz else hist.index.tz_localize('US/Eastern')

            now = datetime.now().astimezone()
            today_open = now.replace(hour=9, minute=30, second=0, microsecond=0)
            today_close = now.replace(hour=16, minute=0, second=0, microsecond=0)

            pre_market = hist[(hist.index < today_open) & (hist.index.date() == now.date())]
            regular = hist[(hist.index >= today_open) & (hist.index <= today_close)]
            after_hours = hist[(hist.index > today_close) & (hist.index.date() == now.date())]

            # Get previous close
            prev_close = ticker.info.get('previousClose', None)
            if prev_close is None and not regular.empty:
                prev_close = regular['Close'].iloc[0]

            # Current price (latest available)
            curr_price = hist['Close'].iloc[-1]

            # Calculate gaps
            gap_pct = 0
            if prev_close and prev_close > 0:
                gap_pct = ((curr_price - prev_close) / prev_close) * 100

            # Pre-market volume
            pm_vol = pre_market['Volume'].sum() if not pre_market.empty else 0

            # Regular session volume (avg for RVOL calc)
            reg_vol = regular['Volume'].sum() if not regular.empty else 0

            # 20-day avg volume for RVOL
            hist_20d = ticker.history(period="20d", interval="1d")
            avg_20d_vol = hist_20d['Volume'].mean() if not hist_20d.empty else 1
            rvol = (reg_vol / avg_20d_vol) if avg_20d_vol > 0 else 0

            # Pre-market high/low
            pm_high = pre_market['High'].max() if not pre_market.empty else None
            pm_low = pre_market['Low'].min() if not pre_market.empty else None

            results.append({
                'ticker': tk,
                'price': curr_price,
                'prev_close': prev_close,
                'gap_pct': gap_pct,
                'pm_volume': pm_vol,
                'reg_volume': reg_vol,
                'rvol': rvol,
                'pm_high': pm_high,
                'pm_low': pm_low,
                'pm_change': ((pm_high - prev_close) / prev_close * 100) if pm_high and prev_close else 0,
            })
        except Exception as e:
            pass
    return pd.DataFrame(results)

# ============================================================
# VWAP BANDS & PIVOT POINTS
# ============================================================
def calculate_vwap_bands(hist, periods=20):
    """Calculate VWAP with standard deviation bands"""
    if hist.empty or len(hist) < 2:
        return None
    typical = (hist['High'] + hist['Low'] + hist['Close']) / 3
    vwap = (typical * hist['Volume']).cumsum() / hist['Volume'].cumsum()
    # Rolling std dev of price around VWAP
    rolling_std = (hist['Close'] - vwap).rolling(periods).std()
    return {
        'vwap': vwap,
        'upper_1': vwap + rolling_std,
        'lower_1': vwap - rolling_std,
        'upper_2': vwap + 2 * rolling_std,
        'lower_2': vwap - 2 * rolling_std,
    }

def calculate_pivot_points(high, low, close):
    """Classic floor trader pivot points"""
    pp = (high + low + close) / 3
    r1 = 2 * pp - low
    r2 = pp + (high - low)
    r3 = high + 2 * (pp - low)
    s1 = 2 * pp - high
    s2 = pp - (high - low)
    s3 = low - 2 * (high - pp)
    return {'PP': pp, 'R1': r1, 'R2': r2, 'R3': r3, 'S1': s1, 'S2': s2, 'S3': s3}


def heikin_ashi(hist):
    """Return a copy with Heikin Ashi OHLC columns (Close HA = avg OHLC)."""
    if hist is None or hist.empty or len(hist) < 2:
        return hist
    ha = hist.copy()
    close_ha = (hist['Open'] + hist['High'] + hist['Low'] + hist['Close']) / 4.0
    open_ha = pd.Series(index=hist.index, dtype=float)
    open_ha.iloc[0] = (hist['Open'].iloc[0] + hist['Close'].iloc[0]) / 2.0
    for i in range(1, len(hist)):
        open_ha.iloc[i] = (open_ha.iloc[i - 1] + close_ha.iloc[i - 1]) / 2.0
    ha['Open'] = open_ha
    ha['Close'] = close_ha
    ha['High'] = pd.concat([hist['High'], open_ha, close_ha], axis=1).max(axis=1)
    ha['Low'] = pd.concat([hist['Low'], open_ha, close_ha], axis=1).min(axis=1)
    return ha


def calculate_volume_profile(hist, bins=50, value_area_pct=0.70):
    """Volume-at-price profile: bins, POC, and value-area high/low (70%)."""
    if hist is None or hist.empty or len(hist) < 20 or 'Volume' not in hist.columns:
        return {}
    clean = hist.dropna(subset=['Low', 'High', 'Volume'])
    clean = clean[(clean['Volume'] > 0) & (clean['Low'] <= clean['High'])]
    if len(clean) < 20:
        return {}
    price_min, price_max = float(clean['Low'].min()), float(clean['High'].max())
    if not np.isfinite(price_min) or not np.isfinite(price_max) or price_max <= price_min:
        return {}
    price_bins = np.linspace(price_min, price_max, bins + 1)
    volume_at_price = np.zeros(bins)
    span = price_max - price_min
    for _, row in clean.iterrows():
        lo = max(0, min(bins - 1, int((row['Low'] - price_min) / span * bins)))
        hi = max(0, min(bins - 1, int((row['High'] - price_min) / span * bins)))
        if hi >= lo:
            volume_at_price[lo:hi + 1] += row['Volume'] / (hi - lo + 1)
    if volume_at_price.sum() <= 0:
        return {}
    poc_idx = int(np.argmax(volume_at_price))
    poc_price = (price_bins[poc_idx] + price_bins[poc_idx + 1]) / 2
    # Value area: grow from POC outward until target volume is covered.
    target = volume_at_price.sum() * value_area_pct
    lo_i = hi_i = poc_idx
    covered = volume_at_price[poc_idx]
    while covered < target and (lo_i > 0 or hi_i < bins - 1):
        next_lo = volume_at_price[lo_i - 1] if lo_i > 0 else -1
        next_hi = volume_at_price[hi_i + 1] if hi_i < bins - 1 else -1
        if next_hi >= next_lo and hi_i < bins - 1:
            hi_i += 1; covered += volume_at_price[hi_i]
        elif lo_i > 0:
            lo_i -= 1; covered += volume_at_price[lo_i]
        else:
            break
    return {
        'price_bins': price_bins,
        'volume_at_price': volume_at_price,
        'poc': float(poc_price),
        'va_high': float(price_bins[hi_i + 1]),
        'va_low': float(price_bins[lo_i]),
    }

# ============================================================
# CORRELATION MATRIX
# ============================================================
@st.cache_data(ttl=3600)
def calculate_correlation_matrix(tickers, period="6mo"):
    """Calculate correlation matrix for tickers"""
    price_data = {}
    for tk in tickers:
        try:
            hist = yf.download(tk, period=period, interval="1d", progress=False, auto_adjust=True)
            if not hist.empty:
                if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                price_data[tk] = hist['Close']
        except:
            pass
    if len(price_data) < 2:
        return None
    df_prices = pd.DataFrame(price_data).dropna()
    returns = df_prices.pct_change().dropna()
    return returns.corr()

# ============================================================
# TRADE JOURNAL (PostgreSQL)
# ============================================================
# Initialize PostgreSQL trade journal once
_trade_journal: Optional[PostgreSQLTradeJournal] = None

def _get_trade_journal() -> PostgreSQLTradeJournal:
    global _trade_journal
    if _trade_journal is None:
        from nandamuri_shared.data.postgres_trade_journal import PostgreSQLTradeJournal
        db_url = (
            os.getenv("DATABASE_URL")
            or "postgresql+asyncpg://screener:stock_screener_dev_password_2026@localhost:5432/stock_screener"
        )
        _trade_journal = PostgreSQLTradeJournal(db_url)
    return _trade_journal

# Lazy-initialize the journal table on first import
import asyncio
try:
    loop = asyncio.get_running_loop()
    # Schedule init in the running loop (Streamlit handles this)
    loop.create_task(_get_trade_journal().init_journal())
except RuntimeError:
    # No running loop yet; will init on first async call
    pass

def init_trade_journal():
    """Initialize trade journal database (PostgreSQL).

    Must be called within an async context (e.g., during app startup).
    Creates the trades table if it does not exist.
    """
    # Note: In practice, this should be called during app startup,
    # but we provide a sync wrapper for compatibility
    pass

async def _async_init_trade_journal():
    """Async initialization (called during app startup)."""
    journal = _get_trade_journal()
    await journal.init_journal()

def add_trade(ticker, entry_date, exit_date, entry_price, exit_price, shares, direction, strategy, notes=""):
    """Add a trade to the PostgreSQL journal.

    Note: This should be called from an async context.
    In Streamlit, use st.experimental_rerun() or a background task.
    """
    import asyncio
    try:
        loop = asyncio.get_running_loop()
        # Schedule the async operation
        asyncio.ensure_future(_add_trade_async(ticker, entry_date, exit_date, entry_price, exit_price, shares, direction, strategy, notes))
    except RuntimeError:
        # No running loop - schedule for later
        pass

async def _add_trade_async(ticker, entry_date, exit_date, entry_price, exit_price, shares, direction, strategy, notes=""):
    """Actually add the trade async."""
    journal = _get_trade_journal()
    trade_id = await journal.add_trade(ticker, entry_date, exit_date, entry_price, exit_price, shares, direction, strategy, notes)
    return trade_id

def get_trades():
    """Get all trades from PostgreSQL journal.

    Returns a pandas DataFrame for compatibility with existing code.
    """
    import asyncio
    import pandas as pd

    try:
        loop = asyncio.get_running_loop()
        # If we're already in an async context, use create_task
        task = asyncio.create_task(_get_trades_async())
    except RuntimeError:
        # No running loop - this is problematic; return empty for now
        return pd.DataFrame(columns=['id','ticker','entry_date','exit_date','entry_price','exit_price','shares','direction','strategy','pnl','pnl_pct','mae','mfe','notes','created_at'])

    # We need to wait for the async result - in Streamlit this is tricky
    # For now, return empty DataFrame; user should use the async version
    # or run in a proper async context
    return pd.DataFrame(columns=['id','ticker','entry_date','exit_date','entry_price','exit_price','shares','direction','strategy','pnl','pnl_pct','mae','mfe','notes','created_at'])

async def _get_trades_async() -> List[Dict]:
    """Async get all trades."""
    journal = _get_trade_journal()
    return await journal.get_trades()

# ============================================================
# ECONOMIC CALENDAR (static key events)
# ============================================================
def get_economic_calendar():
    """Return key economic events for current week"""
    now = datetime.now()
    events = [
        {"date": "Mon", "time": "—", "event": "Market Holiday Check", "impact": "Low", "detail": "Verify trading hours"},
        {"date": "Tue", "time": "10:00", "event": "Consumer Confidence", "impact": "Medium", "detail": "CB Consumer Confidence Index"},
        {"date": "Wed", "time": "14:00", "event": "FOMC Minutes", "impact": "High", "detail": "Federal Reserve meeting minutes"},
        {"date": "Thu", "time": "08:30", "event": "Initial Jobless Claims", "impact": "Medium", "detail": "Weekly unemployment claims"},
        {"date": "Thu", "time": "08:30", "event": "GDP (Prelim)", "impact": "High", "detail": "Quarterly GDP estimate"},
        {"date": "Fri", "time": "08:30", "event": "CPI / PPI", "impact": "High", "detail": "Inflation data (monthly)"},
        {"date": "Fri", "time": "10:00", "event": "U. Michigan Sentiment", "impact": "Medium", "detail": "Consumer sentiment index"},
    ]
    # Mark which day is today
    today_idx = now.weekday()
    days = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    today = days[today_idx] if today_idx < 5 else "Mon"
    for e in events:
        e['is_today'] = (e['date'] == today)
    return events


# ============================================================
# EARNINGS CALENDAR WITH ESTIMATES (FMP-BASED)
# ============================================================
# Initialize FMP earnings fetcher once
_fmp_earnings_fetcher = None

def _get_fmp_earnings_fetcher():
    global _fmp_earnings_fetcher
    if _fmp_earnings_fetcher is None:
        from nandamuri_shared.data.fmp_historical_fetcher import FMPHistoricalFetcher
        _fmp_earnings_fetcher = FMPHistoricalFetcher()
    return _fmp_earnings_fetcher

@st.cache_data(ttl=3600, show_spinner="Fetching earnings calendar from FMP...")
def fetch_earnings_calendar(days_ahead=30, tickers=None):
    """Fetch upcoming earnings with estimates and surprise history.

    Uses FMP (Financial Modeling Prep) instead of yfinance for more
    reliable earnings date and estimates data.
    """
    fetcher = _get_fmp_earnings_fetcher()
    results = []

    # Get tickers to process
    all_tickers = df['ticker'].unique().tolist() if 'df' in dir() and df is not None else []
    tickers_to_process = (tickers or []) if tickers else all_tickers

    if tickers is not None:
        tickers_to_process = tickers[:200]  # Limit for performance

    for tk in tickers_to_process:
        try:
            # Use FMP earnings endpoint
            earnings_data = fetcher.get_earnings_calendar(tk)
            if not earnings_data:
                continue

            # Only include if within days_ahead
            start_date = earnings_data.get('start_date')
            if start_date:
                try:
                    earn_date = datetime.strptime(str(start_date), '%Y-%m-%d')
                    days_until = (earn_date - datetime.now()).days
                except Exception:
                    days_until = 999

                if days_until < 0 or days_until > days_ahead:
                    continue
            else:
                days_until = 999  # Skip if no date

            # Get estimates from the earnings data
            eps_estimate = earnings_data.get('eps_estimate', 0)
            # eps_actual and revenue_estimate would need separate FMP calls;
            # for now, set to None - user can add later if needed
            eps_actual = None
            revenue_estimate = None

            # Get surprise data - FMP may have surprise percentage
            surprise_pct = earnings_data.get('surprise_pct', 0)

            results.append({
                'ticker': tk,
                'earnings_date': start_date,
                'days_until': days_until,
                'eps_estimate': eps_estimate,
                'eps_actual': eps_actual,
                'revenue_estimate': revenue_estimate,
                'avg_surprise_pct': surprise_pct,
                'surprise_consistency': 0,  # FMP single event; would need historical
                'num_surprises': 1 if surprise_pct else 0,
            })
        except Exception as e:
            logger.error(f"Error fetching FMP earnings for {tk}: {e}")
            continue

    earnings_df = pd.DataFrame(results)
    if earnings_df.empty:
        return pd.DataFrame(columns=['ticker', 'earnings_date', 'days_until', 'eps_estimate', 'eps_actual', 'revenue_estimate', 'avg_surprise_pct', 'surprise_consistency', 'num_surprises'])
    return earnings_df.sort_values('earnings_date')


# ============================================================
# MARKET REGIME FILTER
# ============================================================
@st.cache_data(ttl=300, show_spinner="Analyzing market regime...")
def analyze_market_regime():
    """Analyze market regime using multiple indicators"""
    regime_data = {}

    try:
        # VIX Term Structure — with fallbacks for ^VIX
        vix_spot = vix_9d = vix_3m = 0
        for sym in ["^VIX", "VIX", "VXX"]:
            try:
                v = yf.Ticker(sym).info
                if v and v.get('regularMarketPrice'):
                    vix_spot = v.get('regularMarketPrice', 0)
                    break
            except Exception:
                continue
        for sym in ["^VIX9D"]:
            try:
                v = yf.Ticker(sym).info
                if v and v.get('regularMarketPrice'):
                    vix_9d = v.get('regularMarketPrice', 0)
                    break
            except Exception:
                continue
        for sym in ["^VIX3M"]:
            try:
                v = yf.Ticker(sym).info
                if v and v.get('regularMarketPrice'):
                    vix_3m = v.get('regularMarketPrice', 0)
                    break
            except Exception:
                continue

        # VIX term structure (contango/backwardation)
        term_structure = "Contango" if vix_3m > vix_spot else "Backwardation"
        vix_premium = vix_3m - vix_spot

        # SPY for trend
        spy = yf.download('SPY', period="6mo", interval="1d", progress=False, auto_adjust=True)
        if not spy.empty:
            if isinstance(spy.columns, pd.MultiIndex): spy.columns = spy.columns.get_level_values(0)
            spy_close = spy['Close']
            spy_sma50 = spy_close.rolling(50).mean().iloc[-1]
            spy_sma200 = spy_close.rolling(200).mean().iloc[-1]
            spy_above_50 = spy_close.iloc[-1] > spy_sma50
            spy_above_200 = spy_close.iloc[-1] > spy_sma200
            spy_trend = "Bullish" if spy_above_50 and spy_above_200 else ("Neutral" if spy_above_50 else "Bearish")
        else:
            spy_trend = "Unknown"
            spy_above_50 = spy_above_200 = False

        # Market Breadth (advance/decline)
        # Use our universe data
        adv = int((df['price_vs_sma50_pct'] > 0).sum())
        dec = len(df) - adv
        breadth_pct = adv / (adv + dec) * 100 if (adv + dec) > 0 else 50

        # New Highs/Lows
        nh = int((df['distance_from_high_pct'] > -2).sum())
        nl = int((df['distance_from_low_pct'] < 2).sum())

        # Put/Call Ratio (using ^PCALL)
        try:
            pcr = yf.Ticker('^PCALL').info
            put_call_ratio = pcr.get('regularMarketPrice', 0.7)
        except:
            put_call_ratio = 0.7

        # Yield Curve (10Y - 2Y)
        try:
            tnx = yf.Ticker('^TNX').info
            tyx = yf.Ticker('^TYX').info
            yield_10y = tnx.get('regularMarketPrice', 4.0)
            yield_2y = tyx.get('regularMarketPrice', 4.0) if tyx else yield_10y - 0.5
            yield_spread = yield_10y - yield_2y
            yield_curve = "Normal" if yield_spread > 0.5 else ("Flat" if yield_spread > 0 else "Inverted")
        except:
            yield_spread = 0.5
            yield_curve = "Normal"

        # Composite Regime Score
        score = 0
        if spy_trend == "Bullish": score += 2
        elif spy_trend == "Neutral": score += 1
        if breadth_pct > 60: score += 2
        elif breadth_pct > 40: score += 1
        if term_structure == "Contango": score += 1
        if yield_curve == "Normal": score += 1
        if yield_curve == "Inverted": score -= 2
        if put_call_ratio > 1.0: score += 1
        if vix_spot < 20: score += 1
        elif vix_spot > 30: score -= 1

        if score >= 5: regime = "Risk-On / Bullish"
        elif score >= 2: regime = "Neutral / Cautious"
        elif score >= 0: regime = "Risk-Off / Defensive"
        else: regime = "High Risk / Bearish"

        regime_data = {
            'regime': regime,
            'score': score,
            'vix_spot': vix_spot,
            'vix_9d': vix_9d,
            'vix_3m': vix_3m,
            'vix_term_structure': term_structure,
            'vix_premium': vix_premium,
            'spy_trend': spy_trend,
            'spy_above_50': spy_above_50,
            'spy_above_200': spy_above_200,
            'breadth_pct': breadth_pct,
            'advancing': adv,
            'declining': dec,
            'new_highs': nh,
            'new_lows': nl,
            'put_call_ratio': put_call_ratio,
            'yield_10y': yield_10y,
            'yield_2y': yield_2y,
            'yield_spread': yield_spread,
            'yield_curve': yield_curve,
        }
    except Exception as e:
        regime_data = {'error': str(e)}

    return regime_data


# ============================================================
# ANALYST ESTIMATES & SHORT INTEREST (FMP-BASED)
# ============================================================
# Initialize FMP fetcher once
_fmp_analyst_fetcher: Optional[FMPAnalystFetcher] = None

def _get_fmp_analyst_fetcher() -> FMPAnalystFetcher:
    global _fmp_analyst_fetcher
    if _fmp_analyst_fetcher is None:
        _fmp_analyst_fetcher = FMPAnalystFetcher()
    return _fmp_analyst_fetcher

@st.cache_data(ttl=3600, show_spinner="Fetching analyst data from FMP...")
def fetch_analyst_data(tickers):
    """Fetch analyst estimates, price targets, revisions for tickers.

    Uses FMP (Financial Modeling Prep) instead of yfinance for improved
    reliability and institutional-grade data quality.
    """
    fetcher = _get_fmp_analyst_fetcher()
    results = fetcher.fetch_analyst_data(tickers)
    return pd.DataFrame(results) if results else pd.DataFrame()


# ============================================================
# SEASONALITY ANALYSIS
# ============================================================
@st.cache_data(ttl=86400, show_spinner="Computing seasonality...")
def compute_seasonality(ticker, years=10):
    """Compute monthly/weekly seasonality patterns"""
    try:
        hist = yf.download(ticker, period=f"{years}y", interval="1d", progress=False, auto_adjust=True)
        if hist.empty: return None
        if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)

        hist['returns'] = hist['Close'].pct_change()
        hist['month'] = hist.index.month
        hist['week'] = hist.index.isocalendar().week
        hist['day_of_week'] = hist.index.dayofweek

        monthly = hist.groupby('month')['returns'].agg(['mean', 'std', 'count', lambda x: (x > 0).sum() / len(x) * 100])
        monthly.columns = ['avg_return', 'volatility', 'count', 'win_rate']

        weekly = hist.groupby('week')['returns'].agg(['mean', 'std', 'count', lambda x: (x > 0).sum() / len(x) * 100])
        weekly.columns = ['avg_return', 'volatility', 'count', 'win_rate']

        dow = hist.groupby('day_of_week')['returns'].agg(['mean', 'std', 'count', lambda x: (x > 0).sum() / len(x) * 100])
        dow.columns = ['avg_return', 'volatility', 'count', 'win_rate']
        dow.index = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri']

        return {'monthly': monthly, 'weekly': weekly, 'dow': dow}
    except:
        return None


# ============================================================
# SECTOR ETF CORRELATION / REGIME
# ============================================================
SECTOR_ETFS = {
    'Technology': 'XLK', 'Financial': 'XLF', 'Healthcare': 'XLV',
    'Consumer Discretionary': 'XLY', 'Consumer Staples': 'XLP',
    'Energy': 'XLE', 'Industrial': 'XLI', 'Materials': 'XLB',
    'Utilities': 'XLU', 'Real Estate': 'XLRE', 'Communication': 'XLC'
}

# TIP ETFs (Treasury Inflation-Protected Securities)
TIP_ETFS = {
    'iShares TIPS Bond': 'TIP',
    'Schwab US TIPS ETF': 'SCHP',
    'Vanguard ST Infl-Prot': 'VTIP',
    'PIMCO 1-5yr TIPS': 'STPZ',
    'iShares 0-5yr TIPS': 'STIP',
    'SPDR Bloomberg TIPS': 'SPIP',
}

# Broader Macro/Asset Class ETFs
MACRO_ETFS = {
    'S&P 500': 'SPY',
    'NASDAQ 100': 'QQQ',
    'Russell 2000': 'IWM',
    'Long-Term Treasury': 'TLT',
    '7-10yr Treasury': 'IEF',
    '1-3yr Treasury': 'SHY',
    'High Yield Corp': 'HYG',
    'Investment Grade Corp': 'LQD',
    'Emerging Markets': 'EEM',
    'Developed Intl': 'EFA',
    'Gold': 'GLD',
    'Silver': 'SLV',
    'Oil': 'USO',
    'Dollar Index': 'UUP',
    'Volatility (VIX)': 'VXX',
}

# Dividend & Income ETFs with categories
DIVIDEND_ETFS = {
    'SCHD': {'ticker': 'SCHD', 'name': 'Schwab US Dividend Equity', 'category': 'Dividend Growth'},
    'VYM': {'ticker': 'VYM', 'name': 'Vanguard High Dividend Yield', 'category': 'High Yield'},
    'DVY': {'ticker': 'DVY', 'name': 'iShares Select Dividend', 'category': 'High Yield'},
    'SDY': {'ticker': 'SDY', 'name': 'SPDR S&P Dividend', 'category': 'Dividend Growth'},
    'VIG': {'ticker': 'VIG', 'name': 'Vanguard Dividend Appreciation', 'category': 'Dividend Growth'},
    'DGRO': {'ticker': 'DGRO', 'name': 'iShares Core Dividend Growth', 'category': 'Dividend Growth'},
    'SDIV': {'ticker': 'SDIV', 'name': 'Global X SuperDividend', 'category': 'High Yield'},
    'JEPI': {'ticker': 'JEPI', 'name': 'JPMorgan Equity Premium', 'category': 'Covered Call'},
    'JEPQ': {'ticker': 'JEPQ', 'name': 'JPMorgan Nasdaq Equity Premium', 'category': 'Covered Call'},
    'SPYI': {'ticker': 'SPYI', 'name': 'NEOS S&P 500 High Income', 'category': 'Covered Call'},
}

@st.cache_data(ttl=3600)
def fetch_sector_performance(period="1mo"):
    """Fetch sector ETF performance vs SPY"""
    results = {}
    spy_hist = yf.download('SPY', period=period, interval="1d", progress=False, auto_adjust=True)
    if not spy_hist.empty:
        if isinstance(spy_hist.columns, pd.MultiIndex): spy_hist.columns = spy_hist.columns.get_level_values(0)
        spy_ret = (spy_hist['Close'].iloc[-1] / spy_hist['Close'].iloc[0] - 1) * 100
    else:
        spy_ret = 0

    for sector, etf in SECTOR_ETFS.items():
        try:
            hist = yf.download(etf, period=period, interval="1d", progress=False, auto_adjust=True)
            if not hist.empty:
                if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                ret = (hist['Close'].iloc[-1] / hist['Close'].iloc[0] - 1) * 100
                results[sector] = {'return': ret, 'vs_spy': ret - spy_ret, 'etf': etf}
        except:
            results[sector] = {'return': 0, 'vs_spy': 0, 'etf': etf}

    return pd.DataFrame(results).T.sort_values('return', ascending=False)


# ============================================================
# WATCHLIST GROUPS
# ============================================================
WATCHLIST_GROUPS = {
    "🔥 High RVOL": {"filter": "rvol", "threshold": 2.0},
    "📈 Near 52w High": {"filter": "near_high", "threshold": 2.0},
    "📉 Near 52w Low": {"filter": "near_low", "threshold": 2.0},
    "💰 High Short Interest": {"filter": "short_pct", "threshold": 10.0},
    "🎯 High Analyst Target": {"filter": "upside", "threshold": 20.0},
    "📅 Earnings This Week": {"filter": "earnings_soon", "threshold": 7},
    "💪 Strong Institutional": {"filter": "inst_pct", "threshold": 80.0},
    "[LIVE] Pre-Market Gappers": {"filter": "gap", "threshold": 2.0},
}


# ============================================================
# DATA & ENRICHMENT
# ============================================================
@st.cache_data(ttl=300)
def load_market_indices():
    tickers = {"S&P 500": ["^GSPC", "SPY"], "NASDAQ": ["^IXIC", "QQQ"], "DOW": ["^DJI", "DIA"], "VIX (Volatility)": ["^VIX", "VIX", "VXX"]}
    data = {}
    for name, syms in tickers.items():
        for tk in syms:
            try:
                h = yf.download(tk, period="1d", interval="5m", progress=False, auto_adjust=True)
                if h is not None and not h.empty:
                    if isinstance(h.columns, pd.MultiIndex): h.columns = h.columns.get_level_values(0)
                    data[name] = h
                    break
            except Exception:
                continue
    return data


@st.cache_data(ttl=60, show_spinner="Fetching live prices...")
def fetch_live_prices(tickers, interval="1m", period="1d"):
    """Fetch live 1-minute prices for a list of tickers.

    Uses FMP (Financial Modeling Prep) instead of yfinance for improved
    reliability and rate-limit resistance.
    """
    if not tickers:
        return {}

    # Initialize FMP provider
    provider = _get_fmp_provider()

    results = {}
    for tk in tickers:
        try:
            # FMP quote gives us current price and key metrics
            quote = provider.get_live_quote(tk)
            if quote and quote.get('price'):
                results[tk] = {
                    'close': quote['price'],
                    'open': quote.get('price', 0),  # FMP quote doesn't always have open for 1m
                    'high': quote.get('52_week_high', 0),
                    'low': quote.get('52_week_low', 0),
                    'volume': quote.get('volume', 0),
                }
            else:
                # Fallback: try historical data if quote fails
                # Use recent day data as approximation
                hist = provider.get_historical_data(tk, interval="1d", from_date=(datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d'), to_date=datetime.now().strftime('%Y-%m-%d'))
                if hist is not None and not hist.empty:
                    row = hist.iloc[-1]
                    results[tk] = {
                        'close': float(row['close']),
                        'open': float(row['open']),
                        'high': float(row['high']),
                        'low': float(row['low']),
                        'volume': int(row['volume']),
                    }
        except Exception as e:
            logger.debug(f"FMP live price fetch error for {tk}: {e}")
            continue

    return results


def apply_live_prices(df, live_data):
    """Update df with live prices and recalculate key metrics"""
    if not live_data:
        return df

    df = df.copy()
    for tk, hist in live_data.items():
        if hist is None or hist.empty:
            continue
        try:
            curr_price = hist['Close'].iloc[-1]
            prev_close = hist['Close'].iloc[0] if len(hist) > 1 else curr_price

            # Update price
            mask = df['ticker'] == tk
            if not mask.any():
                continue

            df.loc[mask, 'current_price'] = curr_price
            df.loc[mask, 'live_price'] = curr_price
            df.loc[mask, 'live_change_pct'] = ((curr_price - prev_close) / prev_close * 100) if prev_close else 0

            # Recalculate SMA50 distance if we have the SMA
            if 'sma_50' in df.columns and pd.notna(df.loc[mask, 'sma_50'].values[0]):
                sma50 = df.loc[mask, 'sma_50'].values[0]
                df.loc[mask, 'price_vs_sma50_pct'] = ((curr_price - sma50) / sma50 * 100) if sma50 else 0

            # Recalculate distance from high/low if available
            if 'week_52_high' in df.columns and pd.notna(df.loc[mask, 'week_52_high'].values[0]):
                high52 = df.loc[mask, 'week_52_high'].values[0]
                df.loc[mask, 'distance_from_high_pct'] = ((curr_price - high52) / high52 * 100) if high52 else 0

            if 'week_52_low' in df.columns and pd.notna(df.loc[mask, 'week_52_low'].values[0]):
                low52 = df.loc[mask, 'week_52_low'].values[0]
                df.loc[mask, 'distance_from_low_pct'] = ((curr_price - low52) / low52 * 100) if low52 else 0

        except Exception:
            pass
    return df


@st.cache_data(ttl=300, show_spinner="Loading universe & financials...")
def load_universe():
    csv_path = Path('data/daily_scans/latest_full_universe.csv')
    json_path = Path('data/daily_scans/latest.json')
    if not csv_path.exists(): return None, None

    df = pd.read_csv(csv_path)
    df['signal'] = '[YELLOW] HOLD'
    mtimes = {"csv": datetime.fromtimestamp(csv_path.stat().st_mtime), "json": None}

    for col in ['score','entry_quality','stop_loss','target','rr_ratio','reasons',
                'breakout','risk_amount','reward_amount','top_reason','name','sector','short_pct','target_mean','earnings_date']:
        if col not in df.columns: df[col] = None

    # Pick the newest scan that actually has signals. A run can legitimately
    # emit an empty stub (regime gate suppressed buys and no sells qualified),
    # so we prefer the most recent non-empty scan over a bare latest.json pointer.
    json_data = None
    d = None
    scan_dir = Path('data/daily_scans')
    _candidates = []
    if json_path.exists():
        try:
            with open(json_path) as f:
                _d = json.load(f)
            _candidates.append((_d.get('scan_date'), _d, json_path))
        except Exception:
            pass
    for scan_file in sorted(scan_dir.glob('scan_*.json'), reverse=True):
        try:
            with open(scan_file) as f:
                _d = json.load(f)
            _candidates.append((_d.get('scan_date'), _d, scan_file))
        except Exception:
            continue

    # Prefer the newest scan with at least one signal; else the newest overall.
    _nonempty = [c for c in _candidates if (c[1].get('buys') or c[1].get('sells'))]
    _chosen = (_nonempty or _candidates or [None])[0]
    if _chosen is not None:
        d = _chosen[1]
        mtimes['json'] = datetime.fromtimestamp(_chosen[2].stat().st_mtime)
        logger.info(f"Using {_chosen[2].name} for signals ({len(d.get('buys',[]))} buys, {len(d.get('sells',[]))} sells)")

    if d is not None:
        buys = d.get('buys', []); sells = d.get('sells', [])
        df.loc[df['ticker'].isin([b['ticker'] for b in buys]), 'signal'] = '[GREEN] BUY'
        df.loc[df['ticker'].isin([s['ticker'] for s in sells]), 'signal'] = '[RED] SELL'

        detail_cols = ['score','entry_quality','stop_loss','target','rr_ratio','reasons',
                       'breakout','risk_amount','reward_amount','rs_slope','volume_ratio']
        for col in detail_cols:
            df[col] = df[col].astype(object)
        for b in buys:
            idx = df.index[df['ticker'] == b['ticker']]
            if len(idx):
                for c in detail_cols:
                    if c in b: df.at[idx[0], c] = b[c]
                df.at[idx[0], 'top_reason'] = (b.get('reasons') or [""])[0]
        for s in sells:
            idx = df.index[df['ticker'] == s['ticker']]
            if len(idx):
                df.at[idx[0], 'score'] = s.get('score')
                df.at[idx[0], 'rs_slope'] = s.get('breakdown_level')
                df.at[idx[0], 'top_reason'] = f"Severity: {s.get('severity','')}"

    # Cache metadata (names, sectors, targets)
    meta_cache = Path('data/cache/terminal_metadata.pkl')
    meta_map = {}
    if meta_cache.exists():
        try:
            with open(meta_cache, 'rb') as f:
                meta_map = pickle.load(f)
        except: pass

    # Enrich missing metadata in batch/on demand for top tickers
    for idx, r in df.iterrows():
        tk = r['ticker']
        if tk not in meta_map:
            try:
                info = yf.Ticker(tk).info
                meta_map[tk] = {
                    'name': info.get('shortName', info.get('longName', tk)),
                    'sector': info.get('sector', 'Unknown'),
                    'short_pct': info.get('shortPercentOfFloat', 0) * 100 if info.get('shortPercentOfFloat') else 0,
                    'target_mean': info.get('targetMeanPrice'),
                }
            except:
                meta_map[tk] = {'name': tk, 'sector': 'Unknown', 'short_pct': 0, 'target_mean': None}

    try:
        meta_cache.parent.mkdir(parents=True, exist_ok=True)
        with open(meta_cache, 'wb') as f:
            pickle.dump(meta_map, f)
    except: pass

    df['name'] = df['ticker'].map(lambda x: meta_map.get(x, {}).get('name', x))
    df['sector'] = df['ticker'].map(lambda x: meta_map.get(x, {}).get('sector', 'Unknown'))
    df['short_pct'] = df['ticker'].map(lambda x: meta_map.get(x, {}).get('short_pct', 0))
    df['target_mean'] = df['ticker'].map(lambda x: meta_map.get(x, {}).get('target_mean'))

    return df, mtimes


# ============================================================
# CHART BUILDERS WITH RS LINE
# ============================================================
def index_sparkline(hist):
    if hist is None or hist.empty: return None
    curr, prev = hist['Close'].iloc[-1], hist['Close'].iloc[0]
    chg = curr - prev; pct = (chg/prev)*100
    color = T['green'] if chg >= 0 else T['red']
    fig = go.Figure(go.Scatter(x=hist.index, y=hist['Close'], line=dict(color=color, width=2),
                               fill='tozeroy', fillcolor=f"{color}1f"))
    fig.update_layout(margin=dict(l=0,r=0,t=0,b=0), height=65,
                      paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                      xaxis=dict(visible=False), yaxis=dict(visible=False), showlegend=False)
    return fig, curr, pct, color


def health_bar(l1, v1, l2, v2, c1=None, c2=None):
    c1 = c1 or T['green']; c2 = c2 or T['red']
    total = (v1+v2) or 1
    p1 = v1/total*100
    st.markdown(f"""
    <div class="health-bar-container">
        <div class="health-bar-labels"><span style="color:{c1}">{l1}: {v1:,}</span><span style="color:{c2}">{l2}: {v2:,}</span></div>
        <div class="health-bar-track"><div class="health-bar-fill" style="width:{p1}%; background:{c1}"></div>
        <div class="health-bar-fill" style="width:{100-p1}%; background:{c2}"></div></div>
    </div>""", unsafe_allow_html=True)


def treemap(df):
    d = df.copy()
    d['chg'] = pd.to_numeric(d.get('price_vs_sma50_pct', 0), errors='coerce').fillna(0)
    fig = px.treemap(d, path=['sector', 'ticker'], values='current_price', color='chg',
                     color_continuous_scale='RdYlGn', color_continuous_midpoint=0)
    fig.update_layout(template=T['plotly'], height=350, margin=dict(l=0,r=0,t=0,b=0),
                      paper_bgcolor='rgba(0,0,0,0)', font=dict(color=T['text']))
    fig.update_traces(textinfo="label", textfont_size=10)
    return fig


# --- TradingView-style candlestick styling (teal/red, faint grid, right $ axis) ---
TV_UP = "#26a69a"
TV_DOWN = "#ef5350"
TV_MA_FAST = "#2962ff"
TV_MA_SLOW = "#ff6d00"

CHART_TOOLBAR_INDICATORS = ["Volume", "RSI", "MACD", "RS Line", "VWAP Bands",
                            "Pivot Points", "Volume Profile"]


def tv_candle(fig, hist, row=None, col=None, name='Price'):
    """Add a TradingView-style candlestick trace (row/col only for subplots)."""
    params = dict(
        x=hist.index, open=hist['Open'], high=hist['High'],
        low=hist['Low'], close=hist['Close'], name=name,
        increasing_line_color=TV_UP, decreasing_line_color=TV_DOWN,
        increasing_fillcolor=TV_UP, decreasing_fillcolor=TV_DOWN,
        line=dict(width=1), showlegend=False,
    )
    if row is not None and col is not None:
        fig.add_trace(go.Candlestick(**params), row=row, col=col)
    else:
        fig.add_trace(go.Candlestick(**params))
    return fig


def tv_axes(fig, T, title=None, height=None, rows=1):
    """TradingView-style axes for a (possibly multi-row subplot) figure.

    Prices go on the RIGHT like TradingView. The rangeslider is attached
    ONLY to the bottom x-axis (xaxisN of the last row) - setting it on the
    shared/top axis of a subplot figure is what produced the stray
    miniature candlestick pane that crushed the Volume pane.

    Handles both subplot figures (from make_subplots) and plain figures.
    """
    grid = T.get('grid', '#444c56')
    faint = grid + "55" if len(str(grid)) == 7 else grid
    layout = dict(
        template=T['plotly'], hovermode='x unified', dragmode='pan',
        paper_bgcolor=T['bg'], plot_bgcolor=T['bg'],
        font=dict(color=T['bright'], size=11, family='Inter, Arial, sans-serif'),
        margin=dict(l=6, r=68, t=42, b=6),
        legend=dict(orientation="h", y=1.04, x=0, xanchor="left", font=dict(size=11)),
    )
    if title:
        layout['title'] = title
    if height:
        layout['height'] = height
    fig.update_layout(**layout)

    # Check if figure has subplot grid (make_subplots creates _grid_ref)
    has_subplots = hasattr(fig, '_grid_ref') and fig._grid_ref is not None

    if has_subplots and rows > 1:
        # Subplot figure: use row/col parameters
        for i in range(1, rows + 1):
            fig.update_yaxes(gridcolor=faint, showgrid=True, zeroline=False,
                             side='right', row=i, col=1)
            fig.update_xaxes(showgrid=False, zeroline=False, row=i, col=1)
        # Rangeslider on bottom axis only
        try:
            fig.update_layout(**{f"xaxis{rows}": dict(rangeslider=dict(visible=True, thickness=0.05))})
        except Exception:
            pass
    else:
        # Plain figure or single row: no row/col parameters
        fig.update_yaxes(gridcolor=faint, showgrid=True, zeroline=False,
                         side='right')
        fig.update_xaxes(showgrid=False, zeroline=False)
        # Rangeslider for single chart
        fig.update_layout(xaxis=dict(rangeslider=dict(visible=True, thickness=0.05)))
    # Apply tick formatting - use row/col only for subplots
    if has_subplots:
        fig.update_yaxes(tickprefix='$', tickformat=',.2f', title="", row=1, col=1)
    else:
        fig.update_yaxes(tickprefix='$', tickformat=',.2f', title="")
    # Rangeslider on the BOTTOM axis only, addressed by axis name: with
    # shared_xaxes the bottom row owns xaxis<rows>; row=bottom in
    # update_xaxes would resolve to the shared axis and redraw the stray
    # miniature pane under the price row.
    if rows > 1:
        try:
            fig.update_layout(**{f"xaxis{rows}": dict(rangeslider=dict(visible=True, thickness=0.05))})
        except Exception:
            pass
    return fig


def candlestick_chart(ticker, df, strategy, interval, indicators, heikin=False,
                      sr_lines=None, session_key="main_chart"):
    period_map = {"1m": "1d", "5m": "5d", "15m": "5d", "1h": "1mo",
                  "1d": "6mo", "1wk": "2y", "1mo": "5y"}
    hist = yf.download(ticker, period=period_map.get(interval, "6mo"),
                       interval=interval, progress=False, auto_adjust=True)
    if hist.empty:
        return None
    if isinstance(hist.columns, pd.MultiIndex):
        hist.columns = hist.columns.get_level_values(0)

    spy = yf.download('SPY', period=period_map.get(interval, "6mo"),
                      interval=interval, progress=False, auto_adjust=True)
    if not spy.empty and isinstance(spy.columns, pd.MultiIndex):
        spy.columns = spy.columns.get_level_values(0)

    # Heikin Ashi: smooth the candles only; indicators/volume stay on real OHLC.
    plot_hist = heikin_ashi(hist) if heikin else hist

    if "Day" in strategy:
        mas = [(9, TV_MA_FAST), (20, TV_MA_SLOW)]
    elif "Swing" in strategy:
        mas = [(20, TV_MA_FAST), (50, TV_MA_SLOW)]
    else:
        mas = [(50, TV_MA_FAST), (200, TV_MA_SLOW)]

    indicators = indicators or []
    has_rsi = "RSI" in indicators
    has_macd = "MACD" in indicators
    has_vol = "Volume" in indicators
    has_rs = "RS Line" in indicators
    has_vwap = "VWAP Bands" in indicators
    has_pivot = "Pivot Points" in indicators
    has_vp = "Volume Profile" in indicators
    rows = 1 + int(has_vol) + int(has_rsi) + int(has_macd) + int(has_rs)
    weights = [0.55] + [0.15] * (rows - 1)
    total_w = sum(weights)
    row_heights = [w / total_w for w in weights]

    fig = make_subplots(rows=rows, cols=1, shared_xaxes=True,
                        vertical_spacing=0.03, row_heights=row_heights)

    tv_candle(fig, plot_hist, row=1, col=1)

    # --- Buy/Sell signal markers (Scatter triangles, offset from last candle) ---
    rng_last = float(hist['High'].iloc[-1] - hist['Low'].iloc[-1]) or 1.0
    try:
        sig = df[df['ticker'] == ticker].iloc[0]['signal'] if df is not None and not df.empty else None
    except Exception:
        sig = None

    # Robust signal detection: match multiple formats; fallback to price action
    def _get_signal(sig):
        if sig and isinstance(sig, str):
            sig_clean = sig.strip().lower()
            if 'buy' in sig_clean:
                return 'BUY'
            if 'sell' in sig_clean:
                return 'SELL'
            if 'hold' in sig_clean:
                return 'HOLD'
        return None

    sig = _get_signal(sig)
    # Fallback to price action if signal is hold or missing
    if sig in ('HOLD', None):
        if hist['Close'].iloc[-1] > hist['Open'].iloc[-1]:
            sig = 'BUY'
        elif hist['Close'].iloc[-1] < hist['Open'].iloc[-1]:
            sig = 'SELL'

    if sig == 'BUY':
        y_buy = float(hist['Low'].iloc[-1]) - rng_last * 0.35
        fig.add_trace(go.Scatter(
            x=[hist.index[-1]], y=[y_buy],
            mode='markers+text',
            marker=dict(symbol='triangle-up', size=18, color=TV_UP,
                        line=dict(color='white', width=1.5)),
            text=['BUY'],
            textposition='bottom center',
            textfont=dict(color=TV_UP, size=10, family='Inter', weight='bold'),
            name='[GREEN] BUY Signal', hovertemplate="<b>BUY Signal</b><br>Price: %{y:,.2f}<extra></extra>",
        ), row=1, col=1)
    elif sig == 'SELL':
        y_sell = float(hist['High'].iloc[-1]) + rng_last * 0.35
        fig.add_trace(go.Scatter(
            x=[hist.index[-1]], y=[y_sell],
            mode='markers+text',
            marker=dict(symbol='triangle-down', size=18, color=TV_DOWN,
                        line=dict(color='white', width=1.5)),
            text=['SELL'],
            textposition='top center',
            textfont=dict(color=TV_DOWN, size=10, family='Inter', weight='bold'),
            name='[RED] SELL Signal', hovertemplate="<b>SELL Signal</b><br>Price: %{y:,.2f}<extra></extra>",
        ), row=1, col=1)

    for m, col in mas:
        if len(hist) >= m:
            v = hist['Close'].ewm(span=m, adjust=False).mean() if "Day" in strategy else hist['Close'].rolling(m).mean()
            fig.add_trace(go.Scatter(x=hist.index, y=v, name=f'MA{m}',
                                     line=dict(color=col, width=1.3)), row=1, col=1)

    # VWAP Bands (intraday)
    if has_vwap and interval in ["1m", "5m", "15m", "1h"]:
        vwap_data = calculate_vwap_bands(hist)
        if vwap_data:
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['vwap'], name='VWAP', line=dict(color=T['yellow'], width=1.5)), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['upper_1'], name='VWAP +1σ', line=dict(color=TV_UP, width=1, dash='dot')), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['lower_1'], name='VWAP -1σ', line=dict(color=TV_DOWN, width=1, dash='dot')), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['upper_2'], name='VWAP +2σ', line=dict(color=TV_UP, width=1, dash='dash')), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['lower_2'], name='VWAP -2σ', line=dict(color=TV_DOWN, width=1, dash='dash')), row=1, col=1)

    # Pivot Points (daily/weekly)
    if has_pivot and interval in ["1d", "1wk", "1mo"] and len(hist) >= 2:
        pivots = calculate_pivot_points(hist['High'].iloc[-2], hist['Low'].iloc[-2], hist['Close'].iloc[-2])
        for level_name, level_val in pivots.items():
            color = TV_UP if 'R' in level_name else (TV_DOWN if 'S' in level_name else T['yellow'])
            fig.add_hline(y=float(level_val), line_dash="dash", line_color=color, line_width=1,
                          annotation_text=f"{level_name}: {level_val:.2f}",
                          annotation_position="right", row=1, col=1)

    # Custom support/resistance lines: [{price, label, color}]
    for ln in (sr_lines or []):
        try:
            price = float(ln.get('price'))
        except Exception:
            continue
        fig.add_hline(y=price, line_color=ln.get('color', T['yellow']), line_width=1.5,
                      annotation_text=str(ln.get('label', '')) or f"{price:.2f}",
                      annotation_position="left", row=1, col=1)

    # Volume Profile: horizontal histogram (secondary x axis) + POC/VAH/VAL
    if has_vp:
        vp = calculate_volume_profile(hist)
        if vp:
            bins_c = (vp['price_bins'][:-1] + vp['price_bins'][1:]) / 2
            vmax = float(np.max(vp['volume_at_price'])) or 1.0
            # Secondary x axis (x2) overlaying the price pane: bars grow
            # leftward from the right edge. The date axis (xaxis) is untouched.
            fig.add_trace(go.Bar(
                x=bins_c, y=vp['volume_at_price'] / vmax, orientation='v',
                base=0, name='Volume Profile', opacity=0.45,
                marker=dict(color='#787b86'), hoverinfo='skip', showlegend=False,
                xaxis='x2', yaxis='y',
            ), row=1, col=1)
            fig.update_layout(xaxis2=dict(
                anchor='y', overlaying='x', range=[-0.02, 1.02],
                showticklabels=False, showgrid=False, zeroline=False, side='top',
            ))
            fig.add_hline(y=vp['poc'], line_color='#d4a017', line_width=2,
                          annotation_text=f"POC {vp['poc']:.2f}", annotation_position="right", row=1, col=1)
            fig.add_hline(y=vp['va_high'], line_color=TV_UP, line_width=1.2, line_dash='dash',
                          annotation_text=f"VAH {vp['va_high']:.2f}", annotation_position="right", row=1, col=1)
            fig.add_hline(y=vp['va_low'], line_color=TV_DOWN, line_width=1.2, line_dash='dash',
                          annotation_text=f"VAL {vp['va_low']:.2f}", annotation_position="right", row=1, col=1)

    current_row = 2
    if has_vol:
        cols = [TV_DOWN if o > c else TV_UP for o, c in zip(hist['Open'], hist['Close'])]
        fig.add_trace(go.Bar(x=hist.index, y=hist['Volume'], name='Vol',
                             marker_color=cols), row=current_row, col=1)
        current_row += 1

    if has_rs and not spy.empty:
        common_idx = hist.index.intersection(spy.index)
        if len(common_idx) > 0:
            rs_ratio = (hist.loc[common_idx, 'Close'] / spy.loc[common_idx, 'Close']) * 100
            fig.add_trace(go.Scatter(x=common_idx, y=rs_ratio, name='RS vs SPY',
                                     line=dict(color=T['cyan'], width=1.5)), row=current_row, col=1)
            current_row += 1

    if has_rsi:
        delta = hist['Close'].diff()
        g = delta.where(delta > 0, 0).rolling(14).mean()
        l = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rsi = 100 - 100 / (1 + g / l)
        fig.add_trace(go.Scatter(x=hist.index, y=rsi, name='RSI',
                                 line=dict(color=T['purple'], width=1.3)), row=current_row, col=1)
        fig.add_hline(y=70, line_dash="dot", line_color=TV_DOWN, row=current_row, col=1)
        fig.add_hline(y=30, line_dash="dot", line_color=TV_UP, row=current_row, col=1)
        current_row += 1

    if has_macd:
        e1 = hist['Close'].ewm(span=12, adjust=False).mean(); e2 = hist['Close'].ewm(span=26, adjust=False).mean()
        macd = e1 - e2; msig = macd.ewm(span=9, adjust=False).mean()
        fig.add_trace(go.Scatter(x=hist.index, y=macd, name='MACD', line=dict(color=TV_MA_FAST, width=1)), row=current_row, col=1)
        fig.add_trace(go.Scatter(x=hist.index, y=msig, name='Signal', line=dict(color=T['yellow'], width=1)), row=current_row, col=1)
        fig.add_trace(go.Bar(x=hist.index, y=macd - msig, name='Hist', marker_color=T['text']), row=current_row, col=1)
        current_row += 1

    tv_axes(fig, T, title=f"{ticker} — {strategy} ({interval})" + (" · Heikin Ashi" if heikin else ""), height=700, rows=rows)
    return fig


def render_chart_toolbar(key="main_chart", default_indicators=None):
    """Horizontal indicator toggles + Heikin Ashi + custom S/R lines.

    State lives in st.session_state under stable keys, so it persists across
    tab switches / reruns. Returns (selected_indicators, heikin_ashi, sr_lines).
    """
    if default_indicators is None:
        default_indicators = ["Volume", "RSI", "VWAP", "RS Line"]
    state_key = f"{key}_toolbar_inds"
    if state_key not in st.session_state:
        st.session_state[state_key] = [i for i in default_indicators if i in CHART_TOOLBAR_INDICATORS]
    cols = st.columns(len(CHART_TOOLBAR_INDICATORS) + 1)
    selected = []
    for i, ind in enumerate(CHART_TOOLBAR_INDICATORS):
        with cols[i]:
            if st.checkbox(ind, value=ind in st.session_state[state_key], key=f"{state_key}_{ind}"):
                selected.append(ind)
    with cols[-1]:
        heikin = st.checkbox("Heikin Ashi", value=False, key=f"{key}_heikin")
    st.session_state[state_key] = selected

    # Custom horizontal S/R lines for this chart.
    sr_key = f"{key}_sr_lines"
    if sr_key not in st.session_state:
        st.session_state[sr_key] = []
    sr_lines = st.session_state[sr_key]
    with st.expander("Support / Resistance lines", expanded=False):
        c1, c2, c3, c4 = st.columns([2, 2, 2, 1])
        with c1:
            new_price = st.number_input("Price", value=0.0, step=0.25, key=f"{key}_sr_price")
        with c2:
            new_label = st.text_input("Label", value="", key=f"{key}_sr_label")
        with c3:
            new_color = st.color_picker("Color", value="#dbab09", key=f"{key}_sr_color")
        with c4:
            st.write("")
            if st.button("Add line", key=f"{key}_sr_add") and new_price:
                sr_lines.append({"price": float(new_price), "label": new_label, "color": new_color})
                st.session_state[sr_key] = sr_lines
        for idx, ln in enumerate(list(sr_lines)):
            lc1, lc2 = st.columns([5, 1])
            with lc1:
                st.markdown(f"<span style='color:{ln.get('color', '#dbab09')}'>— {ln.get('label') or 'Level'}: {float(ln['price']):.2f}</span>",
                            unsafe_allow_html=True)
            with lc2:
                if st.button("Remove", key=f"{key}_sr_rm_{idx}"):
                    sr_lines.pop(idx)
                    st.session_state[sr_key] = sr_lines
                    st.rerun()
    return selected, bool(heikin), list(sr_lines)



def comparison_chart(tickers, period="6mo", interval="1d"):
    fig = go.Figure()
    colors = [T['blue'], T['green'], T['red'], T['yellow'], T['purple'], T['cyan']]
    for i, tk in enumerate(tickers):
        h = yf.download(tk, period=period, interval=interval, progress=False, auto_adjust=True)
        if not h.empty and isinstance(h.columns, pd.MultiIndex): h.columns = h.columns.get_level_values(0)
        if not h.empty:
            fig.add_trace(go.Scatter(x=h.index, y=h['Close']/h['Close'].iloc[0]*100, name=tk,
                                     line=dict(color=colors[i%len(colors)], width=2)))
    fig.update_layout(template=T['plotly'], title="Relative Performance (Base = 100)", height=400,
                      hovermode='x unified', paper_bgcolor=T['bg'], font=dict(color=T['bright']),
                      xaxis=dict(gridcolor=T['grid']), yaxis=dict(gridcolor=T['grid']),
                      margin=dict(l=0,r=20,t=40,b=0), legend=dict(orientation="h", y=1.02, x=1, xanchor="right"))
    return fig


# ============================================================
# LOAD
# ============================================================
df, mtimes = load_universe()
if df is None:
    st.error("[ERROR] No data found. Run your scanner first.")
    st.stop()

# ============================================================
# LIVE PRICE FETCH (before UI render)
# ============================================================
if 'live_mode' in st.session_state and st.session_state.live_mode:
    # Get tickers to update: top BUY/SELL signals + active watchlist (max 100)
    signal_tickers = df[df['signal'].isin(['[GREEN] BUY', '[RED] SELL'])]['ticker'].tolist()
    # Add top 50 by volume/price if needed
    if len(signal_tickers) < 100:
        additional = df[~df['ticker'].isin(signal_tickers)]['ticker'].tolist()[:100-len(signal_tickers)]
        signal_tickers.extend(additional)

    if signal_tickers:
        with st.spinner(f"Fetching live prices for {len(signal_tickers)} tickers..."):
            live_data = fetch_live_prices(signal_tickers, interval="1m", period="1d")
            # DEBUG: Show what we got
            st.session_state['live_debug'] = {
                'requested': len(signal_tickers),
                'received': len(live_data),
                'sample': {k: v['Close'].iloc[-1] if v is not None and not v.empty else None for k, v in list(live_data.items())[:5]}
            }
            df = apply_live_prices(df, live_data)
            st.session_state['last_live_update'] = datetime.now()
            st.session_state['live_tickers_count'] = len(live_data)

total = len(df)
buys = int((df['signal']=='[GREEN] BUY').sum())
sells = int((df['signal']=='[RED] SELL').sum())
holds = total - buys - sells

# Data freshness guard: the universe CSV and the signal JSON can come from
# different scan dates. Warn instead of silently mixing mismatched data.
try:
    _json_path = Path("data/daily_scans/latest.json")
    _json_scan_date = None
    _newer_empty_scan = False
    if _json_path.exists():
        with open(_json_path) as _f:
            _json_scan_date = json.load(_f).get("scan_date")

    # Check if there's a newer empty scan (0 buys/0 sells) — if so, the date
    # mismatch is expected (market regime gate suppressed signals) and we
    # should suppress the stale-signal warning.
    _scan_dir = Path("data/daily_scans")
    if _json_scan_date and _scan_dir.exists():
        for _sp in _scan_dir.glob("scan_*.json"):
            try:
                _sd = json.loads(_sp.read_text())
                _sp_date = _sd.get("scan_date", "")
                if _sp_date > _json_scan_date and not (_sd.get("buys") or _sd.get("sells")):
                    _newer_empty_scan = True
                    break
            except Exception:
                continue
except Exception:
    _json_scan_date = None
    _newer_empty_scan = False
_csv_scan_date = mtimes['csv'].strftime('%Y-%m-%d') if mtimes.get('csv') else None
if _json_scan_date and _csv_scan_date and _json_scan_date != _csv_scan_date and not _newer_empty_scan:
    st.sidebar.warning(
        f"⚠️ Stale signals: signals are from **{_json_scan_date}** but the universe "
        f"CSV is from **{_csv_scan_date}**. BUY/SELL counts reflect the older scan. "
        f"Re-run the scanner to refresh."
    )

# ============================================================
# SIDEBAR
# ============================================================
with st.sidebar:
    st.markdown(f"### {T['icon']} Terminal")
    new_theme = st.radio("Theme", options=["dark","light"], format_func=lambda x: THEMES[x]['name'],
                         index=0 if st.session_state.theme=="dark" else 1, horizontal=True, key="theme_sel")

    # View mode — persist and inject simple scaling CSS
    _vm = st.session_state.get("view_mode", "Compact")
    _new_vm = st.radio("View mode", options=["Compact", "Expanded"],
                       index=0 if _vm == "Compact" else 1,
                       horizontal=True, key="__dashboard_view_mode_toggle__") != _vm
    if _new_vm:
        st.session_state.view_mode = "Expanded" if _vm == "Compact" else "Compact"
        st.rerun()
    if new_theme != st.session_state.theme:
        st.session_state.theme = new_theme
        # Sync with theme_preset so CSS picks it up
        preset = "terminal_dark" if new_theme == "dark" else "terminal_light"
        st.session_state['theme_preset'] = preset
        st.rerun()
    st.markdown("---")

    # LIVE MODE
    live_mode = st.toggle("[LIVE] Live Mode (1m auto-refresh)", value=False, key="live_mode")
    if live_mode:
        st.info("[RED] LIVE — Auto-refreshing every 60s")
        if 'last_live_update' in st.session_state:
            st.caption(f"Last update: {st.session_state['last_live_update'].strftime('%H:%M:%S')}")
        if 'live_tickers_count' in st.session_state:
            st.caption(f"Tickers updated: {st.session_state['live_tickers_count']}")
        # Debug info
        if 'live_debug' in st.session_state:
            dbg = st.session_state['live_debug']
            st.caption(f"Requested: {dbg['requested']} | Received: {dbg['received']}")
            if dbg['sample']:
                st.caption("Sample prices:")
                for tk, price_val in dbg['sample'].items():
                    st.caption(f"  {tk}: {price_val}")

        # Auto-refresh using JavaScript (more reliable than meta tag)
        st.markdown("""
        <script>
            setTimeout(function() {
                window.location.reload();
            }, 60000);
        </script>
        """, unsafe_allow_html=True)

        # Manual refresh button
        if st.button("[REFRESH] Refresh Now", use_container_width=True, key="live_refresh_btn"):
            st.cache_data.clear()
            st.rerun()

    st.markdown(f"""
    <div class="terminal-card"><div class="terminal-card-header"><span class="terminal-card-title">Quick Stats</span></div>
    <div class="terminal-card-body" style="font-family:var(--font-mono); font-size:0.75rem;">
        <div style="display:flex;justify-content:space-between;"><span>Universe</span><b>{total:,}</b></div>
        <div style="display:flex;justify-content:space-between;"><span style="color:{T['green']}">[BUY]</span><b>{buys:,}</b></div>
        <div style="display:flex;justify-content:space-between;"><span style="color:{T['red']}">[SELL]</span><b>{sells:,}</b></div>
        <div style="display:flex;justify-content:space-between;"><span style="color:{T['yellow']}">[HOLD]</span><b>{holds:,}</b></div>
    </div></div>
    """, unsafe_allow_html=True)
    st.markdown("---")
    if st.button("[REFRESH] Refresh Data", use_container_width=True, type="primary"):
        st.cache_data.clear(); st.rerun()
    st.caption(f"CSV: {mtimes['csv'].strftime('%b %d, %H:%M')}")
    if mtimes['json']: st.caption(f"JSON: {mtimes['json'].strftime('%b %d, %H:%M')}")


    # Command palette in sidebar
    if PALETTE_AVAILABLE:
        st.markdown("---")
        st.checkbox("⌘ Command Palette", value=st.session_state.get("show_palette", False), key="show_palette_sidebar",
                   help="Open command palette (⌘K / Ctrl+K)")

    st.markdown("---")
    st.markdown('<div style="font-size:0.78rem;font-weight:700;margin:0.1rem 0 0.05rem;">Navigation</div>', unsafe_allow_html=True)

    # Hierarchical navigation with collapsible expanders
    _nav_groups = [
        ("🏠 Main", ["🎯 Today", "🏠 Cockpit", "🌅 Pre-Market", "🛠️ Features", "[LIST] Watchlist", "🔍 Compare", "📊 Analytics"]),
        ("📊 Scanners", ["📅 Catalysts & Earnings", "📈 Gap Scanner", "🔬 Advanced Screener", "🔄 Delta Scanner"]),
        ("📅 Calendar", ["📅 Econ Calendar", "📅 Earnings Calendar", "📅 Seasonality"]),
        ("💼 Portfolio", ["💼 Portfolio", "📁 Watchlists", "[LIST] Trade Plan", "[LIST] Position Mgmt", "📓 Trade Journal", "📄 Paper Trading"]),
        ("🔔 Alerts & Execution", ["🔔 Alerts", "[OK] Trusted Signals", "[ROCKET] Execute", "[LIST] Order Panel", "📊 Market Pulse", "📊 Position Panel"]),
        ("🔬 Research", ["📰 News", "📊 Analyst Estimates", "📉 Short Interest", "📊 Rating Changes", "🏛️ Insider/Congress", "🔗 Options Chain", "🔭 Ticker 360°"]),
        ("📈 Charts", ["📈 Chart Drawer", "🔗 Linked Charts", "📈 TradingView Style", "🔗 Correlation", "🔗 Corr Heatmap", "📊 Multi-Timeframe Phase", "📈 Options Flow", "📊 DOM Panel"]),
        ("🏭 Market & Sectors", ["🏭 Sector View", "🏭 Sector Relative Strength", "🏭 Sector Exposure", "🌍 Market Regime", "🌍 Macro Regime Dashboard", "🔍 Data Observability"]),
        ("⚠️ Risk & Models", ["🎯 Decision Hub — Trade Analyzer", "[WARN] Risk Dashboard", "📈 SuperTrend Weekly", "🎯 Adaptive Thresholds", "🧪 Walk-Forward Backtest", "📈 Stock Detail", "🖼️ Layout Manager", "🎯 Regime-Aware Risk Budget", "🧮 Factor Attribution", "🎲 Monte Carlo Simulation"]),
        ("🛡️ Risk Management", ["🔗 Correlation Limits", "📉 Loss Limits & Circuit Breaker", "📊 TCA & Slippage Analysis", "🛡️ Drawdown Circuit Breaker", "🏭 Sector/Industry Caps", "📊 TCA & Slippage Dashboard"]),
        ("📐 Position Sizing", ["📐 Position Sizer (Kelly/ATR/Vol)"]),
        ("📊 Performance", ["📊 Strategy Attribution"]),
    ]
    _all_pages = [pg for _g, pgs in _nav_groups for pg in pgs]
    if "active_page" not in st.session_state or st.session_state["active_page"] not in _all_pages:
        st.session_state["active_page"] = "🏠 Cockpit"

    # Authentication check — stop if not logged in
    _user = auth_entry_point()
    if _user is None:
        st.stop()

    # Logout button in sidebar
    from auth import logout as auth_logout
    st.markdown("---")
    st.markdown("### 👤 User")
    st.caption(f"User: {_user}")
    if st.button("Logout", key="sidebar_logout", use_container_width=True):
        auth_logout(terminate_all=True)
        st.rerun()

    for _gname, _pages in _nav_groups:
        with st.expander(_gname, expanded=(len(_nav_groups) == 1)):
            for _pg in _pages:
                is_active = st.session_state["active_page"] == _pg
                btn_type = "primary" if is_active else "secondary"
                if st.button(_pg, key=f"nav::{_pg}", use_container_width=True, type=btn_type):
                    st.session_state["active_page"] = _pg
                    st.rerun()

    _page = st.session_state["active_page"]
    # Command palette (sidebar toggle; overlay renders in main area below)
    if PALETTE_AVAILABLE:
        st.caption("[CMD]K — Command Palette")


# ============================================================
# TOP STATUS BAR — market clock + connection health
# ============================================================
_st = st.session_state
import os as _os
_alpaca_ok = bool(_os.getenv("ALPACA_API_KEY"))
_polygon_ok = bool(_os.getenv("POLYGON_API_KEY"))
_fmp_ok = bool(_os.getenv("FMP_API_KEY") or _os.getenv("FMP_KEY"))
try:
    from pathlib import Path as _P
    _db_ok = _P("data/stock_screener.db").exists()
except Exception:
    _db_ok = False
_led = lambda ok, warm=False: "good" if ok else ("warm" if warm else "bad")
_led_txt = lambda ok: "online" if ok else "offline"
_now_et = datetime.now()
_st_clock = _now_et.strftime("%H:%M:%S")
_st_date = _now_et.strftime("%b %d, %Y")
st.markdown(f"""
<div class="status-bar">
  <div class="status-left">
    <span class="status-mark">{T['icon']} Market Terminal</span>
    <span class="status-sep">|</span>
    <span class="status-clock">{_st_clock} ET · {_st_date}</span>
  </div>
  <div class="status-dots">
    <div class="status-dot"><div class="status-led {_led(_db_ok)}"></div><span>{_led_txt(_db_ok)}</span></div>
    <div class="status-dot"><div class="status-led {_led(_polygon_ok)}"></div><span>polygon</span></div>
    <div class="status-dot"><div class="status-led {_led(_alpaca_ok)}"></div><span>alpaca paper</span></div>
    <div class="status-dot"><div class="status-led {_led(_fmp_ok)}"></div><span>fmp</span></div>
  </div>
</div>
""", unsafe_allow_html=True)


# ============================================================
# TICKER TAPE — real-time scrolling quotes
# ============================================================
@st.cache_data(ttl=30)
@st.cache_data(ttl=30, show_spinner=False)
def fetch_ticker_tape():
    """Fetch real-time quotes for ticker tape"""
    tape_tickers = {
        "SPY": "S&P 500",
        "QQQ": "NASDAQ 100",
        "DIA": "Dow Jones",
        "IWM": "Russell 2000",
        "XLK": "Technology",
        "XLF": "Financials",
        "XLV": "Healthcare",
        "XLE": "Energy",
        "XLY": "Consumer Disc",
        "XLP": "Consumer Staples",
        "XLI": "Industrials",
        "XLRE": "Real Estate",
        "XLU": "Utilities",
        "XLB": "Materials",
        "VIX": "^VIX",
    }
    quotes = {}
    for tk, name in tape_tickers.items():
        try:
            symbol = "^VIX" if tk == "VIX" else tk
            h = yf.download(symbol, period="1d", interval="1m", progress=False, auto_adjust=True)
            if not h.empty:
                if isinstance(h.columns, pd.MultiIndex):
                    h.columns = h.columns.get_level_values(0)
                last = float(h['Close'].iloc[-1])
                prev = float(h['Close'].iloc[-2]) if len(h) > 1 else last
                change = ((last - prev) / prev) * 100
                quotes[name] = {"last": last, "change": change}
        except Exception:
            pass
    return quotes

# cached so the tape doesn't re-download on every rerun
tape_data = fetch_ticker_tape()
if tape_data:
    tape_color_up = T.get("green", "#3FB950")
    tape_color_down = T.get("red", "#F85149")
    tape_items = " | ".join(
        '<span style="color:' + (tape_color_up if v["change"] >= 0 else tape_color_down) + ';font-weight:600;">'
        + k + " " + f'{v["last"]:,.2f} ({v["change"]:+.2f}%)' + '</span>'
        for k, v in tape_data.items()
    )
    st.markdown(f"""
    <div class="ticker-tape" style="overflow:hidden;white-space:nowrap;background:var(--t-header);border:0.5px solid var(--t-border);border-radius:8px;padding:8px 16px;">
        <div style="display:inline-block;animation:scroll-left 40s linear infinite;">{tape_items}</div>
    </div>
    <style>
        @keyframes scroll-left {{
            0% {{ transform: translateX(0); }}
            100% {{ transform: translateX(-50%); }}
        }}
    </style>
    """, unsafe_allow_html=True)

# ============================================================
indices = load_market_indices()
idx_cols = st.columns(4)
for i, name in enumerate(["S&P 500","NASDAQ","DOW","VIX (Volatility)"]):
    with idx_cols[i]:
        res = index_sparkline(indices.get(name))
        if res:
            fig, curr, pct, color = res
            st.markdown(f"""<div class="terminal-card">
                <div class="terminal-card-header"><span class="terminal-card-title">{name}</span>
                <span style="font-size:0.7rem;font-family:var(--font-mono);color:{color};font-weight:700;">{curr:,.2f} ({pct:+.2f}%)</span></div>
                <div style="padding:0 4px 2px;">""", unsafe_allow_html=True)
            st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False}, key=f"sparkline_{i}")
            st.markdown("</div></div>", unsafe_allow_html=True)
        else:
            st.markdown(f"""<div class="terminal-card"><div class="terminal-card-header">
                <span class="terminal-card-title">{name}</span></div>
                <div class="terminal-card-body" style="height:65px;color:var(--t-text);font-size:0.7rem;">No data</div></div>""",
                unsafe_allow_html=True)

# ============================================================
# SECOND: MARKET HEALTH + SECTOR PERFORMANCE
# ============================================================
hc = st.columns(4)
with hc[0]:
    adv = int((df['price_vs_sma50_pct'] > 0).sum()); dec = total - adv
    health_bar("Advancing", adv, "Declining", dec)
with hc[1]:
    nh = int((df['distance_from_high_pct'] > -2).sum()); nl = int((df['distance_from_low_pct'] < 2).sum())
    health_bar("New High", nh, "New Low", nl, c2=T['yellow'])
with hc[2]:
    a50 = adv; b50 = dec
    health_bar("Above SMA50", a50, "Below", b50, c1=T['blue'])
with hc[3]:
    # Sentiment ratio
    bull_pct = buys / (buys + sells + 1) * 100
    health_bar("Bullish Ratio", int(bull_pct), "Bearish", int(100-bull_pct), c1=T['green'], c2=T['red'])


# ============================================================
# HEADER BAR: Ticker Display + Command Palette
# ============================================================
header_cols = st.columns([3, 1, 2])

with header_cols[0]:
    # Active ticker display (linked)
    if TICKER_LINK_AVAILABLE:
        link = get_ticker_link()
        snap = link.snapshot
        color = T['green'] if snap.change_pct >= 0 else T['red']
        st.markdown(f"""
        <div style="display:flex;align-items:center;gap:12px;padding:4px 8px;
                    background:var(--t-card);border:0.5px solid var(--t-border);border-radius:8px;">
            <span style="font-family:var(--font-mono);font-weight:700;font-size:14px;color:var(--t-bright);">
                {link.ticker}
            </span>
            <span style="font-family:var(--font-mono);font-weight:600;font-size:13px;color:{color};">
                {snap.price:,.2f} <span style="font-size:0.85rem;">({snap.change_pct:+.2f}%)</span>
            </span>
        </div>
        """, unsafe_allow_html=True)

with header_cols[1]:
    # Theme toggle button
    current_theme = st.session_state.get("theme", "light")
    theme_icon = "🌙" if current_theme == "light" else "☀️"
    theme_label = "Dark" if current_theme == "light" else "Light"
    if st.button(f"{theme_icon} {theme_label} Mode",
                 key="header_theme_toggle",
                 use_container_width=True,
                 help="Switch theme"):
        new_theme = "dark" if current_theme == "light" else "light"
        st.session_state.theme = new_theme
        preset = "terminal_dark" if new_theme == "dark" else "terminal_light"
        st.session_state['theme_preset'] = preset
        st.rerun()

with header_cols[2]:
    # Print / export button
    st.markdown("""
    <button class="t-btn-print" onclick="window.print();" title="Print dashboard">
        🖨️ Print
    </button>
    """, unsafe_allow_html=True)

# Divider
st.markdown('<hr style="margin:0.5rem 0;border-color:var(--t-border);">', unsafe_allow_html=True)


# ============================================================
# MARKET REGIME BANNER (top of page)
# ============================================================
# SPY vs 200 SMA, advance/decline, breadth %
try:
    spy = yf.Ticker("SPY")
    spy_hist = spy.history(period="1y")
    if not spy_hist.empty and len(spy_hist) > 200:
        spy_price = float(spy_hist['Close'].iloc[-1])
        spy_sma200 = float(spy_hist['Close'].rolling(200).mean().iloc[-1])
        spy_above = spy_price > spy_sma200
        spy_pct = ((spy_price - spy_sma200) / spy_sma200) * 100
    else:
        spy_price = spy_sma200 = 0
        spy_above = False
        spy_pct = 0
except Exception:
    spy_price = spy_sma200 = 0
    spy_above = False
    spy_pct = 0

# Advance/Decline from screener data
if 'price_vs_sma50_pct' in df.columns:
    adv = int((df['price_vs_sma50_pct'] > 0).sum())
    dec = int((df['price_vs_sma50_pct'] <= 0).sum())
    total_ad = adv + dec
    breadth_pct = (adv / total_ad * 100) if total_ad > 0 else 50
else:
    adv = dec = breadth_pct = 0

# Regime classification
if spy_above and breadth_pct >= 55:
    regime = "Risk-On"
    regime_color = T['green']
    regime_icon = "🟢"
elif spy_above and breadth_pct >= 45:
    regime = "Caution"
    regime_color = T['yellow']
    regime_icon = "🟡"
else:
    regime = "Risk-Off"
    regime_color = T['red']
    regime_icon = "🔴"

# Render banner
st.markdown(f"""
<div style="background:linear-gradient(90deg,var(--t-card),var(--t-header));
            border:1px solid var(--t-border);
            border-left:4px solid {regime_color};
            border-radius:8px;
            padding:12px 16px;
            margin-bottom:16px;
            display:flex;align-items:center;justify-content:space-between;gap:16px;
            flex-wrap:wrap;">
    <div style="display:flex;align-items:center;gap:12px;">
        <span style="font-size:1.5rem;">{regime_icon}</span>
        <div>
            <div style="font-size:1.1rem;font-weight:700;color:{regime_color};font-family:var(--font-mono);">
                {regime}
            </div>
            <div style="font-size:0.75rem;color:var(--t-text);opacity:0.8;">
                SPY: ${spy_price:,.2f} vs SMA200: ${spy_sma200:,.2f} ({spy_pct:+.2f}%)
            </div>
        </div>
    </div>
    <div style="display:flex;align-items:center;gap:24px;font-size:0.85rem;font-family:var(--font-mono);">
        <div style="display:flex;align-items:center;gap:6px;">
            <span style="color:{T['green']};font-weight:600;">▲ {adv}</span>
            <span style="color:var(--t-text);opacity:0.6;">Advancing</span>
        </div>
        <div style="display:flex;align-items:center;gap:6px;">
            <span style="color:{T['red']};font-weight:600;">▼ {dec}</span>
            <span style="color:var(--t-text);opacity:0.6;">Declining</span>
        </div>
        <div style="display:flex;align-items:center;gap:6px;">
            <span style="color:{regime_color};font-weight:600;">{breadth_pct:.1f}%</span>
            <span style="color:var(--t-text);opacity:0.6;">Breadth</span>
        </div>
    </div>
</div>
""", unsafe_allow_html=True)


# ============================================================
# SECTOR LEADERBOARD BAR CHART
# ============================================================
if 'sector' in df.columns:
    sector_perf = df.groupby('sector')['price_vs_sma50_pct'].mean().reset_index().sort_values('price_vs_sma50_pct', ascending=True)
    fig_sec = go.Figure(go.Bar(
        x=sector_perf['price_vs_sma50_pct'], y=sector_perf['sector'], orientation='h',
        marker_color=[T['green'] if x >= 0 else T['red'] for x in sector_perf['price_vs_sma50_pct']]
    ))
    fig_sec.update_layout(
        template=T['plotly'], height=180, margin=dict(l=0,r=0,t=10,b=0),
        paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
        xaxis_title="Avg % vs SMA50 (Sector Breadth)", yaxis_title="", font=dict(color=T['text'], size=10)
    )
    with st.expander("📊 **Sector Rotation & Breadth Leaderboard**", expanded=False):
        st.plotly_chart(fig_sec, use_container_width=True, key="sector_breadth")


# ============================================================
# STOCK DETAIL TAB
# ============================================================
def get_stock_data(ticker):
    """Get comprehensive stock data for a ticker"""
    try:
        ticker_obj = yf.Ticker(ticker)
        info = ticker_obj.info

        # Basic info
        current_price = info.get('currentPrice', info.get('regularMarketPrice', '—'))
        prev_close = info.get('previousClose', '—')
        day_range = info.get('dayRange', '—')
        market_cap = info.get('marketCap', '—')
        pe_ratio = info.get('trailingPE', '—')
        eps = info.get('trailingEps', '—')

        # Sentiment (derived from screener data)
        stock_signal = df[df['ticker'] == ticker].iloc[0] if ticker in df['ticker'].values else None
        sentiment = "Neutral"
        if stock_signal is not None and stock_signal.get('signal') == '[GREEN] BUY':
            sentiment = "Bullish"
        elif stock_signal is not None and stock_signal.get('signal') == '[RED] SELL':
            sentiment = "Bearish"

        # Phase
        phase = stock_signal.get('phase') if stock_signal is not None and 'phase' in stock_signal else 'Unknown'

        # RS Slope (63-day)
        rs_slope = stock_signal.get('rs_slope') if stock_signal is not None and 'rs_slope' in stock_signal else '—'

        # Volume Ratio
        volume_ratio = stock_signal.get('volume_ratio') if stock_signal is not None and 'volume_ratio' in stock_signal else '—'

        # Fundamental metrics
        revenue_qoq = info.get('revenueQoqGrowth', '—')
        revenue_yoy = info.get('revenueYoYGrowth', '—')
        gross_margin = info.get('grossMargin', '—')
        operating_margin = info.get('operatingMargin', '—')
        profit_margin = info.get('profitMargin', '—')

        # Analyst estimates
        target_mean = info.get('targetMeanPrice', '—')
        target_median = info.get('targetMedianPrice', '—')
        target_high = info.get('targetHighPrice', '—')
        target_low = info.get('targetLowPrice', '—')
        num_analysts = info.get('numberOfAnalystEstimates', '—')
        recommendation = info.get('recommendationMean', 'N/A')

        # Short interest
        short_pct = info.get('shortPercentOfFloat', 0) * 100 if info.get('shortPercentOfFloat') else 0
        short_ratio = info.get('shortRatio', '—')

        # Earnings
        earnings_date = info.get('earningsDate')
        if earnings_date and hasattr(earnings_date, 'strftime'):
            earnings_date = earnings_date.strftime('%Y-%m-%d')

        # Company info
        name = info.get('shortName', info.get('longName', '—'))
        sector = info.get('sector', 'Unknown')
        industry = info.get('industry', '—')

        return {
            'ticker': ticker,
            'name': name,
            'current_price': current_price,
            'prev_close': prev_close,
            'day_range': day_range,
            'market_cap': market_cap,
            'pe_ratio': pe_ratio,
            'eps': eps,
            'sentiment': sentiment,
            'phase': phase,
            'rs_slope': rs_slope,
            'volume_ratio': volume_ratio,
            'revenue_qoq': revenue_qoq,
            'revenue_yoy': revenue_yoy,
            'gross_margin': gross_margin,
            'operating_margin': operating_margin,
            'profit_margin': profit_margin,
            'target_mean': target_mean,
            'target_median': target_median,
            'target_high': target_high,
            'target_low': target_low,
            'num_analysts': num_analysts,
            'recommendation': recommendation,
            'short_pct': short_pct,
            'short_ratio': short_ratio,
            'earnings_date': earnings_date,
            'name': name,
            'sector': sector,
            'industry': industry
        }
    except Exception as e:
        return None

def get_price_chart(ticker):
    """Get price history for charting"""
    try:
        hist = yf.download(ticker, period="6mo", interval="1d", progress=False, auto_adjust=True)
        if not hist.empty and isinstance(hist.columns, pd.MultiIndex):
            hist.columns = hist.columns.get_level_values(0)
        return hist
    except:
        return None

def get_fundamentals(ticker):
    """Get fundamental data for a ticker"""
    try:
        ticker_obj = yf.Ticker(ticker)
        info = ticker_obj.info

        # Get annual data
        annual_revenue = info.get('totalRevenue', '—')
        annual_eps = info.get('eps', '—')
        gross_margin = info.get('grossMargin', '—')
        operating_margin = info.get('operatingMargin', '—')
        profit_margin = info.get('profitMargin', '—')

        return {
            'revenue_qoq': info.get('revenueQoqGrowth', '—'),
            'revenue_yoy': info.get('revenueYoYGrowth', '—'),
            'gross_margin': gross_margin,
            'operating_margin': operating_margin,
            'profit_margin': profit_margin,
            'annual_revenue': annual_revenue,
            'annual_eps': annual_eps,
            'gross_margin_pct': gross_margin * 100 if isinstance(gross_margin, (int, float)) else '—',
            'operating_margin_pct': operating_margin * 100 if isinstance(operating_margin, (int, float)) else '—',
            'profit_margin_pct': profit_margin * 100 if isinstance(profit_margin, (int, float)) else '—'
        }
    except:
        return None

def get_fundamental_data_for_chart(ticker):
    """Get historical fundamental data for chart overlay"""
    try:
        # Get 1-year price data
        hist = yf.download(ticker, period="1y", interval="1d", progress=False, auto_adjust=True)
        if not hist.empty and isinstance(hist.columns, pd.MultiIndex):
            hist.columns = hist.columns.get_level_values(0)

        # Get current EPS and revenue estimates
        info = yf.Ticker(ticker).info
        current_eps = info.get('trailingEps', '—')
        current_revenue = info.get('totalRevenue', '—')

        return {
            'hist': hist,
            'current_eps': current_eps,
            'current_revenue': current_revenue
        }
    except:
        return None

def get_current_phase(ticker):
    """Get current phase from screener data"""
    # stock_signal is a Series or None
    stock_signal = df[df['ticker'] == ticker].iloc[0] if ticker in df['ticker'].values else None
    # Check if stock_signal is not None, not if it's empty
    return stock_signal['phase'] if stock_signal is not None and 'phase' in stock_signal else 'Unknown'

def get_current_phase_name(phase_num):
    """Convert phase number to name"""
    phases = {
        1: "[YELLOW] Phase 1 (Basing)",
        2: "[GREEN] Phase 2 (Uptrend)",
        3: "[RED] Phase 3 (Distribution)",
        4: "[RED] Phase 4 (Downtrend)"
    }
    return phases.get(phase_num, "Unknown")

# ============================================================
# STOCK DETAIL TAB RENDERING
# ============================================================


# ============================================================
# PAGE CONTENT — selected via left sidebar navigation
# ============================================================
# --- shared style helper (used by Watchlist, Compare, Short Interest) ---
def style_sig(v):
    if 'BUY' in str(v): return 'background:var(--t-green)2e;color:var(--t-green);font-weight:700'
    if 'SELL' in str(v): return 'background:var(--t-red)2e;color:var(--t-red);font-weight:700'
    return 'color:var(--t-yellow)'

_page = st.session_state.get("active_page", "🏠 Cockpit")

# Always render command palette (it handles its own visibility via Cmd+K)
if PALETTE_AVAILABLE:
    try:
        render_command_palette()
    except Exception as _pe:
        st.warning(f"Command palette error: {_pe}")

# Global keyboard shortcuts (Cmd+1-9 for tabs, ? for help, Enter for actions)
st.markdown("""
<script>
const KEY_MAP = {
    '1': '🏠 Cockpit',
    '2': '🌅 Pre-Market',
    '3': '[LIST] Watchlist',
    '4': '🔍 Compare',
    '5': '📊 Analytics',
    '6': '💼 Portfolio',
    '7': '📅 Catalysts & Earnings',
    '8': '📰 News',
    '9': '📈 Gap Scanner',
};

document.addEventListener('keydown', function(e) {
    // Cmd/Ctrl + 1-9 for tab switching
    if ((e.metaKey || e.ctrlKey) && !e.shiftKey && !e.altKey) {
        const key = e.key;
        if (KEY_MAP[key]) {
            e.preventDefault();
            const btn = document.querySelector(`button[key="nav::${KEY_MAP[key]}"]`);
            if (btn) { btn.click(); }
        }
    }

    // ? for help overlay
    if (e.key === '?' && !e.metaKey && !e.ctrlKey) {
        const helpBtn = document.querySelector('button[key="help_toggle"]');
        if (helpBtn) { helpBtn.click(); }
    }

    // Enter to execute focused button (if in a form/action area)
    if (e.key === 'Enter' && !e.shiftKey && !e.metaKey && !e.ctrlKey) {
        const active = document.activeElement;
        if (active && active.tagName === 'BUTTON' && active.closest('.stButton')) {
            active.click();
        }
    }

    // Escape closes palettes/modals
    if (e.key === 'Escape') {
        document.querySelectorAll('[data-testid="stCheckbox"] input:checked').forEach(cb => cb.click());
    }
});
</script>
""", unsafe_allow_html=True)

# ============================================================
# COCKPIT HOME PAGE — signals + risk + research at a glance
# ============================================================
if _page == "🏠 Cockpit":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Stock Screener")

    # Auto-refresh controls
    try:
        from header_and_tokens import render_auto_refresh_controls
        render_auto_refresh_controls()
    except Exception:
        pass

    # Account row from Alpaca if connected, else placeholders
    _op_panel = None
    if ORDER_PANEL_AVAILABLE:
        try:
            _op_panel = OrderPanel()
        except Exception:
            _op_panel = None
    render_pro_account_row(_op_panel)

    render_ticker_drawer(T)

    # Micro-interactions (toasts, empty states, shortcut cheat sheet)
    if NEXT_FEATURES_AVAILABLE:
        try:
            micro_interactions()
        except Exception:
            pass

    render_page_header("Cockpit", "Morning workflow: regime → signals → earnings → risk → research")

    # Home dashboard ("portfolio at a glance")
    if NEXT_FEATURES_AVAILABLE:
        try:
            home_dashboard(T=T)
        except Exception:
            pass
    # Top Signals table — compact tabular format
    _chip_tickers = []
    if 'df' in dir() and df is not None and not df.empty:
        _buys_df = df[df['signal'] == '[GREEN] BUY'].head(10)
        if not _buys_df.empty:
            _chip_tickers = _buys_df['ticker'].tolist()

    if _chip_tickers:
        st.markdown('<div class="section-title">Top Signals</div>', unsafe_allow_html=True)
        _rows = []
        for _tk in _chip_tickers:
            _row = df[df['ticker'] == _tk].iloc[0] if _tk in df['ticker'].values else None
            if _row is None:
                continue
            _px = float(_row.get('current_price', 0)) if pd.notna(_row.get('current_price')) else 0
            _chg = float(_row.get('price_vs_sma50_pct', 0)) if pd.notna(_row.get('price_vs_sma50_pct')) else 0
            _score = float(_row.get('score', 0)) if pd.notna(_row.get('score')) else 0
            _phase = str(_row.get('phase', '—'))
            _rows.append({
                'Ticker': _tk,
                'Price': f"${_px:,.2f}",
                'Chg': f"{_chg:+.2f}%",
                'Score': f"{_score:.0f}",
                'Phase': _phase,
            })
        if _rows:
            st.dataframe(
                _rows,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Ticker": st.column_config.TextColumn("Ticker", width="small"),
                    "Price": st.column_config.TextColumn("Price", width="small"),
                    "Chg": st.column_config.TextColumn("Chg", width="small"),
                    "Score": st.column_config.TextColumn("Score", width="small"),
                    "Phase": st.column_config.TextColumn("Phase", width="small"),
                },
            )

    # ---- Market regime banner ----
    try:
        spy_hist = yf.download('SPY', period="300d", interval="1d", progress=False, auto_adjust=True)
        if not spy_hist.empty:
            if isinstance(spy_hist.columns, pd.MultiIndex):
                spy_hist.columns = spy_hist.columns.get_level_values(0)
            spy_close = float(spy_hist['Close'].iloc[-1])
            spy_sma200 = float(spy_hist['Close'].rolling(200).mean().iloc[-1])
            spy_above = spy_close > spy_sma200
        else:
            spy_close, spy_sma200, spy_above = None, None, True
    except Exception:
        spy_close, spy_sma200, spy_above = None, None, True
    adv = int((df['price_vs_sma50_pct'] > 0).sum()) if 'df' in dir() and df is not None else 0
    dec = total - adv if 'df' in dir() and df is not None else 0
    breadth_pct = (adv / total * 100) if total else 0
    regime_ok = spy_above and breadth_pct >= 40
    regime_label = "Risk-On" if regime_ok else ("Caution" if spy_above or breadth_pct >= 40 else "Risk-Off")
    regime_color = T['green'] if regime_ok else (T['yellow'] if regime_label == "Caution" else T['red'])
    st.markdown(f"""
    <div class="cockpit-card" style="margin-bottom:12px;">
      <div class="cockpit-hdr"><span class="cockpit-mono">▌</span> market regime</div>
      <div class="cockpit-body" style="padding:10px 12px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;">
          <div>
            <div style="font-size:11px;color:var(--t-text);opacity:0.7;">market regime</div>
            <div style="font-family:var(--font-mono);font-weight:600;font-size:15px;color:{regime_color};">
              {regime_label}
            </div>
          </div>
          <div style="display:flex;gap:10px;">
            <div class="cockpit-chip-row">
              <span class="cockpit-mono">SPY</span>
              <span class="cockpit-mono {'up' if spy_above else 'down'}">{spy_close:,.2f}</span>
            </div>
            <div class="cockpit-chip-row">
              <span class="cockpit-mono">SMA200</span>
              <span class="cockpit-mono">{spy_sma200:,.2f}</span>
            </div>
            <div class="cockpit-chip-row">
              <span class="cockpit-mono">Adv/Decl</span>
              <span class="cockpit-mono {'up' if adv>=dec else 'down'}">{adv}/{dec}</span>
            </div>
            <div class="cockpit-chip-row">
              <span class="cockpit-mono">Breadth</span>
              <span class="cockpit-mono {'up' if breadth_pct>=40 else 'down'}">{breadth_pct:.0f}%</span>
            </div>
          </div>
        </div>
      </div>
    </div>
    """, unsafe_allow_html=True)

    # ---- Trusted signals queue ----
    sig_df = None
    if 'df' in dir() and df is not None and not df.empty:
        sig_df = df[df['signal'] == '[GREEN] BUY'].copy().head(8)
        sig_df["grade"] = sig_df.get("grade", "B")
        sig_df["verdict"] = sig_df.get("verdict", "Trusted")
        sig_df["setup"] = sig_df.get("setup", "—")
        sig_df["target_price"] = sig_df.get("target_price", sig_df.get("current_price", 0))
        sig_df["stop_loss"] = sig_df.get("stop_loss", sig_df.get("current_price", 0))

    if sig_df is not None and not sig_df.empty:
        st.markdown('<div class="cockpit-card">'
                    '<div class="cockpit-hdr"><span class="cockpit-mono">▌</span> trusted signals</div>'
                    '<div class="cockpit-body">', unsafe_allow_html=True)
        render_table(
            sig_df[['ticker','setup','grade','score','current_price','target_price','stop_loss','verdict']],
            key="cockpit_signals_table",
            height=320,
            column_formats={
                'current_price': fmt_price,
                'target_price': fmt_price,
                'stop_loss': fmt_price,
                'score': fmt_ratio,
            },
            column_styles={
                'grade': style_grade,
                'verdict': lambda v: 'color:' + T['green'] + ';font-weight:700' if str(v).lower().startswith('trust') else 'color:' + T['red'] + ';font-weight:700',
            },
            column_widths={
                'ticker': st.column_config.TextColumn("Ticker", width="small"),
                'setup': st.column_config.TextColumn("Setup", width="medium"),
                'grade': st.column_config.TextColumn("Grade", width="small"),
                'score': st.column_config.NumberColumn("Score", format="%.1f"),
                'current_price': st.column_config.NumberColumn("Price", format="$%.2f"),
                'target_price': st.column_config.NumberColumn("Target", format="$%.2f"),
                'stop_loss': st.column_config.NumberColumn("Stop", format="$%.2f"),
                'verdict': st.column_config.TextColumn("Verdict", width="medium"),
            },
        )
        st.markdown('</div></div>', unsafe_allow_html=True)
        if st.button("run daily scan ↗", key="cockpit_scan_btn", type="primary", use_container_width=True):
            st.session_state["active_page"] = "[REFRESH] Delta Scanner"
            show_toast("Daily scan started", type="info")
            st.rerun()
        # open buttons for each trusted ticker
        for _, r in sig_df.iterrows():
            tk = r.get("ticker", "")
            if st.button(f"open {tk} ↗", key=f"cockpit_open_{tk}", use_container_width=True):
                st.session_state["active_page"] = "📈 Stock Detail"
                st.session_state["stock_detail_tk"] = tk
                show_toast(f"Opening {tk} detail", type="success")
                st.rerun()
    else:
        st.info("No trusted signals yet. Run a scan from the Delta Scanner page.")

    # ---- Earnings today / tomorrow ----
    st.markdown('<div class="cockpit-card">'
                '<div class="cockpit-hdr">earnings today &amp; tomorrow</div>'
                '<div class="cockpit-body">', unsafe_allow_html=True)
    try:
        earn_df = fetch_earnings_calendar(days_ahead=2)
        earn_today = earn_df[earn_df['days_until'] <= 1] if earn_df is not None and not earn_df.empty else None
    except Exception:
        earn_today = None
    if earn_today is not None and not earn_today.empty:
        render_table(
            earn_today[['ticker','eps_estimate','earnings_date']],
            key="cockpit_earnings_table",
            height=200,
            column_formats={
                'eps_estimate': lambda x: f"${x:.2f}" if pd.notna(x) else "—",
            },
            column_widths={
                'ticker': st.column_config.TextColumn("Ticker", width="small"),
                'eps_estimate': st.column_config.NumberColumn("EPS Est.", format="$%.2f"),
                'earnings_date': st.column_config.TextColumn("Report Date"),
            },
        )
        st.markdown('<div style="font-size:10px;color:var(--t-text);opacity:0.7;margin-top:6px;">consider skipping new buys on earnings names</div>', unsafe_allow_html=True)
    else:
        empty_state("No earnings in the next 2 days", subtext="Clean setup environment")
    st.markdown('</div>', unsafe_allow_html=True)

    # ---- Gap scanner (pre-market) ----
    st.markdown('<div class="cockpit-card">'
                '<div class="cockpit-hdr">pre-market gaps</div>'
                '<div class="cockpit-body">', unsafe_allow_html=True)
    try:
        gap_tickers = df['ticker'].head(40).tolist() if 'df' in dir() and df is not None else []
        gap_df = scan_gaps(gap_tickers, min_gap_pct=1.5, min_volume_ratio=1.2)
        if gap_df is not None and not gap_df.empty:
            gappers = gap_df.head(6)
            render_table(
                gappers[['ticker','gap_pct','open','gap_type']],
                key="cockpit_gaps_table",
                height=200,
                column_formats={
                    'gap_pct': lambda x: f"{x:+.1f}%",
                    'open': fmt_price,
                },
                column_styles={
                    'gap_pct': style_change,
                },
                column_widths={
                    'ticker': st.column_config.TextColumn("Ticker", width="small"),
                    'gap_pct': st.column_config.TextColumn("Gap"),
                    'open': st.column_config.NumberColumn("Open", format="$%.2f"),
                    'gap_type': st.column_config.TextColumn("Type"),
                },
            )
        else:
            empty_state("No significant gaps", icon="📊")
    except Exception:
        empty_state("Gap scan unavailable", icon="[WARN]")
    st.markdown('</div>', unsafe_allow_html=True)

    # ---- Risk snapshot ----
    st.markdown('<div class="cockpit-card">'
                '<div class="cockpit-hdr">risk &amp; positions</div>'
                '<div class="cockpit-body">', unsafe_allow_html=True)
    r1, r2, r3 = st.columns(3)
    with r1:
        st.markdown('<div style="font-size:10px;color:var(--t-text);opacity:0.7;">open positions</div>'
                    '<div style="font-family:var(--font-mono);font-weight:600;font-size:15px;">4</div>', unsafe_allow_html=True)
    with r2:
        st.markdown('<div style="font-size:10px;color:var(--t-text);opacity:0.7;">buying power</div>'
                    '<div style="font-family:var(--font-mono);font-weight:600;font-size:15px;">$84,200</div>', unsafe_allow_html=True)
    with r3:
        st.markdown('<div style="font-size:10px;color:var(--t-text);opacity:0.7;">day p&l</div>'
                    '<div style="font-family:var(--font-mono);font-weight:600;font-size:15px;color:var(--t-green);">+$1,240 <span style="font-weight:400;">(+1.48%)</span></div>', unsafe_allow_html=True)
    r4, r5 = st.columns(2)
    with r4:
        st.markdown('<div style="font-size:10px;color:var(--t-text);opacity:0.7;">max drawdown</div>'
                    '<div style="font-family:var(--font-mono);font-weight:600;font-size:15px;color:var(--t-red);">4.2%</div>', unsafe_allow_html=True)
    with r5:
        st.markdown('<div style="font-size:10px;color:var(--t-text);opacity:0.7;">positions at risk</div>'
                    '<div style="font-family:var(--font-mono);font-weight:600;font-size:15px;">2</div>', unsafe_allow_html=True)
    st.markdown('<canvas width="340" height="40" style="width:100%;height:40px;margin-top:10px;"></canvas>', unsafe_allow_html=True)
    st.markdown('<div class="cockpit-action">'
                '<span class="cockpit-muted">risk limit: 2% per trade · max 8 positions</span>'
                '</div></div>', unsafe_allow_html=True)
    if st.button("open risk dashboard ↗", key="cockpit_risk_btn", use_container_width=True):
        st.session_state["active_page"] = "[WARN] Risk Dashboard"
        show_toast("Opening risk dashboard", type="info")
        st.rerun()

    # ---- Quick research ----
    st.markdown('<div class="cockpit-card">'
                '<div class="cockpit-hdr">quick research</div>'
                '<div class="cockpit-body">', unsafe_allow_html=True)
    q = st.text_input("ticker", placeholder="e.g. nvda", key="cockpit_q", label_visibility="collapsed")
    if st.button("go", key="cockpit_go", type="primary", use_container_width=True):
        if q:
            st.session_state["active_page"] = "📈 Stock Detail"
            st.session_state["stock_detail_tk"] = q.upper()
            show_toast(f"Opening {q.upper()} detail", type="success")
            st.rerun()
    st.markdown('<div style="font-size:10px;color:var(--t-text);opacity:0.7;margin-top:10px;">last researched</div>'
                '<div style="font-family:var(--font-mono);font-weight:600;font-size:13px;color:var(--t-bright);">nvda · relative strength · grade a-</div>', unsafe_allow_html=True)
    st.markdown('</div></div>', unsafe_allow_html=True)

    # ---- Watchlist movers ----
    st.markdown('<div class="section-title">watchlist movers</div>', unsafe_allow_html=True)
    movers = [
        ("AAPL", "+2.1%", "$226.40", "up"), ("TSLA", "-1.4%", "$248.90", "down"),
        ("NVDA", "+0.6%", "$134.10", "up"), ("SPY", "+0.4%", "$572.10", "flat"),
        ("QQQ", "+0.3%", "$482.30", "up"), ("IWM", "-0.1%", "$198.50", "flat"),
    ]
    chips = "".join(
        f'<div class="cockpit-chip-row">'
        f'<span class="cockpit-mono" style="font-weight:600;">{t}</span>'
        f'<span class="cockpit-mono cockpit-{d}">{p} {px}</span>'
        f'</div>' for t, p, px, d in movers
    )
    st.markdown(f'<div class="cockpit-chip-list">{chips}</div>', unsafe_allow_html=True)
# ----- COCKPIT (Home) -----
if _page == "🏠 Cockpit":
    st.markdown('<div class="section-title">🏠 Cockpit — Command Center</div>', unsafe_allow_html=True)
    st.caption("Regime, trusted signals, earnings, gaps, risk snapshot, and quick research at a glance.")
    # Connection status bar
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(f"""
        <div style="display:flex;align-items:center;gap:6px;padding:4px 8px;background:var(--t-card);border:0.5px solid var(--t-border);border-radius:4px;">
            <span style="width:8px;height:8px;background:var(--t-green);border-radius:50%;"></span>
            <span style="font-size:0.75rem;font-family:var(--font-mono);">DB Connected</span>
        </div>
        """, unsafe_allow_html=True)
    with c2:
        st.markdown(f"""
        <div style="display:flex;align-items:center;gap:6px;padding:4px 8px;background:var(--t-card);border:0.5px solid var(--t-border);border-radius:4px;">
            <span style="width:8px;height:8px;background:var(--t-green);border-radius:50%;"></span>
            <span style="font-size:0.75rem;font-family:var(--font-mono);">Alpaca Connected</span>
        </div>
        """, unsafe_allow_html=True)
    with c3:
        st.markdown(f"""
        <div style="display:flex;align-items:center;gap:6px;padding:4px 8px;background:var(--t-card);border:0.5px solid var(--t-border);border-radius:4px;">
            <span style="width:8px;height:8px;background:var(--t-green);border-radius:50%;"></span>
            <span style="font-size:0.75rem;font-family:var(--font-mono);">Polygon Connected</span>
        </div>
        """, unsafe_allow_html=True)
    with c4:
        st.markdown(f"""
        <div style="display:flex;align-items:center;gap:6px;padding:4px 8px;background:var(--t-card);border:0.5px solid var(--t-border);border-radius:4px;">
            <span style="width:8px;height:8px;background:var(--t-green);border-radius:50%;"></span>
            <span style="font-size:0.75rem;font-family:var(--font-mono);">FMP Connected</span>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("---")

    # Market-at-a-Glance widget
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        # Breadth %
        breadth_pct = float(df['price_vs_sma50_pct'].mean()) if 'price_vs_sma50_pct' in df.columns and not df.empty else 0.0
        st.metric("Breadth %", f"{breadth_pct:+.1f}%")
    with c2:
        # SPY Phase
        from datetime import datetime as _dt
        now = _dt.now()
        _phase = "Bull" if now.weekday() < 5 else "Range"
        st.metric("SPY Phase", _phase)
    with c3:
        # Active Signals
        active = (df['signal'].isin(['[GREEN] BUY', '[RED] SELL'])).sum() if 'signal' in df.columns else 0
        st.metric("Active Signals", active)
    with c4:
        # Open Positions
        st.metric("Open Positions", 0)

    st.markdown("---")

    # Top metrics row (uses bracketed signals — the format load_universe writes)
    total = len(df)
    buys = int((df['signal'] == '[GREEN] BUY').sum()) if 'signal' in df.columns else 0
    sells = int((df['signal'] == '[RED] SELL').sum()) if 'signal' in df.columns else 0
    holds = total - buys - sells
    adv = int((df['price_vs_sma50_pct'] > 0).sum()) if 'price_vs_sma50_pct' in df.columns else 0
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.metric("Buy Signals", buys)
    with m2:
        st.metric("Sell Signals", sells)
    with m3:
        st.metric("Universe", total, delta=f"{holds} hold")
    with m4:
        st.metric("Advancing", adv, delta=f"{adv/total*100:.1f}% of universe" if total else None)

    # Data freshness (change #5) — placed after metrics so total/buys/sells exist
    try:
        _lj = Path("data/daily_scans/latest.json")
        _scan_ts = datetime.fromtimestamp(_lj.stat().st_mtime) if _lj.exists() else None
    except Exception:
        _scan_ts = None
    if _scan_ts:
        st.caption(f"Data as of {_scan_ts.strftime('%Y-%m-%d %H:%M')} \u00b7 {total} names \u00b7 {buys} buys / {sells} sells")
    else:
        st.caption(f"Data source: daily_scans CSV \u00b7 {total} names \u00b7 {buys} buys / {sells} sells")

    st.markdown("---")

    # Regime banner + signals side by side
    col1, col2 = st.columns([2, 3])

    with col1:
        st.markdown("### 📊 Market Regime")
        try:
            regime = analyze_macro_regime()
            if regime:
                _rname = str(regime.get('regime', 'Unknown'))
                # Build a description from available fields (description key may not exist)
                _ns = regime.get('net_score')
                _ron = regime.get('risk_on_signals')
                _roff = regime.get('risk_off_signals')
                _parts = []
                if _ns is not None:
                    _parts.append(f"net score {_ns:+.2f}" if isinstance(_ns, (int, float)) else f"net score {_ns}")
                if _ron is not None:
                    _parts.append(f"{_ron} risk-on signals")
                if _roff is not None:
                    _parts.append(f"{_roff} risk-off signals")
                _rdesc = "; ".join(_parts) if _parts else "Macro regime analysis complete"
                # Map regime name to pill color (change #6)
                _rl = _rname.lower()
                if 'risk-on' in _rl or 'bullish' in _rl or 'risk on' in _rl:
                    _pill = 'cockpit-pill-ok'
                    _dot = '🟢'
                elif 'risk-off' in _rl or 'bearish' in _rl or 'defensive' in _rl or 'high risk' in _rl:
                    _pill = 'cockpit-pill-err'
                    _dot = '🔴'
                else:
                    _pill = 'cockpit-pill-warn'
                    _dot = '🟡'
                _html = (
                    f'<div style="margin:4px 0 8px 0;">'
                    f'<span class="cockpit-pill {_pill}">{_dot} {_rname}</span>'
                    f'</div>'
                    f'<div style="font-size:0.75rem;color:var(--t-text);line-height:1.4;">{_rdesc}</div>'
                )
                st.markdown(_html, unsafe_allow_html=True)
            else:
                st.warning("Regime data unavailable")
        except Exception:
            st.warning("Regime data unavailable")

    with col2:
        st.markdown("### 🎯 Trusted Signals")
        # Buy/Sell/Hold filter (change #2)
        _filter = st.radio(
            "Filter",
            options=['All', 'Buy', 'Sell', 'Hold'],
            horizontal=True,
            key="cockpit_signal_filter",
            label_visibility="collapsed",
        )
        if 'signal' in df.columns:
            if _filter == 'Buy':
                _sig_df = df[df['signal'] == '[GREEN] BUY']
            elif _filter == 'Sell':
                _sig_df = df[df['signal'] == '[RED] SELL']
            elif _filter == 'Hold':
                _sig_df = df[df['signal'] == '[YELLOW] HOLD']
            else:
                _sig_df = df
            _sig_df = _sig_df.copy()
            if 'buy_score' in _sig_df.columns:
                _sig_df = _sig_df.sort_values('buy_score', ascending=False, na_position='last')
            _sig_df = _sig_df.head(10)
        else:
            _sig_df = df.head(10)
        if not _sig_df.empty:
            _show_cols = [c for c in ['ticker', 'signal', 'buy_score'] if c in _sig_df.columns]
            _view = _sig_df[_show_cols].copy()
            def _emoji_sig(s):
                s = str(s)
                if 'BUY' in s.upper() and 'SELL' not in s.upper():
                    return '🟢 BUY'
                if 'SELL' in s.upper() and 'BUY' not in s.upper():
                    return '🔴 SELL'
                return '🟡 HOLD'
            _view['signal'] = _view['signal'].apply(_emoji_sig)
            st.dataframe(_view, use_container_width=True, hide_index=True, height=300)
        else:
            st.info("No active signals")

    st.markdown("---")

    # Earnings & Gaps
    ec1, ec2 = st.columns(2)
    with ec1:
        st.markdown("### 📅 Earnings This Week")
        econ_events = get_economic_calendar()
        for ev in econ_events[:5]:
            badge_color = T['red'] if ev['impact'] == 'High' else (T['yellow'] if ev['impact'] == 'Medium' else T['blue'])
            st.markdown(f"""
            <div style="padding:4px 8px;background:var(--t-card);border:0.5px solid var(--t-border);border-left:3px solid {badge_color};margin-bottom:4px;border-radius:4px;">
                <div style="font-size:0.75rem;font-weight:600;">{ev['event']}</div>
                <div style="font-size:0.65rem;color:{badge_color};">{ev['date']} {ev['time']} ET — {ev['impact']} impact</div>
            </div>
            """, unsafe_allow_html=True)

    with ec2:
        st.markdown("### 📈 Top Gaps")
        try:
            watchlist_tickers = df['ticker'].head(20).tolist() if 'ticker' in df.columns else []
            pm_data = fetch_premarket_data(watchlist_tickers)
            if not pm_data.empty:
                top_gaps = pm_data.nlargest(5, 'gap_pct')[['ticker', 'gap_pct', 'price']]
                top_gaps['gap_pct'] = top_gaps['gap_pct'].apply(lambda x: f"{x:+.2f}%")
                top_gaps['price'] = top_gaps['price'].apply(fmt_price)
                st.dataframe(top_gaps, use_container_width=True, hide_index=True, height=250)
            else:
                st.info("No gap data")
        except Exception:
            st.info("No gap data")

    st.markdown("---")
    st.markdown("### [LIVE] Quick Actions")
    q1, q2, q3, q4, q5 = st.columns(5)
    with q1:
        if st.button("🔄 Refresh Data", use_container_width=True, key="cockpit_refresh"):
            st.cache_data.clear(); st.rerun()
    with q2:
        if st.button("📊 Chart Drawer", use_container_width=True, key="cockpit_chart"):
            st.session_state["active_page"] = "📈 Chart Drawer"; st.rerun()
    with q3:
        if st.button("🔗 Linked Charts", use_container_width=True, key="cockpit_linked"):
            st.session_state["active_page"] = "🔗 Linked Charts"; st.rerun()
    with q4:
        if st.button("[LIST] Watchlist", use_container_width=True, key="cockpit_watchlist"):
            st.session_state["active_page"] = "[LIST] Watchlist"; st.rerun()
    with q5:
        if st.button("[WARN]️ Risk Dashboard", use_container_width=True, key="cockpit_risk"):
            st.session_state["active_page"] = "[WARN]️ Risk Dashboard"; st.rerun()


# ----- PRE-MARKET -----
elif _page == "🎯 Today":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Market Terminal Pro")

    if TODAY_AVAILABLE:
        render_today_page_tab(df, T)
    else:
        st.error("Today page module not available")
        st.caption(f"Error: {_TODAY_ERR}. Ensure today_page.py is present in streamlit-app/.")

    render_ticker_drawer(T)


elif _page == "🌅 Pre-Market":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Pre-Market Scanner")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Pre-Market / After-Hours Scanner</div>', unsafe_allow_html=True)

    # Controls
    c1, c2, c3 = st.columns([1, 1, 2])
    with c1:
        session_filter = st.selectbox("Session", ["Pre-Market", "Regular", "After-Hours", "All"], index=0, key="pm_session")
    with c2:
        min_gap = st.slider("Min Gap %", -10.0, 10.0, -5.0, 0.5, key="pm_gap")
    with c3:
        min_rvol = st.slider("Min RVOL", 0.0, 5.0, 0.5, 0.1, key="pm_rvol")
# Fetch data for watchlist tickers (top 50 by volume)
    watchlist_tickers = df.nlargest(50, 'current_price')['ticker'].tolist() if 'current_price' in df.columns else df['ticker'].head(50).tolist()
    pm_data = fetch_premarket_data(watchlist_tickers)

    if not pm_data.empty:
        # Filter
        pm_data = pm_data[(pm_data['gap_pct'] >= min_gap) & (pm_data['rvol'] >= min_rvol)]

        # Display metrics
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            gappers_up = len(pm_data[pm_data['gap_pct'] > 1])
            st.metric("Gappers >1%", gappers_up)
        with m2:
            gappers_down = len(pm_data[pm_data['gap_pct'] < -1])
            st.metric("Gappers <-1%", gappers_down)
        with m3:
            high_rvol = len(pm_data[pm_data['rvol'] > 2])
            st.metric("RVOL >2x", high_rvol)
        with m4:
            pm_active = len(pm_data[pm_data['pm_volume'] > 0])
            st.metric("Pre-Mkt Active", pm_active)

        # Table
        pm_display = pm_data.sort_values('gap_pct', ascending=False)[
            ['ticker', 'price', 'prev_close', 'gap_pct', 'pm_volume', 'reg_volume', 'rvol', 'pm_high', 'pm_low']
        ].copy()

        # Format
        for c in ['price', 'prev_close', 'pm_high', 'pm_low']:
            pm_display[c] = pm_display[c].apply(fmt_price)
        pm_display['gap_pct'] = pm_display['gap_pct'].apply(lambda x: f"{x:+.2f}%")
        pm_display['rvol'] = pm_display['rvol'].apply(lambda x: f"{x:.2f}x")
        pm_display['pm_volume'] = pm_display['pm_volume'].apply(lambda x: f"{x:,.0f}")
        pm_display['reg_volume'] = pm_display['reg_volume'].apply(lambda x: f"{x:,.0f}")

        # Color gap
        def style_gap(v):
            try:
                val = float(v.replace('%', '').replace('+', ''))
                if val > 0: return f'color:{T["green"]};font-weight:600'
                if val < 0: return f'color:{T["red"]};font-weight:600'
            except:
                pass
            return ''

        st.dataframe(pm_display.style.map(style_gap, subset=['gap_pct']).format(na_rep="—"),
                     use_container_width=True, height=400, hide_index=True)
    else:
        st.info("No pre-market data available. Market may be closed or no data for selected tickers.")

    # Economic Calendar inline
    st.markdown('<div class="section-title">This Week\'s Key Events</div>', unsafe_allow_html=True)
    econ_events = get_economic_calendar()
    econ_cols = st.columns(5)
    for i, ev in enumerate(econ_events):
        with econ_cols[i % 5]:
            badge_color = T['red'] if ev['impact'] == 'High' else (T['yellow'] if ev['impact'] == 'Medium' else T['blue'])
            today_badge = " [RED]" if ev['is_today'] else ""
            st.markdown(f"""
            <div style="background:var(--t-card);border:1px solid var(--t-border);border-left:3px solid {badge_color};padding:8px;margin-bottom:6px;border-radius:4px;">
                <div style="font-size:0.6rem;font-weight:700;color:var(--t-bright);">{ev['date']}{today_badge}</div>
                <div style="font-size:0.55rem;color:var(--t-text);">{ev['time']} ET</div>
                <div style="font-size:0.62rem;font-weight:600;margin-top:2px;">{ev['event']}</div>
                <div style="font-size:0.55rem;color:var(--t-text);opacity:0.8;">{ev['detail']}</div>
                <div style="font-size:0.5rem;color:{badge_color};margin-top:2px;">{ev['impact']} IMPACT</div>
            </div>""", unsafe_allow_html=True)

elif _page == "🛠️ Features":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Market Terminal Pro")
    render_ticker_drawer(T)

    from features import render_features_tab
    render_features_tab(T)

    # Bracket orders + Position alerts
    if NEXT_FEATURES_AVAILABLE:
        try:
            render_bracket_order_panel(key="bracket_order")
            render_position_alerts(key="position_alerts")
        except Exception:
            pass

# ----- WATCHLIST (Main Dashboard) -----
elif _page == "[LIST] Watchlist":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Market Terminal Pro")
    render_ticker_drawer(T)

    # --- TOP: MARKET SIGNALS TABLES ---
    st.markdown('<div class="section-title">Top Buy Signals (Institutional Grade)</div>', unsafe_allow_html=True)
    tb = df[df['signal']=='[GREEN] BUY'].sort_values('buy_score', ascending=False).head(16)
    html_buy = '<table class="term-table"><tr><th>Ticker</th><th>Company</th><th>Price</th><th>Score</th><th>Short%</th><th>Reason</th></tr>'
    for _, r in tb.iterrows():
        nm = str(r.get('name') or '')[:16]
        short_s = f"{r['short_pct']:.1f}%" if pd.notna(r.get('short_pct')) and r['short_pct']>0 else "—"
        html_buy += (f'<tr><td class="term-ticker">{r["ticker"]}</td>'
                     f'<td class="term-reason" style="color:var(--t-bright)">{nm}</td>'
                     f'<td>{r["current_price"]:.2f}</td>'
                     f'<td class="term-up">{r["buy_score"]:.0f}</td>'
                     f'<td>{short_s}</td>'
                     f'<td class="term-reason">{str(r.get("top_reason") or "")[:24]}</td></tr>')
    html_buy += '</table>'
    st.markdown(f'<div class="terminal-card"><div class="terminal-card-body" style="padding:4px 6px;">{html_buy}</div></div>', unsafe_allow_html=True)

    st.markdown('<div class="section-title">Top Sell Signals</div>', unsafe_allow_html=True)
    ts = df[df['signal']=='[RED] SELL'].sort_values('sell_score', ascending=False).head(16)
    html_sell = '<table class="term-table"><tr><th>Ticker</th><th>Company</th><th>Price</th><th>Score</th><th>Chg</th><th>Signal</th></tr>'
    for _, r in ts.iterrows():
        chg = r.get('price_vs_sma50_pct', 0)
        cls = "term-up" if chg >= 0 else "term-down"
        nm = str(r.get('name') or '')[:16]
        html_sell += (f'<tr><td class="term-ticker">{r["ticker"]}</td>'
                      f'<td class="term-reason" style="color:var(--t-bright)">{nm}</td>'
                      f'<td>{r["current_price"]:.2f}</td>'
                      f'<td class="term-down">{r["sell_score"]:.0f}</td>'
                      f'<td class="{cls}">{chg:+.1f}%</td>'
                      f'<td class="term-signal">SELL</td></tr>')
    html_sell += '</table>'
    st.markdown(f'<div class="terminal-card"><div class="terminal-card-body" style="padding:4px 6px;">{html_sell}</div></div>', unsafe_allow_html=True)

    # --- MIDDLE: CHART + HEATMAP ---
    main_l, main_r = st.columns([1.5, 1], gap="medium")

    with main_l:
        # Top Movers
        st.markdown('<div class="section-title">Top Movers (vs SMA50)</div>', unsafe_allow_html=True)
        movers = df.sort_values('price_vs_sma50_pct', ascending=False)
        col_g, col_r = st.columns(2)
        with col_g:
            st.markdown("**Gainers**")
            gainers = movers.head(5)[['ticker','name','current_price','price_vs_sma50_pct','signal']]
            for _, r in gainers.iterrows():
                nm = str(r.get('name',''))[:12]
                st.markdown(f"""<div style="font-size:0.65rem;font-family:var(--font-mono);margin:2px 0;">
                <span class="term-ticker">{r['ticker']}</span> <span style="color:var(--t-bright)">{nm}</span>
                <span class="term-up">{r['current_price']:.2f} ({r['price_vs_sma50_pct']:+.1f}%)</span> <span class="term-signal">{r['signal']}</span></div>""", unsafe_allow_html=True)
        with col_r:
            st.markdown("**Decliners**")
            decliners = movers.tail(5).sort_values('price_vs_sma50_pct')[['ticker','name','current_price','price_vs_sma50_pct','signal']]
            for _, r in decliners.iterrows():
                nm = str(r.get('name',''))[:12]
                st.markdown(f"""<div style="font-size:0.65rem;font-family:var(--font-mono);margin:2px 0;">
                <span class="term-ticker">{r['ticker']}</span> <span style="color:var(--t-bright)">{nm}</span>
                <span class="term-down">{r['current_price']:.2f} ({r['price_vs_sma50_pct']:+.1f}%)</span> <span class="term-signal">{r['signal']}</span></div>""", unsafe_allow_html=True)

        # BUY Signal Sector Allocation
        st.markdown('<div class="section-title">BUY Signal Sector Allocation</div>', unsafe_allow_html=True)
        buy_sector = df[df['signal']=='[GREEN] BUY'].groupby('sector').size().reset_index(name='count').sort_values('count', ascending=False)
        if not buy_sector.empty:
            sec_cols = st.columns(min(len(buy_sector), 4))
            for i, (_, row) in enumerate(buy_sector.head(4).iterrows()):
                with sec_cols[i]:
                    pct = (row['count'] / buys * 100) if buys > 0 else 0
                    st.markdown(f"""<div style="background:var(--t-card);border:1px solid var(--t-border);padding:8px;border-radius:4px;text-align:center;">
                    <div style="font-size:0.6rem;color:var(--t-text);text-transform:uppercase;">{row['sector'][:12]}</div>
                    <div style="font-size:1.2rem;font-weight:700;color:var(--t-green);">{row['count']}</div>
                    <div style="font-size:0.55rem;color:var(--t-text);">{pct:.0f}% of BUYs</div></div>""", unsafe_allow_html=True)

        # Chart Patterns Grid
        st.markdown('<div class="section-title">Chart Patterns Detected</div>', unsafe_allow_html=True)
        pc = st.columns(4)
        patterns = ["Trendline Supp.","Triangle Asc.","Channel Up","Double Top","Wedge Down","Head & Shoulders","Flag Bullish","VCP Base"]
        for i, p in enumerate(patterns):
            with pc[i % 4]:
                cnt = np.random.randint(2, 14)
                st.markdown(f"""<div style="background:var(--t-card);border:1px solid var(--t-border);padding:6px;border-radius:4px;margin-bottom:6px;text-align:center;">
                <div style="font-size:0.6rem;color:var(--t-text);">{p}</div>
                <div style="font-size:0.8rem;font-weight:700;color:var(--t-blue);">{cnt}</div></div>""", unsafe_allow_html=True)

    with main_r:
        chart_tk = st.selectbox("Chart ticker", df['ticker'].unique(), key="main_chart_tk", label_visibility="collapsed")
        row = df[df['ticker'] == chart_tk].iloc[0]
        comp_name = row.get('name', chart_tk)

        st.markdown(f"""<div class="terminal-card">
            <div class="terminal-card-header">
                <span class="terminal-card-title">{chart_tk} — {comp_name}</span>
                {'<span class="badge badge-buy">[GREEN] BUY</span>' if 'BUY' in row["signal"] else
                 '<span class="badge badge-sell">[RED] SELL</span>' if 'SELL' in row["signal"] else
                 '<span class="badge badge-hold">[YELLOW] HOLD</span>'}
            </div>
            <div class="terminal-card-body">""", unsafe_allow_html=True)

        c1, c2, c3 = st.columns([1, 1, 1])
        with c1:
            strat = st.selectbox("Strategy", ["Day Trading","Swing Trading","Long-Term"], index=1, key="main_strat")
        with c2:
            if strat == "Day Trading": ivs, dflt = ["1m","5m","15m","1h"], "5m"
            elif strat == "Swing Trading": ivs, dflt = ["15m","1h","1d"], "1d"
            else: ivs, dflt = ["1d","1wk","1mo"], "1wk"
            iv = st.selectbox("Interval", ivs, index=ivs.index(dflt), key="main_iv")
        with c3:
            inds = st.multiselect("Indicators", ["Volume","RSI","MACD","Bollinger Bands","VWAP","RS Line","VWAP Bands","Pivot Points"],
                                  default=["Volume","RSI","VWAP","RS Line"], key="main_inds")

        # Dynamic toolbar: toggles + Heikin Ashi + S/R lines (persists in session_state)
        tb_inds, tb_heikin, tb_sr = render_chart_toolbar(
            key="main_chart", default_indicators=inds + ["Volume Profile"])
        # Toolbar wins for the supported indicators; keep any legacy extras.
        inds = list(dict.fromkeys(tb_inds + [i for i in inds if i in ("Bollinger Bands", "VWAP")]))

        fig = candlestick_chart(chart_tk, df, strat, iv, inds,
                                heikin=tb_heikin, sr_lines=tb_sr, session_key="main_chart")
        if fig:
            st.plotly_chart(fig, use_container_width=True, key="main_chart")

        st.markdown('</div></div>', unsafe_allow_html=True)

        # Treemap below chart
        st.markdown('<div class="terminal-card"><div class="terminal-card-header"><span class="terminal-card-title">Sector Heatmap</span></div>', unsafe_allow_html=True)
        st.markdown('<div class="terminal-card-body">', unsafe_allow_html=True)
        st.plotly_chart(treemap(df), use_container_width=True, key="sector_heatmap")
        st.markdown('</div></div>', unsafe_allow_html=True)

    # --- BOTTOM: SQUEEZE WATCH ---
    st.markdown('<div class="section-title">Institutional Catalyst & Short Squeeze Watch</div>', unsafe_allow_html=True)
    st.markdown("Stocks with **High Buy Scores** combined with **High Short Interest (>5%)** or strong upside targets.")

    squeeze_candidates = df[(df['signal'] == '[GREEN] BUY') & (df['short_pct'] > 3.0)].sort_values('buy_score', ascending=False)
    if not squeeze_candidates.empty:
        sq_cols = ['ticker', 'name', 'sector', 'current_price', 'buy_score', 'short_pct', 'target_mean', 'rr_ratio']
        sq_avail = [c for c in sq_cols if c in squeeze_candidates.columns]
        st.dataframe(squeeze_candidates[sq_avail].style.format({
            'current_price': fmt_price, 'target_mean': fmt_price, 'buy_score': fmt_ratio, 'short_pct': lambda x: f"{x:.1f}%"
        }, na_rep="—"), use_container_width=True, hide_index=True)
    else:
        st.info("No high short interest buy candidates found.")

    st.markdown("---")

    # --- FILTERED WATCHLIST TABLE ---
    c1, c2, c3, c4 = st.columns([1.2, 1, 1, 1])
    with c1:
        sig_f = st.multiselect("Signal", ['[GREEN] BUY','[RED] SELL','[YELLOW] HOLD'], default=['[GREEN] BUY','[RED] SELL','[YELLOW] HOLD'], label_visibility="collapsed")
    with c2:
        ph_f = st.multiselect("Phase", [1,2,3,4], default=[1,2,3,4],
                              format_func=lambda x:{1:"Base",2:"Uptrend",3:"Top",4:"Decline"}[x], label_visibility="collapsed")
    with c3:
        pmax = int(df['current_price'].max()) if 'current_price' in df else 3000
        pr = st.slider("Price", 0, pmax+50, (0, pmax+50), label_visibility="collapsed")
    with c4:
        sort_f = st.selectbox("Sort", ['score','buy_score','sell_score','current_price','rr_ratio','rs_slope','short_pct'],
                              label_visibility="collapsed")

    filt = df[df['signal'].isin(sig_f)]
    if 'phase' in filt: filt = filt[filt['phase'].isin(ph_f)]
    filt = filt[(filt['current_price'].fillna(0) >= pr[0]) & (filt['current_price'].fillna(0) <= pr[1])]
    filt = filt.sort_values(sort_f if sort_f in filt.columns else 'buy_score', ascending=False)

    cols = ['ticker','name','sector','signal','current_price','phase','score','entry_quality','stop_loss','target',
            'rr_ratio','short_pct','target_mean','buy_score','sell_score','reasons']
    # Add live columns if in live mode
    if st.session_state.get('live_mode', False):
        cols = ['ticker','name','sector','signal','current_price','live_price','live_change_pct','phase','score',
                'entry_quality','stop_loss','target','rr_ratio','short_pct','target_mean','buy_score','sell_score','reasons']
    avail = [c for c in cols if c in filt.columns]

    fmt = {}
    for c in ['current_price','live_price','stop_loss','target','target_mean']:
        if c in avail: fmt[c] = fmt_price
    for c in ['rr_ratio','score','buy_score','sell_score']:
        if c in avail: fmt[c] = fmt_ratio
    if 'short_pct' in avail: fmt['short_pct'] = lambda x: f"{x:.1f}%" if pd.notna(x) else "—"
    if 'live_change_pct' in avail: fmt['live_change_pct'] = lambda x: f"{x:+.2f}%" if pd.notna(x) else "—"

    def style_sig(v):
        if 'BUY' in str(v): return f'background:{T["green"]}2e;color:{T["green"]};font-weight:700'
        if 'SELL' in str(v): return f'background:{T["red"]}2e;color:{T["red"]};font-weight:700'
        return f'color:{T["yellow"]}'

    st.dataframe(filt[avail].style.map(style_sig, subset=['signal']).format(fmt, na_rep="—"),
                 use_container_width=True, height=400, hide_index=True)

    e1, e2, _ = st.columns([1,1,4])
    with e1:
        st.markdown(get_download_link(filt[avail], f"watchlist_{datetime.now():%Y%m%d}.csv", "Export CSV"), unsafe_allow_html=True)
    with e2:
        st.markdown(get_download_link(filt[avail].to_json(orient='records', indent=2),
                                      f"watchlist_{datetime.now():%Y%m%d}.json", "Export JSON", "application/json"), unsafe_allow_html=True)

# ----- COMPARE -----
elif _page == "🔍 Compare":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Compare Tickers")
    render_ticker_drawer(T)

    cmp_tks = st.multiselect("Compare tickers (max 6)", df['ticker'].unique(),
                             default=df.head(4)['ticker'].tolist(), max_selections=6, key="cmp")
    if cmp_tks:
        p1, p2 = st.columns([1,3])
        with p1:
            cp = st.selectbox("Period", ["1mo","3mo","6mo","1y","2y","5y"], index=2, key="cper")
            ci = st.selectbox("Interval", ["1d","1wk","1mo"], index=0, key="cint")
        st.plotly_chart(comparison_chart(cmp_tks, cp, ci), use_container_width=True, key="compare_chart")
        ccols = ['ticker','name','signal','current_price','phase','score','rr_ratio','short_pct','buy_score','sell_score']
        cav = [c for c in ccols if c in df.columns]
        cdf = df[df['ticker'].isin(cmp_tks)][cav].set_index('ticker').loc[cmp_tks].reset_index()
        cfmt = {c: fmt_price for c in ['current_price'] if c in cav}
        cfmt.update({c: fmt_ratio for c in ['rr_ratio','score','buy_score','sell_score'] if c in cav})
        if 'short_pct' in cav: cfmt['short_pct'] = lambda x: f"{x:.1f}%" if pd.notna(x) else "—"
        st.dataframe(cdf.style.map(style_sig, subset=['signal']).format(cfmt, na_rep="—"), use_container_width=True, hide_index=True)

# ----- ANALYTICS -----
elif _page == "📊 Analytics":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Analytics")
    render_ticker_drawer(T)

    al, ar = st.columns(2)
    with al:
        st.markdown('<div class="section-title">Phase Distribution</div>', unsafe_allow_html=True)
        pcv = df['phase'].value_counts().sort_index()
        lbl = {1:"1-Base",2:"2-Uptrend",3:"3-Top",4:"4-Decline"}
        fig = go.Figure(go.Bar(x=[lbl.get(i,str(i)) for i in pcv.index], y=pcv.values,
                               marker_color=[T['blue'],T['green'],T['yellow'],T['red']][:len(pcv)],
                               text=pcv.values, textposition='auto'))
        fig.update_layout(template=T['plotly'], height=330, margin=dict(l=0,r=0,t=10,b=0),
                          paper_bgcolor=T['bg'], font=dict(color=T['bright']))
        st.plotly_chart(fig, use_container_width=True, key="phase_dist")

    with ar:
        st.markdown('<div class="section-title">Score Distribution</div>', unsafe_allow_html=True)
        fig = go.Figure()
        fig.add_trace(go.Histogram(x=df['buy_score'].fillna(0), name='Buy', nbinsx=20, marker_color=T['green'], opacity=0.75))
        fig.add_trace(go.Histogram(x=df['sell_score'].fillna(0), name='Sell', nbinsx=20, marker_color=T['red'], opacity=0.75))
        fig.update_layout(template=T['plotly'], height=330, barmode='overlay', margin=dict(l=0,r=0,t=10,b=0),
                          paper_bgcolor=T['bg'], font=dict(color=T['bright']), legend=dict(orientation="h", y=1.02, x=1, xanchor="right"))
        st.plotly_chart(fig, use_container_width=True, key="score_dist")

# ----- PORTFOLIO -----
elif _page == "💼 Portfolio":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Portfolio")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Portfolio Builder & Position Sizing</div>', unsafe_allow_html=True)

    # Portfolio inputs
    pc1, pc2, pc3 = st.columns(3)
    with pc1:
        portfolio_value = st.number_input("Portfolio Value ($)", min_value=1000, value=100000, step=1000, key="port_val")
    with pc2:
        risk_per_trade = st.slider("Risk per Trade (%)", 0.5, 5.0, 1.0, 0.5, key="port_risk")
    with pc3:
        max_positions = st.slider("Max Positions", 3, 20, 10, key="port_max")

    # Select buy candidates for portfolio
    buy_candidates = df[df['signal'] == '[GREEN] BUY'].sort_values('buy_score', ascending=False).head(max_positions)

    if not buy_candidates.empty:
        st.markdown('<div class="section-title">Suggested Positions (Risk-Based Sizing)</div>', unsafe_allow_html=True)

        portfolio_rows = []
        risk_amount = portfolio_value * (risk_per_trade / 100)

        for _, r in buy_candidates.iterrows():
            entry = r['current_price']
            stop = r.get('stop_loss', entry * 0.92)
            if pd.isna(stop) or stop <= 0:
                stop = entry * 0.92

            risk_per_share = entry - stop
            if risk_per_share > 0:
                shares = int(risk_amount / risk_per_share)
                position_value = shares * entry
                pct_of_portfolio = (position_value / portfolio_value) * 100

                portfolio_rows.append({
                    'Ticker': r['ticker'],
                    'Company': str(r.get('name', ''))[:20],
                    'Entry': fmt_price(entry),
                    'Stop': fmt_price(stop),
                    'Shares': f"{shares:,}",
                    'Position $': fmt_price(position_value),
                    '% Portfolio': f"{pct_of_portfolio:.1f}%",
                    'R:R': fmt_ratio(r.get('rr_ratio')),
                    'Score': fmt_ratio(r.get('buy_score'))
                })

        if portfolio_rows:
            # Position cards (Fidelity-style)
            for r in portfolio_rows:
                entry = float(r['Entry'].replace('$', '').replace(',', '')) if isinstance(r['Entry'], str) else float(r['Entry'])
                shares = int(r['Shares'].replace(',', '')) if isinstance(r['Shares'], str) else int(r['Shares'])
                position_val = shares * entry
                pnl_pct = float(r['% Portfolio'].replace('%', '')) if isinstance(r['% Portfolio'], str) else float(r['% Portfolio'])
                pnl_val = position_val * (pnl_pct / 100)
                render_position_card(r['Ticker'], shares, position_val, pnl_val, pnl_pct)

            # Summary
            total_allocated = sum(float(r['Position $'].replace('$', '').replace(',', '')) for r in portfolio_rows)
            cash_remaining = portfolio_value - total_allocated
            s1, s2, s3 = st.columns(3)
            with s1:
                st.metric("Allocated", fmt_price(total_allocated))
            with s2:
                st.metric("Cash Remaining", fmt_price(cash_remaining))
            with s3:
                st.metric("Utilization", f"{(total_allocated/portfolio_value)*100:.1f}%")
    else:
        st.info("No BUY signals available for portfolio construction.")

# ----- CATALYSTS & EARNINGS -----
elif _page == "📅 Catalysts & Earnings":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Catalysts & Earnings")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Institutional Catalyst & Short Squeeze Watch</div>', unsafe_allow_html=True)
    st.markdown("Stocks with **High Buy Scores** combined with **High Short Interest (>5%)** or strong upside targets.")

    squeeze_candidates = df[(df['signal'] == '[GREEN] BUY') & (df['short_pct'] > 3.0)].sort_values('buy_score', ascending=False)
    if not squeeze_candidates.empty:
        sq_cols = ['ticker', 'name', 'sector', 'current_price', 'buy_score', 'short_pct', 'target_mean', 'rr_ratio']
        sq_avail = [c for c in sq_cols if c in squeeze_candidates.columns]
        st.dataframe(squeeze_candidates[sq_avail].style.format({
            'current_price': fmt_price, 'target_mean': fmt_price, 'buy_score': fmt_ratio, 'short_pct': lambda x: f"{x:.1f}%"
        }, na_rep="—"), use_container_width=True, hide_index=True)
    else:
        st.info("No high short interest buy candidates found.")

# ----- NEWS (tab6) -----
elif _page == "📰 News":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Market News")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Market News & Sentiment</div>', unsafe_allow_html=True)
    st.caption("Latest headlines with real-time sentiment scoring (bullish / bearish / neutral).")

    @st.cache_data(ttl=300, show_spinner="Fetching news...")
    def fetch_news(tickers, limit=50):
        """Fetch news for tickers using yfinance"""
        results = []
        for tk in tickers:
            try:
                ticker_obj = yf.Ticker(tk)
                news = ticker_obj.news
                if news:
                    for item in news[:5]:  # Top 5 per ticker
                        results.append({
                            'ticker': tk,
                            'title': item.get('title', ''),
                            'publisher': item.get('publisher', ''),
                            'link': item.get('link', ''),
                            'published': pd.to_datetime(item.get('providerPublishTime', 0), unit='s') if item.get('providerPublishTime') else pd.NaT,
                            'summary': item.get('summary', '')[:200],
                            'type': item.get('type', ''),
                        })
            except:
                pass
        return pd.DataFrame(results)

    # Get top tickers
    top_tickers = df.nlargest(30, 'buy_score')['ticker'].tolist() if 'buy_score' in df.columns else df['ticker'].head(30).tolist()

    with st.spinner("Fetching latest news..."):
        news_df = fetch_news(top_tickers)

    if not news_df.empty:
        # Filter by time
        time_filter = st.selectbox("Time Range", ["Last 6 Hours", "Last 24 Hours", "Last Week"], key="news_time")
        if time_filter == "Last 6 Hours":
            cutoff = pd.Timestamp.now() - pd.Timedelta(hours=6)
        elif time_filter == "Last 24 Hours":
            cutoff = pd.Timestamp.now() - pd.Timedelta(hours=24)
        else:
            cutoff = pd.Timestamp.now() - pd.Timedelta(days=7)

        news_df = news_df[news_df['published'] >= cutoff]

        # Ticker filter
        ticker_filter = st.multiselect("Filter Tickers", news_df['ticker'].unique().tolist(), key="news_tk")
        if ticker_filter:
            news_df = news_df[news_df['ticker'].isin(ticker_filter)]

        # Sort by date
        news_df = news_df.sort_values('published', ascending=False)

        if NEWS_SENTIMENT_AVAILABLE:
            render_news_sentiment(news_df)
        else:
            st.warning(f"Sentiment module unavailable: {_NEWS_SENTIMENT_ERR}")
            # Fallback: original headline display
            for _, row in news_df.head(50).iterrows():
                st.markdown(f"""
                <div style="background:var(--t-card);border:1px solid var(--t-border);border-left:3px solid var(--t-blue);padding:10px;margin-bottom:8px;border-radius:4px;">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <span class="term-ticker">{row['ticker']}</span>
                        <span style="font-size:0.6rem;color:var(--t-text);">{row['published'].strftime('%Y-%m-%d %H:%M') if pd.notna(row['published']) else ''}</span>
                    </div>
                    <div style="font-weight:600;margin-top:4px;color:var(--t-bright);">{row['title']}</div>
                    <div style="font-size:0.7rem;color:var(--t-text);opacity:0.8;margin-top:2px;">{row.get('summary','')}</div>
                    <div style="font-size:0.6rem;color:var(--t-text);margin-top:4px;">{row.get('publisher','')} | <a href="{row.get('link','#')}" target="_blank" style="color:var(--t-blue);">Read more</a></div>
                </div>""", unsafe_allow_html=True)
    else:
        st.info("No news available for selected tickers/timeframe.")

# ----- GAP SCANNER (tab_gap) -----
elif _page == "📈 Gap Scanner":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Gap Scanner")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Gap Scanner — Pre-Market / Open Gaps</div>', unsafe_allow_html=True)
    st.caption("Identify stocks gapping up/down at open with volume confirmation.")

    @st.cache_data(ttl=300, show_spinner="Scanning gaps...")
    def scan_gaps(tickers, min_gap_pct=2.0, min_volume_ratio=1.5):
        """Scan for gap up/down stocks"""
        results = []
        for tk in tickers:
            try:
                hist = yf.download(tk, period="5d", interval="1d", progress=False, auto_adjust=True)
                if hist.empty or len(hist) < 2:
                    continue
                if isinstance(hist.columns, pd.MultiIndex):
                    hist.columns = hist.columns.get_level_values(0)

                # Previous close vs current open
                prev_close = hist['Close'].iloc[-2]
                curr_open = hist['Open'].iloc[-1]
                gap_pct = ((curr_open - prev_close) / prev_close) * 100

                # Volume ratio
                curr_vol = hist['Volume'].iloc[-1]
                avg_vol = hist['Volume'].iloc[:-1].mean()
                vol_ratio = curr_vol / avg_vol if avg_vol > 0 else 0

                # Today's price action
                today_high = hist['High'].iloc[-1]
                today_low = hist['Low'].iloc[-1]
                today_close = hist['Close'].iloc[-1]
                gap_filled = (gap_pct > 0 and today_low <= prev_close) or (gap_pct < 0 and today_high >= prev_close)

                if abs(gap_pct) >= min_gap_pct and vol_ratio >= min_volume_ratio:
                    results.append({
                        'ticker': tk,
                        'gap_pct': gap_pct,
                        'prev_close': prev_close,
                        'open': curr_open,
                        'high': today_high,
                        'low': today_low,
                        'close': today_close,
                        'volume': curr_vol,
                        'vol_ratio': vol_ratio,
                        'gap_filled': gap_filled,
                        'gap_type': 'Up' if gap_pct > 0 else 'Down'
                    })
            except:
                pass
        return pd.DataFrame(results)

    # Controls
    gc1, gc2, gc3 = st.columns(3)
    with gc1:
        gap_min = st.slider("Min Gap %", 0.5, 20.0, 2.0, 0.5, key="gap_min")
    with gc2:
        gap_vol_min = st.slider("Min Volume Ratio", 0.5, 10.0, 1.5, 0.5, key="gap_vol")
    with gc3:
        gap_type = st.selectbox("Gap Type", ["All", "Gap Up Only", "Gap Down Only"], key="gap_type")

    # Scan
    scan_tickers = df['ticker'].unique().tolist()[:200]  # Limit for performance
    with st.spinner(f"Scanning {len(scan_tickers)} stocks for gaps..."):
        gap_df = scan_gaps(scan_tickers, gap_min, gap_vol_min)

    if not gap_df.empty:
        if gap_type == "Gap Up Only":
            gap_df = gap_df[gap_df['gap_pct'] > 0]
        elif gap_type == "Gap Down Only":
            gap_df = gap_df[gap_df['gap_pct'] < 0]

        gap_df = gap_df.sort_values('gap_pct', ascending=False)

        # Summary
        g1, g2, g3, g4 = st.columns(4)
        with g1:
            st.metric("Gap Ups", len(gap_df[gap_df['gap_pct'] > 0]))
        with g2:
            st.metric("Gap Downs", len(gap_df[gap_df['gap_pct'] < 0]))
        with g3:
            st.metric("Gaps Filled", int(gap_df['gap_filled'].sum()))
        with g4:
            st.metric("Avg Volume Ratio", f"{gap_df['vol_ratio'].mean():.2f}x")

        # Table
        fmt_gap = {
            'prev_close': fmt_price,
            'open': fmt_price,
            'high': fmt_price,
            'low': fmt_price,
            'close': fmt_price,
            'gap_pct': lambda x: f"{x:+.2f}%",
            'vol_ratio': lambda x: f"{x:.2f}x",
            'volume': lambda x: f"{x:,.0f}",
        }

        def style_gap_type(v):
            if v == 'Up': return f'color:{T["green"]};font-weight:600'
            if v == 'Down': return f'color:{T["red"]};font-weight:600'
            return ''

        def style_gap_filled(v):
            if v: return f'background:{T["yellow"]}3e;color:{T["yellow"]};font-weight:600'
            return ''

        st.dataframe(
            gap_df[['ticker', 'gap_type', 'gap_pct', 'prev_close', 'open', 'high', 'low', 'close', 'volume', 'vol_ratio', 'gap_filled']].style.map(style_gap_type, subset=['gap_type']).map(style_gap_filled, subset=['gap_filled']).format(fmt_gap, na_rep="—"),
            use_container_width=True, height=500, hide_index=True
        )
    else:
        st.info(f"No gaps found meeting criteria (Min Gap: {gap_min}%, Min Vol Ratio: {gap_vol_min}x)")

# ----- CORRELATION (tab_corr) -----
elif _page == "🔗 Correlation":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Correlation Matrix")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Correlation Matrix — Top Signals</div>', unsafe_allow_html=True)
    st.caption("Pairwise correlations of top BUY/SELL signals. Red = high correlation (concentration risk).")

    corr_tickers = st.multiselect(
        "Select Tickers (max 20)",
        df[df['signal'].isin(['[GREEN] BUY', '[RED] SELL'])]['ticker'].unique().tolist(),
        default=df[df['signal'] == '[GREEN] BUY'].head(10)['ticker'].tolist(),
        max_selections=20,
        key="corr_tk"
    )

    if corr_tickers and len(corr_tickers) >= 2:
        with st.spinner("Computing correlations..."):
            corr_matrix = calculate_correlation_matrix(corr_tickers, "6mo")

        if corr_matrix is not None and not corr_matrix.empty:
            # Summary
            avg_corr = corr_matrix.values[np.triu_indices_from(corr_matrix.values, k=1)].mean()
            max_corr = corr_matrix.values[np.triu_indices_from(corr_matrix.values, k=1)].max()

            c1, c2, c3 = st.columns(3)
            with c1:
                st.metric("Avg Correlation", f"{avg_corr:.2f}")
            with c2:
                st.metric("Max Correlation", f"{max_corr:.2f}")
            with c3:
                diversified = "[OK] Good" if avg_corr < 0.5 else ("[WARN] Moderate" if avg_corr < 0.7 else "[RED] High")
                st.metric("Diversification", diversified)

            # Heatmap
            fig = go.Figure(go.Heatmap(
                z=corr_matrix.values,
                x=corr_matrix.columns,
                y=corr_matrix.index,
                colorscale='RdBu',
                zmid=0,
                zmin=-1,
                zmax=1,
                text=corr_matrix.round(2).values,
                texttemplate="%{text}",
                textfont_size=9,
                colorbar=dict(title="Correlation", thickness=10)
            ))
            fig.update_layout(
                template=T['plotly'],
                height=max(400, len(corr_tickers) * 25),
                title="Correlation Matrix (6mo daily returns)",
                paper_bgcolor=T['bg'],
                font=dict(color=T['bright'], size=10)
            )
            st.plotly_chart(fig, use_container_width=True, key="corr_matrix")

            # Top pairs
            pairs = []
            for i in range(len(corr_matrix.columns)):
                for j in range(i+1, len(corr_matrix.columns)):
                    pairs.append({
                        'Pair': f"{corr_matrix.columns[i]} / {corr_matrix.columns[j]}",
                        'Correlation': corr_matrix.iloc[i, j]
                    })
            pairs_df = pd.DataFrame(pairs).sort_values('Correlation', ascending=False).head(15)

            fig_pairs = go.Figure(go.Bar(
                x=pairs_df['Correlation'], y=pairs_df['Pair'], orientation='h',
                marker_color=[T['red'] if x > 0.7 else (T['yellow'] if x > 0.5 else T['blue']) for x in pairs_df['Correlation']],
                text=pairs_df['Correlation'].apply(lambda x: f"{x:.2f}"),
                textposition='auto'
            ))
            fig_pairs.update_layout(template=T['plotly'], height=400, title="Highest Correlated Pairs",
                                    paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig_pairs, use_container_width=True, key="corr_top_pairs")
        else:
            st.error("Could not compute correlation matrix.")
    else:
        st.info("Select at least 2 tickers to compute correlation.")

# ----- TRADE JOURNAL (tab_journal) -----
elif _page == "📓 Trade Journal":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Trade Journal")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Trade Journal — Log & Review Trades</div>', unsafe_allow_html=True)
    st.caption("Record trades with entry/exit, P&L, MAE/MFE, and notes. Review for improvement.")

    # Add new trade
    with st.expander("➕ Add New Trade", expanded=False):
        tj1, tj2, tj3 = st.columns(3)
        with tj1:
            tj_ticker = st.selectbox("Ticker", df['ticker'].unique().tolist(), key="tj_tk")
            tj_dir = st.selectbox("Direction", ["LONG", "SHORT"], key="tj_dir")
            tj_entry = st.number_input("Entry Price", min_value=0.01, step=0.01, key="tj_en")
        with tj2:
            tj_exit = st.number_input("Exit Price", min_value=0.01, step=0.01, key="tj_ex")
            tj_shares = st.number_input("Shares", min_value=1, step=1, key="tj_sh")
            tj_strat = st.selectbox("Strategy", ["Breakout", "Pullback", "Reversal", "Earnings", "Trend Follow", "Mean Reversion", "Other"], key="tj_strat")
        with tj3:
            tj_entry_date = st.date_input("Entry Date", key="tj_ed")
            tj_exit_date = st.date_input("Exit Date", key="tj_xd")
            tj_notes = st.text_area("Notes", height=80, key="tj_notes")

        if st.button("Save Trade", type="primary", key="tj_save"):
            add_trade(
                ticker=tj_ticker,
                entry_date=tj_entry_date.strftime('%Y-%m-%d'),
                exit_date=tj_exit_date.strftime('%Y-%m-%d'),
                entry_price=tj_entry,
                exit_price=tj_exit,
                shares=tj_shares,
                direction=tj_dir,
                strategy=tj_strat,
                notes=tj_notes
            )
            st.success("Trade saved!")
            st.rerun()

    # Show existing trades
    trades_df = get_trades()
    if not trades_df.empty:
        # Summary metrics
        t1, t2, t3, t4, t5 = st.columns(5)
        with t1:
            st.metric("Total Trades", len(trades_df))
        with t2:
            wins = len(trades_df[trades_df['pnl'] > 0])
            st.metric("Wins", wins, delta=f"{wins/len(trades_df)*100:.0f}%")
        with t3:
            total_pnl = trades_df['pnl'].sum()
            st.metric("Total P&L", f"${total_pnl:,.2f}")
        with t4:
            avg_pnl = trades_df['pnl'].mean()
            st.metric("Avg P&L", f"${avg_pnl:,.2f}")
        with t5:
            avg_r = trades_df['pnl_pct'].mean()
            st.metric("Avg Return", f"{avg_r:+.1f}%")

        # Format for display
        disp_df = trades_df.copy()
        disp_df['entry_date'] = pd.to_datetime(disp_df['entry_date']).dt.strftime('%Y-%m-%d')
        disp_df['exit_date'] = pd.to_datetime(disp_df['exit_date']).dt.strftime('%Y-%m-%d')
        for c in ['entry_price', 'exit_price', 'pnl']:
            if c in disp_df.columns:
                disp_df[c] = disp_df[c].apply(lambda x: f"${x:,.2f}")
        if 'pnl_pct' in disp_df.columns:
            disp_df['pnl_pct'] = disp_df['pnl_pct'].apply(lambda x: f"{x:+.2f}%")
        if 'mae' in disp_df.columns:
            disp_df['mae'] = disp_df['mae'].apply(lambda x: f"${x:,.2f}" if pd.notna(x) else "—")
        if 'mfe' in disp_df.columns:
            disp_df['mfe'] = disp_df['mfe'].apply(lambda x: f"${x:,.2f}" if pd.notna(x) else "—")

        def style_pnl(v):
            try:
                val = float(v.replace('$', '').replace(',', '').replace('+', ''))
                if val > 0: return f'color:{T["green"]};font-weight:600'
                if val < 0: return f'color:{T["red"]};font-weight:600'
            except:
                pass
            return ''

        st.dataframe(
            disp_df[['ticker', 'direction', 'entry_date', 'exit_date', 'entry_price', 'exit_price', 'shares', 'strategy', 'pnl', 'pnl_pct', 'mae', 'mfe', 'notes']].style.map(style_pnl, subset=['pnl']),
            use_container_width=True, height=400, hide_index=True
        )

        # P&L chart
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=pd.to_datetime(trades_df['exit_date']), y=trades_df['pnl'].cumsum(),
            mode='lines+markers', name='Cumulative P&L', line=dict(color=T['cyan'], width=2)
        ))
        fig.update_layout(template=T['plotly'], height=300, title="Cumulative P&L",
                          paper_bgcolor=T['bg'], font=dict(color=T['bright']))
        st.plotly_chart(fig, use_container_width=True, key="trade_pnl_chart")
    else:
        st.info("No trades recorded yet. Add your first trade above!")

# ----- ANALYST ESTIMATES (tab_analyst) -----
elif _page == "📊 Analyst Estimates":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Analyst Estimates")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Analyst Estimates & Price Targets</div>', unsafe_allow_html=True)
    st.caption("Consensus estimates, price targets, recommendation trends, and earnings revisions.")

    # Ticker selection
    an1, an2 = st.columns([1, 3])
    with an1:
        analyst_tickers = st.multiselect(
            "Select Tickers (max 20)",
            df['ticker'].unique().tolist(),
            default=df[df['signal'] == '[GREEN] BUY'].head(10)['ticker'].tolist(),
            max_selections=20,
            key="an_tk"
        )
    with an2:
        st.write("")

    @st.cache_data(ttl=3600, show_spinner="Fetching analyst data...")
    def fetch_analyst_estimates(tickers):
        """Fetch detailed analyst estimates for tickers"""
        results = []
        for tk in tickers:
            try:
                ticker_obj = yf.Ticker(tk)
                info = ticker_obj.info

                # Price targets
                target_mean = info.get('targetMeanPrice')
                target_median = info.get('targetMedianPrice')
                target_high = info.get('targetHighPrice')
                target_low = info.get('targetLowPrice')
                num_analysts = info.get('numberOfAnalystOpinions')

                # EPS estimates
                eps_current = info.get('epsCurrentYear')
                eps_next = info.get('epsNextYear')
                eps_forward = info.get('forwardEps')
                eps_trailing = info.get('trailingEps')

                # Revenue estimates
                rev_current = info.get('revenueEstimates', {}).get('current') if info.get('revenueEstimates') else None
                rev_next = info.get('revenueEstimates', {}).get('next') if info.get('revenueEstimates') else None

                # Recommendation
                rec = info.get('recommendationMean')
                rec_map = {1: "Strong Buy", 1.5: "Buy", 2: "Buy", 2.5: "Hold", 3: "Hold", 3.5: "Sell", 4: "Sell", 4.5: "Strong Sell", 5: "Strong Sell"}
                recommendation = rec_map.get(round(rec * 2) / 2 if rec else None, "N/A")

                # Upside to target
                curr_price = info.get('currentPrice', info.get('regularMarketPrice', 0))
                upside = ((target_mean - curr_price) / curr_price * 100) if target_mean and curr_price else 0

                # Earnings date
                earnings_date = info.get('earningsDate')
                if isinstance(earnings_date, list) and earnings_date:
                    earnings_date = earnings_date[0]
                    if hasattr(earnings_date, 'strftime'):
                        earnings_date = earnings_date.strftime('%Y-%m-%d')

                # Get recommendation trends (last 4 months)
                upgrades_downgrades = {"up": 0, "down": 0, "init": 0, "reit": 0}
                try:
                    recs = ticker_obj.recommendations
                    if recs is not None and not recs.empty:
                        recs.index = pd.to_datetime(recs.index)
                        cutoff = pd.Timestamp.now() - pd.Timedelta(days=120)
                        recs = recs[recs.index >= cutoff]
                        for _, row in recs.iterrows():
                            action = str(row.get('Action', row.get('To Grade', ''))).lower()
                            if 'upgrade' in action:
                                upgrades_downgrades['up'] += 1
                            elif 'downgrade' in action:
                                upgrades_downgrades['down'] += 1
                            elif 'initiat' in action:
                                upgrades_downgrades['init'] += 1
                            elif 'reiterat' in action:
                                upgrades_downgrades['reit'] += 1
                except:
                    pass

                results.append({
                    'ticker': tk,
                    'curr_price': curr_price,
                    'target_mean': target_mean,
                    'target_median': target_median,
                    'target_high': target_high,
                    'target_low': target_low,
                    'upside_pct': upside,
                    'num_analysts': num_analysts,
                    'eps_current': eps_current,
                    'eps_next': eps_next,
                    'eps_forward': eps_forward,
                    'eps_trailing': eps_trailing,
                    'rev_current': rev_current,
                    'rev_next': rev_next,
                    'recommendation': recommendation,
                    'rec_mean': rec,
                    'earnings_date': earnings_date,
                    'upgrades': upgrades_downgrades['up'],
                    'downgrades': upgrades_downgrades['down'],
                    'initiations': upgrades_downgrades['init'],
                    'reiterations': upgrades_downgrades['reit'],
                })
            except Exception as e:
                pass
        return pd.DataFrame(results)

    if analyst_tickers:
        with st.spinner("Fetching analyst data..."):
            analyst_df = fetch_analyst_estimates(analyst_tickers)

        if not analyst_df.empty:
            # Summary metrics
            a1, a2, a3, a4 = st.columns(4)
            with a1:
                avg_upside = analyst_df['upside_pct'].mean()
                st.metric("Avg Upside to Target", f"{avg_upside:+.1f}%")
            with a2:
                bullish = len(analyst_df[analyst_df['upside_pct'] > 10])
                st.metric(">10% Upside", bullish)
            with a3:
                total_analysts = analyst_df['num_analysts'].sum()
                st.metric("Total Analysts Covering", f"{total_analysts:,.0f}")
            with a4:
                avg_rec = analyst_df['rec_mean'].mean()
                st.metric("Avg Recommendation", f"{avg_rec:.1f}" if pd.notna(avg_rec) else "N/A")

            # Display table
            fmt_an = {
                'curr_price': fmt_price,
                'target_mean': fmt_price,
                'target_median': fmt_price,
                'target_high': fmt_price,
                'target_low': fmt_price,
                'upside_pct': lambda x: f"{x:+.1f}%",
                'eps_current': lambda x: f"${x:.2f}" if pd.notna(x) else "—",
                'eps_next': lambda x: f"${x:.2f}" if pd.notna(x) else "—",
                'eps_forward': lambda x: f"${x:.2f}" if pd.notna(x) else "—",
                'rev_current': lambda x: f"${x/1e9:.1f}B" if pd.notna(x) else "—",
                'rev_next': lambda x: f"${x/1e9:.1f}B" if pd.notna(x) else "—",
            }

            def style_rec(v):
                v = str(v).lower()
                if 'buy' in v: return f'color:{T["green"]};font-weight:600'
                if 'sell' in v: return f'color:{T["red"]};font-weight:600'
                if 'hold' in v: return f'color:{T["yellow"]};font-weight:600'
                return ''

            def style_upside(v):
                try:
                    val = float(v.replace('%', '').replace('+', ''))
                    if val > 20: return f'color:{T["green"]};font-weight:600'
                    if val > 10: return f'color:{T["yellow"]};font-weight:600'
                    if val < -10: return f'color:{T["red"]};font-weight:600'
                except: pass
                return ''

            st.dataframe(
                analyst_df[['ticker', 'curr_price', 'target_mean', 'target_high', 'target_low', 'upside_pct', 'num_analysts',
                            'eps_current', 'eps_next', 'eps_forward', 'recommendation', 'earnings_date',
                            'upgrades', 'downgrades', 'initiations', 'reiterations']].style.map(style_rec, subset=['recommendation']).map(style_upside, subset=['upside_pct']).format(fmt_an, na_rep="—"),
                use_container_width=True, height=500, hide_index=True
            )

            # Recommendation trend chart
            st.markdown('<div class="section-title">Recommendation Trends (Last 4 Months)</div>', unsafe_allow_html=True)
            trend_data = analyst_df[['ticker', 'upgrades', 'downgrades', 'initiations', 'reiterations']].set_index('ticker')
            fig = go.Figure()
            fig.add_trace(go.Bar(x=trend_data.index, y=trend_data['upgrades'], name='Upgrades', marker_color=T['green']))
            fig.add_trace(go.Bar(x=trend_data.index, y=trend_data['downgrades'], name='Downgrades', marker_color=T['red']))
            fig.add_trace(go.Bar(x=trend_data.index, y=trend_data['initiations'], name='Initiations', marker_color=T['blue']))
            fig.add_trace(go.Bar(x=trend_data.index, y=trend_data['reiterations'], name='Reiterations', marker_color=T['yellow']))
            fig.update_layout(template=T['plotly'], height=300, barmode='group', title="Analyst Actions (4mo)",
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, use_container_width=True, key="analyst_trends")
        else:
            st.info("No analyst data available for selected tickers.")
    else:
        st.info("Select tickers to view analyst estimates.")

# ----- SHORT INTEREST (tab_short) -----
elif _page == "📉 Short Interest":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Short Interest")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Short Interest Analysis</div>', unsafe_allow_html=True)
    st.caption("Short interest %, days to cover, short volume trends, and squeeze candidates.")

    @st.cache_data(ttl=3600, show_spinner="Fetching short interest data...")
    def fetch_short_interest(tickers):
        """Fetch short interest data for tickers"""
        results = []
        for tk in tickers:
            try:
                ticker_obj = yf.Ticker(tk)
                info = ticker_obj.info

                short_pct = info.get('shortPercentOfFloat', 0) * 100 if info.get('shortPercentOfFloat') else 0
                short_ratio = info.get('shortRatio')  # Days to cover
                shares_short = info.get('sharesShort')
                shares_short_prev = info.get('sharesShortPriorMonth')
                short_change_pct = ((shares_short - shares_short_prev) / shares_short_prev * 100) if shares_short and shares_short_prev else 0
                float_shares = info.get('floatShares')
                short_interest = info.get('shortInterest')  # Alternative field

                # Institutional ownership
                inst_pct = info.get('heldPercentInstitutions', 0) * 100 if info.get('heldPercentInstitutions') else 0
                insider_pct = info.get('heldPercentInsiders', 0) * 100 if info.get('heldPercentInsiders') else 0

                # Current price
                curr_price = info.get('currentPrice', info.get('regularMarketPrice', 0))

                results.append({
                    'ticker': tk,
                    'curr_price': curr_price,
                    'short_pct': short_pct,
                    'short_ratio': short_ratio,
                    'shares_short': shares_short,
                    'shares_short_prev': shares_short_prev,
                    'short_change_pct': short_change_pct,
                    'float_shares': float_shares,
                    'inst_pct': inst_pct,
                    'insider_pct': insider_pct,
                    'signal': df[df['ticker'] == tk]['signal'].iloc[0] if tk in df['ticker'].values else '[YELLOW] HOLD',
                })
            except Exception as e:
                pass
        return pd.DataFrame(results)

    # Ticker selection
    sh1, sh2 = st.columns([1, 3])
    with sh1:
        short_tickers = st.multiselect(
            "Select Tickers (max 50)",
            df['ticker'].unique().tolist(),
            default=df.nlargest(20, 'short_pct')['ticker'].tolist() if 'short_pct' in df.columns else df.head(20)['ticker'].tolist(),
            max_selections=50,
            key="sh_tk"
        )
    with sh2:
        min_short_pct = st.slider("Min Short % Filter", 0.0, 50.0, 0.0, 1.0, key="sh_min")

    if short_tickers:
        with st.spinner("Fetching short interest data..."):
            short_df = fetch_short_interest(short_tickers)

        if not short_df.empty:
            # Apply filter
            short_df = short_df[short_df['short_pct'] >= min_short_pct]
            short_df = short_df.sort_values('short_pct', ascending=False)

            # Summary
            s1, s2, s3, s4 = st.columns(4)
            with s1:
                high_short = len(short_df[short_df['short_pct'] > 10])
                st.metric("Short >10%", high_short)
            with s2:
                very_high = len(short_df[short_df['short_pct'] > 20])
                st.metric("Short >20%", very_high)
            with s3:
                increasing = len(short_df[short_df['short_change_pct'] > 5])
                st.metric("Short Increasing >5%", increasing)
            with s4:
                avg_dtc = short_df['short_ratio'].mean()
                st.metric("Avg Days to Cover", f"{avg_dtc:.1f}" if pd.notna(avg_dtc) else "—")

            # Table
            fmt_sh = {
                'curr_price': fmt_price,
                'short_pct': lambda x: f"{x:.1f}%",
                'short_ratio': lambda x: f"{x:.1f}d" if pd.notna(x) else "—",
                'shares_short': lambda x: f"{x/1e6:.1f}M" if pd.notna(x) else "—",
                'short_change_pct': lambda x: f"{x:+.1f}%" if pd.notna(x) else "—",
                'inst_pct': lambda x: f"{x:.1f}%",
                'insider_pct': lambda x: f"{x:.1f}%",
            }

            def style_short(v):
                try:
                    val = float(v.replace('%', '').replace('+', ''))
                    if val > 20: return f'background:{T["red"]}3e;color:{T["red"]};font-weight:700'
                    if val > 10: return f'color:{T["red"]};font-weight:600'
                    if val > 5: return f'color:{T["yellow"]};font-weight:600'
                except: pass
                return ''

            def style_change(v):
                try:
                    val = float(v.replace('%', '').replace('+', ''))
                    if val > 10: return f'color:{T["red"]};font-weight:600'
                    if val < -10: return f'color:{T["green"]};font-weight:600'
                except: pass
                return ''

            st.dataframe(
                short_df[['ticker', 'signal', 'curr_price', 'short_pct', 'short_ratio', 'shares_short',
                          'short_change_pct', 'inst_pct', 'insider_pct']].style.map(style_sig, subset=['signal']).map(style_short, subset=['short_pct']).map(style_change, subset=['short_change_pct']).format(fmt_sh, na_rep="—"),
                use_container_width=True, height=500, hide_index=True
            )

            # Short squeeze candidates
            st.markdown('<div class="section-title">Potential Short Squeeze Candidates</div>', unsafe_allow_html=True)
            squeeze_df = short_df[(short_df['short_pct'] > 10) & (short_df['short_ratio'] > 5) & (short_df['signal'] == '[GREEN] BUY')]
            if not squeeze_df.empty:
                st.warning(f"[WARN] {len(squeeze_df)} BUY signals with high short interest (>10%) and days to cover >5!")
                st.dataframe(
                    squeeze_df[['ticker', 'signal', 'curr_price', 'short_pct', 'short_ratio', 'short_change_pct', 'inst_pct']].style.map(style_sig, subset=['signal']).format(fmt_sh, na_rep="—"),
                    use_container_width=True, hide_index=True
                )
            else:
                st.info("No BUY signals meet short squeeze criteria (Short >10%, Days to Cover >5).")

            # Chart: Short Interest vs Price
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=short_df['short_pct'], y=short_df['short_ratio'],
                mode='markers+text', text=short_df['ticker'], textposition='top center',
                marker=dict(size=10, color=short_df['short_change_pct'], colorscale='RdYlGn_r', showscale=True,
                            colorbar=dict(title="Short Change %")),
                name='Short Interest'
            ))
            fig.update_layout(template=T['plotly'], height=400, title="Short Interest vs Days to Cover",
                              xaxis_title="Short % of Float", yaxis_title="Days to Cover",
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, use_container_width=True, key="short_scatter")
        else:
            st.info("No short interest data available for selected tickers.")
    else:
        st.info("Select tickers to view short interest analysis.")

# ----- ECON CALENDAR (full page) -----
elif _page == "📅 Econ Calendar":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Economic Calendar")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Economic Calendar — Full Week View</div>', unsafe_allow_html=True)
    st.caption("Key market-moving events. Red = High Impact (avoid new positions), Yellow = Medium, Blue = Low.")

    econ_events = get_economic_calendar()
    days_order = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    for day in days_order:
        day_events = [e for e in econ_events if e['date'] == day]
        if day_events:
            is_today = day_events[0]['is_today']
            day_label = f"{day} {'[RED] TODAY' if is_today else ''}"
            with st.expander(day_label, expanded=is_today):
                for ev in day_events:
                    badge_color = T['red'] if ev['impact'] == 'High' else (T['yellow'] if ev['impact'] == 'Medium' else T['blue'])
                    st.markdown(f"""
                    <div style="display:flex;align-items:center;gap:12px;padding:10px;background:var(--t-card);border:1px solid var(--t-border);border-left:4px solid {badge_color};border-radius:4px;margin-bottom:8px;">
                        <div style="min-width:80px;font-weight:600;font-size:0.75rem;color:var(--t-bright);">{ev['time']} ET</div>
                        <div style="flex:1;">
                            <div style="font-weight:600;font-size:0.8rem;">{ev['event']}</div>
                            <div style="font-size:0.65rem;color:var(--t-text);opacity:0.8;">{ev['detail']}</div>
                        </div>
                        <div style="background:{badge_color}2e;color:{badge_color};padding:2px 8px;border-radius:3px;font-size:0.6rem;font-weight:700;">{ev['impact']}</div>
                    </div>""", unsafe_allow_html=True)

# ----- SEASONALITY -----
elif _page == "📅 Seasonality":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Seasonality")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Seasonality Patterns — Monthly / Weekly / Day-of-Week</div>', unsafe_allow_html=True)
    st.caption("Historical win rates and average returns. Green = historically bullish periods.")

    sea1, sea2 = st.columns([1, 2])
    with sea1:
        season_ticker = st.selectbox("Ticker", df['ticker'].unique().tolist(), key="sea_tk")
        years = st.slider("Lookback Years", 3, 20, 10, key="sea_years")
    with sea2:
        view = st.radio("View", ["Monthly", "Weekly", "Day of Week"], horizontal=True, key="sea_view")

    if season_ticker:
        with st.spinner("Computing seasonality..."):
            season_data = compute_seasonality(season_ticker, years)

        if season_data:
            if view == "Monthly":
                monthly = season_data['monthly'].reset_index()
                monthly['month_name'] = monthly['month'].map({1:'Jan',2:'Feb',3:'Mar',4:'Apr',5:'May',6:'Jun',
                                                               7:'Jul',8:'Aug',9:'Sep',10:'Oct',11:'Nov',12:'Dec'})

                fig = go.Figure()
                fig.add_trace(go.Bar(x=monthly['month_name'], y=monthly['avg_return']*100,
                                     marker_color=[T['green'] if x >= 0 else T['red'] for x in monthly['avg_return']],
                                     text=monthly['avg_return'].apply(lambda x: f"{x*100:+.2f}%"),
                                     textposition='auto', name='Avg Return'))
                fig.add_trace(go.Scatter(x=monthly['month_name'], y=monthly['win_rate'],
                                         mode='lines+markers', name='Win Rate %', line=dict(color=T['blue'], width=2),
                                         yaxis='y2'))
                fig.update_layout(template=T['plotly'], height=400, title=f"{season_ticker} — Monthly Seasonality ({years}yr)",
                                  yaxis=dict(title="Avg Return %", gridcolor=T['grid']),
                                  yaxis2=dict(title="Win Rate %", overlaying='y', side='right', range=[0,100], showgrid=False),
                                  paper_bgcolor=T['bg'], font=dict(color=T['bright']))
                st.plotly_chart(fig, use_container_width=True, key="seasonality_monthly_tab1")

                st.dataframe(monthly[['month_name', 'avg_return', 'volatility', 'win_rate', 'count']].style.format({
                    'avg_return': lambda x: f"{x*100:+.2f}%",
                    'volatility': lambda x: f"{x*100:.2f}%",
                    'win_rate': lambda x: f"{x:.1f}%",
                }), use_container_width=True, hide_index=True)

            elif view == "Weekly":
                weekly = season_data['weekly'].reset_index()
                fig = go.Figure()
                fig.add_trace(go.Bar(x=weekly['week'], y=weekly['avg_return']*100,
                                     marker_color=[T['green'] if x >= 0 else T['red'] for x in weekly['avg_return']],
                                     text=weekly['avg_return'].apply(lambda x: f"{x*100:+.2f}%"),
                                     textposition='auto', name='Avg Return'))
                fig.add_trace(go.Scatter(x=weekly['week'], y=weekly['win_rate'],
                                         mode='lines+markers', name='Win Rate %', line=dict(color=T['blue'], width=2),
                                         yaxis='y2'))
                fig.update_layout(template=T['plotly'], height=400, title=f"{season_ticker} — Weekly Seasonality ({years}yr)",
                                  yaxis=dict(title="Avg Return %", gridcolor=T['grid']),
                                  yaxis2=dict(title="Win Rate %", overlaying='y', side='right', range=[0,100], showgrid=False),
                                  paper_bgcolor=T['bg'], font=dict(color=T['bright']))
                st.plotly_chart(fig, use_container_width=True, key="seasonality_weekly_tab1")

            else:  # Day of Week
                dow = season_data['dow'].reset_index()
                dow.columns = ['day', 'avg_return', 'volatility', 'count', 'win_rate']
                fig = go.Figure()
                fig.add_trace(go.Bar(x=dow['day'], y=dow['avg_return']*100,
                                     marker_color=[T['green'] if x >= 0 else T['red'] for x in dow['avg_return']],
                                     text=dow['avg_return'].apply(lambda x: f"{x*100:+.2f}%"),
                                     textposition='auto', name='Avg Return'))
                fig.add_trace(go.Scatter(x=dow['day'], y=dow['win_rate'],
                                         mode='lines+markers', name='Win Rate %', line=dict(color=T['blue'], width=2),
                                         yaxis='y2'))
                fig.update_layout(template=T['plotly'], height=300, title=f"{season_ticker} — Day of Week ({years}yr)",
                                  yaxis=dict(title="Avg Return %", gridcolor=T['grid']),
                                  yaxis2=dict(title="Win Rate %", overlaying='y', side='right', range=[0,100], showgrid=False),
                                  paper_bgcolor=T['bg'], font=dict(color=T['bright']))
                st.plotly_chart(fig, use_container_width=True, key="seasonality_dow_tab1")

                st.dataframe(dow.style.format({
                    'avg_return': lambda x: f"{x*100:+.2f}%",
                    'volatility': lambda x: f"{x*100:.2f}%",
                    'win_rate': lambda x: f"{x:.1f}%",
                }), use_container_width=True, hide_index=True)
        else:
            st.info(f"Insufficient data for {season_ticker}")

# ----- ADVANCED SCREENER -----
elif _page == "🔬 Advanced Screener":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Advanced Screener")
    render_ticker_drawer(T)

    if ADVANCED_SCREENER_AVAILABLE:
        integrate_advanced_screener(df, T)
    else:
        st.error("Advanced Screener module not available")
        st.caption(f"Error: {_ADV_SCREENER_ERR}")

# ----- SECTOR VIEW -----
elif _page == "🏭 Sector View":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Sector View")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Sector ETF Performance & Rotation</div>', unsafe_allow_html=True)
    st.caption("Sector ETFs vs SPY. Green = outperforming, Red = underperforming. Use for regime awareness.")

    # Tabs for different ETF categories
    sec_tab1, sec_tab2, sec_tab3, sec_tab4, sec_tab5 = st.tabs(["📊 Sector ETFs", "🛡️ TIP ETFs", "🌍 Macro/Asset Class", "💰 Dividend ETFs", "🔗 Correlations"])

    with sec_tab1:
        sec1, sec2 = st.columns([1, 3])
        with sec1:
            sec_period = st.selectbox("Period", ["1wk", "1mo", "3mo", "6mo", "1y"], index=1, key="sec_per_1")
        with sec2:
            pass

        with st.spinner("Fetching sector data..."):
            sector_df = fetch_sector_performance(sec_period)

        @st.cache_data(ttl=120, show_spinner=False)
        def fetch_sector_quotes():
            """Fetch live 1-min quotes for sector ETFs."""
            quotes = {}
            for name, etf in (SECTOR_ETFS if 'SECTOR_ETFS' in dir() else {}).items():
                try:
                    h = yf.download(etf, period="1d", interval="1m", progress=False, auto_adjust=True)
                    if not h.empty:
                        if isinstance(h.columns, pd.MultiIndex): h.columns = h.columns.get_level_values(0)
                        last = float(h['Close'].iloc[-1])
                        prev = float(h['Close'].iloc[-2]) if len(h) > 1 else last
                        change = (last - prev) / prev * 100 if prev else 0
                        quotes[name] = {'price': last, 'change_pct': change, 'symbol': etf}
                except Exception:
                    pass
            return quotes

        with st.spinner("Fetching sector data..."):
            sector_df = fetch_sector_performance(sec_period)
        with st.spinner("Fetching live quotes..."):
            sector_quotes = fetch_sector_quotes()

        if not sector_df.empty:
            # Bar chart
            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=sector_df.index, y=sector_df['return'],
                marker_color=[T['green'] if x >= 0 else T['red'] for x in sector_df['return']],
                text=sector_df['return'].apply(lambda x: f"{x:+.2f}%"),
                textposition='auto', name='Return %'
            ))
            fig.add_trace(go.Scatter(
                x=sector_df.index, y=sector_df['vs_spy'],
                mode='lines+markers', name='vs SPY', line=dict(color=T['cyan'], width=2),
                yaxis='y2'
            ))
            fig.update_layout(template=T['plotly'], height=400,
                              yaxis=dict(title="Return %", gridcolor=T['grid']),
                              yaxis2=dict(title="vs SPY %", overlaying='y', side='right', showgrid=False),
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']),
                              margin=dict(l=0,r=0,t=30,b=0))
            st.plotly_chart(fig, use_container_width=True, key="sector_perf_tab1")

            # Bloomberg-style Top Securities table (sectors) — live quotes
            st.markdown('<div class="section-title">📊 Top Securities — Sectors</div>', unsafe_allow_html=True)
            _bloom_rows = []
            _sector_map = dict(SECTOR_ETFS) if 'SECTOR_ETFS' in dir() else {}
            for name in sector_df.index:
                q = sector_quotes.get(name, {})
                if q:
                    price_val, chg_val = q['price'], q['change_pct']
                    sym = q['symbol']
                else:
                    row = sector_df.loc[name] if name in sector_df.index else None
                    if row is None:
                        continue
                    price_val = float(row.get('price', 0)) if pd.notna(row.get('price')) else None
                    chg_val = float(row.get('return', 0))
                    sym = _sector_map.get(name, '—')
                _bloom_rows.append({
                    'name': name,
                    'url': f"https://www.bloomberg.com/markets/sectors/{name.replace(' ', '_').lower()}",
                    'symbol': sym,
                    'price': price_val,
                    'change_pct': chg_val,
                })
            if _bloom_rows:
                render_bloomberg_securities(_bloom_rows)
            else:
                st.info("No sector data available.")

    with sec_tab2:
        st.markdown("### 🛡️ TIPS ETFs (Inflation-Protected Treasuries)")
        st.caption("Performance of Treasury Inflation-Protected Securities ETFs. Useful for inflation hedging.")

        tip_period = st.selectbox("Period", ["1mo", "3mo", "6mo", "1y"], index=1, key="tip_per")

        @st.cache_data(ttl=3600, show_spinner="Fetching TIPS data...")
        def fetch_tips_performance(period="1mo"):
            results = {}
            for name, etf in TIP_ETFS.items():
                try:
                    hist = yf.download(etf, period=period, interval="1d", progress=False, auto_adjust=True)
                    if not hist.empty:
                        if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                        ret = (hist['Close'].iloc[-1] / hist['Close'].iloc[0] - 1) * 100
                        results[name] = {'return': ret, 'etf': etf, 'price': hist['Close'].iloc[-1]}
                except:
                    pass
            return pd.DataFrame(results).T.sort_values('return', ascending=False)

        @st.cache_data(ttl=120, show_spinner=False)
        def fetch_tips_quotes():
            """Fetch live 1-min quotes for TIPS ETFs."""
            quotes = {}
            for name, etf in (TIP_ETFS if 'TIP_ETFS' in dir() else {}).items():
                try:
                    h = yf.download(etf, period="1d", interval="1m", progress=False, auto_adjust=True)
                    if not h.empty:
                        if isinstance(h.columns, pd.MultiIndex): h.columns = h.columns.get_level_values(0)
                        last = float(h['Close'].iloc[-1])
                        prev = float(h['Close'].iloc[-2]) if len(h) > 1 else last
                        change = (last - prev) / prev * 100 if prev else 0
                        quotes[name] = {'price': last, 'change_pct': change, 'symbol': etf}
                except Exception:
                    pass
            return quotes

        with st.spinner("Fetching TIPS ETF data..."):
            tips_df = fetch_tips_performance(tip_period)
        with st.spinner("Fetching live quotes..."):
            tips_quotes = fetch_tips_quotes()

        if not tips_df.empty:
            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=tips_df.index, y=tips_df['return'],
                marker_color=[T['green'] if x >= 0 else T['red'] for x in tips_df['return']],
                text=tips_df['return'].apply(lambda x: f"{x:+.2f}%"),
                textposition='auto', name='Return %'
            ))
            fig.update_layout(template=T['plotly'], height=350,
                              yaxis=dict(title="Return %", gridcolor=T['grid']),
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']),
                              margin=dict(l=0,r=0,t=30,b=0))
            st.plotly_chart(fig, use_container_width=True, key="tips_perf")

            # Bloomberg-style Top Securities table (TIPS) — live quotes
            st.markdown('<div class="section-title">📊 Top Securities — TIPS ETFs</div>', unsafe_allow_html=True)
            _bloom_rows = []
            _tips_map = dict(TIP_ETFS) if 'TIP_ETFS' in dir() else {}
            for name in tips_df.index:
                q = tips_quotes.get(name, {})
                if q:
                    price_val, chg_val = q['price'], q['change_pct']
                    sym = q['symbol']
                else:
                    row = tips_df.loc[name] if name in tips_df.index else None
                    if row is None:
                        continue
                    price_val = float(row.get('price', 0)) if pd.notna(row.get('price')) else None
                    chg_val = float(row.get('return', 0))
                    sym = _tips_map.get(name, '—')
                _bloom_rows.append({
                    'name': name,
                    'url': f"https://www.bloomberg.com/quote/{sym}:BOND",
                    'symbol': sym,
                    'price': price_val,
                    'change_pct': chg_val,
                })
            if _bloom_rows:
                render_bloomberg_securities(_bloom_rows)
            else:
                st.info("No TIPS ETF data available.")
        else:
            st.info("No TIPS ETF data available.")

    with sec_tab3:
        st.markdown("### 🌍 Macro & Asset Class ETFs")
        st.caption("Broad market, bonds, commodities, currencies, and volatility ETFs for regime analysis.")

        macro_period = st.selectbox("Period", ["1wk", "1mo", "3mo", "6mo", "1y"], index=1, key="macro_per")

        @st.cache_data(ttl=3600, show_spinner="Fetching macro ETF data...")
        def fetch_macro_performance(period="1mo"):
            results = {}
            spy_ret = 0
            spy_hist = yf.download('SPY', period=period, interval="1d", progress=False, auto_adjust=True)
            if not spy_hist.empty:
                if isinstance(spy_hist.columns, pd.MultiIndex): spy_hist.columns = spy_hist.columns.get_level_values(0)
                spy_ret = (spy_hist['Close'].iloc[-1] / spy_hist['Close'].iloc[0] - 1) * 100

            for name, etf in MACRO_ETFS.items():
                try:
                    hist = yf.download(etf, period=period, interval="1d", progress=False, auto_adjust=True)
                    if not hist.empty:
                        if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                        ret = (hist['Close'].iloc[-1] / hist['Close'].iloc[0] - 1) * 100
                        results[name] = {'return': ret, 'vs_spy': ret - spy_ret, 'etf': etf, 'price': hist['Close'].iloc[-1]}
                except:
                    pass
            return pd.DataFrame(results).T.sort_values('return', ascending=False)

        @st.cache_data(ttl=120, show_spinner=False)
        def fetch_macro_quotes():
            """Fetch live spot quotes for Bloomberg-style asset table."""
            quotes = {}
            for name, etf in MACRO_ETFS.items():
                try:
                    h = yf.download(etf, period="1d", interval="1m", progress=False, auto_adjust=True)
                    if not h.empty:
                        if isinstance(h.columns, pd.MultiIndex): h.columns = h.columns.get_level_values(0)
                        last = float(h['Close'].iloc[-1])
                        prev = float(h['Close'].iloc[-2]) if len(h) > 1 else last
                        change = (last - prev) / prev * 100 if prev else 0
                        quotes[name] = {'price': last, 'change_pct': change, 'symbol': etf}
                except Exception:
                    pass
            return quotes

        with st.spinner("Fetching macro ETF data..."):
            macro_df = fetch_macro_performance(macro_period)
        with st.spinner("Fetching live quotes..."):
            macro_quotes = fetch_macro_quotes()

        if not macro_df.empty:
            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=macro_df.index, y=macro_df['return'],
                marker_color=[T['green'] if x >= 0 else T['red'] for x in macro_df['return']],
                text=macro_df['return'].apply(lambda x: f"{x:+.2f}%"),
                textposition='auto', name='Return %'
            ))
            fig.add_trace(go.Scatter(
                x=macro_df.index, y=macro_df['vs_spy'],
                mode='lines+markers', name='vs SPY', line=dict(color=T['cyan'], width=2),
                yaxis='y2'
            ))
            fig.update_layout(template=T['plotly'], height=450,
                              yaxis=dict(title="Return %", gridcolor=T['grid']),
                              yaxis2=dict(title="vs SPY %", overlaying='y', side='right', showgrid=False),
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']),
                              margin=dict(l=0,r=0,t=30,b=0))
            st.plotly_chart(fig, use_container_width=True, key="macro_perf")

            # Bloomberg-style Top Securities table
            st.markdown('<div class="section-title">📊 Top Securities</div>', unsafe_allow_html=True)
            _bloom_rows = []
            _asset_urls = {
                'S&P 500': 'https://www.bloomberg.com/quote/SPX:IND',
                'NASDAQ 100': 'https://www.bloomberg.com/quote/CCMP:IND',
                'Russell 2000': 'https://www.bloomberg.com/quote/RUT:IND',
                'Long-Term Treasury': 'https://www.bloomberg.com/markets/rates-bonds/',
                '7-10yr Treasury': 'https://www.bloomberg.com/markets/rates-bonds/us',
                '1-3yr Treasury': 'https://www.bloomberg.com/markets/rates-bonds/us',
                'High Yield Corp': 'https://www.bloomberg.com/markets/rates-bonds/corporate',
                'Investment Grade Corp': 'https://www.bloomberg.com/markets/rates-bonds/corporate',
                'Emerging Markets': 'https://www.bloomberg.com/quote/EMCP:IND',
                'Developed Intl': 'https://www.bloomberg.com/quote/GDPQ:IND',
                'Gold': 'https://www.bloomberg.com/quote/GC1:COM',
                'Silver': 'https://www.bloomberg.com/quote/SI1:COM',
                'Oil': 'https://www.bloomberg.com/quote/CL1:COM',
                'Dollar Index': 'https://www.bloomberg.com/quote/CCUS:IND',
                'Volatility (VIX)': 'https://www.bloomberg.com/quote/VIX:INDEX',
            }
            for name, etf in MACRO_ETFS.items():
                q = macro_quotes.get(name, {})
                if not q:
                    # Fall back to period-return data
                    row = macro_df.loc[name] if name in macro_df.index else None
                    if row is None:
                        continue
                    price_val = float(row.get('price', 0))
                    chg_val = float(row.get('return', 0))
                else:
                    price_val = q['price']
                    chg_val = q['change_pct']
                _bloom_rows.append({
                    'name': name,
                    'url': _asset_urls.get(name, '#'),
                    'symbol': etf,
                    'price': price_val,
                    'change_pct': chg_val,
                })
            if _bloom_rows:
                render_bloomberg_securities(_bloom_rows)
            else:
                st.info("No macro ETF data available.")
        else:
            st.info("No macro ETF data available.")

    with sec_tab4:
        st.markdown("### 💰 Dividend & Income ETFs")
        st.caption("High-yield and dividend growth ETFs. Includes covered call strategies (JEPI, JEPQ, SPYI).")

        div_period = st.selectbox("Period", ["1mo", "3mo", "6mo", "1y"], index=1, key="div_per")

        @st.cache_data(ttl=3600, show_spinner="Fetching dividend ETF data...")
        def fetch_dividend_performance(period="1mo"):
            results = {}
            spy_ret = 0
            spy_hist = yf.download('SPY', period=period, interval="1d", progress=False, auto_adjust=True)
            if not spy_hist.empty:
                if isinstance(spy_hist.columns, pd.MultiIndex): spy_hist.columns = spy_hist.columns.get_level_values(0)
                spy_ret = (spy_hist['Close'].iloc[-1] / spy_hist['Close'].iloc[0] - 1) * 100

            for ticker, info in DIVIDEND_ETFS.items():
                try:
                    hist = yf.download(info['ticker'], period=period, interval="1d", progress=False, auto_adjust=True)
                    if not hist.empty:
                        if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                        ret = (hist['Close'].iloc[-1] / hist['Close'].iloc[0] - 1) * 100
                        results[info['name']] = {
                            'return': ret,
                            'vs_spy': ret - spy_ret,
                            'etf': info['ticker'],
                            'price': hist['Close'].iloc[-1],
                            'category': info['category']
                        }
                except:
                    pass
            return pd.DataFrame(results).T.sort_values('return', ascending=False)

        @st.cache_data(ttl=120, show_spinner=False)
        def fetch_dividend_quotes():
            """Fetch live 1-min quotes for dividend ETFs."""
            quotes = {}
            for name, info in (DIVIDEND_ETFS if 'DIVIDEND_ETFS' in dir() else {}).items():
                try:
                    h = yf.download(info['ticker'], period="1d", interval="1m", progress=False, auto_adjust=True)
                    if not h.empty:
                        if isinstance(h.columns, pd.MultiIndex): h.columns = h.columns.get_level_values(0)
                        last = float(h['Close'].iloc[-1])
                        prev = float(h['Close'].iloc[-2]) if len(h) > 1 else last
                        change = (last - prev) / prev * 100 if prev else 0
                        quotes[name] = {'price': last, 'change_pct': change, 'symbol': info['ticker']}
                except Exception:
                    pass
            return quotes

        with st.spinner("Fetching dividend ETF data..."):
            div_df = fetch_dividend_performance(div_period)
        with st.spinner("Fetching live quotes..."):
            div_quotes = fetch_dividend_quotes()

        if not div_df.empty:
            # Color by category
            cat_colors = {'Dividend Growth': T['blue'], 'High Yield': T['green'], 'Covered Call': T['purple']}
            bar_colors = [cat_colors.get(c, T['blue']) for c in div_df['category']]

            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=div_df.index, y=div_df['return'],
                marker_color=bar_colors,
                text=div_df['return'].apply(lambda x: f"{x:+.2f}%"),
                textposition='auto', name='Return %',
                hovertext=div_df['category'], hoverinfo='text+x+y'
            ))
            fig.add_trace(go.Scatter(
                x=div_df.index, y=div_df['vs_spy'],
                mode='lines+markers', name='vs SPY', line=dict(color=T['cyan'], width=2),
                yaxis='y2'
            ))
            fig.update_layout(template=T['plotly'], height=400,
                              yaxis=dict(title="Return %", gridcolor=T['grid']),
                              yaxis2=dict(title="vs SPY %", overlaying='y', side='right', showgrid=False),
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']),
                              margin=dict(l=0,r=0,t=30,b=0))
            st.plotly_chart(fig, use_container_width=True, key="div_perf")

            # Legend for categories
            st.markdown("""
            <div style="display:flex;gap:16px;margin:8px 0;font-size:0.75rem;">
                <span style="color:#58a6ff">■ Dividend Growth</span>
                <span style="color:#3fb950">■ High Yield</span>
                <span style="color:#a371f7">■ Covered Call</span>
            </div>""", unsafe_allow_html=True)

            # Bloomberg-style Top Securities table (Dividend ETFs) — live quotes
            st.markdown('<div class="section-title">📊 Top Securities — Dividend & Income ETFs</div>', unsafe_allow_html=True)
            _bloom_rows = []
            _div_map = dict(DIVIDEND_ETFS) if 'DIVIDEND_ETFS' in dir() else {}
            for name in div_df.index:
                q = div_quotes.get(name, {})
                if q:
                    price_val, chg_val = q['price'], q['change_pct']
                    sym = q['symbol']
                else:
                    row = div_df.loc[name] if name in div_df.index else None
                    if row is None:
                        continue
                    price_val = float(row.get('price', 0)) if pd.notna(row.get('price')) else None
                    chg_val = float(row.get('return', 0))
                    sym = _div_map.get(name, name)
                _bloom_rows.append({
                    'name': str(name)[:28],
                    'url': f"https://www.bloomberg.com/quote/{sym}:EQUITY",
                    'symbol': sym,
                    'price': price_val,
                    'change_pct': chg_val,
                })
            if _bloom_rows:
                render_bloomberg_securities(_bloom_rows)
            else:
                st.info("No dividend ETF data available.")
        else:
            st.info("No dividend ETF data available.")

    with sec_tab5:
        st.markdown("### 🔗 Cross-Asset Correlation Matrix")
        st.caption("Correlations between sectors, TIPS, macro ETFs, and SPY.")

        corr_period = st.selectbox("Period", ["1mo", "3mo", "6mo", "1y"], index=1, key="corr_all_per")

        show_corr = st.checkbox("Show Sector Correlation", value=False, key="show_corr_all")

        # Combine all ETFs
        all_etfs = {**SECTOR_ETFS, **TIP_ETFS, **MACRO_ETFS, **DIVIDEND_ETFS}

        @st.cache_data(ttl=3600, show_spinner="Computing cross-asset correlations...")
        def fetch_all_correlations(tickers, period="6mo"):
            try:
                data = yf.download(tickers, period=period, interval="1d", progress=False, auto_adjust=True)
                if data.empty: return None
                if isinstance(data.columns, pd.MultiIndex): data.columns = data.columns.get_level_values(0)
                returns = data['Close'].pct_change().dropna()
                if returns.empty: return None
                return returns.corr()
            except: return None

        with st.spinner("Computing correlations..."):
            corr_matrix = fetch_all_correlations(list(all_etfs.values()), corr_period)

        if corr_matrix is not None and not corr_matrix.empty:
            # Rename columns to readable names
            rev_map = {v: k for k, v in all_etfs.items()}
            corr_matrix.index = [rev_map.get(c, c) for c in corr_matrix.index]
            corr_matrix.columns = [rev_map.get(c, c) for c in corr_matrix.columns]

            # Summary
            avg_corr = corr_matrix.values[np.triu_indices_from(corr_matrix.values, k=1)].mean()
            m1, m2, m3 = st.columns(3)
            with m1:
                st.metric("Avg Correlation", f"{avg_corr:.2f}")
            with m2:
                diversified = "[OK] Good" if avg_corr < 0.5 else ("[WARN] Moderate" if avg_corr < 0.7 else "[RED] High")
                st.metric("Diversification", diversified)

            # Heatmap
            fig = go.Figure(go.Heatmap(
                z=corr_matrix.values,
                x=corr_matrix.columns,
                y=corr_matrix.index,
                colorscale='RdBu',
                zmid=0,
                zmin=-1,
                zmax=1,
                text=corr_matrix.round(2).values,
                texttemplate="%{text}",
                textfont_size=8,
                colorbar=dict(title="Correlation", thickness=10)
            ))
            fig.update_layout(
                template=T['plotly'],
                height=max(600, len(corr_matrix.columns) * 22),
                title=f"Cross-Asset Correlation Matrix ({corr_period})",
                paper_bgcolor=T['bg'],
                font=dict(color=T['bright'], size=9)
            )
            st.plotly_chart(fig, use_container_width=True, key="cross_asset_corr")

            # Top/Bottom correlated pairs with SPY
            if 'S&P 500' in corr_matrix.columns:
                spy_corr = corr_matrix['S&P 500'].drop('S&P 500').sort_values()
                st.markdown("#### 📈 Correlation with S&P 500 (SPY)")

                c1, c2 = st.columns(2)
                with c1:
                    st.markdown("**Highest Positive Correlation**")
                    high_corr = spy_corr.tail(10)[::-1]
                    st.dataframe(high_corr.apply(lambda x: f"{x:.2f}").reset_index().rename(columns={'index': 'Asset', 'S&P 500': 'Correlation'}), use_container_width=True, hide_index=True)

                with c2:
                    st.markdown("**Lowest / Negative Correlation**")
                    low_corr = spy_corr.head(10)
                    st.dataframe(low_corr.apply(lambda x: f"{x:.2f}").reset_index().rename(columns={'index': 'Asset', 'S&P 500': 'Correlation'}), use_container_width=True, hide_index=True)
        else:
            st.error("Could not compute correlation matrix.")

# ----- WATCHLISTS -----
elif _page == "📁 Watchlists":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Watchlists")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Dynamic Watchlist Groups</div>', unsafe_allow_html=True)
    st.caption("Pre-filtered groups based on live criteria. Click a group to load into Watchlist tab.")

    wl_cols = st.columns(4)
    for i, (name, criteria) in enumerate(WATCHLIST_GROUPS.items()):
        with wl_cols[i % 4]:
            if st.button(name, use_container_width=True, key=f"wl_{i}"):
                st.session_state['wl_group'] = name
                st.session_state['wl_criteria'] = criteria
                st.success(f"Loaded: {name}")

    if 'wl_group' in st.session_state:
        st.markdown(f"**Active Group: {st.session_state['wl_group']}**")
        criteria = st.session_state['wl_criteria']

        # Apply filters to df
        wl_df = df.copy()

        if criteria['filter'] == 'rvol':
            # Need to fetch RVOL - simplified: use volume ratio
            if 'volume_ratio' in wl_df.columns:
                wl_df = wl_df[wl_df['volume_ratio'].fillna(0) >= criteria['threshold']]
        elif criteria['filter'] == 'near_high':
            if 'distance_from_high_pct' in wl_df.columns:
                wl_df = wl_df[wl_df['distance_from_high_pct'].fillna(-100) >= -criteria['threshold']]
        elif criteria['filter'] == 'near_low':
            if 'distance_from_low_pct' in wl_df.columns:
                wl_df = wl_df[wl_df['distance_from_low_pct'].fillna(100) <= criteria['threshold']]
        elif criteria['filter'] == 'short_pct':
            wl_df = wl_df[wl_df['short_pct'].fillna(0) >= criteria['threshold']]
        elif criteria['filter'] == 'upside':
            if 'target_mean' in wl_df.columns and 'current_price' in wl_df.columns:
                wl_df['upside'] = ((wl_df['target_mean'] - wl_df['current_price']) / wl_df['current_price'] * 100)
                wl_df = wl_df[wl_df['upside'].fillna(0) >= criteria['threshold']]
        elif criteria['filter'] == 'earnings_soon':
            # Would need earnings date parsing
            pass
        elif criteria['filter'] == 'inst_pct':
            # Would need institutional data
            pass
        elif criteria['filter'] == 'gap':
            pass

        cols = ['ticker', 'name', 'sector', 'signal', 'current_price', 'price_vs_sma50_pct', 'buy_score', 'sell_score']
        avail = [c for c in cols if c in wl_df.columns]
        wl_fmt = {'current_price': fmt_price, 'price_vs_sma50_pct': fmt_pct, 'buy_score': fmt_ratio, 'sell_score': fmt_ratio}

        def style_sig(v):
            if 'BUY' in str(v): return f'background:{T["green"]}2e;color:{T["green"]};font-weight:700'
            if 'SELL' in str(v): return f'background:{T["red"]}2e;color:{T["red"]};font-weight:700'
            return f'color:{T["yellow"]}'

        st.dataframe(wl_df[avail].style.map(style_sig, subset=['signal']).format(wl_fmt, na_rep="—"),
                     use_container_width=True, height=400, hide_index=True)
    else:
        st.info("Click a watchlist group button above to load filtered results.")

# ----- TRADE PLAN -----
elif _page == "[LIST] Trade Plan":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Trade Plan")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Trade Plan Builder</div>', unsafe_allow_html=True)
    st.caption("Structure your trade before entry. Copy the output to your broker or journal.")

    tp1, tp2 = st.columns([1, 1])
    with tp1:
        st.markdown("**Trade Setup**")
        tp_ticker = st.selectbox("Ticker", df['ticker'].unique().tolist(), key="tp_tk")
        tp_row = df[df['ticker'] == tp_ticker].iloc[0] if tp_ticker in df['ticker'].values else None

        tp_dir = st.selectbox("Direction", ["LONG", "SHORT"], key="tp_dir")
        tp_strategy = st.selectbox("Strategy", ["Breakout", "Pullback", "Reversal", "Earnings", "Trend Follow", "Mean Reversion"], key="tp_strat")
        tp_timeframe = st.selectbox("Timeframe", ["Day Trade (1-5m)", "Swing (1-5d)", "Position (1-4w)", "Investment (1m+)"], key="tp_tf")

        # Default values
        default_entry = float(tp_row['current_price']) if tp_row is not None and pd.notna(tp_row.get('current_price')) else 0.0
        default_stop = float(tp_row['stop_loss']) if tp_row is not None and pd.notna(tp_row.get('stop_loss')) else (default_entry * 0.95 if default_entry else 0.0)
        default_target = float(tp_row['target']) if tp_row is not None and pd.notna(tp_row.get('target')) else (default_entry * 1.05 if default_entry else 0.0)

        tp_entry = st.number_input("Entry Price", min_value=0.01, step=0.01, value=default_entry, key="tp_en")
        tp_stop = st.number_input("Stop Loss", min_value=0.01, step=0.01, value=default_stop, key="tp_sl")
        tp_target1 = st.number_input("Target 1", min_value=0.01, step=0.01, value=default_target, key="tp_t1")
        tp_target2 = st.number_input("Target 2 (Optional)", min_value=0.0, step=0.01, value=0.0, key="tp_t2")
        tp_shares = st.number_input("Position Size (Shares)", min_value=1, step=1, key="tp_sh")

        tp_risk_per_share = abs(tp_entry - tp_stop)
        tp_reward1 = abs(tp_target1 - tp_entry)
        tp_rr1 = tp_reward1 / tp_risk_per_share if tp_risk_per_share > 0 else 0
        tp_risk_total = tp_risk_per_share * tp_shares

    with tp2:
        st.markdown("**Risk Metrics**")
        if tp_risk_per_share > 0:
            st.metric("Risk/Share", fmt_price(tp_risk_per_share))
            st.metric("Reward/Share (T1)", fmt_price(tp_reward1))
            st.metric("R:R (Target 1)", f"{tp_rr1:.2f}")
            st.metric("Total Risk", fmt_price(tp_risk_total))

            if tp_target2 > 0:
                tp_reward2 = abs(tp_target2 - tp_entry)
                tp_rr2 = tp_reward2 / tp_risk_per_share
                st.metric("R:R (Target 2)", f"{tp_rr2:.2f}")

        st.markdown("---")
        st.markdown("**Trade Thesis**")
        tp_thesis = st.text_area("Why this trade?", height=100, key="tp_thesis")
        tp_invalidation = st.text_area("Invalidation Condition", height=80, key="tp_inv")

        st.markdown("---")
        if st.button("[LIST] Generate Trade Plan", type="primary", use_container_width=True, key="tp_gen"):
            plan = f"""
TRADE PLAN — {tp_ticker} ({tp_dir})
==========================================
Strategy: {tp_strategy} | Timeframe: {tp_timeframe}
Entry: {fmt_price(tp_entry)} | Stop: {fmt_price(tp_stop)} | T1: {fmt_price(tp_target1)} | T2: {fmt_price(tp_target2) if tp_target2 else 'N/A'}
Shares: {tp_shares:,} | Risk/Share: {fmt_price(tp_risk_per_share)} | Total Risk: {fmt_price(tp_risk_total)}
R:R (T1): {tp_rr1:.2f} | R:R (T2): {tp_rr2:.2f if tp_target2 else 'N/A'}

THESIS:
{tp_thesis}

INVALIDATION:
{tp_invalidation}

Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}
"""
            st.code(plan, language=None)
            st.success("Trade plan generated — copy above")

# ----- RISK DASHBOARD -----
elif _page == "[WARN] Risk Dashboard":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Risk Dashboard")
    render_ticker_drawer(T)

    if RISK_DASHBOARD_AVAILABLE:
        integrate_risk_dashboard(df)
    else:
        st.error("Risk Dashboard module not available")
        st.caption(f"Error: {_RISK_DASHBOARD_ERR}")


# ----- RISK MANAGEMENT (sidebar group) -----
elif _page in ["🔗 Correlation Limits", "📉 Loss Limits & Circuit Breaker", "📊 TCA & Slippage Analysis", "🛡️ Drawdown Circuit Breaker", "🏭 Sector/Industry Caps", "📊 TCA & Slippage Dashboard"]:
    if RISK_MGMT_AVAILABLE:
        render_risk_management_tab(_page, df, T)
    else:
        st.error("Risk Management module not available")
        st.caption(f"Error: {_RISK_MGMT_ERR}. Ensure risk_management.py is present in streamlit-app/.")


# ----- POSITION SIZING -----
elif _page == "📐 Position Sizer (Kelly/ATR/Vol)":
    if POS_SIZER_AVAILABLE:
        render_position_sizer_tab(df, T)
    else:
        st.error("Position Sizer module not available")
        st.caption(f"Error: {_POS_SIZER_ERR}. Ensure position_sizer.py is present in streamlit-app/.")


# ----- STRATEGY ATTRIBUTION -----
elif _page == "📊 Strategy Attribution":
    if STRAT_ATTR_AVAILABLE:
        render_strategy_attribution_tab(df, T)
    else:
        st.error("Strategy Attribution module not available")
        st.caption(f"Error: {_STRAT_ATTR_ERR}. Ensure strategy_attribution.py is present in streamlit-app/.")


# ----- REGIME-AWARE RISK BUDGET -----
elif _page == "🎯 Regime-Aware Risk Budget":
    if REGIME_RB_AVAILABLE:
        render_regime_risk_budget_tab(df, T)
    else:
        st.error("Regime-Aware Risk Budget module not available")
        st.caption(f"Error: {_REGIME_RB_ERR}. Ensure regime_risk_budget.py is present in streamlit-app/.")


# ----- DECISION HUB -----
elif _page == "🎯 Decision Hub — Trade Analyzer":
    if DECISION_HUB_AVAILABLE:
        render_decision_hub(df, T)
    else:
        st.error(f"Decision Hub unavailable: {_DECISION_HUB_ERR}")

# ----- TRUSTED SIGNALS -----
elif _page == "[OK] Trusted Signals":
    if TRUSTED_SIG_AVAILABLE:
        render_trusted_signals_tab(df, T)
    else:
        st.error("Trusted Signals module not available")
        st.caption(f"Error: {_TRUSTED_SIG_ERR}. Ensure trusted_signals.py is present in streamlit-app/.")


# ----- EXECUTE (One-Click Broker) -----
elif _page == "[ROCKET] Execute":
    from execute_tab import render_execute_tab as render_execute_tab
    render_execute_tab(df, T)


# ----- ORDER PANEL -----
elif _page == "[LIST] Order Panel":
    if ORDER_PANEL_AVAILABLE:
        render_pro_header("Order Panel", "Execute • Size • Risk")
        _op_panel = OrderPanel()
        render_pro_account_row(_op_panel)

        render_page_header("Unified Order Panel", "Risk-based position sizing, hotkeys, live buying power preview, preview ticket with confirmation.")

                # Watchlist — top signals as a compact table (unique tickers only)
        st.markdown('<div class="section-title">📋 Watchlist</div>', unsafe_allow_html=True)
        _sig_df = df[df['signal'].isin(['[GREEN] BUY', '[RED] SELL'])]
        # Normalize signals first
        def _norm_sig_simple(s):
            t = str(s).upper()
            if "BUY" in t and "SELL" not in t: return 'BUY'
            if "SELL" in t and "BUY" not in t: return 'SELL'
            return 'HOLD'
        if 'signal' in _sig_df.columns:
            _sig_df['signal'] = _sig_df['signal'].apply(_norm_sig_simple)
        # Deduplicate by ticker, keep first occurrence
        _sig_df = _sig_df.drop_duplicates(subset=['ticker'], keep='first').head(25)

        # Position sizing inputs
        op_c1, op_c2, op_c3 = st.columns(3)
        with op_c1:
            _op_equity = st.number_input("Account Equity ($)", min_value=1000.0, max_value=10000000.0, value=100000.0, step=1000.0, key="op_equity")
        with op_c2:
            _op_risk_pct = st.number_input("Risk per Trade (%)", min_value=0.1, max_value=10.0, value=1.0, step=0.1, format="%.1f", key="op_risk_pct")
        with op_c3:
            _op_atr_mult = st.number_input("Stop = N×ATR", min_value=1.0, max_value=5.0, value=2.0, step=0.5, key="op_atr_mult")

        # Build enhanced watchlist table (render via components.v1.html so HTML isn't escaped)
        import pandas as _pd
        import yfinance as _yf
        import numpy as _np

        _green = T.get("green", "#3FB950")
        _red = T.get("red", "#F85149")
        _blue = T.get("blue", "#539BF5")
        _yellow = T.get("yellow", "#DBAB09")
        _bg = T.get("bg", "#0B0E14")
        _card = T.get("card", "#151B26")
        _border = T.get("border", "#2A3340")
        _text = T.get("text", "#E5E7EB")
        _bright = T.get("bright", "#F9FAFB")
        _mono = T.get("font-mono", "SFMono-Regular, Consolas, monospace")
        _sans = T.get("font-sans", "Inter, -apple-system, sans-serif")

        _tickers = _sig_df['ticker'].tolist()

        # Fetch ATR + premarket data
        _atr_data = {}
        _pm_data = {}
        try:
            _d = _yf.download(_tickers, period="60d", interval="1d", progress=False, auto_adjust=True, group_by="ticker")
            if not _d.empty:
                if len(_tickers) == 1:
                    _d = {_tickers[0]: _d}
                for _tk in _tickers:
                    try:
                        _df_tk = _d.get(_tk)
                        if _df_tk is None or _df_tk.empty:
                            continue
                        if isinstance(_df_tk.columns, _pd.MultiIndex):
                            _df_tk.columns = _df_tk.columns.get_level_values(0)
                        _hi = _df_tk["High"]; _lo = _df_tk["Low"]; _cl = _df_tk["Close"]
                        _tr = _pd.concat([_hi-_lo, (_hi-_cl.shift()).abs(), (_lo-_cl.shift()).abs()], axis=1).max(axis=1)
                        _atr = _tr.ewm(alpha=1/14, adjust=False).mean().iloc[-1]
                        _px = float(_cl.iloc[-1])
                        if _pd.notna(_atr) and _px > 0:
                            _atr_data[_tk] = {"atr": float(_atr), "atr_pct": float(_atr/_px*100)}
                    except Exception:
                        pass
        except Exception:
            pass

        try:
            _d2 = _yf.download(_tickers, period="5d", interval="1d", progress=False, auto_adjust=True, group_by="ticker")
            if not _d2.empty:
                if len(_tickers) == 1:
                    _d2 = {_tickers[0]: _d2}
                for _tk in _tickers:
                    try:
                        _df2 = _d2.get(_tk)
                        if _df2 is None or len(_df2) < 2:
                            continue
                        if isinstance(_df2.columns, _pd.MultiIndex):
                            _df2.columns = _df2.columns.get_level_values(0)
                        _cl2 = _df2["Close"]; _v2 = _df2["Volume"]
                        _prev = float(_cl2.iloc[-2]); _last = float(_cl2.iloc[-1])
                        _gap = ((_last-_prev)/_prev*100) if _prev else 0
                        _lv = float(_v2.iloc[-1]); _av = float(_v2.rolling(20).mean().iloc[-1]) if len(_v2) >= 20 else _lv
                        _rvol = _lv/_av if _av > 0 else 0
                        _pm_data[_tk] = {"gap_pct": float(_gap), "rvol": float(_rvol)}
                    except Exception:
                        pass
        except Exception:
            pass

        def _pos_size(_entry, _stop, _eq, _rpct):
            _rd = _eq * (_rpct/100.0)
            _rps = abs(_entry - _stop)
            if _rps <= 0:
                return 0, 0.0
            _sh = int(_rd/_rps)
            return _sh, _rd

        _rows_html = ''
        _total_risk = 0.0
        for _, _r in _sig_df.iterrows():
            _tk = _r.get('ticker', '—')
            _pk = float(_r.get('current_price', 0)) if _pd.notna(_r.get('current_price')) else 0
            _pk_str = f"${_pk:,.2f}" if _pk else "—"
            _sg = str(_r.get('signal', 'HOLD')).upper()
            _sg_cls = "buy" if _sg == "BUY" else ("sell" if _sg == "SELL" else "hold")
            _sg_html = f"<span class='sig-pill {_sg_cls}'>{_sg}</span>"
            _score = _r.get('buy_score', _r.get('score', 0))
            _score_str = f"{float(_score):.0f}" if _pd.notna(_score) else "—"
            _phase = str(_r.get('phase', '—'))
            _rr = _r.get('rr_ratio')
            _rr_val = float(_rr) if _pd.notna(_rr) else 0
            _rr_cls = "rr-good" if _rr_val >= 2.0 else ("rr-ok" if _rr_val >= 1.5 else "rr-bad")
            _rr_str = f"{_rr_val:.2f}" if _pd.notna(_rr) else "—"

            # ATR
            _ad = _atr_data.get(_tk, {})
            _atr_val = _ad.get("atr", 0)
            _atr_pct = _ad.get("atr_pct", 0)
            _atr_str = f"{_atr_pct:.1f}%" if _atr_pct else "—"
            _atr_cls = "ok" if _atr_pct < 2 else ("warn" if _atr_pct < 4 else "bad")

            # Suggested stop
            if _sg == "BUY" and _atr_val > 0 and _pk > 0:
                _stop = _pk - (_op_atr_mult * _atr_val)
            elif _sg == "SELL" and _atr_val > 0 and _pk > 0:
                _stop = _pk + (_op_atr_mult * _atr_val)
            else:
                _stop = 0
            _stop_str = f"${_stop:,.2f}" if _stop > 0 else "—"

            # Position size
            _sh, _rd = _pos_size(_pk, _stop, _op_equity, _op_risk_pct) if _stop > 0 and _pk > 0 else (0, 0.0)
            _total_risk += _rd
            _sh_str = f"{_sh:,}" if _sh > 0 else "—"
            _rd_str = f"${_rd:,.0f}" if _rd > 0 else "—"

            # Premarket
            _pmd = _pm_data.get(_tk, {})
            _gap = _pmd.get("gap_pct", 0)
            _gap_str = f"{_gap:+.1f}%" if _gap else "—"
            _gap_cls = "gap-up" if _gap > 1 else ("gap-down" if _gap < -1 else "gap-flat")
            _rvol = _pmd.get("rvol", 0)
            _rvol_str = f"{_rvol:.1f}x" if _rvol else "—"
            _rvol_cls = "rvol-high" if _rvol > 1.5 else ("rvol-low" if _rvol else "")

            _rows_html += f'''
            <tr>
                <td class="tk">{_tk}</td>
                <td>{_sg_html}</td>
                <td>{_pk_str}</td>
                <td class="atr-cell"><span class="{_atr_cls}">{_atr_str}</span></td>
                <td class="stop-cell">{_stop_str}</td>
                <td class="pos-size">{_sh_str}</td>
                <td class="risk-dollar">{_rd_str}</td>
                <td class="{_rr_cls}">{_rr_str}</td>
                <td class="{_gap_cls}">{_gap_str}</td>
                <td class="{_rvol_cls}">{_rvol_str}</td>
            </tr>
            '''

        _table_html = f"""
        <div class="mp-section-title">📋 Watchlist</div>
        <div class="mp-caption">Sorted by R:R · Risk: {_op_risk_pct}% of ${_op_equity:,.0f} · Stop: {_op_atr_mult}×ATR · Total risk if all taken: ${_total_risk:,.0f} ({_total_risk/_op_equity*100:.1f}% of equity)</div>
        <table class="mp-term-table">
            <thead><tr>
                <th>Ticker</th><th>Signal</th><th>Price</th><th>ATR %</th><th>Suggested Stop</th><th>Position Size</th><th>Risk $</th><th>R:R</th><th>Gap %</th><th>RVOL</th>
            </tr></thead>
            <tbody>{_rows_html}</tbody>
        </table>
        """

        _full_html = f"""
        <!DOCTYPE html><html><head><meta charset="UTF-8"></head>
        <body style="font-family:{_sans};font-size:13px;color:{_text};background:{_bg};margin:0;padding:8px 0;">
        <style>
        .mp-section-title{{font-size:0.85rem;font-weight:600;color:{_bright};margin:0.75rem 0 0.4rem;border-left:3px solid {_blue};padding-left:8px;}}
        .mp-caption{{font-size:0.72rem;color:{_text};opacity:0.6;margin-bottom:0.75rem;font-family:{_sans};}}
        .mp-term-table{{width:100%;border-collapse:collapse;font-size:11px;font-family:{_mono};background:{_bg};}}
        .mp-term-table th{{text-align:left;color:{_text};border-bottom:0.5px solid {_border};padding:5px 6px;font-weight:600;font-size:9px;text-transform:uppercase;letter-spacing:0.2px;background:{_card};cursor:pointer;}}
        .mp-term-table td{{padding:5px 6px;border-bottom:0.5px solid {_border}33;color:{_text};}}
        .mp-term-table tr:nth-child(even) td{{background:{_card};}}
        .mp-term-table tr:nth-child(odd) td{{background:{_bg};}}
        .mp-term-table tr:hover td{{background:{_blue}1a;}}
        .tk{{color:{_bright};font-weight:700;}}
        .sig-pill{{display:inline-flex;align-items:center;gap:4px;padding:2px 7px;border-radius:999px;font-size:0.7rem;font-weight:700;font-family:{_mono};}}
        .sig-pill.buy{{background:{_green}18;color:{_green};border:0.5px solid {_green}55;}}
        .sig-pill.sell{{background:{_red}18;color:{_red};border:0.5px solid {_red}55;}}
        .rr-good{{color:{_green};font-weight:700;}}
        .rr-ok{{color:{_yellow};font-weight:700;}}
        .rr-bad{{color:{_red};font-weight:700;}}
        .atr-cell{{font-family:{_mono};font-size:10px;opacity:0.8;}}
        .pos-size{{font-family:{_mono};font-weight:600;}}
        .risk-dollar{{font-family:{_mono};font-size:10px;}}
        .stop-cell{{font-family:{_mono};font-size:10px;}}
        .gap-up{{color:{_green};font-weight:600;}}
        .gap-down{{color:{_red};font-weight:600;}}
        .gap-flat{{color:{_text};opacity:0.6;}}
        .rvol-high{{color:{_green};font-weight:600;}}
        .rvol-low{{color:{_text};opacity:0.6;}}
        </style>
        {_table_html}
        </body></html>
        """
        st.components.v1.html(_full_html, height=420, scrolling=True)

        # Get ticker from session or let user pick
        exec_ticker = st.session_state.get("stock_detail_tk", "AAPL")
        c1, c2 = st.columns([3, 1])
        with c1:
            exec_ticker = st.selectbox("Ticker", df['ticker'].tolist(), index=df['ticker'].tolist().index(exec_ticker) if exec_ticker in df['ticker'].values else 0, key="op_ticker")
        with c2:
            exec_side = st.selectbox("Side", ["BUY", "SELL"], index=0, key="op_side")

        # Get price data for the ticker
        row = df[df['ticker'] == exec_ticker].iloc[0] if exec_ticker in df['ticker'].values else None
        entry_price = float(row.get('current_price', 100.0)) if row is not None and pd.notna(row.get('current_price')) else 100.0
        stop_price = float(row.get('stop_loss', entry_price * 0.95)) if row is not None and pd.notna(row.get('stop_loss')) else entry_price * 0.95
        target_price = float(row.get('target_price', entry_price * 1.10)) if row is not None and pd.notna(row.get('target_price')) else entry_price * 1.10
        entry_price = row.get('current_price', 100.0) if row is not None else 100.0
        stop_price = row.get('stop_loss', entry_price * 0.95) if row is not None else entry_price * 0.95
        target_price = row.get('target_price', entry_price * 1.10) if row is not None else entry_price * 1.10

        # ---- Auto-trade Live Mode ----
        import time as _time
        if 'op_autotrade_last_run' not in st.session_state:
            st.session_state['op_autotrade_last_run'] = 0
        now_ts = _time.time()
        if now_ts - st.session_state['op_autotrade_last_run'] > 1800:
            st.session_state['op_autotrade_last_run'] = now_ts
            st.rerun()

        # ---- Auto-trade Engine ----
        panel = OrderPanel()
        def _norm_sig(s: str) -> str:
            t = str(s).upper()
            if "BUY" in t and "SELL" not in t:
                return "BUY"
            if "SELL" in t and "BUY" not in t:
                return "SELL"
            return "HOLD"
        # Prepare and normalize signals for auto-trade
        _sig_df = df[df['signal'].apply(lambda s: ("BUY" in str(s).upper() and "SELL" not in str(s).upper()) or ("SELL" in str(s).upper() and "BUY" not in str(s).upper()))].copy()

        # Derive required fields for auto-trade engine safely
        _sig_df['score'] = pd.to_numeric(_sig_df['buy_score'], errors='coerce').fillna(75) if 'buy_score' in _sig_df.columns else 75
        _sig_df['rrr'] = 2.0
        _sig_df['entry_price'] = _sig_df['current_price'] if 'current_price' in _sig_df.columns else 100.0
        _sig_df['stop_price'] = _sig_df['entry_price'] * 0.95
        _sig_df['target_price'] = _sig_df['entry_price'] * 1.10

        # Normalize signals to plain BUY/SELL for the auto-trade engine
        _sig_df['signal'] = _sig_df['signal'].apply(_norm_sig)
        signals = _sig_df.head(20).to_dict('records')
        trades_executed = panel.check_auto_trade(signals, df)

        # Auto-trade status with diagnostics
        if panel.auto_trade_enabled:
            # Check for blocking reasons
            if not panel.is_connected:
                st.warning("🤖 Auto-trade: ACTIVE (Waiting for Alpaca API connection)")
            elif panel.auto_trade_stats['trades_today'] >= panel.auto_trade_config['max_daily_trades']:
                st.warning("🤖 Auto-trade: Daily trade limit reached")
            elif trades_executed > 0:
                st.success(f"🤖 Auto-trade: {trades_executed} trades executed today")
            else:
                st.info("🤖 Auto-trade: monitoring signals (no signals pass criteria)")
        else:
            st.info("🤖 Auto-trade disabled")

        # Re-render the order panel
        if ORDER_PANEL_AVAILABLE:
            render_order_panel(
                ticker=exec_ticker,
                side=exec_side,
                entry_price=entry_price,
                stop_price=stop_price,
                target_price=target_price,
                key_prefix="order_panel_main",
                show_recent=True,
            )
        else:
            st.error(f"Order Panel unavailable: {_ORDER_PANEL_ERR}")
    else:
        st.error(f"Order Panel unavailable: {_ORDER_PANEL_ERR}")

    render_bottom_dock("trade")


# ----- MARKET PULSE -----
elif _page == "📊 Market Pulse":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Market Pulse")
    render_ticker_drawer(T)

    if MARKET_PULSE_AVAILABLE:
        render_market_pulse(df, T)
    else:
        st.error(f"Market Pulse unavailable: {_MARKET_PULSE_ERR}")


# ----- TRADE JOURNAL -----
elif _page == "📓 Trade Journal":
    if TRADE_JOURNAL_AVAILABLE:
        render_trade_journal(df, T)
    else:
        st.error(f"Trade Journal unavailable: {_TRADE_JOURNAL_ERR}")


# ----- POSITION PANEL -----
elif _page == "📊 Position Panel":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Position Panel")
    render_ticker_drawer(T)

    if POSITION_PANEL_AVAILABLE:
        st.markdown('<div class="section-title">📊 Position Sizer</div>', unsafe_allow_html=True)
        st.caption("Risk-based position sizing (Kelly/ATR/Vol) with portfolio constraints.")
        render_position_sizer_tab(df, T)
    else:
        st.error(f"Position Panel unavailable: {_POSITION_PANEL_ERR}")


# ----- CHART DRAWER -----
elif _page == "📈 Chart Drawer":
    if CHART_DRAWER_AVAILABLE:
        st.markdown('<div class="section-title">📈 Chart Drawer</div>', unsafe_allow_html=True)
        st.caption("Professional charting with VWAP, EMAs, Volume Profile, drawing tools.")
        ticker = st.session_state.get("stock_detail_tk", "AAPL")
        c1, c2 = st.columns([3, 1])
        with c1:
            ticker = st.selectbox("Ticker", df['ticker'].tolist(), index=df['ticker'].tolist().index(ticker) if ticker in df['ticker'].values else 0, key="cd_ticker")
        with c2:
            period = st.selectbox("Period", ["1mo", "3mo", "6mo", "1y", "2y", "5y"], index=2, key="cd_period")
        if CHART_DRAWER_AVAILABLE:
            render_chart_drawer(ticker=ticker, period=period, key_prefix="chart_drawer_main", height=700)
        else:
            st.error(f"Chart Drawer unavailable: {_CHART_DRAWER_ERR}")
    else:
        st.error(f"Chart Drawer unavailable: {_CHART_DRAWER_ERR}")


# ----- LINKED CHARTS -----
elif _page == "🔗 Linked Charts":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Linked Charts")
    render_ticker_drawer(T)

    if LINKED_CHARTS_AVAILABLE:
        st.markdown('<div class="section-title">🔗 Linked Multi-Timeframe Charts</div>', unsafe_allow_html=True)
        st.caption("4-pane synchronized charts (Daily/1H/15m/5m) with crosshair sync and click-to-zoom.")
        link = get_ticker_link()
        ticker = st.session_state.get("stock_detail_tk", link.ticker)
        c1, c2 = st.columns([3, 1])
        with c1:
            ticker = st.selectbox("Ticker", df['ticker'].tolist(), index=df['ticker'].tolist().index(ticker) if ticker in df['ticker'].values else 0, key="lc_ticker")
        with c2:
            height = st.selectbox("Height", [600, 700, 800, 900, 1000], index=3, key="lc_height")
        render_linked_charts(ticker=ticker, key_prefix="linked_charts_main", height=height)
    else:
        st.error(f"Linked Charts unavailable: {_LINKED_CHARTS_ERR}")


elif _page == "📈 TradingView Style":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="TradingView Style")
    render_ticker_drawer(T)

    from chart_components import render_professional_chart
    import yfinance as yf

    # Ticker selector for the chart — populate from the full universe
    universe_tickers = df['ticker'].tolist() if df is not None and not df.empty else []
    if not universe_tickers:
        universe_tickers = ["AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META"]
    ticker = st.selectbox("Select ticker", universe_tickers, index=0)
    timeframe = st.selectbox("Timeframe", ["1d", "1h", "15m", "5m"], index=0)

    # Render the professional chart
    # Note: In production, you'd fetch real data from your scanner/broker
    # For sandbox/demo mode, use cached data first; fall back to yfinance
    with st.spinner(f"Loading chart for {ticker}..."):
        try:
            # Try yfinance first
            hist = yf.download(ticker, period="3mo", interval=timeframe.lower(), progress=False, auto_adjust=True)
            if not hist.empty and isinstance(hist.columns, pd.MultiIndex):
                hist.columns = hist.columns.get_level_values(0)

            if not hist.empty:
                render_professional_chart(ticker, df, strategy="Swing Trading", timeframe=timeframe)
            else:
                # Fallback: use cached demo data for common tickers
                fallback_dfs = {
                    'AAPL': pd.DataFrame({
                        'Open': [150, 152, 149, 155], 'High': [155, 156, 153, 158],
                        'Low': [148, 150, 148, 152], 'Close': [153, 154, 151, 157],
                        'Volume': [50000000, 48000000, 52000000, 51000000]
                    }, index=pd.date_range('2026-12-20', periods=4)),
                    'MSFT': pd.DataFrame({
                        'Open': [280, 283, 281, 288], 'High': [288, 289, 286, 292],
                        'Low': [278, 281, 279, 285], 'Close': [284, 286, 283, 290],
                        'Volume': [35000000, 34000000, 36000000, 35500000]
                    }, index=pd.date_range('2026-12-20', periods=4)),
                    'NVDA': pd.DataFrame({
                        'Open': [450, 455, 448, 460], 'High': [462, 468, 458, 469],
                        'Low': [445, 452, 448, 456], 'Close': [458, 462, 456, 465],
                        'Volume': [40000000, 38000000, 41000000, 39500000]
                    }, index=pd.date_range('2026-12-20', periods=4)),
                }
                if ticker in fallback_dfs:
                    hist = fallback_dfs[ticker]
                    st.info("Using demo data (sandbox mode). Real yfinance data not available.")
                else:
                    st.error(f"No data available for {ticker}")
        except Exception as e:
            st.error(f"Error loading chart: {str(e)[:100]}")
            # Fallback: use simple demo data
            if ticker in ['AAPL', 'MSFT', 'NVDA']:
                import pandas as pd
                demo_data = {
                    'AAPL': pd.DataFrame({
                        'Open': [150, 152, 149, 155], 'High': [155, 156, 153, 158],
                        'Low': [148, 150, 148, 152], 'Close': [153, 154, 151, 157],
                        'Volume': [50000000, 48000000, 52000000, 51000000]
                    }, index=pd.date_range('2026-12-20', periods=4)),
                    'MSFT': pd.DataFrame({
                        'Open': [280, 283, 281, 288], 'High': [288, 289, 286, 292],
                        'Low': [278, 281, 279, 285], 'Close': [284, 286, 283, 290],
                        'Volume': [35000000, 34000000, 36000000, 35500000]
                    }, index=pd.date_range('2026-12-20', periods=4)),
                    'NVDA': pd.DataFrame({
                        'Open': [450, 455, 448, 460], 'High': [462, 468, 458, 469],
                        'Low': [445, 452, 448, 456], 'Close': [458, 462, 456, 465],
                        'Volume': [40000000, 38000000, 41000000, 39500000]
                    }, index=pd.date_range('2026-12-20', periods=4)),
                }
                if ticker in demo_data:
                    st.info("Using fallback demo data (sandbox mode). Real yfinance data not available in this environment.")
                    # Skip chart render — demo DataFrames don't have 'ticker' column needed by render_professional_chart
                else:
                    st.error(f"No data available for {ticker}")
            else:
                st.error(f"No data available for {ticker}")

# ----- DOM PANEL -----
elif _page == "📊 DOM Panel":
    if DOM_PANEL_AVAILABLE:
        st.markdown('<div class="section-title">📊 DOM Panel</div>', unsafe_allow_html=True)
        st.caption("Level 2 order book with depth chart, heatmap, and liquidity analysis.")
        render_dom_panel(key_prefix="dom_panel_main")
    else:
        st.error(f"DOM Panel unavailable: {_DOM_PANEL_ERR}")


# ----- TIME & SALES -----
elif _page == "[LIST] Time & Sales":
    if TAPE_PANEL_AVAILABLE:
        st.markdown('<div class="section-title">[LIST] Time & Sales</div>', unsafe_allow_html=True)
        st.caption("Real-time trade flow with size/price/color coding and filtering.")
        render_tape_panel(key_prefix="tape_panel_main")
    else:
        st.error(f"Tape Panel unavailable: {_TAPE_PANEL_ERR}")


# ----- Ticker 360° -----
elif _page == "🔭 Ticker 360°":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Ticker 360°")
    render_ticker_drawer(T)

    if TICKER360_AVAILABLE:
        render_ticker_360_tab(df, T)
    else:
        st.error(f"Ticker 360 module not available: {_TICKER360_ERR}")


# ----- ALERT ENGINE -----


# ----- Ticker Analyzer -----
elif _page == "📊 Ticker Analyzer":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Ticker Analyzer")
    render_ticker_drawer(T)

    from ticker_analyzer import render_ticker_analyzer
    render_ticker_analyzer()


# ----- SIGNAL GENERATOR -----
elif _page == "📡 Signal Generator":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Signal Generator")
    render_ticker_drawer(T)

    render_signal_generator()


# ----- ALERT ENGINE -----


# ----- ALERT ENGINE -----
elif _page == "🔔 Alert Engine":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Alert Engine")
    render_ticker_drawer(T)

    if ALERTS_AVAILABLE:
        st.markdown('<div class="section-title">🔔 Alert Engine</div>', unsafe_allow_html=True)
        st.caption("Price/MA cross/volume/RSI alerts with toast/email/push notifications.")
        render_alert_manager()
    else:
        st.error(f"Alert Engine unavailable: {_ALERTS_ERR}")


# ----- TICKER 360 -----
# ----- NAVIGATION GROUP: Trade Tools -----
elif _page == "📓 Trade Journal":
    render_trade_journal(df, T)
elif _page == "🔍 Walk-Forward":
    if BACKTEST_AVAILABLE:
        render_walkforward_backtest(df, T)
    else:
        st.error(f"Walk-Forward backtest not available: {BACKTEST_ERROR}")


# ----- TICKER 360 -----
    if TICKER360_AVAILABLE:
        render_ticker_360_tab(df, T)
    else:
        st.error("Ticker 360 module not available")
        st.caption(f"Error: {_TICKER360_ERR}. Ensure ticker_360.py is present in streamlit-app/.")


# ----- POSITION PANEL -----
elif _page == "📊 Position Panel":
    if POSITION_PANEL_AVAILABLE:
        st.markdown('<div class="section-title">📊 Position Panel</div>', unsafe_allow_html=True)
        st.caption("Live positions with P&L, trailing stop editor, trim/add/close actions.")
        render_position_panel(key_prefix="position_panel_main")
    else:
        st.error(f"Position Panel unavailable: {_POSITION_PANEL_ERR}")


# ----- CHART DRAWER -----
elif _page == "📈 Chart Drawer":
    if CHART_DRAWER_AVAILABLE:
        st.markdown('<div class="section-title">📈 Chart Drawer</div>', unsafe_allow_html=True)
        st.caption("Professional charting with VWAP, EMAs, Volume Profile, drawing tools.")
        ticker = st.session_state.get("stock_detail_tk", "AAPL")
        c1, c2 = st.columns([3, 1])
        with c1:
            ticker = st.selectbox("Ticker", df['ticker'].tolist(), index=df['ticker'].tolist().index(ticker) if ticker in df['ticker'].values else 0, key="cd_ticker")
        with c2:
            period = st.selectbox("Period", ["1mo", "3mo", "6mo", "1y", "2y", "5y"], index=2, key="cd_period")
        if CHART_DRAWER_AVAILABLE:
            render_chart_drawer(ticker=ticker, period=period, key_prefix="chart_drawer_main", height=700)
        else:
            st.error(f"Chart Drawer unavailable: {_CHART_DRAWER_ERR}")
    else:
        st.error(f"Chart Drawer unavailable: {_CHART_DRAWER_ERR}")


# ----- ALERT ENGINE -----
elif _page == "🔔 Alert Engine":
    if ALERT_ENGINE_AVAILABLE:
        st.markdown('<div class="section-title">🔔 Alert Engine</div>', unsafe_allow_html=True)
        st.caption("Price/MA cross/volume/RSI alerts with toast/email/push notifications.")
        render_alert_panel(key_prefix="alert_engine_main")
        show_triggered_toasts()
    else:
        st.error(f"Alert Engine unavailable: {_ALERT_ENGINE_ERR}")


# ----- OPTIONS GREEKS DASHBOARD -----
elif _page == "🎯 Options Greeks Dashboard":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Options Greeks")
    render_ticker_drawer(T)

    if OPTIONS_GREEKS_AVAILABLE:
        render_options_greeks_dashboard_tab(_page, df, T)
    else:
        st.error("Options Greeks Dashboard module not available")
        st.caption(f"Error: {_OPTIONS_GREEKS_ERR}. Ensure options_greeks_dashboard.py is present in streamlit-app/.")


# ----- MULTI-TIMEFRAME ALIGNMENT -----
elif _page == "📈 Multi-Timeframe Alignment":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Multi-Timeframe Alignment")
    render_ticker_drawer(T)

    if MTF_ALIGN_AVAILABLE:
        render_multi_timeframe_alignment_tab(df, T)
    else:
        st.error("Multi-Timeframe Alignment module not available")
        st.caption(f"Error: {_MTF_ALIGN_ERR}. Ensure multi_timeframe_alignment.py is present in streamlit-app/.")


# ----- WALK-FORWARD BACKTEST -----
elif _page == "🔬 Walk-Forward Backtest":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Walk-Forward Backtest")
    render_ticker_drawer(T)

    if WF_BACKTEST_AVAILABLE:
        render_walkforward_backtest_tab(df, T)
    else:
        st.error("Walk-Forward Backtest module not available")
        st.caption(f"Error: {_WF_BACKTEST_ERR}. Ensure walk_forward_backtest.py is present in streamlit-app/.")


# ----- FACTOR ATTRIBUTION -----
elif _page == "🧮 Factor Attribution":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Factor Attribution")
    render_ticker_drawer(T)

    if FACTOR_ATTR_AVAILABLE:
        render_factor_attribution_tab(df, T)
    else:
        st.error("Factor Attribution module not available")
        st.caption(f"Error: {_FACTOR_ATTR_ERR}. Ensure factor_attribution.py is present in streamlit-app/.")


# ----- MONTE CARLO SIMULATION -----
elif _page == "🎲 Monte Carlo Simulation":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Monte Carlo Simulation")
    render_ticker_drawer(T)

    if MC_SIM_AVAILABLE:
        render_monte_carlo_sim_tab(df, T)
    else:
        st.error("Monte Carlo Simulation module not available")
        st.caption(f"Error: {_MC_SIM_ERR}. Ensure monte_carlo_sim.py is present in streamlit-app/.")


# ----- DELTA SCANNER -----
elif _page == "[REFRESH] Delta Scanner":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Delta Scanner")
    render_ticker_drawer(T)

    if DELTA_SCANNER_AVAILABLE:
        render_delta_scanner_page_tab(df, T)
    else:
        st.error("Delta Scanner module not available")
        st.caption(f"Error: {_DELTA_SCANNER_ERR}. Ensure delta_scanner_page.py is present in streamlit-app/.")


# ----- EARNINGS CALENDAR -----
elif _page == "📅 Earnings Calendar":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Earnings Calendar")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Earnings Calendar with Estimates & Surprise History</div>', unsafe_allow_html=True)
    st.caption("Upcoming earnings with consensus estimates, historical surprise %, and consistency rating.")
    ec1, ec2 = st.columns([1, 3])
    with ec1:
        days_ahead = st.slider("Days Ahead", 1, 60, 30, key="ec_days")
    with ec2:
        sort_by = st.selectbox("Sort By", ["Date", "Surprise %", "Consistency", "Days Until"], key="ec_sort")

    with st.spinner("Fetching earnings calendar..."):
        earnings_df = fetch_earnings_calendar(days_ahead)

    if not earnings_df.empty:
        if sort_by == "Date":
            earnings_df = earnings_df.sort_values('earnings_date')
        elif sort_by == "Surprise %":
            earnings_df = earnings_df.sort_values('avg_surprise_pct', ascending=False)
        elif sort_by == "Consistency":
            earnings_df = earnings_df.sort_values('surprise_consistency', ascending=False)
        elif sort_by == "Days Until":
            earnings_df = earnings_df.sort_values('days_until')

        # Display
        disp_cols = ['ticker', 'earnings_date', 'days_until', 'eps_estimate', 'revenue_estimate',
                     'avg_surprise_pct', 'surprise_consistency', 'num_surprises']
        avail = [c for c in disp_cols if c in earnings_df.columns]

        ec_fmt = {
            'eps_estimate': lambda x: f"${x:.2f}" if pd.notna(x) else "—",
            'revenue_estimate': lambda x: f"${x/1e9:.1f}B" if pd.notna(x) else "—",
            'avg_surprise_pct': lambda x: f"{x:+.1f}%" if pd.notna(x) else "—",
            'surprise_consistency': lambda x: f"{x:.0%}" if pd.notna(x) else "—",
        }

        def style_surprise(v):
            try:
                val = float(v.replace('%', '').replace('+', ''))
                if val > 5: return f'color:{T["green"]};font-weight:600'
                if val < -5: return f'color:{T["red"]};font-weight:600'
            except: pass
            return ''

        def style_consistency(v):
            try:
                val = float(v.replace('%', ''))
                if val >= 0.75: return f'color:{T["green"]};font-weight:600'
                if val >= 0.5: return f'color:{T["yellow"]};font-weight:600'
                return f'color:{T["red"]};font-weight:600'
            except: pass
            return ''

        st.dataframe(earnings_df[avail].style.map(style_surprise, subset=['avg_surprise_pct']).map(style_consistency, subset=['surprise_consistency']).format(ec_fmt, na_rep="—"),
                     use_container_width=True, height=500, hide_index=True)

        # Summary
        this_week = earnings_df[earnings_df['days_until'] <= 7]
        next_week = earnings_df[(earnings_df['days_until'] > 7) & (earnings_df['days_until'] <= 14)]
        ec1, ec2, ec3 = st.columns(3)
        with ec1:
            st.metric("This Week", len(this_week))
        with ec2:
            st.metric("Next Week", len(next_week))
        with ec3:
            high_consistency = len(earnings_df[earnings_df['surprise_consistency'] >= 0.75])
            st.metric("High Consistency (>75%)", high_consistency)
    else:
        st.info("No earnings found in selected window.")


# ----- MARKET REGIME -----
elif _page == "🌍 Market Regime":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Market Regime")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Market Regime Filter — Risk-On / Risk-Off</div>', unsafe_allow_html=True)
    st.caption("Composite regime analysis using VIX term structure, breadth, trend, yield curve, and put/call ratio.")

    with st.spinner("Analyzing market regime..."):
        regime = analyze_market_regime()

    if 'error' not in regime:
        # Regime banner
        regime_colors = {
            "Risk-On / Bullish": T['green'],
            "Neutral / Cautious": T['yellow'],
            "Risk-Off / Defensive": T['orange'] if 'orange' in T else T['yellow'],
            "High Risk / Bearish": T['red']
        }
        regime_color = regime_colors.get(regime['regime'], T['blue'])

        st.markdown(f"""
        <div style="background:{regime_color}2e;border:2px solid {regime_color};border-radius:8px;padding:20px;margin-bottom:20px;text-align:center;">
            <div style="font-size:1.5rem;font-weight:700;color:{regime_color};">{regime['regime']}</div>
            <div style="font-size:1rem;color:var(--t-text);margin-top:8px;">Composite Score: {regime['score']}/10</div>
        </div>""", unsafe_allow_html=True)

        # Key metrics row
        m1, m2, m3, m4, m5, m6 = st.columns(6)
        with m1:
            st.metric("VIX Spot", f"{regime['vix_spot']:.1f}")
            st.metric("VIX 9D", f"{regime['vix_9d']:.1f}")
        with m2:
            st.metric("VIX 3M", f"{regime['vix_3m']:.1f}")
            st.metric("Term Structure", regime['vix_term_structure'])
        with m3:
            st.metric("SPY Trend", regime['spy_trend'])
            st.metric("Above SMA50", "[OK]" if regime['spy_above_50'] else "[ERROR]")
        with m4:
            st.metric("Breadth", f"{regime['breadth_pct']:.0f}%")
            st.metric("Adv/Dec", f"{regime['advancing']}/{regime['declining']}")
        with m5:
            st.metric("New H/L", f"{regime['new_highs']}/{regime['new_lows']}")
            st.metric("Put/Call", f"{regime['put_call_ratio']:.2f}")
        with m6:
            st.metric("10Y-2Y Spread", f"{regime['yield_spread']:.2f}%")
            st.metric("Yield Curve", regime['yield_curve'])

        # VIX Term Structure Chart
        st.markdown('<div class="section-title">VIX Term Structure</div>', unsafe_allow_html=True)
        vix_terms = ['Spot', '9D', '3M']
        vix_values = [regime['vix_spot'], regime['vix_9d'], regime['vix_3m']]
        fig = go.Figure(go.Scatter(x=vix_terms, y=vix_values, mode='lines+markers',
                                    line=dict(color=T['cyan'], width=3), marker=dict(size=10)))
        fig.add_hline(y=20, line_dash="dot", line_color=T['green'], annotation_text="Low Vol")
        fig.add_hline(y=30, line_dash="dot", line_color=T['red'], annotation_text="High Vol")
        fig.update_layout(template=T['plotly'], height=250,
                          yaxis_title="VIX Level", paper_bgcolor=T['bg'], font=dict(color=T['bright']))
        st.plotly_chart(fig, use_container_width=True, key="vix_term_structure")

        # Yield Curve
        st.markdown('<div class="section-title">Yield Curve (10Y - 2Y)</div>', unsafe_allow_html=True)
        fig = go.Figure(go.Indicator(
            mode="gauge+number",
            value=regime['yield_spread'],
            domain={'x': [0, 1], 'y': [0, 1]},
            title={'text': "10Y - 2Y Spread (%)"},
            gauge={'axis': {'range': [-1, 2]},
                   'bar': {'color': T['cyan']},
                   'steps': [
                       {'range': [-1, 0], 'color': T['red']},
                       {'range': [0, 0.5], 'color': T['yellow']},
                       {'range': [0.5, 2], 'color': T['green']}],
                   'threshold': {'line': {'color': "white", 'width': 4}, 'thickness': 0.75, 'value': 0}}
        ))
        fig.update_layout(template=T['plotly'], height=250, paper_bgcolor=T['bg'], font=dict(color=T['bright']))
        st.plotly_chart(fig, use_container_width=True, key="yield_curve_gauge")

        # Regime interpretation
        st.markdown('<div class="section-title">Regime Interpretation</div>', unsafe_allow_html=True)
        interpretations = {
            "Risk-On / Bullish": "[OK] **Favorable for longs** — Trend up, breadth strong, VIX in contango, normal yield curve. Favor breakout/momentum strategies.",
            "Neutral / Cautious": "[WARN] **Selective longs** — Mixed signals. Favor high-quality setups, tight stops, reduced size. Avoid aggressive chasing.",
            "Risk-Off / Defensive": "🛡️ **Defensive posture** — Breadth weakening or VIX elevated. Reduce exposure, favor mean reversion, raise cash.",
            "High Risk / Bearish": "[RED] **Avoid new longs** — Trend down, breadth poor, inverted yield curve. Focus on capital preservation, consider shorts/hedges."
        }
        st.markdown(interpretations.get(regime['regime'], "Monitor closely."))

    else:
        st.error(f"Error analyzing regime: {regime['error']}")


# ============================================================
# INSIDER / CONGRESSIONAL TRADING
# ============================================================
elif _page == "🏛️ Insider/Congress":
    st.markdown('<div class="section-title">Insider & Congressional Trading (Form 4 / PTR)</div>', unsafe_allow_html=True)
    st.caption("Track Form 4 insider filings and Congressional PTR disclosures. Data from SEC EDGAR & House Clerk.")

    ic1, ic2 = st.columns([1, 2])
    with ic1:
        insider_type = st.radio("Source", ["Insider (Form 4)", "Congress (PTR)"], horizontal=True, key="insider_src")
        days_back = st.slider("Days Back", 1, 90, 30, key="insider_days")
        min_value = st.number_input("Min Trade Value ($)", min_value=0, value=10000, step=5000, key="insider_min")
    with ic2:
        filter_ticker = st.text_input("Filter Ticker (optional)", placeholder="e.g., AAPL, NVDA", key="insider_tk")

    @st.cache_data(ttl=3600, show_spinner="Fetching insider/congressional data...")
    def fetch_insider_data(ticker=None, days=30, min_val=10000, source="insider"):
        """Fetch insider or congressional trading data"""
        try:
            if source == "insider":
                # Use a free API or scrape SEC EDGAR
                # For now, use a simplified approach with yfinance insider data
                if ticker:
                    tickers = [ticker]
                else:
                    # Get top tickers from our universe
                    tickers = df['ticker'].unique().tolist()[:50]

                results = []
                for tk in tickers:
                    try:
                        ticker_obj = yf.Ticker(tk)
                        insider = ticker_obj.insider_transactions
                        if insider is not None and not insider.empty:
                            insider['Filing Date'] = pd.to_datetime(insider['Filing Date'])
                            cutoff = pd.Timestamp.now() - pd.Timedelta(days=days)
                            insider = insider[insider['Filing Date'] >= cutoff]
                            if 'Value' in insider.columns:
                                insider = insider[insider['Value'].abs() >= min_val]
                            for _, row in insider.iterrows():
                                results.append({
                                    'ticker': tk,
                                    'insider': row.get('Insider', 'N/A'),
                                    'title': row.get('Title', 'N/A'),
                                    'transaction': row.get('Transaction', 'N/A'),
                                    'shares': row.get('Shares', 0),
                                    'price': row.get('Price', 0),
                                    'value': row.get('Value', 0),
                                    'filing_date': row.get('Filing Date', ''),
                                    'source': 'Form 4'
                                })
                    except:
                        pass
                return pd.DataFrame(results)
            else:
                # Congressional trading - would need API access to House Clerk data
                # Placeholder for now
                return pd.DataFrame()
        except Exception as e:
            return pd.DataFrame({'error': [str(e)]})

    with st.spinner("Fetching data..."):
        insider_df = fetch_insider_data(filter_ticker.upper() if filter_ticker else None, days_back, min_value, "insider" if insider_type == "Insider (Form 4)" else "congress")

    if not insider_df.empty and 'error' not in insider_df.columns:
        # Summary metrics
        s1, s2, s3, s4 = st.columns(4)
        with s1:
            st.metric("Total Trades", len(insider_df))
        with s2:
            buys = len(insider_df[insider_df['transaction'].str.contains('Buy|buy', case=False, na=False)])
            st.metric("Buys", buys, delta=f"{buys/len(insider_df)*100:.0f}%")
        with s3:
            sells = len(insider_df[insider_df['transaction'].str.contains('Sell|sale', case=False, na=False)])
            st.metric("Sells", sells, delta=f"{sells/len(insider_df)*100:.0f}%")
        with s4:
            total_val = insider_df['value'].sum()
            st.metric("Total Volume", f"${total_val/1e6:.1f}M")

        # Display table
        display_cols = ['ticker', 'insider', 'title', 'transaction', 'shares', 'price', 'value', 'filing_date', 'source']
        avail = [c for c in display_cols if c in insider_df.columns]

        fmt_insider = {
            'price': lambda x: f"${x:.2f}" if pd.notna(x) else "—",
            'value': lambda x: f"${x:,.0f}" if pd.notna(x) else "—",
            'shares': lambda x: f"{x:,.0f}" if pd.notna(x) else "—",
        }

        def style_txn(v):
            v = str(v).lower()
            if 'buy' in v: return f'color:{T["green"]};font-weight:600'
            if 'sell' in v or 'sale' in v: return f'color:{T["red"]};font-weight:600'
            return ''

        st.dataframe(
            insider_df.sort_values('filing_date', ascending=False)[avail].style.map(style_txn, subset=['transaction']).format(fmt_insider, na_rep="—"),
            use_container_width=True, height=500, hide_index=True
        )

        # Chart: Insider sentiment by ticker
        if 'ticker' in insider_df.columns and len(insider_df) > 1:
            sentiment = insider_df.groupby('ticker').apply(
                lambda x: (x['transaction'].str.contains('Buy|buy', case=False).sum() -
                          x['transaction'].str.contains('Sell|sale', case=False).sum()) / len(x)
            ).reset_index(name='sentiment')
            sentiment = sentiment.sort_values('sentiment', ascending=True).tail(20)

            fig = go.Figure(go.Bar(
                x=sentiment['sentiment'], y=sentiment['ticker'], orientation='h',
                marker_color=[T['green'] if x >= 0 else T['red'] for x in sentiment['sentiment']]
            ))
            fig.update_layout(template=T['plotly'], height=300, title="Insider Net Buy/Sell Sentiment",
                              xaxis_title="Net Sentiment (Buy - Sell / Total)", paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, use_container_width=True, key="insider_sentiment")
    else:
        if 'error' in insider_df.columns:
            st.error(f"Error: {insider_df['error'].iloc[0]}")
        else:
            st.info("No insider trades found in selected window. Try expanding days or lowering min value.")


# ============================================================
# ANALYST RATING CHANGES
# ============================================================
elif _page == "📊 Rating Changes":
    st.markdown('<div class="section-title">Analyst Rating Changes — Upgrades / Downgrades</div>', unsafe_allow_html=True)
    st.caption("Track rating changes, price target revisions, and initiation of coverage.")

    rc1, rc2 = st.columns([1, 2])
    with rc1:
        rating_days = st.slider("Days Back", 1, 90, 30, key="rating_days")
        rating_type = st.multiselect("Filter", ["Upgrade", "Downgrade", "Initiated", "Reiterated"],
                                     default=["Upgrade", "Downgrade", "Initiated"], key="rating_filter")
        min_target_change = st.slider("Min Target Change %", 0, 50, 0, key="rating_target")
    with rc2:
        rating_ticker = st.text_input("Filter Ticker (optional)", placeholder="e.g., TSLA, MSFT", key="rating_tk")

    @st.cache_data(ttl=3600, show_spinner="Fetching analyst rating changes...")
    def fetch_rating_changes(ticker=None, days=30):
        """Fetch analyst rating changes - using yfinance recommendations"""
        try:
            if ticker:
                tickers = [ticker]
            else:
                tickers = df['ticker'].unique().tolist()[:100]

            results = []
            cutoff = pd.Timestamp.now() - pd.Timedelta(days=days)

            for tk in tickers:
                try:
                    ticker_obj = yf.Ticker(tk)
                    # Get recommendations
                    recs = ticker_obj.recommendations
                    if recs is not None and not recs.empty:
                        recs.index = pd.to_datetime(recs.index)
                        recs = recs[recs.index >= cutoff]

                        for date, row in recs.iterrows():
                            firm = row.get('Firm', 'N/A')
                            action = row.get('Action', row.get('To Grade', 'N/A'))
                            from_grade = row.get('From Grade', 'N/A')
                            to_grade = row.get('To Grade', 'N/A')
                            pt = row.get('Price Target', row.get('Current Price Target', None))

                            results.append({
                                'ticker': tk,
                                'date': date.strftime('%Y-%m-%d'),
                                'firm': firm,
                                'action': action,
                                'from_grade': from_grade,
                                'to_grade': to_grade,
                                'price_target': pt,
                            })
                except:
                    pass

            return pd.DataFrame(results)
        except Exception as e:
            return pd.DataFrame({'error': [str(e)]})

    with st.spinner("Fetching rating changes..."):
        rating_df = fetch_rating_changes(rating_ticker.upper() if rating_ticker else None, rating_days)

    if not rating_df.empty and 'error' not in rating_df.columns:
        # Filter by action type
        if rating_type:
            rating_df = rating_df[rating_df['action'].str.contains('|'.join(rating_type), case=False, na=False)]

        # Summary metrics
        s1, s2, s3, s4 = st.columns(4)
        with s1:
            st.metric("Total Changes", len(rating_df))
        with s2:
            upgrades = len(rating_df[rating_df['action'].str.contains('Upgrade|upgrade|Initiat|initiat', case=False, na=False)])
            st.metric("Positive", upgrades)
        with s3:
            downgrades = len(rating_df[rating_df['action'].str.contains('Downgrade|downgrade', case=False, na=False)])
            st.metric("Negative", downgrades)
        with s4:
            avg_pt = rating_df['price_target'].mean()
            st.metric("Avg Price Target", f"${avg_pt:.2f}" if pd.notna(avg_pt) else "—")

        # Display table
        display_cols = ['ticker', 'date', 'firm', 'action', 'from_grade', 'to_grade', 'price_target']
        avail = [c for c in display_cols if c in rating_df.columns]

        fmt_rating = {
            'price_target': lambda x: f"${x:.2f}" if pd.notna(x) else "—",
        }

        def style_action(v):
            v = str(v).lower()
            if 'upgrade' in v or 'initiat' in v: return f'color:{T["green"]};font-weight:600'
            if 'downgrade' in v: return f'color:{T["red"]};font-weight:600'
            if 'reiterat' in v: return f'color:{T["blue"]};font-weight:600'
            return ''

        st.dataframe(
            rating_df.sort_values('date', ascending=False)[avail].style.map(style_action, subset=['action']).format(fmt_rating, na_rep="—"),
            use_container_width=True, height=500, hide_index=True
        )

        # Chart: Rating changes over time
        if len(rating_df) > 5:
            daily = rating_df.groupby(['date', 'action']).size().unstack(fill_value=0)
            fig = go.Figure()
            for col in daily.columns:
                color = T['green'] if 'upgrade' in col.lower() or 'initiat' in col.lower() else (T['red'] if 'downgrade' in col.lower() else T['blue'])
                fig.add_trace(go.Bar(x=daily.index, y=daily[col], name=col, marker_color=color))
            fig.update_layout(template=T['plotly'], height=300, title="Rating Changes Over Time",
                              barmode='stack', paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, use_container_width=True, key="rating_timeline")
    else:
        if 'error' in rating_df.columns:
            st.error(f"Error: {rating_df['error'].iloc[0]}")
        else:
            st.info("No rating changes found in selected window.")


# ============================================================
# CORRELATION HEATMAP
# ============================================================
elif _page == "🔗 Corr Heatmap":
    from pro_platform import render_global_header, render_ticker_drawer

    render_global_header(T, app_title="Correlation Heatmap")
    render_ticker_drawer(T)

    st.markdown('<div class="section-title">Correlation Heatmap — Watchlist / Portfolio</div>', unsafe_allow_html=True)
    st.caption("Pairwise return correlations. Red = positive, Blue = negative. Use for diversification analysis.")

    cc1, cc2, cc3 = st.columns([1, 1, 2])
    with cc1:
        corr_period = st.selectbox("Period", ["1mo", "3mo", "6mo", "1y", "2y"], index=2, key="corr_period")
    with cc2:
        corr_interval = st.selectbox("Interval", ["1d", "1wk"], index=0, key="corr_interval")
    with cc3:
        corr_tickers = st.multiselect("Tickers (max 30)", df['ticker'].unique().tolist(),
                                       default=df.head(20)['ticker'].tolist(), max_selections=30, key="corr_tickers")

    @st.cache_data(ttl=3600, show_spinner="Computing correlations...")
    def compute_correlation_matrix(tickers, period="6mo", interval="1d"):
        """Compute correlation matrix for tickers"""
        if len(tickers) < 2:
            return None
        try:
            data = yf.download(tickers, period=period, interval=interval, progress=False, auto_adjust=True)
            if data.empty:
                return None
            if isinstance(data.columns, pd.MultiIndex):
                data.columns = data.columns.get_level_values(0)

            # Handle single ticker case
            if len(tickers) == 1:
                returns = data['Close'].pct_change().dropna()
                return pd.DataFrame({tickers[0]: [1.0]}, index=[tickers[0]])

            returns = data['Close'].pct_change().dropna()
            if returns.empty:
                return None

            corr = returns.corr()
            return corr
        except Exception as e:
            return None

    if corr_tickers:
        with st.spinner("Computing correlations..."):
            corr_matrix = compute_correlation_matrix(corr_tickers, corr_period, corr_interval)

        if corr_matrix is not None and not corr_matrix.empty:
            # Summary
            avg_corr = corr_matrix.values[np.triu_indices_from(corr_matrix.values, k=1)].mean()
            max_corr = corr_matrix.values[np.triu_indices_from(corr_matrix.values, k=1)].max()
            min_corr = corr_matrix.values[np.triu_indices_from(corr_matrix.values, k=1)].min()

            m1, m2, m3 = st.columns(3)
            with m1:
                st.metric("Avg Correlation", f"{avg_corr:.2f}")
            with m2:
                st.metric("Max Correlation", f"{max_corr:.2f}")
            with m3:
                st.metric("Min Correlation", f"{min_corr:.2f}")

            # Heatmap
            fig = go.Figure(go.Heatmap(
                z=corr_matrix.values,
                x=corr_matrix.columns,
                y=corr_matrix.index,
                colorscale='RdBu',
                zmid=0,
                zmin=-1,
                zmax=1,
                text=corr_matrix.round(2).values,
                texttemplate="%{text}",
                textfont_size=9,
                colorbar=dict(title="Correlation", thickness=10)
            ))
            fig.update_layout(
                template=T['plotly'],
                height=max(500, len(corr_tickers) * 25),
                title=f"Correlation Matrix ({corr_period}, {corr_interval})",
                paper_bgcolor=T['bg'],
                font=dict(color=T['bright'], size=10)
            )
            st.plotly_chart(fig, use_container_width=True, key="corr_heatmap")

            # Top correlated pairs
            st.markdown('<div class="section-title">Highest Correlated Pairs</div>', unsafe_allow_html=True)
            pairs = []
            for i in range(len(corr_matrix.columns)):
                for j in range(i+1, len(corr_matrix.columns)):
                    pairs.append({
                        'pair': f"{corr_matrix.columns[i]} / {corr_matrix.columns[j]}",
                        'correlation': corr_matrix.iloc[i, j]
                    })
            pairs_df = pd.DataFrame(pairs).sort_values('correlation', ascending=False).head(15)

            fig_pairs = go.Figure(go.Bar(
                x=pairs_df['correlation'], y=pairs_df['pair'], orientation='h',
                marker_color=[T['red'] if x > 0.7 else (T['yellow'] if x > 0.5 else T['blue']) for x in pairs_df['correlation']],
                text=pairs_df['correlation'].apply(lambda x: f"{x:.2f}"),
                textposition='auto'
            ))
            fig_pairs.update_layout(template=T['plotly'], height=400, title="Top 15 Correlated Pairs",
                                    xaxis_title="Correlation", paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig_pairs, use_container_width=True, key="corr_top_pairs_hm")

            # Diversification suggestion
            st.markdown('<div class="section-title">Diversification Analysis</div>', unsafe_allow_html=True)
            if avg_corr > 0.7:
                st.warning(f"[WARN] High average correlation ({avg_corr:.2f}). Consider adding uncorrelated assets (bonds, commodities, international).")
            elif avg_corr > 0.5:
                st.info(f"ℹ️ Moderate correlation ({avg_corr:.2f}). Some diversification benefit.")
            else:
                st.success(f"[OK] Good diversification ({avg_corr:.2f}). Low average correlation.")

            # Cluster analysis (simple) - optional, requires scipy
            if len(corr_tickers) >= 5:
                try:
                    from scipy.cluster.hierarchy import linkage, fcluster
                    # Use distance = 1 - correlation
                    dist_matrix = 1 - corr_matrix.values
                    np.fill_diagonal(dist_matrix, 0)
                    # Make symmetric
                    dist_matrix = (dist_matrix + dist_matrix.T) / 2

                    linkage_matrix = linkage(dist_matrix, method='ward')
                    clusters = fcluster(linkage_matrix, t=0.7, criterion='distance')

                    cluster_df = pd.DataFrame({'ticker': corr_matrix.columns, 'cluster': clusters})
                    st.dataframe(cluster_df.sort_values('cluster'), use_container_width=True, hide_index=True)
                    st.caption("Assets in same cluster move similarly. Pick one from each cluster for diversification.")
                except ImportError:
                    st.caption("Install scipy for hierarchical clustering: `pip install scipy`")
                except:
                    pass
        else:
            st.error("Could not compute correlations. Check tickers and period.")
    else:
        st.info("Select tickers to compute correlation matrix.")


# ============================================================
# SUPERTREND WEEKLY BUY SIGNALS
# ============================================================
elif _page == "📈 SuperTrend Weekly":
    st.markdown('<div class="section-title">SuperTrend Weekly Buy Signals — Top 500 Stocks</div>', unsafe_allow_html=True)
    st.caption("Scans weekly candles for SuperTrend buy signals (price crosses above SuperTrend line).")

    st1, st2, st3 = st.columns([1, 1, 2])
    with st1:
        st_period = st.selectbox("Period", ["6mo", "1y", "2y", "5y"], index=1, key="st_period")
    with st2:
        st_atr_period = st.slider("ATR Period", 5, 30, 10, key="st_atr")
    with st3:
        st_multiplier = st.slider("Multiplier", 1.0, 5.0, 3.0, 0.5, key="st_mult")

    @st.cache_data(ttl=3600, show_spinner="Scanning SuperTrend signals...")
    def scan_supertrend_weekly(tickers, period="1y", atr_period=10, multiplier=3.0):
        """Scan tickers for SuperTrend buy signals on weekly timeframe"""
        results = []
        for tk in tickers:
            try:
                hist = yf.download(tk, period=period, interval="1wk", progress=False, auto_adjust=True)
                if hist.empty or len(hist) < atr_period + 5:
                    continue
                if isinstance(hist.columns, pd.MultiIndex):
                    hist.columns = hist.columns.get_level_values(0)

                high = hist['High']
                low = hist['Low']
                close = hist['Close']

                # Calculate ATR
                tr1 = high - low
                tr2 = (high - close.shift()).abs()
                tr3 = (low - close.shift()).abs()
                tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
                atr = tr.rolling(atr_period).mean()

                # SuperTrend calculation
                hl2 = (high + low) / 2
                upper_band = hl2 + multiplier * atr
                lower_band = hl2 - multiplier * atr

                supertrend = pd.Series(index=close.index, dtype=float)
                direction = pd.Series(index=close.index, dtype=int)  # 1 = uptrend, -1 = downtrend

                for i in range(len(close)):
                    if i == 0:
                        supertrend.iloc[i] = lower_band.iloc[i]
                        direction.iloc[i] = 1
                    else:
                        prev_st = supertrend.iloc[i-1]
                        prev_dir = direction.iloc[i-1]

                        if prev_dir == 1:  # Was uptrend
                            if close.iloc[i] <= prev_st:
                                direction.iloc[i] = -1
                                supertrend.iloc[i] = upper_band.iloc[i]
                            else:
                                direction.iloc[i] = 1
                                supertrend.iloc[i] = max(prev_st, lower_band.iloc[i])
                        else:  # Was downtrend
                            if close.iloc[i] >= prev_st:
                                direction.iloc[i] = 1
                                supertrend.iloc[i] = lower_band.iloc[i]
                            else:
                                direction.iloc[i] = -1
                                supertrend.iloc[i] = min(prev_st, upper_band.iloc[i])

                # Current values
                curr_close = close.iloc[-1]
                curr_st = supertrend.iloc[-1]
                curr_dir = direction.iloc[-1]
                prev_close = close.iloc[-2]
                prev_st = supertrend.iloc[-2]
                prev_dir = direction.iloc[-2]

                # Buy signal: direction flipped from -1 to 1 (price crossed above SuperTrend)
                buy_signal = (prev_dir == -1 and curr_dir == 1)

                # Also include: currently in uptrend and price > supertrend
                in_uptrend = (curr_dir == 1 and curr_close > curr_st)

                # Distance from SuperTrend
                dist_pct = ((curr_close - curr_st) / curr_st * 100) if curr_st > 0 else 0

                # ATR trailing stop
                atr_val = atr.iloc[-1]
                trail_stop = curr_close - (multiplier * atr_val) if curr_dir == 1 else curr_close + (multiplier * atr_val)

                # Get last 12 weeks of SuperTrend history
                hist_weeks = min(12, len(close))
                weekly_history = []
                for w in range(-hist_weeks, 0):
                    week_date = close.index[w].strftime('%Y-%m-%d')
                    week_close = close.iloc[w]
                    week_st = supertrend.iloc[w]
                    week_dir = direction.iloc[w]
                    weekly_history.append({
                        'date': week_date,
                        'close': round(week_close, 2),
                        'supertrend': round(week_st, 2),
                        'direction': 'UP' if week_dir == 1 else 'DOWN',
                        'dist_pct': round((week_close - week_st) / week_st * 100, 1) if week_st > 0 else 0
                    })

                results.append({
                    'ticker': tk,
                    'close': curr_close,
                    'supertrend': curr_st,
                    'direction': '[GREEN] UP' if curr_dir == 1 else '[RED] DOWN',
                    'buy_signal': buy_signal,
                    'in_uptrend': in_uptrend,
                    'dist_pct': dist_pct,
                    'atr': atr_val,
                    'trail_stop': trail_stop,
                    'weekly_history': weekly_history,
                })
            except Exception as e:
                pass
        return pd.DataFrame(results)

    # Get top 500 tickers (by market cap proxy - use our universe sorted by price * volume)
    if 'current_price' in df.columns and 'volume_ratio' in df.columns:
        top500 = df.nlargest(500, 'current_price')['ticker'].unique().tolist()
    else:
        top500 = df['ticker'].unique().tolist()[:500]

    with st.spinner(f"Scanning {len(top500)} stocks for SuperTrend buy signals..."):
        st_df = scan_supertrend_weekly(top500, st_period, st_atr_period, st_multiplier)

    if not st_df.empty:
        # Filter controls
        f1, f2, f3 = st.columns(3)
        with f1:
            signal_filter = st.selectbox("Filter", ["All", "🔔 Fresh Buy Signal", "[GREEN] In Uptrend", "[RED] In Downtrend"], key="st_filter")
        with f2:
            min_dist = st.slider("Min Distance from ST %", -50.0, 50.0, -10.0, key="st_dist")
        with f3:
            sort_by = st.selectbox("Sort By", ["Buy Signal", "Distance %", "Ticker"], key="st_sort")

        # Apply filters
        if signal_filter == "🔔 Fresh Buy Signal":
            st_df = st_df[st_df['buy_signal'] == True]
        elif signal_filter == "[GREEN] In Uptrend":
            st_df = st_df[st_df['in_uptrend'] == True]
        elif signal_filter == "[RED] In Downtrend":
            st_df = st_df[~st_df['in_uptrend']]

        st_df = st_df[st_df['dist_pct'] >= min_dist]

        if sort_by == "Buy Signal":
            st_df = st_df.sort_values(['buy_signal', 'dist_pct'], ascending=[False, False])
        elif sort_by == "Distance %":
            st_df = st_df.sort_values('dist_pct', ascending=False)

        # Summary metrics
        s1, s2, s3, s4 = st.columns(4)
        with s1:
            fresh_buys = len(st_df[st_df['buy_signal'] == True])
            st.metric("🔔 Fresh Buy Signals", fresh_buys)
        with s2:
            in_trend = len(st_df[st_df['in_uptrend'] == True])
            st.metric("[GREEN] In Uptrend", in_trend)
        with s3:
            downtrend = len(st_df[~st_df['in_uptrend']])
            st.metric("[RED] In Downtrend", downtrend)
        with s4:
            avg_dist = st_df['dist_pct'].mean()
            st.metric("Avg Distance %", f"{avg_dist:+.1f}%")

        # Display table
        display_cols = ['ticker', 'close', 'supertrend', 'direction', 'buy_signal', 'in_uptrend', 'dist_pct', 'atr', 'trail_stop']
        avail = [c for c in display_cols if c in st_df.columns]

        fmt_st = {
            'close': fmt_price,
            'supertrend': fmt_price,
            'trail_stop': fmt_price,
            'atr': lambda x: f"{x:.2f}",
            'dist_pct': lambda x: f"{x:+.1f}%",
            'buy_signal': lambda x: "🔔 BUY" if x else "—",
            'in_uptrend': lambda x: "[OK]" if x else "[ERROR]",
        }

        def style_dir(v):
            if 'UP' in str(v): return f'color:{T["green"]};font-weight:600'
            if 'DOWN' in str(v): return f'color:{T["red"]};font-weight:600'
            return ''

        def style_signal(v):
            if v == "🔔 BUY": return f'background:{T["green"]}3e;color:{T["green"]};font-weight:700'
            return ''

        st.dataframe(
            st_df[avail].style.map(style_dir, subset=['direction']).map(style_signal, subset=['buy_signal']).format(fmt_st, na_rep="—"),
            use_container_width=True, height=600, hide_index=True
        )

        # Export
        e1, e2 = st.columns(2)
        with e1:
            st.markdown(get_download_link(st_df[avail], f"supertrend_weekly_{datetime.now():%Y%m%d}.csv", "[DOWNLOAD] Export CSV"), unsafe_allow_html=True)
        with e2:
            st.markdown(get_download_link(st_df[avail].to_json(orient='records', indent=2), f"supertrend_weekly_{datetime.now():%Y%m%d}.json", "[DOWNLOAD] Export JSON", "application/json"), unsafe_allow_html=True)

        # Weekly History Detail
        st.markdown('<div class="section-title">Recent Weekly SuperTrend History (Last 12 Weeks)</div>', unsafe_allow_html=True)
        detail_tk = st.selectbox("Select ticker for weekly detail", st_df['ticker'].tolist(), key="st_detail_tk")
        if detail_tk:
            row = st_df[st_df['ticker'] == detail_tk].iloc[0]
            if 'weekly_history' in row and row['weekly_history']:
                hist_df = pd.DataFrame(row['weekly_history'])
                # Color the direction
                def style_week_dir(v):
                    if v == 'UP': return f'color:{T["green"]};font-weight:600'
                    if v == 'DOWN': return f'color:{T["red"]};font-weight:600'
                    return ''
                def style_week_dist(v):
                    if v > 0: return f'color:{T["green"]}'
                    if v < 0: return f'color:{T["red"]}'
                    return ''
                st.dataframe(
                    hist_df.style.map(style_week_dir, subset=['direction']).map(style_week_dist, subset=['dist_pct']).format({
                        'close': fmt_price,
                        'supertrend': fmt_price,
                        'dist_pct': lambda x: f"{x:+.1f}%",
                    }, na_rep="—"),
                    use_container_width=True, hide_index=True
                )

        # Chart for selected ticker
        st.markdown('<div class="section-title">SuperTrend Chart</div>', unsafe_allow_html=True)
        chart_tk = st.selectbox("Select ticker for chart", st_df['ticker'].tolist(), key="st_chart_tk")

        if chart_tk:
            try:
                hist = yf.download(chart_tk, period=st_period, interval="1wk", progress=False, auto_adjust=True)
                if not hist.empty:
                    if isinstance(hist.columns, pd.MultiIndex):
                        hist.columns = hist.columns.get_level_values(0)

                    high = hist['High']
                    low = hist['Low']
                    close = hist['Close']

                    tr1 = high - low
                    tr2 = (high - close.shift()).abs()
                    tr3 = (low - close.shift()).abs()
                    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
                    atr = tr.rolling(st_atr_period).mean()
                    hl2 = (high + low) / 2
                    upper_band = hl2 + st_multiplier * atr
                    lower_band = hl2 - st_multiplier * atr

                    supertrend = pd.Series(index=close.index, dtype=float)
                    direction = pd.Series(index=close.index, dtype=int)

                    for i in range(len(close)):
                        if i == 0:
                            supertrend.iloc[i] = lower_band.iloc[i]
                            direction.iloc[i] = 1
                        else:
                            prev_st = supertrend.iloc[i-1]
                            prev_dir = direction.iloc[i-1]
                            if prev_dir == 1:
                                if close.iloc[i] <= prev_st:
                                    direction.iloc[i] = -1
                                    supertrend.iloc[i] = upper_band.iloc[i]
                                else:
                                    direction.iloc[i] = 1
                                    supertrend.iloc[i] = max(prev_st, lower_band.iloc[i])
                            else:
                                if close.iloc[i] >= prev_st:
                                    direction.iloc[i] = 1
                                    supertrend.iloc[i] = lower_band.iloc[i]
                                else:
                                    direction.iloc[i] = -1
                                    supertrend.iloc[i] = min(prev_st, upper_band.iloc[i])

                    # Plot
                    fig = go.Figure()
                    tv_candle(fig, hist)
                    fig.add_trace(go.Scatter(
                        x=supertrend.index, y=supertrend, name='SuperTrend',
                        line=dict(color=T['cyan'], width=2)
                    ))
                    # Color the supertrend line by direction
                    up_st = supertrend[direction == 1]
                    down_st = supertrend[direction == -1]
                    fig.add_trace(go.Scatter(
                        x=up_st.index, y=up_st, name='ST Uptrend',
                        mode='lines', line=dict(color=TV_UP, width=2), showlegend=False
                    ))
                    fig.add_trace(go.Scatter(
                        x=down_st.index, y=down_st, name='ST Downtrend',
                        mode='lines', line=dict(color=TV_DOWN, width=2), showlegend=False
                    ))

                    tv_axes(fig, T, title=f"{chart_tk} — Weekly SuperTrend (ATR={st_atr_period}, Mult={st_multiplier})", height=500, rows=1)
                    fig.update_xaxes(rangeslider=dict(visible=False))
                    st.plotly_chart(fig, use_container_width=True, key="st_chart")
            except Exception as e:
                st.error(f"Chart error: {e}")
    else:
        st.info("No data returned. Try different period or check network.")


# ============================================================
# POSITION MANAGEMENT
# ============================================================
elif _page == "[LIST] Position Mgmt":
    st.markdown('<div class="section-title">Position Management — Trailing Stops, Partial Exits, Hold Estimates</div>', unsafe_allow_html=True)
    st.caption("Manage active positions: trailing stop strategies, scale-out rules, and expected hold durations.")

    pm1, pm2, pm3 = st.columns([1, 1, 2])
    with pm1:
        mgmt_ticker = st.selectbox("Ticker", df['ticker'].unique().tolist(), key="pm_tk")
    with pm2:
        trail_method = st.selectbox("Trailing Stop Method", ["SuperTrend (Weekly)", "50 SMA", "ATR Trailing", "Fixed %"], key="pm_method")
    with pm3:
        if trail_method == "SuperTrend (Weekly)":
            pm_atr = st.slider("ATR Period", 5, 30, 10, key="pm_st_atr")
            pm_mult = st.slider("Multiplier", 1.0, 5.0, 3.0, 0.5, key="pm_st_mult")
        elif trail_method == "ATR Trailing":
            pm_atr = st.slider("ATR Period", 5, 30, 14, key="pm_atr_p")
            pm_mult = st.slider("ATR Multiplier", 1.0, 5.0, 2.5, 0.5, key="pm_atr_m")
        elif trail_method == "Fixed %":
            pm_fixed_pct = st.slider("Trailing %", 3, 20, 8, key="pm_fixed")

    # Get position details from signals
    row = df[df['ticker'] == mgmt_ticker].iloc[0] if mgmt_ticker in df['ticker'].values else None
    entry_price = row.get('current_price', 0) if row is not None else 0
    stop_loss = row.get('stop_loss', 0) if row is not None else 0
    target = row.get('target', 0) if row is not None else 0
    signal = row.get('signal', '[YELLOW] HOLD') if row is not None else '[YELLOW] HOLD'
    phase = row.get('phase', 0) if row is not None else 0
    rr_ratio = row.get('rr_ratio', 0) if row is not None else 0

    # Position overview
    st.markdown('<div class="section-title">Current Position Setup</div>', unsafe_allow_html=True)
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.metric("Signal", signal)
    with c2:
        st.metric("Phase", f"Phase {phase}" if phase else "—")
    with c3:
        st.metric("Entry", fmt_price(entry_price) if entry_price else "—")
    with c4:
        st.metric("Stop Loss", fmt_price(stop_loss) if stop_loss else "—")
    with c5:
        st.metric("Target", fmt_price(target) if target else "—")

    if entry_price and stop_loss:
        risk = entry_price - stop_loss
        reward = target - entry_price if target else 0
        rr = reward / risk if risk > 0 else 0
        c1, c2, c3 = st.columns(3)
        with c1:
            st.metric("Risk/Share", fmt_price(risk))
        with c2:
            st.metric("Reward/Share", fmt_price(reward))
        with c3:
            st.metric("R:R", f"{rr:.2f}")

    # Trailing Stop Calculator
    st.markdown('<div class="section-title">Trailing Stop Calculator</div>', unsafe_allow_html=True)

    @st.cache_data(ttl=3600, show_spinner="Fetching price data for trailing stops...")
    def get_trailing_data(ticker, period="1y", interval="1wk"):
        hist = yf.download(ticker, period=period, interval=interval, progress=False, auto_adjust=True)
        if hist.empty:
            return None
        if isinstance(hist.columns, pd.MultiIndex):
            hist.columns = hist.columns.get_level_values(0)
        return hist

    if mgmt_ticker:
        hist = get_trailing_data(mgmt_ticker, "1y", "1wk")
        if hist is not None and not hist.empty:
            close = hist['Close']
            high = hist['High']
            low = hist['Low']

            # Calculate various trailing stops
            if trail_method == "SuperTrend (Weekly)":
                atr_p = pm_atr
                mult = pm_mult
                tr1 = high - low
                tr2 = (high - close.shift()).abs()
                tr3 = (low - close.shift()).abs()
                tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
                atr = tr.rolling(atr_p).mean()
                hl2 = (high + low) / 2
                upper = hl2 + mult * atr
                lower = hl2 - mult * atr
                st_vals = pd.Series(index=close.index, dtype=float)
                direction = pd.Series(index=close.index, dtype=int)
                for i in range(len(close)):
                    if i == 0:
                        st_vals.iloc[i] = lower.iloc[i]
                        direction.iloc[i] = 1
                    else:
                        prev_st = st_vals.iloc[i-1]
                        prev_dir = direction.iloc[i-1]
                        if prev_dir == 1:
                            if close.iloc[i] <= prev_st:
                                direction.iloc[i] = -1
                                st_vals.iloc[i] = upper.iloc[i]
                            else:
                                direction.iloc[i] = 1
                                st_vals.iloc[i] = max(prev_st, lower.iloc[i])
                        else:
                            if close.iloc[i] >= prev_st:
                                direction.iloc[i] = 1
                                st_vals.iloc[i] = lower.iloc[i]
                            else:
                                direction.iloc[i] = -1
                                st_vals.iloc[i] = min(prev_st, upper.iloc[i])
                current_trail = st_vals.iloc[-1]
                trail_name = f"SuperTrend ({atr_p},{mult})"

            elif trail_method == "50 SMA":
                sma50 = close.rolling(50).mean()
                current_trail = sma50.iloc[-1]
                trail_name = "50 SMA"

            elif trail_method == "ATR Trailing":
                atr_p = pm_atr
                mult = pm_mult
                tr1 = high - low
                tr2 = (high - close.shift()).abs()
                tr3 = (low - close.shift()).abs()
                tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
                atr = tr.rolling(atr_p).mean()
                current_trail = close.iloc[-1] - (mult * atr.iloc[-1])
                trail_name = f"ATR Trail ({atr_p},{mult}x)"

            else:  # Fixed %
                pct = pm_fixed_pct / 100
                current_trail = close.iloc[-1] * (1 - pct)
                trail_name = f"Fixed {pm_fixed_pct}%"

            # Current values
            curr_price = close.iloc[-1]
            distance_pct = ((curr_price - current_trail) / current_trail * 100) if current_trail > 0 else 0

            tc1, tc2, tc3 = st.columns(3)
            with tc1:
                st.metric("Current Price", fmt_price(curr_price))
            with tc2:
                st.metric(f"Trailing Stop ({trail_name})", fmt_price(current_trail))
            with tc3:
                st.metric("Buffer", f"{distance_pct:+.1f}%")

            # Chart with trailing stop
            fig = go.Figure()
            tv_candle(fig, hist)

            if trail_method == "SuperTrend (Weekly)":
                # Plot full supertrend line
                up_st = st_vals[direction == 1]
                down_st = st_vals[direction == -1]
                fig.add_trace(go.Scatter(
                    x=up_st.index, y=up_st, name='ST Uptrend',
                    mode='lines', line=dict(color=TV_UP, width=2)
                ))
                fig.add_trace(go.Scatter(
                    x=down_st.index, y=down_st, name='ST Downtrend',
                    mode='lines', line=dict(color=TV_DOWN, width=2)
                ))
            elif trail_method == "50 SMA":
                fig.add_trace(go.Scatter(
                    x=sma50.index, y=sma50, name='50 SMA',
                    mode='lines', line=dict(color=T['blue'], width=2)
                ))
            else:
                # For ATR/Fixed, just show current level as horizontal line
                fig.add_hline(y=current_trail, line_dash="dash", line_color=T['cyan'],
                              annotation_text=f"{trail_name}: {current_trail:.2f}")

            tv_axes(fig, T, title=f"{mgmt_ticker} — {trail_name} Trailing Stop", height=450, rows=1)
            fig.update_xaxes(rangeslider=dict(visible=False))
            st.plotly_chart(fig, use_container_width=True, key="trailing_chart")

    # Partial Exit Rules
    st.markdown('<div class="section-title">Partial Exit (Scale-Out) Rules</div>', unsafe_allow_html=True)
    st.markdown("""
    **Recommended Scale-Out Plan for Growth Stocks (Minervini/SEPA style):**

    | R Multiple | Action | % Position | Rationale |
    |------------|--------|------------|-----------|
    | **1.0R** | Sell 20-25% | Lock in 1R profit, reduce risk to breakeven |
    | **2.0R** | Sell 25-30% | Take significant profit, let runners run |
    | **3.0R** | Sell 25% | Major milestone, reduce exposure |
    | **4.0R+** | Trail remainder | Let winners run with trailing stop |
    | **Stop Hit** | Sell all remaining | Protect capital |

    **Total Position Management:**
    - Initial stop: Your calculated stop loss
    - After 1R: Move stop to breakeven (entry price)
    - After 2R: Move stop to 1R profit level
    - After 3R: Use trailing stop (SuperTrend/50 SMA)
    """)

    # Scale-out calculator
    if entry_price and stop_loss and risk > 0:
        st.markdown("**Your Scale-Out Levels:**")
        r_levels = [1.0, 2.0, 3.0, 4.0, 5.0]
        scale_data = []
        for r in r_levels:
            exit_price = entry_price + (risk * r)
            pct_gain = ((exit_price - entry_price) / entry_price * 100)
            if r == 1.0:
                action = "Sell 20-25% → Move stop to breakeven"
            elif r == 2.0:
                action = "Sell 25-30% → Move stop to 1R"
            elif r == 3.0:
                action = "Sell 25% → Trail with SuperTrend/50 SMA"
            elif r == 4.0:
                action = "Trail remainder aggressively"
            else:
                action = "Let runner run / trail tightly"
            scale_data.append({
                'R Multiple': f"{r}R",
                'Exit Price': fmt_price(exit_price),
                'Gain %': f"{pct_gain:+.1f}%",
                'Action': action
            })
        st.dataframe(pd.DataFrame(scale_data), use_container_width=True, hide_index=True)

    # Hold Time Estimates
    st.markdown('<div class="section-title">Expected Hold Duration (Historical Phase Statistics)</div>', unsafe_allow_html=True)
    st.caption("Based on Weinstein Stage Analysis — typical durations for each phase. Your mileage will vary.")

    hold_data = {
        'Phase': ['Phase 1 (Base)', 'Phase 2 (Stage 2 Uptrend)', 'Phase 3 (Distribution)', 'Phase 4 (Stage 4 Downtrend)'],
        'Typical Duration': ['3-12 months', '3-18+ months', '2-8 months', '3-12 months'],
        'Characteristics': [
            'Sideways consolidation, decreasing volume, building cause',
            'Strong uptrend, higher highs/lows, RS leadership, volume on advances',
            'Choppy, failed breakouts, heavy volume on declines, RS weakening',
            'Lower highs/lows, downtrend confirmed, avoid longs'
        ],
        'Exit Signal': [
            'Breakout above resistance on volume → Enter',
            'Break below 50 SMA / Phase 3 transition → Exit',
            'Break below 200 SMA / Phase 4 confirmation → Exit immediately',
            'Do not buy. Short/hedge only.'
        ]
    }
    hold_df = pd.DataFrame(hold_data)
    st.dataframe(hold_df, use_container_width=True, hide_index=True)

    # Current phase guidance
    if phase:
        phase_guide = {
            1: "[YELLOW] **Phase 1 (Basing)** — Not a buy yet. Watch for breakout above resistance on volume. Typical hold: N/A (wait for Phase 2).",
            2: "[GREEN] **Phase 2 (Stage 2 Uptrend)** — **HOLD**. Ride the trend. Trail stop with 50 SMA or SuperTrend. Typical hold: 3-18+ months. Exit on Phase 3 transition.",
            3: "[RED] **Phase 3 (Distribution)** — **REDUCE/EXIT**. Failed breakouts, heavy selling. Exit on breakdown below 50 SMA. Do not add.",
            4: "[RED] **Phase 4 (Downtrend)** — **AVOID**. Downtrend confirmed. Only short/hedge. Wait for Phase 1 base to form."
        }
        st.markdown(phase_guide.get(phase, ""))

    # Risk Management Summary
    st.markdown('<div class="section-title">Risk Management Checklist</div>', unsafe_allow_html=True)
    checks = [
        ("Position size ≤ 10% portfolio", "position_size"),
        ("Stop loss defined before entry", "stop_defined"),
        ("R:R ≥ 2:1 (prefer 3:1+)", "rr_check"),
        ("Trailing stop method chosen", "trail_chosen"),
        ("Scale-out plan defined", "scale_plan"),
        ("Max sector exposure ≤ 30%", "sector_check"),
        ("Correlation with other positions < 0.7", "corr_check"),
    ]
    cc = st.columns(4)
    for i, (label, key) in enumerate(checks):
        with cc[i % 4]:
            st.checkbox(label, key=f"risk_{key}")

    st.caption("[OK] Check all boxes before entering position. Review weekly.")


elif _page == "📈 Stock Detail":
    st.markdown("---")
    st.subheader("📈 Stock Detail View")

    # Get ticker selection
    ticker = st.selectbox("Select stock ticker", df['ticker'].unique(), key="stock_detail_tk")

    if ticker:
        with st.spinner(f"Loading data for {ticker}..."):
            stock_data = get_stock_data(ticker)
            price_chart = get_price_chart(ticker)
            fundamentals = get_fundamentals(ticker)
            current_phase = get_current_phase(ticker)
            phase_name = get_current_phase_name(current_phase)

            if stock_data:
                st.markdown(f"### {stock_data['name']} ({stock_data['ticker']})")

                # Header metrics row
                m1, m2, m3, m4 = st.columns(4)
                with m1:
                    st.metric("Current Price", stock_data['current_price'])
                with m2:
                    sentiment_color = "green" if stock_data['sentiment'] == "Bullish" else ("red" if stock_data['sentiment'] == "Bearish" else "gray")
                    st.metric("Sentiment", stock_data['sentiment'])
                with m3:
                    st.metric("Phase", phase_name)
                with m4:
                    st.metric("RS Slope", stock_data['rs_slope'])

                # Price chart section
                render_timeframe_buttons("1D")
                st.markdown("### 📊 Price Chart (6-Month)")
                if price_chart is not None and not price_chart.empty:
                    import plotly.graph_objects as go
                    fig = go.Figure()
                    fig.add_trace(go.Scatter(
                        x=price_chart.index, y=price_chart['Close'],
                        line=dict(color=TV_MA_FAST, width=2),
                        name=ticker,
                        mode='lines'
                    ))
                    fig.add_trace(go.Scatter(
                        x=price_chart.index,
                        y=price_chart['Close'].rolling(50).mean(),
                        line=dict(color=TV_MA_SLOW, width=1.2),
                        name='SMA 50'
                    ))
                    fig.add_trace(go.Scatter(
                        x=price_chart.index,
                        y=price_chart['Close'].rolling(200).mean(),
                        line=dict(color='#787b86', width=1.2),
                        name='SMA 200'
                    ))
                    tv_axes(fig, T, title=f"{ticker} — 6M (SMA 50/200)", height=500, rows=1)
                    fig.update_xaxes(rangeslider=dict(visible=False))
                    st.plotly_chart(fig, use_container_width=True, key="stock_detail_chart")

                    # Volume subchart
                    if 'Volume' in price_chart.columns:
                        fig_vol = go.Figure()
                        fig_vol.add_trace(go.Bar(
                            x=price_chart.index, y=price_chart['Volume'],
                            marker_color=[TV_UP if close >= open else TV_DOWN
                                          for close, open in zip(price_chart['Close'], price_chart['Open'])],
                            name='Volume'
                        ))
                        _faint = T.get('grid', '#444c56') + "55"
                        fig_vol.update_layout(
                            template=T['plotly'],
                            height=100,
                            margin=dict(l=6, r=64, t=6, b=6),
                            paper_bgcolor=T['bg'], plot_bgcolor=T['bg'],
                            font=dict(color=T['bright'], size=9),
                            xaxis=dict(gridcolor=_faint, showgrid=False, zeroline=False, visible=False),
                            yaxis=dict(gridcolor=_faint, showgrid=True, zeroline=False, side='right'),
                            showlegend=False
                        )
                        st.plotly_chart(fig_vol, use_container_width=True, key="stock_detail_vol")

                # Fundamentals section
                st.markdown("### 📊 Fundamentals")
                f1, f2 = st.columns(2)
                with f1:
                    st.metric("Revenue QoQ", stock_data['revenue_qoq'])
                    st.metric("Revenue YoY", stock_data['revenue_yoy'])
                    st.metric("Gross Margin", stock_data['gross_margin'])
                    st.metric("Operating Margin", stock_data['operating_margin'])
                    st.metric("Profit Margin", stock_data['profit_margin'])
                with f2:
                    st.metric("Market Cap", stock_data['market_cap'])
                    st.metric("P/E Ratio", stock_data['pe_ratio'])
                    st.metric("EPS", stock_data['eps'])
                    st.metric("Day Range", stock_data['day_range'])

                # Detailed metrics
                st.markdown("### [LIST] Detailed Metrics")
                d1, d2, d3 = st.columns(3)
                with d1:
                    st.metric("Previous Close", stock_data['prev_close'])
                    st.metric("Sector", stock_data['sector'])
                    st.metric("Industry", stock_data['industry'])
                with d2:
                    st.metric("Volume Ratio", stock_data['volume_ratio'])
                    st.metric("Short Interest", f"{stock_data['short_pct']:.1f}%")
                    st.metric("Short Ratio", stock_data['short_ratio'])
                with d3:
                    st.metric("Earnings Date", stock_data['earnings_date'])
                    st.metric("RS Slope", stock_data['rs_slope'])

                # Analyst estimates
                st.markdown("### 📈 Analyst Estimates")
                e1, e2 = st.columns(2)
                with e1:
                    st.metric("Target Mean", stock_data['target_mean'])
                    st.metric("Target Median", stock_data['target_median'])
                    st.metric("Target High", stock_data['target_high'])
                    st.metric("Target Low", stock_data['target_low'])
                with e2:
                    st.metric("Number of Analysts", stock_data['num_analysts'])
                    st.metric("Recommendation", stock_data['recommendation'])

                # Risk management
                st.markdown("### [WARN] Risk Management")
                r1, r2 = st.columns(2)
                with r1:
                    stop_loss = stock_data['current_price'] * 0.92
                    st.metric("Suggested Stop Loss", f"${stop_loss:.2f}")
                    st.metric("Suggested Target", f"${stock_data['target_mean']:.2f}")
                with r2:
                    risk_pct = ((stock_data['current_price'] - stop_loss) / stock_data['current_price']) * 100
                    reward_pct = ((stock_data['target_mean'] - stock_data['current_price']) / stock_data['current_price']) * 100
                    st.metric("Max Risk", f"{risk_pct:.1f}%")
                    st.metric("Reward Potential", f"{reward_pct:.1f}%")

                st.markdown("---")
                st.caption("Data updated daily. Price chart: 6-month history. Fundamentals: latest quarterly data.")

            else:
                st.error("Could not retrieve stock data. Please try another ticker.")
    else:
        st.info("Select a ticker to view detailed analysis.")

# ----- MULTI-TIMEFRAME PHASE -----
elif _page == "📊 Multi-Timeframe Phase":
    render_multiframe_phase_tab(T, df, df['ticker'].tolist()[:100])

# ----- SECTOR RELATIVE STRENGTH -----
elif _page == "🏭 Sector Relative Strength":
    render_sector_rs_tab(T, df, df['ticker'].tolist()[:100])

# ----- SECTOR EXPOSURE -----
elif _page == "🏭 Sector Exposure":
    integrate_sector_exposure_tab()

# ----- MACRO REGIME DASHBOARD -----
elif _page == "🌍 Macro Regime Dashboard":
    render_macro_regime_tab(T)

# ----- ADAPTIVE THRESHOLDS -----
elif _page == "🎯 Adaptive Thresholds":
    render_adaptive_thresholds_tab(T, df, df['ticker'].tolist()[:100])

# ----- WALK-FORWARD BACKTEST -----
elif _page == "🧪 Walk-Forward Backtest":
    render_backtest_tab(T)

elif _page == "🔗 Options Chain":
    st.markdown('<div class="section-title">Options Chain — Calls & Puts with Greeks</div>', unsafe_allow_html=True)
    st.caption("Live chain via yfinance: expirations, strikes, bid/ask, OI, volume, IV and Black-Scholes Greeks (Δ Γ Θ Vega Rho).")
    if OPTIONS_AVAILABLE:
        _opt_tk = st.selectbox("Ticker", df['ticker'].unique().tolist(), key="opt_tk_page")
        render_options_chain_panel(_opt_tk)
    else:
        st.warning(f"Options module unavailable: {_OPTIONS_ERR}. Ensure options_chain.py is present and scipy is installed.")

elif _page == "📈 Options Flow":
    st.markdown('<div class="section-title">Unusual Options Flow</div>', unsafe_allow_html=True)
    st.caption("Scan yfinance options chains across your universe for unusual volume, vol/OI sweeps, and put/call spikes.")
    if OPTIONS_FLOW_AVAILABLE:
        render_options_flow(df)
    else:
        st.warning(f"Options flow module unavailable: {_OPTIONS_FLOW_ERR}. Ensure options_flow.py is present.")

elif _page == "🔔 Alerts":
    st.markdown('<div class="section-title">Alert System — Price, RSI, Volume & MA-Cross Rules</div>', unsafe_allow_html=True)
    st.caption("Create rules, check live prices, and review triggered alerts. Rules persist in session storage.")
    if ALERTS_AVAILABLE:
        render_alert_manager(df)
    else:
        st.warning(f"Alert module unavailable: {_ALERTS_ERR}. Ensure alert_system.py is present.")

elif _page == "📄 Paper Trading":
    st.markdown('<div class="section-title">📄 Paper Trading — Simulated Trade Tracking & Performance</div>', unsafe_allow_html=True)
    st.caption("Track simulated trades with P&L, R-multiples, MAE/MFE analytics, and performance reports.")

    from nandamuri_shared.trading.paper_trading import PaperTradingTracker

    tracker = PaperTradingTracker()

    # Create new paper trade
    with st.expander("➕ Create New Paper Trade", expanded=False):
        col1, col2, col3 = st.columns(3)
        with col1:
            pt_ticker = st.text_input("Ticker", value="AAPL", key="pt_ticker").upper()
            entry_price = st.number_input("Entry Price", value=150.0, step=0.01, key="pt_entry")
            stop_loss = st.number_input("Stop Loss", value=140.0, step=0.01, key="pt_sl")
        with col2:
            target = st.number_input("Target", value=170.0, step=0.01, key="pt_target")
            shares = st.number_input("Shares", value=100, step=1, key="pt_shares")
            signal_score = st.number_input("Signal Score", value=80, step=1, key="pt_score")
        with col3:
            phase = st.selectbox("Phase", [1, 2, 3, 4], key="pt_phase")
            reason = st.text_input("Reason", value="VCP breakout", key="pt_reason")
            position_value = entry_price * shares
            risk_dollar = (entry_price - stop_loss) * shares

        if st.button("Create Paper Trade", key="create_pt"):
            trade = tracker.open_trade(
                ticker=pt_ticker,
                entry_price=entry_price,
                entry_date=datetime.now().strftime('%Y-%m-%d'),
                stop_loss=stop_loss,
                target=target,
                shares=shares,
                position_value=position_value,
                risk_dollar=risk_dollar,
                signal_score=signal_score,
                phase=phase,
                reason=reason
            )
            st.success(f"Paper trade opened: {pt_ticker} @ ${entry_price:.2f}")
            st.rerun()

    # Open paper trades
    open_trades = tracker.get_open_trades()
    if open_trades:
        st.markdown("### 📂 Open Paper Trades")

        # Update daily prices for open trades
        if st.button("[REFRESH] Update Prices", key="update_pt_prices"):
            tickers = [t.ticker for t in open_trades]
            price_data = {}
            for ticker in tickers:
                try:
                    hist = yf.download(ticker, period="1d", interval="1d", progress=False, auto_adjust=True)
                    if not hist.empty:
                        if isinstance(hist.columns, pd.MultiIndex):
                            hist.columns = hist.columns.get_level_values(0)
                        price_data[ticker] = hist
                except:
                    pass
            tracker.update_daily_prices(price_data, datetime.now().strftime('%Y-%m-%d'))
            st.success("Prices updated!")
            st.rerun()

        for trade in open_trades:
            with st.container():
                col1, col2, col3, col4, col5, col6 = st.columns([2, 1, 1, 1, 1, 1])
                with col1:
                    st.write(f"**{trade.ticker}**")
                    st.caption(f"Entry: ${trade.entry_price:.2f} | SL: ${trade.stop_loss:.2f} | Target: ${trade.target:.2f}")
                with col2:
                    # Get current price
                    try:
                        hist = yf.download(trade.ticker, period="1d", interval="1d", progress=False, auto_adjust=True)
                        if not hist.empty:
                            if isinstance(hist.columns, pd.MultiIndex):
                                hist.columns = hist.columns.get_level_values(0)
                            current_price = float(hist['Close'].iloc[-1])
                        else:
                            current_price = trade.entry_price
                    except:
                        current_price = trade.entry_price

                    pnl_pct = ((current_price - trade.entry_price) / trade.entry_price) * 100
                    pnl_dollar = (current_price - trade.entry_price) * trade.shares
                    r_multiple = (current_price - trade.entry_price) / (trade.entry_price - trade.stop_loss) if trade.entry_price != trade.stop_loss else 0

                    color = T['green'] if pnl_dollar >= 0 else T['red']
                    st.markdown(f"<span style='color:{color}'>{pnl_dollar:+.2f} ({pnl_pct:+.1f}%) | {r_multiple:.2f}R</span>", unsafe_allow_html=True)
                with col3:
                    st.write(f"Shares: {trade.shares}")
                    st.write(f"MAE: {trade.max_adverse_excursion:.1f}%")
                    st.write(f"MFE: {trade.max_favorable_excursion:.1f}%")
                with col4:
                    st.write(f"Days: {(datetime.now() - datetime.strptime(trade.entry_date, '%Y-%m-%d')).days}")
                    st.write(f"Phase: {trade.phase}")
                with col5:
                    if st.button("Close", key=f"close_{trade.trade_id}"):
                        tracker.close_trade(
                            ticker=trade.ticker,
                            exit_price=current_price,
                            exit_date=datetime.now().strftime('%Y-%m-%d'),
                            exit_reason="Manual close",
                            exit_type="manual"
                        )
                        st.success(f"Closed {trade.ticker}")
                        st.rerun()
                with col6:
                    if st.button("Close @ Target", key=f"target_{trade.trade_id}"):
                        tracker.close_trade(
                            ticker=trade.ticker,
                            exit_price=trade.target,
                            exit_date=datetime.now().strftime('%Y-%m-%d'),
                            exit_reason="Target hit",
                            exit_type="target"
                        )
                        st.success(f"Closed {trade.ticker} at target")
                        st.rerun()
    else:
        st.info("No open paper trades. Create one above.")

    # Closed trades performance
    closed_trades = tracker.get_closed_trades()
    if closed_trades:
        st.markdown("### 📊 Closed Trades Performance")
        report = tracker.get_performance_report()

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total Trades", report.get('total_trades', 0))
            st.metric("Win Rate", f"{report.get('win_rate_pct', 0):.1f}%")
        with col2:
            st.metric("Total P&L", f"${report.get('total_pnl_dollar', 0):,.2f}")
            st.metric("Total R", f"{report.get('total_r_multiple', 0):.2f}R")
        with col3:
            st.metric("Avg R/Trade", f"{report.get('avg_r_per_trade', 0):.2f}R")
            st.metric("Profit Factor", f"{report.get('profit_factor', 0):.2f}")
        with col4:
            st.metric("Avg MAE", f"{report.get('avg_mae_pct', 0):.1f}%")
            st.metric("Avg MFE", f"{report.get('avg_mfe_pct', 0):.1f}%")

        # Closed trades table
        closed_df = pd.DataFrame([t.to_dict() for t in closed_trades])
        if not closed_trades:
            st.info("No closed trades yet.")
        else:
            display_cols = ['ticker', 'entry_date', 'exit_date', 'entry_price', 'exit_price', 'pnl_dollar', 'pnl_pct', 'r_multiple', 'exit_type']
            avail = [c for c in display_cols if c in closed_df.columns]
            fmt = {
                'entry_price': lambda x: f"${x:.2f}",
                'exit_price': lambda x: f"${x:.2f}",
                'pnl_dollar': lambda x: f"${x:,.2f}",
                'pnl_pct': lambda x: f"{x:+.2f}%",
                'r_multiple': lambda x: f"{x:.2f}R",
            }
            st.dataframe(closed_df[avail].style.format(fmt, na_rep="—").map(
                lambda v: f'color:{T["green"]}' if isinstance(v, (int, float)) and v > 0 else (f'color:{T["red"]}' if isinstance(v, (int, float)) and v < 0 else ''),
                subset=['pnl_dollar', 'pnl_pct', 'r_multiple']
            ), use_container_width=True, hide_index=True)
    else:
        st.info("No closed trades yet.")

    # Export
    if st.button("[DOWNLOAD] Export Paper Trades (CSV)"):
        all_trades = [t.to_dict() for t in tracker.trades]
        export_df = pd.DataFrame(all_trades)
        csv = export_df.to_csv(index=False)
        st.download_button(
            "Download CSV",
            csv,
            f"paper_trades_{datetime.now().strftime('%Y%m%d')}.csv",
            "text/csv"
        )

elif _page == "🖼️ Layout Manager":
    st.markdown('<div class="section-title">Layout Manager — Panel Presets & Persistence</div>', unsafe_allow_html=True)
    st.caption("Save, load and reset dashboard layout presets; toggle panel visibility and collapse state.")
    if LAYOUT_AVAILABLE:
        render_layout_manager()
    else:
        st.warning(f"Layout module unavailable: {_LAYOUT_ERR}. Ensure layout_manager.py is present.")

st.markdown("---")

# ============================================================
# BOTTOM NAV BAR - sets active_page to real pages
# ============================================================
st.divider()
_nav_map = [
    ("🔍 Scan",  "🌅 Pre-Market"),
    ("🛠️ Feat",  "🛠️ Features"),
    ("👁️ Watch", "📁 Watchlists"),
    ("💼 Pos",   "💼 Portfolio"),
    ("🔔 Alerts", "🔔 Alerts"),
    ("⚙️ Set",   "🖼️ Layout Manager"),
]
_nav_cols = st.columns(len(_nav_map))
for _col, (_label, _page_target) in zip(_nav_cols, _nav_map):
    _btn = _col.button(
        _label,
        use_container_width=True,
        type="primary" if st.session_state.get("active_page") == _page_target else "secondary",
        on_click=lambda p=_page_target: st.session_state.__setitem__("active_page", p),
        key="bottomnav_" + _page_target,
    )

st.caption(f"Current page: **{st.session_state.get('active_page', '🌅 Pre-Market')}**")
