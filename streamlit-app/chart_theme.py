"""
Chart Theme — Consistent Plotly theming with linked crosshair sync.

Ensures all charts use the same colors, fonts, grid styling, and layout
so the dashboard feels cohesive and professional.  Adds:

* Unified theme tokens pulled from design_system.py (--ds-*)
* Crosshair synchronization across subplots (shared x-axis hover)
* Linked chart helpers so hovering one chart highlights the same x-point
  on sibling charts in the same row/group.
"""

from __future__ import annotations

from typing import Dict, Any, Optional, List, Tuple
import plotly.graph_objects as go

# ---------------------------------------------------------------------------
# Theme palette — mirrors design_system.py DARK_THEME / LIGHT_THEME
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


# ---------------------------------------------------------------------------
# Linked crosshair / hover sync
# ---------------------------------------------------------------------------
def enable_crosshair_sync(
    fig: go.Figure,
    group_id: str = "default",
    shared_x: bool = True,
    shared_y: bool = False,
    hovermode: str = "x unified",
    spikemode: str = "across",
    spike_thickness: int = 1,
    spike_color: str = "rgba(128, 128, 128, 0.35)",
) -> go.Figure:
    """
    Enable crosshair / hover synchronization on a Plotly figure.

    When multiple charts in the same page share the same ``group_id``,
    hovering on one chart will project a vertical line through all charts
    at the same x-position (shared x-axis).

    Args:
        fig: Plotly figure to configure
        group_id: Identifier for the sync group — charts with the same id
                  stay in sync
        shared_x: Link x-axes so hover projects vertically across charts
        shared_y: Link y-axes so hover projects horizontally across charts
        hovermode: Plotly hovermode ('x unified', 'x', 'closest')
        spikemode: Where to draw spikes ('across', 'toaxis', or False)
        spike_thickness: Line thickness of the crosshair spike
        spike_color: RGBA color of the crosshair spike

    Returns:
        The configured figure
    """
    # Shared axes configuration — multiple figures with the same
    # matches/overlay settings will sync via Plotly's linked views.
    xaxis_update: Dict[str, Any] = {}
    yaxis_update: Dict[str, Any] = {}

    if shared_x:
        xaxis_update.update({
            "matches": f"x{group_id}" if group_id != "default" else "x",
            "spikemode": spikemode,
            "spikethickness": spike_thickness,
            "spikecolor": spike_color,
            "spikethickness": spike_thickness,
        })
    if shared_y:
        yaxis_update.update({
            "matches": f"y{group_id}" if group_id != "default" else "y",
            "spikemode": spikemode,
            "spikethickness": spike_thickness,
            "spikecolor": spike_color,
        })

    fig.update_layout(
        hovermode=hovermode,
        hoverdistance=2,
        spikedistance=2,
    )

    fig.update_xaxes(**xaxis_update)
    fig.update_yaxes(**yaxis_update)

    return fig


def apply_theme(
    fig: go.Figure,
    theme_name: str = "dark",
    height: Optional[int] = None,
    margin: Optional[Dict[str, int]] = None,
    show_legend: bool = True,
    font_size: int = 11,
    enable_sync: bool = False,
    sync_group: str = "default",
    shared_x: bool = True,
    shared_y: bool = False,
) -> go.Figure:
    """
    Apply consistent theme styling to a Plotly figure.

    Args:
        fig: Plotly figure to style
        theme_name: 'dark' or 'light'
        height: Height in pixels
        margin: Dict with l, r, t, b margins
        show_legend: Whether to show the legend
        font_size: Base font size
        enable_sync: Enable crosshair / hover sync (shared axes)
        sync_group: Sync group identifier (charts with same group link)
        shared_x: Link x-axes for crosshair sync
        shared_y: Link y-axes for crosshair sync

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

    if enable_sync:
        enable_crosshair_sync(
            fig,
            group_id=sync_group,
            shared_x=shared_x,
            shared_y=shared_y,
            spike_color=f"rgba(128, 128, 128, 0.35)",
        )

    return fig


def candlestick_colors(theme_name: str = "dark") -> Dict[str, str]:
    """Return up/down colors for candlestick charts."""
    t = get_theme(theme_name)
    return {
        "up": t["green"],
        "down": t["red"],
    }


def sequential_colors(theme_name: str = "dark", n: int = 5) -> List[str]:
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

def make_candlestick(
    fig: go.Figure,
    hist,
    row: Optional[int] = None,
    col: Optional[int] = None,
    name: str = "Price",
    theme_name: str = "dark",
) -> go.Figure:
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


def make_line(
    fig: go.Figure,
    x,
    y,
    name: str = "Series",
    color: Optional[str] = None,
    theme_name: str = "dark",
    row: Optional[int] = None,
    col: Optional[int] = None,
    width: int = 2,
) -> go.Figure:
    """Add a themed line trace to a figure."""
    t = get_theme(theme_name)
    if color is None:
        color = t["blue"]
    fig.add_trace(go.Scatter(
        x=x, y=y, mode="lines", name=name,
        line=dict(color=color, width=width),
    ), row=row, col=col)
    return fig


def make_bar(
    fig: go.Figure,
    x,
    y,
    name: str = "Series",
    color: Optional[str] = None,
    theme_name: str = "dark",
    row: Optional[int] = None,
    col: Optional[int] = None,
    orientation: str = "v",
) -> go.Figure:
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


def make_subplot_sync(
    rows: int,
    cols: int,
    shared_xaxes: bool = True,
    shared_yaxes: bool = False,
    vertical_spacing: float = 0.02,
    horizontal_spacing: float = 0.05,
    subplot_titles: Optional[List[str]] = None,
) -> go.Figure:
    """
    Create a subplot figure with linked crosshair sync enabled by default.

    All subplots share the same x-axis group so hovering projects a
    vertical line through every panel — essential for day-trading charts
    where price, volume, and indicators must stay aligned.

    Args:
        rows: Number of subplot rows
        cols: Number of subplot columns
        shared_xaxes: Share x-axis across all subplots
        shared_yaxes: Share y-axis across all subplots
        vertical_spacing: Spacing between rows
        horizontal_spacing: Spacing between columns
        subplot_titles: Optional titles per subplot

    Returns:
        A go.Figure with make_subplots already configured
    """
    from plotly.subplots import make_subplots

    fig = make_subplots(
        rows=rows,
        cols=cols,
        shared_xaxes=shared_xaxes,
        shared_yaxes=shared_yaxes,
        vertical_spacing=vertical_spacing,
        horizontal_spacing=horizontal_spacing,
        subplot_titles=subplot_titles,
    )

    # Enable crosshair sync on all subplots by default
    fig = enable_crosshair_sync(fig, shared_x=shared_xaxes, shared_y=shared_yaxes)

    return fig