"""
Shared UI components for the stock screener dashboard.
Provides consistent tables, empty states, and loading skeletons.
"""

import pandas as pd
import streamlit as st
import base64
import json
from typing import Optional, Dict, Callable, List, Any, Union
from contextlib import contextmanager
from datetime import datetime


def style_signal(v) -> str:
    """Style for signal column (BUY/SELL/HOLD) using CSS variables."""
    s = str(v)
    if 'BUY' in s:
        return 'background:var(--t-green)2e;color:var(--t-green);font-weight:700'
    if 'SELL' in s:
        return 'background:var(--t-red)2e;color:var(--t-red);font-weight:700'
    return 'color:var(--t-yellow)'


def style_change(v) -> str:
    """Style for percentage change columns using CSS variables."""
    try:
        val = float(v)
    except (TypeError, ValueError):
        return 'color:var(--t-text);opacity:0.5'
    if val > 0:
        return 'color:var(--t-green);font-weight:700'
    if val < 0:
        return 'color:var(--t-red);font-weight:700'
    return 'color:var(--t-text);opacity:0.7'


def style_grade(v) -> str:
    """Style for grade column (A/B/C/D) using CSS variables."""
    s = str(v).upper()
    if s.startswith('A'):
        return 'color:var(--t-green);font-weight:700'
    if s.startswith('B'):
        return 'color:var(--t-text)'
    if s.startswith('C'):
        return 'color:var(--t-yellow)'
    return 'color:var(--t-red)'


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
        empty_message: Message to show when df is empty
        sort_by: List of column names to sort by (ascending=False)

        # Callbacks
        on_column_resize: Callback(col_name, new_width)
        on_column_visibility_change: Callback(col_name, visible)
        on_column_reorder: Callback(new_column_order)
        on_row_click: Callback(row_data, row_index)
        on_copy: Callback(copied_data)

    Returns:
        The st.dataframe return value (contains selection info if selection_mode set)
    """
    # Inject professional styles
    _inject_table_styles()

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

    # Prepare column config for st.dataframe
    column_config = {}
    if column_widths:
        for col, width in column_widths.items():
            if col in work.columns:
                column_config[col] = st.column_config.Column(width=width)

    # Add row numbers if requested
    if show_row_numbers:
        work.insert(0, '#', range(1, len(work) + 1))

    # Build style functions: apply per column via .map(subset=[col])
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
    for col, fn in style_map.items():
        styler = styler.map(fn, subset=[col])
    if fmt_map:
        styler = styler.format(fmt_map, na_rep="—")

    # Selection mode
    selection_mode = None
    sel_mode = (selection_mode or ("multi-row" if enable_row_selection and multi_select else "single-row" if enable_row_selection else None))
    selection_mode = sel_mode  # Will be handled by st.dataframe

    # column_config reserved for advanced features (unused by Styler HTML path)
    column_config = {}

    # Render with professional styles
    html = f"""
    <div class="table-container" style="overflow:auto; max-height:{height or 400}px;">
        {styler.to_html(
            table_attributes='class="pro-table"',
            index=False,
            classes='pro-table',
            border=0
        )}
    </div>
    """

    # Inject the table HTML and JS for interactivity
    _inject_table_interactivity(
        key=key,
        enable_resize=enable_column_resize,
        enable_visibility=enable_column_visibility,
        enable_reorder=enable_column_reorder,
        enable_copy=enable_copy,
        enable_keyboard=enable_keyboard_nav,
        on_resize=on_column_resize,
        on_visibility_change=on_column_visibility_change,
        on_reorder=on_column_reorder,
        on_copy=on_copy,
    )

    return st.markdown(html, unsafe_allow_html=True)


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
        "info": {"bg": "var(--t-blue)", "icon": "ℹ️"},
        "success": {"bg": "var(--t-green)", "icon": "✅"},
        "warning": {"bg": "var(--t-yellow)", "icon": "⚠️"},
        "error": {"bg": "var(--t-red)", "icon": "❌"},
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


# ============================================================
# LOADING & SKELETON COMPONENTS
# ============================================================

@contextmanager
def loading_spinner(message: str = "Loading...", spinner_type: str = "dots") -> None:
    """
    Context manager for showing a loading spinner during async operations.

    Usage:
        with loading_spinner("Loading data..."):
            data = fetch_data()
    """
    spinner_placeholder = st.empty()
    spinner_placeholder.markdown(f"""
    <div class="t-loading-overlay" id="global-loading">
        <div class="t-loading-spinner"></div>
        <div class="t-loading-text">{message}</div>
    </div>
    <style>
        .t-loading-overlay {{
            position: fixed;
            top: 0; left: 0; right: 0; bottom: 0;
            z-index: 10000;
            background: rgba(11, 14, 20, 0.85);
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            gap: 16px;
            color: var(--t-text);
            font-family: var(--font-mono);
        }}
        .t-loading-spinner {{
            width: 40px;
            height: 40px;
            border: 4px solid var(--t-border);
            border-top-color: var(--t-blue);
            border-radius: 50%;
            animation: spin 1s linear infinite;
        }}
        @keyframes spin {{ 0% {{ transform: rotate(0deg); }} 100% {{ transform: rotate(360deg); }} }}
    </style>
    """, unsafe_allow_html=True)
    try:
        yield
    finally:
        st.rerun()


@contextmanager
def inline_loading(message: str = "Loading...", key: str = "inline_loader") -> None:
    """
    Lightweight inline loading state for secondary dashboard elements.
    Use for non-blocking loads (e.g., refreshing a single chart or table).

    Usage:
        with inline_loading("Refreshing chart..."):
            chart = build_chart()
    """
    placeholder = st.empty()
    placeholder.markdown(f"""
    <div style="display:flex;align-items:center;justify-content:center;padding:1rem;gap:12px;">
        <div style="width:20px;height:20px;border:2px solid var(--t-border);border-top-color:var(--t-blue);border-radius:50%;animation:spin 1s linear infinite;"></div>
        <span style="color:var(--t-text);font-size:12px;font-family:var(--font-mono);">{message}</span>
    </div>
    <style>
        @keyframes spin {{ 0% {{ transform: rotate(0deg); }} 100% {{ transform: rotate(360deg); }} }}
    </style>
    """, unsafe_allow_html=True, key=key)
    try:
        yield
    finally:
        placeholder.empty()


# ============================================================
# GLOBAL LOADING MANAGER
# ============================================================

def show_global_loading(message: str = "Processing…", key: str = "global_loader") -> None:
    """Show a persistent global loading overlay. Dismiss with hide_global_loading()."""
    st.markdown(f"""
    <div id="{key}" class="t-loading-overlay">
        <div class="t-loading-spinner"></div>
        <div class="t-loading-text">{message}</div>
    </div>
    """, unsafe_allow_html=True)


def hide_global_loading(key: str = "global_loader") -> None:
    """Remove a global loading overlay."""
    st.markdown(f"""
    <script>
        const el = document.getElementById('{key}');
        if (el) {{ el.remove(); }}
    </script>
    """, unsafe_allow_html=True)


def skeleton_table(rows: int = 5, cols: int = 6, col_widths: Optional[List[int]] = None) -> None:
    """Render a skeleton table with loading placeholders."""
    grid = "repeat(" + str(cols) + ",1fr)"
    cell_bg = ("linear-gradient(90deg,var(--t-border) 25%,var(--t-header) 50%,var(--t-border) 75%);"
               "background-size:200% 100%;animation:shimmer 1.5s infinite;border-radius:4px;")

    header_cells = "".join(
        f'<div class="skeleton-cell" style="height:32px;background:{cell_bg}"></div>'
        for _ in range(cols)
    )
    row_html = ""
    for _ in range(rows):
        row_html += (
            '<div class="skeleton-row" style="display:contents;">'
            + "".join(
                f'<div class="skeleton-cell" style="height:32px;background:{cell_bg}"></div>'
                for _ in range(cols)
            )
            + "</div>"
        )

    st.markdown(f"""
    <div class="skeleton-table" style="display:grid;grid-template-columns:{grid};gap:0;font-size:12px;">
        <div class="skeleton-header" style="display:contents;">{header_cells}</div>
        {row_html}
        <style>
        @keyframes shimmer {{
            0% {{ background-position: -200% 0; }}
            100% {{ background-position: 200% 0; }}
        }}
        </style>
    </div>
    """, unsafe_allow_html=True)


def skeleton_cards(count: int = 3, lines_per_card: int = 4) -> None:
    """Render skeleton loading cards."""
    line_bg = ("linear-gradient(90deg,var(--t-border) 25%,var(--t-header) 50%,var(--t-border) 75%);"
               "background-size:200% 100%;animation:shimmer 1.5s infinite;border-radius:4px;margin:8px 0;")

    cards_html = ""
    for _ in range(count):
        lines = "".join(
            f'<div class="skeleton-line" style="height:16px;background:{line_bg}"></div>'
            for _ in range(lines_per_card)
        )
        cards_html += (
            '<div class="skeleton-card" style="padding:16px;background:var(--t-card);'
            'border:1px solid var(--t-border);border-radius:12px;margin-bottom:12px;">'
            + lines + "</div>"
        )

    st.markdown(f"""
    <div style="display:flex;flex-direction:column;gap:12px;">{cards_html}
        <style>
        @keyframes shimmer {{
            0% {{ background-position: -200% 0; }}
            100% {{ background-position: 200% 0; }}
        }}
        </style>
    </div>
    """, unsafe_allow_html=True)


def progress_bar(value: float, label: str = "", show_percentage: bool = True, height: int = 8) -> None:
    """Render a professional progress bar."""
    pct = max(0, min(100, value * 100))
    st.markdown(f"""
    <div style="margin:8px 0;">
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px;">
            <span style="font-size:12px;color:var(--t-text);font-weight:500;">{{label}}</span>
            {'<span style="font-size:11px;color:var(--t-text);opacity:0.7;font-family:var(--font-mono);">{int(value*100)}%</span>' if show_percentage else ''}
        </div>
        <div style="height:{height}px;background:var(--t-border);border-radius:999px;overflow:hidden;">
            <div style="width:{value*100}%;height:100%;background:linear-gradient(90deg,var(--t-blue),var(--t-cyan));border-radius:999px;transition:width 0.3s ease;"></div>
        </div>
    </div>
    """, unsafe_allow_html=True)


def progress_steps(steps: List[Dict[str, Any]], current_step: int) -> None:
    """Render a step progress indicator."""
    items = ""
    for i, step in enumerate(steps):
        status = "completed" if i < current_step else ("current" if i == current_step else "pending")
        icon = "✓" if i < current_step else (str(i+1) if i == current_step else "○")
        color = "var(--t-green)" if i < current_step else ("var(--t-blue)" if i == current_step else "var(--t-border)")
        items += f'''
        <div style="display:flex;align-items:center;gap:12px;padding:8px 0;">
            <div style="width:28px;height:28px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:600;background:{'var(--t-green)' if i < current_step else ('var(--t-blue)' if i == current_step else 'var(--t-border)')};color:{'white' if i <= current_step else 'var(--t-text)'};border:2px solid {color};">{icon}</div>
            <div>
                <div style="font-size:13px;font-weight:600;color:var(--t-text);">{step.get('title', f'Step {i+1}')}</div>
                <div style="font-size:11px;color:var(--t-text);opacity:0.6;">{step.get('desc', '')}</div>
            </div>
        '''
    st.markdown(f'<div style="display:flex;flex-direction:column;gap:8px;">{items}</div>', unsafe_allow_html=True)


def status_badge(status: str, label: Optional[str] = None) -> str:
    """Return HTML for a status badge."""
    colors = {
        "success": ("var(--t-green)", "var(--t-green-10)"),
        "warning": ("var(--t-yellow)", "var(--t-yellow-10)"),
        "error": ("var(--t-red)", "var(--t-red-10)"),
        "info": ("var(--t-blue)", "var(--t-blue-10)"),
        "pending": ("var(--t-yellow)", "var(--t-yellow-10)"),
        "pending": ("var(--t-yellow)", "var(--t-yellow-10)"),
    }
    bg, bg_light = colors.get(status, ("var(--t-border)", "var(--t-border-10)"))
    return f'<span style="display:inline-flex;align-items:center;gap:6px;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;background:{bg_light};color:{bg};">{label or status.capitalize()}</span>'


# ============================================================
# EXPORTS
# ============================================================

__all__ = [
    'style_signal',
    'style_change',
    'style_grade',
    'fmt_price',
    'fmt_pct',
    'fmt_ratio',
    'fmt_int',
    'render_table',
    'render_pro_table',
    'empty_state',
    'skeleton_loader',
    'skeleton_table',
    'skeleton_cards',
    'progress_bar',
    'progress_steps',
    'status_badge',
    'loading_spinner',
    'metric_card',
    'toast',
    'show_toast',
    'LayoutManager',
    'LayoutPreset',
    'save_layout_preset',
    'load_layout_preset',
    'delete_layout_preset',
    'list_layout_presets',
]


# ============================================================
# PROFESSIONAL TABLE RENDERER (Main Entry Point)
# ============================================================

def render_pro_table(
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
    # Optional: pre-rendered HTML for custom rendering
    return_html: bool = False,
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
        empty_message: Message to show when df is empty
        sort_by: List of column names to sort by (ascending=False)

        # Callbacks
        on_column_resize: Callback(col_name, new_width)
        on_column_visibility_change: Callback(col_name, visible)
        on_column_reorder: Callback(new_column_order)
        on_row_click: Callback(row_data, row_index)
        on_copy: Callback(copied_data)

    Returns:
        The st.dataframe return value (contains selection info if selection_mode set)
    """
    # Inject professional styles and JavaScript
    _inject_pro_table_styles()
    _inject_pro_table_interactivity(
        key=key,
        enable_resize=enable_column_resize,
        enable_visibility=enable_column_visibility,
        enable_reorder=enable_column_reorder,
        enable_copy=enable_copy,
        enable_keyboard=enable_keyboard_nav,
        on_resize=on_column_resize,
        on_visibility_change=on_column_visibility_change,
        on_reorder=on_column_reorder,
        on_copy=on_copy,
    )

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

    # Prepare column config for st.dataframe
    column_config = {}
    if column_widths:
        for col, width in column_widths.items():
            if col in work.columns:
                column_config[col] = st.column_config.Column(width=width)

    # Add row numbers if requested
    if show_row_numbers:
        work.insert(0, '#', range(1, len(work) + 1))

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

    # Apply styles
    styler = work.style
    if style_map:
        styler = styler.map(style_map)
    if fmt_map:
        styler = styler.format(fmt_map, na_rep="—")

    # Selection mode
    sel_mode = (selection_mode or ('multi-row' if enable_row_selection and multi_select else 'single-row' if enable_row_selection else None))
    selection_mode = sel_mode  # Will be handled by st.dataframe

    # Build column config for st.dataframe
    column_config = {}
    for col in work.columns:
        cfg = {}
        if column_widths and col in column_widths:
            cfg['width'] = column_widths[col]
        if col in work.select_dtypes(include=['number']).columns:
            cfg['format'] = '%.2f'
        column_config[col] = st.column_config.Column(**cfg) if cfg else None

    styler = work.style
    if style_map:
        styler = styler.map(style_map)
    if fmt_map:
        styler = styler.format(fmt_map, na_rep="—")

    # Render the table with professional styles
    html = f"""
    <div class="table-container" style="overflow:auto; max-height:{height or 400}px;">
        {styler.to_html(
            table_attributes='class="pro-table"',
            index=False,
            classes='pro-table',
            border=0
        )}
    </div>
    """

    # Inject interactivity JavaScript
    _inject_pro_table_interactivity(
        key=key,
        enable_resize=enable_column_resize,
        enable_visibility=enable_column_visibility,
        enable_reorder=enable_column_reorder,
        enable_copy=enable_copy,
        enable_keyboard=enable_keyboard_nav,
        on_resize=on_column_resize,
        on_visibility_change=on_column_visibility_change,
        on_reorder=on_column_reorder,
        on_copy=on_copy,
    )

    # Render the table
    return st.markdown(f"""
    <div class="table-container" style="overflow:auto; max-height:{height or 400}px;">
        {{styler.to_html(
            table_attributes='class="pro-table"',
            index=False,
            classes='pro-table',
            border=0
        )}}
    </div>
    """, unsafe_allow_html=True)

    # Inject interactivity JavaScript
    _inject_pro_table_interactivity(
        key=key,
        enable_resize=enable_column_resize,
        enable_visibility=enable_column_visibility,
        enable_reorder=enable_column_reorder,
        enable_copy=enable_copy,
        enable_keyboard=enable_keyboard_nav,
        on_resize=on_column_resize,
        on_visibility_change=on_column_visibility_change,
        on_reorder=on_column_reorder,
        on_copy=on_copy,
    )

    # Return the st.dataframe for selection handling
    return st.dataframe(
        styler,
        key=key,
        height=height,
        use_container_width=use_container_width,
        hide_index=hide_index,
        selection_mode=selection_mode,
        on_select=on_select,
        column_config=column_config if column_config else None,
    )


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def _inject_table_styles() -> None:
    """Inject professional table CSS styles. Call once at app startup."""
    st.markdown("""
<style>
/* Professional Table Styles */
.pro-table {
    font-size: 12px;
    line-height: 1.5;
    font-family: var(--font-sans, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif);
    width: 100%;
    border-collapse: collapse;
}

.pro-table thead th {
    position: sticky;
    top: 0;
    z-index: 10;
    background: var(--t-header, #1e232a);
    color: var(--t-bright, #f0f0f0);
    font-weight: 600;
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    padding: 8px 12px;
    border-bottom: 2px solid var(--t-border, #333);
    white-space: nowrap;
    text-align: left;
    user-select: none;
}

.pro-table thead th:first-child { border-top-left-radius: 8px; }
.pro-table thead th:last-child { border-top-right-radius: 8px; }

.pro-table tbody tr {
    transition: background 0.15s ease;
}

.pro-table tbody tr:hover {
    background: var(--t-blue, #0066cc) !important;
    background: var(--t-blue-10, rgba(0,102,204,0.1)) !important;
}

.pro-table tbody td {
    padding: 10px 12px;
    border-bottom: 1px solid var(--t-border-33, rgba(51,51,51,0.2));
    font-size: 12px;
    color: var(--t-text, #e0e0e0);
    vertical-align: middle;
    white-space: nowrap;
}

.pro-table tbody tr:last-child td {
    border-bottom: none;
}

.pro-table tbody td:first-child {
    font-family: var(--font-mono, 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace);
    font-weight: 600;
    font-size: 13px;
    color: var(--t-bright, #f0f0f0);
}

.pro-table tbody tr:hover td {
    background: var(--t-blue-10, rgba(0,102,204,0.1));
}

.pro-table tbody tr.selected td {
    background: var(--t-blue-20, rgba(0,102,204,0.2)) !important;
    box-shadow: inset 3px 0 0 var(--t-blue, #0066cc);
}

.pro-table td.number {
    font-family: var(--font-mono, 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace);
    text-align: right;
    tabular-nums: true;
}

.pro-table td.positive { color: var(--t-green, #3fb950); font-weight: 600; }
.pro-table td.negative { color: var(--t-red, #f85149); font-weight: 600; }
.pro-table td.neutral { color: var(--t-yellow, #dab009); font-weight: 600; }

/* Column resize handles */
.pro-table th.resize-handle {
    position: relative;
}
.pro-table th.resize-handle::after {
    content: '';
    position: absolute;
    right: 0;
    top: 0;
    bottom: 0;
    width: 4px;
    background: transparent;
    cursor: col-resize;
    transition: background 0.15s ease;
}
.pro-table th.resize-handle:hover::after {
    background: var(--t-blue, #0066cc);
}

/* Column visibility dropdown */
.column-picker {
    position: relative;
    display: inline-block;
}
.column-picker-btn {
    background: var(--t-card);
    border: 1px solid var(--t-border);
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 11px;
    color: var(--t-text);
    cursor: pointer;
    display: flex;
    align-items: center;
    gap: 6px;
}
.column-picker-btn:hover {
    background: var(--t-header);
}
.column-picker-dropdown {
    position: absolute;
    top: 100%;
    right: 0;
    margin-top: 4px;
    background: var(--t-card);
    border: 1px solid var(--t-border);
    border-radius: 8px;
    padding: 8px;
    min-width: 200px;
    max-height: 300px;
    overflow-y: auto;
    box-shadow: 0 4px 12px rgba(0,0,0,0.3);
    z-index: 100;
}
.column-picker-item {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 8px 12px;
    font-size: 12px;
    color: var(--t-text);
    cursor: pointer;
    border-radius: 4px;
    transition: background 0.1s;
}
.column-picker-item:hover {
    background: var(--t-blue-10);
}
.column-picker-item input[type="checkbox"] {
    width: 16px;
    height: 16px;
    accent-color: var(--t-blue);
}

/* Column reorder drag handle */
.drag-handle {
    cursor: grab;
    opacity: 0.4;
    padding: 0 8px;
    display: flex;
    align-items: center;
}
.pro-table th:hover .drag-handle {
    opacity: 1;
    color: var(--t-blue);
}

/* Loading skeleton */
.skeleton-row {
    background: linear-gradient(90deg, var(--t-border) 25%, var(--t-header) 50%, var(--t-border) 75%);
    background-size: 200% 100%;
    animation: shimmer 1.5s infinite;
    border-radius: 4px;
    height: 32px;
}
@keyframes shimmer {
    0% { background-position: -200% 0; }
    100% { background-position: 200% 0; }
}

/* Copy button */
.copy-btn {
    background: none;
    border: 1px solid var(--t-border);
    border-radius: 4px;
    padding: 4px 8px;
    font-size: 10px;
    color: var(--t-text);
    cursor: pointer;
    opacity: 0.6;
    transition: all 0.15s ease;
    display: inline-flex;
    align-items: center;
    gap: 4px;
    margin-left: 8px;
}
.copy-btn:hover {
    background: var(--t-border);
    opacity: 1;
    color: var(--t-bright);
}
.copy-btn:active {
    transform: scale(0.95);
}
.copy-btn.copied {
    background: var(--t-green);
    border-color: var(--t-green);
    color: white;
}

/* Keyboard navigation hint */
.kbd-hint {
    font-family: var(--font-mono);
    font-size: 9px;
    color: var(--t-text);
    opacity: 0.4;
    padding: 2px 4px;
    background: var(--t-border);
    border-radius: 3px;
    margin-left: 4px;
}

/* Empty state */
.empty-state {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 3rem 1rem;
    text-align: center;
    color: var(--t-text);
    opacity: 0.6;
}
.empty-state .icon {
    font-size: 2.5rem;
    margin-bottom: 0.75rem;
}
.empty-state .message {
    font-size: 14px;
    font-weight: 600;
    color: var(--t-text);
    margin-bottom: 0.25rem;
}
.empty-state .subtext {
    font-size: 12px;
    color: var(--t-text);
    opacity: 0.5;
}

/* Skeleton loader */
.skeleton-cell {
    background: linear-gradient(90deg, var(--t-border) 25%, var(--t-header) 50%, var(--t-border) 75%);
    background-size: 200% 100%;
    animation: shimmer 1.5s infinite;
    border-radius: 4px;
    height: 20px;
}
@keyframes shimmer {
    0% { background-position: -200% 0; }
    100% { background-position: 200% 0; }
}

/* Column picker dropdown positioning */
.column-picker-dropdown {
    position: absolute;
    top: calc(100% + 4px);
    right: 0;
    z-index: 1000;
}

/* Column reorder indicator */
.drag-overlay {
    position: fixed;
    pointer-events: none;
    z-index: 9999;
    background: var(--t-blue);
    color: white;
    padding: 4px 12px;
    border-radius: 4px;
    font-size: 12px;
    font-weight: 600;
    box-shadow: 0 4px 12px rgba(0,0,0,0.3);
    opacity: 0.9;
}

/* Column menu button */
.column-menu-btn {
    background: transparent;
    border: none;
    padding: 4px;
    cursor: pointer;
    color: var(--t-text);
    opacity: 0.5;
    border-radius: 4px;
    display: flex;
    align-items: center;
    justify-content: center;
    margin-left: 4px;
    opacity: 0;
    transition: opacity 0.15s ease;
}
.pro-table th:hover .column-menu-btn {
    opacity: 1;
}
.column-menu-btn:hover {
    background: var(--t-border);
    border-radius: 4px;
}
</style>
""", unsafe_allow_html=True)


# ============================================================
# SPARKLINE / INLINE CHARTS
# ============================================================

def sparkline(
    values: List[float],
    *,
    height: int = 20,
    width: int = 100,
    color: str = "var(--t-green)",
    fill_color: str = "rgba(63, 185, 80, 0.15)",
    line_width: float = 1.5,
    show_min_max: bool = False,
    show_last_value: bool = True,
    last_value_format: Callable[[float], str] = lambda x: f"${x:,.2f}",
    tooltip: bool = True,
) -> str:
    """
    Generate an inline SVG sparkline chart as HTML string.

    Args:
        values: List of numeric values
        height: Height in pixels
        width: Width in pixels
        color: Line color (CSS variable or hex)
        fill_color: Fill color under the line
        line_width: Stroke width in pixels
        show_min_max: Show min/max markers
        show_last_value: Show last value label
        last_value_format: Function to format the last value
        tooltip: Enable hover tooltip

    Returns:
        HTML string with inline SVG sparkline
    """
    if not values or len(values) < 2:
        return ""

    vals = [float(v) for v in values if pd.notna(v)]
    if len(vals) < 2:
        return ""

    min_val = min(vals)
    max_val = max(vals)
    val_range = max_val - min_val if max_val != min_val else 1

    points = []
    for i, v in enumerate(vals):
        x = (i / (len(vals) - 1)) * 100 if len(vals) > 1 else 50
        y = 100 - ((v - min_val) / val_range * 100) if val_range != 0 else 50
        points.append(f"{x},{y}")

    path_data = "M " + " L ".join(points)

    last_val = vals[-1]
    min_val = min(vals)
    max_val = max(vals)
    change_pct = ((vals[-1] - vals[0]) / abs(vals[0]) * 100) if vals and vals[0] != 0 else 0

    trend_class = "positive" if vals[-1] >= vals[0] else "negative"
    change_pct = ((vals[-1] - vals[0]) / abs(vals[0]) * 100) if vals[0] != 0 else 0

    return f"""
    <div class="sparkline-container" style="display:inline-flex;align-items:center;gap:8px;width:100%;" title="{' → '.join(f'{v:,.2f}' for v in vals[:5])}{'...' if len(vals) > 5 else ''}">
        <svg class="sparkline" width="{width}" height="{height}" viewBox="0 0 100 20" preserveAspectRatio="none" style="vertical-align:middle;">
            <defs>
                <linearGradient id="sparkline-gradient" x1="0%" y1="100%" x2="0%" y2="0%">
                    <stop offset="0%" stop-color="{fill_color}" stop-opacity="0.3"/>
                    <stop offset="100%" stop-color="{color}" stop-opacity="0"/>
                </linearGradient>
            </defs>
            <path d="M 0,20 L {' L '.join(points)}" fill="url(#sparkline-gradient)" stroke="none"/>
            <path d="M {' L '.join(points)}" stroke="{color}" stroke-width="{line_width}" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
            <circle cx="{100 * (len(vals)-1)/(len(vals)-1) if len(vals)>1 else 50}" cy="{100 - ((vals[-1]-min_val)/val_range*100) if val_range != 0 else 50}" r="3" fill="{color}" opacity="0.8"/>
        </svg>
        <span class="sparkline-value" style="font-family:var(--font-mono);font-size:11px;font-weight:600;color:{color};">{last_val_format(last_val)}</span>
        <span class="sparkline-change {trend_class}" style="font-size:10px;margin-left:4px;">{change_pct:+.2f}%</span>
    </div>
    """.format(
        height=height,
        width=width,
        vals=vals,
        val_range=val_range,
        min_val=min_val,
        max_val=max_val,
        last_val=last_val,
        change_pct=abs(change_pct),
        fill_color=fill_color,
        color=color,
        trend_class="positive" if vals[-1] >= vals[0] else "negative",
        show_last_value=show_last_value,
    )

def sparkline_bar(
    values: List[float],
    *,
    height: int = 20,
    width: int = 100,
    color: str = "var(--t-blue)",
    show_values: bool = False,
) -> str:
    """Generate a simple bar sparkline for categorical data."""
    if not values or len(values) == 0:
        return ""

    max_val = max(values) if values else 1
    bars = ""
    for i, v in enumerate(values):
        h = (v / max_val) * 100 if max_val > 0 else 0
        bars += f'<div style="display:inline-block;width:4px;height:{h}%;background:{color};margin:0 1px;border-radius:1px;vertical-align:bottom;"></div>'

    return f'<div style="display:flex;align-items:flex-end;height:{height}px;gap:2px;">{bars}</div>'


def mini_chart(
    data: pd.DataFrame,
    x_col: str,
    y_col: str,
    *,
    height: int = 40,
    width: int = 150,
    color: str = "var(--t-blue)",
    show_points: bool = False,
) -> str:
    """Generate a tiny line chart for embedding in table cells."""
    # Simplified - returns placeholder for now
    return f'<div class="mini-chart" style="width:{width}px;height:{height}px;background:var(--t-border);border-radius:4px;"></div>'


# ============================================================
# EXPORTS (add sparkline functions)
# ============================================================

__all__ = [
    'style_signal',
    'style_change',
    'style_grade',
    'fmt_price',
    'fmt_pct',
    'fmt_ratio',
    'fmt_int',
    'render_table',
    'render_pro_table',
    'empty_state',
    'skeleton_loader',
    'skeleton_table',
    'skeleton_cards',
    'progress_bar',
    'progress_steps',
    'status_badge',
    'loading_spinner',
    'metric_card',
    'toast',
    'show_toast',
    'LayoutManager',
    'LayoutPreset',
    'save_layout_preset',
    'load_layout_preset',
    'delete_layout_preset',
    'list_layout_presets',
    'sparkline',
    'sparkline_bar',
    'mini_chart',
]


def _inject_table_interactivity(
    key: str,
    enable_resize: bool = True,
    enable_visibility: bool = True,
    enable_reorder: bool = True,
    enable_copy: bool = True,
    enable_keyboard: bool = True,
    on_resize: Optional[Callable] = None,
    on_visibility_change: Optional[Callable] = None,
    on_reorder: Optional[Callable] = None,
    on_copy: Optional[Callable] = None,
) -> None:
    """Inject JavaScript for professional table interactivity."""
    js = f"""
<script>
(function() {{
    const tableKey = '{key}';
    const table = document.querySelector(`[data-testid="stDataFrame"][key="${{key}}"] table`) ||
                  document.querySelector(`.pro-table`);
    if (!table) return;

    const enableResize = {str(enable_resize).lower()};
    const enableReorder = {str(enable_reorder).lower()};
    const enableCopy = {str(enable_copy).lower()};
    const enableKeyboard = {str(enable_keyboard).lower()};

    // Column Resize
    if (enableResize) {{
        let resizeCol = null, startX = 0, startWidth = 0;
        const ths = table.querySelectorAll('th.resize-handle');
        ths.forEach(th => {{
            const handle = document.createElement('div');
            handle.className = 'resize-handle';
            th.style.position = 'relative';
            th.appendChild(handle);
            handle.addEventListener('mousedown', (e) => {{
                resizeCol = th;
                startX = e.clientX;
                startWidth = th.offsetWidth;
                document.addEventListener('mousemove', onResize);
                document.addEventListener('mouseup', stopResize);
                e.preventDefault();
            }});
        }});
    }}

    function onResize(e) {{
        if (!resizeCol) return;
        const newWidth = startWidth + (e.clientX - startX);
        if (newWidth >= 50) {{
            resizeCol.style.width = newWidth + 'px';
            if (typeof window.onColumnResize === 'function') {{
                window.onColumnResize('{key}', resizeCol.cellIndex, newWidth);
            }}
        }}
    function stopResize() {{
        resizeCol = null;
        document.removeEventListener('mousemove', onResize);
        document.removeEventListener('mouseup', stopResize);
    }}

    // Column Reorder (drag & drop)
    if (enableReorder) {{
        const ths = table.querySelectorAll('th');
        let dragSrc = null;
        ths.forEach(th => {{
            th.draggable = true;
            th.addEventListener('dragstart', handleDragStart);
            th.addEventListener('dragover', handleDragOver);
            th.addEventListener('drop', handleDrop);
            th.addEventListener('dragend', handleDragEnd);
        }});
    }}

    function handleDragStart(e) {{
        dragSrc = this;
        this.classList.add('dragging');
        e.dataTransfer.effectAllowed = 'move';
        e.dataTransfer.setData('text/plain', this.cellIndex);
    }}

    function handleDragOver(e) {{
        e.preventDefault();
        e.dataTransfer.dropEffect = 'move';
    }}

    function handleDrop(e) {{
        e.preventDefault();
        if (dragSrc !== this) {{
            const fromIdx = dragSrc.cellIndex;
            const toIdx = this.cellIndex;
            const cols = Array.from(table.querySelectorAll('th'));
            const newOrder = cols.map(th => th.textContent.trim());
            [newOrder[fromIdx], newOrder[toIdx]] = [newOrder[toIdx], newOrder[fromIdx]];
            if (typeof window.onColumnReorder === 'function') {{
                window.onColumnReorder('{key}', newOrder);
            }}
        }}
    }}

    function handleDragEnd() {{
        document.querySelectorAll('th.dragging').forEach(th => th.classList.remove('dragging'));
    }}

    // Copy to clipboard
    if (enableCopy) {{
        document.addEventListener('keydown', (e) => {{
            if ((e.ctrlKey || e.metaKey) && e.key === 'c') {{
                const selection = window.getSelection();
                if (selection.rangeCount > 0) {{
                    const range = selection.getRangeAt(0);
                    const text = range.toString();
                    if (text.trim()) {{
                        navigator.clipboard.writeText(text).then(() => {{
                            if (typeof window.onCopy === 'function') {{
                                window.onCopy(text);
                            }}
                        }});
                    }}
                }}
            }});
        }}

    // Keyboard navigation
    if (enableKeyboard) {{
        let focusedCell = null;
        table.addEventListener('focusin', (e) => {{
            if (e.target.tagName === 'TD') {{
                focusedCell = e.target;
                e.target.style.outline = '2px solid var(--t-blue, #0066cc)';
            }}
        }});
        table.addEventListener('focusout', (e) => {{
            if (e.target.tagName === 'TD') {{
                e.target.style.outline = '';
            }}
        }});
        table.addEventListener('keydown', (e) => {{
            if (!focusedCell) return;
            const cells = Array.from(table.querySelectorAll('td'));
            const idx = cells.indexOf(focusedCell);
            const cols = table.querySelectorAll('tr:first-child th').length;
            const rows = table.querySelectorAll('tbody tr').length;
            let newIdx = -1;

            switch(e.key) {{
                case 'ArrowUp': newIdx = idx - table.querySelectorAll('tr:first-child th').length; break;
                case 'ArrowDown': newIdx = idx + table.querySelectorAll('tr:first-child th').length; break;
                case 'ArrowLeft': newIdx = idx - 1; break;
                case 'ArrowRight': newIdx = idx + 1; break;
                case 'Enter':
                case ' ': e.preventDefault(); focusedCell.click(); break;
                case 'Escape': focusedCell.blur(); break;
            }}
            if (newIdx >= 0 && newIdx < cells.length) {{
                e.preventDefault();
                cells[newIdx].focus();
            }}
        }});
    }}
}})();
</script>
    """
    st.markdown(js, unsafe_allow_html=True)

# ============================================================
# EXPORTS
# ============================================================

__all__ = [
    'style_signal',
    'style_change',
    'style_grade',
    'fmt_price',
    'fmt_pct',
    'fmt_ratio',
    'fmt_int',
    'render_table',
    'render_pro_table',
    'empty_state',
    'skeleton_loader',
    'skeleton_table',
    'skeleton_cards',
    'progress_bar',
    'progress_steps',
    'status_badge',
    'loading_spinner',
    'metric_card',
    'toast',
    'show_toast',
    'LayoutManager',
    'LayoutPreset',
    'save_layout_preset',
    'load_layout_preset',
    'delete_layout_preset',
    'list_layout_presets',
    'sparkline',
    'sparkline_bar',
    'mini_chart',
]