"""
Chart Drawing & Tools — Trend lines, Fibonacci, channels, measure tool.
=============================================================================
Provides drawing tools overlay on Plotly charts. Uses Plotly's built-in
shapes and annotations for persistence.

Usage:
    from chart_drawing_tools import DrawingTools, render_drawing_toolbar
    tools = DrawingTools()
    render_drawing_toolbar(tools)
    fig = tools.apply_to_figure(fig)
"""

from __future__ import annotations

import streamlit as st
import plotly.graph_objects as go
import json
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path

_DRAWINGS_FILE = Path("data/drawings.json")


class DrawingTools:
    """Manage chart drawings (trend lines, Fibonacci, channels, etc.)."""

    def __init__(self):
        self.drawings: List[Dict[str, Any]] = self._load()

    def _load(self) -> List[Dict[str, Any]]:
        if _DRAWINGS_FILE.exists():
            try:
                return json.loads(_DRAWINGS_FILE.read_text())
            except Exception:
                return []
        return []

    def _save(self) -> None:
        _DRAWINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        _DRAWINGS_FILE.write_text(json.dumps(self.drawings, indent=2, default=str))

    def add_trend_line(self, x0: str, y0: float, x1: str, y1: float,
                       color: str = "#539BF5", width: int = 2) -> None:
        self.drawings.append({
            "type": "trend_line", "x0": x0, "y0": y0, "x1": x1, "y1": y1,
            "color": color, "width": width,
        })
        self._save()

    def add_fibonacci(self, x0: str, y0: float, x1: str, y1: float) -> None:
        levels = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0]
        self.drawings.append({
            "type": "fibonacci", "x0": x0, "y0": y0, "x1": x1, "y1": y1,
            "levels": levels, "color": "#DBAB09",
        })
        self._save()

    def add_horizontal_line(self, y: float, color: str = "#8B949E",
                            dash: str = "dash") -> None:
        self.drawings.append({
            "type": "hline", "y": y, "color": color, "dash": dash,
        })
        self._save()

    def add_rectangle(self, x0: str, y0: float, x1: str, y1: float,
                      color: str = "rgba(83,155,245,0.1)") -> None:
        self.drawings.append({
            "type": "rectangle", "x0": x0, "y0": y0, "x1": x1, "y1": y1,
            "color": color,
        })
        self._save()

    def clear_all(self) -> None:
        self.drawings = []
        self._save()

    def apply_to_figure(self, fig: go.Figure) -> go.Figure:
        """Apply all drawings to a Plotly figure."""
        for d in self.drawings:
            if d["type"] == "trend_line":
                fig.add_shape(type="line", x0=d["x0"], y0=d["y0"],
                              x1=d["x1"], y1=d["y1"],
                              line=dict(color=d["color"], width=d["width"]))
            elif d["type"] == "hline":
                fig.add_hline(y=d["y"], line_dash=d["dash"],
                              line_color=d["color"])
            elif d["type"] == "rectangle":
                fig.add_shape(type="rect", x0=d["x0"], y0=d["y0"],
                              x1=d["x1"], y1=d["y1"],
                              fillcolor=d["color"], line=dict(width=0))
            elif d["type"] == "fibonacci":
                y_range = d["y1"] - d["y0"]
                for level in d["levels"]:
                    y = d["y0"] + y_range * level
                    fig.add_hline(y=y, line_dash="dot", line_color=d["color"],
                                  annotation_text=f"{level:.3f}")
        return fig


def render_drawing_toolbar(tools: DrawingTools) -> None:
    """Render a drawing tools toolbar."""
    st.markdown("#### 🎨 Drawing Tools")
    cols = st.columns(6)
    with cols[0]:
        if st.button("📏 Trend Line", key="draw_trend"):
            st.session_state["drawing_mode"] = "trend_line"
    with cols[1]:
        if st.button("📐 Fibonacci", key="draw_fib"):
            st.session_state["drawing_mode"] = "fibonacci"
    with cols[2]:
        if st.button("➖ H-Line", key="draw_hline"):
            st.session_state["drawing_mode"] = "hline"
    with cols[3]:
        if st.button("⬜ Rectangle", key="draw_rect"):
            st.session_state["drawing_mode"] = "rectangle"
    with cols[4]:
        if st.button("🗑️ Clear All", key="draw_clear"):
            tools.clear_all()
            st.rerun()
    with cols[5]:
        mode = st.session_state.get("drawing_mode", "none")
        st.caption(f"Mode: {mode}")


def render_measure_tool(df: pd.DataFrame) -> None:
    """Render a measure tool for price/time distance."""
    st.markdown("#### 📏 Measure Tool")
    if df is None or df.empty:
        st.warning("No data for measure tool")
        return
    col1, col2 = st.columns(2)
    with col1:
        start_idx = st.number_input("Start bar", min_value=0, max_value=len(df)-1, value=0)
    with col2:
        end_idx = st.number_input("End bar", min_value=0, max_value=len(df)-1, value=min(10, len(df)-1))

    if start_idx < end_idx:
        start_price = float(df["Close"].iloc[start_idx])
        end_price = float(df["Close"].iloc[end_idx])
        price_change = end_price - start_price
        pct_change = (price_change / start_price) * 100
        bars = end_idx - start_idx

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Price Change", f"${price_change:+.2f}")
        with col2:
            st.metric("% Change", f"{pct_change:+.2f}%")
        with col3:
            st.metric("Bars", str(bars))


def render_chart_template_manager() -> None:
    """Manage saved chart templates (indicator sets)."""
    st.markdown("#### 📋 Chart Templates")
    if "chart_templates" not in st.session_state:
        st.session_state["chart_templates"] = {}

    templates = st.session_state["chart_templates"]
    if templates:
        for name, config in templates.items():
            st.caption(f"• {name}: {config.get('indicators', [])}")

    new_name = st.text_input("Template name", key="new_template_name")
    new_indicators = st.multiselect("Indicators", ["SMA20", "SMA50", "EMA9", "RSI", "MACD", "BB", "VWAP"],
                                    key="new_template_indicators")
    if st.button("Save Template") and new_name:
        templates[new_name] = {"indicators": new_indicators}
        st.success(f"Saved template: {new_name}")
        st.rerun()
