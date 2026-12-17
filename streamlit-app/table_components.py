"""
<<<<<<< HEAD
Shared UI components for the stock screener dashboard.
Provides consistent tables, empty states, and loading skeletons.
"""

import pandas as pd
import streamlit as st
from typing import Optional, Dict, Callable, List, Any


def style_signal(v) -> str:
    """Style for signal column (BUY/SELL/HOLD)."""
    s = str(v)
    if 'BUY' in s:
        return 'background:#3FB9502e;color:#3FB950;font-weight:700'
    if 'SELL' in s:
        return 'background:#F851492e;color:#F85149;font-weight:700'
    return 'color:#DBAB09'


def style_change(v) -> str:
    """Style for percentage change columns (green/red/flat)."""
    try:
        val = float(v)
    except (TypeError, ValueError):
        return 'color:#adbac7'
    if val > 0:
        return 'color:#3FB950;font-weight:700'
    if val < 0:
        return 'color:#F85149;font-weight:700'
    return 'color:#adbac7'


def style_grade(v) -> str:
    """Style for grade column (A/B/C/D)."""
    s = str(v).upper()
    if s.startswith('A'):
        return 'color:#3FB950;font-weight:700'
    if s.startswith('B'):
        return 'color:#adbac7'
    if s.startswith('C'):
        return 'color:#DBAB09'
    return 'color:#F85149'


def fmt_price(x) -> str:
    """Format a price value."""
    if pd.notna(x):
        return f"${x:,.2f}"
    return "—"


def fmt_pct(x) -> str:
    """Format a percentage value."""
    if pd.notna(x):
        return f"{x:+.2f}%"
    return "—"


def fmt_ratio(x) -> str:
    """Format a ratio value (2 decimals)."""
    if pd.notna(x):
        return f"{x:.2f}"
    return "—"


def fmt_int(x) -> str:
    """Format an integer value."""
    if pd.notna(x):
        return f"{int(x):,}"
    return "—"


def render_table(
    df: pd.DataFrame,
    *,
    key: str,
    height: Optional[int] = 400,
    use_container_width: bool = True,
    hide_index: bool = True,
    column_formats: Optional[Dict[str, Callable]] = None,
    column_styles: Optional[Dict[str, Callable]] = None,
    column_widths: Optional[Dict[str, int]] = None,
    selection_mode: Optional[str] = None,
    on_select: Optional[Callable] = None,
    empty_message: str = "No data available",
    sort_by: Optional[List[str]] = None,
) -> Any:
    """
    Render a consistently styled dataframe table.

    Args:
        df: DataFrame to render
        key: Unique key for the st.dataframe widget
        height: Height in pixels (None = auto)
        use_container_width: Whether to use full container width
        hide_index: Whether to hide the index column
        column_formats: Dict of column name -> format function
        column_styles: Dict of column name -> style function (return CSS string)
        column_widths: Dict of column name -> width in pixels
        selection_mode: 'single-row' or 'multi-row' for clickable rows
        on_select: Callback when a row is selected
        empty_message: Message to show when df is empty
        sort_by: List of column names to sort by (ascending=False)

    Returns:
        The st.dataframe return value (contains selection info if selection_mode set)
    """
    if df is None or df.empty:
        st.markdown(
            f'<div style="padding:2rem;text-align:center;color:var(--t-text);opacity:0.6;">'
            f'{empty_message}</div>',
            unsafe_allow_html=True,
        )
        return None

    work = df.copy()

    # Apply sorting if requested
    if sort_by:
        valid_cols = [c for c in sort_by if c in work.columns]
        if valid_cols:
            work = work.sort_values(valid_cols[0], ascending=False)

    # Build style functions
    style_map = {}
    for col, fn in (column_styles or {}).items():
        if col in work.columns:
            style_map[col] = fn

    # Build format map
    fmt_map = {}
    for col, fn in (column_formats or {}).items():
        if col in work.columns:
            fmt_map[col] = fn

    styler = work.style
    if style_map:
        styler = styler.map(style_map)
    if fmt_map:
        styler = styler.format(fmt_map, na_rep="—")

    return st.dataframe(
        styler,
        key=key,
        height=height,
        use_container_width=use_container_width,
        hide_index=hide_index,
        selection_mode=selection_mode,
        on_select=on_select,
        column_config=column_widths,
    )


def empty_state(message: str, subtext: Optional[str] = None, icon: str = "ℹ️") -> None:
    """Render a centered empty state."""
    st.markdown(
        f"""
        <div style="display:flex;flex-direction:column;align-items:center;
                    justify-content:center;padding:3rem 1rem;text-align:center;">
            <div style="font-size:2rem;margin-bottom:0.5rem;" aria-hidden="true">{icon}</div>
            <div style="font-size:14px;font-weight:600;color:var(--t-text);margin-bottom:0.25rem;">
                {message}
            </div>
            {f'<div style="font-size:12px;color:var(--t-text);opacity:0.6;">{subtext}</div>' if subtext else ''}
        </div>
        """,
        unsafe_allow_html=True,
    )


def skeleton_loader(lines: int = 3, label: str = "Loading...") -> None:
    """Render skeleton loading placeholders."""
    st.markdown(
        f"""
        <div style="display:flex;flex-direction:column;gap:8px;padding:1rem 0;">
            <div style="font-size:12px;color:var(--t-text);opacity:0.5;">{label}</div>
            {''.join(
                f'<div style="height:16px;background:var(--t-border);border-radius:4px;"></div>'
                for _ in range(lines)
            )}
        </div>
        """,
        unsafe_allow_html=True,
    )


def metric_card(label: str, value: str, *, delta: Optional[str] = None,
                delta_color: Optional[str] = None, small: bool = False) -> None:
    """Render a metric card consistent with cockpit styling."""
    fs = "13px" if small else "15px"
    ls = "0.8px" if small else "1px"
    delta_html = ""
    if delta:
        dc = delta_color or "var(--t-text)"
        delta_html = f'<div style="font-size:10px;color:{dc};margin-top:2px;">{delta}</div>'
    st.markdown(
        f"""
        <div class="terminal-card" style="padding:8px 12px;">
            <div class="terminal-card-header" style="padding:4px 8px;">
                <span class="terminal-card-title">{label}</span>
            </div>
            <div class="terminal-card-body" style="padding:4px 8px;">
                <div style="font-family:var(--font-mono);font-weight:600;font-size:{fs};">{value}</div>
                {delta_html}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ============================================================
# TOAST NOTIFICATIONS
# ============================================================

def toast(message: str, *, type: str = "info", duration: int = 3000) -> None:
    """
    Show a toast notification.

    Args:
        message: Text to display
        type: 'info', 'success', 'warning', 'error'
        duration: Milliseconds before auto-dismiss
    """
    colors = {
        "info": {"bg": "#539BF5", "icon": "ℹ️"},
        "success": {"bg": "#3FB950", "icon": "✅"},
        "warning": {"bg": "#DBAB09", "icon": "⚠️"},
        "error": {"bg": "#F85149", "icon": "❌"},
    }
    c = colors.get(type, colors["info"])
    st.markdown(
        f"""
        <div class="toast" style="
            position:fixed;bottom:1.5rem;right:1.5rem;z-index:9999;
            background:{c['bg']};color:white;padding:0.75rem 1.25rem;
            border-radius:8px;box-shadow:0 4px 12px rgba(0,0,0,0.3);
            font-size:13px;font-weight:500;display:flex;align-items:center;gap:0.5rem;
            animation:slide-in 0.3s ease-out;
            ">
            <span aria-hidden="true">{c['icon']}</span>
            <span>{message}</span>
        </div>
        <style>
            @keyframes slide-in {{
                from {{ opacity:0; transform:translateX(100%); }}
                to {{ opacity:1; transform:translateX(0); }}
            }}
            @keyframes fade-out {{
                from {{ opacity:1; transform:translateX(0); }}
                to {{ opacity:0; transform:translateX(100%); }}
            }}
        </style>
        <script>
            setTimeout(() => {{
                const toast = document.querySelector('.toast:last-of-type');
                if (toast) {{
                    toast.style.animation = 'fade-out 0.3s ease-in forwards';
                    setTimeout(() => toast.remove(), 300);
                }}
            }}, {duration});
        </script>
        """,
        unsafe_allow_html=True,
    )


def show_toast(message: str, type: str = "info", duration: int = 3000) -> None:
    """Alias for toast() — more intuitive name for Streamlit users."""
    toast(message, type=type, duration=duration)
=======
Shared Table Components — common formatting and UI utilities for tables.
Used by Order Panel, Position Panel, and other trading panels.
"""

import streamlit as st
from typing import Optional, Union


def fmt_price(x: Optional[Union[float, int]]) -> str:
    """Format a price value."""
    if x is None:
        return "—"
    try:
        return f"${float(x):,.2f}"
    except (TypeError, ValueError):
        return "—"


def fmt_pct(x: Optional[Union[float, int]]) -> str:
    """Format a percentage value."""
    if x is None:
        return "—"
    try:
        return f"{float(x):+.2f}%"
    except (TypeError, ValueError):
        return "—"


def fmt_int(x: Optional[Union[float, int]]) -> str:
    """Format an integer value."""
    if x is None:
        return "—"
    try:
        return f"{int(x):,}"
    except (TypeError, ValueError):
        return "—"


def show_toast(message: str, icon: str = "✅") -> None:
    """Show a toast notification."""
    st.toast(message, icon=icon)
>>>>>>> aa01bf70d2412d4405fd783803a765d21c2369e3
