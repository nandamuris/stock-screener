"""
Risk Management - Sidebar Tabs
==============================
Six pages under the sidebar "Risk Management" group:

    🔗 Correlation Limits
    📉 Loss Limits & Circuit Breaker
    📊 TCA & Slippage Analysis
    🛡️ Drawdown Circuit Breaker
    🏭 Sector/Industry Caps
    📊 TCA & Slippage Dashboard

Data sources (all optional, every tab degrades gracefully):
- Portfolio: session_state["risk_portfolio"] if the Risk Dashboard ran,
  otherwise a default portfolio built from BUY signals in the main df
  (same logic as risk_dashboard._create_default_portfolio).
- Correlation / drawdown: live yfinance returns, mock returns as fallback.
- Concentration checks: nandamuri_shared.risk (check_concentration etc.)
- TCA fills: session_state["tca_log"], then the execution_log table
  (action='TCA') in data/execution_engine.db, then manual fill entry.
- Daily loss limit: mirrors ExecutionEngine.check_daily_loss_limit
  (default 2% of equity, matches execution_engine defaults).
"""

import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

try:
    from nandamuri_shared.risk import (
        CONCENTRATION_LIMITS,
        check_concentration,
        check_correlation_concentration,
        check_industry_concentration,
        check_sector_concentration,
        LimitStatus,
    )
    RISK_AVAILABLE = True
    RISK_ERROR = ""
except Exception as e:  # engine missing -> inline fallbacks below
    RISK_AVAILABLE = False
    RISK_ERROR = str(e)
    CONCENTRATION_LIMITS = {
        "single_name": 0.10, "single_name_warn": 0.08,
        "sector": 0.25, "sector_warn": 0.20,
        "industry": 0.15, "industry_warn": 0.12,
        "correlation": 0.70, "correlation_warn": 0.60,
    }

try:
    import yfinance as yf
    YF_AVAILABLE = True
except Exception:
    YF_AVAILABLE = False


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _theme() -> Dict:
    t = st.session_state.get("T") or {}
    defaults = {
        "bg": "#1c2128", "card": "#22272e", "header": "#2d333b",
        "border": "#444c56", "text": "#adbac7", "bright": "#cdd9e1",
        "green": "#3fb950", "red": "#f85149", "blue": "#539bf5",
        "yellow": "#dbab09", "purple": "#a371f7", "cyan": "#39c5cf",
        "plotly": "plotly_dark", "grid": "#444c56",
    }
    defaults.update({k: v for k, v in t.items() if k in defaults})
    return defaults


def _get_portfolio(main_df: Optional[pd.DataFrame]) -> pd.DataFrame:
    """Portfolio for risk tabs: reuse Risk Dashboard session portfolio if
    present, else build from BUY signals (fallback: top-20 by volume/price)."""
    if "risk_portfolio" in st.session_state:
        port = st.session_state.risk_portfolio
        if isinstance(port, pd.DataFrame) and not port.empty:
            return port.copy()

    if main_df is None or main_df.empty or "ticker" not in main_df.columns:
        return pd.DataFrame(columns=["ticker", "current_price", "sector",
                                     "industry", "shares", "market_value", "beta"])

    df = main_df.copy()
    if "signal" in df.columns:
        src = df[df["signal"] == "🟢 BUY"].copy()
    else:
        src = pd.DataFrame()
    if src.empty:
        sort_col = "volume" if "volume" in df.columns else "current_price"
        src = df.nlargest(20, sort_col).copy()

    src = src.dropna(subset=["current_price"])
    src = src[pd.to_numeric(src["current_price"], errors="coerce") > 0]
    if src.empty:
        return pd.DataFrame(columns=["ticker", "current_price", "sector",
                                     "industry", "shares", "market_value", "beta"])

    industry_col = src["industry"] if "industry" in src.columns else src.get("sector", "Unknown")
    portfolio = pd.DataFrame({
        "ticker": src["ticker"].values,
        "current_price": pd.to_numeric(src["current_price"], errors="coerce").values,
        "sector": src["sector"].values if "sector" in src.columns else "Unknown",
        "industry": np.asarray(industry_col),
    })
    portfolio_value = 1_000_000.0
    position_size = portfolio_value / max(len(portfolio), 1)
    portfolio["shares"] = (position_size / portfolio["current_price"]).astype(int)
    portfolio["market_value"] = portfolio["shares"] * portfolio["current_price"]
    rng = np.random.default_rng(42)
    portfolio["beta"] = rng.uniform(0.8, 1.5, len(portfolio))
    return portfolio


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_returns_cached(tickers: tuple, period: str = "6mo") -> Optional[pd.DataFrame]:
    if not tickers:
        return None
    # Professional provider first (Alpaca/Polygon), yfinance fallback
    try:
        from data_provider import get_returns as _dp_returns
        days = {"3mo": 63, "6mo": 126, "1y": 252}.get(period, 126)
        rets = _dp_returns(list(tickers), days=days)
        if rets is not None and not rets.empty and len(rets) >= 30:
            return rets
    except Exception:
        pass
    if not YF_AVAILABLE:
        return None
    try:
        data = yf.download(list(tickers), period=period, interval="1d",
                           progress=False, auto_adjust=True, threads=True)
        if data is None or (hasattr(data, "empty") and data.empty):
            return None
        close = pd.DataFrame()
        if isinstance(data.columns, pd.MultiIndex):
            top = data.columns.get_level_values(0)
            for t in tickers:
                if t in top:
                    close[t] = data[t]["Close"]
        else:
            for t in tickers:
                if t in data.columns:
                    close[t] = data[t]
        close = close.dropna(how="all")
        if len(close) < 30:
            return None
        return close.pct_change().dropna()
    except Exception:
        return None


def _mock_returns(tickers: List[str], days: int = 252) -> pd.DataFrame:
    """Deterministic fallback returns (used when yfinance is unavailable)."""
    rng = np.random.default_rng(42)
    base = rng.normal(0.0003, 0.01, days)
    out = {}
    for t in tickers:
        beta = rng.uniform(0.7, 1.5)
        out[t] = 0.0003 + beta * base + rng.normal(0, 0.008, days)
    return pd.DataFrame(out)


def _get_returns(portfolio: pd.DataFrame, period: str = "6mo"):
    tickers = tuple(portfolio["ticker"].tolist()) if not portfolio.empty else ()
    rets = _fetch_returns_cached(tickers, period) if tickers else None
    source = "live (Alpaca/Polygon/yfinance)"
    if rets is None or rets.empty:
        rets = _mock_returns(list(tickers))
        source = "simulated (live data unavailable)"
    return rets, source


def _status_color(status: str, T: Dict) -> str:
    return {"OK": T["green"], "WARN": T["yellow"], "BREACH": T["red"],
            "TRIPPED": T["red"], "HALT": T["red"], "REDUCE": T["yellow"],
            "ARMED": T["green"], "NORMAL": T["green"]}.get(status, T["text"])


def _banner(text: str, status: str, T: Dict):
    c = _status_color(status, T)
    st.markdown(
        f'<div style="padding:10px 14px;border-radius:6px;border:1px solid {c};'
        f'background:{c}22;margin:0.5rem 0;"><strong style="color:{c};">{text}</strong></div>',
        unsafe_allow_html=True,
    )


def _limit_table(checks: Dict, T: Dict, value_fmt: str = "{:.1%}"):
    if not checks:
        st.info("No positions to check.")
        return
    rows = [{
        "Name": name,
        "Current": value_fmt.format(chk.current),
        "Limit": value_fmt.format(chk.limit),
        "Warn": value_fmt.format(chk.warn_limit) if chk.warn_limit is not None else "—",
        "Status": chk.status.value,
        "Message": chk.message,
    } for name, chk in checks.items()]
    df = pd.DataFrame(rows)

    def _style(v):
        if v == "BREACH":
            return f"background:{T['red']}2e;color:{T['red']}"
        if v == "WARN":
            return f"background:{T['yellow']}2e;color:{T['yellow']}"
        if v == "OK":
            return f"color:{T['green']}"
        return ""

    st.dataframe(df.style.map(_style, subset=["Status"]),
                 use_container_width=True, hide_index=True)


def _empty_portfolio_note(feature: str):
    st.warning(
        f"No portfolio positions available for {feature}. "
        "Open the ⚠️ Risk Dashboard once, or wait for BUY signals in the screener."
    )


# ---------------------------------------------------------------------------
# 1. 🔗 Correlation Limits
# ---------------------------------------------------------------------------

def render_correlation_limits(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    T = T or _theme()
    st.markdown('<div class="section-title">🔗 Correlation Limits</div>', unsafe_allow_html=True)
    st.caption("Average pairwise correlation of portfolio returns vs. limit. "
               "The execution engine also blocks new buys whose correlation with "
               "an existing position exceeds the max-correlation setting (default 0.70).")

    portfolio = _get_portfolio(main_df)
    if portfolio.empty:
        _empty_portfolio_note("correlation limits")
        return

    c1, c2, c3 = st.columns(3)
    with c1:
        limit = st.slider("Max avg correlation (breach)", 0.30, 0.95,
                          float(CONCENTRATION_LIMITS.get("correlation", 0.70)), 0.05,
                          key="rm_corr_limit")
    with c2:
        warn = st.slider("Warn level", 0.20, 0.90,
                         float(CONCENTRATION_LIMITS.get("correlation_warn", 0.60)), 0.05,
                         key="rm_corr_warn")
    with c3:
        period = st.selectbox("Lookback", ["3mo", "6mo", "1y"], index=1, key="rm_corr_period")
    if warn >= limit:
        st.error("Warn level must be below the breach limit.")
        return

    with st.spinner("Loading returns…"):
        returns, source = _get_returns(portfolio, period)
    st.caption(f"Returns source: {source} · {len(returns)} trading days")

    # Engine check when available (same maths, shared limit defaults)
    check = None
    if RISK_AVAILABLE:
        try:
            check = check_correlation_concentration(portfolio, returns, limit, warn)
        except Exception:
            check = None

    tickers = [t for t in portfolio["ticker"] if t in returns.columns]
    if len(tickers) < 2:
        st.warning("Need at least 2 tickers with return history.")
        return
    corr = returns[tickers].dropna().corr()
    mask = np.triu(np.ones(corr.shape), k=1).astype(bool)
    avg_corr = float(corr.where(mask).stack().mean())

    if avg_corr >= limit:
        status = "BREACH"
    elif avg_corr >= warn:
        status = "WARN"
    else:
        status = "OK"

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Avg Pairwise Correlation", f"{avg_corr:.2f}")
    m2.metric("Breach Limit", f"{limit:.2f}")
    m3.metric("Warn Level", f"{warn:.2f}")
    m4.metric("Status", status)
    _banner(f"Correlation status: {status} — "
            + ("diversification has broken down; trim correlated clusters."
               if status == "BREACH" else
               "approaching the limit; avoid adding correlated names."
               if status == "WARN" else "within limits."), status, T)
    if check is not None:
        st.caption(f"Risk engine check: {check.status.value} — {check.message or 'within limits'}")

    # Heatmap
    fig = go.Figure(go.Heatmap(
        z=corr.values, x=list(corr.columns), y=list(corr.index),
        zmin=-1, zmax=1, colorbar=dict(title="ρ"),
        hovertemplate="%{y} vs %{x}: %{z:.2f}<extra></extra>",
        colorscale="RdBu_r",
    ))
    fig.update_layout(template=T["plotly"], height=520,
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color=T["text"], size=10), title="Pairwise Correlation Matrix")
    st.plotly_chart(fig, use_container_width=True, key="rm_corr_heatmap")

    # Most correlated pairs
    pairs = []
    for i in range(len(corr.columns)):
        for j in range(i + 1, len(corr.columns)):
            pairs.append((corr.columns[i], corr.columns[j], float(corr.iloc[i, j])))
    pairs.sort(key=lambda x: x[2], reverse=True)
    pair_df = pd.DataFrame(pairs[:15], columns=["Ticker A", "Ticker B", "Correlation"])
    pair_df["Correlation"] = pair_df["Correlation"].round(3)
    st.markdown("**Most correlated pairs**")
    st.dataframe(pair_df, use_container_width=True, hide_index=True)


# ---------------------------------------------------------------------------
# 2. 📉 Loss Limits & Circuit Breaker
# ---------------------------------------------------------------------------

def render_loss_limits(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    T = T or _theme()
    st.markdown('<div class="section-title">📉 Loss Limits &amp; Circuit Breaker</div>', unsafe_allow_html=True)
    st.caption("Daily loss circuit breaker — mirrors ExecutionEngine.check_daily_loss_limit "
               "(defaults: 2% of equity). Settings persist for this session.")

    portfolio = _get_portfolio(main_df)
    default_equity = float(portfolio["market_value"].sum()) if not portfolio.empty else 1_000_000.0

    c1, c2, c3 = st.columns(3)
    with c1:
        equity = st.number_input("Account equity ($)", min_value=1000.0, value=default_equity,
                                 step=1000.0, format="%.0f", key="rm_equity")
    with c2:
        max_daily_pct = st.slider("Max daily loss (% of equity)", 0.25, 10.0, 2.0, 0.25,
                                  key="rm_max_daily_loss_pct")
    with c3:
        max_trades = st.number_input("Max trades / day (0 = unlimited)", min_value=0,
                                     value=0, step=1, key="rm_max_trades_day")

    max_daily_loss = equity * max_daily_pct / 100.0

    # Session-persisted daily counters (same fields the engine tracks)
    if "rm_daily_pnl" not in st.session_state:
        st.session_state.rm_daily_pnl = 0.0
    if "rm_daily_trades" not in st.session_state:
        st.session_state.rm_daily_trades = 0

    d1, d2, d3 = st.columns(3)
    with d1:
        pnl_in = st.number_input("Realized P&L today ($)", value=float(st.session_state.rm_daily_pnl),
                                 step=100.0, format="%.2f", key="rm_pnl_input")
        st.session_state.rm_daily_pnl = pnl_in
    with d2:
        trades_in = st.number_input("Trades taken today", min_value=0,
                                    value=int(st.session_state.rm_daily_trades), step=1,
                                    key="rm_trades_input")
        st.session_state.rm_daily_trades = int(trades_in)
    with d3:
        if st.button("🔄 Reset daily counters", use_container_width=True, key="rm_reset_daily"):
            st.session_state.rm_daily_pnl = 0.0
            st.session_state.rm_daily_trades = 0
            st.rerun()

    daily_pnl = float(st.session_state.rm_daily_pnl)
    # Same trigger condition as ExecutionEngine.check_daily_loss_limit
    tripped = daily_pnl <= -max_daily_loss
    trades_tripped = max_trades > 0 and int(st.session_state.rm_daily_trades) >= max_trades
    used_pct = (abs(daily_pnl) / max_daily_loss * 100.0) if daily_pnl < 0 and max_daily_loss > 0 else 0.0

    if tripped:
        _banner(f"🛑 CIRCUIT BREAKER TRIPPED — daily loss ${daily_pnl:,.2f} hit the "
                f"${max_daily_loss:,.2f} limit ({max_daily_pct:.2f}% of equity). "
                "New entries halted; exits/reductions only.", "TRIPPED", T)
    elif trades_tripped:
        _banner(f"🛑 CIRCUIT BREAKER TRIPPED — trade count limit reached "
                f"({int(st.session_state.rm_daily_trades)}/{max_trades}). New entries halted.",
                "TRIPPED", T)
    elif used_pct >= 75:
        _banner(f"⚠️ Loss budget {used_pct:.0f}% consumed — de-risking territory. "
                "3/4 of the daily loss budget is gone.", "WARN", T)
    elif used_pct >= 50:
        _banner(f"⚠️ Loss budget {used_pct:.0f}% consumed — tighten stops, no new adds.", "WARN", T)
    else:
        _banner("✅ Circuit breaker ARMED — daily loss within budget.", "ARMED", T)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Daily P&L", f"${daily_pnl:,.2f}", delta=f"{used_pct:.1f}% of loss budget")
    m2.metric("Max Daily Loss ($)", f"${max_daily_loss:,.2f}", delta=f"{max_daily_pct:.2f}% of equity")
    m3.metric("Loss Budget Remaining", f"${max(0.0, max_daily_loss + daily_pnl):,.2f}")
    m4.metric("Trades Today", f"{int(st.session_state.rm_daily_trades)}"
              + (f" / {max_trades}" if max_trades else ""))

    st.markdown("**Loss-budget consumption**")
    st.progress(min(used_pct / 100.0, 1.0))

    levels = pd.DataFrame([
        {"Level": "50% of daily loss budget", "Action": "Warn — tighten stops, no adds",
         "Loss threshold": f"${-0.5 * max_daily_loss:,.2f}"},
        {"Level": "75% of daily loss budget", "Action": "De-risk — cut weakest positions",
         "Loss threshold": f"${-0.75 * max_daily_loss:,.2f}"},
        {"Level": "100% — circuit breaker", "Action": "HALT new entries for the day",
         "Loss threshold": f"${-max_daily_loss:,.2f}"},
    ])
    st.dataframe(levels, use_container_width=True, hide_index=True)
    st.caption("The execution engine enforces the 100% level via check_daily_loss_limit(); "
               "the 50%/75% levels above are advisory guardrails for manual trading.")


# ---------------------------------------------------------------------------
# TCA data loading (shared by Analysis + Dashboard tabs)
# ---------------------------------------------------------------------------

def _tca_from_db() -> List[Dict]:
    """Read TCA fills logged by ExecutionEngine.record_tca (action='TCA')."""
    db_path = Path(__file__).parent.parent / "data" / "execution_engine.db"
    if not db_path.exists():
        return []
    rows: List[Dict] = []
    try:
        with sqlite3.connect(str(db_path)) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.execute(
                "SELECT ticker, price, shares, reason, details, created_at "
                "FROM execution_log WHERE action='TCA' ORDER BY id"
            )
            for r in cur.fetchall():
                m = re.search(r"Slippage:\s*(-?[\d.]+)\s*bps", r["reason"] or "")
                bps = float(m.group(1)) if m else 0.0
                rows.append({
                    "timestamp": r["created_at"] or "",
                    "ticker": r["ticker"],
                    "side": "SELL" if (r["shares"] or 0) < 0 else "BUY",
                    "shares": abs(r["shares"] or 0),
                    "filled_price": r["price"] or 0.0,
                    "slippage_bps": bps,
                    "notional": abs((r["price"] or 0) * (r["shares"] or 0)),
                })
    except Exception:
        return []
    return rows


def _get_tca_records() -> pd.DataFrame:
    """Session-recorded fills first, then DB fills. Same fields as
    ExecutionEngine.tca_log entries."""
    records: List[Dict] = list(st.session_state.get("tca_log", []) or [])
    if not records:
        records = _tca_from_db()
    if not records:
        return pd.DataFrame(columns=["timestamp", "ticker", "side", "shares",
                                     "filled_price", "notional", "slippage_bps"])
    df = pd.DataFrame(records)
    for col, default in [("notional", 0.0), ("slippage_bps", 0.0)]:
        if col not in df.columns:
            df[col] = default
    df["slippage_cost"] = df["slippage_bps"] * df["notional"] / 10000.0
    return df


def _record_fill(ticker: str, side: str, expected: float, filled: float, shares: int):
    """Same adverse-slippage convention as ExecutionEngine.record_tca:
    positive bps = adverse (sells flipped so positive still means bad)."""
    if expected <= 0:
        return
    slippage = (filled - expected) / expected
    if side == "SELL":
        slippage = -slippage
    entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "ticker": ticker.upper().strip(),
        "side": side,
        "expected_price": expected,
        "filled_price": filled,
        "shares": shares,
        "notional": filled * abs(shares),
        "slippage_bps": round(slippage * 10000, 1),
    }
    st.session_state.setdefault("tca_log", []).append(entry)


def _render_fill_entry(T: Dict):
    with st.expander("➕ Log a fill (records to this session's TCA log)", expanded=False):
        c1, c2, c3, c4, c5 = st.columns(5)
        with c1:
            tk = st.text_input("Ticker", value="AAPL", key="rm_fill_ticker")
        with c2:
            side = st.selectbox("Side", ["BUY", "SELL"], key="rm_fill_side")
        with c3:
            exp_p = st.number_input("Expected price", min_value=0.0, value=150.0,
                                    step=0.01, key="rm_fill_expected")
        with c4:
            fill_p = st.number_input("Filled price", min_value=0.0, value=150.10,
                                     step=0.01, key="rm_fill_price")
        with c5:
            sh = st.number_input("Shares", min_value=1, value=100, step=1, key="rm_fill_shares")
        if st.button("Record fill", key="rm_fill_submit"):
            _record_fill(tk, side, exp_p, fill_p, int(sh))
            st.success("Fill recorded to TCA log.")
            st.rerun()


def _tca_empty_state(T: Dict, feature: str):
    st.info("No TCA fills found yet. Fills appear here after the execution engine "
            "records them (`record_tca`), or log one manually below.")
    _render_fill_entry(T)


# ---------------------------------------------------------------------------
# 3. 📊 TCA & Slippage Analysis
# ---------------------------------------------------------------------------

def render_tca_analysis(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    T = T or _theme()
    st.markdown('<div class="section-title">📊 TCA &amp; Slippage Analysis</div>', unsafe_allow_html=True)
    st.caption("Adverse slippage in basis points vs. expected (signal) price — "
               "positive = worse than expected. Convention matches ExecutionEngine.record_tca.")

    tca = _get_tca_records()
    if tca.empty:
        _tca_empty_state(T, "TCA analysis")
        return

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Fills Analysed", f"{len(tca):,}")
    m2.metric("Avg Slippage", f"{tca['slippage_bps'].mean():.1f} bps")
    m3.metric("Median Slippage", f"{tca['slippage_bps'].median():.1f} bps")
    m4.metric("Total Slippage Cost", f"${tca['slippage_cost'].sum():,.2f}")

    # Slippage by ticker
    by_ticker = (tca.groupby("ticker")["slippage_bps"].agg(["mean", "count", "sum"])
                 .reset_index().rename(columns={"mean": "avg_bps", "count": "fills", "sum": "total_bps"})
                 .sort_values("avg_bps", ascending=True))
    fig = go.Figure(go.Bar(
        x=by_ticker["avg_bps"], y=by_ticker["ticker"], orientation="h",
        marker_color=[T["red"] if v > 5 else T["yellow"] if v > 0 else T["green"]
                      for v in by_ticker["avg_bps"]],
        text=[f"{v:.1f} bps" for v in by_ticker["avg_bps"]], textposition="auto",
    ))
    fig.add_vline(x=0, line_color=T["text"])
    fig.update_layout(template=T["plotly"], height=400, paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(color=T["text"], size=11),
                      xaxis_title="Avg adverse slippage (bps)", yaxis_title="",
                      title="Average Slippage by Ticker")
    st.plotly_chart(fig, use_container_width=True, key="rm_tca_by_ticker")

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**By side**")
        by_side = tca.groupby("side")["slippage_bps"].agg(["mean", "count"]).reset_index()
        by_side.columns = ["Side", "Avg bps", "Fills"]
        by_side["Avg bps"] = by_side["Avg bps"].round(1)
        st.dataframe(by_side, use_container_width=True, hide_index=True)
    with col_b:
        st.markdown("**Worst fills**")
        worst = tca.nlargest(5, "slippage_bps")[
            ["timestamp", "ticker", "side", "shares", "slippage_bps", "slippage_cost"]]
        worst = worst.assign(slippage_cost=worst["slippage_cost"].round(2))
        st.dataframe(worst, use_container_width=True, hide_index=True)

    # Cumulative cost over time
    cum = tca.copy()
    cum["cum_cost"] = cum["slippage_cost"].cumsum()
    fig2 = go.Figure(go.Scatter(x=np.arange(1, len(cum) + 1), y=cum["cum_cost"],
                                mode="lines+markers", line=dict(color=T["red"])))
    fig2.update_layout(template=T["plotly"], height=300, paper_bgcolor="rgba(0,0,0,0)",
                       plot_bgcolor="rgba(0,0,0,0)", font=dict(color=T["text"], size=11),
                       xaxis_title="Fill #", yaxis_title="Cumulative slippage cost ($)",
                       title="Cumulative Slippage Cost")
    st.plotly_chart(fig2, use_container_width=True, key="rm_tca_cumcost")

    st.markdown("**TCA summary (same shape as ExecutionEngine.get_tca_summary)**")
    summary = pd.DataFrame([{
        "Total trades": len(tca),
        "Avg slippage (bps)": round(float(tca["slippage_bps"].mean()), 1),
        "Median slippage (bps)": round(float(tca["slippage_bps"].median()), 1),
        "Max slippage (bps)": round(float(tca["slippage_bps"].max()), 1),
        "Total slippage cost ($)": round(float(tca["slippage_cost"].sum()), 2),
    }])
    st.dataframe(summary, use_container_width=True, hide_index=True)
    _render_fill_entry(T)


# ---------------------------------------------------------------------------
# 4. 🛡️ Drawdown Circuit Breaker
# ---------------------------------------------------------------------------

def render_drawdown_breaker(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    T = T or _theme()
    st.markdown('<div class="section-title">🛡️ Drawdown Circuit Breaker</div>', unsafe_allow_html=True)
    st.caption("Portfolio drawdown from peak equity vs. staged breaker thresholds. "
               "Breach of the halt level freezes new entries until drawdown recovers.")

    portfolio = _get_portfolio(main_df)
    if portfolio.empty:
        _empty_portfolio_note("drawdown breaker")
        return

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        warn_dd = st.slider("Warn drawdown (%)", 1.0, 30.0, 5.0, 0.5, key="rm_dd_warn") / 100.0
    with c2:
        reduce_dd = st.slider("Reduce drawdown (%)", 2.0, 40.0, 10.0, 0.5, key="rm_dd_reduce") / 100.0
    with c3:
        halt_dd = st.slider("Halt drawdown (%)", 3.0, 50.0, 15.0, 0.5, key="rm_dd_halt") / 100.0
    with c4:
        period = st.selectbox("Lookback", ["3mo", "6mo", "1y"], index=1, key="rm_dd_period")
    if not (warn_dd < reduce_dd < halt_dd):
        st.error("Thresholds must be increasing: warn < reduce < halt.")
        return

    with st.spinner("Loading returns…"):
        returns, source = _get_returns(portfolio, period)
    st.caption(f"Returns source: {source} · {len(returns)} trading days")

    tickers = [t for t in portfolio["ticker"] if t in returns.columns]
    port = portfolio[portfolio["ticker"].isin(tickers)].copy()
    weights = (port["market_value"] / port["market_value"].sum()).values
    port_returns = (returns[tickers] @ weights).dropna()
    equity_curve = (1 + port_returns).cumprod() * 100.0
    running_max = equity_curve.expanding().max()
    drawdown = (equity_curve - running_max) / running_max

    current_dd = float(drawdown.iloc[-1])
    max_dd = float(drawdown.min())
    days_since_peak = int(len(drawdown) - 1 - np.argmax(equity_curve.values))

    if current_dd <= -halt_dd:
        status, action = "HALT", "Breaker tripped — halt new entries, review book, hedge or raise cash."
    elif current_dd <= -reduce_dd:
        status, action = "REDUCE", "Reduce exposure — trim weakest names, tighten stops."
    elif current_dd <= -warn_dd:
        status, action = "WARN", "De-risk — no adds, reassess correlated clusters."
    else:
        status, action = "NORMAL", "Within tolerance — breaker armed and clear."

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Current Drawdown", f"{current_dd:.2%}")
    m2.metric("Max Drawdown (period)", f"{max_dd:.2%}")
    m3.metric("Days Since Peak", f"{days_since_peak:,}")
    m4.metric("Breaker Status", status)
    _banner(f"🛡️ Drawdown breaker: {status} — {action}", status, T)

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=list(range(len(drawdown))), y=(drawdown * 100).values,
                             mode="lines", name="Drawdown %", line=dict(color=T["red"])))
    for lvl, lbl, col in [(warn_dd, "Warn", T["yellow"]), (reduce_dd, "Reduce", T["orange"] if "orange" in T else T["yellow"]),
                          (halt_dd, "Halt", T["red"])]:
        fig.add_hline(y=-lvl * 100, line_color=col, line_dash="dash",
                      annotation_text=f"{lbl} -{lvl:.0%}", annotation_font_color=col)
    fig.update_layout(template=T["plotly"], height=400, paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(color=T["text"], size=11),
                      xaxis_title="Trading days", yaxis_title="Drawdown (%)",
                      title="Portfolio Drawdown vs. Breaker Thresholds")
    st.plotly_chart(fig, use_container_width=True, key="rm_dd_chart")

    fig2 = go.Figure(go.Scatter(x=list(range(len(equity_curve))), y=equity_curve.values,
                                mode="lines", name="Equity (rebased 100)", line=dict(color=T["blue"])))
    fig2.update_layout(template=T["plotly"], height=300, paper_bgcolor="rgba(0,0,0,0)",
                       plot_bgcolor="rgba(0,0,0,0)", font=dict(color=T["text"], size=11),
                       xaxis_title="Trading days", yaxis_title="Equity index",
                       title="Portfolio Equity Curve (rebased)")
    st.plotly_chart(fig2, use_container_width=True, key="rm_dd_equity")


# ---------------------------------------------------------------------------
# 5. 🏭 Sector/Industry Caps
# ---------------------------------------------------------------------------

def render_sector_industry_caps(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    T = T or _theme()
    st.markdown('<div class="section-title">🏭 Sector / Industry Caps</div>', unsafe_allow_html=True)
    st.caption("Concentration caps by sector and industry (defaults from "
               "CONCENTRATION_LIMITS: sector 25%, industry 15%, single name 10%). "
               "Industry falls back to sector when the feed has no industry field.")

    portfolio = _get_portfolio(main_df)
    if portfolio.empty:
        _empty_portfolio_note("sector/industry caps")
        return
    if "industry" not in portfolio.columns or portfolio["industry"].isna().all():
        portfolio["industry"] = portfolio.get("sector", "Unknown")

    total_value = float(portfolio["market_value"].sum())
    c1, c2, c3 = st.columns(3)
    with c1:
        sector_limit = st.slider("Sector cap (%)", 5.0, 60.0,
                                 float(CONCENTRATION_LIMITS.get("sector", 0.25)) * 100, 1.0,
                                 key="rm_sector_cap") / 100.0
        sector_warn = st.slider("Sector warn (%)", 5.0, 55.0,
                                float(CONCENTRATION_LIMITS.get("sector_warn", 0.20)) * 100, 1.0,
                                key="rm_sector_warn") / 100.0
    with c2:
        industry_limit = st.slider("Industry cap (%)", 5.0, 50.0,
                                   float(CONCENTRATION_LIMITS.get("industry", 0.15)) * 100, 1.0,
                                   key="rm_industry_cap") / 100.0
        industry_warn = st.slider("Industry warn (%)", 5.0, 45.0,
                                  float(CONCENTRATION_LIMITS.get("industry_warn", 0.12)) * 100, 1.0,
                                  key="rm_industry_warn") / 100.0
    with c3:
        single_limit = st.slider("Single-name cap (%)", 2.0, 30.0,
                                 float(CONCENTRATION_LIMITS.get("single_name", 0.10)) * 100, 1.0,
                                 key="rm_single_cap") / 100.0
        single_warn = st.slider("Single-name warn (%)", 2.0, 25.0,
                                float(CONCENTRATION_LIMITS.get("single_name_warn", 0.08)) * 100, 1.0,
                                key="rm_single_warn") / 100.0

    if RISK_AVAILABLE:
        try:
            result = check_concentration(portfolio, total_value, limits={
                "sector": sector_limit, "sector_warn": sector_warn,
                "industry": industry_limit, "industry_warn": industry_warn,
                "single_name": single_limit, "single_name_warn": single_warn,
            })
            sector_checks, industry_checks = result.sector, result.industry
            single_checks, overall = result.single_name, result.overall_status.value
            if not industry_checks:  # engine returns {} without industry col
                industry_checks = check_industry_concentration(
                    portfolio, total_value, industry_limit, industry_warn)
        except Exception:
            sector_checks = industry_checks = single_checks = {}
            overall = "OK"
    else:
        sector_checks = industry_checks = single_checks = {}
        overall = "OK"

    if not sector_checks:  # inline fallback (engine unavailable / no sector col)
        # Build simple namespace objects instead of importing engine types
        class _Chk:
            def __init__(self, current, limit, warn_limit, status, message=""):
                self.current, self.limit = current, limit
                self.warn_limit, self.status, self.message = warn_limit, status, message
        class _St:
            OK = type("S", (), {"value": "OK"})()
            WARN = type("S", (), {"value": "WARN"})()
            BREACH = type("S", (), {"value": "BREACH"})()

        def _mk(group_col, limit, warn):
            out = {}
            for name, value in portfolio.groupby(group_col)["market_value"].sum().items():
                w = value / total_value if total_value else 0.0
                st_ = _St.BREACH if w >= limit else _St.WARN if w >= warn else _St.OK
                out[name] = _Chk(w, limit, warn, st_)
            return out

        def _mk_single(limit, warn):
            out = {}
            for _, row in portfolio.iterrows():
                w = row["market_value"] / total_value if total_value else 0.0
                st_ = _St.BREACH if w >= limit else _St.WARN if w >= warn else _St.OK
                out[row["ticker"]] = _Chk(w, limit, warn, st_)
            return out

        sector_checks = _mk("sector", sector_limit, sector_warn)
        industry_checks = _mk("industry", industry_limit, industry_warn)
        single_checks = _mk_single(single_limit, single_warn)
        statuses = [c.status.value for d in (sector_checks, industry_checks, single_checks)
                    for c in d.values()]
        overall = "BREACH" if "BREACH" in statuses else "WARN" if "WARN" in statuses else "OK"

    m1, m2, m3 = st.columns(3)
    m1.metric("Portfolio Value", f"${total_value:,.0f}")
    m2.metric("Largest Sector", f"{max((c.current for c in sector_checks.values()), default=0):.1%}")
    m3.metric("Overall Cap Status", overall)
    _banner(f"🏭 Sector/industry caps: {overall} — "
            + ("a cap is breached; trim the overweight bucket(s) below." if overall == "BREACH"
               else "a bucket is near its cap; check warn levels below." if overall == "WARN"
               else "all buckets within caps."), overall, T)

    # Sector weight vs cap chart
    if sector_checks:
        sec = sorted(sector_checks.items(), key=lambda kv: kv[1].current)
        fig = go.Figure(go.Bar(
            x=[c.current * 100 for _, c in sec], y=[n for n, _ in sec], orientation="h",
            marker_color=[T["red"] if c.status.value == "BREACH"
                          else T["yellow"] if c.status.value == "WARN" else T["blue"]
                          for _, c in sec],
            text=[f"{c.current:.1%}" for _, c in sec], textposition="auto",
        ))
        fig.add_vline(x=sector_limit * 100, line_color=T["red"], line_dash="dash",
                      annotation_text=f"Cap {sector_limit:.0%}", annotation_font_color=T["red"])
        fig.add_vline(x=sector_warn * 100, line_color=T["yellow"], line_dash="dot",
                      annotation_text=f"Warn {sector_warn:.0%}", annotation_font_color=T["yellow"])
        fig.update_layout(template=T["plotly"], height=380, paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)", font=dict(color=T["text"], size=11),
                          xaxis_title="Weight (%)", yaxis_title="",
                          title="Sector Weight vs. Cap")
        st.plotly_chart(fig, use_container_width=True, key="rm_sector_chart")

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**Sector caps**")
        _limit_table(sector_checks, T)
        st.markdown("**Industry caps**")
        _limit_table(industry_checks, T)
    with col_b:
        st.markdown("**Single-name caps (top weights)**")
        top_single = dict(sorted(single_checks.items(), key=lambda kv: kv[1].current, reverse=True)[:15])
        _limit_table(top_single, T)


# ---------------------------------------------------------------------------
# 6. 📊 TCA & Slippage Dashboard
# ---------------------------------------------------------------------------

def _tca_dashboard_metrics(tca: pd.DataFrame) -> Dict:
    """Aggregate metrics; keys mirror ExecutionEngine.get_tca_summary()."""
    if tca is None or tca.empty:
        return {"total_trades": 0, "avg_slippage_bps": 0.0, "median_slippage_bps": 0.0,
                "max_slippage_bps": 0.0, "total_slippage_cost": 0.0, "by_side": {}}
    return {
        "total_trades": int(len(tca)),
        "avg_slippage_bps": round(float(tca["slippage_bps"].mean()), 1),
        "median_slippage_bps": round(float(tca["slippage_bps"].median()), 1),
        "max_slippage_bps": round(float(tca["slippage_bps"].max()), 1),
        "total_slippage_cost": round(float(tca["slippage_cost"].sum()), 2),
        "by_side": {str(k): round(float(v), 1)
                    for k, v in tca.groupby("side")["slippage_bps"].mean().items()},
    }


def render_tca_dashboard(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    T = T or _theme()
    st.markdown('<div class="section-title">📊 TCA &amp; Slippage Dashboard</div>', unsafe_allow_html=True)
    st.caption("Execution-quality overview: headline slippage KPIs, distribution, "
               "and cost attribution. Data: session fills, else execution_log TCA rows.")

    tca = _get_tca_records()
    if tca.empty:
        _tca_empty_state(T, "TCA dashboard")
        return

    s = _tca_dashboard_metrics(tca)
    avg = s["avg_slippage_bps"]
    health = ("GOOD" if avg <= 5 else "WATCH" if avg <= 15 else "POOR")
    _banner(f"📊 Execution quality: {health} — avg adverse slippage {avg:.1f} bps "
            f"across {s['total_trades']} fills (≤5 bps good, >15 bps poor).", health, T)

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Total Fills", f"{s['total_trades']:,}")
    m2.metric("Avg Slippage", f"{avg:.1f} bps")
    m3.metric("Median Slippage", f"{s['median_slippage_bps']:.1f} bps")
    m4.metric("Worst Fill", f"{s['max_slippage_bps']:.1f} bps")
    m5.metric("Slippage Cost", f"${s['total_slippage_cost']:,.2f}")

    col_a, col_b = st.columns(2)
    with col_a:
        # Distribution histogram
        fig = go.Figure(go.Histogram(x=tca["slippage_bps"], nbinsx=20,
                                     marker_color=T["blue"], showlegend=False))
        fig.add_vline(x=0, line_color=T["text"])
        fig.add_vline(x=avg, line_color=T["red"], line_dash="dash",
                      annotation_text=f"Avg {avg:.1f} bps", annotation_font_color=T["red"])
        fig.update_layout(template=T["plotly"], height=320, paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)", font=dict(color=T["text"], size=11),
                          xaxis_title="Slippage (bps)", yaxis_title="Fills",
                          title="Slippage Distribution")
        st.plotly_chart(fig, use_container_width=True, key="rm_tca_dash_hist")
    with col_b:
        st.markdown("**By side**")
        side_df = pd.DataFrame(
            [{"Side": k, "Avg slippage (bps)": v} for k, v in s["by_side"].items()])
        st.dataframe(side_df, use_container_width=True, hide_index=True)
        st.markdown("**By ticker (cost)**")
        by_tk = (tca.groupby("ticker")
                 .agg(fills=("slippage_bps", "size"), avg_bps=("slippage_bps", "mean"),
                      cost=("slippage_cost", "sum"))
                 .reset_index().sort_values("cost", ascending=False).head(10))
        by_tk["avg_bps"] = by_tk["avg_bps"].round(1)
        by_tk["cost"] = by_tk["cost"].round(2)
        st.dataframe(by_tk, use_container_width=True, hide_index=True)

    st.markdown("**All fills**")
    show_cols = [c for c in ["timestamp", "ticker", "side", "shares", "filled_price",
                             "notional", "slippage_bps", "slippage_cost"] if c in tca.columns]
    fills = tca[show_cols].copy()
    for col in ("slippage_cost", "notional"):
        if col in fills.columns:
            fills[col] = fills[col].round(2)
    st.dataframe(fills.iloc[::-1], use_container_width=True, hide_index=True)
    _render_fill_entry(T)


# ---------------------------------------------------------------------------
# Router (called from screener_dashboard_final.py PAGE CONTENT)
# ---------------------------------------------------------------------------

_TABS = {
    "🔗 Correlation Limits": render_correlation_limits,
    "📉 Loss Limits & Circuit Breaker": render_loss_limits,
    "📊 TCA & Slippage Analysis": render_tca_analysis,
    "🛡️ Drawdown Circuit Breaker": render_drawdown_breaker,
    "🏭 Sector/Industry Caps": render_sector_industry_caps,
    "📊 Sector Exposure": render_sector_exposure,
    "📊 TCA & Slippage Dashboard": render_tca_dashboard,
}


def render_risk_management_tab(page: str, main_df: Optional[pd.DataFrame] = None,
                               T: Optional[Dict] = None):
    """Dispatch a Risk Management sidebar page to its renderer."""
    fn = _TABS.get(page)
    if fn is None:
        st.error(f"Unknown Risk Management page: {page}")
        return
    try:
        fn(main_df, T)
    except Exception as e:
        st.error(f"Risk Management tab failed to render: {e}")
        st.caption("The rest of the dashboard is unaffected. See terminal logs for the traceback.")
        raise
