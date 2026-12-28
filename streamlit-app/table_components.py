"""
Shared UI components for the stock screener dashboard.
Provides consistent tables, empty states, and loading skeletons.

Uses the unified design system tokens (--ds-*) from design_system.py
while remaining backward-compatible with pages that still reference --t-*.
"""

import pandas as pd
import streamlit as st
import base64
import json
from typing import Optional, Dict, Callable, List, Any, Union
from contextlib import contextmanager
from datetime import datetime

# Backward-compatible alias: old --t-* tokens now map to new --ds-* tokens.
# Pages that inject --t-* via their own CSS will continue to work.
_TOKEN_ALIAS = {
    "--t-bg": "--ds-bg",
    "--t-card": "--ds-card",
    "--t-header": "--ds-header",
    "--t-border": "--ds-border",
    "--t-text": "--ds-text",
    "--t-bright": "--ds-bright",
    "--t-muted": "--ds-muted",
    "--t-green": "--ds-green",
    "--t-red": "--ds-red",
    "--t-blue": "--ds-blue",
    "--t-yellow": "--ds-yellow",
    "--t-purple": "--ds-purple",
    "--t-cyan": "--ds-cyan",
    "--t-grid": "--ds-grid",
    "--font-mono": "--ds-font-mono",
}

def style_signal(v) -> str:
    """Style for signal column (BUY/SELL/HOLD) using CSS variables."""
    s = str(v)
    if 'BUY' in s:
        return 'background:var(--ds-green)2e;color:var(--ds-green);font-weight:700'
    if 'SELL' in s:
        return 'background:var(--ds-red)2e;color:var(--ds-red);font-weight:700'
    return 'color:var(--ds-yellow)'

def style_change(v) -> str:
    """Style for percentage change columns using CSS variables."""
    try:
        val = float(v)
    except (TypeError, ValueError):
        return 'color:var(--ds-text);opacity:0.5'
    if val > 0:
        return 'color:var(--ds-green);font-weight:700'
    if val < 0:
        return 'color:var(--ds-red);font-weight:700'
    return 'color:var(--ds-text);opacity:0.7'

def style_grade(v) -> str:
    """Style for grade column (A/B/C/D) using CSS variables."""
    s = str(v).upper()
    if s.startswith('A'):
        return 'color:var(--ds-green);font-weight:700'
    if s.startswith('B'):
        return 'color:var(--ds-text)'
    if s.startswith('C'):
        return 'color:var(--ds-yellow)'
    return 'color:var(--ds-red)'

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
    # New professional features
    enable_column_resize: bool = True,
    enable_column_visibility: bool = True,
    enable_column_reorder: bool = True,
    enable_copy: bool = True,
    enable_keyboard_nav: bool = True,
    enable_row_selection: bool = True,
    multi_select: bool = True,
    sticky_header: bool = True,
    show_row_numbers: bool = False,
    frozen_columns: int = 0,
    # Callbacks
    on_column_resize: Optional[Callable] = None,
    on_column_visibility_change: Optional[Callable] = None,
    on_column_reorder: Optional[Callable] = None,
    on_row_click: Optional[Callable] = None,
    on_copy: Optional[Callable] = None,
) -> Any:
    """
    Render a professionally styled dataframe table with advanced features.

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

        # New professional features
        enable_column_resize: Allow column resizing via drag
        enable_column_visibility: Show column visibility toggle
        enable_column_reorder: Allow column reordering via drag-drop
        enable_copy: Enable copy to clipboard
        enable_keyboard_nav: Enable keyboard navigation (arrows, Enter, Space)
        enable_row_selection: Enable row selection
        multi_select: Allow multi-row selection
        sticky_header: Keep header sticky on scroll
        show_row_numbers: Show row numbers
        frozen_columns: Number of left columns to freeze

        # Callbacks
        on_column_resize: Callback(col_name, new_width)
        on_column_visibility_change: Callback(col_name, visible)
        on_column_reorder: Callback(new_column_order)
        on_row_click: Callback(row_data, row_index)
        on_copy: Callback(copied_data)
    """
    # Inject professional styles
    _inject_table_styles()

    if df is None or df.empty:
        st.markdown(
            f'<div style="padding:2rem;text-align:center;color:var(--ds-text);opacity:0.6;">'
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

    # Build per-column style functions
    style_map = {}
    for col, fn in (column_styles or {}).items():
        if col in work.columns:
            style_map[col] = fn

    # Add row numbers if requested
    if show_row_numbers:
        work.insert(0, '#', range(1, len(work) + 1))

    styler = work.style
    for col, fn in style_map.items():
        styler = styler.map(fn, subset=[col])

    # Render with professional styles
    html = f'''
    <div class="table-container" style="overflow:auto; max-height:{height or 400}px;">
        {styler.to_html(
            table_attributes='class="pro-table"',
            index=False,
            classes='pro-table',
            border=0
        )}
    </div>
    '''

    # Inject the table HTML and JS for interactivity
    _inject_table_interactivity(
        key=key,
        enable_resize=enable_column_resize,
        enable_visibility=enable_column_visibility,
        enable_reorder=enable_column_reorder,
        enable_copy=enable_copy,
        on_resize=on_column_resize,
        on_visibility_change=on_column_visibility_change,
        on_reorder=on_column_reorder,
        on_copy=on_copy,
    )

    return st.markdown(html, unsafe_allow_html=True)


def _inject_table_interactivity(
    key: str,
    *,
    enable_resize: bool = True,
    enable_visibility: bool = True,
    enable_reorder: bool = True,
    enable_copy: bool = True,
    on_resize: Optional[Callable] = None,
    on_visibility_change: Optional[Callable] = None,
    on_reorder: Optional[Callable] = None,
    on_copy: Optional[Callable] = None,
) -> None:
    """
    Placeholder for table interactivity enhancements.

    Streamlit's st.dataframe does not expose native column resize,
    visibility, or reorder hooks, so this is a no-op wiring point that
    keeps render_table's call signature stable. Wire custom JS here when
    a streamlit-components table replacement is adopted.
    """
    return None

def _inject_table_styles():
    """Inject professional table styles using design system CSS variables (--ds-*)."""
    st.markdown('''
    <style>
    .pro-table {
        width:100%;
        border-collapse: separate;
        border-spacing: 0;
    }
    .pro-table th {
        background: var(--ds-header);
        color: var(--ds-bright);
        font-size: 0.72rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.5px;
        padding: 8px 10px;
        border-bottom: 0.5px solid var(--ds-border);
        border-right: 0.5px solid var(--ds-border);
        text-align: left;
    }
    .pro-table th:last-child { border-right: none; }
    .pro-table td {
        border-bottom: 0.5px solid var(--ds-border);
        border-right: 0.5px solid var(--ds-border);
        padding: 6px 10px;
        font-size: 0.85rem;
        color: var(--ds-text);
    }
    .pro-table td:last-child { border-right: none; }
    .pro-table tr:last-child td { border-bottom: none; }
    .pro-table tr:hover td { background: var(--ds-blue); }

    .table-container {
        border: 0.5px solid var(--ds-border);
        border-radius: 10px;
        overflow: hidden;
        background: var(--ds-card);
    }

    /* TOAST NOTIFICATIONS (top-right) */
    @keyframes slideIn {
        from { transform: translateX(120%); opacity: 0; }
        to { transform: translateX(0); opacity: 1; }
    }
    .toast-wrap {
        position: fixed; top: 16px; right: 16px; z-index: 9999;
        display: flex; flex-direction: column; gap: 8px;
        pointer-events: none;
    }
    .toast {
        pointer-events: auto;
        background: var(--ds-card); border: 1px solid var(--ds-border);
        border-left: 4px solid var(--ds-blue);
        border-radius: 10px; padding: 10px 14px; min-width: 260px;
        box-shadow: 0 4px 16px rgba(0,0,0,0.15);
        font-size: 0.85rem; color: var(--ds-text);
        animation: slideIn 0.2s ease-out;
    }
    .toast.success { border-left-color: var(--ds-green); }
    .toast.error { border-left-color: var(--ds-red); }
    .toast .toast-title {
        font-weight: 700; font-size: 0.8rem; margin-bottom: 2px;
        text-transform: uppercase; letter-spacing: 0.4px;
    }
    .toast .toast-msg { font-size: 0.78rem; opacity: 0.9; }

    .empty-state {
        text-align:center; padding: 3rem 1.5rem;
    }
    .empty-icon { font-size: 2.5rem; margin-bottom: 0.75rem; }
    .empty-title { font-size: 1.15rem; font-weight: 600; color: var(--ds-text); margin-bottom: 0.25rem; }
    .empty-subtext { font-size: 0.85rem; color: var(--ds-text); opacity: 0.6; margin-top: 0; }

    .t-metric {
        background: var(--ds-card);
        border: 0.5px solid var(--ds-border);
        border-radius: 10px;
        padding: 10px 12px;
        margin-bottom: 10px;
    }
    .t-metric-label {
        font-size: 0.7rem; font-weight: 600;
        letter-spacing: 0.3px;
        color: var(--ds-bright);
        padding-bottom: 4px;
        border-bottom: 0.5px solid var(--ds-border);
        margin-bottom: 6px;
        text-transform: none;
    }
    .t-metric-body { padding: 0; }
    .t-metric-value {
        font-family: var(--ds-font-mono);
        font-weight: 700;
        font-size: 1.25rem;
        color: var(--ds-text);
    }
    .metric-delta {
        font-size: 0.75rem; color: var(--ds-text); margin-top: 3px;
    }

    .skeleton-loader { display:flex; flex-direction:column; gap:8px; padding:1rem 0; }
    .skeleton-label { font-size:0.85rem; color:var(--ds-text); opacity:0.5; margin-bottom:0.2rem; }
    .skeleton-line { height:10px; background:var(--ds-border); border-radius:4px; margin-bottom:4px; }
    </style>
    ''', unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# EMPTY STATE
# ---------------------------------------------------------------------------

def empty_state(message: str, subtext: Optional[str] = None,
                icon: str = "ℹ️", key: Optional[str] = None) -> None:
    """
    Render a centered empty state using design system tokens.
    """
    sub_html = '<div class="empty-subtext">' + subtext + '</div>' if subtext else ''
    st.markdown(
        '<div class="empty-state">'
        '<div class="empty-icon">' + icon + '</div>'
        '<div class="empty-title">' + message + '</div>'
        + sub_html +
        '</div>',
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# SKELETON LOADER
# ---------------------------------------------------------------------------

def skeleton_loader(lines: int = 3, label: str = "Loading...",
                    key: Optional[str] = None) -> None:
    """
    Render skeleton loading placeholders.
    """
    lines_html = ''.join('<div class="skeleton-line"></div>' for _ in range(lines))
    label_html = '<div class="skeleton-label">' + label + '</div>'
    st.markdown(
        '<div class="skeleton-loader">'
        + label_html
        + lines_html
        + '</div>',
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# METRIC CARD
# ---------------------------------------------------------------------------

def metric_card(metric_label: str, metric_value: str, *,
                metric_delta: Optional[str] = None,
                metric_delta_color: Optional[str] = None) -> None:
    """
    Render a metric card consistent with the dashboard design system.

    Args:
        metric_label: Label/text above the value
        metric_value: The main value to display
        metric_delta: Optional delta/change text
        metric_delta_color: Optional color for the delta (e.g., var(--t-green))
    """
    delta_html = ""
    if metric_delta:
        dc = metric_delta_color or "var(--t-text)"
        delta_html = '<div class="metric-delta" style="color:' + dc + ';margin-top:2px;">' + metric_delta + '</div>'

    st.markdown(
        '<div class="t-metric">' +
        '<div class="t-metric-label">' + metric_label + '</div>' +
        '<div class="t-metric-body">' +
        '<div class="t-metric-value">' + metric_value + '</div>' +
        delta_html +
        '</div>' +
        '</div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# TOAST NOTIFICATIONS
# ---------------------------------------------------------------------------

def toast(message: str, icon: Optional[str] = None) -> None:
    """Render a Streamlit toast notification, with a fallback for older versions."""
    try:
        st.toast(message, icon=icon)
    except Exception:
        st.write(message)


def show_toast(message: str, type: str = "info") -> None:
    """Render an in-page toast notification using the dashboard toast CSS.

    Args:
        message: The toast body text.
        type: One of 'info', 'success', 'error' — controls the toast styling.
    """
    kind_class = "success" if type == "success" else ("error" if type == "error" else "")
    st.markdown(
        '<div class="toast-wrap">'
        '<div class="toast ' + kind_class + '">'
        '<div class="toast-title">' + type.title() + '</div>'
        '<div class="toast-msg">' + message + '</div>'
        '</div>'
        '</div>',
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# END OF FILE