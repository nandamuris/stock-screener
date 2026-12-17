"""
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
