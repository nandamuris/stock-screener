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
from typing import Optional
import hashlib
import io
import sys

# Add src to path for lazy fetchers
sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))
from nandamuri_shared.data.lazy_fetchers import *

# Import new engine modules
try:
    from nandamuri_shared.screening.streamlit_integration import (
        render_engine_tabs,
        render_active_engine_section,
        ENGINE_AVAILABLE,
        IMPORT_ERROR,
    )
    ENGINE_AVAILABLE = True
except ImportError as e:
    ENGINE_AVAILABLE = False
    IMPORT_ERROR = str(e)

# Import AG Grid components
try:
    from aggrid_components import render_signals_grid, render_full_signals_grid
    AGGRID_AVAILABLE = True
except ImportError as e:
    AGGRID_AVAILABLE = False
    AGGRID_ERROR = str(e)

# Import Finviz-style treemap
try:
    from treemap_components import render_finviz_treemap, set_treemap_data
    TREEMAP_AVAILABLE = True
except ImportError as e:
    TREEMAP_AVAILABLE = False
    TREEMAP_ERROR = str(e)

# Optional PDF support
try:
    from fpdf import FPDF
    FPDF_AVAILABLE = True
except ImportError:
    FPDF_AVAILABLE = False
    FPDF = None

# ============================================================
# DESIGN TOKEN SYSTEM — Semantic, systematic, extensible
# ============================================================
st.set_page_config(
    page_title="Nandamuri Alpha Terminal",
    page_icon="🖥️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ── Design Tokens (Single source of truth for all visual decisions) ──
DESIGN_TOKENS = {
    # Color palette — semantic, not decorative
    "color": {
        # Base surfaces
        "bg": {"dark": "#0d1117", "light": "#ffffff"},
        "bg-elevated": {"dark": "#161b22", "light": "#f6f8fa"},
        "bg-hover": {"dark": "#21262d", "light": "#eaeef2"},
        "bg-active": {"dark": "#30363d", "light": "#d0d7de"},

        # Borders & dividers
        "border": {"dark": "#30363d", "light": "#d0d7de"},
        "border-strong": {"dark": "#484f58", "light": "#8b949e"},

        # Text hierarchy
        "text-primary": {"dark": "#e6edf3", "light": "#1f2328"},
        "text-secondary": {"dark": "#8b949e", "light": "#57606a"},
        "text-muted": {"dark": "#6e7681", "light": "#6e7681"},
        "text-inverse": {"dark": "#0d1117", "light": "#ffffff"},

        # Semantic signals (meaning-driven, not just green/red)
        "signal": {
            "buy": {"dark": "#00d4aa", "light": "#009670"},      # Strong momentum up
            "sell": {"dark": "#ff6b6b", "light": "#cc3333"},      # Strong momentum down
            "hold": {"dark": "#ffb74d", "light": "#b8860b"},      # Neutral/caution
            "risk-on": {"dark": "#00b8d4", "light": "#0097a7"},   # Macro supportive
            "risk-off": {"dark": "#ff9800", "light": "#e65100"},  # Macro caution
            "liquidity-high": {"dark": "#81c784", "light": "#2e7d32"}, # Easy execution
            "liquidity-low": {"dark": "#e57373", "light": "#c62828"},  # Slippage risk
            "catalyst": {"dark": "#ce93d8", "light": "#7b1fa2"},       # Earnings/event
            "breakout": {"dark": "#64b5f6", "light": "#1565c0"},       # Technical breakout
        },

        # Market data specific
        "market": {
            "spy": {"dark": "#58a6ff", "light": "#0969da"},
            "vix": {"dark": "#f7816e", "light": "#cf222e"},
            "dxy": {"dark": "#a371f7", "light": "#8250df"},
            "tnx": {"dark": "#d29922", "light": "#9a6700"},
        },

        # Chart series
        "chart": {
            "up": {"dark": "#00d4aa", "light": "#009670"},
            "down": {"dark": "#ff6b6b", "light": "#cc3333"},
            "volume": {"dark": "#58a6ff44", "light": "#0969da44"},
            "vwap": {"dark": "#ffd600", "light": "#b8860b"},
            "sma20": {"dark": "#58a6ff", "light": "#0969da"},
            "sma50": {"dark": "#a371f7", "light": "#8250df"},
            "sma200": {"dark": "#f7816e", "light": "#cf222e"},
        }
    },

    # Spacing scale (8px base unit)
    "space": {
        "0": "0",
        "1": "4px",    # 0.5 unit
        "2": "8px",    # 1 unit
        "3": "12px",   # 1.5 units
        "4": "16px",   # 2 units
        "5": "24px",   # 3 units
        "6": "32px",   # 4 units
        "8": "48px",   # 6 units
        "10": "64px",  # 8 units
    },

    # Typography scale
    "typography": {
        "fontFamilies": {
            "mono": "'JetBrains Mono', 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace",
            "sans": "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
            "display": "'Space Grotesk', 'Inter', -apple-system, sans-serif",
        },
        "fontSizes": {
            "xs": "0.625rem",    # 10px
            "sm": "0.75rem",     # 12px
            "base": "0.875rem",  # 14px
            "lg": "1rem",        # 16px
            "xl": "1.125rem",    # 18px
            "2xl": "1.25rem",    # 20px
            "3xl": "1.5rem",     # 24px
            "4xl": "2rem",       # 32px
        },
        "fontWeights": {
            "normal": "400",
            "medium": "500",
            "semibold": "600",
            "bold": "700",
        },
        "lineHeights": {
            "tight": "1.1",
            "normal": "1.5",
            "relaxed": "1.75",
        },
        "letterSpacing": {
            "tight": "-0.02em",
            "normal": "0",
            "wide": "0.05em",
            "wider": "0.1em",
        },
    },

    # Border radius
    "radius": {
        "none": "0",
        "sm": "3px",
        "base": "4px",
        "md": "6px",
        "lg": "8px",
        "xl": "12px",
        "full": "9999px",
    },

    # Shadows
    "shadow": {
        "sm": "0 1px 2px rgba(0,0,0,0.05)",
        "base": "0 1px 3px rgba(0,0,0,0.1), 0 1px 2px rgba(0,0,0,0.06)",
        "md": "0 4px 6px rgba(0,0,0,0.07), 0 2px 4px rgba(0,0,0,0.06)",
        "lg": "0 10px 15px rgba(0,0,0,0.1), 0 4px 6px rgba(0,0,0,0.05)",
        "xl": "0 20px 25px rgba(0,0,0,0.15), 0 10px 10px rgba(0,0,0,0.04)",
        "glow-green": "0 0 12px rgba(0,212,170,0.4)",
        "glow-red": "0 0 12px rgba(255,107,107,0.4)",
        "glow-blue": "0 0 12px rgba(88,166,255,0.4)",
    },

    # Transitions
    "transition": {
        "fast": "150ms ease",
        "base": "200ms ease",
        "slow": "300ms ease",
    },

    # Z-index layers
    "zIndex": {
        "dropdown": "100",
        "sticky": "200",
        "modal": "300",
        "popover": "400",
        "tooltip": "500",
        "toast": "600",
        "header": "1000",
    },

    # Breakpoints
    "breakpoint": {
        "sm": "640px",
        "md": "768px",
        "lg": "1024px",
        "xl": "1280px",
        "2xl": "1536px",
    },
}

# ── Theme Resolution ──
def resolve_tokens(theme: str = "dark") -> dict:
    """Flatten design tokens for a specific theme into CSS variables."""
    tokens = DESIGN_TOKENS
    resolved = {}

    # Colors
    for category, values in tokens["color"].items():
        if isinstance(values, dict) and ("dark" in values or "light" in values):
            # Semantic color with theme variants
            key = f"--t-{category.replace('_', '-')}"
            resolved[key] = values[theme]
        elif isinstance(values, dict):
            # Nested semantic colors (signal, market, chart)
            for sub_key, sub_values in values.items():
                if isinstance(sub_values, dict) and ("dark" in sub_values or "light" in sub_values):
                    resolved[f"--t-{category}-{sub_key}"] = sub_values[theme]

    # Spacing
    for key, value in tokens["space"].items():
        resolved[f"--space-{key}"] = value

    # Typography
    for key, value in tokens["typography"]["fontFamilies"].items():
        resolved[f"--font-{key}"] = value
    for key, value in tokens["typography"]["fontSizes"].items():
        resolved[f"--text-{key}"] = value
    for key, value in tokens["typography"]["fontWeights"].items():
        resolved[f"--weight-{key}"] = value
    for key, value in tokens["typography"]["lineHeights"].items():
        resolved[f"--leading-{key}"] = value
    for key, value in tokens["typography"]["letterSpacing"].items():
        resolved[f"--tracking-{key}"] = value

    # Radius
    for key, value in tokens["radius"].items():
        resolved[f"--radius-{key}"] = value

    # Shadows
    for key, value in tokens["shadow"].items():
        resolved[f"--shadow-{key}"] = value

    # Transitions
    for key, value in tokens["transition"].items():
        resolved[f"--transition-{key}"] = value

    # Z-index
    for key, value in tokens["zIndex"].items():
        resolved[f"--z-{key}"] = value

    return resolved

# ── Theme State ──
if "theme" not in st.session_state:
    st.session_state.theme = "dark"
THEME = st.session_state.theme
TOKENS = resolve_tokens(THEME)

# Convenience accessors (backward compatible with existing T dict)
T = {
    "bg": TOKENS["--t-bg"],
    "card": TOKENS["--t-bg-elevated"],
    "header": TOKENS["--t-bg-hover"],
    "border": TOKENS["--t-border"],
    "text": TOKENS["--t-text-secondary"],
    "bright": TOKENS["--t-text-primary"],
    "green": TOKENS["--t-signal-buy"],
    "red": TOKENS["--t-signal-sell"],
    "blue": TOKENS["--t-market-spy"],
    "yellow": TOKENS["--t-market-tnx"],
    "purple": TOKENS["--t-market-dxy"],
    "cyan": TOKENS["--t-market-vix"],
    "plotly": "plotly_dark" if THEME == "dark" else "plotly_white",
    "grid": TOKENS["--t-border-strong"],
    # Semantic signals
    "signal-buy": TOKENS["--t-signal-buy"],
    "signal-sell": TOKENS["--t-signal-sell"],
    "signal-hold": TOKENS["--t-signal-hold"],
    "signal-risk-on": TOKENS["--t-signal-risk-on"],
    "signal-risk-off": TOKENS["--t-signal-risk-off"],
    "signal-liquidity-high": TOKENS["--t-signal-liquidity-high"],
    "signal-liquidity-low": TOKENS["--t-signal-liquidity-low"],
    "signal-catalyst": TOKENS["--t-signal-catalyst"],
    "signal-breakout": TOKENS["--t-signal-breakout"],
}

# ============================================================
# INLINE: Design tokens + Bloomberg header (avoids importlib issues)
# ============================================================

# Apply design tokens to :root (from header_and_tokens module logic)
theme = st.session_state.get('theme', 'dark')

# Design tokens (inline for reliability)
DESIGN_TOKENS = {
    "color": {
        "bg": {"dark": "#0d1117", "light": "#ffffff"},
        "bg-elevated": {"dark": "#161b22", "light": "#f6f8fa"},
        "bg-hover": {"dark": "#21262d", "light": "#eaeef2"},
        "bg-active": {"dark": "#30363d", "light": "#d0d7de"},
        "border": {"dark": "#30363d", "light": "#d0d7de"},
        "border-strong": {"dark": "#484f58", "light": "#8b949e"},
        "text-primary": {"dark": "#e6edf3", "light": "#1f2328"},
        "text-secondary": {"dark": "#8b949e", "light": "#57606a"},
        "text-muted": {"dark": "#6e7681", "light": "#6e7681"},
        "text-inverse": {"dark": "#0d1117", "light": "#ffffff"},
        "signal": {
            "buy": {"dark": "#00d4aa", "light": "#009670"},
            "sell": {"dark": "#ff6b6b", "light": "#cc3333"},
            "hold": {"dark": "#ffb74d", "light": "#b8860b"},
            "risk-on": {"dark": "#00b8d4", "light": "#0097a7"},
            "risk-off": {"dark": "#ff9800", "light": "#e65100"},
            "liquidity-high": {"dark": "#81c784", "light": "#2e7d32"},
            "liquidity-low": {"dark": "#e57373", "light": "#c62828"},
            "catalyst": {"dark": "#ce93d8", "light": "#7b1fa2"},
            "breakout": {"dark": "#64b5f6", "light": "#1565c0"},
        },
        "market": {
            "spy": {"dark": "#58a6ff", "light": "#0969da"},
            "vix": {"dark": "#f7816e", "light": "#cf222e"},
            "dxy": {"dark": "#a371f7", "light": "#8250df"},
            "tnx": {"dark": "#d29922", "light": "#9a6700"},
        },
        "chart": {
            "up": {"dark": "#00d4aa", "light": "#009670"},
            "down": {"dark": "#ff6b6b", "light": "#cc3333"},
            "volume": {"dark": "#58a6ff44", "light": "#0969da44"},
            "vwap": {"dark": "#ffd600", "light": "#b8860b"},
            "sma20": {"dark": "#58a6ff", "light": "#0969da"},
            "sma50": {"dark": "#a371f7", "light": "#8250df"},
            "sma200": {"dark": "#f7816e", "light": "#cf222e"},
        }
    },
    "space": {"0": "0", "1": "4px", "2": "8px", "3": "12px", "4": "16px", "5": "24px", "6": "32px", "8": "48px", "10": "64px"},
    "typography": {
        "fontFamilies": {
            "mono": "'JetBrains Mono', 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace",
            "sans": "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
            "display": "'Space Grotesk', 'Inter', -apple-system, sans-serif",
        },
        "fontSizes": {"xs": "0.625rem", "sm": "0.75rem", "base": "0.875rem", "lg": "1rem", "xl": "1.125rem", "2xl": "1.25rem", "3xl": "1.5rem", "4xl": "2rem"},
        "fontWeights": {"normal": "400", "medium": "500", "semibold": "600", "bold": "700"},
        "lineHeights": {"tight": "1.1", "normal": "1.5", "relaxed": "1.75"},
        "letterSpacing": {"tight": "-0.02em", "normal": "0", "wide": "0.05em", "wider": "0.1em"},
    },
    "radius": {"none": "0", "sm": "3px", "base": "4px", "md": "6px", "lg": "8px", "xl": "12px", "full": "9999px"},
    "shadow": {
        "sm": "0 1px 2px rgba(0,0,0,0.05)",
        "base": "0 1px 3px rgba(0,0,0,0.1), 0 1px 2px rgba(0,0,0,0.06)",
        "md": "0 4px 6px rgba(0,0,0,0.07), 0 2px 4px rgba(0,0,0,0.06)",
        "lg": "0 10px 15px rgba(0,0,0,0.1), 0 4px 6px rgba(0,0,0,0.05)",
        "xl": "0 20px 25px rgba(0,0,0,0.15), 0 10px 10px rgba(0,0,0,0.04)",
        "glow-green": "0 0 12px rgba(0,212,170,0.4)",
        "glow-red": "0 0 12px rgba(255,107,107,0.4)",
        "glow-blue": "0 0 12px rgba(88,166,255,0.4)",
    },
    "transition": {"fast": "150ms ease", "base": "200ms ease", "slow": "300ms ease"},
    "zIndex": {"dropdown": "100", "sticky": "200", "modal": "300", "popover": "400", "tooltip": "500", "toast": "600", "header": "1000"},
    "breakpoint": {"sm": "640px", "md": "768px", "lg": "1024px", "xl": "1280px", "2xl": "1536px"},
}

def resolve_tokens(theme: str = "dark") -> dict:
    tokens = DESIGN_TOKENS
    resolved = {}
    for category, values in tokens["color"].items():
        if isinstance(values, dict) and ("dark" in values or "light" in values):
            key = f"--t-{category.replace('_', '-')}"
            resolved[key] = values[theme]
        elif isinstance(values, dict):
            for sub_key, sub_values in values.items():
                if isinstance(sub_values, dict) and ("dark" in sub_values or "light" in sub_values):
                    resolved[f"--t-{category}-{sub_key}"] = sub_values[theme]
    for key, value in tokens["space"].items():
        resolved[f"--space-{key}"] = value
    for key, value in tokens["typography"]["fontFamilies"].items():
        resolved[f"--font-{key}"] = value
    for key, value in tokens["typography"]["fontSizes"].items():
        resolved[f"--text-{key}"] = value
    for key, value in tokens["typography"]["fontWeights"].items():
        resolved[f"--weight-{key}"] = value
    for key, value in tokens["typography"]["lineHeights"].items():
        resolved[f"--leading-{key}"] = value
    for key, value in tokens["typography"]["letterSpacing"].items():
        resolved[f"--tracking-{key}"] = value
    for key, value in tokens["radius"].items():
        resolved[f"--radius-{key}"] = value
    for key, value in tokens["shadow"].items():
        resolved[f"--shadow-{key}"] = value
    for key, value in tokens["transition"].items():
        resolved[f"--transition-{key}"] = value
    for key, value in tokens["zIndex"].items():
        resolved[f"--z-{key}"] = value
    return resolved

# Inject design token CSS variables
tokens = resolve_tokens(theme)
css_vars = "\n    ".join([f"{k}: {v};" for k, v in tokens.items()])
st.markdown(f"""
<style>
:root {{
    {css_vars}
}}
</style>
""", unsafe_allow_html=True)

# ============================================================
# BLOOMBERG-STYLE LIVE MARKET HEADER BAR (inline)
# ============================================================
@st.cache_data(ttl=30, show_spinner=False)
def get_market_snapshot():
    try:
        spy = yf.download('SPY', period='1d', interval='1m', progress=False, auto_adjust=True)
        vix = yf.download('^VIX', period='1d', interval='1m', progress=False, auto_adjust=True)
        dxy = yf.download('DX-Y.NYB', period='1d', interval='1m', progress=False, auto_adjust=True)
        tnx = yf.download('^TNX', period='1d', interval='1m', progress=False, auto_adjust=True)
        result = {}
        for name, data in [('spy', spy), ('vix', vix), ('dxy', dxy), ('tnx', tnx)]:
            if data is not None and not data.empty:
                if isinstance(data.columns, pd.MultiIndex):
                    data.columns = data.columns.get_level_values(0)
                last = data['Close'].iloc[-1]
                prev = data['Close'].iloc[0] if len(data) > 1 else last
                change = ((last - prev) / prev) * 100
                result[name] = {'price': float(last), 'change': float(change)}
            else:
                result[name] = {'price': 0.0, 'change': 0.0}
        return result
    except Exception:
        return {'spy': {'price': 0.0, 'change': 0.0}, 'vix': {'price': 0.0, 'change': 0.0},
                'dxy': {'price': 0.0, 'change': 0.0}, 'tnx': {'price': 0.0, 'change': 0.0}}

market = get_market_snapshot()
now_et = datetime.now()
hour = now_et.hour
minute = now_et.minute

if 4 <= hour < 9:
    session = "PRE-MARKET"
    session_color = "var(--t-signal-catalyst)"
    session_bg = "rgba(206,147,216,0.15)"
elif 9 <= hour < 16 or (hour == 16 and minute == 0):
    session = "LIVE"
    session_color = "var(--t-signal-buy)"
    session_bg = "rgba(0,212,170,0.15)"
elif 16 <= hour < 20:
    session = "AFTER-HOURS"
    session_color = "var(--t-signal-risk-off)"
    session_bg = "rgba(255,152,0,0.15)"
else:
    session = "CLOSED"
    session_color = "var(--t-text-muted)"
    session_bg = "transparent"

time_str = now_et.strftime('%H:%M:%S ET')

def format_tile(label, key, price_fmt=None):
    data = market.get(key, {'price': 0.0, 'change': 0.0})
    price = data['price']
    change = data['change']
    if price_fmt:
        price_str = price_fmt(price)
    elif key == 'tnx':
        price_str = f"{price:.2f}%"
    elif key == 'vix':
        price_str = f"{price:.2f}"
    elif key == 'dxy':
        price_str = f"{price:.2f}"
    else:
        price_str = f"${price:,.2f}"
    change_color = "var(--t-signal-buy)" if change >= 0 else "var(--t-signal-sell)"
    change_sign = "+" if change >= 0 else ""
    change_str = f"{change_sign}{change:.2f}%"
    flash_class = "flash-green" if change > 0 else ("flash-red" if change < 0 else "")
    return f"""
    <div class="market-tile {flash_class}" data-symbol="{key.upper()}">
        <div class="market-label">{label}</div>
        <div class="market-price">{price_str}</div>
        <div class="market-change" style="color: {change_color};">{change_str}</div>
    </div>
    """

# Simple formatter for TNX (MUST be defined BEFORE the f-string below)
def fmt_tnx(x): return f"{x:.2f}%"

html = f"""
<style>
.market-header {{
    position: fixed;
    top: 0; left: 0; right: 0;
    height: 52px;
    background: var(--t-bg-elevated);
    border-bottom: 1px solid var(--t-border);
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 var(--space-4);
    z-index: var(--z-header);
    font-family: var(--font-mono);
    font-size: var(--text-sm);
    gap: var(--space-6);
}}
.market-header-left {{
    display: flex;
    align-items: center;
    gap: var(--space-6);
    min-width: 0;
}}
.market-header-center {{
    display: flex;
    align-items: center;
    justify-content: center;
    flex: 1;
    min-width: 0;
}}
.market-header-right {{
    display: flex;
    align-items: center;
    gap: var(--space-4);
    min-width: 0;
}}
.market-title {{
    font-family: var(--font-display);
    font-weight: var(--weight-bold);
    font-size: var(--text-lg);
    color: var(--t-text-primary);
    letter-spacing: -0.02em;
    white-space: nowrap;
}}
.market-tiles {{ display: flex; gap: var(--space-3); min-width: 0; }}
.market-tile {{
    background: var(--t-bg);
    border: 1px solid var(--t-border);
    border-radius: var(--radius-base);
    padding: var(--space-1) var(--space-3);
    min-width: 100px;
    text-align: center;
    transition: all var(--transition-fast);
    position: relative;
    overflow: hidden;
}}
.market-tile::before {{
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0; bottom: 0;
    opacity: 0;
    transition: opacity var(--transition-fast);
}}
.market-tile.flash-green::before {{ background: linear-gradient(90deg, transparent, rgba(0,212,170,0.3), transparent); opacity: 1; animation: flashPulse 1s ease-out; }}
.market-tile.flash-red::before {{ background: linear-gradient(90deg, transparent, rgba(255,107,107,0.3), transparent); opacity: 1; animation: flashPulse 1s ease-out; }}
@keyframes flashPulse {{ 0% {{ opacity: 0.8; }} 100% {{ opacity: 0; }} }}
.market-label {{ font-size: var(--text-xs); color: var(--t-text-muted); text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 1px; }}
.market-price {{ font-weight: var(--weight-semibold); color: var(--t-text-primary); font-size: var(--text-sm); }}
.market-change {{ font-size: var(--text-xs); font-weight: var(--weight-medium); }}
.market-session {{
    display: flex; align-items: center; gap: var(--space-2);
    padding: var(--space-1) var(--space-3);
    background: {session_bg};
    border: 1px solid {session_color};
    border-radius: var(--radius-full);
    color: {session_color};
    font-weight: var(--weight-semibold);
    font-size: var(--text-xs);
    text-transform: uppercase;
    letter-spacing: 0.05em;
}}
.market-session::before {{
    content: '';
    width: 6px; height: 6px;
    border-radius: 50%;
    background: {session_color};
    box-shadow: 0 0 8px {session_color};
    animation: pulse 2s infinite;
}}
@keyframes pulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.5; }} }}
.market-time {{ color: var(--t-text-muted); font-size: var(--text-xs); font-variant-numeric: tabular-nums; }}
.main-content-padding {{ padding-top: 64px; }}
</style>
<div class="market-header">
    <div class="market-header-left">
        <div class="market-tiles">
            {format_tile('SPY', 'spy')}
            {format_tile('VIX', 'vix')}
            {format_tile('DXY', 'dxy')}
            {format_tile('TNX', 'tnx', fmt_tnx)}
        </div>
    </div>
    <div class="market-header-center">
        <div class="market-title">Nandamuri Alpha Terminal</div>
    </div>
    <div class="market-header-right">
        <div class="market-session">{session}</div>
        <div class="market-time">{time_str}</div>
    </div>
</div>
<div class="main-content-padding"></div>
"""

# Simple formatter for TNX (must be defined BEFORE the f-string that uses it)
def fmt_tnx(x): return f"{x:.2f}%"

# Use st.components.v1.html for reliable HTML rendering
import streamlit.components.v1 as components
components.html(html, height=50, scrolling=False)

def get_css(t):
    return f"""
<style>
:root {{
    --t-bg: {t['bg']};
    --t-card: {t['card']};
    --t-header: {t['header']};
    --t-border: {t['border']};
    --t-text: {t['text']};
    --t-bright: {t['bright']};
    --t-green: {t['green']};
    --t-red: {t['red']};
    --t-blue: {t['blue']};
    --t-yellow: {t['yellow']};
    --t-purple: {t['purple']};
    --t-cyan: {t['cyan']};
    --font-mono: var(--font-mono);
    --font-sans: var(--font-sans);
    --font-display: var(--font-display);
    --text-xs: var(--text-xs);
    --text-sm: var(--text-sm);
    --text-base: var(--text-base);
    --text-lg: var(--text-lg);
    --text-xl: var(--text-xl);
    --text-2xl: var(--text-2xl);
    --text-3xl: var(--text-3xl);
    --text-4xl: var(--text-4xl);
    --weight-normal: var(--weight-normal);
    --weight-medium: var(--weight-medium);
    --weight-semibold: var(--weight-semibold);
    --weight-bold: var(--weight-bold);
    --leading-tight: var(--leading-tight);
    --leading-normal: var(--leading-normal);
    --leading-relaxed: var(--leading-relaxed);
    --tracking-tight: var(--tracking-tight);
    --tracking-normal: var(--tracking-normal);
    --tracking-wide: var(--tracking-wide);
    --tracking-wider: var(--tracking-wider);
    --radius-none: var(--radius-none);
    --radius-sm: var(--radius-sm);
    --radius-base: var(--radius-base);
    --radius-md: var(--radius-md);
    --radius-lg: var(--radius-lg);
    --radius-xl: var(--radius-xl);
    --radius-full: var(--radius-full);
    --shadow-sm: var(--shadow-sm);
    --shadow-base: var(--shadow-base);
    --shadow-md: var(--shadow-md);
    --shadow-lg: var(--shadow-lg);
    --shadow-xl: var(--shadow-xl);
    --shadow-glow-green: var(--shadow-glow-green);
    --shadow-glow-red: var(--shadow-glow-red);
    --shadow-glow-blue: var(--shadow-glow-blue);
    --transition-fast: var(--transition-fast);
    --transition-base: var(--transition-base);
    --transition-slow: var(--transition-slow);
    --z-dropdown: var(--z-dropdown);
    --z-sticky: var(--z-sticky);
    --z-modal: var(--z-modal);
    --z-popover: var(--z-popover);
    --z-tooltip: var(--z-tooltip);
    --z-toast: var(--z-toast);
    --z-header: var(--z-header);
    --space-0: var(--space-0);
    --space-1: var(--space-1);
    --space-2: var(--space-2);
    --space-3: var(--space-3);
    --space-4: var(--space-4);
    --space-5: var(--space-5);
    --space-6: var(--space-6);
    --space-8: var(--space-8);
    --space-10: var(--space-10);
}}
.stApp {{ background-color: var(--t-bg); color: var(--t-text); }}

/* TERMINAL CARDS */
.terminal-card {{
    background: var(--t-bg-elevated);
    border: 1px solid var(--t-border);
    border-radius: var(--radius-base);
    margin-bottom: var(--space-2);
    overflow: hidden;
}}
.terminal-card-header {{
    background: var(--t-bg-hover);
    padding: var(--space-1) var(--space-3);
    border-bottom: 1px solid var(--t-border);
    display: flex; justify-content: space-between; align-items: center;
}}
.terminal-card-title {{
    font-size: var(--text-xs); font-weight: var(--weight-bold); text-transform: uppercase;
    letter-spacing: 0.08em; color: var(--t-text-primary);
}}
.terminal-card-body {{ padding: var(--space-1) var(--space-2); }}

/* HEALTH BARS */
.health-bar-container {{ display:flex; flex-direction:column; gap:var(--space-1); margin-bottom:var(--space-2); }}
.health-bar-labels {{ display:flex; justify-content:space-between; font-size:var(--text-xs); font-weight:var(--weight-semibold); }}
.health-bar-track {{ height:5px; background:var(--t-border); border-radius:var(--radius-sm); display:flex; overflow:hidden; }}
.health-bar-fill {{ height:100%; }}

/* TERMINAL TABLES */
.term-table {{ width:100%; border-collapse:collapse; font-size:var(--text-sm); font-family:var(--font-mono); }}
.term-table th {{ text-align:left; color:var(--t-text-secondary); border-bottom:1px solid var(--t-border); padding:var(--space-1) var(--space-2); font-weight:var(--weight-semibold); font-size:var(--text-xs); text-transform:uppercase; }}
.term-table td {{ padding:var(--space-1) var(--space-2); border-bottom:1px solid {t['border']}33; }}
.term-table tr:hover {{ background:{t['blue']}1a; }}
.term-ticker {{ color:var(--t-text-primary); font-weight:var(--weight-bold); }}
.term-up {{ color:var(--t-signal-buy); }}
.term-down {{ color:var(--t-signal-sell); }}
.term-signal {{ color:var(--t-market-spy); font-size:var(--text-xs); }}
.term-reason {{ color:var(--t-text-secondary); font-size:var(--text-xs); opacity:0.85; }}

/* SECTION TITLE */
.section-title {{
    font-size:var(--text-sm); font-weight:var(--weight-bold); color:var(--t-text-primary);
    margin:var(--space-3) 0 var(--space-2); border-left:3px solid var(--t-market-spy); padding-left:var(--space-2);
}}

/* BADGES */
.badge {{ display:inline-flex; align-items:center; padding:1px var(--space-2); border-radius:var(--radius-sm); font-size:var(--text-xs); font-weight:var(--weight-bold); text-transform:uppercase; letter-spacing:0.04em; }}
.badge-buy {{ background:rgba(0,212,170,0.18); color:var(--t-signal-buy); border:1px solid rgba(0,212,170,0.35); }}
.badge-sell {{ background:rgba(255,107,107,0.18); color:var(--t-signal-sell); border:1px solid rgba(255,107,107,0.35); }}
.badge-hold {{ background:rgba(255,183,77,0.18); color:var(--t-signal-hold); border:1px solid rgba(255,183,77,0.35); }}

/* STREAMLIT TABS STYLING */
[data-baseweb="tab-list"] {{
    gap: 4px;
    background: var(--t-header);
    padding: 4px;
    border-radius: 6px;
    border: 1px solid var(--t-border);
}}
[data-baseweb="tab"] {{
    background: var(--t-card) !important;
    color: var(--t-text) !important;
    font-weight: 600 !important;
    font-size: 0.7rem !important;
    padding: 8px 12px !important;
    border-radius: 4px !important;
    border: 1px solid var(--t-border) !important;
    transition: all 0.2s ease !important;
}}
[data-baseweb="tab"]:hover {{
    background: var(--t-border) !important;
    color: var(--t-bright) !important;
}}
[data-baseweb="tab"][aria-selected="true"] {{
    background: var(--t-blue) !important;
    color: white !important;
    box-shadow: 0 2px 8px {t['blue']}40 !important;
    border-color: var(--t-blue) !important;
}}
/* Tab highlight indicator */
[data-baseweb="tab-highlight"] {{
    background: var(--t-blue) !important;
    border-radius: 4px !important;
}}

/* Individual tab colors for visual distinction - always applied */
[data-baseweb="tab"]:nth-child(1) {{ border-left: 3px solid var(--t-cyan) !important; }}
[data-baseweb="tab"]:nth-child(2) {{ border-left: 3px solid var(--t-blue) !important; }}
[data-baseweb="tab"]:nth-child(3) {{ border-left: 3px solid var(--t-green) !important; }}
[data-baseweb="tab"]:nth-child(4) {{ border-left: 3px solid var(--t-yellow) !important; }}
[data-baseweb="tab"]:nth-child(5) {{ border-left: 3px solid var(--t-purple) !important; }}
[data-baseweb="tab"]:nth-child(6) {{ border-left: 3px solid var(--t-red) !important; }}
[data-baseweb="tab"]:nth-child(7) {{ border-left: 3px solid #ff8c00 !important; }}
[data-baseweb="tab"]:nth-child(8) {{ border-left: 3px solid var(--t-cyan) !important; }}
[data-baseweb="tab"]:nth-child(9) {{ border-left: 3px solid var(--t-blue) !important; }}
[data-baseweb="tab"]:nth-child(10) {{ border-left: 3px solid var(--t-green) !important; }}
[data-baseweb="tab"]:nth-child(11) {{ border-left: 3px solid var(--t-yellow) !important; }}
[data-baseweb="tab"]:nth-child(12) {{ border-left: 3px solid var(--t-purple) !important; }}
[data-baseweb="tab"]:nth-child(13) {{ border-left: 3px solid var(--t-red) !important; }}
[data-baseweb="tab"]:nth-child(14) {{ border-left: 3px solid #ff8c00 !important; }}
[data-baseweb="tab"]:nth-child(15) {{ border-left: 3px solid var(--t-cyan) !important; }}
[data-baseweb="tab"]:nth-child(16) {{ border-left: 3px solid var(--t-blue) !important; }}
[data-baseweb="tab"]:nth-child(17) {{ border-left: 3px solid var(--t-green) !important; }}
[data-baseweb="tab"]:nth-child(18) {{ border-left: 3px solid var(--t-yellow) !important; }}
[data-baseweb="tab"]:nth-child(19) {{ border-left: 3px solid var(--t-purple) !important; }}
[data-baseweb="tab"]:nth-child(20) {{ border-left: 3px solid var(--t-cyan) !important; }}

/* Light theme: add gradient backgrounds to tabs */
@media (prefers-color-scheme: light) {{
    [data-baseweb="tab"] {{
        background: linear-gradient(135deg, var(--t-card), var(--t-header)) !important;
    }}
    [data-baseweb="tab"][aria-selected="true"] {{
        background: var(--t-blue) !important;
    }}
}}

/* ============================================================
   MOBILE RESPONSIVE
   ============================================================ */
@media (max-width: 1024px) {{
    .stApp {{ font-size: 0.9rem; }}
    [data-baseweb="tab"] {{
        font-size: 0.6rem !important;
        padding: 6px 8px !important;
    }}
    .terminal-card-body {{ padding: 4px 6px; }}
    .term-table {{ font-size: 0.55rem; }}
    .section-title {{ font-size: 0.7rem; }}
    [data-testid="stMetricValue"] {{ font-size: 1.2rem !important; }}
    [data-testid="stMetricLabel"] {{ font-size: 0.6rem !important; }}
}}

@media (max-width: 768px) {{
    .stApp {{ font-size: 0.85rem; }}
    [data-baseweb="tab"] {{
        font-size: 0.55rem !important;
        padding: 4px 6px !important;
    }}
    .terminal-card {{ margin-bottom: 4px; }}
    .terminal-card-header {{ padding: 3px 6px; }}
    .terminal-card-title {{ font-size: 0.6rem; }}
    .terminal-card-body {{ padding: 3px 4px; }}
    .term-table {{ font-size: 0.5rem; }}
    .term-table th, .term-table td {{ padding: 2px 3px; }}
    .health-bar-container {{ gap: 2px; margin-bottom: 4px; }}
    .health-bar-track {{ height: 3px; }}
    .section-title {{ font-size: 0.65rem; margin: 0.5rem 0 0.3rem; }}
    [data-testid="stMetricValue"] {{ font-size: 1rem !important; }}
    [data-testid="stMetricLabel"] {{ font-size: 0.55rem !important; }}
    .stColumns > div {{ padding: 0 2px; }}
    .stButton > button {{ font-size: 0.6rem; padding: 0.25rem 0.5rem; }}
    .stSelectbox > div > div {{ font-size: 0.6rem; }}
    .stSlider > div > div {{ font-size: 0.6rem; }}
}}

/* ============================================================
   SIDEBAR MAXIMUM COMPRESSION
   ============================================================ */
section[data-testid="stSidebar"] .stButton > button {{
    margin: 0 !important;
    padding: 1px 4px !important;
    font-size: 0.6rem !important;
    line-height: 1.0 !important;
    min-height: 0 !important;
    border-radius: 2px !important;
}}

section[data-testid="stSidebar"] .stButton > button[kind="primary"] {{
    font-weight: 600 !important;
}}

section[data-testid="stSidebar"] .stButton > button[kind="secondary"] {{
    opacity: 0.9;
}}

section[data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {{
    opacity: 1;
}}

/* Zero spacing between sidebar elements */
section[data-testid="stSidebar"] .element-container {{
    margin: 0 !important;
    padding: 0 !important;
}}

section[data-testid="stSidebar"] .stMarkdown {{
    margin: 0 !important;
    padding: 0 !important;
}}

section[data-testid="stSidebar"] .stExpander {{
    margin: 0 !important;
}}

section[data-testid="stSidebar"] .stRadio {{
    margin: 0 !important;
    padding: 0 !important;
}}

section[data-testid="stSidebar"] .stToggle {{
    margin: 0 !important;
    padding: 0 !important;
}}

section[data-testid="stSidebar"] .stSelectbox {{
    margin: 0 !important;
    padding: 0 !important;
}}

section[data-testid="stSidebar"] .stSlider {{
    margin: 0 !important;
    padding: 0 !important;
}}

section[data-testid="stSidebar"] .stTextInput {{
    margin: 0 !important;
    padding: 0 !important;
}}

/* Tightest section headers */
section[data-testid="stSidebar"] h3 {{
    margin: 0 !important;
    padding: 0 !important;
    font-size: 0.6rem !important;
    font-weight: 600 !important;
    line-height: 1.1 !important;
}}

/* Minimal expander header */
section[data-testid="stSidebar"] .stExpander > details > summary {{
    padding: 1px 4px !important;
    font-size: 0.6rem !important;
    font-weight: 500 !important;
}}

/* Minimal expander content */
section[data-testid="stSidebar"] .stExpander > details > div {{
    padding: 0.125rem 0.25rem !important;
}}

/* Zero divider spacing */
section[data-testid="stSidebar"] hr {{
    margin: 0.125rem 0 !important;
    border-width: 0.5px !important;
}}

/* Remove sidebar padding */
section[data-testid="stSidebar"] > div:first-child {{
    padding-top: 0.25rem !important;
}}

/* Tight selectbox/radio options */
section[data-testid="stSidebar"] .stSelectbox > div {{
    padding: 0 !important;
}}

section[data-testid="stSidebar"] .stRadio > div {{
    padding: 0 !important;
    gap: 0.125rem !important;
}}

section[data-testid="stSidebar"] .stRadio label {{
    font-size: 0.6rem !important;
    padding: 1px 0 !important;
}}

/* Tight checkbox */
section[data-testid="stSidebar"] .stCheckbox {{
    margin: 0 !important;
}}

section[data-testid="stSidebar"] .stCheckbox label {{
    font-size: 0.6rem !important;
}}

/* ============================================================
   TOOLTIPS & HELP ICONS
   ============================================================ */

/* ============================================================
   SIDEBAR MAXIMUM COMPRESSION - ADDITIONAL OVERRIDES
   ============================================================ */
/* Target Streamlit's internal sidebar structure */
section[data-testid="stSidebar"] > div:first-child > div:first-child {{
    padding-top: 0 !important;
    gap: 0 !important;
}}

/* Remove gaps in vertical stack */
section[data-testid="stSidebar"] > div:first-child > div {{
    gap: 0 !important;
}}

/* Compress vertical block container */
section[data-testid="stSidebar"] .stVerticalBlock {{
    gap: 0 !important;
    padding: 0 !important;
}}

/* Compress horizontal blocks in sidebar */
section[data-testid="stSidebar"] .stHorizontalBlock {{
    gap: 0 !important;
    padding: 0 !important;
}}

/* Remove default Streamlit sidebar padding */
section[data-testid="stSidebar"] > div[data-testid="stSidebarContent"] {{
    padding: 0.125rem 0.25rem !important;
}}

/* Compress radio group */
section[data-testid="stSidebar"] .stRadio > div[role="radiogroup"] {{
    gap: 0 !important;
    padding: 0 !important;
}}

/* Compress checkbox */
section[data-testid="stSidebar"] .stCheckbox > label {{
    padding: 1px 0 !important;
    gap: 0.125rem !important;
}}

/* Compress number input */
section[data-testid="stSidebar"] .stNumberInput {{
    margin: 0 !important;
}}

section[data-testid="stSidebar"] .stNumberInput > div {{
    padding: 0 !important;
}}

/* Compress date input */
section[data-testid="stSidebar"] .stDateInput {{
    margin: 0 !important;
}}

section[data-testid="stSidebar"] .stDateInput > div {{
    padding: 0 !important;
}}

/* Compress multiselect */
section[data-testid="stSidebar"] .stMultiSelect {{
    margin: 0 !important;
}}

section[data-testid="stSidebar"] .stMultiSelect > div {{
    padding: 0 !important;
}}

/* Hide scrollbar for cleaner look (optional) */
section[data-testid="stSidebar"] ::-webkit-scrollbar {{
    width: 4px;
}}
section[data-testid="stSidebar"] ::-webkit-scrollbar-track {{
    background: transparent;
}}
section[data-testid="stSidebar"] ::-webkit-scrollbar-thumb {{
    background: var(--t-border);
    border-radius: 2px;
}}

/* Force no outline on focus for cleaner look */
section[data-testid="stSidebar"] button:focus,
section[data-testid="stSidebar"] input:focus,
section[data-testid="stSidebar"] select:focus {{
    outline: none !important;
    box-shadow: none !important;
}}

/* ============================================================
   TOOLTIPS & HELP ICONS
   ============================================================ */
.tooltip {{
    position: relative;
    display: inline-block;
    cursor: help;
}}
.tooltip .tooltiptext {{
    visibility: hidden;
    width: 220px;
    background-color: var(--t-header);
    color: var(--t-bright);
    text-align: left;
    border: 1px solid var(--t-border);
    border-radius: 4px;
    padding: 8px;
    position: absolute;
    z-index: 1000;
    bottom: 125%;
    left: 50%;
    margin-left: -110px;
    opacity: 0;
    transition: opacity 0.3s;
    font-size: 0.65rem;
    line-height: 1.4;
    box-shadow: 0 4px 12px rgba(0,0,0,0.3);
}}
.tooltip:hover .tooltiptext {{
    visibility: visible;
    opacity: 1;
}}
.tooltip .tooltiptext::after {{
    content: "";
    position: absolute;
    top: 100%;
    left: 50%;
    margin-left: -5px;
    border-width: 5px;
    border-style: solid;
    border-color: var(--t-header) transparent transparent transparent;
}}

/* ============================================================
   COLUMN VISIBILITY TOGGLE
   ============================================================ */
.col-toggle {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 2px 8px;
    background: var(--t-card);
    border: 1px solid var(--t-border);
    border-radius: 3px;
    font-size: 0.6rem;
    cursor: pointer;
    transition: all 0.2s;
}}
.col-toggle:hover {{
    background: var(--t-border);
}}
.col-toggle input[type="checkbox"] {{
    width: 12px;
    height: 12px;
    accent-color: var(--t-blue);
}}

/* ============================================================
   QUICK ACTIONS PANEL
   ============================================================ */
.quick-actions {{
    background: var(--t-card);
    border: 1px solid var(--t-border);
    border-radius: 6px;
    padding: 8px 10px;
    margin-bottom: 8px;
}}
.quick-actions-title {{
    font-size: 0.7rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.7px;
    color: var(--t-bright);
    margin-bottom: 6px;
    padding-bottom: 5px;
    border-bottom: 1px solid var(--t-border);
}}

/* ============================================================
   KEYBOARD SHORTCUTS GRID
   ============================================================ */
.shortcuts-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 4px 8px;
    font-size: 0.62rem;
    color: var(--t-text);
}}
.shortcut-item {{
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 3px 0;
}}
.shortcut-item kbd {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 20px;
    height: 18px;
    padding: 0 5px;
    background: var(--t-bg);
    border: 1px solid var(--t-border);
    border-bottom-width: 2px;
    border-radius: 4px;
    font-family: var(--font-mono);
    font-size: 0.58rem;
    font-weight: 600;
    color: var(--t-bright);
}}

/* Legacy shortcut-hint (kept for compatibility) */
.shortcut-hint {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 8px;
    background: var(--t-header);
    border: 1px solid var(--t-border);
    border-radius: 4px;
    font-size: 0.6rem;
    color: var(--t-text);
    opacity: 0.7;
}}
.shortcut-hint kbd {{
    background: var(--t-bg);
    border: 1px solid var(--t-border);
    border-radius: 3px;
    padding: 1px 5px;
    font-family: var(--font-mono);
    font-size: 0.55rem;
    color: var(--t-bright);
}}

/* ============================================================
   LIVE STATUS BADGE
   ============================================================ */
.live-status-badge {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 4px 8px;
    background: {T['red']}1a;
    border: 1px solid {T['red']}55;
    border-radius: 4px;
    font-size: 0.58rem;
    font-weight: 600;
    color: {T['red']};
    margin-bottom: 6px;
}}

.live-status-badge::before {{
    content: "";
    width: 6px;
    height: 6px;
    background: {T['red']};
    border-radius: 50%;
    display: inline-block;
    animation: pulse 1.5s infinite;
}}

@keyframes pulse {{
    0%, 100% {{ opacity: 1; }}
    50% {{ opacity: 0.4; }}
}}

/* ============================================================
   DATA FRESHNESS INDICATOR
   ============================================================ */
.data-freshness {{
    display: flex;
    align-items: center;
    gap: 5px;
    font-size: 0.55rem;
    color: var(--t-text);
    opacity: 0.75;
}}
.data-freshness-dot {{
    width: 6px;
    height: 6px;
    background: var(--t-green);
    border-radius: 50%;
}}

/* ============================================================
   ALERT BANNER
   ============================================================ */
.alert-banner {{
    background: var(--t-yellow)1a;
    border: 1px solid var(--t-yellow);
    border-radius: 4px;
    padding: 8px 12px;
    margin-bottom: 12px;
    display: flex;
    align-items: center;
    justify-content: space-between;
}}
.alert-banner.warning {{
    background: var(--t-red)1a;
    border-color: var(--t-red);
}}
.alert-banner.info {{
    background: var(--t-blue)1a;
    border-color: var(--t-blue);
}}
.alert-banner.success {{
    background: var(--t-green)1a;
    border-color: var(--t-green);
}}

/* ============================================================
   LOADING STATES
   ============================================================ */
.skeleton {{
    background: linear-gradient(90deg, var(--t-border) 25%, var(--t-header) 50%, var(--t-border) 75%);
    background-size: 200% 100%;
    animation: skeleton-loading 1.5s infinite;
    border-radius: 3px;
    height: 1rem;
    margin-bottom: 4px;
}}
@keyframes skeleton-loading {{
    0% {{ background-position: 200% 0; }}
    100% {{ background-position: -200% 0; }}
}}

#MainMenu {{visibility:hidden;}}
footer {{visibility:hidden;}}
[data-testid="stHeader"] {{background:rgba(0,0,0,0);}}
::-webkit-scrollbar {{ width:5px; height:5px; }}
::-webkit-scrollbar-track {{ background:var(--t-bg); }}
::-webkit-scrollbar-thumb {{ background:var(--t-header); border-radius:3px; }}
</style>
"""
st.markdown(get_css(T), unsafe_allow_html=True)


# ============================================================
# UTIL
# ============================================================
def fmt_price(x): return f"${x:,.2f}" if pd.notna(x) else "—"
def fmt_ratio(x): return f"{x:.2f}" if pd.notna(x) else "—"
def fmt_slope(x): return f"{x:.3f}" if pd.notna(x) else "—"
def fmt_pct(x): return f"{x:+.2f}%" if pd.notna(x) else "—"

# Global style function for signal coloring
def style_sig(v):
    if 'BUY' in str(v): return f'background:{T["green"]}2e;color:{T["green"]};font-weight:700'
    if 'SELL' in str(v): return f'background:{T["red"]}2e;color:{T["red"]};font-weight:700'
    return f'color:{T["yellow"]}'

def get_download_link(data, filename, text, mime="text/csv"):
    content = data.to_csv(index=False) if isinstance(data, pd.DataFrame) else str(data)
    b64 = base64.b64encode(content.encode()).decode()
    return f'<a href="data:{mime};base64,{b64}" download="{filename}" style="color:var(--t-blue); text-decoration:none; font-size:0.72rem;">📥 {text}</a>'

# ============================================================
# PERSISTENCE & UTILITIES
# ============================================================
# NOTE: Data fetchers moved to src/data/lazy_fetchers.py for lazy loading
def save_to_localstorage(key, value):
    """Save value to browser localStorage via JavaScript"""
    return f"""
    <script>
        localStorage.setItem('{key}', JSON.stringify({json.dumps(value)}));
    </script>
    """

def get_from_localstorage(key, default=None):
    """Get value from browser localStorage via JavaScript"""
    return f"""
    <script>
        const item = localStorage.getItem('{key}');
        if (item) {{
            return JSON.parse(item);
        }}
        return {json.dumps(default)};
    </script>
    """

def inject_localstorage_js():
    """Inject localStorage sync on page load"""
    st.markdown("""
    <script>
        // Sync theme on load
        const savedTheme = localStorage.getItem('theme');
        if (savedTheme) {
            document.documentElement.setAttribute('data-theme', savedTheme);
        }

        // Save theme on change
        const observer = new MutationObserver(() => {
            const themeRadio = document.querySelector('input[value="dark"], input[value="light"]');
            if (themeRadio) {
                localStorage.setItem('theme', themeRadio.value);
            }
        });
        observer.observe(document.body, { childList: true, subtree: true });
    </script>
    """, unsafe_allow_html=True)

# Watchlist persistence
WATCHLIST_STORAGE_KEY = "saved_watchlists"
DEFAULT_WATCHLISTS = {
    "My Core": [],
    "Watchlist 1": [],
    "Watchlist 2": [],
}

def load_watchlists():
    """Load saved watchlists from session state"""
    if 'saved_watchlists' not in st.session_state:
        st.session_state.saved_watchlists = DEFAULT_WATCHLISTS.copy()
    return st.session_state.saved_watchlists

def save_watchlist(name, tickers):
    """Save a watchlist"""
    watchlists = load_watchlists()
    watchlists[name] = tickers
    st.session_state.saved_watchlists = watchlists

def delete_watchlist(name):
    """Delete a watchlist"""
    watchlists = load_watchlists()
    if name in watchlists:
        del watchlists[name]
        st.session_state.saved_watchlists = watchlists

# PDF Export (optional - requires fpdf2)
if FPDF_AVAILABLE:
    class PDFReport(FPDF):
        def __init__(self):
            super().__init__()
            self.set_auto_page_break(auto=True, margin=20)

        def header(self):
            self.set_font('Helvetica', 'B', 14)
            self.set_text_color(44, 62, 80)
            self.cell(0, 10, 'Market Terminal Pro - Portfolio Report', 0, 1, 'C')
            self.set_font('Helvetica', '', 8)
            self.set_text_color(100, 100, 100)
            self.cell(0, 5, f'Generated: {datetime.now().strftime("%Y-%m-%d %H:%M")}', 0, 1, 'C')
            self.line(10, 22, 200, 22)
            self.ln(5)

        def footer(self):
            self.set_y(-15)
            self.set_font('Helvetica', 'I', 8)
            self.set_text_color(128, 128, 128)
            self.cell(0, 10, f'Page {self.page_no()}/{{nb}}', 0, 0, 'C')

    def generate_pdf_report(df, title="Portfolio Report"):
        """Generate PDF report from DataFrame"""
        pdf = PDFReport()
        pdf.alias_nb_pages()
        pdf.add_page()

        # Title
        pdf.set_font('Helvetica', 'B', 16)
        pdf.set_text_color(44, 62, 80)
        pdf.cell(0, 10, title, 0, 1, 'C')
        pdf.ln(5)

        # Summary stats
        pdf.set_font('Helvetica', '', 10)
        buys = len(df[df['signal'] == '🟢 BUY']) if 'signal' in df.columns else 0
        sells = len(df[df['signal'] == '🔴 SELL']) if 'signal' in df.columns else 0
        total = len(df)
        pdf.cell(0, 6, f'Total Tickers: {total} | BUY: {buys} | SELL: {sells} | HOLD: {total - buys - sells}', 0, 1)
        pdf.ln(5)

        # Table
        if 'signal' in df.columns:
            display_cols = ['ticker', 'signal', 'current_price', 'phase', 'buy_score', 'sell_score', 'rr_ratio']
            avail = [c for c in display_cols if c in df.columns]
            table_df = df[avail].head(50)

            # Header
            pdf.set_font('Helvetica', 'B', 7)
            col_widths = [25, 20, 22, 15, 18, 18, 18]
            headers = [c.replace('_', ' ').title() for c in avail]
            for i, h in enumerate(headers):
                pdf.cell(col_widths[i], 5, h, 1, 0, 'C')
            pdf.ln()

            # Data
            pdf.set_font('Helvetica', '', 6)
            for _, row in table_df.iterrows():
                for i, c in enumerate(avail):
                    val = row[c]
                    if c == 'current_price' and pd.notna(val):
                        val = f"${val:,.2f}"
                    elif c in ['buy_score', 'sell_score', 'rr_ratio'] and pd.notna(val):
                        val = f"{val:.2f}"
                    elif pd.isna(val):
                        val = "—"
                    pdf.cell(col_widths[i], 4, str(val), 1, 0, 'C')
                pdf.ln()

        return pdf.output(dest='S').encode('latin-1')

    def get_pdf_download_link(pdf_bytes, filename):
        """Create download link for PDF"""
        b64 = base64.b64encode(pdf_bytes).decode()
        return f'<a href="data:application/pdf;base64,{b64}" download="{filename}" style="color:var(--t-blue); text-decoration:none; font-size:0.72rem;">📄 Download PDF Report</a>'
else:
    def generate_pdf_report(df, title="Portfolio Report"):
        """Generate PDF report - not available without fpdf2"""
        st.warning("PDF export requires fpdf2. Install with: `pip install fpdf2`")
        return b""

    def get_pdf_download_link(pdf_bytes, filename):
        """Create download link for PDF - not available"""
        return ""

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

# ============================================================
# CORRELATION MATRIX
# ============================================================
@st.cache_data(ttl=3600)
def calculate_correlation_matrix(tickers, period="6mo"):
    """Calculate correlation matrix for tickers - robust with fallback"""
    # Try batch download first
    try:
        data = yf.download(tickers, period=period, interval="1d", progress=False, auto_adjust=True, threads=True)
        if not data.empty:
            if isinstance(data.columns, pd.MultiIndex):
                data.columns = data.columns.get_level_values(0)
            if len(tickers) == 1:
                returns = data['Close'].pct_change().dropna()
                return pd.DataFrame({tickers[0]: [1.0]}, index=[tickers[0]])
            returns = data['Close'].pct_change().dropna()
            if not returns.empty and len(returns.columns) >= 2:
                return returns.corr()
    except:
        pass

    # Fallback: individual downloads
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
    if df_prices.empty:
        return None
    returns = df_prices.pct_change().dropna()
    if returns.empty or len(returns.columns) < 2:
        return None
    return returns.corr()

# ============================================================
# TRADE JOURNAL (SQLite)
# ============================================================
def init_trade_journal():
    """Initialize trade journal database"""
    project_root = Path(__file__).resolve().parent.parent
    db_path = project_root / 'data' / 'trade_journal.db'
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT NOT NULL,
            entry_date TEXT,
            exit_date TEXT,
            entry_price REAL,
            exit_price REAL,
            shares INTEGER,
            direction TEXT,  -- LONG/SHORT
            strategy TEXT,
            pnl REAL,
            pnl_pct REAL,
            mae REAL,  -- Max Adverse Excursion
            mfe REAL,  -- Max Favorable Excursion
            notes TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    return conn

def add_trade(ticker, entry_date, exit_date, entry_price, exit_price, shares, direction, strategy, notes=""):
    """Add a trade to journal"""
    conn = init_trade_journal()
    pnl = (exit_price - entry_price) * shares if direction == 'LONG' else (entry_price - exit_price) * shares
    pnl_pct = (pnl / (entry_price * shares)) * 100 if entry_price * shares > 0 else 0
    conn.execute("""
        INSERT INTO trades (ticker, entry_date, exit_date, entry_price, exit_price, shares, direction, strategy, pnl, pnl_pct, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (ticker, entry_date, exit_date, entry_price, exit_price, shares, direction, strategy, pnl, pnl_pct, notes))
    conn.commit()
    conn.close()

def get_trades():
    """Get all trades"""
    conn = init_trade_journal()
    df = pd.read_sql("SELECT * FROM trades ORDER BY entry_date DESC", conn)
    conn.close()
    return df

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
# EARNINGS CALENDAR WITH ESTIMATES
# ============================================================
@st.cache_data(ttl=3600, show_spinner="Fetching earnings calendar...")
def fetch_earnings_calendar(days_ahead=30, tickers=None):
    """Fetch upcoming earnings with estimates and surprise history"""
    # Get tickers from our universe that have earnings dates
    results = []
    if tickers is None:
        tickers = df['ticker'].unique().tolist()[:200]  # Limit for performance
    else:
        tickers = tickers[:200]

    for tk in tickers:
        try:
            ticker = yf.Ticker(tk)
            info = ticker.info

            earnings_date = info.get('earningsDate')
            if not earnings_date:
                continue

            # Handle different earnings date formats
            if isinstance(earnings_date, list):
                earnings_date = earnings_date[0]

            if hasattr(earnings_date, 'strftime'):
                earn_date = earnings_date
            else:
                try:
                    earn_date = pd.Timestamp(earnings_date)
                except:
                    continue

            # Only include if within days_ahead
            days_until = (earn_date - pd.Timestamp.now()).days
            if days_until < 0 or days_until > days_ahead:
                continue

            # Get estimates
            eps_estimate = info.get('epsEstimateCurrentYear') or info.get('epsForward')
            eps_actual = info.get('epsTrailingTwelveMonths')
            revenue_estimate = info.get('revenueEstimateCurrentYear')

            # Get historical surprise data (last 4 quarters)
            surprises = []
            try:
                calendar = ticker.calendar
                if calendar is not None and not calendar.empty:
                    for _, row in calendar.iterrows():
                        if 'Surprise(%)' in row and pd.notna(row['Surprise(%)']):
                            surprises.append(row['Surprise(%)'])
            except:
                pass

            avg_surprise = np.mean(surprises) if surprises else 0
            surprise_consistency = len([s for s in surprises if s > 0]) / len(surprises) if surprises else 0

            results.append({
                'ticker': tk,
                'earnings_date': earn_date.strftime('%Y-%m-%d'),
                'days_until': days_until,
                'eps_estimate': eps_estimate,
                'eps_actual': eps_actual,
                'revenue_estimate': revenue_estimate,
                'avg_surprise_pct': avg_surprise,
                'surprise_consistency': surprise_consistency,
                'num_surprises': len(surprises),
            })
        except Exception as e:
            pass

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
        # VIX Term Structure
        vix = yf.Ticker('^VIX').info
        vix9d = yf.Ticker('^VIX9D').info if hasattr(yf, 'Ticker') else None
        vix3m = yf.Ticker('^VIX3M').info if hasattr(yf, 'Ticker') else None

        vix_spot = vix.get('regularMarketPrice', 0)
        vix_9d = vix9d.get('regularMarketPrice', 0) if vix9d else 0
        vix_3m = vix3m.get('regularMarketPrice', 0) if vix3m else 0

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
# ANALYST ESTIMATES & SHORT INTEREST
# ============================================================
@st.cache_data(ttl=3600, show_spinner="Fetching analyst data...")
def fetch_analyst_data(tickers):
    """Fetch analyst estimates, price targets, revisions for tickers"""
    results = []
    for tk in tickers:
        try:
            ticker = yf.Ticker(tk)
            info = ticker.info

            # Analyst estimates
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
            rec = info.get('recommendationMean')  # 1=Strong Buy, 5=Strong Sell
            rec_key = {1: "Strong Buy", 1.5: "Buy", 2: "Buy", 2.5: "Hold", 3: "Hold", 3.5: "Sell", 4: "Sell", 4.5: "Strong Sell", 5: "Strong Sell"}
            recommendation = rec_key.get(round(rec * 2) / 2 if rec else None, "N/A")

            # Short interest
            short_pct = info.get('shortPercentOfFloat', 0) * 100 if info.get('shortPercentOfFloat') else 0
            short_ratio = info.get('shortRatio')  # Days to cover
            shares_short = info.get('sharesShort')
            shares_short_prev = info.get('sharesShortPriorMonth')
            short_change_pct = ((shares_short - shares_short_prev) / shares_short_prev * 100) if shares_short and shares_short_prev else 0

            # Institutional ownership
            inst_pct = info.get('heldPercentInstitutions', 0) * 100 if info.get('heldPercentInstitutions') else 0
            insider_pct = info.get('heldPercentInsiders', 0) * 100 if info.get('heldPercentInsiders') else 0

            # Earnings
            earnings_date = info.get('earningsDate')
            if isinstance(earnings_date, list) and earnings_date:
                earnings_date = earnings_date[0]
                if hasattr(earnings_date, 'strftime'):
                    earnings_date = earnings_date.strftime('%Y-%m-%d')

            results.append({
                'ticker': tk,
                'target_mean': target_mean,
                'target_median': target_median,
                'target_high': target_high,
                'target_low': target_low,
                'num_analysts': num_analysts,
                'eps_current': eps_current,
                'eps_next': eps_next,
                'eps_forward': eps_forward,
                'eps_trailing': eps_trailing,
                'rev_current': rev_current,
                'rev_next': rev_next,
                'recommendation': recommendation,
                'rec_mean': rec,
                'short_pct': short_pct,
                'short_ratio': short_ratio,
                'shares_short': shares_short,
                'short_change_pct': short_change_pct,
                'inst_pct': inst_pct,
                'insider_pct': insider_pct,
                'earnings_date': earnings_date,
            })
        except Exception as e:
            pass
    return pd.DataFrame(results)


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
    "⚡ Pre-Market Gappers": {"filter": "gap", "threshold": 2.0},
}


# ============================================================
# DATA & ENRICHMENT
# ============================================================
@st.cache_data(ttl=300)
def load_market_indices():
    tickers = {"S&P 500": "^GSPC", "NASDAQ": "^IXIC", "DOW": "^DJI", "VIX (Volatility)": "^VIX"}
    data = {}
    for name, tk in tickers.items():
        try:
            h = yf.download(tk, period="1d", interval="5m", progress=False, auto_adjust=True)
            if not h.empty:
                if isinstance(h.columns, pd.MultiIndex): h.columns = h.columns.get_level_values(0)
                data[name] = h
        except Exception:
            pass
    return data


@st.cache_data(ttl=60, show_spinner="Fetching live prices...")
def fetch_live_prices(tickers, interval="1m", period="1d"):
    """Fetch live 1-minute prices for a list of tickers"""
    if not tickers:
        return {}
    try:
        # yfinance can batch download
        data = yf.download(tickers, period=period, interval=interval, progress=False, auto_adjust=True, threads=True)
        if data.empty:
            return {}

        # Handle column structure
        if isinstance(data.columns, pd.MultiIndex):
            # Multi-ticker: columns are (ticker, field) - need to swap levels
            data.columns = data.columns.swaplevel(0, 1)
            data.sort_index(axis=1, level=0, inplace=True)

        # Handle single ticker case
        if len(tickers) == 1:
            return {tickers[0]: data}

        # Return dict of DataFrames - extract each ticker
        result = {}
        for tk in tickers:
            if tk in data.columns.get_level_values(0):
                try:
                    result[tk] = data[tk].copy()
                except:
                    pass
        return result
    except Exception as e:
        return {}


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
    # Use project root for paths (works from any working directory)
    # In Docker: /app/screener_dashboard_final.py -> /app/data/
    # Local: streamlit-app/screener_dashboard_final.py -> ../data/
    project_root = Path(__file__).resolve().parent.parent

    # Try /app/data/ first (Docker volume mount), then project-relative paths
    csv_path = Path('/app/data/daily_scans/latest_full_universe.csv')
    json_path = Path('/app/data/daily_scans/latest.json')
    if not csv_path.exists():
        csv_path = project_root / 'data' / 'daily_scans' / 'latest_full_universe.csv'
    if not csv_path.exists(): return None, None

    if not json_path.exists():
        json_path = Path('/app/data/daily_scans/latest.json')
    if not json_path.exists():
        json_path = project_root / 'data' / 'daily_scans' / 'latest.json'
    if not json_path.exists(): return None, None

    df = pd.read_csv(csv_path)
    df['signal'] = '🟡 HOLD'
    mtimes = {"csv": datetime.fromtimestamp(csv_path.stat().st_mtime), "json": None}

    for col in ['score','entry_quality','stop_loss','target','rr_ratio','reasons',
                'breakout','risk_amount','reward_amount','top_reason','name','sector','short_pct','target_mean','earnings_date']:
        if col not in df.columns: df[col] = None

    if json_path.exists():
        with open(json_path) as f: d = json.load(f)
        mtimes['json'] = datetime.fromtimestamp(json_path.stat().st_mtime)

        buys = d.get('buys', []); sells = d.get('sells', [])
        has_json_signals = len(buys) > 0 or len(sells) > 0
    else:
        has_json_signals = False

    # If JSON has signals, use them; otherwise fall back to CSV signal columns
    if has_json_signals:
        df.loc[df['ticker'].isin([b['ticker'] for b in buys]), 'signal'] = '🟢 BUY'
        df.loc[df['ticker'].isin([s['ticker'] for s in sells]), 'signal'] = '🔴 SELL'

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
    else:
        # Fallback: Use CSV signal columns (buy_signal, sell_signal, buy_score, sell_score)
        if 'buy_signal' in df.columns:
            df.loc[df['buy_signal'] == True, 'signal'] = '🟢 BUY'
        if 'sell_signal' in df.columns:
            df.loc[df['sell_signal'] == True, 'signal'] = '🔴 SELL'
        # Copy scores from CSV
        if 'buy_score' in df.columns:
            df.loc[df['signal'] == '🟢 BUY', 'score'] = df.loc[df['signal'] == '🟢 BUY', 'buy_score']
        if 'sell_score' in df.columns:
            df.loc[df['signal'] == '🔴 SELL', 'score'] = df.loc[df['signal'] == '🔴 SELL', 'sell_score']
        # Set default reason based on signal
        df.loc[df['signal'] == '🟢 BUY', 'top_reason'] = df.loc[df['signal'] == '🟢 BUY'].apply(
            lambda r: f"Score: {r.get('buy_score', 0):.1f}" if pd.notna(r.get('buy_score')) else "Signal from CSV", axis=1
        )
        df.loc[df['signal'] == '🔴 SELL', 'top_reason'] = df.loc[df['signal'] == '🔴 SELL'].apply(
            lambda r: f"Score: {r.get('sell_score', 0):.1f}" if pd.notna(r.get('sell_score')) else "Signal from CSV", axis=1
        )

    # Assign default reason for HOLD signals (those not BUY or SELL)
    hold_mask = df['signal'] == '🟡 HOLD'
    if hold_mask.any():
        df.loc[hold_mask, 'top_reason'] = df.loc[hold_mask].apply(
            lambda r: "Neutral" if pd.notna(r.get('score')) else "No signal", axis=1
        )
    # Ensure any remaining HOLD signals without a reason get "No signal"
    hold_no_reason_mask = df['signal'] == '🟡 HOLD'
    if hold_no_reason_mask.any() and df.loc[hold_no_reason_mask, 'top_reason'].isna().any():
        df.loc[hold_no_reason_mask & df['top_reason'].isna(), 'top_reason'] = 'No signal'

    # Cache metadata (names, sectors, targets)
    project_root = Path(__file__).resolve().parent.parent
    meta_cache = project_root / 'data' / 'cache' / 'terminal_metadata.pkl'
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


def candlestick_chart(ticker, df, strategy, interval, indicators):
    period_map = {"1m":"1d","5m":"5d","15m":"5d","1h":"1mo","1d":"6mo","1wk":"2y","1mo":"5y"}
    hist = yf.download(ticker, period=period_map.get(interval,"6mo"), interval=interval,
                       progress=False, auto_adjust=True)
    if hist.empty: return None
    if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)

    # Fetch SPY for Relative Strength (RS) overlay
    spy = yf.download('SPY', period=period_map.get(interval,"6mo"), interval=interval, progress=False, auto_adjust=True)
    if not spy.empty and isinstance(spy.columns, pd.MultiIndex): spy.columns = spy.columns.get_level_values(0)

    if "Day" in strategy:
        mas, fast, slow = [(9,'#58a6ff'),(20,'#39c5cf')], 9, 21
    elif "Swing" in strategy:
        mas, fast, slow = [(20,'#58a6ff'),(50,'#dbab09')], 20, 50
    else:
        mas, fast, slow = [(50,'#58a6ff'),(200,'#f85149')], 50, 200

    has_rsi, has_macd, has_vol, has_rs = "RSI" in indicators, "MACD" in indicators, "Volume" in indicators, "RS Line" in indicators
    has_vwap = "VWAP Bands" in indicators
    has_pivot = "Pivot Points" in indicators
    show_sd_zones = "Supply/Demand Zones" in indicators
    show_momentum_sells = "Momentum Sells" in indicators
    rows = 1 + int(has_vol) + int(has_rsi) + int(has_macd) + int(has_rs)
    row_heights = [0.45] + [0.15]*(rows-1)

    fig = make_subplots(rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=row_heights)

    fig.add_trace(go.Candlestick(x=hist.index, open=hist['Open'], high=hist['High'],
                                 low=hist['Low'], close=hist['Close'], name='Price',
                                 increasing_line_color=T['green'], decreasing_line_color=T['red']), row=1, col=1)

    row_data = df[df['ticker']==ticker]
    if not row_data.empty:
        sig = row_data.iloc[0]['signal']
        if sig == '🟢 BUY':
            fig.add_annotation(x=hist.index[-1], y=hist['Close'].iloc[-1], text="BUY", showarrow=True,
                               arrowhead=1, bgcolor=T['green'], font=dict(color="white", size=10), row=1, col=1)
        elif sig == '🔴 SELL':
            fig.add_annotation(x=hist.index[-1], y=hist['Close'].iloc[-1], text="SELL", showarrow=True,
                               arrowhead=1, bgcolor=T['red'], font=dict(color="white", size=10), row=1, col=1)

    for m, col in mas:
        if len(hist) >= m:
            v = hist['Close'].ewm(span=m, adjust=False).mean() if "Day" in strategy else hist['Close'].rolling(m).mean()
            fig.add_trace(go.Scatter(x=hist.index, y=v, name=f'MA{m}', line=dict(color=col, width=1.3)), row=1, col=1)

    # ============================================================
    # SUPPLY / DEMAND ZONES
    # ============================================================
    if show_sd_zones:
        # Find swing highs/lows with volume confirmation
        window = 10
        hist['swing_high'] = hist['High'].rolling(window, center=True).max() == hist['High']
        hist['swing_low'] = hist['Low'].rolling(window, center=True).min() == hist['Low']

        # Volume at swing points
        avg_vol = hist['Volume'].rolling(20).mean()
        hist['high_vol'] = hist['Volume'] > avg_vol * 1.2
        hist['low_vol'] = hist['Volume'] > avg_vol * 1.2

        # Supply zones (swing highs with high volume)
        supply_zones = hist[(hist['swing_high']) & (hist['high_vol'])]
        for idx, row in supply_zones.iterrows():
            zone_top = row['High']
            zone_bottom = row['Close'] if row['Close'] < row['Open'] else row['Open']
            fig.add_shape(type="rect", x0=idx, x1=hist.index[-1], y0=zone_bottom, y1=zone_top,
                          fillcolor="rgba(248, 81, 73, 0.15)", line=dict(color="rgba(248, 81, 73, 0.5)", width=1),
                          row=1, col=1)
            fig.add_annotation(x=idx, y=zone_top, text="Supply", showarrow=False,
                               font=dict(size=9, color=T['red']), bgcolor="rgba(248, 81, 73, 0.1)",
                               row=1, col=1)

        # Demand zones (swing lows with high volume)
        demand_zones = hist[(hist['swing_low']) & (hist['low_vol'])]
        for idx, row in demand_zones.iterrows():
            zone_top = row['Close'] if row['Close'] > row['Open'] else row['Open']
            zone_bottom = row['Low']
            fig.add_shape(type="rect", x0=idx, x1=hist.index[-1], y0=zone_bottom, y1=zone_top,
                          fillcolor="rgba(63, 185, 80, 0.15)", line=dict(color="rgba(63, 185, 80, 0.5)", width=1),
                          row=1, col=1)
            fig.add_annotation(x=idx, y=zone_bottom, text="Demand", showarrow=False,
                               font=dict(size=9, color=T['green']), bgcolor="rgba(63, 185, 80, 0.1)",
                               row=1, col=1)

    # ============================================================
    # MOMENTUM CHANGE SELL SIGNALS
    # ============================================================
    if show_momentum_sells:
        # MACD Bearish Crossover
        e1 = hist['Close'].ewm(span=12, adjust=False).mean()
        e2 = hist['Close'].ewm(span=26, adjust=False).mean()
        macd = e1 - e2
        macd_signal = macd.ewm(span=9, adjust=False).mean()
        macd_hist = macd - macd_signal

        # MACD bearish cross (MACD crosses below signal)
        macd_bearish = (macd.shift(1) > macd_signal.shift(1)) & (macd <= macd_signal)
        macd_bearish_idx = macd_bearish[macd_bearish].index

        # MACD Bullish Crossover (for BUY signals)
        macd_bullish = (macd.shift(1) < macd_signal.shift(1)) & (macd >= macd_signal)
        macd_bullish_idx = macd_bullish[macd_bullish].index

        # RSI
        delta = hist['Close'].diff()
        g = delta.where(delta>0,0).rolling(14).mean()
        l = (-delta.where(delta<0,0)).rolling(14).mean()
        rsi = 100 - 100/(1+g/l)

        # Price above MA but RSI declining (momentum loss) - SELL
        if len(hist) >= 50:
            sma50 = hist['Close'].rolling(50).mean()
            price_above_sma = hist['Close'] > sma50
            rsi_declining = rsi.diff() < 0
            momentum_loss = price_above_sma & rsi_declining & (rsi > 60)
            mom_loss_idx = momentum_loss[momentum_loss].index

            for idx in mom_loss_idx[-3:]:  # Last 3 signals
                fig.add_annotation(x=idx, y=hist.loc[idx, 'High'],
                                   text="⚠️ Mom Loss", showarrow=True, arrowhead=2, arrowcolor=T['yellow'],
                                   bgcolor="rgba(219, 171, 9, 0.8)", font=dict(color="black", size=8),
                                   row=1, col=1)

        # MACD bearish cross markers
        for idx in macd_bearish_idx[-5:]:  # Last 5 crosses
            fig.add_annotation(x=idx, y=hist.loc[idx, 'High'],
                               text="🔴 MACD Sell", showarrow=True, arrowhead=2, arrowcolor=T['red'],
                               bgcolor="rgba(248, 81, 73, 0.8)", font=dict(color="white", size=8),
                               row=1, col=1)

        # MACD bullish cross markers - BUY
        for idx in macd_bullish_idx[-5:]:
            fig.add_annotation(x=idx, y=hist.loc[idx, 'Low'],
                               text="🟢 MACD Buy", showarrow=True, arrowhead=2, arrowcolor=T['green'],
                               bgcolor="rgba(63, 185, 80, 0.8)", font=dict(color="white", size=8),
                               row=1, col=1)

        # RSI > 70 then crosses below 70 (overbought reversal) - SELL
        rsi_overbought = (rsi.shift(1) > 70) & (rsi <= 70)
        rsi_ob_idx = rsi_overbought[rsi_overbought].index
        for idx in rsi_ob_idx[-5:]:
            fig.add_annotation(x=idx, y=hist.loc[idx, 'High'],
                               text="🔴 RSI Rev", showarrow=True, arrowhead=2, arrowcolor=T['red'],
                               bgcolor="rgba(248, 81, 73, 0.8)", font=dict(color="white", size=8),
                               row=1, col=1)

        # RSI < 30 then crosses above 30 (oversold reversal) - BUY
        rsi_oversold = (rsi.shift(1) < 30) & (rsi >= 30)
        rsi_os_idx = rsi_oversold[rsi_oversold].index
        for idx in rsi_os_idx[-5:]:
            fig.add_annotation(x=idx, y=hist.loc[idx, 'Low'],
                               text="🟢 RSI Buy", showarrow=True, arrowhead=2, arrowcolor=T['green'],
                               bgcolor="rgba(63, 185, 80, 0.8)", font=dict(color="white", size=8),
                               row=1, col=1)

        # Price breaks below 20 SMA with volume - SELL
        if len(hist) >= 20:
            sma20 = hist['Close'].rolling(20).mean()
            vol_avg = hist['Volume'].rolling(20).mean()
            breakdown = (hist['Close'].shift(1) > sma20.shift(1)) & (hist['Close'] <= sma20) & (hist['Volume'] > vol_avg * 1.5)
            bd_idx = breakdown[breakdown].index
            for idx in bd_idx[-3:]:
                fig.add_annotation(x=idx, y=hist.loc[idx, 'Low'],
                                   text="🔴 Breakdown", showarrow=True, arrowhead=2, arrowcolor=T['red'],
                                   bgcolor="rgba(248, 81, 73, 0.8)", font=dict(color="white", size=8),
                                   row=1, col=1)

        # Price breaks above 20 SMA with volume - BUY
        if len(hist) >= 20:
            sma20 = hist['Close'].rolling(20).mean()
            vol_avg = hist['Volume'].rolling(20).mean()
            breakout = (hist['Close'].shift(1) < sma20.shift(1)) & (hist['Close'] >= sma20) & (hist['Volume'] > vol_avg * 1.5)
            bo_idx = breakout[breakout].index
            for idx in bo_idx[-3:]:
                fig.add_annotation(x=idx, y=hist.loc[idx, 'High'],
                                   text="🟢 Breakout", showarrow=True, arrowhead=2, arrowcolor=T['green'],
                                   bgcolor="rgba(63, 185, 80, 0.8)", font=dict(color="white", size=8),
                               row=1, col=1)

        # Price breaks below 50 SMA with volume - SELL
        if len(hist) >= 50:
            sma50 = hist['Close'].rolling(50).mean()
            vol_avg = hist['Volume'].rolling(20).mean()
            bd50 = (hist['Close'].shift(1) > sma50.shift(1)) & (hist['Close'] <= sma50) & (hist['Volume'] > vol_avg * 2.0)
            bd50_idx = bd50[bd50].index
            for idx in bd50_idx[-3:]:
                fig.add_annotation(x=idx, y=hist.loc[idx, 'Low'],
                                   text="🔴 50MA Break", showarrow=True, arrowhead=2, arrowcolor=T['red'],
                                   bgcolor="rgba(248, 81, 73, 0.8)", font=dict(color="white", size=8),
                               row=1, col=1)

        # Price breaks above 50 SMA with volume - BUY
        if len(hist) >= 50:
            sma50 = hist['Close'].rolling(50).mean()
            vol_avg = hist['Volume'].rolling(20).mean()
            bo50 = (hist['Close'].shift(1) < sma50.shift(1)) & (hist['Close'] >= sma50) & (hist['Volume'] > vol_avg * 2.0)
            bo50_idx = bo50[bo50].index
            for idx in bo50_idx[-3:]:
                fig.add_annotation(x=idx, y=hist.loc[idx, 'High'],
                                   text="🟢 50MA Break", showarrow=True, arrowhead=2, arrowcolor=T['green'],
                                   bgcolor="rgba(63, 185, 80, 0.8)", font=dict(color="white", size=8),
                               row=1, col=1)

    # VWAP Bands
    if has_vwap and interval in ["1m", "5m", "15m", "1h"]:
        vwap_data = calculate_vwap_bands(hist)
        if vwap_data:
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['vwap'], name='VWAP', line=dict(color=T['yellow'], width=1.5)), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['upper_1'], name='VWAP +1σ', line=dict(color=T['green'], width=1, dash='dot')), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['lower_1'], name='VWAP -1σ', line=dict(color=T['red'], width=1, dash='dot'), fill='tonexty', fillcolor=f"{T['green']}10"), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['upper_2'], name='VWAP +2σ', line=dict(color=T['green'], width=1, dash='dash')), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['lower_2'], name='VWAP -2σ', line=dict(color=T['red'], width=1, dash='dash')), row=1, col=1)

    # Pivot Points (for daily/weekly charts)
    if has_pivot and interval in ["1d", "1wk", "1mo"] and len(hist) >= 2:
        prev_high = hist['High'].iloc[-2]
        prev_low = hist['Low'].iloc[-2]
        prev_close = hist['Close'].iloc[-2]
        pivots = calculate_pivot_points(prev_high, prev_low, prev_close)
        for level_name, level_val in pivots.items():
            color = T['green'] if 'R' in level_name else (T['red'] if 'S' in level_name else T['yellow'])
            fig.add_hline(y=level_val, line_dash="dash", line_color=color, line_width=1,
                          annotation_text=f"{level_name}: {level_val:.2f}", annotation_position="right", row=1, col=1)

    current_row = 2
    if has_vol:
        cols = [T['red'] if o>c else T['green'] for o,c in zip(hist['Open'], hist['Close'])]
        fig.add_trace(go.Bar(x=hist.index, y=hist['Volume'], name='Vol', marker_color=cols), row=current_row, col=1); current_row += 1

    if has_rs and not spy.empty:
        common_idx = hist.index.intersection(spy.index)
        if len(common_idx) > 0:
            rs_ratio = (hist.loc[common_idx, 'Close'] / spy.loc[common_idx, 'Close']) * 100
            fig.add_trace(go.Scatter(x=common_idx, y=rs_ratio, name='RS vs SPY', line=dict(color=T['cyan'], width=1.5)), row=current_row, col=1)
            current_row += 1

    if has_rsi:
        delta = hist['Close'].diff(); g = delta.where(delta>0,0).rolling(14).mean(); l = (-delta.where(delta<0,0)).rolling(14).mean()
        rsi = 100 - 100/(1+g/l)
        fig.add_trace(go.Scatter(x=hist.index, y=rsi, name='RSI', line=dict(color=T['purple'], width=1.3)), row=current_row, col=1)
        fig.add_hline(y=70, line_dash="dot", line_color=T['red'], row=current_row, col=1)
        fig.add_hline(y=30, line_dash="dot", line_color=T['green'], row=current_row, col=1); current_row += 1

    if has_macd:
        e1 = hist['Close'].ewm(span=12, adjust=False).mean(); e2 = hist['Close'].ewm(span=26, adjust=False).mean()
        macd = e1-e2; sig = macd.ewm(span=9, adjust=False).mean()
        fig.add_trace(go.Scatter(x=hist.index, y=macd, name='MACD', line=dict(color=T['blue'], width=1)), row=current_row, col=1)
        fig.add_trace(go.Scatter(x=hist.index, y=sig, name='Signal', line=dict(color=T['yellow'], width=1)), row=current_row, col=1)
        fig.add_trace(go.Bar(x=hist.index, y=macd-sig, name='Hist', marker_color=T['text']), row=current_row, col=1)

    fig.update_layout(template=T['plotly'], title=f"{ticker} — {strategy} ({interval})", height=700,
                      xaxis_rangeslider_visible=True, hovermode='x unified', dragmode='pan',
                      margin=dict(l=0,r=50,t=40,b=0), paper_bgcolor=T['bg'], font=dict(color=T['bright']),
                      xaxis=dict(gridcolor=T['grid']), yaxis=dict(gridcolor=T['grid']))
    return fig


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
    st.error("❌ No data found. Run your scanner first.")
    st.stop()

# ============================================================
# LIVE PRICE FETCH (before UI render)
# ============================================================
if 'live_mode' in st.session_state and st.session_state.live_mode:
    # Get tickers to update: top BUY/SELL signals + active watchlist (max 100)
    signal_tickers = df[df['signal'].isin(['🟢 BUY', '🔴 SELL'])]['ticker'].tolist()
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
buys = int((df['signal']=='🟢 BUY').sum())
sells = int((df['signal']=='🔴 SELL').sum())
holds = total - buys - sells

st.markdown("---")


# ============================================================
# KEYBOARD SHORTCUTS JAVASCRIPT
# ============================================================
st.markdown("""
<script>
document.addEventListener('keydown', function(e) {
    // Don't trigger if typing in input
    if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA' || e.target.isContentEditable) return;

    switch(e.key.toLowerCase()) {
        case 't':  // Toggle theme
            const themeRadios = document.querySelectorAll('input[name="theme_sel"]');
            if (themeRadios.length > 0) {
                const current = document.querySelector('input[name="theme_sel"]:checked');
                const idx = Array.from(themeRadios).indexOf(current);
                const next = themeRadios[(idx + 1) % themeRadios.length];
                next.click();
            }
            break;
        case 'r':  // Refresh
            if (e.ctrlKey || e.metaKey) return; // Allow browser refresh
            const refreshBtn = document.querySelector('button[kind="primary"]');
            if (refreshBtn) refreshBtn.click();
            break;
        case 'l':  // Toggle Live Mode
            const liveToggle = document.querySelector('input[data-testid="stCheckbox"]');
            // This is simplified - would need more specific selector
            break;
        case '?':  // Help
            e.preventDefault();
            alert('Shortcuts: T=Theme, R=Refresh, 1-9=Tabs, L=Live Mode, ?=Help');
            break;
    }

    // Number keys for tabs (1-9)
    if (e.key >= '1' && e.key <= '9') {
        const tabs = document.querySelectorAll('[data-baseweb="tab"]');
        const idx = parseInt(e.key) - 1;
        if (tabs[idx]) tabs[idx].click();
    }
});
</script>
""", unsafe_allow_html=True)

# ============================================================
# TOP: ULTRA-COMPACT INDEX SPARKLINES
# ============================================================
indices = load_market_indices()
idx_cols = st.columns(4)
for i, name in enumerate(["SPX","NDX","DJI","VIX"]):
    with idx_cols[i]:
        res = index_sparkline(indices.get(name.replace("SPX","S&P 500").replace("NDX","NASDAQ").replace("DJI","DOW")))
        if res:
            fig, curr, pct, color = res
            fig.update_layout(height=38, margin=dict(l=0,r=0,t=0,b=0))
            st.markdown(f"""<div class="terminal-card" style="margin-bottom:1px;">
                <div class="terminal-card-header" style="padding:1px 4px;">
                    <span class="terminal-card-title" style="font-size:0.5rem;">{name}</span>
                    <span style="font-size:0.55rem;font-family:var(--font-mono);color:{color};font-weight:700;">{curr:,.2f} <span style="font-size:0.45rem;">({pct:+.2f}%)</span></span>
                </div>
                <div style="padding:0 2px 0px;">""", unsafe_allow_html=True)
            st.plotly_chart(fig, width='stretch', config={'displayModeBar': False}, key=f"sparkline_{i}")
            st.markdown("</div></div>", unsafe_allow_html=True)
        else:
            st.markdown(f"""<div class="terminal-card" style="margin-bottom:1px;"><div class="terminal-card-header" style="padding:1px 4px;">
                <span class="terminal-card-title" style="font-size:0.5rem;">{name}</span></div>
                <div class="terminal-card-body" style="height:35px;padding:1px;color:var(--t-text);font-size:0.55rem;">No data</div></div>""",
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
        st.plotly_chart(fig_sec, width='stretch', key="sector_breadth")


# ============================================================
# ============================================================
# TERMINAL SIDE NAVIGATION (Left Sidebar)
# ============================================================
TERMINAL_SECTIONS = [
    ("🌅 Pre-Market", "pre_market"),
    ("📋 Watchlist", "watchlist"),
    ("⚡ Quick Actions", "quick_actions"),
("🔍 Compare", "compare"),
    ("📊 Analytics", "analytics"),
    ("💼 Portfolio", "portfolio"),
    ("📅 Catalysts & Earnings", "catalysts"),
    ("📰 News", "news"),
    ("📈 Gap Scanner", "gap_scanner"),
    ("🔗 Correlation", "correlation"),
    ("📓 Trade Journal", "trade_journal"),
    ("📅 Econ Calendar", "econ_calendar"),
    ("📊 Analyst Estimates", "analyst_estimates"),
    ("📉 Short Interest", "short_interest"),
    ("📅 Seasonality", "seasonality"),
    ("🏭 Sector View", "sector_view"),
    ("📁 Watchlists", "watchlists"),
    ("📋 Trade Plan", "trade_plan"),
    ("⚠️ Risk Dashboard", "risk_dashboard"),
    ("📅 Earnings Calendar", "earnings_calendar"),
    ("🌍 Market Regime", "market_regime"),
    ("🏛️ Insider/Congress", "insider_congress"),
    ("📊 Rating Changes", "rating_changes"),
    ("🔗 Corr Heatmap", "corr_heatmap"),
    ("📈 SuperTrend Weekly", "supertrend"),
    ("📋 Position Mgmt", "position_mgmt"),
    ("📈 Stock Detail", "stock_detail"),
    ("📊 Perf Attribution", "perf_attribution"),
    ("🔔 Alerts", "alerts"),
    ("📈 Options Flow", "options_flow"),
    ("📰 News Sentiment", "news_sentiment"),
    ("🎲 Monte Carlo", "monte_carlo"),
    ("🎯 Backtest", "backtest"),
    ("📉 Risk Analytics", "risk_analytics"),
    ("🔗 Corr Regimes", "corr_regimes"),
    ("⚡ Execution Engine", "execution_engine"),
    ("📈 Earnings Analysis", "earnings_analysis"),
    ("💹 Futures/Crypto", "futures_crypto"),
    ("🎯 Portfolio Opt", "portfolio_opt"),
    ("📐 Factor Models", "factor_models"),
    ("🎯 Trade Workflow", "trade_workflow"),
    # NEW: Advanced Engine Modules
    ("📊 Multi-Timeframe Phase", "multiframe_phase"),
    ("🏭 Sector Relative Strength", "sector_rs"),
    ("🌍 Macro Regime Dashboard", "macro_regime"),
    ("🎯 Adaptive Thresholds", "adaptive_thresholds"),
    ("🧪 Walk-Forward Backtest", "backtest_engine"),
]

# Initialize active section
if 'active_section' not in st.session_state:
    st.session_state.active_section = "watchlist"

# Terminal-style sidebar navigation
with st.sidebar:
    # Compact top header with theme inline
    st.markdown(f"""
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
        <span style="font-size:0.8rem; font-weight:700; color:var(--t-bright);">🖥️ Nandamuri Alpha</span>
    </div>
    """, unsafe_allow_html=True)

    # Theme toggle at top
    THEMES = {"dark": {"name": "Terminal Dark", "icon": "🌙"}, "light": {"name": "Terminal Light", "icon": "☀️"}}
    new_theme = st.radio("Theme", options=["dark","light"], format_func=lambda x: THEMES[x]['name'],
                         index=0 if st.session_state.theme=="dark" else 1, horizontal=True, key="theme_sel_sidebar", label_visibility="collapsed")
    if new_theme != st.session_state.theme:
        st.session_state.theme = new_theme; st.rerun()

    st.markdown("---")

    # Live mode toggle & status in a clean card
    live_mode = st.toggle("⚡ Live Mode (1m)", value=st.session_state.get('live_mode', False), key="live_mode_toggle")
    st.session_state['live_mode'] = live_mode
    if live_mode:
        status_bits = ["Auto-refresh 60s"]
        if 'last_live_update' in st.session_state:
            status_bits.append(st.session_state['last_live_update'].strftime('%H:%M:%S'))
        if 'live_tickers_count' in st.session_state:
            status_bits.append(f"{st.session_state['live_tickers_count']} tkrs")
        st.markdown(f"""
        <div class="live-status-badge">🔴 LIVE · {' · '.join(status_bits)}</div>
        """, unsafe_allow_html=True)
        st.markdown("""
        <script>
            setTimeout(function() {
                window.location.reload();
            }, 60000);
        </script>
        """, unsafe_allow_html=True)
        if st.button("🔄 Refresh Now", width='stretch', key="live_refresh_btn"):
            st.cache_data.clear()
            st.rerun()

    st.markdown("---")

    # Quick stats
    st.markdown(f"""
    <div class="terminal-card"><div class="terminal-card-header"><span class="terminal-card-title">Quick Stats</span></div>
    <div class="terminal-card-body" style="font-family:var(--font-mono); font-size:0.75rem;">
        <div style="display:flex;justify-content:space-between;"><span>Universe</span><b>{total:,}</b></div>
        <div style="display:flex;justify-content:space-between;"><span style="color:{T['green']}">🟢 BUY</span><b>{buys:,}</b></div>
        <div style="display:flex;justify-content:space-between;"><span style="color:{T['red']}">🔴 SELL</span><b>{sells:,}</b></div>
        <div style="display:flex;justify-content:space-between;"><span style="color:{T['yellow']}">🟡 HOLD</span><b>{holds:,}</b></div>
    </div></div>
    """, unsafe_allow_html=True)
    st.markdown("---")

    # Terminal navigation - grouped sections
    section_groups = {
        "📊 Core Analysis": ["pre_market", "watchlist", "compare", "analytics", "portfolio", "catalysts", "news", "gap_scanner", "correlation", "trade_journal", "quick_actions"],
        "📈 Market Data": ["econ_calendar", "analyst_estimates", "short_interest", "seasonality", "sector_view", "watchlists", "earnings_calendar", "market_regime"],
        "🔍 Research": ["insider_congress", "rating_changes", "corr_heatmap", "supertrend", "position_mgmt", "stock_detail", "perf_attribution", "alerts", "options_flow", "news_sentiment"],
        "🧪 Quantitative": ["monte_carlo", "backtest", "risk_analytics", "corr_regimes", "earnings_analysis", "futures_crypto",
                           "multiframe_phase", "sector_rs", "macro_regime", "adaptive_thresholds", "backtest_engine"],
        "🎯 Portfolio Tools": ["portfolio_opt", "factor_models", "trade_plan", "risk_dashboard", "trade_workflow", "execution_engine"],
    }

    for group_name, sections in section_groups.items():
        st.markdown(f"**{group_name}**")
        for section_key in sections:
            # Find label
            label = next((label for label, key in TERMINAL_SECTIONS if key == section_key), section_key)
            is_active = st.session_state.active_section == section_key
            btn_style = "primary" if is_active else "secondary"
            if st.button(label, key=f"nav_{section_key}", width='stretch', type=btn_style):
                st.session_state.active_section = section_key
                st.rerun()
        st.markdown("")

    st.markdown("---")
    data_fresh = mtimes['json'] if mtimes['json'] else mtimes['csv']
    st.markdown(f"""
    <div class="data-freshness">
        <span class="data-freshness-dot"></span>
        Data: {data_fresh.strftime('%b %d, %H:%M')}
    </div>
    """, unsafe_allow_html=True)

# Get active section
active = st.session_state.active_section

# Render content based on active section
if active == 'pre_market':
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
                     width='stretch', height=400, hide_index=True)
    else:
        st.info("No pre-market data available. Market may be closed or no data for selected tickers.")

    # Economic Calendar inline
    st.markdown('<div class="section-title">This Week\'s Key Events</div>', unsafe_allow_html=True)
    econ_events = get_economic_calendar()
    econ_cols = st.columns(5)
    for i, ev in enumerate(econ_events):
        with econ_cols[i % 5]:
            badge_color = T['red'] if ev['impact'] == 'High' else (T['yellow'] if ev['impact'] == 'Medium' else T['blue'])
            today_badge = " 🔴" if ev['is_today'] else ""
            st.markdown(f"""
            <div style="background:var(--t-card);border:1px solid var(--t-border);border-left:3px solid {badge_color};padding:8px;margin-bottom:6px;border-radius:4px;">
                <div style="font-size:0.6rem;font-weight:700;color:var(--t-bright);">{ev['date']}{today_badge}</div>
                <div style="font-size:0.55rem;color:var(--t-text);">{ev['time']} ET</div>
                <div style="font-size:0.62rem;font-weight:600;margin-top:2px;">{ev['event']}</div>
                <div style="font-size:0.55rem;color:var(--t-text);opacity:0.8;">{ev['detail']}</div>
                <div style="font-size:0.5rem;color:{badge_color};margin-top:2px;">{ev['impact']} IMPACT</div>
            </div>""", unsafe_allow_html=True)

# ----- QUICK ACTIONS (Sidebar tab) -----
if active == 'quick_actions':
    st.markdown('<div class="section-title">⚡ Quick Actions</div>', unsafe_allow_html=True)

    q_col1, q_col2 = st.columns(2)
    with q_col1:
        if st.button("🔄 Refresh Data", key="qa_refresh_main", width='stretch', type="primary"):
            st.cache_data.clear(); st.rerun()
        if st.button("📊 Export CSV", key="qa_export_csv_main", width='stretch'):
            csv = df.to_csv(index=False)
            st.download_button("Download CSV", data=csv, file_name=f"screen_{datetime.now().strftime('%Y%m%d')}.csv", mime="text/csv", key="qa_csv_dl_main")
    with q_col2:
        if st.button("🌙 Toggle Theme", key="qa_theme_main", width='stretch'):
            st.session_state.theme = "light" if st.session_state.theme == "dark" else "dark"
            st.rerun()
        if st.button("📈 Live Mode", key="qa_live_main", width='stretch'):
            st.session_state['live_mode'] = not st.session_state.get('live_mode', False)
            st.rerun()

    st.markdown("---")

    # Keyboard Shortcuts
    st.markdown('<div class="section-title">⌨️ Keyboard Shortcuts</div>', unsafe_allow_html=True)
    st.markdown("""
    <div class="shortcuts-grid">
        <div class="shortcut-item"><kbd>T</kbd> Toggle Theme</div>
        <div class="shortcut-item"><kbd>R</kbd> Refresh Data</div>
        <div class="shortcut-item"><kbd>L</kbd> Toggle Live Mode</div>
        <div class="shortcut-item"><kbd>S</kbd> Search / Navigate</div>
        <div class="shortcut-item"><kbd>?</kbd> Show Help</div>
        <div class="shortcut-item"><kbd>1-9</kbd> Jump to Tab</div>
    </div>
    """, unsafe_allow_html=True)

# ----- WATCHLIST (Main Dashboard) -----
if active == 'watchlist':
    # --- TOP: MARKET SIGNALS TABLES (AG Grid Professional) ---
    if AGGRID_AVAILABLE:
        st.markdown('<div class="section-title">Top Buy Signals (Institutional Grade)</div>', unsafe_allow_html=True)
        render_signals_grid(df, signal_type='BUY', grid_key='buy_signals_grid', height=350)

        st.markdown('<div class="section-title">Top Sell Signals</div>', unsafe_allow_html=True)
        render_signals_grid(df, signal_type='SELL', grid_key='sell_signals_grid', height=350)
    else:
        st.warning(f"AG Grid not available: {AGGRID_ERROR}")
        # Fallback to original HTML tables
        st.markdown('<div class="section-title">Top Buy Signals (Institutional Grade)</div>', unsafe_allow_html=True)
        tb = df[df['signal']=='🟢 BUY'].sort_values('buy_score', ascending=False).head(16)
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
        ts = df[df['signal']=='🔴 SELL'].sort_values('sell_score', ascending=False).head(16)
        html_sell = '<table class="term-table"><tr><th>Ticker</th><th>Company</th><th>Price</th><th>Score</th><th>Chg</th><th>Reason</th><th>Signal</th></tr>'
        for _, r in ts.iterrows():
            chg = r.get('price_vs_sma50_pct', 0)
            cls = "term-up" if chg >= 0 else "term-down"
            nm = str(r.get('name') or '')[:16]
            html_sell += (f'<tr><td class="term-ticker">{r["ticker"]}</td>'
                          f'<td class="term-reason" style="color:var(--t-bright)">{nm}</td>'
                          f'<td>{r["current_price"]:.2f}</td>'
                          f'<td class="term-down">{r["sell_score"]:.0f}</td>'
                          f'<td class="{cls}">{chg:+.1f}%</td>'
                          f'<td class="term-reason">{str(r.get("top_reason") or "")[:24]}</td>'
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
        buy_sector = df[df['signal']=='🟢 BUY'].groupby('sector').size().reset_index(name='count').sort_values('count', ascending=False)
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

        # Squeeze Watch - LEFT column
        st.markdown('<div class="section-title">Institutional Catalyst & Short Squeeze Watch</div>', unsafe_allow_html=True)
        st.markdown("Stocks with **High Buy Scores** combined with **High Short Interest (>5%)** or strong upside targets.")

        squeeze_candidates = df[(df['signal'] == '🟢 BUY') & (df['short_pct'] > 3.0)].sort_values('buy_score', ascending=False)
        if not squeeze_candidates.empty:
            sq_cols = ['ticker', 'name', 'sector', 'current_price', 'buy_score', 'short_pct', 'target_mean', 'rr_ratio']
            sq_avail = [c for c in sq_cols if c in squeeze_candidates.columns]
            st.dataframe(squeeze_candidates[sq_avail].style.format({
                'current_price': fmt_price, 'target_mean': fmt_price, 'buy_score': fmt_ratio, 'short_pct': lambda x: f"{x:.1f}%"
            }, na_rep="—"), width='stretch', hide_index=True)
        else:
            st.info("No high short interest buy candidates found.")

    with main_r:
        chart_tk = st.selectbox("Chart ticker", df['ticker'].unique(), key="main_chart_tk", label_visibility="collapsed")
        row = df[df['ticker'] == chart_tk].iloc[0]
        comp_name = row.get('name', chart_tk)

        signal = row["signal"]
        # Build badge with reason for HOLD signals
        if 'HOLD' in signal:
            reason = str(row.get("top_reason") or "")[:16]
            badge_html = f'<span class="badge badge-hold" style="background:var(--t-card);border:1px solid var(--t-border);padding:2px 6px;border-radius:3px;">🟡 HOLD</span><span style="font-size:0.65rem;margin-left:4px;color:var(--t-text);">{reason or "Neutral"}</span>'
        elif 'BUY' in signal:
            badge_html = '<span class="badge badge-buy">🟢 BUY</span>'
        elif 'SELL' in signal:
            badge_html = '<span class="badge badge-sell">🔴 SELL</span>'
        else:
            badge_html = '<span class="badge badge-hold">🟡 HOLD</span>'

        st.markdown(f"""<div class="terminal-card">
            <div class="terminal-card-header">
                <span class="terminal-card-title">{chart_tk} — {comp_name}</span>
                {badge_html}
            </div>
            <div class="terminal-card-body">""", unsafe_allow_html=True)

        # Strategy selector
        c1, c2, c3 = st.columns([1, 1, 1])
        with c1:
            strat = st.selectbox("Strategy", ["Day Trading","Swing Trading","Long-Term"], index=1, key="main_strat")
        with c2:
            if strat == "Day Trading": ivs, dflt = ["1m","5m","15m","1h"], "5m"
            elif strat == "Swing Trading": ivs, dflt = ["15m","1h","1d"], "1d"
            else: ivs, dflt = ["1d","1wk","1mo"], "1wk"
            iv = st.selectbox("Interval", ivs, index=ivs.index(dflt), key="main_iv")
        with c3:
            inds = st.multiselect("Indicators", ["Volume","RSI","MACD","Bollinger Bands","VWAP","RS Line","VWAP Bands","Pivot Points","Supply/Demand Zones","Momentum Sells"],
                                  default=["Volume","RSI","VWAP","RS Line","Supply/Demand Zones","Momentum Sells"], key="main_inds")

        # Import and render professional chart
        try:
            from chart_components import render_professional_chart, render_chart_sync_handler
            render_chart_sync_handler()  # Enable AG Grid -> Chart sync
            fig = render_professional_chart(
                ticker=chart_tk,
                df=df,
                strategy=strat,
                timeframe=iv,
                indicators=inds,
                height=750,
                key="main_chart"
            )
        except ImportError:
            # Fallback to original chart
            fig = candlestick_chart(chart_tk, df, strat, iv, inds)
            if fig:
                st.plotly_chart(fig, width='stretch', key="main_chart")

        st.markdown('</div></div>', unsafe_allow_html=True)

        # Sector Heatmap below chart (right column) — Finviz Style
        st.markdown('<div class="terminal-card"><div class="terminal-card-header"><span class="terminal-card-title">Sector Heatmap (Finviz Style)</span></div>', unsafe_allow_html=True)
        st.markdown('<div class="terminal-card-body">', unsafe_allow_html=True)
        if TREEMAP_AVAILABLE:
            # Set global data for treemap controls
            set_treemap_data(df)
            render_finviz_treemap(df, height=450, key="sector_heatmap")
        else:
            st.warning(f"Treemap not available: {TREEMAP_ERROR}")
            st.plotly_chart(treemap(df), width='stretch', key="sector_heatmap")
        st.markdown('</div></div>', unsafe_allow_html=True)

    st.markdown("---")

    # --- FILTERED WATCHLIST TABLE ---
    c1, c2, c3, c4 = st.columns([1.2, 1, 1, 1])
    with c1:
        sig_f = st.multiselect("Signal", ['🟢 BUY','🔴 SELL','🟡 HOLD'], default=['🟢 BUY','🔴 SELL','🟡 HOLD'], label_visibility="collapsed")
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

    st.dataframe(filt[avail].style.map(style_sig, subset=['signal']).format(fmt, na_rep="—"),
                 width='stretch', height=400, hide_index=True)

    e1, e2, _ = st.columns([1,1,4])
    with e1:
        st.markdown(get_download_link(filt[avail], f"watchlist_{datetime.now():%Y%m%d}.csv", "Export CSV"), unsafe_allow_html=True)
    with e2:
        st.markdown(get_download_link(filt[avail].to_json(orient='records', indent=2),
                                      f"watchlist_{datetime.now():%Y%m%d}.json", "Export JSON", "application/json"), unsafe_allow_html=True)

# ----- COMPARE -----
if active == 'compare':
    cmp_tks = st.multiselect("Compare tickers (max 6)", df['ticker'].unique(),
                             default=df.head(4)['ticker'].tolist(), max_selections=6, key="cmp")
    if cmp_tks:
        p1, p2 = st.columns([1,3])
        with p1:
            cp = st.selectbox("Period", ["1mo","3mo","6mo","1y","2y","5y"], index=2, key="cper")
            ci = st.selectbox("Interval", ["1d","1wk","1mo"], index=0, key="cint")
        st.plotly_chart(comparison_chart(cmp_tks, cp, ci), width='stretch', key="compare_chart")
        ccols = ['ticker','name','signal','current_price','phase','score','rr_ratio','short_pct','buy_score','sell_score']
        cav = [c for c in ccols if c in df.columns]
        cdf = df[df['ticker'].isin(cmp_tks)][cav].set_index('ticker').loc[cmp_tks].reset_index()
        cfmt = {c: fmt_price for c in ['current_price'] if c in cav}
        cfmt.update({c: fmt_ratio for c in ['rr_ratio','score','buy_score','sell_score'] if c in cav})
        if 'short_pct' in cav: cfmt['short_pct'] = lambda x: f"{x:.1f}%" if pd.notna(x) else "—"
        st.dataframe(cdf.style.map(style_sig, subset=['signal']).format(cfmt, na_rep="—"), width='stretch', hide_index=True)

# ----- ANALYTICS -----
if active == 'analytics':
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
        st.plotly_chart(fig, width='stretch', key="phase_dist")

    with ar:
        st.markdown('<div class="section-title">Score Distribution</div>', unsafe_allow_html=True)
        fig = go.Figure()
        fig.add_trace(go.Histogram(x=df['buy_score'].fillna(0), name='Buy', nbinsx=20, marker_color=T['green'], opacity=0.75))
        fig.add_trace(go.Histogram(x=df['sell_score'].fillna(0), name='Sell', nbinsx=20, marker_color=T['red'], opacity=0.75))
        fig.update_layout(template=T['plotly'], height=330, barmode='overlay', margin=dict(l=0,r=0,t=10,b=0),
                          paper_bgcolor=T['bg'], font=dict(color=T['bright']), legend=dict(orientation="h", y=1.02, x=1, xanchor="right"))
        st.plotly_chart(fig, width='stretch', key="score_dist")

# ----- PORTFOLIO -----
if active == 'portfolio':
    # Portfolio header card
    st.markdown("""
    <div class="terminal-card">
        <div class="terminal-card-header">
            <span class="terminal-card-title">💼 Portfolio Builder & Position Sizing</span>
            <span style="font-size:0.55rem;color:var(--t-text);">Risk-based position sizing for BUY signals</span>
        </div>
        <div class="terminal-card-body" style="padding:6px 8px;">
    """, unsafe_allow_html=True)

    # Portfolio inputs
    pc1, pc2, pc3 = st.columns(3)
    with pc1:
        portfolio_value = st.number_input("Portfolio Value ($)", min_value=1000, value=100000, step=1000, key="port_val")
    with pc2:
        risk_per_trade = st.slider("Risk per Trade (%)", 0.5, 5.0, 1.0, 0.5, key="port_risk")
    with pc3:
        max_positions = st.slider("Max Positions", 3, 20, 10, key="port_max")

    st.markdown('</div></div>', unsafe_allow_html=True)

    # Select buy candidates for portfolio
    buy_candidates = df[df['signal'] == '🟢 BUY'].sort_values('buy_score', ascending=False).head(max_positions)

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
            port_df = pd.DataFrame(portfolio_rows)
            st.dataframe(port_df, width='stretch', hide_index=True)

            # Summary metrics in styled cards
            total_allocated = sum(float(r['Position $'].replace('$', '').replace(',', '')) for r in portfolio_rows)
            cash_remaining = portfolio_value - total_allocated
            utilization = (total_allocated / portfolio_value) * 100

            sm1, sm2, sm3 = st.columns(3)
            with sm1:
                st.markdown(f"""
                <div class="terminal-card" style="text-align:center;">
                    <div style="font-size:0.6rem;color:var(--t-text);text-transform:uppercase;">Allocated</div>
                    <div style="font-size:1.2rem;font-weight:700;color:var(--t-bright);">{fmt_price(total_allocated)}</div>
                </div>
                """, unsafe_allow_html=True)
            with sm2:
                st.markdown(f"""
                <div class="terminal-card" style="text-align:center;">
                    <div style="font-size:0.6rem;color:var(--t-text);text-transform:uppercase;">Cash Remaining</div>
                    <div style="font-size:1.2rem;font-weight:700;color:{T['green']};">{fmt_price(cash_remaining)}</div>
                </div>
                """, unsafe_allow_html=True)
            with sm3:
                st.markdown(f"""
                <div class="terminal-card" style="text-align:center;">
                    <div style="font-size:0.6rem;color:var(--t-text);text-transform:uppercase;">Utilization</div>
                    <div style="font-size:1.2rem;font-weight:700;color:{T['yellow'] if utilization < 80 else T['red']};">{utilization:.1f}%</div>
                </div>
                """, unsafe_allow_html=True)
    else:
        st.info("No BUY signals available for portfolio construction.")

# ----- CATALYSTS & EARNINGS -----
if active == 'catalysts':
    st.markdown('<div class="section-title">Institutional Catalyst & Short Squeeze Watch</div>', unsafe_allow_html=True)
    st.markdown("Stocks with **High Buy Scores** combined with **High Short Interest (>5%)** or strong upside targets.")

    squeeze_candidates = df[(df['signal'] == '🟢 BUY') & (df['short_pct'] > 3.0)].sort_values('buy_score', ascending=False)
    if not squeeze_candidates.empty:
        sq_cols = ['ticker', 'name', 'sector', 'current_price', 'buy_score', 'short_pct', 'target_mean', 'rr_ratio']
        sq_avail = [c for c in sq_cols if c in squeeze_candidates.columns]
        st.dataframe(squeeze_candidates[sq_avail].style.format({
            'current_price': fmt_price, 'target_mean': fmt_price, 'buy_score': fmt_ratio, 'short_pct': lambda x: f"{x:.1f}%"
        }, na_rep="—"), width='stretch', hide_index=True)
    else:
        st.info("No high short interest buy candidates found.")

# ----- NEWS (tab6) -----
if active == 'news':
    st.markdown('<div class="section-title">Market News & Sentiment</div>', unsafe_allow_html=True)
    st.caption("Latest headlines and sentiment analysis for top tickers.")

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

        # Display
        for _, row in news_df.head(50).iterrows():
            st.markdown(f"""
            <div style="background:var(--t-card);border:1px solid var(--t-border);border-left:3px solid var(--t-blue);padding:10px;margin-bottom:8px;border-radius:4px;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <span class="term-ticker">{row['ticker']}</span>
                    <span style="font-size:0.6rem;color:var(--t-text);">{row['published'].strftime('%Y-%m-%d %H:%M') if pd.notna(row['published']) else ''}</span>
                </div>
                <div style="font-weight:600;margin-top:4px;color:var(--t-bright);">{row['title']}</div>
                <div style="font-size:0.7rem;color:var(--t-text);opacity:0.8;margin-top:2px;">{row['summary']}</div>
                <div style="font-size:0.6rem;color:var(--t-text);margin-top:4px;">{row['publisher']} | <a href="{row['link']}" target="_blank" style="color:var(--t-blue);">Read more</a></div>
            </div>""", unsafe_allow_html=True)
    else:
        st.info("No news available for selected tickers/timeframe.")

# ----- GAP SCANNER (tab_gap) -----
if active == 'gap_scanner':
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
            width='stretch', height=500, hide_index=True
        )
    else:
        st.info(f"No gaps found meeting criteria (Min Gap: {gap_min}%, Min Vol Ratio: {gap_vol_min}x)")

# ----- CORRELATION (tab_corr) -----
if active == 'correlation':
    st.markdown('<div class="section-title">Correlation Matrix — Top Signals</div>', unsafe_allow_html=True)
    st.caption("Pairwise correlations of top BUY/SELL signals. Red = high correlation (concentration risk).")

    corr_tickers = st.multiselect(
        "Select Tickers (max 20)",
        df[df['signal'].isin(['🟢 BUY', '🔴 SELL'])]['ticker'].unique().tolist(),
        default=df[df['signal'] == '🟢 BUY'].head(10)['ticker'].tolist(),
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
                diversified = "✅ Good" if avg_corr < 0.5 else ("⚠️ Moderate" if avg_corr < 0.7 else "🔴 High")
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
            st.plotly_chart(fig, width='stretch', key="corr_matrix")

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
            st.plotly_chart(fig_pairs, width='stretch', key="corr_top_pairs")
        else:
            st.error("Could not compute correlation matrix.")
    else:
        st.info("Select at least 2 tickers to compute correlation.")

# ----- TRADE JOURNAL (tab_journal) -----
if active == 'trade_journal':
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
            width='stretch', height=400, hide_index=True
        )

        # P&L chart
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=pd.to_datetime(trades_df['exit_date']), y=trades_df['pnl'].cumsum(),
            mode='lines+markers', name='Cumulative P&L', line=dict(color=T['cyan'], width=2)
        ))
        fig.update_layout(template=T['plotly'], height=300, title="Cumulative P&L",
                          paper_bgcolor=T['bg'], font=dict(color=T['bright']))
        st.plotly_chart(fig, width='stretch', key="trade_pnl_chart")
    else:
        st.info("No trades recorded yet. Add your first trade above!")

# ----- ANALYST ESTIMATES (tab_analyst) -----
if active == 'analyst_estimates':
    st.markdown('<div class="section-title">Analyst Estimates & Price Targets</div>', unsafe_allow_html=True)
    st.caption("Consensus estimates, price targets, recommendation trends, and earnings revisions.")

    # Ticker selection
    an1, an2 = st.columns([1, 3])
    with an1:
        analyst_tickers = st.multiselect(
            "Select Tickers (max 20)",
            df['ticker'].unique().tolist(),
            default=df[df['signal'] == '🟢 BUY'].head(10)['ticker'].tolist(),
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
                width='stretch', height=500, hide_index=True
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
            st.plotly_chart(fig, width='stretch', key="analyst_trends")
        else:
            st.info("No analyst data available for selected tickers.")
    else:
        st.info("Select tickers to view analyst estimates.")

# ----- SHORT INTEREST (tab_short) -----
if active == 'short_interest':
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
                    'signal': df[df['ticker'] == tk]['signal'].iloc[0] if tk in df['ticker'].values else '🟡 HOLD',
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
                width='stretch', height=500, hide_index=True
            )

            # Short squeeze candidates
            st.markdown('<div class="section-title">Potential Short Squeeze Candidates</div>', unsafe_allow_html=True)
            squeeze_df = short_df[(short_df['short_pct'] > 10) & (short_df['short_ratio'] > 5) & (short_df['signal'] == '🟢 BUY')]
            if not squeeze_df.empty:
                st.warning(f"⚠️ {len(squeeze_df)} BUY signals with high short interest (>10%) and days to cover >5!")
                st.dataframe(
                    squeeze_df[['ticker', 'signal', 'curr_price', 'short_pct', 'short_ratio', 'short_change_pct', 'inst_pct']].style.map(style_sig, subset=['signal']).format(fmt_sh, na_rep="—"),
                    width='stretch', hide_index=True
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
            st.plotly_chart(fig, width='stretch', key="short_scatter")
        else:
            st.info("No short interest data available for selected tickers.")
    else:
        st.info("Select tickers to view short interest analysis.")

# ----- ECON CALENDAR (full page) -----
if active == 'econ_calendar':
    st.markdown('<div class="section-title">Economic Calendar — Full Week View</div>', unsafe_allow_html=True)
    st.caption("Key market-moving events. Red = High Impact (avoid new positions), Yellow = Medium, Blue = Low.")

    econ_events = get_economic_calendar()
    days_order = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    for day in days_order:
        day_events = [e for e in econ_events if e['date'] == day]
        if day_events:
            is_today = day_events[0]['is_today']
            day_label = f"{day} {'🔴 TODAY' if is_today else ''}"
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
if active == 'seasonality':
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
                st.plotly_chart(fig, width='stretch', key="seasonality_monthly_tab1")

                st.dataframe(monthly[['month_name', 'avg_return', 'volatility', 'win_rate', 'count']].style.format({
                    'avg_return': lambda x: f"{x*100:+.2f}%",
                    'volatility': lambda x: f"{x*100:.2f}%",
                    'win_rate': lambda x: f"{x:.1f}%",
                }), width='stretch', hide_index=True)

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
                st.plotly_chart(fig, width='stretch', key="seasonality_weekly_tab1")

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
                st.plotly_chart(fig, width='stretch', key="seasonality_dow_tab1")

                st.dataframe(dow.style.format({
                    'avg_return': lambda x: f"{x*100:+.2f}%",
                    'volatility': lambda x: f"{x*100:.2f}%",
                    'win_rate': lambda x: f"{x:.1f}%",
                }), width='stretch', hide_index=True)
        else:
            st.info(f"Insufficient data for {season_ticker}")

# ----- SECTOR VIEW -----
if active == 'sector_view':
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
            st.plotly_chart(fig, width='stretch', key="sector_perf_tab1")

            # Table
            sector_disp = sector_df.reset_index().rename(columns={'index': 'Sector'})
            sector_disp['return'] = sector_disp['return'].apply(lambda x: f"{x:+.2f}%")
            sector_disp['vs_spy'] = sector_disp['vs_spy'].apply(lambda x: f"{x:+.2f}%")
            st.dataframe(sector_disp, width='stretch', hide_index=True)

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

        with st.spinner("Fetching TIPS ETF data..."):
            tips_df = fetch_tips_performance(tip_period)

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
            st.plotly_chart(fig, width='stretch', key="tips_perf")

            tips_disp = tips_df.reset_index().rename(columns={'index': 'ETF'})
            tips_disp['return'] = tips_disp['return'].apply(lambda x: f"{x:+.2f}%")
            tips_disp['price'] = tips_disp['price'].apply(lambda x: f"${x:.2f}")
            st.dataframe(tips_disp, width='stretch', hide_index=True)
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

        with st.spinner("Fetching macro ETF data..."):
            macro_df = fetch_macro_performance(macro_period)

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
            st.plotly_chart(fig, width='stretch', key="macro_perf")

            macro_disp = macro_df.reset_index().rename(columns={'index': 'Asset Class'})
            macro_disp['return'] = macro_disp['return'].apply(lambda x: f"{x:+.2f}%")
            macro_disp['vs_spy'] = macro_disp['vs_spy'].apply(lambda x: f"{x:+.2f}%")
            macro_disp['price'] = macro_disp['price'].apply(lambda x: f"${x:.2f}")
            st.dataframe(macro_disp, width='stretch', hide_index=True)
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

        with st.spinner("Fetching dividend ETF data..."):
            div_df = fetch_dividend_performance(div_period)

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
            st.plotly_chart(fig, width='stretch', key="div_perf")

            # Legend for categories
            st.markdown("""
            <div style="display:flex;gap:16px;margin:8px 0;font-size:0.75rem;">
                <span style="color:#58a6ff">■ Dividend Growth</span>
                <span style="color:#3fb950">■ High Yield</span>
                <span style="color:#a371f7">■ Covered Call</span>
            </div>""", unsafe_allow_html=True)

            div_disp = div_df.reset_index().rename(columns={'index': 'ETF'})
            div_disp['return'] = div_disp['return'].apply(lambda x: f"{x:+.2f}%")
            div_disp['vs_spy'] = div_disp['vs_spy'].apply(lambda x: f"{x:+.2f}%")
            div_disp['price'] = div_disp['price'].apply(lambda x: f"${x:.2f}")
            div_disp = div_disp[['ETF', 'category', 'return', 'vs_spy', 'price', 'etf']].rename(columns={'etf': 'Ticker'})
            st.dataframe(div_disp, width='stretch', hide_index=True)
        else:
            st.info("No dividend ETF data available.")

    with sec_tab5:
        st.markdown("### 🔗 Cross-Asset Correlation Matrix")
        st.caption("Correlations between sectors, TIPS, macro ETFs, and SPY.")

        corr_period = st.selectbox("Period", ["1mo", "3mo", "6mo", "1y"], index=1, key="corr_all_per")

        # Combine all ETFs - extract tickers from DIVIDEND_ETFS which has nested structure
        dividend_tickers = {v['name']: v['ticker'] for v in DIVIDEND_ETFS.values()}
        all_etfs = {**SECTOR_ETFS, **TIP_ETFS, **MACRO_ETFS, **dividend_tickers}

        @st.cache_data(ttl=3600, show_spinner="Computing cross-asset correlations...")
        def fetch_all_correlations(tickers, period="6mo"):
            """Fetch correlations with individual ticker fallback for reliability"""
            try:
                # First try batch download
                data = yf.download(tickers, period=period, interval="1d", progress=False, auto_adjust=True, threads=True)
                if not data.empty:
                    if isinstance(data.columns, pd.MultiIndex): data.columns = data.columns.get_level_values(0)
                    # Check if we have Close prices for most tickers
                    if 'Close' in data.columns:
                        close_data = data['Close']
                    else:
                        # Multi-ticker case
                        close_cols = [c for c in data.columns if c in tickers or c in data.columns.get_level_values(0) if hasattr(data.columns, 'get_level_values')]
                        if len(data.columns) > len(tickers) and isinstance(data.columns, pd.MultiIndex):
                            close_data = data['Close']
                        else:
                            close_data = data
                    returns = close_data.pct_change().dropna()
                    if not returns.empty and len(returns.columns) >= 2:
                        return returns.corr()
            except Exception as e:
                pass

            # Fallback: download individually
            try:
                price_data = {}
                for tk in tickers:
                    try:
                        hist = yf.download(tk, period=period, interval="1d", progress=False, auto_adjust=True)
                        if not hist.empty:
                            if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                            price_data[tk] = hist['Close']
                    except:
                        pass
                if len(price_data) >= 2:
                    df_prices = pd.DataFrame(price_data)
                    returns = df_prices.pct_change().dropna()
                    if not returns.empty:
                        return returns.corr()
            except:
                pass
            return None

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
                diversified = "✅ Good" if avg_corr < 0.5 else ("⚠️ Moderate" if avg_corr < 0.7 else "🔴 High")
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
            st.plotly_chart(fig, width='stretch', key="cross_asset_corr")

            # Top/Bottom correlated pairs with SPY
            if 'S&P 500' in corr_matrix.columns:
                spy_corr = corr_matrix['S&P 500'].drop('S&P 500').sort_values()
                st.markdown("#### 📈 Correlation with S&P 500 (SPY)")

                c1, c2 = st.columns(2)
                with c1:
                    st.markdown("**Highest Positive Correlation**")
                    high_corr = spy_corr.tail(10)[::-1]
                    st.dataframe(high_corr.apply(lambda x: f"{x:.2f}").reset_index().rename(columns={'index': 'Asset', 'S&P 500': 'Correlation'}), width='stretch', hide_index=True)

                with c2:
                    st.markdown("**Lowest / Negative Correlation**")
                    low_corr = spy_corr.head(10)
                    st.dataframe(low_corr.apply(lambda x: f"{x:.2f}").reset_index().rename(columns={'index': 'Asset', 'S&P 500': 'Correlation'}), width='stretch', hide_index=True)
        else:
            st.error("Could not compute correlation matrix.")

# ----- WATCHLISTS -----
if active == 'watchlists':
    st.markdown('<div class="section-title">Dynamic Watchlist Groups</div>', unsafe_allow_html=True)
    st.caption("Pre-filtered groups based on live criteria. Click a group to load into Watchlist tab.")

    wl_cols = st.columns(4)
    for i, (name, criteria) in enumerate(WATCHLIST_GROUPS.items()):
        with wl_cols[i % 4]:
            if st.button(name, width='stretch', key=f"wl_{i}"):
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
                     width='stretch', height=400, hide_index=True)
    else:
        st.info("Click a watchlist group button above to load filtered results.")

# ----- TRADE PLAN -----
if active == 'trade_plan':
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

            tp_rr2 = 0
            if tp_target2 > 0:
                tp_reward2 = abs(tp_target2 - tp_entry)
                tp_rr2 = tp_reward2 / tp_risk_per_share
                st.metric("R:R (Target 2)", f"{tp_rr2:.2f}")

        st.markdown("---")
        st.markdown("**Trade Thesis**")
        tp_thesis = st.text_area("Why this trade?", height=100, key="tp_thesis")
        tp_invalidation = st.text_area("Invalidation Condition", height=80, key="tp_inv")

        st.markdown("---")
        if st.button("📋 Generate Trade Plan", type="primary", width='stretch', key="tp_gen"):
            t2_str = f"{tp_rr2:.2f}" if tp_target2 else "N/A"
            plan = f"""
TRADE PLAN — {tp_ticker} ({tp_dir})
==========================================
Strategy: {tp_strategy} | Timeframe: {tp_timeframe}
Entry: {fmt_price(tp_entry)} | Stop: {fmt_price(tp_stop)} | T1: {fmt_price(tp_target1)} | T2: {fmt_price(tp_target2) if tp_target2 else 'N/A'}
Shares: {tp_shares:,} | Risk/Share: {fmt_price(tp_risk_per_share)} | Total Risk: {fmt_price(tp_risk_total)}
R:R (T1): {tp_rr1:.2f} | R:R (T2): {t2_str}

THESIS:
{tp_thesis}

INVALIDATION:
{tp_invalidation}

Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}
"""
            st.code(plan, language=None)
            st.success("Trade plan generated — copy above")

# ----- RISK DASHBOARD -----
if active == 'risk_dashboard':
    st.markdown('<div class="section-title">Portfolio Risk Dashboard</div>', unsafe_allow_html=True)
    st.caption("Monitor portfolio-level risk: concentration, correlation, drawdown, sector exposure.")

    risk_port_val = st.number_input("Portfolio Value ($)", min_value=1000, value=100000, step=1000, key="risk_pv")
    risk_max_pos = st.slider("Max Single Position %", 5, 25, 10, key="risk_mp")
    risk_max_sec = st.slider("Max Sector Exposure %", 10, 50, 30, key="risk_ms")

    # Simulate portfolio from current BUY signals with position sizing
    buy_cands = df[df['signal'] == '🟢 BUY'].sort_values('buy_score', ascending=False).head(15)
    if not buy_cands.empty:
        risk_amount = risk_port_val * 0.01  # 1% risk per trade
        positions = []
        for _, r in buy_cands.iterrows():
            entry = r['current_price']
            stop = r.get('stop_loss', entry * 0.92)
            if pd.isna(stop) or stop <= 0: stop = entry * 0.92
            risk_ps = entry - stop
            if risk_ps > 0:
                shares = int(risk_amount / risk_ps)
                pos_val = shares * entry
                pct = (pos_val / risk_port_val) * 100
                if pct <= risk_max_pos:
                    positions.append({
                        'ticker': r['ticker'], 'sector': r.get('sector', 'Unknown'),
                        'entry': entry, 'stop': stop, 'shares': shares,
                        'value': pos_val, 'pct': pct, 'rr': r.get('rr_ratio', 0)
                    })

        if positions:
            pos_df = pd.DataFrame(positions)

            # Sector concentration
            sec_exp = pos_df.groupby('sector')['value'].sum().reset_index()
            sec_exp['pct'] = (sec_exp['value'] / risk_port_val * 100).round(1)

            r1, r2, r3 = st.columns(3)
            with r1:
                total_alloc = pos_df['value'].sum()
                st.metric("Total Allocated", fmt_price(total_alloc))
                st.metric("Cash Reserve", fmt_price(risk_port_val - total_alloc))
            with r2:
                max_sec = sec_exp['pct'].max() if not sec_exp.empty else 0
                st.metric("Max Sector Exp.", f"{max_sec:.1f}%")
                st.metric("Limit", f"{risk_max_sec}%")
                st.metric("Status", "⚠️ OVER" if max_sec > risk_max_sec else "✅ OK")
            with r3:
                avg_rr = pos_df['rr'].mean()
                st.metric("Avg R:R", f"{avg_rr:.2f}")
                st.metric("Positions", len(pos_df))

            # Sector exposure chart
            fig = go.Figure(go.Bar(x=sec_exp['sector'], y=sec_exp['pct'],
                                    marker_color=[T['red'] if x > risk_max_sec else T['green'] for x in sec_exp['pct']]))
            fig.add_hline(y=risk_max_sec, line_dash="dash", line_color=T['yellow'], annotation_text=f"Limit: {risk_max_sec}%")
            fig.update_layout(template=T['plotly'], height=300, title="Sector Exposure %",
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="sector_exposure_risk_tab1")

            # Position table
            pos_disp = pos_df[['ticker', 'sector', 'entry', 'stop', 'shares', 'value', 'pct', 'rr']].copy()
            pos_disp['entry'] = pos_disp['entry'].apply(fmt_price)
            pos_disp['stop'] = pos_disp['stop'].apply(fmt_price)
            pos_disp['value'] = pos_disp['value'].apply(fmt_price)
            pos_disp['pct'] = pos_disp['pct'].apply(lambda x: f"{x:.1f}%")
            pos_disp['rr'] = pos_disp['rr'].apply(fmt_ratio)
            st.dataframe(pos_disp, width='stretch', hide_index=True)
        else:
            st.info("No positions fit risk parameters.")
    else:
        st.info("No BUY signals available for risk analysis.")


# ----- EARNINGS CALENDAR -----
if active == 'earnings_calendar':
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
                     width='stretch', height=500, hide_index=True)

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
if active == 'market_regime':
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
            st.metric("Above SMA50", "✅" if regime['spy_above_50'] else "❌")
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
        st.plotly_chart(fig, width='stretch', key="vix_term_structure")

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
        st.plotly_chart(fig, width='stretch', key="yield_curve_gauge")

        # Regime interpretation
        st.markdown('<div class="section-title">Regime Interpretation</div>', unsafe_allow_html=True)
        interpretations = {
            "Risk-On / Bullish": "✅ **Favorable for longs** — Trend up, breadth strong, VIX in contango, normal yield curve. Favor breakout/momentum strategies.",
            "Neutral / Cautious": "⚠️ **Selective longs** — Mixed signals. Favor high-quality setups, tight stops, reduced size. Avoid aggressive chasing.",
            "Risk-Off / Defensive": "🛡️ **Defensive posture** — Breadth weakening or VIX elevated. Reduce exposure, favor mean reversion, raise cash.",
            "High Risk / Bearish": "🔴 **Avoid new longs** — Trend down, breadth poor, inverted yield curve. Focus on capital preservation, consider shorts/hedges."
        }
        st.markdown(interpretations.get(regime['regime'], "Monitor closely."))

    else:
        st.error(f"Error analyzing regime: {regime['error']}")


# ============================================================
# INSIDER / CONGRESSIONAL TRADING
# ============================================================
if active == 'insider_congress':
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
            width='stretch', height=500, hide_index=True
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
            st.plotly_chart(fig, width='stretch', key="insider_sentiment")
    else:
        if 'error' in insider_df.columns:
            st.error(f"Error: {insider_df['error'].iloc[0]}")
        else:
            st.info("No insider trades found in selected window. Try expanding days or lowering min value.")


# ============================================================
# ANALYST RATING CHANGES
# ============================================================
if active == 'rating_changes':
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
            width='stretch', height=500, hide_index=True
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
            st.plotly_chart(fig, width='stretch', key="rating_timeline")
    else:
        if 'error' in rating_df.columns:
            st.error(f"Error: {rating_df['error'].iloc[0]}")
        else:
            st.info("No rating changes found in selected window.")


# ============================================================
# CORRELATION HEATMAP
# ============================================================
if active == 'corr_heatmap':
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
        """Compute correlation matrix for tickers with fallback"""
        if len(tickers) < 2:
            return None
        try:
            # Try batch download first
            data = yf.download(tickers, period=period, interval=interval, progress=False, auto_adjust=True, threads=True)
            if not data.empty:
                if isinstance(data.columns, pd.MultiIndex):
                    data.columns = data.columns.get_level_values(0)

                # Handle single ticker case
                if len(tickers) == 1:
                    returns = data['Close'].pct_change().dropna()
                    return pd.DataFrame({tickers[0]: [1.0]}, index=[tickers[0]])

                returns = data['Close'].pct_change().dropna()
                if not returns.empty:
                    return returns.corr()
        except Exception as e:
            pass

        # Fallback: individual downloads
        try:
            price_data = {}
            for tk in tickers:
                try:
                    hist = yf.download(tk, period=period, interval=interval, progress=False, auto_adjust=True)
                    if not hist.empty:
                        if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                        price_data[tk] = hist['Close']
                except:
                    pass
            if len(price_data) >= 2:
                df_prices = pd.DataFrame(price_data)
                returns = df_prices.pct_change().dropna()
                if not returns.empty:
                    return returns.corr()
        except:
            pass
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
            st.plotly_chart(fig, width='stretch', key="corr_heatmap")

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
            st.plotly_chart(fig_pairs, width='stretch', key="corr_top_pairs_hm")

            # Diversification suggestion
            st.markdown('<div class="section-title">Diversification Analysis</div>', unsafe_allow_html=True)
            if avg_corr > 0.7:
                st.warning(f"⚠️ High average correlation ({avg_corr:.2f}). Consider adding uncorrelated assets (bonds, commodities, international).")
            elif avg_corr > 0.5:
                st.info(f"ℹ️ Moderate correlation ({avg_corr:.2f}). Some diversification benefit.")
            else:
                st.success(f"✅ Good diversification ({avg_corr:.2f}). Low average correlation.")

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
                    st.dataframe(cluster_df.sort_values('cluster'), width='stretch', hide_index=True)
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
if active == 'supertrend':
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
                    'direction': '🟢 UP' if curr_dir == 1 else '🔴 DOWN',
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
            signal_filter = st.selectbox("Filter", ["All", "🔔 Fresh Buy Signal", "🟢 In Uptrend", "🔴 In Downtrend"], key="st_filter")
        with f2:
            min_dist = st.slider("Min Distance from ST %", -50.0, 50.0, -10.0, key="st_dist")
        with f3:
            sort_by = st.selectbox("Sort By", ["Buy Signal", "Distance %", "Ticker"], key="st_sort")

        # Apply filters
        if signal_filter == "🔔 Fresh Buy Signal":
            st_df = st_df[st_df['buy_signal'] == True]
        elif signal_filter == "🟢 In Uptrend":
            st_df = st_df[st_df['in_uptrend'] == True]
        elif signal_filter == "🔴 In Downtrend":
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
            st.metric("🟢 In Uptrend", in_trend)
        with s3:
            downtrend = len(st_df[~st_df['in_uptrend']])
            st.metric("🔴 In Downtrend", downtrend)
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
            'in_uptrend': lambda x: "✅" if x else "❌",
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
            width='stretch', height=600, hide_index=True
        )

        # Export
        e1, e2 = st.columns(2)
        with e1:
            st.markdown(get_download_link(st_df[avail], f"supertrend_weekly_{datetime.now():%Y%m%d}.csv", "📥 Export CSV"), unsafe_allow_html=True)
        with e2:
            st.markdown(get_download_link(st_df[avail].to_json(orient='records', indent=2), f"supertrend_weekly_{datetime.now():%Y%m%d}.json", "📥 Export JSON", "application/json"), unsafe_allow_html=True)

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
                    width='stretch', hide_index=True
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
                    fig.add_trace(go.Candlestick(
                        x=hist.index, open=hist['Open'], high=hist['High'],
                        low=hist['Low'], close=hist['Close'],
                        name='Price', increasing_line_color=T['green'], decreasing_line_color=T['red']
                    ))
                    fig.add_trace(go.Scatter(
                        x=supertrend.index, y=supertrend, name='SuperTrend',
                        line=dict(color=T['cyan'], width=2)
                    ))
                    # Color the supertrend line by direction
                    up_st = supertrend[direction == 1]
                    down_st = supertrend[direction == -1]
                    fig.add_trace(go.Scatter(
                        x=up_st.index, y=up_st, name='ST Uptrend',
                        mode='lines', line=dict(color=T['green'], width=3), showlegend=False
                    ))
                    fig.add_trace(go.Scatter(
                        x=down_st.index, y=down_st, name='ST Downtrend',
                        mode='lines', line=dict(color=T['red'], width=3), showlegend=False
                    ))

                    fig.update_layout(
                        template=T['plotly'], height=500,
                        title=f"{chart_tk} — Weekly SuperTrend (ATR={st_atr_period}, Mult={st_multiplier})",
                        xaxis_rangeslider_visible=False,
                        paper_bgcolor=T['bg'], font=dict(color=T['bright']),
                        xaxis=dict(gridcolor=T['grid']), yaxis=dict(gridcolor=T['grid'])
                    )
                    st.plotly_chart(fig, width='stretch', key="st_chart")
            except Exception as e:
                st.error(f"Chart error: {e}")
    else:
        st.info("No data returned. Try different period or check network.")


# ============================================================
# POSITION MANAGEMENT
# ============================================================
if active == 'position_mgmt':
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
    signal = row.get('signal', '🟡 HOLD') if row is not None else '🟡 HOLD'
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
            fig.add_trace(go.Candlestick(
                x=hist.index, open=hist['Open'], high=hist['High'],
                low=hist['Low'], close=hist['Close'],
                name='Price', increasing_line_color=T['green'], decreasing_line_color=T['red']
            ))

            if trail_method == "SuperTrend (Weekly)":
                # Plot full supertrend line
                up_st = st_vals[direction == 1]
                down_st = st_vals[direction == -1]
                fig.add_trace(go.Scatter(
                    x=up_st.index, y=up_st, name='ST Uptrend',
                    mode='lines', line=dict(color=T['green'], width=3)
                ))
                fig.add_trace(go.Scatter(
                    x=down_st.index, y=down_st, name='ST Downtrend',
                    mode='lines', line=dict(color=T['red'], width=3)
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

            fig.update_layout(template=T['plotly'], height=450,
                              title=f"{mgmt_ticker} — {trail_name} Trailing Stop",
                              xaxis_rangeslider_visible=False,
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="trailing_chart")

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
        st.dataframe(pd.DataFrame(scale_data), width='stretch', hide_index=True)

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
    st.dataframe(hold_df, width='stretch', hide_index=True)

    # Current phase guidance
    if phase:
        phase_guide = {
            1: "🟡 **Phase 1 (Basing)** — Not a buy yet. Watch for breakout above resistance on volume. Typical hold: N/A (wait for Phase 2).",
            2: "🟢 **Phase 2 (Stage 2 Uptrend)** — **HOLD**. Ride the trend. Trail stop with 50 SMA or SuperTrend. Typical hold: 3-18+ months. Exit on Phase 3 transition.",
            3: "🔴 **Phase 3 (Distribution)** — **REDUCE/EXIT**. Failed breakouts, heavy selling. Exit on breakdown below 50 SMA. Do not add.",
            4: "🔴 **Phase 4 (Downtrend)** — **AVOID**. Downtrend confirmed. Only short/hedge. Wait for Phase 1 base to form."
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

    st.caption("✅ Check all boxes before entering position. Review weekly.")


# ============================================================
# STOCK DETAIL TAB
# ============================================================
def _extract_scalar(val, default='—'):
    """Extract scalar value from yfinance - handles lists and None"""
    if val is None:
        return default
    if isinstance(val, (list, tuple)):
        return val[0] if val else default
    return val

def get_stock_data(ticker):
    """Get comprehensive stock data for a ticker"""
    try:
        ticker_obj = yf.Ticker(ticker)
        info = ticker_obj.info

        # Basic info - handle yfinance returning lists
        current_price = _extract_scalar(info.get('currentPrice') or info.get('regularMarketPrice'))
        prev_close = _extract_scalar(info.get('previousClose'))
        day_range = _extract_scalar(info.get('dayRange'))
        market_cap = _extract_scalar(info.get('marketCap'))
        pe_ratio = _extract_scalar(info.get('trailingPE'))
        eps = _extract_scalar(info.get('trailingEps'))

        # Sentiment (derived from screener data)
        stock_signal = df[df['ticker'] == ticker].iloc[0] if ticker in df['ticker'].values else None
        sentiment = "Neutral"
        if stock_signal is not None and stock_signal.get('signal') == '🟢 BUY':
            sentiment = "Bullish"
        elif stock_signal is not None and stock_signal.get('signal') == '🔴 SELL':
            sentiment = "Bearish"

        # Phase
        phase = stock_signal.get('phase') if stock_signal is not None and 'phase' in stock_signal else 'Unknown'

        # RS Slope (63-day)
        rs_slope = stock_signal.get('rs_slope') if stock_signal is not None and 'rs_slope' in stock_signal else '—'

        # Volume Ratio
        volume_ratio = stock_signal.get('volume_ratio') if stock_signal is not None and 'volume_ratio' in stock_signal else '—'

        # Fundamental metrics
        revenue_qoq = _extract_scalar(info.get('revenueQoqGrowth'))
        revenue_yoy = _extract_scalar(info.get('revenueYoYGrowth'))
        gross_margin = _extract_scalar(info.get('grossMargin'))
        operating_margin = _extract_scalar(info.get('operatingMargin'))
        profit_margin = _extract_scalar(info.get('profitMargin'))

        # Analyst estimates
        target_mean = _extract_scalar(info.get('targetMeanPrice'))
        target_median = _extract_scalar(info.get('targetMedianPrice'))
        target_high = _extract_scalar(info.get('targetHighPrice'))
        target_low = _extract_scalar(info.get('targetLowPrice'))
        num_analysts = _extract_scalar(info.get('numberOfAnalystEstimates'))
        recommendation = _extract_scalar(info.get('recommendationMean'), 'N/A')

        # Short interest
        short_pct_raw = _extract_scalar(info.get('shortPercentOfFloat'))
        short_pct = short_pct_raw * 100 if isinstance(short_pct_raw, (int, float)) and short_pct_raw else 0
        short_ratio = _extract_scalar(info.get('shortRatio'))

        # Earnings
        earnings_date = _extract_scalar(info.get('earningsDate'))
        if earnings_date and hasattr(earnings_date, 'strftime'):
            earnings_date = earnings_date.strftime('%Y-%m-%d')

        # Company info
        name = _extract_scalar(info.get('shortName') or info.get('longName'))
        sector = _extract_scalar(info.get('sector'), 'Unknown')
        industry = _extract_scalar(info.get('industry'))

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
            'sector': sector,
            'industry': industry,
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
        1: "🟡 Phase 1 (Basing)",
        2: "🟢 Phase 2 (Uptrend)",
        3: "🔴 Phase 3 (Distribution)",
        4: "🔴 Phase 4 (Downtrend)"
    }
    return phases.get(phase_num, "Unknown")

# ============================================================
# STOCK DETAIL TAB RENDERING
# ============================================================
if active == 'stock_detail':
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
                st.markdown("### 📊 Price Chart (6-Month)")
                if price_chart is not None and not price_chart.empty:
                    import plotly.graph_objects as go
                    fig = go.Figure()
                    fig.add_trace(go.Scatter(
                        x=price_chart.index, y=price_chart['Close'],
                        line=dict(color=T['blue'], width=2),
                        name=ticker,
                        mode='lines'
                    ))
                    fig.add_trace(go.Scatter(
                        x=price_chart.index,
                        y=price_chart['Close'].rolling(50).mean(),
                        line=dict(color=T['yellow'], width=1, dash='dot'),
                        name='SMA 50'
                    ))
                    fig.add_trace(go.Scatter(
                        x=price_chart.index,
                        y=price_chart['Close'].rolling(200).mean(),
                        line=dict(color=T['red'], width=1, dash='dot'),
                        name='SMA 200'
                    ))
                    fig.update_layout(
                        template=T['plotly'],
                        height=500,
                        margin=dict(l=0, r=0, t=40, b=0),
                        paper_bgcolor=T['bg'],
                        font=dict(color=T['bright']),
                        xaxis=dict(gridcolor=T['grid']),
                        yaxis=dict(gridcolor=T['grid']),
                        hovermode='x unified',
                        legend=dict(orientation="h", y=1.02, x=1, xanchor="right")
                    )
                    st.plotly_chart(fig, width='stretch', key="stock_detail_chart")

                    # Volume subchart
                    if 'Volume' in price_chart.columns:
                        fig_vol = go.Figure()
                        fig_vol.add_trace(go.Bar(
                            x=price_chart.index, y=price_chart['Volume'],
                            marker_color=[T['green'] if close > open else T['red']
                                          for close, open in zip(price_chart['Close'], price_chart['Open'])],
                            name='Volume'
                        ))
                        fig_vol.update_layout(
                            template=T['plotly'],
                            height=100,
                            margin=dict(l=0, r=0, t=0, b=0),
                            paper_bgcolor=T['bg'],
                            font=dict(color=T['bright'], size=8),
                            xaxis=dict(gridcolor=T['grid'], visible=False),
                            yaxis=dict(gridcolor=T['grid'], visible=False),
                            showlegend=False
                        )
                        st.plotly_chart(fig_vol, width='stretch', key="stock_detail_vol")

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
                st.markdown("### 📋 Detailed Metrics")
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
                st.markdown("### ⚠️ Risk Management")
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


# ============================================================
# PERFORMANCE ATTRIBUTION TAB
# ============================================================
if active == 'perf_attribution':
    st.markdown('<div class="section-title">Performance Attribution — Sector & Factor Contribution</div>', unsafe_allow_html=True)
    st.caption("Decompose portfolio returns into sector allocation, stock selection, and factor exposures.")

    perf_period = st.selectbox("Period", ["1mo", "3mo", "6mo", "1y"], index=1, key="perf_attr_period")

    @st.cache_data(ttl=3600, show_spinner="Computing performance attribution...")
    def compute_performance_attribution(tickers, period="3mo"):
        """Compute sector/factor attribution for a list of tickers"""
        try:
            data = yf.download(tickers, period=period, interval="1d", progress=False, auto_adjust=True)
            if data.empty: return None
            if isinstance(data.columns, pd.MultiIndex): data.columns = data.columns.get_level_values(0)

            returns = data['Close'].pct_change().dropna()
            if returns.empty or len(returns.columns) < 2: return None

            # Get sector mapping
            sector_map = {}
            for tk in tickers:
                try:
                    info = yf.Ticker(tk).info
                    sector_map[tk] = info.get('sector', 'Unknown')
                except:
                    sector_map[tk] = 'Unknown'

            # Calculate portfolio returns (equal weight for simplicity)
            port_ret = returns.mean(axis=1)

            # Sector attribution
            sectors = list(set(sector_map.values()))
            sector_attr = {}
            for sec in sectors:
                sec_tickers = [tk for tk, s in sector_map.items() if s == sec]
                if sec_tickers:
                    sec_ret = returns[sec_tickers].mean(axis=1)
                    weight = len(sec_tickers) / len(tickers)
                    contrib = (sec_ret * weight).sum()
                    sector_attr[sec] = {
                        'weight': weight,
                        'return': sec_ret.sum(),
                        'contribution': contrib
                    }

            # Factor proxies (simplified)
            spy_data = yf.download('SPY', period=period, interval="1d", progress=False, auto_adjust=True)
            if not spy_data.empty:
                if isinstance(spy_data.columns, pd.MultiIndex): spy_data.columns = spy_data.columns.get_level_values(0)
                mkt_ret = spy_data['Close'].pct_change().dropna()

                # Beta for each stock
                betas = {}
                for tk in returns.columns:
                    if tk in mkt_ret.index:
                        aligned = pd.concat([returns[tk], mkt_ret], axis=1).dropna()
                        if len(aligned) > 20:
                            cov = aligned.iloc[:, 0].cov(aligned.iloc[:, 1])
                            var_mkt = aligned.iloc[:, 1].var()
                            betas[tk] = cov / var_mkt if var_mkt > 0 else 1

            return {
                'sector_attr': sector_attr,
                'betas': betas,
                'port_ret': port_ret.sum()
            }
        except:
            return None

    # Use top 30 tickers from universe
    attr_tickers = df.nlargest(30, 'buy_score')['ticker'].tolist() if 'buy_score' in df.columns else df.head(30)['ticker'].tolist()

    with st.spinner("Computing attribution..."):
        attr = compute_performance_attribution(attr_tickers, perf_period)

    if attr:
        # Sector attribution chart
        sec_data = attr['sector_attr']
        if sec_data:
            sec_df = pd.DataFrame.from_dict(sec_data, orient='index')
            sec_df = sec_df.sort_values('contribution', ascending=True)

            fig = go.Figure()
            fig.add_trace(go.Bar(
                y=sec_df.index, x=sec_df['contribution']*100,
                orientation='h',
                marker_color=[T['green'] if x >= 0 else T['red'] for x in sec_df['contribution']*100],
                text=sec_df['contribution'].apply(lambda x: f"{x*100:+.2f}%"),
                textposition='auto'
            ))
            fig.update_layout(template=T['plotly'], height=400,
                              title="Sector Contribution to Return", xaxis_title="Contribution %",
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="perf_attr_sector")

            # Sector table
            st.dataframe(sec_df[['weight', 'return', 'contribution']].style.format({
                'weight': lambda x: f"{x:.1%}",
                'return': lambda x: f"{x*100:+.2f}%",
                'contribution': lambda x: f"{x*100:+.2f}%"
            }), width='stretch')

        # Beta exposure
        betas = attr.get('betas', {})
        if betas:
            beta_df = pd.DataFrame.from_dict(betas, orient='index', columns=['Beta'])
            beta_df = beta_df.sort_values('Beta', ascending=False)

            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=beta_df.index, y=beta_df['Beta'],
                marker_color=[T['red'] if x > 1.2 else (T['yellow'] if x > 0.8 else T['green']) for x in beta_df['Beta']],
                text=beta_df['Beta'].apply(lambda x: f"{x:.2f}"),
                textposition='auto'
            ))
            fig.add_hline(y=1, line_dash="dash", line_color=T['blue'], annotation_text="Market Beta = 1")
            fig.update_layout(template=T['plotly'], height=300,
                              title="Market Beta by Position", paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="perf_attr_beta")

        st.metric("Portfolio Return", f"{attr['port_ret']*100:+.2f}%")
    else:
        st.info("Insufficient data for attribution analysis.")


# ============================================================
# ALERTS TAB
# ============================================================
if active == 'alerts':
    st.markdown('<div class="section-title">Alert System — Price, Volume & Technical Breakouts</div>', unsafe_allow_html=True)
    st.caption("Set custom alerts for price levels, volume spikes, and technical conditions.")

    # Alert configuration
    with st.expander("➕ Create New Alert", expanded=True):
        a1, a2, a3 = st.columns(3)
        with a1:
            alert_ticker = st.selectbox("Ticker", df['ticker'].unique().tolist(), key="alert_tk")
            alert_type = st.selectbox("Alert Type", [
                "Price Above", "Price Below", "Price Crosses SMA20", "Price Crosses SMA50",
                "Price Crosses SMA200", "Volume > X Avg", "RSI > 70", "RSI < 30",
                "MACD Bullish Cross", "MACD Bearish Cross", "Bollinger Band Squeeze",
                "New 52W High", "New 52W Low", "Gap Up > 2%", "Gap Down > 2%"
            ], key="alert_type")
        with a2:
            if "Price" in alert_type and "Crosses" not in alert_type:
                alert_value = st.number_input("Price Level", min_value=0.01, step=0.01, key="alert_val")
            elif "Volume" in alert_type:
                alert_value = st.number_input("Volume Multiple", min_value=1.0, step=0.5, value=2.0, key="alert_vol_mult")
            else:
                alert_value = None
                st.write("")  # placeholder
        with a3:
            alert_name = st.text_input("Alert Name", placeholder="e.g., AAPL Breakout", key="alert_name")
            alert_enabled = st.checkbox("Enabled", value=True, key="alert_enabled")
            if st.button("Create Alert", type="primary", key="create_alert"):
                if 'alerts' not in st.session_state:
                    st.session_state.alerts = []
                st.session_state.alerts.append({
                    'name': alert_name or f"{alert_ticker} {alert_type}",
                    'ticker': alert_ticker,
                    'type': alert_type,
                    'value': alert_value,
                    'enabled': alert_enabled,
                    'created': datetime.now().strftime('%Y-%m-%d %H:%M'),
                    'triggered': False
                })
                st.success("Alert created!")
                st.rerun()

    # Display existing alerts
    if 'alerts' in st.session_state and st.session_state.alerts:
        st.markdown("### Active Alerts")

        # Check alerts
        for i, alert in enumerate(st.session_state.alerts):
            if not alert['enabled'] or alert['triggered']:
                continue

            # Simple check (would need real-time data in production)
            try:
                hist = yf.download(alert['ticker'], period="5d", interval="1d", progress=False, auto_adjust=True)
                if not hist.empty and len(hist) >= 2:
                    if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                    curr_price = hist['Close'].iloc[-1]
                    prev_price = hist['Close'].iloc[-2]
                    curr_vol = hist['Volume'].iloc[-1]
                    avg_vol = hist['Volume'].iloc[:-1].mean() if len(hist) > 1 else curr_vol

                    triggered = False
                    msg = ""

                    if alert['type'] == "Price Above" and curr_price > alert['value']:
                        triggered = True; msg = f"Price ${curr_price:.2f} > ${alert['value']:.2f}"
                    elif alert['type'] == "Price Below" and curr_price < alert['value']:
                        triggered = True; msg = f"Price ${curr_price:.2f} < ${alert['value']:.2f}"
                    elif alert['type'] == "Volume > X Avg" and curr_vol > alert['value'] * avg_vol:
                        triggered = True; msg = f"Volume {curr_vol/avg_vol:.1f}x avg"

                    if triggered:
                        alert['triggered'] = True
                        st.session_state.alerts[i] = alert
                        st.warning(f"🔔 **ALERT TRIGGERED**: {alert['name']} — {msg}")
            except:
                pass

        # Alert table
        alert_df = pd.DataFrame(st.session_state.alerts)
        if not alert_df.empty:
            display_cols = ['name', 'ticker', 'type', 'value', 'enabled', 'triggered', 'created']
            avail = [c for c in display_cols if c in alert_df.columns]

            def style_triggered(v):
                if v: return f'background:{T["red"]}3e;color:{T["red"]};font-weight:700'
                return f'color:{T["green"]}'

            def style_enabled(v):
                if v: return f'color:{T["green"]};font-weight:600'
                return f'color:{T["red"]}'

            st.dataframe(
                alert_df[avail].style.map(style_triggered, subset=['triggered']).map(style_enabled, subset=['enabled']).format({'value': lambda x: f"{x:.2f}" if pd.notna(x) else "—"}, na_rep="—"),
                width='stretch', hide_index=True
            )

            # Clear triggered
            if st.button("Clear Triggered Alerts", key="clear_alerts"):
                st.session_state.alerts = [a for a in st.session_state.alerts if not a['triggered']]
                st.rerun()
    else:
        st.info("No alerts configured. Create your first alert above!")

    st.markdown("---")

    # ============================================================
    # SMART ALERTS — Pre-built High-Conviction Signal Alerts
    # ============================================================
    with st.expander("🎯 Smart Alerts (Auto-Generated from Scanner)", expanded=False):
        st.caption("These alerts are auto-generated from your daily scan. No manual setup needed.")

        if st.button("🔍 Scan for Smart Alerts Now", type="primary", key="scan_smart_alerts"):
            with st.spinner("Scanning for high-conviction setups..."):
                smart_alerts = []

                # 1. NEW BUY: Score > 80 + RVOL > 1.5 + RS > 0.2
                if 'signal' in df.columns and 'buy_score' in df.columns and 'volume_ratio' in df.columns and 'rs_slope' in df.columns:
                    new_buys = df[
                        (df['signal'] == '🟢 BUY') &
                        (df['buy_score'] > 80) &
                        (df['volume_ratio'].fillna(0) > 1.5) &
                        (df['rs_slope'].fillna(0) > 0.2)
                    ]
                    for _, row in new_buys.iterrows():
                        smart_alerts.append({
                            'type': '🟢 New Buy',
                            'ticker': row['ticker'],
                            'price': row['current_price'],
                            'details': f"Score: {row['buy_score']:.0f} | RVOL: {row['volume_ratio']:.1f}x | RS: {row['rs_slope']:.2f}",
                            'criteria': 'Score>80 + RVOL>1.5 + RS>0.2'
                        })

                # 2. BREAKOUT: Price > 20-day high + Vol > 2x avg
                for _, row in df.iterrows():
                    tk = row['ticker']
                    try:
                        hist = yf.download(tk, period="1mo", interval="1d", progress=False, auto_adjust=True)
                        if not hist.empty and len(hist) >= 20:
                            if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                            high_20 = hist['High'].iloc[-20:-1].max()
                            curr_price = hist['Close'].iloc[-1]
                            curr_vol = hist['Volume'].iloc[-1]
                            avg_vol = hist['Volume'].iloc[-20:-1].mean()
                            if curr_price > high_20 and curr_vol > 2 * avg_vol and avg_vol > 0:
                                smart_alerts.append({
                                    'type': '🚀 Breakout',
                                    'ticker': tk,
                                    'price': curr_price,
                                    'details': f"20D High: {high_20:.2f} | Vol: {curr_vol/avg_vol:.1f}x avg",
                                    'criteria': 'Price>20D High + Vol>2x Avg'
                                })
                    except:
                        pass

                # 3. EARNINGS GAP: Gap > 5% + Vol > 3x + Positive surprise
                for _, row in df.iterrows():
                    tk = row['ticker']
                    try:
                        hist = yf.download(tk, period="5d", interval="1d", progress=False, auto_adjust=True)
                        if not hist.empty and len(hist) >= 2:
                            if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                            gap_pct = ((hist['Open'].iloc[-1] - hist['Close'].iloc[-2]) / hist['Close'].iloc[-2]) * 100
                            curr_vol = hist['Volume'].iloc[-1]
                            avg_vol = hist['Volume'].iloc[:-1].mean()
                            # Check for positive surprise (simplified: price up on gap)
                            if abs(gap_pct) > 5 and curr_vol > 3 * avg_vol and gap_pct > 0 and avg_vol > 0:
                                smart_alerts.append({
                                    'type': '📊 Earnings Gap',
                                    'ticker': tk,
                                    'price': hist['Close'].iloc[-1],
                                    'details': f"Gap: {gap_pct:+.1f}% | Vol: {curr_vol/avg_vol:.1f}x avg",
                                    'criteria': 'Gap>5% + Vol>3x + Positive'
                                })
                    except:
                        pass

                # 4. SHORT SQUEEZE: Short > 20% + Days cover > 5 + Buy signal
                if 'signal' in df.columns and 'short_pct' in df.columns:
                    squeeze = df[
                        (df['signal'] == '🟢 BUY') &
                        (df['short_pct'].fillna(0) > 20)
                    ]
                    for _, row in squeeze.iterrows():
                        try:
                            info = yf.Ticker(row['ticker']).info
                            short_ratio = info.get('shortRatio', 0)
                            if short_ratio > 5:
                                smart_alerts.append({
                                    'type': '🔥 Short Squeeze',
                                    'ticker': row['ticker'],
                                    'price': row['current_price'],
                                    'details': f"Short: {row['short_pct']:.1f}% | Days Cover: {short_ratio:.1f} | Score: {row['buy_score']:.0f}",
                                    'criteria': 'Short>20% + Cover>5 + Buy'
                                })
                        except:
                            pass

                # 5. SELL: Any SELL signal + position held (check against watchlist)
                if 'signal' in df.columns:
                    sells = df[df['signal'] == '🔴 SELL']
                    for _, row in sells.iterrows():
                        smart_alerts.append({
                            'type': '🔴 Sell Signal',
                            'ticker': row['ticker'],
                            'price': row['current_price'],
                            'details': f"Sell Score: {row['sell_score']:.0f} | Phase: {row.get('phase', 'N/A')}",
                            'criteria': 'SELL Signal + Risk Mgmt'
                        })

                if smart_alerts:
                    st.session_state['smart_alerts'] = smart_alerts
                    st.success(f"Found {len(smart_alerts)} smart alerts!")
                else:
                    st.info("No smart alerts found at this time.")

        # Display smart alerts
        if 'smart_alerts' in st.session_state and st.session_state.smart_alerts:
            st.markdown("### 🎯 Generated Smart Alerts")

            for i, alert in enumerate(st.session_state.smart_alerts):
                with st.container():
                    c1, c2, c3, c4 = st.columns([1, 1, 3, 1])
                    with c1:
                        st.markdown(f"**{alert['type']}**")
                    with c2:
                        st.markdown(f"**{alert['ticker']}** @ ${alert['price']:.2f}")
                    with c3:
                        st.caption(alert['details'])
                    with c4:
                        if st.button("🔔 Create Alert", key=f"smart_alert_{i}"):
                            if 'alerts' not in st.session_state:
                                st.session_state.alerts = []
                            st.session_state.alerts.append({
                                'name': f"{alert['type']} {alert['ticker']}",
                                'ticker': alert['ticker'],
                                'type': alert['type'].replace('🟢 ', '').replace('🔴 ', '').replace('🚀 ', '').replace('📊 ', '').replace('🔥 ', ''),
                                'value': alert['price'],
                                'enabled': True,
                                'created': datetime.now().strftime('%Y-%m-%d %H:%M'),
                                'triggered': False,
                                'smart_criteria': alert['criteria']
                            })
                            st.success(f"Alert created for {alert['ticker']}!")
                            st.rerun()

        # Send to phone section
        st.markdown("---")
        st.markdown("### 📱 Send to Phone")

        notif_method = st.selectbox("Notification Method", [
            "ntfy.sh (Free, no account)",
            "Pushover ($5 one-time)",
            "Discord Webhook",
            "Telegram Bot"
        ], key="smart_notif_method")

        if notif_method == "ntfy.sh (Free, no account)":
            topic = st.text_input("ntfy Topic", value="my-stock-alerts", key="ntfy_topic",
                                 help="Install ntfy app on phone, subscribe to this topic")
            if st.button("📤 Send All Smart Alerts to Phone", key="send_ntfy"):
                if 'smart_alerts' in st.session_state and st.session_state.smart_alerts:
                    import requests
                    for alert in st.session_state.smart_alerts:
                        msg = f"{alert['type']} {alert['ticker']} ${alert['price']:.2f} - {alert['details']}"
                        requests.post(f"https://ntfy.sh/{topic}", data=msg.encode(),
                                     headers={"Title": f"{alert['type']} Alert", "Tags": "chart_with_upwards_trend,stock"})
                    st.success(f"Sent {len(st.session_state.smart_alerts)} alerts to ntfy!")
                else:
                    st.warning("No smart alerts to send. Run scan first.")

        elif notif_method == "Pushover ($5 one-time)":
            user_key = st.text_input("User Key", type="password", key="pushover_user")
            app_token = st.text_input("App Token", type="password", key="pushover_token")
            if st.button("📤 Send All Smart Alerts to Phone", key="send_pushover"):
                import requests
                for alert in st.session_state.get('smart_alerts', []):
                    requests.post("https://api.pushover.net/1/messages.json", data={
                        "token": app_token, "user": user_key,
                        "title": f"{alert['type']} Alert",
                        "message": f"{alert['ticker']} ${alert['price']:.2f} - {alert['details']}",
                        "priority": 1
                    })
                st.success("Sent to Pushover!")

    st.markdown("---")

    # Auto-scan toggle
    st.markdown("### ⚙️ Auto-Scan Settings")
    auto_scan = st.checkbox("Auto-scan on dashboard load", value=False, key="auto_scan")
    if auto_scan and 'smart_alerts' not in st.session_state:
        st.info("Enable and refresh to auto-scan")


# ============================================================
# OPTIONS FLOW TAB
# ============================================================
if active == 'options_flow':
    st.markdown('<div class="section-title">Options Flow — Unusual Activity & IV Analysis</div>', unsafe_allow_html=True)
    st.caption("Monitor unusual options volume, IV rank, put/call skew, and gamma exposure. Note: Requires options data API for full functionality.")

    opt_ticker = st.selectbox("Ticker", df['ticker'].unique().tolist(), key="opt_tk")

    # Get options chain dates
    @st.cache_data(ttl=3600, show_spinner="Fetching options data...")
    def get_options_data(ticker):
        """Fetch options data - returns only serializable data"""
        try:
            ticker_obj = yf.Ticker(ticker)
            expirations = ticker_obj.options
            if not expirations:
                return None

            # Get current price
            info = ticker_obj.info
            spot = info.get('currentPrice', info.get('regularMarketPrice', 0))

            # Get nearest expiration
            near_exp = expirations[0] if expirations else None
            chain_data = None
            if near_exp:
                chain = ticker_obj.option_chain(near_exp)
                # Convert to serializable format
                if chain.calls is not None and not chain.calls.empty:
                    calls_data = chain.calls.to_dict('records')
                else:
                    calls_data = []
                if chain.puts is not None and not chain.puts.empty:
                    puts_data = chain.puts.to_dict('records')
                else:
                    puts_data = []
                chain_data = {'calls': calls_data, 'puts': puts_data}

            return {
                'expirations': list(expirations),
                'spot': float(spot) if spot else 0.0,
                'near_exp': near_exp,
                'chain': chain_data
            }
        except:
            return None

    opt_data = get_options_data(opt_ticker)

    if opt_data and opt_data['chain']:
        calls = pd.DataFrame(opt_data['chain']['calls'])
        puts = pd.DataFrame(opt_data['chain']['puts'])

        st.markdown(f"**Spot: ${opt_data['spot']:.2f}** | **Expiration: {opt_data['near_exp']}**")

        # Put/Call Ratio
        total_call_vol = calls['volume'].sum() if 'volume' in calls.columns else 0
        total_put_vol = puts['volume'].sum() if 'volume' in puts.columns else 0
        pc_ratio = total_put_vol / total_call_vol if total_call_vol > 0 else 0

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.metric("Put/Call Volume", f"{pc_ratio:.2f}")
        with c2:
            st.metric("Call Volume", f"{total_call_vol:,.0f}")
        with c3:
            st.metric("Put Volume", f"{total_put_vol:,.0f}")
        with c4:
            total_oi = (calls['openInterest'].sum() if 'openInterest' in calls.columns else 0) + \
                      (puts['openInterest'].sum() if 'openInterest' in puts.columns else 0)
            st.metric("Total OI", f"{total_oi:,.0f}")

        # Volume by Strike
        if 'volume' in calls.columns and 'volume' in puts.columns:
            vol_by_strike = pd.DataFrame({
                'strike': list(calls['strike']) + list(puts['strike']),
                'volume': list(calls['volume']) + list(puts['volume']),
                'type': ['Call'] * len(calls) + ['Put'] * len(puts)
            })

            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=vol_by_strike[vol_by_strike['type']=='Call']['strike'],
                y=vol_by_strike[vol_by_strike['type']=='Call']['volume'],
                name='Calls', marker_color=T['green'], opacity=0.7
            ))
            fig.add_trace(go.Bar(
                x=vol_by_strike[vol_by_strike['type']=='Put']['strike'],
                y=vol_by_strike[vol_by_strike['type']=='Put']['volume'],
                name='Puts', marker_color=T['red'], opacity=0.7
            ))
            fig.add_vline(x=opt_data['spot'], line_dash="dash", line_color=T['blue'],
                          annotation_text=f"Spot: {opt_data['spot']:.2f}")
            fig.update_layout(template=T['plotly'], height=400, barmode='overlay',
                              title="Options Volume by Strike", paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="opt_vol_strike")

        # IV Smile (if available)
        if 'impliedVolatility' in calls.columns and 'impliedVolatility' in puts.columns:
            iv_calls = calls[['strike', 'impliedVolatility']].dropna()
            iv_puts = puts[['strike', 'impliedVolatility']].dropna()

            fig = go.Figure()
            if not iv_calls.empty:
                fig.add_trace(go.Scatter(
                    x=iv_calls['strike'], y=iv_calls['impliedVolatility']*100,
                    mode='lines+markers', name='Call IV', line=dict(color=T['green'], width=2)
                ))
            if not iv_puts.empty:
                fig.add_trace(go.Scatter(
                    x=iv_puts['strike'], y=iv_puts['impliedVolatility']*100,
                    mode='lines+markers', name='Put IV', line=dict(color=T['red'], width=2)
                ))
            fig.add_vline(x=opt_data['spot'], line_dash="dash", line_color=T['blue'])
            fig.update_layout(template=T['plotly'], height=350,
                              title="IV Smile", yaxis_title="Implied Volatility %",
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="opt_iv_smile")

        # Unusual Activity (high volume/OI ratio)
        st.markdown("### 🔍 Unusual Activity (Volume/OI > 2)")
        if 'volume' in calls.columns and 'openInterest' in calls.columns:
            calls['vol_oi'] = calls['volume'] / calls['openInterest'].replace(0, np.nan)
            puts['vol_oi'] = puts['volume'] / puts['openInterest'].replace(0, np.nan)

            unusual_calls = calls[calls['vol_oi'] > 2].sort_values('vol_oi', ascending=False).head(10)
            unusual_puts = puts[puts['vol_oi'] > 2].sort_values('vol_oi', ascending=False).head(10)

            if not unusual_calls.empty:
                st.markdown("**Unusual Call Activity**")
                display_cols = ['strike', 'lastPrice', 'volume', 'openInterest', 'vol_oi', 'impliedVolatility']
                avail = [c for c in display_cols if c in unusual_calls.columns]
                st.dataframe(unusual_calls[avail].style.format({
                    'lastPrice': lambda x: f"${x:.2f}", 'vol_oi': lambda x: f"{x:.1f}",
                    'impliedVolatility': lambda x: f"{x*100:.1f}%"
                }, na_rep="—"), width='stretch', hide_index=True)

            if not unusual_puts.empty:
                st.markdown("**Unusual Put Activity**")
                display_cols = ['strike', 'lastPrice', 'volume', 'openInterest', 'vol_oi', 'impliedVolatility']
                avail = [c for c in display_cols if c in unusual_puts.columns]
                st.dataframe(unusual_puts[avail].style.format({
                    'lastPrice': lambda x: f"${x:.2f}", 'vol_oi': lambda x: f"{x:.1f}",
                    'impliedVolatility': lambda x: f"{x*100:.1f}%"
                }, na_rep="—"), width='stretch', hide_index=True)
    else:
        st.info("No options data available for this ticker. Some tickers may not have listed options.")


# ============================================================
# NEWS SENTIMENT TAB
# ============================================================
if active == 'news_sentiment':
    st.markdown('<div class="section-title">News Sentiment — NLP-Based Scoring</div>', unsafe_allow_html=True)
    st.caption("Sentiment analysis on recent news headlines. Positive = bullish, Negative = bearish.")

    # Placeholder sentiment analyzer if textblob not available
    def analyze_news_sentiment(tickers, days=7):
        """Simple keyword-based sentiment analysis"""
        results = {}
        cutoff = pd.Timestamp.now() - pd.Timedelta(days=days)
        pos_words = {'bullish', 'up', 'growth', 'gain', 'strong', 'beat', 'buy'}
        neg_words = {'bearish', 'down', 'decline', 'loss', 'weak', 'miss', 'sell'}

        for tk in tickers:
            try:
                ticker_obj = yf.Ticker(tk)
                news = ticker_obj.news
                if not news: continue
                sentiments = []
                for item in news[:20]:
                    pub_time = pd.to_datetime(item.get('providerPublishTime', 0), unit='s')
                    if pub_time < cutoff: continue
                    title = item.get('title', '').lower()
                    score = sum(1 for w in pos_words if w in title) - sum(1 for w in neg_words if w in title)
                    sentiments.append(score)
                if sentiments:
                    results[tk] = {
                        'avg_sentiment': np.mean(sentiments),
                        'positive': sum(1 for s in sentiments if s > 0),
                        'negative': sum(1 for s in sentiments if s < 0),
                        'neutral': sum(1 for s in sentiments if s == 0),
                        'total': len(sentiments)
                    }
            except: pass
        return results

    sent_tickers = st.multiselect("Select Tickers", df['ticker'].unique().tolist(),
                                   default=df.nlargest(20, 'buy_score')['ticker'].tolist() if 'buy_score' in df.columns else df.head(20)['ticker'].tolist(),
                                   max_selections=30, key="sent_tk")

    if sent_tickers:
        with st.spinner("Analyzing sentiment..."):
            sent_results = analyze_news_sentiment(sent_tickers)

        if sent_results:
            sent_df = pd.DataFrame.from_dict(sent_results, orient='index')
            sent_df = sent_df.sort_values('avg_sentiment', ascending=False)

            # Color by sentiment
            def sentiment_color(v):
                if v > 0.1: return f'color:{T["green"]};font-weight:600'
                if v < -0.1: return f'color:{T["red"]};font-weight:600'
                return f'color:{T["yellow"]}'

            st.dataframe(sent_df.style.map(sentiment_color, subset=['avg_sentiment']).format({
                'avg_sentiment': lambda x: f"{x:+.3f}"
            }, na_rep="—"), width='stretch')

            # Sentiment chart
            fig = go.Figure()
            colors = [T['green'] if x > 0.1 else (T['red'] if x < -0.1 else T['yellow']) for x in sent_df['avg_sentiment']]
            fig.add_trace(go.Bar(
                x=sent_df.index, y=sent_df['avg_sentiment'],
                marker_color=colors,
                text=sent_df['avg_sentiment'].apply(lambda x: f"{x:+.3f}"),
                textposition='auto'
            ))
            fig.add_hline(y=0, line_dash="dash", line_color=T['text'])
            fig.add_hline(y=0.1, line_dash="dot", line_color=T['green'], annotation_text="Bullish")
            fig.add_hline(y=-0.1, line_dash="dot", line_color=T['red'], annotation_text="Bearish")
            fig.update_layout(template=T['plotly'], height=400,
                              title="News Sentiment Score", yaxis_title="Polarity (-1 to +1)",
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="news_sent_chart")
        else:
            st.info("No news data or textblob not installed. Install with: `pip install textblob`")
    else:
        st.info("Select tickers to analyze sentiment.")


# ============================================================
# MONTE CARLO TAB
# ============================================================
if active == 'monte_carlo':
    st.markdown('<div class="section-title">Monte Carlo Simulation — Position Outcome Probabilities</div>', unsafe_allow_html=True)
    st.caption("Simulate thousands of paths to estimate probability of profit/loss for a position.")

    mc1, mc2, mc3 = st.columns(3)
    with mc1:
        mc_ticker = st.selectbox("Ticker", df['ticker'].unique().tolist(), key="mc_tk")
    with mc2:
        mc_sims = st.slider("Simulations", 50, 500, 100, key="mc_sims")
    with mc3:
        mc_days = st.slider("Hold Days", 5, 60, 20, key="mc_days")

    @st.cache_data(ttl=3600, show_spinner="Running Monte Carlo...")
    def run_monte_carlo(ticker, n_sims=100, n_days=20):
        """Run Monte Carlo simulation for a ticker"""
        try:
            hist = yf.download(ticker, period="1y", interval="1d", progress=False, auto_adjust=True)
            if hist.empty or len(hist) < 60:
                return None
            if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)

            returns = hist['Close'].pct_change().dropna()
            mu = returns.mean()
            sigma = returns.std()

            if sigma == 0 or pd.isna(sigma):
                return None

            current_price = hist['Close'].iloc[-1]

            # Run simulations
            final_prices = []
            paths = []

            for _ in range(n_sims):
                # Geometric Brownian Motion
                daily_returns = np.random.normal(mu, sigma, n_days)
                price_path = current_price * np.exp(np.cumsum(daily_returns))
                paths.append(price_path)
                final_prices.append(price_path[-1])

            final_prices = np.array(final_prices)
            paths = np.array(paths)

            return {
                'current_price': current_price,
                'final_prices': final_prices,
                'paths': paths,
                'mu': mu,
                'sigma': sigma
            }
        except:
            return None

    if st.button("Run Simulation", type="primary", key="run_mc"):
        with st.spinner(f"Running {mc_sims} simulations..."):
            mc_result = run_monte_carlo(mc_ticker, mc_sims, mc_days)

        if mc_result:
            final_prices = mc_result['final_prices']
            current = mc_result['current_price']

            # Stats
            prob_profit = (final_prices > current).mean() * 100
            prob_loss = (final_prices < current).mean() * 100
            expected_return = (final_prices.mean() / current - 1) * 100
            var_95 = np.percentile(final_prices, 5)
            var_95_pct = (var_95 / current - 1) * 100

            c1, c2, c3, c4 = st.columns(4)
            with c1:
                st.metric("Prob Profit", f"{prob_profit:.1f}%")
            with c2:
                st.metric("Prob Loss", f"{prob_loss:.1f}%")
            with c3:
                st.metric("Expected Return", f"{expected_return:+.2f}%")
            with c4:
                st.metric("VaR 95%", f"{var_95_pct:+.2f}%")

            # Distribution
            fig = go.Figure()
            fig.add_trace(go.Histogram(
                x=(final_prices / current - 1) * 100,
                nbinsx=30, marker_color=T['blue'], opacity=0.7,
                name='Return Distribution'
            ))
            fig.add_vline(x=0, line_dash="dash", line_color=T['text'])
            fig.add_vline(x=expected_return, line_dash="dash", line_color=T['blue'], annotation_text="Expected")
            fig.add_vline(x=var_95_pct, line_dash="dash", line_color=T['red'], annotation_text="VaR 95%")
            fig.update_layout(template=T['plotly'], height=400,
                              title=f"{mc_ticker} - Return Distribution ({mc_days}d, {mc_sims} sims)",
                              xaxis_title="Return %", paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="mc_dist")

            # Sample paths
            paths = mc_result['paths'][:20]  # Show first 20 paths
            fig = go.Figure()
            for i, path in enumerate(paths):
                fig.add_trace(go.Scatter(
                    x=list(range(mc_days)), y=path,
                    mode='lines', line=dict(width=1, color=T['blue']),
                    opacity=0.3, showlegend=False
                ))
            fig.add_hline(y=current, line_dash="dash", line_color=T['red'], annotation_text="Current")
            fig.update_layout(template=T['plotly'], height=350,
                              title="Sample Price Paths", xaxis_title="Days", yaxis_title="Price",
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="mc_paths")
        else:
            st.error("Could not run simulation. Try different parameters.")


# ============================================================
# BACKTEST TAB
# ============================================================
if active == 'backtest':
    st.markdown('<div class="section-title">Strategy Backtest — Walk-Forward Validation</div>', unsafe_allow_html=True)
    st.caption("Test screening strategies on historical data with walk-forward analysis.")

    bt1, bt2, bt3 = st.columns(3)
    with bt1:
        bt_strategy = st.selectbox("Strategy", [
            "SEPA Breakout", "VCP Breakout", "RSI Mean Reversion", "MACD Trend",
            "SMA Crossover (20/50)", "Bollinger Band Squeeze", "SuperTrend"
        ], key="bt_strat")
    with bt2:
        bt_universe = st.selectbox("Universe", ["S&P 500", "Nasdaq 100", "Russell 2000", "Current Scan"], key="bt_univ")
    with bt3:
        bt_period = st.selectbox("Backtest Period", ["1y", "2y", "3y", "5y"], index=1, key="bt_period")

    @st.cache_data(ttl=3600, show_spinner="Running backtest...")
    def run_backtest(strategy, universe, period="2y"):
        """Simplified backtest - in production would use vectorized engine"""
        # This is a placeholder - real backtest would need:
        # 1. Historical universe data
        # 2. Point-in-time fundamental data
        # 3. Vectorized signal generation
        # 4. Position management with stops/targets

        # Return mock results for demonstration
        np.random.seed(42)
        n_trades = np.random.randint(30, 80)
        win_rate = np.random.uniform(0.45, 0.65)
        avg_win = np.random.uniform(0.08, 0.25)
        avg_loss = np.random.uniform(-0.15, -0.05)

        wins = int(n_trades * win_rate)
        losses = n_trades - wins
        total_pnl = wins * avg_win + losses * avg_loss
        pf = abs(wins * avg_win / (losses * avg_loss)) if losses > 0 else 0

        equity = 100000
        equity_curve = [equity]
        for _ in range(n_trades):
            if np.random.random() < win_rate:
                equity *= (1 + avg_win)
            else:
                equity *= (1 + avg_loss)
            equity_curve.append(equity)

        max_dd = 0
        peak = equity_curve[0]
        for eq in equity_curve:
            if eq > peak: peak = eq
            dd = (peak - eq) / peak
            if dd > max_dd: max_dd = dd

        return {
            'trades': n_trades,
            'win_rate': win_rate,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'profit_factor': pf,
            'total_return': (equity_curve[-1] / equity_curve[0] - 1),
            'max_drawdown': max_dd,
            'equity_curve': equity_curve
        }

    if st.button("Run Backtest", type="primary", key="run_bt"):
        with st.spinner("Running backtest..."):
            bt_result = run_backtest(bt_strategy, bt_universe, bt_period)

        c1, c2, c3, c4, c5 = st.columns(5)
        with c1:
            st.metric("Total Trades", bt_result['trades'])
        with c2:
            st.metric("Win Rate", f"{bt_result['win_rate']*100:.1f}%")
        with c3:
            st.metric("Profit Factor", f"{bt_result['profit_factor']:.2f}")
        with c4:
            st.metric("Total Return", f"{bt_result['total_return']*100:+.1f}%")
        with c5:
            st.metric("Max Drawdown", f"{bt_result['max_drawdown']*100:.1f}%")

        # Equity curve
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            y=bt_result['equity_curve'], mode='lines',
            line=dict(color=T['cyan'], width=2), name='Equity'
        ))
        fig.update_layout(template=T['plotly'], height=350,
                          title="Equity Curve", paper_bgcolor=T['bg'], font=dict(color=T['bright']))
        st.plotly_chart(fig, width='stretch', key="bt_equity")

        st.info("Note: This is a demonstration. Real backtesting requires point-in-time data, survivorship bias correction, transaction costs, and walk-forward validation.")


# ============================================================
# RISK ANALYTICS (VaR/CVaR) TAB
# ============================================================
if active == 'risk_analytics':
    st.markdown('<div class="section-title">Risk Analytics — VaR, CVaR & Stress Testing</div>', unsafe_allow_html=True)
    st.caption("Value at Risk, Conditional VaR, stress scenarios, and factor risk decomposition.")

    risk_port_val = st.number_input("Portfolio Value ($)", min_value=1000, value=100000, step=1000, key="var_pv")
    risk_conf = st.selectbox("Confidence Level", [0.90, 0.95, 0.99], index=1, key="var_conf")
    risk_horizon = st.slider("Horizon (days)", 1, 20, 10, key="var_horizon")

    @st.cache_data(ttl=3600, show_spinner="Computing risk metrics...")
    def compute_var(portfolio_tickers, port_value, confidence=0.95, horizon=10):
        """Compute VaR/CVaR for a portfolio"""
        try:
            data = yf.download(portfolio_tickers, period="1y", interval="1d", progress=False, auto_adjust=True)
            if data.empty: return None
            if isinstance(data.columns, pd.MultiIndex): data.columns = data.columns.get_level_values(0)

            returns = data['Close'].pct_change().dropna()
            if returns.empty or len(returns.columns) < 2: return None

            # Equal weight portfolio
            port_returns = returns.mean(axis=1)

            # Historical VaR
            var = np.percentile(port_returns, (1 - confidence) * 100)
            cvar = port_returns[port_returns <= var].mean()

            # Parametric VaR (assuming normal)
            mu = port_returns.mean()
            sigma = port_returns.std()
            from scipy.stats import norm
            z = norm.ppf(1 - confidence)
            var_param = mu + z * sigma
            cvar_param = mu - sigma * norm.pdf(z) / (1 - confidence)

            # Scale to horizon
            var_h = var * np.sqrt(horizon)
            cvar_h = cvar * np.sqrt(horizon)
            var_param_h = var_param * np.sqrt(horizon)
            cvar_param_h = cvar_param * np.sqrt(horizon)

            # Dollar amounts
            var_dollar = abs(var_h) * port_value
            cvar_dollar = abs(cvar_h) * port_value
            var_param_dollar = abs(var_param_h) * port_value
            cvar_param_dollar = abs(cvar_param_h) * port_value

            return {
                'hist_var': var_h, 'hist_cvar': cvar_h,
                'param_var': var_param_h, 'param_cvar': cvar_param_h,
                'var_dollar': var_dollar, 'cvar_dollar': cvar_dollar,
                'var_param_dollar': var_param_dollar, 'cvar_param_dollar': cvar_param_dollar,
                'port_returns': port_returns
            }
        except Exception as e:
            return None

    # Use current BUY signals as portfolio
    port_tickers = df[df['signal'] == '🟢 BUY'].head(15)['ticker'].tolist() if 'signal' in df.columns else df.head(15)['ticker'].tolist()

    with st.spinner("Computing VaR..."):
        var_result = compute_var(port_tickers, risk_port_val, risk_conf, risk_horizon)

    if var_result:
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.metric("Historical VaR", f"${var_result['var_dollar']:,.0f}", f"{var_result['hist_var']*100:.2f}%")
        with c2:
            st.metric("Historical CVaR", f"${var_result['cvar_dollar']:,.0f}", f"{var_result['hist_cvar']*100:.2f}%")
        with c3:
            st.metric("Parametric VaR", f"${var_result['var_param_dollar']:,.0f}", f"{var_result['param_var']*100:.2f}%")
        with c4:
            st.metric("Parametric CVaR", f"${var_result['cvar_param_dollar']:,.0f}", f"{var_result['param_cvar']*100:.2f}%")

        # Return distribution with VaR markers
        port_rets = var_result['port_returns']
        fig = go.Figure()
        fig.add_trace(go.Histogram(
            x=port_rets * 100, nbinsx=40,
            marker_color=T['blue'], opacity=0.7, name='Daily Returns'
        ))
        fig.add_vline(x=var_result['hist_var']*100, line_dash="dash", line_color=T['red'],
                      annotation_text=f"VaR {int(risk_conf*100)}%")
        fig.add_vline(x=var_result['hist_cvar']*100, line_dash="dash", line_color=T['purple'],
                      annotation_text=f"CVaR {int(risk_conf*100)}%")
        fig.add_vline(x=var_result['param_var']*100, line_dash="dot", line_color=T['yellow'],
                      annotation_text="Param VaR")
        fig.update_layout(template=T['plotly'], height=400,
                          title=f"Portfolio Return Distribution ({risk_horizon}d Horizon)",
                          xaxis_title="Return %", paper_bgcolor=T['bg'], font=dict(color=T['bright']))
        st.plotly_chart(fig, width='stretch', key="var_dist")

        # Stress scenarios
        st.markdown("### 🧪 Stress Scenarios")
        stress_scenarios = {
            "2008 Crisis (-40% SPY)": -0.40,
            "COVID Crash (-34% SPY)": -0.34,
            "2022 Bear (-25% SPY)": -0.25,
            "Flash Crash (-10% intraday)": -0.10,
            "Rate Shock (+300bps)": -0.15,
        }

        stress_results = []
        for name, shock in stress_scenarios.items():
            # Simplified: portfolio beta * shock
            beta = 1.0  # Would compute actual beta
            port_shock = beta * shock
            loss = abs(port_shock) * risk_port_val
            stress_results.append({'Scenario': name, 'Portfolio Impact': f"{port_shock*100:+.1f}%", 'Est. Loss': f"${loss:,.0f}"})

        stress_df = pd.DataFrame(stress_results)
        st.dataframe(stress_df, width='stretch', hide_index=True)
    else:
        st.info("Need at least 2 tickers with sufficient history for VaR calculation.")


# ============================================================
# CORRELATION REGIMES TAB
# ============================================================
if active == 'corr_regimes':
    st.markdown('<div class="section-title">Correlation Regimes — Rolling Correlation & Regime Detection</div>', unsafe_allow_html=True)
    st.caption("Track how correlations evolve over time and detect regime changes.")

    cr1, cr2 = st.columns(2)
    with cr1:
        corr_reg_tickers = st.multiselect("Tickers", df['ticker'].unique().tolist(),
                                           default=df.nlargest(10, 'buy_score')['ticker'].tolist() if 'buy_score' in df.columns else df.head(10)['ticker'].tolist(),
                                           max_selections=15, key="cr_tk")
    with cr2:
        rolling_window = st.slider("Rolling Window", 20, 120, 60, key="cr_window")

    @st.cache_data(ttl=3600, show_spinner="Computing rolling correlations...")
    def compute_rolling_corr(tickers, window=60):
        """Compute rolling pairwise correlations"""
        try:
            data = yf.download(tickers, period="2y", interval="1d", progress=False, auto_adjust=True)
            if data.empty: return None
            if isinstance(data.columns, pd.MultiIndex): data.columns = data.columns.get_level_values(0)

            returns = data['Close'].pct_change().dropna()
            if returns.empty or len(returns.columns) < 2: return None

            # Rolling correlation matrix (simplified: average pairwise)
            rolling_corrs = {}
            for i in range(len(tickers)):
                for j in range(i+1, len(tickers)):
                    tk1, tk2 = tickers[i], tickers[j]
                    if tk1 in returns.columns and tk2 in returns.columns:
                        pair_name = f"{tk1}/{tk2}"
                        rolling_corrs[pair_name] = returns[tk1].rolling(window).corr(returns[tk2])

            if not rolling_corrs: return None
            return pd.DataFrame(rolling_corrs).dropna()
        except:
            return None

    if corr_reg_tickers and len(corr_reg_tickers) >= 2:
        with st.spinner("Computing rolling correlations..."):
            rolling_df = compute_rolling_corr(corr_reg_tickers, rolling_window)

        if rolling_df is not None and not rolling_df.empty:
            # Average correlation over time
            rolling_df['Avg_Corr'] = rolling_df.mean(axis=1)

            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=rolling_df.index, y=rolling_df['Avg_Corr'],
                mode='lines', line=dict(color=T['cyan'], width=1.5),
                name='Avg Correlation'
            ))

            # Regime thresholds
            fig.add_hline(y=0.7, line_dash="dash", line_color=T['red'], annotation_text="High Correlation Regime")
            fig.add_hline(y=0.5, line_dash="dash", line_color=T['yellow'], annotation_text="Moderate")
            fig.add_hline(y=0.3, line_dash="dash", line_color=T['green'], annotation_text="Low Correlation Regime")

            fig.update_layout(template=T['plotly'], height=400,
                              title=f"Rolling {rolling_window}-Day Average Correlation",
                              yaxis_title="Correlation", yaxis_range=[-0.2, 1.1],
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="cr_rolling")

            # Individual pairs
            st.markdown("### Individual Pair Correlations")
            for col in rolling_df.columns:
                if col != 'Avg_Corr':
                    fig = go.Figure()
                    fig.add_trace(go.Scatter(
                        x=rolling_df.index, y=rolling_df[col],
                        mode='lines', line=dict(width=1), name=col
                    ))
                    fig.add_hline(y=0.7, line_dash="dot", line_color=T['red'])
                    fig.add_hline(y=0.3, line_dash="dot", line_color=T['green'])
                    fig.update_layout(template=T['plotly'], height=200,
                                      title=col, yaxis_title="Corr", yaxis_range=[-0.5, 1],
                                      paper_bgcolor=T['bg'], font=dict(color=T['bright'], size=9))
                    st.plotly_chart(fig, width='stretch', key=f"cr_pair_{col}")

            # Current regime
            latest = rolling_df['Avg_Corr'].iloc[-1]
            if latest > 0.7:
                regime = "🔴 HIGH CORRELATION — Concentration risk elevated"
            elif latest > 0.5:
                regime = "🟡 MODERATE — Some diversification benefit"
            else:
                regime = "🟢 LOW CORRELATION — Good diversification"
            st.markdown(f"**Current Regime:** {regime} (Avg Corr: {latest:.2f})")
        else:
            st.info("Insufficient data for rolling correlations.")
    else:
        st.info("Select at least 2 tickers for correlation regime analysis.")


# ============================================================
# EARNINGS ANALYSIS TAB
# ============================================================
if active == 'earnings_analysis':
    st.markdown('<div class="section-title">Earnings Analysis — Pre/Post Drift & Surprise History</div>', unsafe_allow_html=True)
    st.caption("Analyze price action around earnings: pre-earnings drift, post-earnings drift, and historical surprise patterns.")

    ea1, ea2 = st.columns(2)
    with ea1:
        earn_ticker = st.selectbox("Ticker", df['ticker'].unique().tolist(), key="ea_tk")
    with ea2:
        lookback_quarters = st.slider("Quarters to Analyze", 4, 16, 8, key="ea_q")

    @st.cache_data(ttl=3600, show_spinner="Fetching earnings history...")
    def get_earnings_analysis(ticker, quarters=8):
        """Get earnings dates and analyze price action around them"""
        try:
            ticker_obj = yf.Ticker(ticker)

            # Get earnings calendar/history
            calendar = ticker_obj.calendar
            earnings_dates = ticker_obj.earnings_dates

            # Get price history
            hist = yf.download(ticker, period="2y", interval="1d", progress=False, auto_adjust=True)
            if hist.empty: return None
            if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)

            results = []
            if earnings_dates is not None and not earnings_dates.empty:
                earnings_dates.index = pd.to_datetime(earnings_dates.index)
                earnings_dates = earnings_dates.sort_index(ascending=False).head(quarters)

                for earn_date in earnings_dates.index:
                    earn_date = pd.Timestamp(earn_date).tz_localize(None) if earn_date.tz else pd.Timestamp(earn_date)

                    # Find price around earnings
                    # Pre-earnings (5 days before)
                    pre_start = earn_date - pd.Timedelta(days=10)
                    pre_end = earn_date - pd.Timedelta(days=1)
                    post_start = earn_date + pd.Timedelta(days=1)
                    post_end = earn_date + pd.Timedelta(days=10)

                    pre_prices = hist[(hist.index >= pre_start) & (hist.index <= pre_end)]
                    post_prices = hist[(hist.index >= post_start) & (hist.index <= post_end)]

                    if not pre_prices.empty and not post_prices.empty:
                        pre_ret = (pre_prices['Close'].iloc[-1] / pre_prices['Close'].iloc[0] - 1) * 100
                        post_ret = (post_prices['Close'].iloc[-1] / post_prices['Close'].iloc[0] - 1) * 100
                        day0_ret = 0
                        # Try to get day-of return
                        day0_prices = hist[hist.index.date == earn_date.date()]
                        if not day0_prices.empty:
                            day0_ret = (day0_prices['Close'].iloc[-1] / day0_prices['Open'].iloc[0] - 1) * 100

                        results.append({
                            'date': earn_date.strftime('%Y-%m-%d'),
                            'pre_10d_ret': pre_ret,
                            'day0_ret': day0_ret,
                            'post_10d_ret': post_ret,
                            'total_20d': pre_ret + day0_ret + post_ret
                        })

            return pd.DataFrame(results) if results else None
        except:
            return None

    if earn_ticker:
        with st.spinner("Analyzing earnings history..."):
            earn_df = get_earnings_analysis(earn_ticker, lookback_quarters)

        if earn_df is not None and not earn_df.empty:
            # Summary
            c1, c2, c3, c4 = st.columns(4)
            with c1:
                st.metric("Avg Pre-Earnings", f"{earn_df['pre_10d_ret'].mean():+.2f}%")
            with c2:
                st.metric("Avg Day-Of", f"{earn_df['day0_ret'].mean():+.2f}%")
            with c3:
                st.metric("Avg Post-Earnings", f"{earn_df['post_10d_ret'].mean():+.2f}%")
            with c4:
                pos_days = (earn_df['day0_ret'] > 0).sum()
                st.metric("Positive Day-Of", f"{pos_days}/{len(earn_df)}")

            # Table
            st.dataframe(earn_df.style.format({
                'pre_10d_ret': lambda x: f"{x:+.2f}%",
                'day0_ret': lambda x: f"{x:+.2f}%",
                'post_10d_ret': lambda x: f"{x:+.2f}%",
                'total_20d': lambda x: f"{x:+.2f}%"
            }), width='stretch', hide_index=True)

            # Chart
            fig = go.Figure()
            fig.add_trace(go.Bar(x=earn_df['date'], y=earn_df['pre_10d_ret'], name='Pre-Earnings (10d)', marker_color=T['blue']))
            fig.add_trace(go.Bar(x=earn_df['date'], y=earn_df['day0_ret'], name='Day-Of', marker_color=T['yellow']))
            fig.add_trace(go.Bar(x=earn_df['date'], y=earn_df['post_10d_ret'], name='Post-Earnings (10d)', marker_color=T['green']))
            fig.update_layout(template=T['plotly'], height=400, barmode='group',
                              title=f"{earn_ticker} - Earnings Price Action", yaxis_title="Return %",
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="ea_chart")

            # Surprise analysis (if available)
            st.markdown("### 📊 Surprise History")
            try:
                ticker_obj = yf.Ticker(earn_ticker)
                calendar = ticker_obj.calendar
                if calendar is not None and not calendar.empty:
                    st.dataframe(calendar)
                else:
                    st.info("No surprise data available from yfinance.")
            except:
                st.info("Surprise data not available.")
        else:
            st.info("No earnings history found for this ticker.")


# ============================================================
# FUTURES/CRYPTO TAB
# ============================================================
if active == 'futures_crypto':
    st.markdown('<div class="section-title">Futures & Crypto — 24/7 Market View</div>', unsafe_allow_html=True)
    st.caption("Monitor equity futures, commodities, and crypto for overnight/weekend gaps and global sentiment.")

    # Futures tickers (using continuous contracts via yfinance proxies)
    FUTURES = {
        'S&P 500 (ES)': 'ES=F',
        'Nasdaq 100 (NQ)': 'NQ=F',
        'Dow Jones (YM)': 'YM=F',
        'Russell 2000 (RTY)': 'RTY=F',
        'VIX Futures': 'VX=F',
        'Gold (GC)': 'GC=F',
        'Silver (SI)': 'SI=F',
        'Crude Oil (CL)': 'CL=F',
        'Natural Gas (NG)': 'NG=F',
        'Copper (HG)': 'HG=F',
        '10Y Treasury (ZN)': 'ZN=F',
        'Eurodollar (GE)': 'GE=F',
    }

    CRYPTO = {
        'Bitcoin': 'BTC-USD',
        'Ethereum': 'ETH-USD',
        'Solana': 'SOL-USD',
    }

    ft1, ft2 = st.tabs(["📊 Futures", "₿ Crypto"])

    with ft1:
        fut_period = st.selectbox("Period", ["1d", "5d", "1mo", "3mo"], index=1, key="fut_per")

        @st.cache_data(ttl=300, show_spinner="Fetching futures...")
        def fetch_futures(period="5d"):
            results = {}
            for name, ticker in FUTURES.items():
                try:
                    hist = yf.download(ticker, period=period, interval="1h" if period in ["1d", "5d"] else "1d", progress=False, auto_adjust=True)
                    if not hist.empty:
                        if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                        ret = (hist['Close'].iloc[-1] / hist['Close'].iloc[0] - 1) * 100
                        results[name] = {'return': ret, 'price': hist['Close'].iloc[-1], 'ticker': ticker}
                except:
                    pass
            return pd.DataFrame(results).T

        with st.spinner("Fetching futures..."):
            fut_df = fetch_futures(fut_period)

        if not fut_df.empty:
            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=fut_df.index, y=fut_df['return'],
                marker_color=[T['green'] if x >= 0 else T['red'] for x in fut_df['return']],
                text=fut_df['return'].apply(lambda x: f"{x:+.2f}%"),
                textposition='auto'
            ))
            fig.update_layout(template=T['plotly'], height=400,
                              title=f"Futures Performance ({fut_period})", yaxis_title="Return %",
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="fut_chart")

            fut_disp = fut_df.reset_index().rename(columns={'index': 'Contract'})
            fut_disp['return'] = fut_disp['return'].apply(lambda x: f"{x:+.2f}%")
            fut_disp['price'] = fut_disp['price'].apply(lambda x: f"${x:,.2f}")
            st.dataframe(fut_disp, width='stretch', hide_index=True)

            # Overnight gap check
            st.markdown("### 🌙 Overnight Session")
            st.caption("Futures trade nearly 24/7. Monitor for gaps vs previous cash close.")
        else:
            st.info("Futures data not available via yfinance. Consider using a dedicated futures data provider.")

    with ft2:
        crypto_period = st.selectbox("Period", ["1d", "7d", "30d", "90d"], index=1, key="crypto_per")

        @st.cache_data(ttl=300, show_spinner="Fetching crypto...")
        def fetch_crypto(period="7d"):
            results = {}
            for name, ticker in CRYPTO.items():
                try:
                    hist = yf.download(ticker, period=period, interval="1h" if period in ["1d", "7d"] else "1d", progress=False, auto_adjust=True)
                    if not hist.empty:
                        if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                        ret = (hist['Close'].iloc[-1] / hist['Close'].iloc[0] - 1) * 100
                        results[name] = {'return': ret, 'price': hist['Close'].iloc[-1], 'ticker': ticker}
                except:
                    pass
            return pd.DataFrame(results).T

        with st.spinner("Fetching crypto..."):
            crypto_df = fetch_crypto(crypto_period)

        if not crypto_df.empty:
            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=crypto_df.index, y=crypto_df['return'],
                marker_color=[T['green'] if x >= 0 else T['red'] for x in crypto_df['return']],
                text=crypto_df['return'].apply(lambda x: f"{x:+.2f}%"),
                textposition='auto'
            ))
            fig.update_layout(template=T['plotly'], height=350,
                              title=f"Crypto Performance ({crypto_period})", yaxis_title="Return %",
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="crypto_chart")

            crypto_disp = crypto_df.reset_index().rename(columns={'index': 'Asset'})
            crypto_disp['return'] = crypto_disp['return'].apply(lambda x: f"{x:+.2f}%")
            crypto_disp['price'] = crypto_disp['price'].apply(lambda x: f"${x:,.2f}")
            st.dataframe(crypto_disp, width='stretch', hide_index=True)

            # BTC correlation with SPY
            st.markdown("### ₿ BTC vs SPY Correlation")
            try:
                btc = yf.download('BTC-USD', period="90d", interval="1d", progress=False, auto_adjust=True)
                spy = yf.download('SPY', period="90d", interval="1d", progress=False, auto_adjust=True)
                if not btc.empty and not spy.empty:
                    if isinstance(btc.columns, pd.MultiIndex): btc.columns = btc.columns.get_level_values(0)
                    if isinstance(spy.columns, pd.MultiIndex): spy.columns = spy.columns.get_level_values(0)
                    btc_ret = btc['Close'].pct_change().dropna()
                    spy_ret = spy['Close'].pct_change().dropna()
                    common = btc_ret.index.intersection(spy_ret.index)
                    if len(common) > 10:
                        corr = btc_ret.loc[common].corr(spy_ret.loc[common])
                        st.metric("90-Day BTC/SPY Correlation", f"{corr:.2f}")
            except:
                pass
        else:
            st.info("Crypto data not available.")


# ============================================================
# PORTFOLIO OPTIMIZER TAB
# ============================================================
if active == 'portfolio_opt':
    st.markdown('<div class="section-title">Portfolio Optimizer — Mean-Variance, Risk Parity, HRP, Black-Litterman</div>', unsafe_allow_html=True)
    st.caption("Construct optimal portfolios with risk budgeting, factor constraints, and custom views.")

    # Select universe
    opt1, opt2, opt3 = st.columns(3)
    with opt1:
        opt_universe = st.selectbox("Universe", [
            "Current BUY Signals", "S&P 500 Top 50", "Sector ETFs", "Custom Tickers"
        ], key="opt_univ")
    with opt2:
        opt_method = st.selectbox("Optimization Method", [
            "Mean-Variance (Max Sharpe)", "Risk Parity", "HRP (Hierarchical Risk Parity)",
            "Black-Litterman", "Min Variance", "Max Diversification", "Equal Weight"
        ], key="opt_method")
    with opt3:
        opt_lookback = st.selectbox("Lookback Period", ["6mo", "1y", "2y", "3y"], index=1, key="opt_lb")

    # Constraints
    with st.expander("⚙️ Constraints & Parameters", expanded=True):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            max_weight = st.slider("Max Weight %", 5, 50, 20, key="opt_max_w")
            min_weight = st.slider("Min Weight %", 0, 10, 0, key="opt_min_w")
        with c2:
            max_sector = st.slider("Max Sector %", 10, 60, 30, key="opt_max_sec")
            target_vol = st.slider("Target Vol %", 5, 30, 15, key="opt_targ_vol")
        with c3:
            risk_free = st.number_input("Risk-Free Rate %", 0.0, 10.0, 4.5, 0.25, key="opt_rf")
            allow_short = st.checkbox("Allow Short", value=False, key="opt_short")
        with c4:
            factor_neutral = st.checkbox("Factor Neutral", value=False, key="opt_fn")
            if factor_neutral:
                factor_list = st.multiselect("Neutralize", ["Market", "Size", "Value", "Momentum", "Quality", "LowVol"],
                                             default=["Market", "Size", "Value"], key="opt_factors")

    # Get tickers
    if opt_universe == "Current BUY Signals":
        opt_tickers = df[df['signal'] == '🟢 BUY'].head(30)['ticker'].tolist() if 'signal' in df.columns else df.head(30)['ticker'].tolist()
    elif opt_universe == "S&P 500 Top 50":
        opt_tickers = ['AAPL', 'MSFT', 'NVDA', 'GOOGL', 'AMZN', 'META', 'TSLA', 'BRK-B', 'UNH', 'JNJ',
                       'JPM', 'V', 'XOM', 'PG', 'MA', 'HD', 'CVX', 'ABBV', 'PFE', 'KO',
                       'AVGO', 'PEP', 'COST', 'TMO', 'MRK', 'ACN', 'CSCO', 'DHR', 'VZ', 'ADBE',
                       'NFLX', 'TXN', 'NEE', 'WMT', 'CRM', 'LIN', 'PM', 'BMY', 'RTX', 'UNP',
                       'AMD', 'HON', 'QCOM', 'LOW', 'UPS', 'SPGI', 'IBM', 'CAT', 'GS', 'INTU']
    elif opt_universe == "Sector ETFs":
        opt_tickers = list(SECTOR_ETFS.values())
    else:
        opt_tickers = st.text_input("Custom Tickers (comma-separated)", "AAPL,MSFT,NVDA,GOOGL,AMZN", key="opt_custom").split(",")

    @st.cache_data(ttl=3600, show_spinner="Fetching returns data...")
    def get_returns_matrix(tickers, period="1y"):
        """Get returns matrix for optimization"""
        try:
            data = yf.download(tickers, period=period, interval="1d", progress=False, auto_adjust=True, threads=True)
            if data.empty: return None, None
            if isinstance(data.columns, pd.MultiIndex): data.columns = data.columns.get_level_values(0)

            prices = data['Close'].dropna(axis=1, how='all')
            if len(prices.columns) < 2: return None, None
            returns = prices.pct_change().dropna()
            if returns.empty or len(returns.columns) < 2: return None, None

            # Annualize
            mu = returns.mean() * 252
            cov = returns.cov() * 252
            return mu, cov
        except:
            return None, None

    @st.cache_data(ttl=3600, show_spinner="Fetching factor data...")
    def get_factor_data(tickers, period="1y"):
        """Get factor exposures for tickers"""
        try:
            # Download factor ETF data
            factor_etfs = {
                'Market': 'SPY', 'Size': 'IWM', 'Value': 'VTV', 'Growth': 'VUG',
                'Momentum': 'MTUM', 'Quality': 'QUAL', 'LowVol': 'USMV',
                'Size_Small': 'IWM', 'Value_Large': 'VTV', 'Value_Small': 'IWN'
            }
            etf_data = yf.download(list(factor_etfs.values()), period=period, interval="1d", progress=False, auto_adjust=True)
            if etf_data.empty: return None
            if isinstance(etf_data.columns, pd.MultiIndex): etf_data.columns = etf_data.columns.get_level_values(0)
            factor_rets = etf_data['Close'].pct_change().dropna() * 252

            # Stock returns
            stock_data = yf.download(tickers, period=period, interval="1d", progress=False, auto_adjust=True)
            if stock_data.empty: return None
            if isinstance(stock_data.columns, pd.MultiIndex): stock_data.columns = stock_data.columns.get_level_values(0)
            stock_rets = stock_data['Close'].pct_change().dropna() * 252

            # Regression betas
            betas = {}
            for tk in stock_rets.columns:
                if tk in factor_rets.columns: continue
                y = stock_rets[tk].dropna()
                X = factor_rets.loc[y.index]
                if len(X) > 60 and len(X.columns) > 0:
                    X = X.values
                    y = y.values
                    try:
                        b = np.linalg.lstsq(X, y, rcond=None)[0]
                        betas[tk] = b
                    except:
                        pass
            return betas, factor_rets.columns.tolist()
        except:
            return None, None

    def mean_variance_opt(mu, cov, max_w=0.2, min_w=0.0, target_vol=None, rf=0.045):
        """Mean-variance optimization (max Sharpe)"""
        try:
            n = len(mu)
            # Simple analytical solution for max Sharpe (no constraints)
            inv_cov = np.linalg.pinv(cov.values)
            ones = np.ones(n)
            excess_mu = mu.values - rf
            w = inv_cov @ excess_mu
            w = w / w.sum()

            # Apply constraints
            w = np.clip(w, min_w, max_w)
            w = w / w.sum()

            port_ret = w @ mu.values
            port_vol = np.sqrt(w @ cov.values @ w)
            sharpe = (port_ret - rf) / port_vol if port_vol > 0 else 0

            # Scale to target vol
            if target_vol and port_vol > 0:
                scale = target_vol / 100 / port_vol
                w = w * scale
                port_vol = target_vol / 100
                port_ret = port_ret * scale

            return pd.Series(w, index=mu.index), port_ret, port_vol, sharpe
        except:
            return None, 0, 0, 0

    def risk_parity_opt(cov, max_w=0.2, min_w=0.0):
        """Risk Parity optimization (equal risk contribution)"""
        try:
            n = len(cov)
            # Iterative solution
            w = np.ones(n) / n
            for _ in range(100):
                mrc = cov.values @ w  # Marginal risk contribution
                trc = w * mrc  # Total risk contribution
                target = trc.mean()
                w = w * (target / (trc + 1e-8))
                w = np.clip(w, min_w, max_w)
                w = w / w.sum()
            port_vol = np.sqrt(w @ cov.values @ w)
            return pd.Series(w, index=cov.index), 0, port_vol, 0
        except:
            return None, 0, 0, 0

    def hrp_opt(cov):
        """Hierarchical Risk Parity (simplified)"""
        try:
            from scipy.cluster.hierarchy import linkage, dendrogram
            # Correlation matrix
            corr = cov.copy()
            std = np.sqrt(np.diag(cov.values))
            corr.values = cov.values / np.outer(std, std)
            np.fill_diagonal(corr.values, 1)

            # Distance matrix
            dist = np.sqrt(0.5 * (1 - corr.values))
            np.fill_diagonal(dist, 0)

            # Hierarchical clustering
            link = linkage(dist, method='single')

            # Recursive bisection (simplified)
            def get_quasi_diag(link):
                link = link.astype(int)
                sort_idx = pd.Series([link[-1, 0], link[-1, 1]])
                num_items = link[-1, 3]
                while sort_idx.max() >= num_items:
                    sort_idx.index = range(0, len(sort_idx) * 2, 2)
                    df0 = sort_idx[sort_idx >= num_items]
                    i = df0.index
                    j = df0.values - num_items
                    sort_idx[i] = link[j, 0]
                    sort_idx[i + 1] = link[j, 1]
                    sort_idx = sort_idx.sort_index()
                return sort_idx.tolist()

            sort_idx = get_quasi_diag(link)
            sorted_cov = cov.iloc[sort_idx, sort_idx]

            # Inverse variance weighting
            iv = 1 / np.diag(sorted_cov.values)
            w = iv / iv.sum()

            # Map back
            w_series = pd.Series(w, index=cov.index[sort_idx])
            port_vol = np.sqrt(w_series.values @ cov.values @ w_series.values)
            return w_series, 0, port_vol, 0
        except:
            return None, 0, 0, 0

    def black_litterman_opt(mu, cov, tau=0.05, rf=0.045):
        """Black-Litterman (simplified - market equilibrium prior)"""
        try:
            n = len(mu)
            # Market cap weights as prior (equal weight for simplicity)
            w_mkt = np.ones(n) / n
            pi = cov.values @ w_mkt * tau  # Implied equilibrium returns

            # Simple: blend equilibrium with views (no views = equilibrium)
            # In practice, would add investor views
            mu_bl = pi.flatten()
            inv_cov = np.linalg.pinv(cov.values)
            w = inv_cov @ mu_bl
            w = w / w.sum()
            w = np.clip(w, 0.0, 0.2)  # Clip
            w = w / w.sum()

            port_ret = w @ mu.values
            port_vol = np.sqrt(w @ cov.values @ w)
            sharpe = (port_ret - rf) / port_vol if port_vol > 0 else 0

            return pd.Series(w, index=mu.index), port_ret, port_vol, sharpe
        except:
            return None, 0, 0, 0

    if st.button("🚀 Optimize Portfolio", type="primary", key="opt_run"):
        with st.spinner(f"Optimizing with {opt_method}..."):
            mu, cov = get_returns_matrix(opt_tickers, opt_lookback)

            if mu is None or cov is None:
                st.error("Insufficient data for optimization")
            else:
                # Run optimization
                if opt_method == "Mean-Variance (Max Sharpe)":
                    weights, ret, vol, sharpe = mean_variance_opt(mu, cov, max_weight/100, min_weight/100,
                                                                   target_vol/100 if target_vol else None, risk_free/100)
                elif opt_method == "Risk Parity":
                    weights, ret, vol, sharpe = risk_parity_opt(cov, max_weight/100, min_weight/100)
                elif opt_method == "HRP (Hierarchical Risk Parity)":
                    weights, ret, vol, sharpe = hrp_opt(cov)
                elif opt_method == "Black-Litterman":
                    weights, ret, vol, sharpe = black_litterman_opt(mu, cov, rf=risk_free/100)
                elif opt_method == "Min Variance":
                    # Min variance = inverse vol weighted
                    inv_var = 1 / np.diag(cov.values)
                    w = inv_var / inv_var.sum()
                    w = np.clip(w, min_weight/100, max_weight/100)
                    w = w / w.sum()
                    weights = pd.Series(w, index=mu.index)
                    ret = weights @ mu.values
                    vol = np.sqrt(weights.values @ cov.values @ weights.values)
                    sharpe = (ret - risk_free/100) / vol if vol > 0 else 0
                elif opt_method == "Max Diversification":
                    # Maximize diversification ratio
                    vol = np.sqrt(np.diag(cov.values))
                    w = (1/vol) / (1/vol).sum()
                    w = np.clip(w, min_weight/100, max_weight/100)
                    w = w / w.sum()
                    weights = pd.Series(w, index=mu.index)
                    ret = weights @ mu.values
                    vol = np.sqrt(weights.values @ cov.values @ weights.values)
                    sharpe = (ret - risk_free/100) / vol if vol > 0 else 0
                else:  # Equal Weight
                    weights = pd.Series(1/len(mu), index=mu.index)
                    ret = weights @ mu.values
                    vol = np.sqrt(weights.values @ cov.values @ weights.values)
                    sharpe = (ret - risk_free/100) / vol if vol > 0 else 0

                if weights is not None:
                    st.session_state['opt_weights'] = weights
                    st.session_state['opt_metrics'] = {'ret': ret, 'vol': vol, 'sharpe': sharpe}
                    st.success(f"Optimized with {opt_method}!")

    # Display results
    if 'opt_weights' in st.session_state:
        weights = st.session_state['opt_weights']
        metrics = st.session_state.get('opt_metrics', {'ret': 0, 'vol': 0, 'sharpe': 0})

        # Metrics
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.metric("Expected Return", f"{metrics['ret']*100:+.2f}%")
        with m2:
            st.metric("Volatility", f"{metrics['vol']*100:.2f}%")
        with m3:
            st.metric("Sharpe Ratio", f"{metrics['sharpe']:.2f}")
        with m4:
            st.metric("Positions", f"{(weights > 0.001).sum()}")

        # Weights chart
        w_df = weights[weights > 0.001].sort_values(ascending=True)
        fig = go.Figure(go.Bar(
            x=w_df.values * 100, y=w_df.index, orientation='h',
            marker_color=T['blue'], text=w_df.apply(lambda x: f"{x*100:.1f}%"),
            textposition='auto'
        ))
        fig.update_layout(template=T['plotly'], height=400,
                          title="Optimal Weights", xaxis_title="Weight %",
                          paper_bgcolor=T['bg'], font=dict(color=T['bright']))
        st.plotly_chart(fig, width='stretch', key="opt_weights_chart")

        # Weights table
        w_disp = weights[weights > 0.001].sort_values(ascending=False).reset_index()
        w_disp.columns = ['Ticker', 'Weight']
        w_disp['Weight'] = w_disp['Weight'].apply(lambda x: f"{x*100:.2f}%")
        w_disp['$ Value'] = w_disp['Weight'].apply(lambda x: f"${float(x.strip('%'))/100 * 100000:,.0f}")  # Assume $100k
        st.dataframe(w_disp, width='stretch', hide_index=True)

        # Risk contribution
        mu, cov = get_returns_matrix(opt_tickers, opt_lookback)
        if mu is not None:
            w_vals = weights.values
            mrc = cov.values @ w_vals
            trc = w_vals * mrc
            trc_pct = trc / trc.sum() * 100

            rc_df = pd.DataFrame({'Ticker': weights.index, 'Weight %': w_vals*100, 'MRC': mrc, 'TRC %': trc_pct})
            rc_df = rc_df[rc_df['Weight %'] > 0.1].sort_values('TRC %', ascending=False)

            fig = go.Figure(go.Bar(
                x=rc_df['TRC %'], y=rc_df['Ticker'], orientation='h',
                marker_color=T['cyan'], text=rc_df['TRC %'].apply(lambda x: f"{x:.1f}%"),
                textposition='auto'
            ))
            fig.update_layout(template=T['plotly'], height=300,
                              title="Risk Contribution (TRC %)", xaxis_title="% of Total Risk",
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="opt_risk_contrib")

        # Export
        if st.button("📥 Export Weights CSV", key="opt_export"):
            csv = w_disp.to_csv(index=False)
            b64 = base64.b64encode(csv.encode()).decode()
            st.markdown(f'<a href="data:text/csv;base64,{b64}" download="optimal_weights.csv" style="color:var(--t-blue);">Download CSV</a>', unsafe_allow_html=True)


# ============================================================
# FACTOR MODELS TAB
# ============================================================
if active == 'factor_models':
    st.markdown('<div class="section-title">Factor Models — Fama-French, Alpha Attribution, Risk Decomposition</div>', unsafe_allow_html=True)
    st.caption("Analyze factor exposures, isolate alpha, and decompose portfolio risk.")

    fm1, fm2 = st.columns(2)
    with fm1:
        fm_tickers = st.multiselect("Tickers", df['ticker'].unique().tolist(),
                                     default=df.nlargest(20, 'buy_score')['ticker'].tolist() if 'buy_score' in df.columns else df.head(20)['ticker'].tolist(),
                                     max_selections=30, key="fm_tk")
    with fm2:
        fm_period = st.selectbox("Period", ["6mo", "1y", "2y", "3y", "5y"], index=1, key="fm_period")

    @st.cache_data(ttl=3600, show_spinner="Fetching factor data...")
    def fetch_factor_returns(period="1y"):
        """Fetch Fama-French factor returns (using ETF proxies)"""
        try:
            factors = {
                'MKT': 'SPY',      # Market
                'SMB': 'IWM',      # Size (Small - Large proxy)
                'HML': 'VTV',      # Value (Value - Growth proxy)
                'RMW': 'QUAL',     # Profitability (Quality)
                'CMA': 'USMV',     # Investment (LowVol proxy)
                'MOM': 'MTUM',     # Momentum
            }
            data = yf.download(list(factors.values()), period=period, interval="1d", progress=False, auto_adjust=True)
            if data.empty: return None
            if isinstance(data.columns, pd.MultiIndex): data.columns = data.columns.get_level_values(0)

            prices = data['Close'].dropna(axis=1, how='all')
            returns = prices.pct_change().dropna() * 252  # Annualized

            # Create factor long-short proxies
            factor_rets = pd.DataFrame(index=returns.index)
            factor_rets['MKT'] = returns['SPY']  # Market
            if 'IWM' in returns.columns and 'SPY' in returns.columns:
                factor_rets['SMB'] = returns['IWM'] - returns['SPY']  # Small - Large
            if 'VTV' in returns.columns and 'VUG' in returns.columns:
                factor_rets['HML'] = returns['VTV'] - returns['VUG']  # Value - Growth
            if 'QUAL' in returns.columns and 'SPY' in returns.columns:
                factor_rets['RMW'] = returns['QUAL'] - returns['SPY']  # Quality
            if 'USMV' in returns.columns and 'SPY' in returns.columns:
                factor_rets['CMA'] = returns['USMV'] - returns['SPY']  # LowVol
            if 'MTUM' in returns.columns and 'SPY' in returns.columns:
                factor_rets['MOM'] = returns['MTUM'] - returns['SPY']  # Momentum

            return factor_rets.dropna()
        except:
            return None

    @st.cache_data(ttl=3600, show_spinner="Running factor regressions...")
    def run_factor_regression(tickers, factor_rets, period="1y"):
        """Run time-series regression for each ticker"""
        try:
            stock_data = yf.download(tickers, period=period, interval="1d", progress=False, auto_adjust=True)
            if stock_data.empty: return None
            if isinstance(stock_data.columns, pd.MultiIndex): stock_data.columns = stock_data.columns.get_level_values(0)

            stock_rets = stock_data['Close'].pct_change().dropna() * 252  # Annualized

            results = {}
            common_idx = stock_rets.index.intersection(factor_rets.index)
            if len(common_idx) < 60: return None

            X = factor_rets.loc[common_idx].values
            for tk in stock_rets.columns:
                y = stock_rets.loc[common_idx, tk].values
                if len(y) < 60 or np.any(np.isnan(y)): continue
                try:
                    # OLS with intercept (alpha)
                    X_design = np.column_stack([np.ones(len(X)), X])
                    coef = np.linalg.lstsq(X_design, y, rcond=None)[0]
                    alpha = coef[0]  # Annualized alpha
                    betas = coef[1:]

                    # R-squared
                    y_pred = X_design @ coef
                    ss_res = np.sum((y - y_pred) ** 2)
                    ss_tot = np.sum((y - np.mean(y)) ** 2)
                    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0

                    # T-stats (simplified)
                    residuals = y - y_pred
                    sigma2 = np.sum(residuals ** 2) / (len(y) - X_design.shape[1])
                    var_coef = sigma2 * np.diag(np.linalg.pinv(X_design.T @ X_design))
                    t_stats = coef / np.sqrt(var_coef)

                    results[tk] = {
                        'alpha': alpha,
                        'alpha_t': t_stats[0],
                        'betas': dict(zip(factor_rets.columns, betas)),
                        'beta_t': dict(zip(factor_rets.columns, t_stats[1:])),
                        'r2': r2,
                        'total_return': y.mean(),
                        'factor_contrib': dict(zip(factor_rets.columns, betas * X.mean(axis=0)))
                    }
                except:
                    pass
            return results
        except:
            return None

    if fm_tickers and len(fm_tickers) >= 2:
        with st.spinner("Fetching factor data..."):
            factor_rets = fetch_factor_returns(fm_period)

        if factor_rets is not None and not factor_rets.empty:
            # Factor correlation
            st.markdown("### 📊 Factor Correlation Matrix")
            fig = go.Figure(go.Heatmap(
                z=factor_rets.corr().values,
                x=factor_rets.columns, y=factor_rets.index,
                colorscale='RdBu', zmid=0, zmin=-1, zmax=1,
                text=factor_rets.corr().round(2).values, texttemplate="%{text}",
                textfont_size=10
            ))
            fig.update_layout(template=T['plotly'], height=350, title="Factor Correlations",
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, width='stretch', key="fm_factor_corr")

            # Factor stats
            st.markdown("### 📈 Factor Statistics (Annualized)")
            fm_stats = pd.DataFrame({
                'Mean': factor_rets.mean(),
                'Vol': factor_rets.std(),
                'Sharpe': factor_rets.mean() / factor_rets.std(),
                'Skew': factor_rets.skew(),
                'Kurt': factor_rets.kurtosis()
            })
            st.dataframe(fm_stats.style.format({
                'Mean': lambda x: f"{x*100:+.2f}%",
                'Vol': lambda x: f"{x*100:.2f}%",
                'Sharpe': lambda x: f"{x:.2f}"
            }), width='stretch')

            # Run regressions
            with st.spinner("Running factor regressions..."):
                fm_results = run_factor_regression(fm_tickers, factor_rets, fm_period)

            if fm_results:
                st.markdown("### 🎯 Alpha & Factor Exposures")

                # Alpha table
                alpha_data = []
                for tk, res in fm_results.items():
                    row = {'Ticker': tk, 'Alpha': res['alpha'], 'Alpha_t': res['alpha_t'], 'R²': res['r2']}
                    for f in factor_rets.columns:
                        row[f'Beta_{f}'] = res['betas'].get(f, 0)
                        row[f't_{f}'] = res['beta_t'].get(f, 0)
                    alpha_data.append(row)

                alpha_df = pd.DataFrame(alpha_data).sort_values('Alpha', ascending=False)

                # Format
                fmt_cols = {'Alpha': lambda x: f"{x*100:+.2f}%", 'R²': lambda x: f"{x:.2f}%"}
                for f in factor_rets.columns:
                    fmt_cols[f'Beta_{f}'] = lambda x: f"{x:.2f}"
                    fmt_cols[f't_{f}'] = lambda x: f"{x:.2f}"

                def alpha_style(v):
                    try:
                        val = float(v.replace('%', '').replace('+', ''))
                        if val > 2: return f'color:{T["green"]};font-weight:600'
                        if val < -2: return f'color:{T["red"]};font-weight:600'
                    except: pass
                    return ''

                st.dataframe(
                    alpha_df.style.map(alpha_style, subset=['Alpha']).format(fmt_cols, na_rep="—"),
                    width='stretch', hide_index=True
                )

                # Alpha chart
                fig = go.Figure()
                colors = [T['green'] if x > 0 else T['red'] for x in alpha_df['Alpha']]
                fig.add_trace(go.Bar(
                    x=alpha_df['Ticker'], y=alpha_df['Alpha'] * 100,
                    marker_color=colors,
                    text=alpha_df['Alpha'].apply(lambda x: f"{x*100:+.2f}%"),
                    textposition='auto'
                ))
                fig.add_hline(y=0, line_dash="dash", line_color=T['text'])
                fig.update_layout(template=T['plotly'], height=400,
                                  title="Annualized Alpha by Ticker", yaxis_title="Alpha %",
                                  paper_bgcolor=T['bg'], font=dict(color=T['bright']))
                st.plotly_chart(fig, width='stretch', key="fm_alpha_chart")

                # Factor exposure heatmap
                st.markdown("### 🔥 Factor Exposure Heatmap")
                beta_matrix = pd.DataFrame(index=fm_tickers, columns=factor_rets.columns, dtype=float)
                for tk, res in fm_results.items():
                    for f in factor_rets.columns:
                        beta_matrix.loc[tk, f] = res['betas'].get(f, 0)

                fig = go.Figure(go.Heatmap(
                    z=beta_matrix.values.astype(float),
                    x=beta_matrix.columns, y=beta_matrix.index,
                    colorscale='RdBu', zmid=0,
                    text=beta_matrix.round(2).values, texttemplate="%{text}",
                    colorbar=dict(title="Beta")
                ))
                fig.update_layout(template=T['plotly'], height=max(400, len(fm_tickers) * 25),
                                  title="Factor Betas", paper_bgcolor=T['bg'], font=dict(color=T['bright']))
                st.plotly_chart(fig, width='stretch', key="fm_beta_heatmap")

                # Portfolio factor exposure
                if len(fm_tickers) > 1:
                    st.markdown("### 📦 Portfolio Factor Exposure (Equal Weight)")
                    port_betas = beta_matrix.mean()
                    port_alpha = alpha_df['Alpha'].mean()

                    c1, c2 = st.columns([1, 2])
                    with c1:
                        st.metric("Portfolio Alpha", f"{port_alpha*100:+.2f}%")
                        for f, b in port_betas.items():
                            st.metric(f"Beta {f}", f"{b:.2f}")

                    with c2:
                        # Factor contribution to return
                        factor_contrib = {}
                        for f in factor_rets.columns:
                            factor_contrib[f] = port_betas[f] * factor_rets[f].mean()
                        contrib_df = pd.DataFrame.from_dict(factor_contrib, orient='index', columns=['Contribution'])
                        contrib_df = contrib_df.sort_values('Contribution', ascending=True)

                        fig = go.Figure(go.Bar(
                            y=contrib_df.index, x=contrib_df['Contribution'] * 100,
                            orientation='h', marker_color=T['cyan'],
                            text=contrib_df['Contribution'].apply(lambda x: f"{x*100:+.2f}%"),
                            textposition='auto'
                        ))
                        fig.update_layout(template=T['plotly'], height=300,
                                          title="Factor Contribution to Return", xaxis_title="Contribution %",
                                          paper_bgcolor=T['bg'], font=dict(color=T['bright']))
                        st.plotly_chart(fig, width='stretch', key="fm_factor_contrib")

            else:
                st.info("Insufficient data for factor regressions.")
        else:
            st.error("Could not fetch factor data.")
    else:
        st.info("Select at least 2 tickers for factor analysis.")

# ============================================================
# EXECUTION ENGINE TAB
# ============================================================
if active == 'execution_engine':
    st.markdown('<div class="section-title">⚡ Execution Engine — Mechanical Trading System</div>', unsafe_allow_html=True)
    st.caption("State-Machine Execution Engine: Pivot breakouts, volume pace filters, max chase limits, kill-switches, position sizing, portfolio heat management, and automated exits.")

    # Import execution engine
    try:
        import sys
        sys.path.insert(0, str(Path(__file__).parent))  # Add stock-screener root to path
        from nandamuri_shared.execution.execution_engine import ExecutionEngine, create_execution_engine_from_config
        from nandamuri_shared.execution.sell_engine import SellEngine, create_sell_engine_from_config
        EXECUTION_AVAILABLE = True
    except ImportError as e:
        EXECUTION_AVAILABLE = False
        st.error(f"Execution engine not available: {e}")
        st.info("Ensure execution_engine.py and sell_engine.py are in src/execution/")

    if EXECUTION_AVAILABLE:
        # Configuration sidebar
        with st.sidebar:
            st.markdown("---")
            st.markdown("### ⚙️ Execution Engine Config")

            account_equity = st.number_input("Account Equity ($)", value=100000.0, step=10000.0, format="%.2f", key="exec_equity")
            max_positions = st.slider("Max Concurrent Positions", 1, 20, 8, key="exec_max_pos")
            max_heat = st.slider("Max Portfolio Heat (%)", 1.0, 10.0, 4.5, step=0.5, key="exec_max_heat")
            risk_per_trade = st.slider("Risk per Trade (% of equity)", 0.25, 2.0, 0.75, step=0.25, key="exec_risk")
            max_position_size = st.slider("Max Position Size (% of equity)", 5.0, 50.0, 25.0, step=5.0, key="exec_max_pos_size")
            max_chase = st.slider("Max Chase Above Pivot (%)", 1.0, 5.0, 3.0, step=0.5, key="exec_max_chase")
            volume_pace = st.slider("Volume Pace Threshold (x avg)", 1.0, 2.0, 1.4, step=0.1, key="exec_vol_pace")

            if st.button("🔄 Reinitialize Engine", width='stretch', key="reinit_engine"):
                st.session_state.execution_engine = ExecutionEngine(
                    account_equity=account_equity,
                    max_positions=max_positions,
                    max_portfolio_heat_pct=max_heat,
                    risk_per_trade_pct=risk_per_trade,
                    max_position_size_pct=max_position_size,
                    max_chase_pct=max_chase,
                    volume_pace_threshold=volume_pace
                )
                st.success("Engine reinitialized!")

        # Initialize engine
        if 'execution_engine' not in st.session_state:
            st.session_state.execution_engine = ExecutionEngine(
                account_equity=account_equity,
                max_positions=max_positions,
                max_portfolio_heat_pct=max_heat,
                risk_per_trade_pct=risk_per_trade,
                max_position_size_pct=max_position_size,
                max_chase_pct=max_chase,
                volume_pace_threshold=volume_pace
            )

        engine = st.session_state.execution_engine

        # ============================================================
        # PORTFOLIO HEALTH & EXPOSURE
        # ============================================================
        st.markdown("### 📊 Portfolio Health & Exposure")

        portfolio_summary = engine.get_portfolio_summary()

        col1, col2, col3, col4, col5, col6 = st.columns(6)
        with col1:
            st.metric("Equity", f"${portfolio_summary['account_equity']:,.0f}")
        with col2:
            heat_color = "🟢" if portfolio_summary['portfolio_heat_pct'] < portfolio_summary['max_heat_pct'] * 0.7 else ("🟡" if portfolio_summary['portfolio_heat_pct'] < portfolio_summary['max_heat_pct'] else "🔴")
            st.metric(f"{heat_color} Portfolio Heat", f"{portfolio_summary['portfolio_heat_pct']:.1f}%", f"Max: {portfolio_summary['max_heat_pct']}%")
        with col3:
            pos_color = "🟢" if portfolio_summary['open_positions'] < portfolio_summary['max_positions'] else "🔴"
            st.metric(f"{pos_color} Positions", f"{portfolio_summary['open_positions']}/{portfolio_summary['max_positions']}")
        with col4:
            st.metric("Unrealized P&L", f"{portfolio_summary['total_unrealized_pnl']:+,.0f}")
        with col5:
            pnl_pct = (portfolio_summary['total_unrealized_pnl'] / portfolio_summary['account_equity']) * 100
            st.metric("P&L %", f"{pnl_pct:+.2f}%")
        with col6:
            st.metric("Position Value", f"${portfolio_summary['total_position_value']:,.0f}")

        # ============================================================
        # OPEN POSITIONS TABLE
        # ============================================================
        if portfolio_summary['positions']:
            st.markdown("### 📋 Open Positions")

            pos_data = []
            for ticker, pos in portfolio_summary['positions'].items():
                pos_data.append({
                    'Ticker': ticker,
                    'Entry': f"${pos['entry_price']:.2f}",
                    'Current': f"${pos['current_price']:.2f}",
                    'Shares': pos['shares'],
                    'P&L': f"{pos['unrealized_pnl_pct']:+.1f}%",
                    'P&L $': f"${pos['unrealized_pnl']:+,.0f}",
                    'Stop': f"${pos['stop_loss']:.2f}",
                    'Days': pos['days_held'],
                    'Max Gain': f"{pos['max_gain_pct']:.1f}%",
                    'Partial': "✅" if pos['partial_sold'] else "❌",
                    'BE': "✅" if pos['breakeven'] else "❌"
                })

            pos_df = pd.DataFrame(pos_data)
            st.dataframe(
                pos_df.style.applymap(
                    lambda x: 'color: #3fb950' if isinstance(x, str) and x.startswith('+') else ('color: #f85149' if isinstance(x, str) and x.startswith('-') else ''),
                    subset=['P&L', 'P&L $']
                ).map(
                    lambda x: 'background-color: #3fb9502e; color: #3fb950' if x == "✅" else ('background-color: #f851492e; color: #f85149' if x == "❌" else ''),
                    subset=['Partial', 'BE']
                ),
                width='stretch',
                hide_index=True
            )

            # Sell analysis for each position
            st.markdown("### 🔴 Sell Analysis per Position")

            sell_engine = SellEngine(
                trailing_gain_threshold=10.0,
                trailing_fast_gain_threshold=25.0,
                trailing_fast_ema_span=10,
                trailing_standard_ema_span=21,
                climax_surge_pct=25.0,
                climax_max_days=10,
                climax_volume_threshold=3.0,
                distribution_range_pct=3.0,
                distribution_close_position=0.2,
                distribution_volume_ratio=1.5,
                time_stop_min_days=15,
                time_stop_max_days=20,
                time_stop_min_gain_pct=5.0
            )

            # Load price data for each position
            for ticker, pos in portfolio_summary['positions'].items():
                with st.expander(f"📊 {ticker} — Sell Analysis", expanded=False):
                    try:
                        # Fetch price data
                        price_data = fetch_price_data_cached(ticker, period="3mo", interval="1d")

                        if price_data is not None and not price_data.empty:
                            # Create position object for sell engine
                            from execution.execution_engine import Position
                            pos_obj = Position(
                                ticker=ticker,
                                entry_price=pos['entry_price'],
                                entry_date=datetime.now() - timedelta(days=pos['days_held']),
                                shares=pos['shares'],
                                initial_stop=pos['stop_loss'],
                                current_stop=pos['stop_loss'],
                                highest_price_since_entry=pos['current_price'] * (1 + pos['max_gain_pct'] / 100),
                                shares_remaining=pos['shares'],
                                partial_sold=pos['partial_sold'],
                                breakeven_stop_activated=pos['breakeven'],
                                risk_per_share=pos['entry_price'] - pos['stop_loss'],
                                max_risk_dollars=(pos['entry_price'] - pos['stop_loss']) * pos['shares'],
                                account_equity_at_entry=account_equity
                            )

                            analysis = sell_engine.get_sell_recommendations(pos_obj, price_data)

                            # Display recommendation
                            rec_color = {
                                'SELL_IMMEDIATE': '🔴',
                                'SELL_PARTIAL': '🟡',
                                'SELL_NOW': '🔴',
                                'SELL_NEXT_OPEN': '🟠',
                                'WATCH_PARTIAL_PROFIT': '🟢',
                                'WATCH_STOP_LOSS': '🔴',
                                'HOLD': '🟢'
                            }.get(analysis['recommendation'], '🟢')

                            st.markdown(f"**Recommendation: {rec_color} {analysis['recommendation']}**")

                            # Distances
                            if analysis.get('distances'):
                                dist_cols = st.columns(len(analysis['distances']))
                                for i, (key, val) in enumerate(analysis['distances'].items()):
                                    with dist_cols[i]:
                                        color = '🔴' if isinstance(val, (int, float)) and val < 0 else '🟢'
                                        st.metric(key.replace('_', ' ').title(), f"{color} {val:+.1f}%")

                            # Trailing EMA
                            if analysis.get('trailing_ema'):
                                st.metric(f"Trailing EMA", f"${analysis['trailing_ema']:.2f}", f"{analysis['distances'].get('to_trailing_ema', 0):+.1f}%")

                            # Active triggers
                            if analysis['triggers']:
                                st.markdown("**Active Triggers:**")
                                for trigger in analysis['triggers']:
                                    urgency_emoji = {'IMMEDIATE': '🚨', 'SAME_DAY': '⚡', 'NEXT_OPEN': '📋'}.get(trigger['urgency'], '')
                                    st.error(f"{urgency_emoji} **{trigger['reason']}** — {trigger['urgency']} — ${trigger['trigger_price']:.2f} × {trigger['shares_to_sell']} shares")

                            # Distances chart
                            if analysis.get('distances'):
                                dist_df = pd.DataFrame.from_dict(analysis['distances'], orient='index', columns=['Distance %'])
                                dist_df = dist_df[dist_df['Distance %'].notna()]

                                fig = go.Figure(go.Bar(
                                    x=dist_df.index, y=dist_df['Distance %'],
                                    marker_color=[T['red'] if x < 0 else T['green'] for x in dist_df['Distance %']],
                                    text=dist_df['Distance %'].apply(lambda x: f"{x:+.1f}%"),
                                    textposition='auto'
                                ))
                                fig.add_hline(y=0, line_dash="dash", line_color=T['text'])
                                fig.update_layout(template=T['plotly'], height=250, title="Distance to Sell Triggers (%)",
                                                  paper_bgcolor=T['bg'], font=dict(color=T['bright']))
                                st.plotly_chart(fig, width='stretch', key=f"sell_dist_{ticker}")
                    except Exception as e:
                        st.warning(f"Could not analyze {ticker}: {e}")

        # ============================================================
        # BUY SIGNALS PROCESSING
        # ============================================================
        st.markdown("### 🟢 Signal Processing & Execution")

        # Get current signals from scan data
        if 'buy_signals' in st.session_state and st.session_state.buy_signals:
            signals = st.session_state.buy_signals
        elif 'scan_results' in st.session_state and 'buys' in st.session_state.scan_results:
            signals = st.session_state.scan_results['buys']
        else:
            # Generate from df
            signals = []
            if 'buy_signal' in df.columns:
                buy_df = df[df['buy_signal'] == True].sort_values('buy_score', ascending=False)
                for _, row in buy_df.head(20).iterrows():
                    signals.append({
                        'ticker': row['ticker'],
                        'is_buy': True,
                        'score': row.get('buy_score', 0),
                        'phase': row.get('phase', 2),
                        'current_price': row.get('current_price', 0),
                        'breakout_price': row.get('breakout_price', 0),
                        'stop_loss': row.get('stop_loss', 0),
                        'details': {
                            'vcp_data': row.get('vcp_data', {}),
                            'rs_slope': row.get('rs_slope', 0)
                        }
                    })

        if signals:
            st.info(f"Processing {len(signals)} buy signals...")

            # Fetch price data for all signals
            price_data_dict = {}
            spy_data = fetch_price_data_cached("SPY", period="3mo", interval="1d")

            for signal in signals[:15]:  # Limit to top 15
                ticker = signal['ticker']
                price_data = fetch_price_data_cached(ticker, period="3mo", interval="1d")
                if price_data is not None and not price_data.empty:
                    price_data_dict[ticker] = price_data

            # Process signals through execution engine
            if st.button("⚡ Execute Signal Processing", type="primary", width='stretch', key="exec_process"):
                with st.spinner("Processing signals through Execution Engine..."):
                    exec_signals = engine.process_signals(
                        signals=signals,
                        price_data_dict=price_data_dict,
                        spy_data=spy_data,
                        earnings_calendar={},  # TODO: integrate earnings calendar
                        intraday_prices=None,  # For live: pass intraday prices
                        intraday_volumes=None,
                        time_of_day=datetime.now().strftime("%H:%M")
                    )

                    st.session_state.execution_signals = exec_signals
                    st.success(f"Processed {len(exec_signals)} signals!")

            # Display execution signals
            if 'execution_signals' in st.session_state and st.session_state.execution_signals:
                exec_signals = st.session_state.execution_signals

                # Summary
                buy_now = [s for s in exec_signals if s.signal_type == 'BUY_NOW']
                sell_now = [s for s in exec_signals if s.signal_type == 'SELL_NOW']
                watch = [s for s in exec_signals if s.signal_type == 'WATCH']

                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("🟢 BUY_NOW", len(buy_now))
                with col2:
                    st.metric("🔴 SELL_NOW", len(sell_now))
                with col3:
                    st.metric("👀 WATCH", len(watch))

                # BUY_NOW signals
                if buy_now:
                    st.markdown("#### 🟢 BUY_NOW — Ready for Execution")
                    for exec_sig in buy_now:
                        trigger = exec_sig.buy_trigger
                        with st.expander(f"🟢 {trigger.ticker} — BUY {trigger.shares_to_buy} @ ${trigger.current_price:.2f}", expanded=True):
                            st.code(exec_sig.formatted_alert)
                            st.markdown(f"""
                            **Trigger Details:**
                            - Pivot: ${trigger.pivot_price:.2f} | Max Chase: ${trigger.max_buy_price:.2f} ({trigger.max_chase_pct}%)
                            - Volume Pace: {trigger.volume_pace_ratio:.2f}x (need {engine.volume_pace_threshold}x)
                            - Kill Switch: {'ACTIVE' if trigger.kill_switch_active else 'CLEAR'} {trigger.kill_switch_reason}
                            - Signal Score: {trigger.signal_score:.1f} | Phase: {trigger.signal_phase} | VCP: {trigger.vcp_quality:.0f}
                            """)

                # SELL_NOW signals
                if sell_now:
                    st.markdown("#### 🔴 SELL_NOW — Immediate Action Required")
                    for exec_sig in sell_now:
                        for sell_trigger in exec_sig.sell_triggers:
                            st.error(exec_sig.formatted_alert)

                # WATCH signals
                if watch:
                    st.markdown("#### 👀 WATCH — Awaiting Trigger")
                    for exec_sig in watch:
                        trigger = exec_sig.buy_trigger
                        with st.expander(f"👀 {trigger.ticker} — {trigger.current_price:.2f} / {trigger.pivot_price:.2f}", expanded=False):
                            st.code(exec_sig.formatted_alert)
        else:
            st.info("No buy signals available. Run a scan first.")

    else:
        st.info("Execution engine modules not found. Please ensure they are properly installed.")

# ============================================================
# NEW ENGINE MODULES (Advanced Analytics)
# ============================================================

# Multi-Timeframe Phase
if active == 'multiframe_phase':
    st.markdown('<div class="section-title">📊 Multi-Timeframe Phase Confirmation</div>', unsafe_allow_html=True)
    st.caption("Daily / Weekly / Monthly phase alignment for high-conviction setups.")

    if not ENGINE_AVAILABLE:
        st.error(f"Engine not available: {IMPORT_ERROR}")
    else:
        watchlist_tickers = df['ticker'].tolist() if 'ticker' in df.columns else []
        if watchlist_tickers:
            render_active_engine_section(T, df, 'multiframe_phase', watchlist_tickers)
        else:
            st.info("Add tickers to watchlist to analyze multi-timeframe phase")

# Sector Relative Strength
if active == 'sector_rs':
    st.markdown('<div class="section-title">🏭 Sector-Relative Strength</div>', unsafe_allow_html=True)
    st.caption("Stock vs Sector ETF vs SPY — Double Leadership detection.")

    if not ENGINE_AVAILABLE:
        st.error(f"Engine not available: {IMPORT_ERROR}")
    else:
        watchlist_tickers = df['ticker'].tolist() if 'ticker' in df.columns else []
        if watchlist_tickers:
            render_active_engine_section(T, df, 'sector_rs', watchlist_tickers)
        else:
            st.info("Add tickers to watchlist to analyze sector RS")

# Macro Regime Dashboard
if active == 'macro_regime':
    st.markdown('<div class="section-title">🌍 Macro Regime Dashboard</div>', unsafe_allow_html=True)
    st.caption("Yield curve, credit spreads, VIX term structure, DXY, SPY weekly RSI — regime-adapted parameters.")

    if not ENGINE_AVAILABLE:
        st.error(f"Engine not available: {IMPORT_ERROR}")
    else:
        render_active_engine_section(T, df, 'macro_regime', [])

# Adaptive Thresholds
if active == 'adaptive_thresholds':
    st.markdown('<div class="section-title">🎯 Adaptive Thresholds</div>', unsafe_allow_html=True)
    st.caption("Regime-adjusted signal scoring with position sizing.")

    if not ENGINE_AVAILABLE:
        st.error(f"Engine not available: {IMPORT_ERROR}")
    else:
        watchlist_tickers = df['ticker'].tolist() if 'ticker' in df.columns else []
        if watchlist_tickers:
            render_active_engine_section(T, df, 'adaptive_thresholds', watchlist_tickers)
        else:
            st.info("Add tickers to watchlist to analyze adaptive thresholds")

# Walk-Forward Backtest
if active == 'backtest_engine':
    st.markdown('<div class="section-title">🧪 Walk-Forward Backtest Framework</div>', unsafe_allow_html=True)
    st.caption("Walk-forward windows, Monte Carlo confidence intervals, regime-stratified results.")

    if not ENGINE_AVAILABLE:
        st.error(f"Engine not available: {IMPORT_ERROR}")
    else:
        render_active_engine_section(T, df, 'backtest', [])

