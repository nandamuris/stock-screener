"""
Design System — Master Single Source of Truth for the Trading Terminal.
========================================================================

Consolidates all visual tokens, CSS, and UI components from across the
dashboard into one importable module.  Adopted pages stop inlining their
own ``<style>`` blocks and instead call ``inject_theme()`` once.

Design goals
------------
1. Single source of truth for colors, radii, spacing, typography.
2. Dark / Light theme pair with one-line switching.
3. Density toggle (Compact vs Comfortable) for day-trading vs analysis.
4. Backward compatible — every function is additive; existing pages keep
   working unchanged while incrementally adopting shared components.
5. Theme-agnostic — accepts a ``T`` dict or falls back to DEFAULT_THEME.
6. All helpers return strings or render directly; none mutate
   ``st.session_state`` unless explicitly documented.

Usage
-----
    from design_system import (
        Theme, inject_theme, css_vars, panel, verdict_badge,
        metric_row, data_table, sparkline, empty_state, banner,
        density_toggle, theme_toggle, active_ticker,
    )

    inject_theme()                                  # inject CSS once per run
    T = Theme.from_session()                        # resolved theme
    active_ticker("AAPL")                           # set global ticker context
    st.markdown(verdict_badge("READY"), unsafe_allow_html=True)
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Tuple

import streamlit as st

# ---------------------------------------------------------------------------
# Global UI state keys (single source of truth for cross-tab context)
# ---------------------------------------------------------------------------
_KEY_THEME = "ds_theme"                 # "dark" | "light"
_KEY_DENSITY = "ds_density"             # "compact" | "comfortable"
_KEY_ACTIVE_TICKER = "ds_active_ticker"  # str | None
_KEY_THEME_INITIALIZED = "ds_theme_initialized"


# ---------------------------------------------------------------------------
# Theme definitions — dark / light pairs
# ---------------------------------------------------------------------------
DARK_THEME: Dict[str, str] = {
    "name": "Terminal Dark",
    "icon": "🌙",
    "bg": "#0B0E14",
    "card": "#151B26",
    "header": "#1C2330",
    "border": "#2A3340",
    "text": "#E5E7EB",
    "bright": "#F9FAFB",
    "muted": "#8B949E",
    "green": "#3FB950",
    "red": "#F85149",
    "blue": "#539BF5",
    "yellow": "#DBAB09",
    "purple": "#A371F7",
    "cyan": "#39C5CF",
    "plotly": "plotly_dark",
    "grid": "#2A3340",
    "font_sans": "Inter, -apple-system, BlinkMacSystemFont, 'SF Pro Display', "
                 "'SF Pro Text', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
    "font_mono": "ui-monospace, SFMono-Regular, Menlo, Consolas, "
                 "'Liberation Mono', monospace",
}

LIGHT_THEME: Dict[str, str] = {
    "name": "Terminal Light",
    "icon": "☀️",
    "bg": "#FAFBFC",
    "card": "#F7F9FC",
    "header": "#EEF2F6",
    "border": "#D0D7DE",
    "text": "#24292F",
    "bright": "#14171C",
    "muted": "#6E7681",
    "green": "#1A7F37",
    "red": "#CF222E",
    "blue": "#0969DA",
    "yellow": "#9A6700",
    "purple": "#8250DF",
    "cyan": "#0694A2",
    "plotly": "plotly_white",
    "grid": "#E1E4E8",
    "font_sans": "Inter, -apple-system, BlinkMacSystemFont, 'SF Pro Display', "
                 "'SF Pro Text', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
    "font_mono": "ui-monospace, SFMono-Regular, Menlo, Consolas, "
                 "'Liberation Mono', monospace",
}

THEMES: Dict[str, Dict[str, str]] = {"dark": DARK_THEME, "light": LIGHT_THEME}

DEFAULT_THEME = DARK_THEME  # terminal default


# ---------------------------------------------------------------------------
# Density presets — controls padding, font size, table row height
# ---------------------------------------------------------------------------
DENSITY_PRESETS: Dict[str, Dict[str, Any]] = {
    "comfortable": {
        "label": "Comfortable",
        "icon": "🟢",
        "font_size": "13px",
        "panel_padding": "12px 14px",
        "metric_padding": "10px 12px",
        "table_cell_padding": "7px 10px",
        "header_height": "56px",
        "gap": "12px",
        "border_width": "1px",
    },
    "compact": {
        "label": "Compact",
        "icon": "⚡",
        "font_size": "11px",
        "panel_padding": "6px 8px",
        "metric_padding": "6px 8px",
        "table_cell_padding": "4px 6px",
        "header_height": "40px",
        "gap": "6px",
        "border_width": "0.5px",
    },
}


# ---------------------------------------------------------------------------
# Theme resolution
# ---------------------------------------------------------------------------
class Theme:
    """A resolved theme dictionary with safe accessors."""

    __slots__ = ("_t", "_density")

    def __init__(self, t: Optional[Dict[str, Any]] = None, density: str = "comfortable"):
        merged = dict(DEFAULT_THEME)
        if isinstance(t, dict):
            for k in DARK_THEME:
                if k in t and t[k] is not None:
                    merged[k] = str(t[k])
        self._t = merged
        self._density = density if density in DENSITY_PRESETS else "comfortable"

    # -- constructors -------------------------------------------------------
    @classmethod
    def from_session(cls, key: str = _KEY_THEME) -> "Theme":
        tname = st.session_state.get(key, "dark")
        density = st.session_state.get(_KEY_DENSITY, "comfortable")
        return cls(THEMES.get(tname, DARK_THEME), density)

    @classmethod
    def from_dict(cls, t: Dict[str, Any], density: str = "comfortable") -> "Theme":
        return cls(t, density)

    @classmethod
    def dark(cls, density: str = "comfortable") -> "Theme":
        return cls(DARK_THEME, density)

    @classmethod
    def light(cls, density: str = "comfortable") -> "Theme":
        return cls(LIGHT_THEME, density)

    # -- accessors ----------------------------------------------------------
    def get(self, key: str, default: Optional[str] = None) -> str:
        if default is None:
            default = DEFAULT_THEME.get(key, "#000000")
        return str(self._t.get(key, default))

    def __getitem__(self, key: str) -> str:
        return self.get(key)

    def __contains__(self, key: str) -> bool:
        return key in self._t

    def as_dict(self) -> Dict[str, str]:
        return dict(self._t)

    # -- density ------------------------------------------------------------
    @property
    def density(self) -> str:
        return self._density

    @property
    def density_preset(self) -> Dict[str, Any]:
        return DENSITY_PRESETS[self._density]

    def density_value(self, key: str, default: Any = None) -> Any:
        return self.density_preset.get(key, default)

    # -- derived helpers ----------------------------------------------------
    def alpha(self, key: str, hex_alpha: str) -> str:
        return f"{self.get(key)}{hex_alpha}"

    def plotly_template(self) -> str:
        return self.get("plotly", "plotly_dark")

    def css_variables(self) -> str:
        """Return a CSS :root block with all theme tokens as variables."""
        d = self.as_dict()
        dp = self.density_preset
        return (
            f"--ds-bg: {d['bg']};"
            f"--ds-card: {d['card']};"
            f"--ds-header: {d['header']};"
            f"--ds-border: {d['border']};"
            f"--ds-text: {d['text']};"
            f"--ds-bright: {d['bright']};"
            f"--ds-muted: {d['muted']};"
            f"--ds-green: {d['green']};"
            f"--ds-red: {d['red']};"
            f"--ds-blue: {d['blue']};"
            f"--ds-yellow: {d['yellow']};"
            f"--ds-purple: {d['purple']};"
            f"--ds-cyan: {d['cyan']};"
            f"--ds-grid: {d['grid']};"
            f"--ds-font-sans: {d['font_sans']};"
            f"--ds-font-mono: {d['font_mono']};"
            f"--ds-density-font-size: {dp['font_size']};"
            f"--ds-density-panel-padding: {dp['panel_padding']};"
            f"--ds-density-metric-padding: {dp['metric_padding']};"
            f"--ds-density-table-cell-padding: {dp['table_cell_padding']};"
            f"--ds-density-header-height: {dp['header_height']};"
            f"--ds-density-gap: {dp['gap']};"
            f"--ds-density-border-width: {dp['border_width']};"
        )


def resolve_theme(t: Optional[Dict[str, Any]] = None) -> Theme:
    """Resolve a theme from explicit dict, session state, or defaults."""
    if isinstance(t, dict):
        return Theme(t)
    return Theme.from_session()


# ---------------------------------------------------------------------------
# Theme initialization — call once at app startup
# ---------------------------------------------------------------------------
def init_theme() -> None:
    """Initialize theme and density in session state if not already set."""
    if _KEY_THEME_INITIALIZED not in st.session_state:
        st.session_state[_KEY_THEME_INITIALIZED] = True
        st.session_state[_KEY_THEME] = st.session_state.get(_KEY_THEME, "dark")
        st.session_state[_KEY_DENSITY] = st.session_state.get(_KEY_DENSITY, "comfortable")


# ---------------------------------------------------------------------------
# CSS injection
# ---------------------------------------------------------------------------
_CSS_TEMPLATE = """
/* ============================================================
   Design System — Unified Trading Terminal
   Generated by design_system.inject_theme. Do not edit by hand.
   ============================================================ */
:root {{
    {css_vars}
}}

.stApp {{
    background-color: var(--ds-bg);
    color: var(--ds-text);
    font-family: var(--ds-font-sans);
    font-size: var(--ds-density-font-size);
    line-height: 1.5;
}}

p, div, span, li {{ font-size: var(--ds-density-font-size); }}

/* Hide Streamlit branding */
#MainMenu {{ visibility: hidden; }}
footer {{ visibility: hidden; }}
[data-testid="stHeader"] {{ background: rgba(0,0,0,0); }}

/* Scrollbar */
::-webkit-scrollbar {{ width: 5px; height: 5px; }}
::-webkit-scrollbar-track {{ background: var(--ds-bg); }}
::-webkit-scrollbar-thumb {{ background: var(--ds-header); border-radius: 3px; }}

/* ---------- Radius ---------- */
:root {{
    --ds-radius-sm: 6px;
    --ds-radius-md: 10px;
    --ds-radius-lg: 14px;
    --ds-radius-pill: 9999px;
}}

/* ---------- Panels ---------- */
.ds-panel {{
    background: var(--ds-card);
    border: var(--ds-density-border-width) solid var(--ds-border);
    border-radius: var(--ds-radius-md);
    margin-bottom: var(--ds-density-gap);
    overflow: hidden;
}}
.ds-panel-header {{
    background: var(--ds-header);
    padding: var(--ds-density-panel-padding);
    border-bottom: var(--ds-density-border-width) solid var(--ds-border);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}}
.ds-panel-title {{
    font-size: 0.74rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    color: var(--ds-bright);
    margin: 0;
}}
.ds-panel-sub {{
    font-size: 0.7rem;
    color: var(--ds-text);
    opacity: 0.65;
}}
.ds-panel-body {{ padding: var(--ds-density-panel-padding); }}

/* ---------- Metrics ---------- */
.ds-metrics {{
    display: grid;
    grid-template-columns: repeat(var(--ds-cols, 4), minmax(0, 1fr));
    gap: var(--ds-density-gap);
    margin-bottom: var(--ds-density-gap);
}}
.ds-metric {{
    background: var(--ds-card);
    border: var(--ds-density-border-width) solid var(--ds-border);
    border-radius: var(--ds-radius-sm);
    padding: var(--ds-density-metric-padding);
}}
.ds-metric-label {{
    font-size: 0.68rem;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    color: var(--ds-text);
    opacity: 0.7;
    margin-bottom: 4px;
}}
.ds-metric-value {{
    font-family: var(--ds-font-mono);
    font-size: 1.15rem;
    font-weight: 700;
    color: var(--ds-bright);
    line-height: 1.2;
}}
.ds-metric-note {{
    font-size: 0.7rem;
    color: var(--ds-text);
    opacity: 0.6;
    margin-top: 2px;
}}

/* ---------- Badges / pills ---------- */
.ds-pill {{
    display: inline-block;
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.4px;
    text-transform: uppercase;
    padding: 2px 8px;
    border-radius: var(--ds-radius-pill);
    border: 1px solid;
    white-space: nowrap;
}}
.ds-pill-buy  {{ color: var(--ds-green);  background: var(--ds-green)1a;  border-color: var(--ds-green)55; }}
.ds-pill-sell {{ color: var(--ds-red);    background: var(--ds-red)1a;    border-color: var(--ds-red)55; }}
.ds-pill-hold {{ color: var(--ds-yellow); background: var(--ds-yellow)1a; border-color: var(--ds-yellow)55; }}
.ds-pill-neutral {{ color: var(--ds-text); background: var(--ds-border)33; border-color: var(--ds-border); }}
.ds-pill-info {{ color: var(--ds-blue);   background: var(--ds-blue)1a;   border-color: var(--ds-blue)55; }}

/* ---------- Tables ---------- */
.ds-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: var(--ds-density-font-size);
    font-family: var(--ds-font-mono);
}}
.ds-table thead th {{
    text-align: left;
    font-size: 0.68rem;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    color: var(--ds-bright);
    background: var(--ds-header);
    padding: var(--ds-density-table-cell-padding);
    border-bottom: var(--ds-density-border-width) solid var(--ds-border);
    position: sticky;
    top: 0;
    z-index: 1;
}}
.ds-table tbody td {{
    padding: var(--ds-density-table-cell-padding);
    border-bottom: var(--ds-density-border-width) solid var(--ds-border);
    color: var(--ds-text);
    vertical-align: middle;
}}
.ds-table tbody tr:hover td {{ background: var(--ds-blue)0d; }}
.ds-table .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
.ds-table .tk  {{ color: var(--ds-bright); font-weight: 700; }}
.ds-up {{ color: var(--ds-green); }}
.ds-down {{ color: var(--ds-red); }}
.ds-flat {{ color: var(--ds-text); }}

/* ---------- Density-specific table rows ---------- */
body.ds-compact .ds-table tbody td {{
    padding: 4px 6px !important;
}}
body.ds-compact .ds-table thead th {{
    padding: 4px 6px !important;
}}

/* ---------- Sparkline ---------- */
.ds-spark {{ display: inline-block; vertical-align: middle; }}

/* ---------- Misc ---------- */
.ds-divider {{
    height: 1px;
    background: var(--ds-border);
    margin: var(--ds-density-gap) 0;
    border: 0;
}}
.ds-muted {{ color: var(--ds-text); opacity: 0.65; }}
.ds-mono {{ font-family: var(--ds-font-mono); }}
.ds-empty {{ text-align: center; padding: 24px 12px; }}
.ds-empty-icon {{ font-size: 1.6rem; }}
.ds-empty-title {{ font-weight: 700; color: var(--ds-bright); margin: 6px 0 2px; }}
.ds-empty-sub {{ font-size: 0.8rem; color: var(--ds-text); opacity: 0.75; }}
.ds-banner {{
    border: 1px solid;
    border-left: 4px solid;
    border-radius: 10px;
    padding: 10px 14px;
    margin-bottom: 10px;
}}
.ds-banner-title {{ font-weight: 800; font-size: 0.88rem; color: var(--ds-bright); }}
.ds-banner-body {{ font-size: 0.8rem; color: var(--ds-text); opacity: 0.9; }}
.ds-keyboard {{ font-family: var(--ds-font-mono); font-size: 0.75rem; }}
"""


def css_vars(t: Optional[Dict[str, Any]] = None, extra: str = "") -> str:
    """Return a ``<style>`` block with the design-system CSS and theme vars."""
    th = resolve_theme(t)
    d = th.as_dict()
    return (
        "<style>"
        + _CSS_TEMPLATE.format(css_vars=th.css_variables())
        + extra
        + "</style>"
    )


def inject_theme(extra_css: str = "") -> Theme:
    """Inject the full design-system CSS into the page once per run.

    Call this at the top of every page that should use the unified design
    system.  Returns the resolved :class:`Theme` for convenience.
    """
    init_theme()
    th = Theme.from_session()
    st.markdown(css_vars(th.as_dict(), extra_css), unsafe_allow_html=True)
    # Apply density class to body for compact/comfortable overrides
    density_class = "ds-compact" if th.density == "compact" else "ds-comfortable"
    st.markdown(
        f'<script>document.body.className = "{density_class}";</script>',
        unsafe_allow_html=True,
    )
    return th


# ---------------------------------------------------------------------------
# Global UI state helpers
# ---------------------------------------------------------------------------
def active_ticker(ticker: Optional[str] = None) -> Optional[str]:
    """Get or set the globally active ticker shared across tabs.

    Call with a ticker symbol to set it; call with no args to read it.
    """
    if ticker is not None:
        st.session_state[_KEY_ACTIVE_TICKER] = str(ticker).strip().upper()
        return st.session_state[_KEY_ACTIVE_TICKER]
    return st.session_state.get(_KEY_ACTIVE_TICKER)


def clear_active_ticker() -> None:
    st.session_state.pop(_KEY_ACTIVE_TICKER, None)


def theme_toggle(label: str = "Theme", key: str = "ds_theme_toggle") -> str:
    """Render a dark/light theme toggle. Returns the new theme name."""
    current = st.session_state.get(_KEY_THEME, "dark")
    new_theme = "light" if current == "dark" else "dark"
    icon = LIGHT_THEME["icon"] if current == "dark" else DARK_THEME["icon"]
    if st.button(f"{icon} {label}", key=key, help="Switch dark/light theme"):
        st.session_state[_KEY_THEME] = new_theme
        st.rerun()
    return current


def density_toggle(label: str = "Density", key: str = "ds_density_toggle") -> str:
    """Render a compact/comfortable density toggle. Returns the new density."""
    current = st.session_state.get(_KEY_DENSITY, "comfortable")
    new_density = "compact" if current == "comfortable" else "comfortable"
    preset = DENSITY_PRESETS[new_density]
    if st.button(f'{preset["icon"]} {label}', key=key,
                 help=f"Switch to {preset['label']} view"):
        st.session_state[_KEY_DENSITY] = new_density
        st.rerun()
    return current


# ---------------------------------------------------------------------------
# Components
# ---------------------------------------------------------------------------
def panel(
    title: str,
    body: Any = None,
    subtitle: str = "",
    show_border: bool = True,
) -> None:
    """Render a titled panel with a consistent header/body chrome."""
    style = "" if show_border else "border:none;"
    st.markdown(
        f'<div class="ds-panel" style="{style}">'
        f'<div class="ds-panel-header">'
        f'<span class="ds-panel-title">{title}</span>'
        + (f'<span class="ds-panel-sub">{subtitle}</span>' if subtitle else "")
        + "</div>",
        unsafe_allow_html=True,
    )
    if body is not None:
        if callable(body):
            body()
        else:
            st.markdown(str(body), unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)


def verdict_badge(verdict: str, size: str = "md") -> str:
    """Return an HTML pill for a trade verdict.

    Accepts READY / WAIT / NO TRADE (and aliases) and falls back to neutral.
    """
    v = (verdict or "").strip().upper()
    cls = {
        "READY": "ds-pill-buy",
        "GO": "ds-pill-buy",
        "WAIT": "ds-pill-hold",
        "HOLD": "ds-pill-hold",
        "NO TRADE": "ds-pill-sell",
        "NO-TRADE": "ds-pill-sell",
        "SKIP": "ds-pill-sell",
    }.get(v, "ds-pill-neutral")
    return f'<span class="ds-pill {cls}">{verdict or "—"}</span>'


def metric_row(
    metrics: Iterable[Dict[str, str]],
    cols: int = 4,
    key: Optional[str] = None,
) -> None:
    """Render a responsive grid of metrics.

    Each metric dict accepts: label (required), value, note (optional),
    value_color (optional CSS color).
    """
    items = list(metrics)
    if not items:
        return
    cols = max(1, min(int(cols), len(items)))
    style = f"--ds-cols:{cols};"
    cards = []
    for m in items:
        label = m.get("label", "")
        value = m.get("value", "—")
        note = m.get("note", "")
        vcolor = m.get("value_color")
        vstyle = f' color:{vcolor};' if vcolor else ""
        cards.append(
            '<div class="ds-metric">'
            f'<div class="ds-metric-label">{label}</div>'
            f'<div class="ds-metric-value"{vstyle}>{value}</div>'
            + (f'<div class="ds-metric-note">{note}</div>' if note else "")
            + "</div>"
        )
    st.markdown(
        f'<div class="ds-metrics" style="{style}">' + "".join(cards) + "</div>",
        unsafe_allow_html=True,
    )


def data_table(
    headers: List[str],
    rows: Iterable[Iterable[Any]],
    *,
    num_cols: Optional[int] = None,
    key: Optional[str] = None,
) -> None:
    """Render a styled table from headers + rows.

    Column alignment: by default all left; numeric columns are right-aligned
    when ``num_cols`` is given as the count of trailing numeric columns, or
    per-cell you can pass tuples ``(value, "num")``.
    """
    headers = list(headers)
    num_cols = num_cols or 0
    th = "".join(
        f'<th class="{"num" if i >= len(headers) - num_cols else ""}">{h}</th>'
        for i, h in enumerate(headers)
    )
    trs = []
    for row in rows:
        tds = []
        for i, cell in enumerate(row):
            cls = "num" if i >= len(headers) - num_cols else ""
            if isinstance(cell, tuple):
                val, extra = cell[0], (cell[1] or "")
                cls = f"{cls} {extra}".strip()
                cell = val
            tds.append(f'<td class="{cls}">{cell}</td>')
        trs.append("<tr>" + "".join(tds) + "</tr>")
    st.markdown(
        '<div style="overflow-x:auto;">'
        f'<table class="ds-table"><thead><tr>{th}</tr></thead>'
        f"<tbody>{''.join(trs)}</tbody></table></div>",
        unsafe_allow_html=True,
    )


def sparkline(
    values: Iterable[float],
    color: Optional[str] = None,
    width: int = 90,
    height: int = 24,
) -> str:
    """Return an inline SVG sparkline. Returns '' if not enough data."""
    vals = [float(v) for v in values if v is not None and _finite(v)]
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1.0
    n = len(vals)
    pts = [
        f"{(i / (n - 1)) * width:.1f},{height - ((v - lo) / rng) * (height - 2) - 1:.1f}"
        for i, v in enumerate(vals)
    ]
    if color is None:
        color = "#3FB950" if vals[-1] >= vals[0] else "#F85149"
    return (
        f'<svg class="ds-spark" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
        f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" '
        f'stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>'
        f"</svg>"
    )


def _finite(x: float) -> bool:
    try:
        return math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def empty_state(
    title: str,
    subtext: str = "",
    action_html: str = "",
    icon: str = "📭",
) -> None:
    """Render a centered empty state with an optional CTA."""
    st.markdown(
        f'<div class="ds-empty">'
        f'<div class="ds-empty-icon">{icon}</div>'
        f'<div class="ds-empty-title">{title}</div>'
        + (f'<div class="ds-empty-sub">{subtext}</div>' if subtext else "")
        + (f'<div style="margin-top:10px;">{action_html}</div>' if action_html else "")
        + "</div>",
        unsafe_allow_html=True,
    )


def banner(
    title: str,
    body: str,
    kind: str = "info",
    dismissible: bool = True,
) -> None:
    """Render a banner. kind: info | warn | success | danger."""
    palette = {
        "info": ("var(--ds-blue)", "var(--ds-blue)1a"),
        "warn": ("var(--ds-yellow)", "var(--ds-yellow)1a"),
        "success": ("var(--ds-green)", "var(--ds-green)1a"),
        "danger": ("var(--ds-red)", "var(--ds-red)1a"),
    }
    left, bg = palette.get(kind, palette["info"])
    st.markdown(
        f'<div class="ds-banner" style="border-color:{left};">'
        f'<div class="ds-banner-title">{title}</div>'
        f'<div class="ds-banner-body">{body}</div>'
        f"</div>",
        unsafe_allow_html=True,
    )