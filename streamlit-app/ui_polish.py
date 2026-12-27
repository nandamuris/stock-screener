"""
UI Polish — Nandamuri Alpha Terminal
=====================================

Zero-dependency utility functions for common UI patterns:
- Loading skeletons (standardized across pages)
- Toast notifications (success/info/error)
- Help tooltips for key controls
- Banner patterns for major updates
- Theme-aware feedback colors
- Progressive disclosure helpers

All functions use only `streamlit`, `pandas`, and `plotly` — already in requirements.txt.
"""

from __future__ import annotations

import streamlit as _st
import pandas as _pd

# ---------------------------------------------------------------------------
# 1. Standardized loading skeletons
# ---------------------------------------------------------------------------

def skeleton_heading(text: str = "", num_lines: int = 3) -> None:
    """Display a heading skeleton (replaces plain text during data load)."""
    _st.markdown(
        f"""
        <div style="display:flex;align-items:center;margin-bottom:8px;">
            <div style="width:100%;height:1.2rem;background:var(--t-card);border:1px solid var(--t-border);border-radius:4px;margin-right:8px;"></div>
            <div style="width:28ch;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;height:1.2rem;background:var(--t-card);border:1px solid var(--t-border);border-radius:4px;"></div>
        </div>""",
        unsafe_allow_html=True,
    )
    if text:
        _st.caption(text)


def skeleton_table(columns: int = 3, rows: int = 5, height: str = "200px") -> None:
    """Display a table skeleton grid."""
    _st.markdown(
        f"""
        <div style="display:grid;grid-template-columns:repeat({columns}, 1fr);gap:8px;margin-bottom:8px;">
        {"".join(
            f'<div style="height:{height};background:var(--t-card);border:1px solid var(--t-border);border-radius:4px;"></div>'
            for _ in range(rows * columns)
        )}
        </div>""",
        unsafe_allow_html=True,
    )


def skeleton_chart(height: str = "200px") -> None:
    """Display a chart placeholder skeleton."""
    _st.markdown(
        f"""
        <div style="background:var(--t-card);border:1px solid var(--t-border);border-radius:4px;height:{height};display:flex;align-items:center;justify-content:center;">
            <span style="color:var(--t-text);opacity:0.4;">Chart placeholder</span>
        </div>""",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# 2. Toast notifications (zero-dependency; uses st.toast when available,
#    falls back to st.banner / st.success pattern)
# ---------------------------------------------------------------------------

_TOAST_COUNT = 0  # defensive; Streamlit manages its own toast queue


def toast_success(message: str, duration: int = 5) -> None:
    """Show a success toast / banner."""
    # Streamlit ≥ 1.28 has st.toast; fall back to st.banner for older versions
    try:
        _st.toast(message, icon="✅")
    except Exception:
        _st.banner(message, icon="✅")


def toast_info(message: str, duration: int = 5) -> None:
    """Show an info toast / banner."""
    try:
        _st.toast(message, icon="ℹ️")
    except Exception:
        _st.info(message)


def toast_error(message: str, duration: int = 5) -> None:
    """Show an error toast / banner."""
    try:
        _st.toast(message, icon="❌")
    except Exception:
        _st.error(message)


# ---------------------------------------------------------------------------
# 3. Help tooltips — wrap a st.selectbox / st.slider etc. with a tooltip
# ---------------------------------------------------------------------------

def selectbox_with_help(label: str, options: list, format_func=None,
                        help_text: str = "", key: str = None,
                        index: int = 0, **kwargs) -> any:
    """
    Render a st.selectbox with an inline help tooltip (ⓘ) beside the label.
    Clicking the tooltip opens a disclosure triangle with the help text.
    """
    # Simple approach: show help_text as caption below, with a small disclaimer
    _st.caption(f"💡 {help_text}" if help_text else "")
    return _st.selectbox(label, options, format_func=format_func, help=help_text, key=key, **kwargs)


def slider_with_help(label: str, min_value, max_value, value, step=None,
                     help_text: str = "", key: str = None, **kwargs) -> any:
    """Render a st.slider with help text displayed below."""
    _st.caption(f"💡 {help_text}" if help_text else "")
    return _st.slider(label, min_value, max_value, value, step=step, help=help_text, key=key, **kwargs)


# ---------------------------------------------------------------------------
# 4. Banner patterns for major updates
# ---------------------------------------------------------------------------

def banner_info(title: str, body: str, dismissible: bool = True) -> None:
    """Info banner for major updates (e.g., 'New data available')."""
    _st.info(f"**{title}**\n\n{body}")


def banner_warning(title: str, body: str, dismissible: bool = True) -> None:
    """Warning banner."""
    _st.warning(f"**{title}**\n\n{body}")


def banner_success(title: str, body: str, dismissible: bool = True) -> None:
    """Success banner."""
    _st.success(f"**{title}**\n\n{body}")


# ---------------------------------------------------------------------------
# 5. Theme-aware feedback colors
# ---------------------------------------------------------------------------

def success_color() -> str:
    """Return the theme-appropriate success color hex."""
    # Streamlit stores theme in session_state; fall back to green
    if _st.session_state.get("theme") == "light":
        return "#1a7f37"
    return "#3fb950"


def warning_color() -> str:
    """Return the theme-appropriate warning color hex."""
    if _st.session_state.get("theme") == "light":
        return "#9a6700"
    return "#dbab09"


def error_color() -> str:
    """Return the theme-appropriate error color hex."""
    if _st.session_state.get("theme") == "light":
        return "#cf222e"
    return "#f85149"


# ---------------------------------------------------------------------------
# 6. Progressive disclosure helper
# ---------------------------------------------------------------------------

def disclosure_toggle(label: str, target_key: str, default: bool = False,
                      show_text: str = "Show", hide_text: str = "Hide") -> bool:
    """
    Render a Show/Hide toggle that stores its state in st.session_state[target_key].
    Returns the current visible state.
    """
    if target_key not in _st.session_state:
        _st.session_state[target_key] = default

    # Use an expander as the toggle mechanism
    with _st.expander(f"{show_text} {label}", expanded=_st.session_state[target_key]):
        _st.session_state[target_key] = True
        # Content would be rendered here by the caller after this function
        # But we return the state so the caller can conditionally render
        return _st.session_state[target_key]

    # If collapsed, still return the stored state
    return _st.session_state[target_key]


# ---------------------------------------------------------------------------
# 7. Compact divider — half the vertical space of st.divider()
# ---------------------------------------------------------------------------

def divider_light() -> None:
    """Lightweight divider (½ the visual weight of st.divider())."""
    _st.markdown("<hr style='margin: 0.5rem 0; border: 0; border-top: 1px solid var(--t-border);'>",
                 unsafe_allow_html=True)


def divider_heavy() -> None:
    """Standard divider (same as st.divider())."""
    _st.divider()


# ---------------------------------------------------------------------------
# 8. Copy-to-clipboard helper (uses prompt, no JS required)
# ---------------------------------------------------------------------------

def copy_prompt(text: str, label: str = "Copy") -> None:
    """
    Show a clickable prompt that the user can copy.
    In Streamlit, we render the text with a note; the user manually copies.
    No JS required — just a clear copy target.
    """
    _st.caption(f"📋 {label}: `{text}`  *(select and copy)*")


# ---------------------------------------------------------------------------
# 8. Keyboard shortcuts helper (sidebar persistent)
# ---------------------------------------------------------------------------

def render_keyboard_shortcuts() -> None:
    """Render a persistent keyboard shortcuts box in the sidebar."""
    _st.divider()
    _st.markdown("#### ⌘ Keyboard Shortcuts")
    shortcuts = [
        ("⌘K", "Open Command Palette"),
        ("⌘F", "Focus Search"),
        ("⌘T", "Switch Tab"),
        ("⌘R", "Refresh Data"),
        ("⌘/", "Toggle Help"),
    ]
    for keys, desc in shortcuts:
        _st.markdown(f"`{keys}` — {desc}")


# ---------------------------------------------------------------------------
# 9. Section starter — consistent spacing + heading
# ---------------------------------------------------------------------------

def section_start(title: str, description: str = "") -> None:
    """
    Consistent section opener: heavy divider + title + optional description.
    Use at the start of each major dashboard tab/section.
    """
    divider_heavy()
    _st.markdown(f"### {title}")
    if description:
        _st.caption(description)
    divider_light()


# ---------------------------------------------------------------------------
# 10. Footer credit (optional)
# ---------------------------------------------------------------------------

def footer_credit(app_name: str = "Stock Screener", version: str = "2.0") -> None:
    """Render a minimal footer in the sidebar or sidebar footer area."""
    _st.sidebar.caption(f"{app_name} v{version}")


# ---------------------------------------------------------------------------
# End of ui_polish module
# ---------------------------------------------------------------------------
