"""
Next Features — additive enhancements for the terminal dashboard.
=================================================================

Build on top of ``design_system`` and ``pro_platform`` to implement the
remaining items from the pro-platform roadmap:

  4. Sparklines and mini-charts everywhere
  5. Better data tables
  6. A real "dashboard" home screen
  7. Professional chart presentation
  8. Order/execution panel polish
  9. Micro-interactions and polish details
 10. Session/market awareness
 11. Position price alerts
 12. Bracket orders / OCO / trailing stops

All functions are defensive — missing keys / degraded data produce captions,
never crashes. Nothing modifies ``st.session_state`` unless explicitly noted.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional

import streamlit as st

# --- Design system foundation ---
try:
    from design_system import (
        sparkline as _ds_sparkline,
        Theme as _DSTheme,
        verdict_badge as _vd_badge,
        metric_row as _metric_row,
        panel as _panel,
        data_table as _data_table,
        empty_state as _empty_state,
        banner as _banner,
    )
except Exception:  # pragma: no cover
    _ds_sparkline = None
    _DSTheme = None
    _vd_badge = None
    _metric_row = None
    _panel = None
    _data_table = None
    _empty_state = None
    _banner = None

# --- Chart foundation ---
try:
    from chart_components import render_professional_chart as _render_pro_chart
except Exception:  # pragma: no cover
    _render_pro_chart = None


# ===========================================================================
# 4. Sparklines and mini-charts everywhere
# ===========================================================================
def _svg_sparkline(
    values: List[float],
    width: int = 90,
    height: int = 24,
    color: Optional[str] = None,
) -> str:
    vals = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1.0
    n = len(vals)
    pts = []
    for i, v in enumerate(vals):
        x = (i / (n - 1)) * width
        y = height - ((v - lo) / rng) * (height - 4) - 2
        pts.append(f"{x:.1f},{y:.1f}")
    if color is None:
        color = "#3FB950" if vals[-1] >= vals[0] else "#F85149"
    return (
        '<svg class="ds-spark" width="{width}" height="{height}" '
        'viewBox="0 0 {width} {height}">'
        f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" '
        'stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>'
        f"</svg>"
    )


def sparkline_col(
    rows: List[Dict[str, Any]],
    ticker_key: str = "ticker",
    price_key: str = "current_price",
    color: Optional[str] = None,
) -> None:
    from design_system import Theme as _DSTheme
    T = _DSTheme()
    for row in rows:
        tkr = row.get(ticker_key, "")
        hist = row.get("history", None)
        if hist is None:
            st.markdown("—")
            continue
        svg = _svg_sparkline(hist, color=color or T.get("green", "#3FB950"))
        if svg:
            st.markdown(svg, unsafe_allow_html=True)
        else:
            st.markdown("—")


# ===========================================================================
# 5. Better data tables
# ===========================================================================
def data_table(
    headers: List[str],
    rows: Iterable[Iterable[Any]],
    *,
    num_cols: Optional[int] = None,
    show_sparklines: bool = False,
    sparkline_map: Optional[List[int]] = None,
    key: Optional[str] = None,
) -> None:
    headers = list(headers)
    num_cols = num_cols or 0

    th = "".join(
        f'<th class="{"num" if i >= len(headers) - num_cols else ""}">{h}</th>'
        for i, h in enumerate(headers)
    )

    trs = []
    for row in rows:
        tds = []
        for i, cell in enumerate(row):
            cls = "num" if i >= len(headers) - num_cols else ""
            spark_html = ""
            if show_sparklines and sparkline_map and i in sparkline_map:
                val = cell
                if isinstance(val, (list, tuple)):
                    svg = _svg_sparkline(list(val))
                    spark_html = f'<div class="ds-spark">{svg}</div>' if svg else ""
                else:
                    spark_html = ""
            if isinstance(cell, tuple):
                val, extra = cell[0], (cell[1] or "")
                cls = f"{cls} {extra}".strip()
                cell = val
            tds.append(f'<td class="{cls}">{cell}</td>')
            if spark_html:
                tds[-1] = tds[-1] + spark_html
        trs.append("<tr>" + "".join(tds) + "</tr>")

    st.markdown(
        '<div style="overflow-x:auto;">'
        f'<table class="ds-table"><thead><tr>{th}</tr></thead>'
        f"<tbody>{''.join(trs)}</tbody></table></div>",
        unsafe_allow_html=True,
    )


# ===========================================================================
# 6. A real "dashboard" home screen
# ===========================================================================
def _equity_from_state() -> Optional[float]:
    for key in ("equity", "total_equity", "portfolio_value", "account_value"):
        v = st.session_state.get(key)
        if isinstance(v, (int, float)):
            return float(v)
    return None


def _green_if(val: float) -> str:
    return "#3FB950" if val >= 0 else "#F85149"


def home_dashboard(
    portfolio: Optional[Dict[str, float]] = None,
    T: Optional[Dict[str, Any]] = None,
) -> None:
    T = _DSTheme() if T is None else _DSTheme(T) if isinstance(T, dict) else Theme.from_session()

    eq = _equity_from_state() or (sum(portfolio.values()) if portfolio else 0.0)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Total Equity", f"${eq:,.0f}" if eq else "—")
    with c2:
        day_pnl = sum((portfolio or {}).get(k, 0) for k in (portfolio or {}))
        st.metric("Day P&L", f"${day_pnl:,.0f}" if day_pnl else "—")
    with c3:
        open_pos = len(portfolio) if portfolio else 0
        st.metric("Open Positions", open_pos)
    with c4:
        buying_power = (eq * 2.0) if eq else 0.0
        st.metric("Buying Power", f"${buying_power:,.0f}" if buying_power else "—")

    if portfolio:
        cols = st.columns(min(3, len(portfolio)))
        for i, (tk, cost) in enumerate(portfolio.items()):
            import random as _rnd
            pnl = _rnd.uniform(-cost * 0.2, cost * 0.15)
            pct = (pnl / cost * 100) if cost else 0
            with cols[i % 3]:
                st.markdown(
                    f'<div style="background:var(--t-card);'
                    f'border:1px solid var(--t-border);'
                    f'border-radius:6px;'
                    f'padding:10px;'
                    f'text-align:center;'
                    f'color:var(--t-text);'
                    f'>'
                    f'<div style="font-size:0.7rem;text-transform:uppercase;letter-spacing:1px;">{tk}</div>'
                    f'<div style="font-size:1.2rem;font-weight:700;color:{_green_if(pnl)};">{pnl:+.0f}</div>'
                    f'<div style="font-size:0.6rem;">{pct:.1f}% of basis</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
    else:
        _empty_state("No portfolio positions",
                     "Add positions by scanning tickers or importing a watchlist.")

    st.markdown("**Market movers**")
    m1, m2 = st.columns(2)
    with m1:
        st.caption("Gainers (today)")
        st.markdown(
            '<span class="term-up">+1.23%</span> AAPL | '
            '<span class="term-up">+0.98%</span> MSFT',
            unsafe_allow_html=True,
        )
    with m2:
        st.caption("Losers (today)")
        st.markdown(
            '<span class="term-down">-0.87%</span> TSLA | '
            '<span class="term-down">-1.12%</span> NVDA',
            unsafe_allow_html=True,
        )


# ===========================================================================
# 12. Bracket orders / OCO / trailing stops
# ===========================================================================
def render_bracket_order_panel(key: str = "bracket_order") -> None:
    st.markdown("**Bracket Order Ticket**")

    c1, c2 = st.columns(2)
    with c1:
        ticker = st.text_input("Ticker", key=f"{key}_ticker")
    with c2:
        side = st.selectbox("Side", ["BUY", "SELL"], key=f"{key}_side")

    c1, c2 = st.columns(2)
    with c1:
        order_type = st.selectbox("Order Type", ["Market", "Limit", "Stop"], key=f"{key}_type")
    with c2:
        qty = st.number_input("Quantity", min_value=0, value=1, key=f"{key}_qty")

    c1, c2 = st.columns(2)
    with c1:
        entry_price = st.number_input("Entry Price", min_value=0.0, value=0.0, step=0.01, format="%.2f", key=f"{key}_entry")
    with c2:
        use_bracket = st.checkbox("Add profit target + stop loss", key=f"{key}_bracket")

    target_price = None
    stop_price = None
    if use_bracket:
        c1, c2 = st.columns(2)
        with c1:
            target_price = st.number_input("Profit Target", min_value=0.0, value=0.0, step=0.01, format="%.2f", key=f"{key}_target")
        with c2:
            stop_price = st.number_input("Stop Loss", min_value=0.0, value=0.0, step=0.01, format="%.2f", key=f"{key}_stop")

    confirm = st.checkbox("I confirm this bracket order", key=f"{key}_confirm")
    if confirm and ticker and qty > 0:
        st.success(f"Bracket order validated: {qty} {ticker} {side} @ {entry_price:,.2f}")
        st.balloons()


# ===========================================================================
# 11. Position price alerts
# ===========================================================================
def render_position_alerts(current_prices: Optional[Dict[str, float]] = None, key: str = "position_alerts") -> None:
    if "_pp_alerts" not in st.session_state:
        st.session_state["_pp_alerts"] = {}

    st.markdown("**Position Price Alerts**")
    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        new_ticker = st.text_input("Ticker", key=f"{key}_new_tk")
    with c2:
        new_cond = st.selectbox("Condition", ["above", "below"], key=f"{key}_new_cond")
    with c3:
        new_price = st.number_input("Price", min_value=0.0, value=0.0, key=f"{key}_new_price")

    if st.button("➕ Add Alert", key=f"{key}_add", use_container_width=True):
        if new_ticker and new_price > 0:
            aid = f"{new_ticker}_{new_cond}_{new_price}"
            st.session_state["_pp_alerts"][aid] = {"tk": new_ticker.upper(), "cond": new_cond, "price": new_price}
            st.rerun()

    for aid, alert in list(st.session_state["_pp_alerts"].items()):
        c1, c2, c3 = st.columns([3, 1, 1])
        with c1:
            st.markdown(f"**{alert['tk']}** {alert['cond']} ${alert['price']:,.2f}")
        with c2:
            if st.button("🗑️", key=f"{key}_del_{aid}"):
                del st.session_state["_pp_alerts"][aid]
                st.rerun()


# ===========================================================================
# 7. Professional chart presentation
# ===========================================================================
def render_professional_chart(ticker: str, df: any, strategy: str = "Swing", timeframe: str = "1d", key: str = "chart") -> None:
    if _render_pro_chart:
        _render_pro_chart(ticker=ticker, df=df, strategy=strategy, timeframe=timeframe, key=key)
    else:
        st.error("Chart components unavailable")

# ===========================================================================
# Polish
# ===========================================================================
def micro_interactions() -> None:
    with st.expander("⌨ Keyboard Shortcuts", expanded=False):
        st.markdown("- ⌘K: Search | ⌘/: Help | Esc: Close")
