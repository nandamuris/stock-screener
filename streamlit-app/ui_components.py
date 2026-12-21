"""
UI Components — Professional design system components for the stock screener dashboard.

Provides breadcrumbs, modals, table toolbars, keyboard shortcuts overlay,
and other reusable components that use the .t- CSS design system.
"""

import streamlit as st
from typing import Optional, List, Callable, Dict, Any
from contextlib import contextmanager


# ---------------------------------------------------------------------------
# BREADCRUMB
# ---------------------------------------------------------------------------

def breadcrumb(items: List[str], separator: str = "›") -> None:
    """
    Render a breadcrumb navigation trail.

    Args:
        items: List of labels, e.g. ["Home", "Scanners", "Advanced Screener"]
        separator: Separator character between items
    """
    if not items:
        return

    html = '<div class="breadcrumb">'
    for i, item in enumerate(items):
        if i > 0:
            html += f'<span class="breadcrumb-separator">{separator}</span>'
        html += f'<span class="breadcrumb-item">{item}</span>'
    html += "</div>"
    st.markdown(html, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# TABLE TOOLBAR
# ---------------------------------------------------------------------------

def table_toolbar(
    *,
    title: Optional[str] = None,
    export_enabled: bool = True,
    column_visibility: bool = True,
    density_options: Optional[List[str]] = None,
    on_export: Optional[Callable] = None,
    key: str = "table_toolbar",
) -> Dict[str, Any]:
    """
    Render a professional table toolbar with export, column visibility,
    and density controls.

    Returns a dict with user selections:
        - export_clicked: bool
        - column_visibility_toggled: bool
        - density: str (if density_options provided)
    """
    result = {
        "export_clicked": False,
        "column_visibility_toggled": False,
        "density": None,
    }

    density_options = density_options or ["Compact", "Standard", "Comfortable"]

    st.markdown('<div class="t-table-toolbar">', unsafe_allow_html=True)

    # Left group: title + density
    st.markdown('<div class="t-table-toolbar-left">', unsafe_allow_html=True)
    if title:
        st.markdown(f'<div style="font-weight:700;color:var(--t-bright);font-size:0.85rem;font-family:var(--font-mono);text-transform:uppercase;letter-spacing:0.3px;">{title}</div>', unsafe_allow_html=True)

    density = st.selectbox(
        "Density",
        options=density_options,
        index=1,
        key=f"{key}_density",
        label_visibility="collapsed",
    )
    result["density"] = density
    st.markdown("</div>", unsafe_allow_html=True)

    # Right group: actions
    st.markdown('<div class="t-table-toolbar-right">', unsafe_allow_html=True)

    col_vis, col_exp = st.columns(2)
    with col_vis:
        if st.button("👁 Columns", key=f"{key}_colvis", help="Toggle column visibility"):
            result["column_visibility_toggled"] = True

    with col_exp:
        if st.button("📥 Export CSV", key=f"{key}_export", help="Export table to CSV"):
            result["export_clicked"] = True
            if on_export:
                on_export()

    st.markdown("</div>", unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)

    return result


# ---------------------------------------------------------------------------
# MODAL / DIALOG
# ---------------------------------------------------------------------------

@contextmanager
def modal(title: str, key: str = "modal", open: bool = True):
    """
    Context manager for rendering a modal dialog.

    Usage:
        with modal("Edit Alert", key="edit_alert", open=st.session_state.show_modal):
            st.write("Modal content here")

    The modal closes when the user clicks the close button or clicks outside.
    Note: Streamlit doesn't support true modal dialogs natively, so this
    renders a fixed-position overlay. State management for open/close is
    handled by the caller via st.session_state.
    """
    modal_key = f"{key}_open"

    if open:
        st.markdown(
            f'<div class="t-modal-overlay" id="{modal_key}_overlay">'
            f'<div class="t-modal">'
            f'<div class="t-modal-header">'
            f'<span class="t-modal-title">{title}</span>'
            f'<button class="t-modal-close" onclick="document.getElementById(\'{modal_key}_overlay\').remove();">×</button>'
            f'</div>'
            f'<div class="t-modal-body">',
            unsafe_allow_html=True,
        )

    try:
        yield
    finally:
        if open:
            st.markdown(
                f'</div>'
                f'<div class="t-modal-footer">'
                f'<button class="t-btn t-btn-sec" onclick="document.getElementById(\'{modal_key}_overlay\').remove();">Close</button>'
                f'</div>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )


# ---------------------------------------------------------------------------
# KEYBOARD SHORTCUTS OVERLAY
# ---------------------------------------------------------------------------

def keyboard_shortcuts(shortcuts: List[Dict[str, str]], key: str = "shortcuts") -> None:
    """
    Render a keyboard shortcuts reference panel.

    Args:
        shortcuts: List of dicts with keys: key, desc, category
        key: Unique key for state management
    """
    open_key = f"{key}_open"

    if not st.session_state.get(open_key, False):
        # Render a small trigger button
        if st.button("⌨ Shortcuts", key=f"{key}_trigger", help="Show keyboard shortcuts"):
            st.session_state[open_key] = True
            st.rerun()
        return

    # Group shortcuts by category
    categories: Dict[str, List[Dict[str, str]]] = {}
    for sc in shortcuts:
        cat = sc.get("category", "General")
        categories.setdefault(cat, []).append(sc)

    st.markdown(
        f'<div class="t-shortcuts-overlay" id="{key}_overlay">'
        f'<div class="t-shortcuts-panel">'
        f'<div class="t-shortcuts-header">'
        f'<span class="t-shortcuts-title">Keyboard Shortcuts</span>'
        f'<button class="t-shortcuts-close" onclick="document.getElementById(\'{key}_overlay\').remove(); st.sessionState.{open_key}=false;">×</button>'
        f'</div>'
        f'<div class="t-shortcuts-grid">',
        unsafe_allow_html=True,
    )

    for cat, items in categories.items():
        st.markdown(f'<div class="t-shortcut-category">{cat}</div>', unsafe_allow_html=True)
        for sc in items:
            keys_html = ""
            for k in sc["key"].split("+"):
                keys_html += f'<span class="t-shortcut-key">{k.strip()}</span> '
            st.markdown(
                f'<div class="t-shortcut-item">'
                f'{keys_html}'
                f'<div class="t-shortcut-desc">{sc["desc"]}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    st.markdown(
        f'</div>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # Close button (Streamlit fallback)
    if st.button("Close Shortcuts", key=f"{key}_close"):
        st.session_state[open_key] = False
        st.rerun()


# ---------------------------------------------------------------------------
# SECTION HEADER
# ---------------------------------------------------------------------------

def section_header(title: str, icon: str = "", subtitle: Optional[str] = None,
                   key: Optional[str] = None) -> None:
    """
    Render a consistent section header with optional icon and subtitle.

    Args:
        title: Section title
        icon: Emoji or icon
        subtitle: Optional subtitle text
        key: Optional unique key
    """
    html = f'<div class="t-section" style="display:flex;align-items:center;gap:8px;">'
    if icon:
        html += f'<span style="font-size:1.1rem;">{icon}</span>'
    html += f'{title}</div>'
    if subtitle:
        html += f'<div style="font-size:0.75rem;color:var(--t-text);opacity:0.6;margin-top:2px;font-family:var(--font-mono);">{subtitle}</div>'
    st.markdown(html, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# STATUS INDICATOR
# ---------------------------------------------------------------------------

def status_indicator(healthy: bool, label: str = "System",
                     warm: bool = False, key: Optional[str] = None) -> None:
    """
    Render a status indicator with LED dot.

    Args:
        healthy: Whether the system is healthy
        label: Label text
        warm: Warning state (yellow)
        key: Optional unique key
    """
    led_class = "good" if healthy else ("warm" if warm else "bad")
    led_text = "online" if healthy else ("degraded" if warm else "offline")
    st.markdown(
        f'<div class="status-dot" style="display:flex;align-items:center;gap:6px;font-size:11.5px;">'
        f'<div class="status-led {led_class}"></div>'
        f'<span style="font-family:var(--font-mono);font-weight:600;">{label}</span>'
        f'<span style="color:var(--t-text);opacity:0.5;">{led_text}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# METRIC ROW
# ---------------------------------------------------------------------------

def metric_row(metrics: List[Dict[str, str]], cols: int = 4) -> None:
    """
    Render a row of metric cards.

    Args:
        metrics: List of dicts with keys: label, value, delta (optional), delta_color (optional)
        cols: Number of columns
    """
    import math
    rows = math.ceil(len(metrics) / cols)
    for r in range(rows):
        columns = st.columns(cols)
        for c in range(cols):
            idx = r * cols + c
            if idx >= len(metrics):
                break
            m = metrics[idx]
            with columns[c]:
                delta_html = ""
                if m.get("delta"):
                    dc = m.get("delta_color", "var(--t-text)")
                    delta_html = f'<div class="metric-delta" style="color:{dc}">{m["delta"]}</div>'
                st.markdown(
                    f'<div class="t-metric">'
                    f'<div class="t-metric-label">{m["label"]}</div>'
                    f'<div class="t-metric-body">'
                    f'<div class="t-metric-value">{m["value"]}</div>'
                    f'{delta_html}'
                    f'</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )


# ---------------------------------------------------------------------------
# WORKSPACE LAYOUT
# ---------------------------------------------------------------------------

@contextmanager
def workspace_panel(title: str, key: str = "panel", closable: bool = True,
                    collapsible: bool = True) -> Dict[str, bool]:
    """
    Context manager for a draggable-style workspace panel.

    Usage:
        state = {"collapsed": False, "closed": False}
        with workspace_panel("Alpha Signals", key="alpha_panel", state):
            st.write("Panel content")

    Returns a dict with keys: collapsed, closed
    """
    state_key = f"{key}_panel_state"
    if state_key not in st.session_state:
        st.session_state[state_key] = {"collapsed": False, "closed": False}

    state = st.session_state[state_key]

    if state["closed"]:
        yield state
        return

    # Panel header with controls
    cols = st.columns([1, 0.1, 0.1])
    with cols[0]:
        st.markdown(
            f'<div class="t-panel-handle">'
            f'<span class="drag-handle-icon">⠿</span>'
            f'<span class="t-panel-title">{title}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with cols[1]:
        if collapsible:
            collapse_label = "▼" if not state["collapsed"] else "▶"
            if st.button(collapse_label, key=f"{key}_collapse",
                         help="Collapse panel"):
                state["collapsed"] = not state["collapsed"]
                st.rerun()
    with cols[2]:
        if closable:
            if st.button("✕", key=f"{key}_close_panel",
                         help="Close panel"):
                state["closed"] = True
                st.rerun()

    if state["collapsed"]:
        yield state
        return

    # Panel body
    st.markdown('<div class="t-panel-body">', unsafe_allow_html=True)
    try:
        yield state
    finally:
        st.markdown('</div>', unsafe_allow_html=True)


def workspace_grid(panels_content: List[Callable], columns: int = 3) -> None:
    """
    Render panels in a responsive grid layout.

    Args:
        panels_content: List of callables that render panel content
        columns: Number of columns (1, 2, or 3)
    """
    col_specs = {1: [1], 2: [1, 1], 3: [1, 1, 1]}
    col_ratios = col_specs.get(columns, [1, 1, 1])

    for i in range(0, len(panels_content), columns):
        cols = st.columns(col_ratios[: min(columns, len(panels_content) - i)])
        for j, panel_fn in enumerate(panels_content[i:i + columns]):
            if j < len(cols):
                with cols[j]:
                    panel_fn()


# ---------------------------------------------------------------------------
# EMPTY STATE
# ---------------------------------------------------------------------------

def empty_state(message: str, subtext: Optional[str] = None,
                icon: str = "ℹ️", key: Optional[str] = None) -> None:
    """
    Render a centered empty state.

    Args:
        message: Main message
        subtext: Optional secondary text
        icon: Emoji icon
        key: Optional unique key
    """
    st.markdown(
        f"""
        <div class="empty-state">
            <div class="empty-icon">{icon}</div>
            <div class="empty-title">{message}</div>
            {f'<div class="empty-subtext">{subtext}</div>' if subtext else ''}
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# SKELETON LOADER
# ---------------------------------------------------------------------------

def skeleton_loader(lines: int = 3, label: str = "Loading...",
                    key: Optional[str] = None) -> None:
    """
    Render skeleton loading placeholders.

    Args:
        lines: Number of skeleton lines
        label: Loading label
        key: Optional unique key
    """
    st.markdown(
        f"""
        <div class="skeleton-loader">
            <div class="skeleton-label">{label}</div>
            {''.join(f'<div class="skeleton-line"></div>' for _ in range(lines))}
        </div>
        """,
        unsafe_allow_html=True,
    )
