"""
Chart Drawing Tools — Trend lines, Fibonacci retracements, and annotations.

Provides Plotly helper functions for adding technical drawing overlays
to financial charts.
"""

from typing import Dict, Any, List, Optional, Tuple
import plotly.graph_objects as go
from datetime import datetime


def add_trendline(
    fig: go.Figure,
    p1: Tuple[Any, float],
    p2: Tuple[Any, float],
    color: str = "#539BF5",
    width: int = 2,
    dash: str = "solid",
    name: str = "Trendline",
    row: Optional[int] = None,
    col: Optional[int] = None,
) -> go.Figure:
    """
    Add a trendline connecting two points (x, y) to a Plotly chart.

    Args:
        fig: Plotly figure
        p1: (x1, y1) start point
        p2: (x2, y2) end point
        color: Line color
        width: Line width
        dash: 'solid', 'dash', 'dot', etc.
        name: Trace name
    """
    fig.add_trace(go.Scatter(
        x=[p1[0], p2[0]],
        y=[p1[1], p2[1]],
        mode="lines",
        name=name,
        line=dict(color=color, width=width, dash=dash),
        showlegend=False,
    ), row=row, col=col)
    return fig


def add_horizontal_line(
    fig: go.Figure,
    y: float,
    color: str = "#DBAB09",
    width: int = 1.5,
    dash: str = "dash",
    text: str = "",
    row: Optional[int] = None,
    col: Optional[int] = None,
) -> go.Figure:
    """Add a horizontal support/resistance line with optional label."""
    fig.add_hline(
        y=y,
        line_color=color,
        line_width=width,
        line_dash=dash,
        annotation_text=text,
        annotation_position="top right",
        annotation_font=dict(size=10, color=color),
        row=row,
        col=col,
    )
    return fig


def add_fibonacci_retracement(
    fig: go.Figure,
    high_price: float,
    low_price: float,
    x_start: Any,
    x_end: Any,
    row: Optional[int] = None,
    col: Optional[int] = None,
) -> go.Figure:
    """
    Add Fibonacci retracement levels (0.236, 0.382, 0.5, 0.618, 0.786)
    between a high and low price.
    """
    diff = high_price - low_price
    levels = [
        (0.0, "#F85149", "0% (High)"),
        (0.236, "#DBAB09", "23.6%"),
        (0.382, "#539BF5", "38.2%"),
        (0.5, "#39C5CF", "50.0%"),
        (0.618, "#3FB950", "61.8% (Golden)"),
        (0.786, "#A371F7", "78.6%"),
        (1.0, "#F85149", "100% (Low)"),
    ]

    for ratio, color, label in levels:
        price = high_price - (diff * ratio)
        fig.add_shape(
            type="line",
            x0=x_start,
            y0=price,
            x1=x_end,
            y1=price,
            line=dict(color=color, width=1, dash="dot"),
            row=row,
            col=col,
        )
        fig.add_annotation(
            x=x_end,
            y=price,
            text=f" {label}: ${price:,.2f}",
            showarrow=False,
            xanchor="left",
            font=dict(size=9, color=color),
            row=row,
            col=col,
        )

    return fig


def add_annotation(
    fig: go.Figure,
    x: Any,
    y: float,
    text: str,
    color: str = "#F9FAFB",
    bgcolor: str = "#151B26",
    row: Optional[int] = None,
    col: Optional[int] = None,
) -> go.Figure:
    """Add a custom annotation callout box on the chart."""
    fig.add_annotation(
        x=x,
        y=y,
        text=text,
        showarrow=True,
        arrowhead=2,
        arrowsize=1,
        arrowwidth=2,
        arrowcolor=color,
        font=dict(size=10, color=color),
        bgcolor=bgcolor,
        bordercolor=color,
        borderwidth=1,
        borderpad=4,
        row=row,
        col=col,
    )
    return fig


def render_chart_drawing_toolbar(key: str = "chart_tools") -> Dict[str, Any]:
    """
    Render a toolbar for chart drawing tools (trendline, horizontal line, Fibonacci).

    Returns user selection dict.
    """
    st.markdown("""
    <div style="display:flex;align-items:center;gap:8px;padding:6px 12px;
                background:var(--t-header);border:0.5px solid var(--t-border);
                border-radius:8px;margin-bottom:8px;">
        <span style="font-size:0.75rem;font-weight:600;font-family:var(--font-mono);color:var(--t-bright);">
            DRAWING TOOLS:
        </span>
    </div>
    """, unsafe_allow_html=True)

    tools = ["None", "Trendline", "Horizontal S/R", "Fibonacci Retracement", "Annotation"]
    selected_tool = st.selectbox(
        "Active Tool",
        options=tools,
        key=f"{key}_selected_tool",
        label_visibility="collapsed",
    )

    return {"tool": selected_tool}
