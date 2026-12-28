# ============================================================
# HEADER_AND_TOKENS.PY — Market header bar + design token helpers
# Now references unified design_system.py tokens (--ds-*) as primary.
# Kept self-contained token definitions for backward compatibility.
# ============================================================

import streamlit as st
import yfinance as yf
import pandas as pd
from datetime import datetime

try:
    import zoneinfo
except ImportError:
    import pytz as zoneinfo

# ── Design Tokens (Complete, self-contained) ──
# These are kept for backward compatibility but now reference
# the unified design_system.py colors where applicable.
DESIGN_TOKENS = {
    "color": {
        "bg": {"dark": "#0B0E14", "light": "#FAFBFC"},
        "bg-elevated": {"dark": "#151B26", "light": "#F7F9FC"},
        "bg-hover": {"dark": "#1C2330", "light": "#EEF2F6"},
        "bg-active": {"dark": "#2A3340", "light": "#D0D7DE"},
        "border": {"dark": "#2A3340", "light": "#D0D7DE"},
        "border-strong": {"dark": "#484f58", "light": "#8b949e"},
        "text-primary": {"dark": "#E5E7EB", "light": "#14171C"},
        "text-secondary": {"dark": "#8B949E", "light": "#6E7681"},
        "text-muted": {"dark": "#8B949E", "light": "#6E7681"},
        "text-inverse": {"dark": "#0B0E14", "light": "#ffffff"},
        "signal": {
            "buy": {"dark": "#3FB950", "light": "#1A7F37"},
            "sell": {"dark": "#F85149", "light": "#CF222E"},
            "hold": {"dark": "#DBAB09", "light": "#9A6700"},
            "risk-on": {"dark": "#539BF5", "light": "#0969DA"},
            "risk-off": {"dark": "#DBAB09", "light": "#9A6700"},
            "liquidity-high": {"dark": "#3FB950", "light": "#1A7F37"},
            "liquidity-low": {"dark": "#F85149", "light": "#CF222E"},
            "catalyst": {"dark": "#A371F7", "light": "#8250DF"},
            "breakout": {"dark": "#539BF5", "light": "#0969DA"},
        },
        "market": {
            "spy": {"dark": "#539BF5", "light": "#0969DA"},
            "vix": {"dark": "#F85149", "light": "#CF222E"},
            "dxy": {"dark": "#A371F7", "light": "#8250DF"},
            "tnx": {"dark": "#DBAB09", "light": "#9A6700"},
        },
        "chart": {
            "up": {"dark": "#3FB950", "light": "#1A7F37"},
            "down": {"dark": "#F85149", "light": "#CF222E"},
            "volume": {"dark": "#539BF544", "light": "#0969DA44"},
            "vwap": {"dark": "#DBAB09", "light": "#9A6700"},
            "sma20": {"dark": "#539BF5", "light": "#0969DA"},
            "sma50": {"dark": "#A371F7", "light": "#8250DF"},
            "sma200": {"dark": "#F85149", "light": "#CF222E"},
        }
    },
    "space": {
        "0": "0", "1": "4px", "2": "8px", "3": "12px", "4": "16px",
        "5": "24px", "6": "32px", "8": "48px", "10": "64px",
    },
    "typography": {
        "fontFamilies": {
            "mono": "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace",
            "sans": "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
            "display": "Inter, -apple-system, BlinkMacSystemFont, 'SF Pro Display', sans-serif",
        },
        "fontSizes": {
            "xs": "0.625rem", "sm": "0.75rem", "base": "0.875rem", "lg": "1rem",
            "xl": "1.125rem", "2xl": "1.25rem", "3xl": "1.5rem", "4xl": "2rem",
        },
        "fontWeights": {"normal": "400", "medium": "500", "semibold": "600", "bold": "700"},
        "lineHeights": {"tight": "1.1", "normal": "1.5", "relaxed": "1.75"},
        "letterSpacing": {"tight": "-0.02em", "normal": "0", "wide": "0.05em", "wider": "0.1em"},
    },
    "radius": {"none": "0", "sm": "6px", "base": "8px", "md": "10px", "lg": "14px", "xl": "20px", "full": "9999px"},
    "shadow": {
        "sm": "0 1px 2px rgba(0,0,0,0.05)",
        "base": "0 1px 3px rgba(0,0,0,0.1), 0 1px 2px rgba(0,0,0,0.06)",
        "md": "0 4px 6px rgba(0,0,0,0.07), 0 2px 4px rgba(0,0,0,0.06)",
        "lg": "0 10px 15px rgba(0,0,0,0.1), 0 4px 6px rgba(0,0,0,0.05)",
        "xl": "0 20px 25px rgba(0,0,0,0.15), 0 10px 10px rgba(0,0,0,0.04)",
        "glow-green": "0 0 12px rgba(63,185,80,0.4)",
        "glow-red": "0 0 12px rgba(248,81,73,0.4)",
        "glow-blue": "0 0 12px rgba(83,155,245,0.4)",
    },
    "transition": {"fast": "150ms ease", "base": "200ms ease", "slow": "300ms ease"},
    "zIndex": {"dropdown": "100", "sticky": "200", "modal": "300", "popover": "400", "tooltip": "500", "toast": "600", "header": "1000"},
    "breakpoint": {"sm": "640px", "md": "768px", "lg": "1024px", "xl": "1280px", "2xl": "1536px"},
}

def resolve_tokens(theme: str = "dark") -> dict:
    """Flatten design tokens for a specific theme into CSS variables."""
    tokens = DESIGN_TOKENS
    resolved = {}

    # Colors
    for category, values in tokens["color"].items():
        if isinstance(values, dict) and ("dark" in values or "light" in values):
            key = f"--t-{category.replace('_', '-')}"
            resolved[key] = values[theme]
        elif isinstance(values, dict):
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


def render_design_tokens(theme: str = "dark"):
    """Inject design token CSS variables into :root"""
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
# BLOOMBERG-STYLE LIVE MARKET HEADER BAR
# ============================================================
def render_market_header():
    """Render Bloomberg-style header with live SPY/VIX/DXY/TNX"""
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

    # Get current time in Eastern Time (market hours are in ET)
    try:
        import zoneinfo
        et_tz = zoneinfo.ZoneInfo("America/New_York")
        now_et = datetime.now(et_tz)
    except ImportError:
        import pytz
        et_tz = pytz.timezone("America/New_York")
        now_et = datetime.now(et_tz)

    hour = now_et.hour
    minute = now_et.minute

    # Market hours in Eastern Time
    if 4 <= hour < 9 or (hour == 9 and minute < 30):
        session = "PRE-MARKET"
        session_color = "var(--ds-purple)"
        session_bg = "var(--ds-purple)1a"
    elif (hour == 9 and minute >= 30) or (9 < hour < 16) or (hour == 16 and minute == 0):
        session = "LIVE"
        session_color = "var(--ds-green)"
        session_bg = "var(--ds-green)1a"
    elif 16 <= hour < 20:
        session = "AFTER-HOURS"
        session_color = "var(--ds-yellow)"
        session_bg = "var(--ds-yellow)1a"
    else:
        session = "CLOSED"
        session_color = "var(--ds-muted)"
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

        change_color = "var(--ds-green)" if change >= 0 else "var(--ds-red)"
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

    html = f"""
    <style>
    .market-header {{
        position: fixed;
        top: 0; left: 0; right: 0;
        height: 40px;
        background: var(--ds-header);
        border-bottom: 1px solid var(--ds-border);
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 0 var(--space-4);
        z-index: var(--z-header);
        font-family: var(--ds-font-mono);
        font-size: var(--text-sm);
    }}
    .market-header-left {{ display: flex; align-items: center; gap: var(--space-6); }}
    .market-header-right {{ display: flex; align-items: center; gap: var(--space-4); }}
    .market-title {{
        font-family: var(--ds-font-sans);
        font-weight: var(--weight-bold);
        font-size: var(--text-lg);
        color: var(--ds-bright);
        letter-spacing: -0.02em;
    }}
    .market-tiles {{ display: flex; gap: var(--space-3); }}
    .market-tile {{
        background: var(--ds-bg);
        border: 1px solid var(--ds-border);
        border-radius: var(--radius-sm);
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
    .market-tile.flash-green::before {{ background: linear-gradient(90deg, transparent, rgba(63,185,80,0.3), transparent); opacity: 1; animation: flashPulse 1s ease-out; }}
    .market-tile.flash-red::before {{ background: linear-gradient(90deg, transparent, rgba(248,81,73,0.3), transparent); opacity: 1; animation: flashPulse 1s ease-out; }}
    @keyframes flashPulse {{ 0% {{ opacity: 0.8; }} 100% {{ opacity: 0; }} }}
    .market-label {{ font-size: var(--text-xs); color: var(--ds-muted); text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 1px; }}
    .market-price {{ font-weight: var(--weight-semibold); color: var(--ds-bright); font-size: var(--text-sm); }}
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
    .market-time {{ color: var(--ds-muted); font-size: var(--text-xs); font-variant-numeric: tabular-nums; }}
    .main-content-padding {{ padding-top: 52px; }}
    </style>
    <div class="market-header">
        <div class="market-header-left">
            <div class="market-title">Nandamuri Alpha Terminal</div>
            <div class="market-tiles">
                {format_tile('SPY', 'spy')}
                {format_tile('VIX', 'vix')}
                {format_tile('DXY', 'dxy')}
                {format_tile('TNX', 'tnx', lambda x: f"{x:.2f}%")}
            </div>
        </div>
        <div class="market-header-right">
            <div class="market-session">{session}</div>
            <div class="market-time">{time_str}</div>
        </div>
    </div>
    <div class="main-content-padding"></div>
    """
    st.markdown(html, unsafe_allow_html=True)

# ============================================================
# AUTO-REFRESH CONTROLS — toggle + interval selector
# ============================================================
def render_auto_refresh_controls():
    """Render auto-refresh toggle and interval selector in the header area."""
    if "auto_refresh_enabled" not in st.session_state:
        st.session_state.auto_refresh_enabled = False
    if "refresh_interval" not in st.session_state:
        st.session_state.refresh_interval = "30s"

    c1, c2 = st.columns([1, 2])
    with c1:
        st.session_state.auto_refresh_enabled = st.checkbox(
            "🔄 Auto-Refresh",
            value=st.session_state.auto_refresh_enabled,
            key="auto_refresh_toggle",
            help="Auto-refresh market data at the selected interval",
        )
    with c2:
        st.session_state.refresh_interval = st.selectbox(
            "Interval",
            options=["30s", "1min", "5min", "15min", "30min"],
            index=["30s", "1min", "5min", "15min", "30min"].index(
                st.session_state.refresh_interval
            ),
            key="refresh_interval_select",
            label_visibility="collapsed",
        )

    if st.session_state.auto_refresh_enabled:
        interval_map = {"30s": 30, "1min": 60, "5min": 300, "15min": 900, "30min": 1800}
        interval_ms = interval_map.get(st.session_state.refresh_interval, 30) * 1000
        st.components.v1.html(
            f"""
            <script>
            (function() {{
                const ms = {interval_ms};
                const key = "autorun_" + Date.now();
                if (!window.__ar_key) {{
                    window.__ar_key = key;
                    setInterval(function() {{
                        try {{ window.parent.st.rerun(); }} catch (e) {{}}
                    }}, ms);
                }}
            }})();
            </script>
            """,
            height=0,
        )
