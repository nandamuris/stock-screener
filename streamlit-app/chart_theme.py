"""
Chart Theme — Consistent Plotly theming across the dashboard.

Ensures all charts use the same colors, fonts, grid styling, and layout
so the dashboard feels cohesive and professional.
"""

from typing import Dict, Any, Optional
import plotly.graph_objects as go


# ---------------------------------------------------------------------------
# Theme color palette (synced with assets/style.css)
# ---------------------------------------------------------------------------

CHART_THEMES: Dict[str, Dict[str, Any]] = {
    "dark": {
        "template": "plotly_dark",
        "bg": "#0B0E14",
        "card": "#151B26",
        "paper": "#151B26",
        "plot": "#151B26",
        "text": "#E5E7EB",
        "grid": "#2A3340",
        "font": "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
        "mono": "'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace",
        "green": "#3FB950",
        "red": "#F85149",
        "blue": "#539BF5",
        "yellow": "#DBAB09",
        "purple": "#A371F7",
        "cyan": "#39C5CF",
    },
    "light": {
        "template": "plotly_white",
        "bg": "#FAFBFC",
        "card": "#F7F9FC",
        "paper": "#F7F9FC",
        "plot": "#FFFFFF",
        "text": "#24292F",
        "grid": "#E1E4E8",
        "font": "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
        "mono": "'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace",
        "green": "#1A7F37",
        "red": "#CF222E",
        "blue": "#0969DA",
        "yellow": "#9A6700",
        "purple": "#8250DF",
        "cyan": "#0694A2",
    },
}


def get_theme(name: str = "dark") -> Dict[str, Any]:
    """Return the chart theme dict for the given name."""
    return CHART_THEMES.get(name, CHART_THEMES["dark"])


def apply_theme(fig: go.Figure, theme_name: str = "dark",
                height: Optional[int] = None,
                margin: Optional[Dict[str, int]] = None,
                show_legend: bool = True,
                font_size: int = 11) -> go.Figure:
    """
    Apply consistent theme styling to a Plotly figure.

    Args:
        fig: Plotly figure to style
        theme_name: 'dark' or 'light'
        height: Height in pixels
        margin: Dict with l, r, t, b margins
        show_legend: Whether to show the legend
        font_size: Base font size

    Returns:
        The styled figure
    """
    t = get_theme(theme_name)

    default_margin = dict(l=4, r=4, t=24, b=4)
    if margin:
        default_margin.update(margin)

    fig.update_layout(
        template=t["template"],
        height=height,
        margin=default_margin,
        paper_bgcolor=t["paper"],
        plot_bgcolor=t["plot"],
        font=dict(
            family=t["font"],
            size=font_size,
            color=t["text"],
        ),
        legend=dict(
            bgcolor="rgba(0,0,0,0)",
            bordercolor=t["grid"],
            borderwidth=0.5,
            font=dict(size=10, color=t["text"]),
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
        ) if show_legend else dict(visible=False),
        xaxis=dict(
            gridcolor=t["grid"],
            gridwidth=0.5,
            zerolinecolor=t["grid"],
            zerolinewidth=0.5,
            tickfont=dict(size=10, color=t["text"]),
            title=dict(font=dict(size=11, color=t["text"])),
        ),
        yaxis=dict(
            gridcolor=t["grid"],
            gridwidth=0.5,
            zerolinecolor=t["grid"],
            zerolinewidth=0.5,
            tickfont=dict(size=10, color=t["text"]),
            title=dict(font=dict(size=11, color=t["text"])),
        ),
        hoverlabel=dict(
            bgcolor=t["card"],
            bordercolor=t["grid"],
            font=dict(family=t["mono"], size=11, color=t["text"]),
        ),
    )

    return fig


def candlestick_colors(theme_name: str = "dark") -> Dict[str, str]:
    """Return up/down colors for candlestick charts."""
    t = get_theme(theme_name)
    return {
        "up": t["green"],
        "down": t["red"],
    }


def sequential_colors(theme_name: str = "dark", n: int = 5) -> list:
    """Return a sequential color palette for the theme."""
    t = get_theme(theme_name)
    base = [t["blue"], t["cyan"], t["green"], t["yellow"], t["purple"]]
    return base[:n]


def diverging_colors(theme_name: str = "dark") -> Dict[str, str]:
    """Return diverging colors (positive/negative) for the theme."""
    t = get_theme(theme_name)
    return {
        "positive": t["green"],
        "negative": t["red"],
        "neutral": t["yellow"],
    }


# ---------------------------------------------------------------------------
# Quick chart builders
# ---------------------------------------------------------------------------

def make_candlestick(fig: go.Figure, hist, row: Optional[int] = None,
                     col: Optional[int] = None, name: str = "Price",
                     theme_name: str = "dark") -> go.Figure:
    """Add a themed candlestick trace to a figure."""
    colors = candlestick_colors(theme_name)
    fig.add_trace(go.Candlestick(
        x=hist.index,
        open=hist["Open"],
        high=hist["High"],
        low=hist["Low"],
        close=hist["Close"],
        name=name,
        increasing_line_color=colors["up"],
        decreasing_line_color=colors["down"],
        increasing_fillcolor=colors["up"],
        decreasing_fillcolor=colors["down"],
    ), row=row, col=col)
    return fig


def make_line(fig: go.Figure, x, y, name: str = "Series",
              color: Optional[str] = None, theme_name: str = "dark",
              row: Optional[int] = None, col: Optional[int] = None,
              width: int = 2) -> go.Figure:
    """Add a themed line trace to a figure."""
    t = get_theme(theme_name)
    if color is None:
        color = t["blue"]
    fig.add_trace(go.Scatter(
        x=x, y=y, mode="lines", name=name,
        line=dict(color=color, width=width),
    ), row=row, col=col)
    return fig


def make_bar(fig: go.Figure, x, y, name: str = "Series",
             color: Optional[str] = None, theme_name: str = "dark",
             row: Optional[int] = None, col: Optional[int] = None,
             orientation: str = "v") -> go.Figure:
    """Add a themed bar trace to a figure."""
    t = get_theme(theme_name)
    if color is None:
        color = t["blue"]
    fig.add_trace(go.Bar(
        x=x, y=y, name=name,
        marker_color=color,
        orientation=orientation,
    ), row=row, col=col)
    return fig
