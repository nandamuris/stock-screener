"""
Data Observability / API Health Dashboard
==========================================

Shows data quality metrics per ticker from the existing SQLite `data_quality_log`
and `stocks` tables — no new dependencies, zero pip installs.

Inspired by the feature request: missing bars, stale timestamps, last fetch timestamps
per source, API rate-limit remaining (Alpaca/Polygon/FMP status from top-bar env vars),
and data health alerts.

Sources queried:
  - data_quality_log  (overall_score, needs_refresh, num_issues, issue_summary, check_date)
  - stocks           (last_updated)
  - Top-bar env      (ALPACA_API_KEY, POLYGON_API_KEY, FMP_API_KEY / FMP_KEY)
"""

from __future__ import annotations

import os as _os
import sqlite3 as _sqlite
import plotly.graph_objects as _go

import streamlit as _st

DB_PATH = _os.path.join(_os.path.dirname(__file__), "..", "data", "stock_screener.db")
ALPACA_OK = bool(_os.getenv("ALPACA_API_KEY"))
POLYGON_OK = bool(_os.getenv("POLYGON_API_KEY"))
FMP_OK = bool(_os.getenv("FMP_API_KEY") or _os.getenv("FMP_KEY"))


def _connect():
    """Return a read-only connection to the stock screener DB, or None if missing."""
    if not __import__("os").path.exists(DB_PATH):
        return None
    try:
        conn = _sqlite.connect(DB_PATH)
        conn.execute("PRAGMA read_only = ON")
        return conn
    except Exception:
        return None


def _safe_exec(conn, sql, params=()):
    """Execute SQL safely; return cursor or None."""
    try:
        c = conn.cursor()
        c.execute(sql, params)
        return c
    except Exception:
        return None


def _fetch_all(conn, sql, params=()):
    """Execute SQL and return all rows as list of tuples, or empty list."""
    c = _safe_exec(conn, sql, params)
    return c.fetchall() if c else []


def fetch_ticker_health(limit=50, only_stale=False, only_critical=False):
    """
    Fetch per-ticker health data from data_quality_log + stocks.

    Returns a DataFrame with columns:
      ticker, name, sector, last_updated, check_date, overall_score,
      needs_refresh (int), num_issues (int), issue_summary (str),
      days_since_quality_check, days_since_stock_update, stale_score
    """
    conn = _connect()
    if conn is None:
        # Return empty DataFrame with expected columns
        import pandas as pd
        return pd.DataFrame(columns=[
            "ticker", "name", "sector", "last_updated", "check_date",
            "overall_score", "needs_refresh", "num_issues",
            "issue_summary", "days_since_quality_check",
            "days_since_stock_update", "stale_score"
        ])

    # Quality log data
    ql = _fetch_all(
        conn,
        """
        SELECT ticker, check_date, overall_score, needs_refresh, num_issues, issue_summary
        FROM data_quality_log
        ORDER BY check_date DESC
        LIMIT ?
        """,
        (limit,),
    )

    # Stocks metadata
    stocks = _fetch_all(
        conn,
        """
        SELECT ticker, name, sector, last_updated
        FROM stocks
        ORDER BY ticker
        LIMIT ?
        """,
        (limit,),
    )
    conn.close()

    if not ql and not stocks:
        import pandas as pd
        return pd.DataFrame(columns=[
            "ticker", "name", "sector", "last_updated", "check_date",
            "overall_score", "needs_refresh", "num_issues",
            "issue_summary", "days_since_quality_check",
            "days_since_stock_update", "stale_score"
        ])

    import pandas as pd

    df = pd.DataFrame(ql, columns=[
        "ticker", "check_date", "overall_score", "needs_refresh",
        "num_issues", "issue_summary"
    ]) if ql else pd.DataFrame(columns=[
        "ticker", "check_date", "overall_score", "needs_refresh",
        "num_issues", "issue_summary"
    ])

    # Merge stock metadata
    if stocks:
        stock_df = pd.DataFrame(stocks, columns=["ticker", "name", "sector", "last_updated"])
        df = df.merge(stock_df, on="ticker", how="left")
    else:
        df["name"] = ""
        df["sector"] = ""
        df["last_updated"] = ""

    # Compute derived columns
    now = _os.path.getmtime(__file__)  # cheap approx; just need a timestamp
    # Use system time more directly
    from datetime import datetime, timedelta

    now_dt = datetime.now()

    def _days_ago(dt_str):
        try:
            dt = datetime.strptime(str(dt_str), "%Y-%m-%d %H:%M:%S.%f") if dt_str else None
        except (ValueError, TypeError):
            try:
                dt = datetime.strptime(str(dt_str), "%Y-%m-%d %H:%M:%S") if dt_str else None
            except (ValueError, TypeError):
                return 999
        if dt is None:
            return 999
        return max((now_dt - dt).days, 0)

    df["days_since_quality_check"] = df["check_date"].apply(_days_ago)
    df["days_since_stock_update"] = df["last_updated"].apply(_days_ago)

    # stale_score: higher = more urgent. Combine days-since-refresh + low score + refresh flag
    df["stale_score"] = (
        df["days_since_quality_check"].fillna(999).astype(int) * 0.5
        + (100 - df["overall_score"].fillna(0)).astype(int) * 0.3
        + df["needs_refresh"].fillna(0).astype(int) * 2.0
    )
    df["stale_score"] = df["stale_score"].round(1)

    # Flags for UI
    df["is_critical"] = (df["overall_score"] < 30) | (df["needs_refresh"] == 1) | (df["days_since_quality_check"] > 7)
    df["is_stale"] = df["days_since_quality_check"] > 7

    return df


def render_data_observability(df_universe: pd.DataFrame) -> None:
    """Full render block for the '🔍 Data Observability' page."""
    import streamlit as _st

    _st.markdown(
        '<div class="section-title">Data Observability & API Health</div>',
        unsafe_allow_html=True,
    )
    _st.caption(
        "Per-ticker data quality from the existing `data_quality_log` and `stocks` tables. "
        "Shows freshness, issue summaries, and API-source health."
    )

    # ---- Sidebar controls ----
    _st.divider()
    _st.markdown("#### Filters")
    c1, c2, c3 = _st.columns(3)
    with c1:
        _st.number_input("Min overall score", 0, 100, 0, key="obs_min_score")
    with c2:
        _st.checkbox("Show only needs refresh", value=False, key="obs_only_refresh")
    with c3:
        _st.checkbox("Show only critical issues", value=False, key="obs_only_critical")

    # ---- Fetch health data ----
    with _st.spinner("Loading data quality..."):
        health_df = fetch_ticker_health(limit=100)

    if health_df.empty:
        _st.info("No health data found in the database.")
        return

    # Apply filters
    if _st.session_state.get("obs_only_refresh", False):
        health_df = health_df[health_df["needs_refresh"] == 1]
    if _st.session_state.get("obs_only_critical", False):
        health_df = health_df[health_df["is_critical"] == True]
    min_score = int(_st.session_state.get("obs_min_score", 0))
    health_df = health_df[health_df["overall_score"] >= min_score]

    if health_df.empty:
        _st.info("No records match the selected filters.")
        return

    # ---- Summary metrics ----
    c1, c2, c3, c4 = _st.columns(4)
    with c1:
        _st.metric("Tickers evaluated", int(len(health_df)))
    with c2:
        crit_cnt = int(health_df["is_critical"].sum())
        _st.metric("Critical issues", crit_cnt)
    with c3:
        stale_cnt = int(health_df["is_stale"].sum())
        _st.metric("Stale (>7d)", stale_cnt)
    with c4:
        avg_score = round(float(health_df["overall_score"].mean()), 1)
        _st.metric("Avg overall score", avg_score)

    _st.divider()

    # ---- Ticker health table ----
    _st.markdown("#### Ticker Health Detail")

    # Colorize overall_score column
    def _color_score(val):
        if val >= 70:
            return "background-color: #3fb950; color: white"
        elif val >= 40:
            return "background-color: #dbab09; color: black"
        else:
            return "background-color: #f85149; color: white"

    # Compute days ago strings for display
    health_df["check_date_str"] = health_df["check_date"].apply(
        lambda s: (
            _os.path.basename(s) if s and isinstance(s, str) and len(s) > 20
            else (str(s)[:19] if s and isinstance(s, str) else "—")
        )
    )
    health_df["last_updated_str"] = health_df["last_updated"].apply(
        lambda s: str(s)[:19] if s and isinstance(s, str) else "—"
    )

    _st.dataframe(
        health_df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "ticker": "Ticker",
            "name": "Name",
            "sector": "Sector",
            "overall_score": _st.column_config.NumberColumn(
                "Quality Score", format="%.1f", help="Higher is better; 0 = urgent, 100 = excellent"
            ),
            "needs_refresh": st.column_config.NumberColumn(
                "Needs Refresh", format="%d", help="1 = yes, 0 = no"
            ),
            "num_issues": st.column_config.NumberColumn("Issues", format="%d"),
            "check_date_str": "Last QC",
            "last_updated_str": "Last Update",
            "days_since_quality_check": st.column_config.NumberColumn(
                "Days since QC", format="%d"
            ),
            "days_since_stock_update": st.column_config.NumberColumn(
                "Days since stock update", format="%d"
            ),
            "stale_score": st.column_config.NumberColumn("Stale score", format="%.1f"),
            "is_critical": st.column_config.CheckboxColumn(
                "Critical", help="Low score / needs refresh / stale >7d", default=False
            ),
        },
        column_configs_override={},
    )

    _st.divider()

    # ---- Charts ----

    # 1. Score distribution histogram
    _st.markdown("##### Score Distribution")
    fig = _go.Figure(
        _go.Histogram(
            x=health_df["overall_score"],
            nbinsx=20,
            marker_color="#3fb950",
            hovertemplate="Score: %{x}<br>Count: %{y}<extra></extra>",
        )
    )
    fig.add_vline(
        x=30, line_dash="dash", line_color="#f85149",
        annotation_text="Critical (<30)", annotation_position="top left"
    )
    fig.add_vline(
        x=50, line_dash="dash", line_color="#dbab09",
        annotation_text="Attention (50+)", annotation_position="top left"
    )
    fig.update_layout(
        height=320,
        margin=dict(l=60, r=20, t=30, b=40),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(size=11, color="#adbac7"),
        xaxis_title="Overall quality score",
        yaxis_title="Tickers",
        xaxis=dict(gridcolor="#30363d"),
        yaxis=dict(gridcolor="#30363d"),
    )
    _st.plotly_chart(fig, use_container_width=True, key="obs_score_hist")

    # 2. Days since QC distribution
    _st.markdown("##### Days Since Last Quality Check")
    fig2 = _go.Figure(
        _go.Histogram(
            x=health_df["days_since_quality_check"],
            nbinsx=20,
            marker_color="#8b949e",
            hovertemplate="Days: %{x}<br>Count: %{y}<extra></extra>",
        )
    )
    fig2.add_vline(
        x=7, line_dash="dash", line_color="#f85149",
        annotation_text=">7d stale", annotation_position="top left"
    )
    fig2.update_layout(
        height=320,
        margin=dict(l=60, r=20, t=30, b=40),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(size=11, color="#adbac7"),
        xaxis_title="Days since last quality check",
        yaxis_title="Tickers",
        xaxis=dict(gridcolor="#30363d"),
        yaxis=dict(gridcolor="#30363d"),
    )
    _st.plotly_chart(fig2, use_container_width=True, key="obs_days_since_qc")

    # 3. Critical / stale / fresh donut via pie
    _st.markdown("##### Health Status Breakdown")
    labels = ["Critical", "Stale (>7d)", "OK / Fresh"]
    counts = [
        int(health_df["is_critical"].sum()),
        int(health_df["is_stale"].sum()),
        int(len(health_df)) - int(health_df["is_critical"].sum()) - int(health_df["is_stale"].sum()),
    ]
    # Ensure non-negative
    counts = [max(0, c) for c in counts]
    fig3 = _go.Figure(
        _go.Pie(
            labels=labels,
            values=counts,
            hole=0.6,
            marker_colors=["#f85149", "#8b949e", "#3fb950"],
            hovertemplate="%{label}: %{value} (%{percent})<extra></extra>",
        )
    )
    fig3.update_layout(
        height=320,
        margin=dict(l=60, r=20, t=30, b=40),
        font=dict(size=11, color="#adbac7"),
    )
    _st.plotly_chart(fig3, use_container_width=True, key="obs_status_pie")

    # ---- API source health (top bar env vars) ----
    _st.divider()
    _st.markdown("#### API Source Health (from environment)")
    api_c1, api_c2, api_c3 = _st.columns(3)
    with api_c1:
        _st.info("Alpaca" + (" ✅" if ALPACA_OK else " ❌"))
        _st.caption("Paper trading / real broker" if ALPACA_OK else "No API key configured")
    with api_c2:
        _st.info("Polygon" + (" ✅" if POLYGON_OK else " ❌"))
        _st.caption("Real-time equities/options" if POLYGON_OK else "No API key configured")
    with api_c3:
        _st.info("FMP" + (" ✅" if FMP_OK else " ❌"))
        _st.caption("Fundamentals / earnings" if FMP_OK else "No API key configured")

    _st.caption(
        "_All three keys are optional; the dashboard works with any subset. "
        "Set them in your .env or deployment environment."
    )


def render_data_observability_page(df_universe: pd.DataFrame) -> None:
    """Public entry point called from the dashboard nav."""
    render_data_observability(df_universe)
