"""
Pro Platform — global header, ticker search + detail drawer, sparkline rows.
===========================================================================

Implements the "professional trading platform" layer on top of the existing
dashboard. Additive: defines new helpers and one module-level CSS string; it
does not modify existing pages. A page (or the dashboard) opts in by calling
``render_global_header`` / ``render_ticker_drawer`` / injecting
``PRO_CSS``.

Design notes
------------
- Ticker search is a free-text ``st.text_input`` filtered locally against a
  candidate list. On selection it opens a **drawer** rendered as a fixed
  overlay, consistent with the command-palette pattern in
  ``command_palette.py``.
- The drawer reuses ``ticker_analyzer._analyze_ticker`` when available for
  ATR/regime, and falls back to pure yfinance data so the module stays
  importable even if that file is absent.
- All functions are defensive: missing keys/degraded data produce a caption,
  never a crash.

Public API
----------
    PRO_CSS                          # <style> block to inject once per page
    render_global_header(T, ...)     # app bar (session, equity, search, nav)
    render_ticker_drawer(T, ...)     # fixed overlay; call after opening
    open_ticker(tk) / close_ticker() # session-state helpers driving the drawer
    ticker_search_input(...)         # type-to-search returning a ticker or None
    _svg_sparkline(vals, ...)        # inline SVG chart
    _mini_stats(...)                 # key stats (change/vol/ATR/VWAP/etc.)
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional

import streamlit as st

from design_system import Theme, css_vars

# design_system is optional (adopted later/earlier).
try:  # pragma: no cover
    from design_system import sparkline as _ds_sparkline  # noqa: F401
except Exception:  # pragma: no cover
    _ds_sparkline = None


# ---------------------------------------------------------------------------
# CSS — now uses unified design system tokens (--ds-*)
# ---------------------------------------------------------------------------
PRO_CSS = """
<style>
/* ===== Pro Platform: global header + ticker drawer ===== */
/* All tokens now reference --ds-* from design_system.inject_theme() */
/* Global app bar */
.pp-header{
  position: sticky; top: 0; z-index: 900;
  display: flex; align-items: center; gap: 14px;
  background: var(--ds-header);
  border: 1px solid var(--ds-border);
  border-radius: var(--ds-radius-md);
  padding: var(--ds-density-panel-padding);
  margin-bottom: var(--ds-density-gap);
}
.pp-brand{
  font-weight: 800; font-size: 0.92rem; color: var(--ds-bright);
  letter-spacing: 0.2px; white-space: nowrap;
}
.pp-brand .pp-dot{ color: var(--ds-green); }
.pp-session{
  font-size: 0.68rem; font-weight: 700; text-transform: uppercase;
  letter-spacing: 0.6px; padding: 2px 8px; border-radius: var(--ds-radius-pill);
  border: 1px solid; white-space: nowrap;
}
.pp-session.open{ color: var(--ds-green); border-color: var(--ds-green)55; background: var(--ds-green)1a; }
.pp-session.pre{ color: var(--ds-blue); border-color: var(--ds-blue)55; background: var(--ds-blue)1a; }
.pp-session.closed{ color: var(--ds-yellow); border-color: var(--ds-yellow)55; background: var(--ds-yellow)1a; }
.pp-eq{
  font-family: var(--ds-font-mono); font-size: 0.95rem; font-weight: 700; color: var(--ds-bright);
  white-space: nowrap;
}
.pp-eq .pp-sub{ font-size: 0.66rem; color: var(--ds-text); opacity: 0.7; font-weight: 500; }
.pp-nav{ display: flex; gap: 6px; flex-wrap: wrap; }
.pp-nav .pp-chip{
  font-size: 0.7rem; font-weight: 600; color: var(--ds-text);
  padding: 4px 9px; border-radius: var(--ds-radius-pill);
  border: 1px solid var(--ds-border); white-space: nowrap;
}
.pp-nav .pp-chip:hover{ border-color: var(--ds-blue); color: var(--ds-bright); }
.pp-spacer{ flex: 1 1 auto; }

/* Ticker search results */
.pp-results{
  position: absolute; right: 0; left: 0; top: calc(100% + 4px);
  background: var(--ds-card);
  border: 1px solid var(--ds-border);
  border-radius: var(--ds-radius-lg);
  box-shadow: 0 12px 32px rgba(0,0,0,0.45);
  z-index: 2000;
  overflow: hidden;
  max-height: 46vh;
  overflow-y: auto;
}
.pp-result{
  display: flex; align-items: center; gap: 10px;
  padding: 7px 12px;
  border-bottom: 1px solid var(--ds-border);
  font-family: var(--ds-font-mono); font-size: 0.8rem;
}
.pp-result:last-child{ border-bottom: none; }
.pp-result .pp-tk{ font-weight: 700; color: var(--ds-bright); }
.pp-result .pp-nm{ color: var(--ds-text); opacity: 0.75; font-size: 0.74rem; }
.pp-up{ color: var(--ds-green); } .pp-down{ color: var(--ds-red); } .pp-flat{ color: var(--ds-text); }

/* ===== Ticker search + sparkline ===== */
.pp-search{
  flex: 1 1 auto; min-width: 180px;
}
.pp-search input{
  width: 100%;
  background: var(--ds-card);
  border: 1px solid var(--ds-border);
  color: var(--ds-bright);
  border-radius: var(--ds-radius-sm);
  padding: 7px 10px;
  font-size: 0.82rem;
  font-family: var(--ds-font-mono);
}
.pp-search input:focus{ outline: none; border-color: var(--ds-blue); }
.pp-spark{ width: 100%; height: 110px; display: block; }
.pp-spark svg{ width: 100%; height: 100%; }

/* Ticker detail drawer (fixed overlay) */
.pp-drawer-backdrop{
  position: fixed; inset: 0; background: rgba(0,0,0,0.55);
  z-index: 3000;
}
.pp-drawer{
  position: fixed; top: 0; right: 0; bottom: 0;
  width: min(560px, 94vw);
  background: var(--ds-card);
  border-left: 1px solid var(--ds-border);
  box-shadow: -12px 0 40px rgba(0,0,0,0.45);
  padding: 16px 18px;
  overflow-y: auto;
  color: var(--ds-text);
  font-size: var(--ds-density-font-size);
  z-index: 3001;
}
.pp-drawer .pp-close{
  float: right; cursor: pointer; background: none; border: 1px solid var(--ds-border);
  color: var(--ds-text); border-radius: var(--ds-radius-sm); padding: 2px 9px; font-size: 0.9rem;
}
.pp-drawer .pp-tk-huge{
  font-size: 1.6rem; font-weight: 800; color: var(--ds-bright); font-family: var(--ds-font-mono);
}
.pp-drawer .pp-price{ font-size: 1.15rem; font-weight: 700; font-family: var(--ds-font-mono); }
.pp-drawer .pp-meta{ font-size: 0.74rem; color: var(--ds-text); opacity: 0.75; }
.pp-stats{
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 12px 0;
}
.pp-stat{
  background: var(--ds-header); border: 1px solid var(--ds-border);
  border-radius: var(--ds-radius-sm); padding: 8px 10px;
}
.pp-stat .pp-k{ font-size: 0.66rem; text-transform: uppercase; letter-spacing: 0.5px; opacity: 0.7; }
.pp-stat .pp-v{ font-family: var(--ds-font-mono); font-weight: 700; color: var(--ds-bright); font-size: 0.95rem; }
.pp-actions{ display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px; }
.pp-hint{ font-size: 0.7rem; color: var(--ds-text); opacity: 0.55; margin-top: 10px; }

/* Drawer error state */
.pp-error{
  display: flex; flex-direction: column; align-items: center; gap: 8px;
  padding: 40px 20px; text-align: center;
  background: var(--ds-header); border: 1px solid var(--ds-border);
  border-radius: var(--ds-radius-md); color: var(--ds-yellow);
}
.pp-error-hint{ font-size: 0.75rem; color: var(--ds-text); opacity: 0.7; }

/* Print button restyle */
.t-btn-print{
  background: var(--ds-header);
  border: 1px solid var(--ds-border);
  color: var(--ds-text);
  padding: 6px 12px;
  border-radius: var(--ds-radius-sm);
  font-size: 0.7rem;
  font-weight: 600;
  cursor: pointer;
  display: inline-flex; align-items: center; gap: 6px;
}
.t-btn-print:hover{
  border-color: var(--ds-blue);
  color: var(--ds-bright);
  background: var(--ds-blue)1a;
}
</style>
"""


# ---------------------------------------------------------------------------
# Session-state helpers
# ---------------------------------------------------------------------------
def open_ticker(ticker: str) -> None:
    """Open the ticker drawer for ``ticker``."""
    st.session_state["_pp_drawer_ticker"] = str(ticker).strip().upper()
    st.session_state["_pp_drawer_open"] = True


def close_ticker() -> None:
    st.session_state["_pp_drawer_open"] = False
    st.session_state.pop("_pp_drawer_ticker", None)


def ticker_drawer_open() -> bool:
    return bool(st.session_state.get("_pp_drawer_open"))


# ---------------------------------------------------------------------------
# Market session label
# ---------------------------------------------------------------------------
def session_label(now_et=None) -> str:
    """Return OPEN / PRE-MARKET / AFTER HOURS in ET."""
    from datetime import datetime as _dt, time as _time
    try:
        from zoneinfo import ZoneInfo
        et = ZoneInfo("America/New_York")
    except Exception:  # pragma: no cover
        et = None
    if now_et is None:
        now_et = _dt.now(et) if et else _dt.now()
    if et is not None and getattr(now_et, "tzinfo", None) is None:
        now_et = now_et.replace(tzinfo=et)
    t = now_et.time()
    if _time(9, 30) <= t <= _time(16, 0):
        return "OPEN"
    if t < _time(9, 30):
        return "PRE-MARKET"
    return "AFTER HOURS"


def _session_css_class(label: str) -> str:
    if label == "OPEN":
        return "open"
    if label == "PRE-MARKET":
        return "pre"
    return "closed"


# ---------------------------------------------------------------------------
# Ticker search
# ---------------------------------------------------------------------------
_DEFAULT_CANDIDATES = [
    "AAPL Apple", "MSFT Microsoft", "NVDA NVIDIA", "AMZN Amazon",
    "GOOGL Alphabet", "META Meta", "TSLA Tesla", "AVGO Broadcom",
    "AMD AMD", "CRM Salesforce", "ORCL Oracle", "ADBE Adobe",
    "NFLX Netflix", "COST Costco", "PEP PepsiCo", "CSCO Cisco",
    "INTC Intel", "QCOM Qualcomm", "TXN Texas Instruments", "AMAT Applied Materials",
    "MU Micron", "LRCX Lam Research", "KLAC KLA", "GILD Gilead", "MRNA Moderna",
    "AMGN Amgen", "VRTX Vertex", "REGN Regeneron", "ILMN Illumina", "BIIB Biogen",
    "KHC Kraft Heinz", "LULU Lululemon", "CDNS Cloudflare", "NOW ServiceNow",
    "INTU Intuit", "PANW Palo Alto", "PLTR Palantir", "SNPS Synopsys",
    "ADSK Autodesk", "FTNT Fortinet", "ANSS Ansys", "MSI Micro Chip",
    "TEL TE Connectivity", "CHKP Check Point", "FLEX Flex", "STX Seagate",
    "HPQ HP", "SMCI Super Micro", "ADI Analog Devices", "MRVL Marvell",
    "ON ON Semiconductor", "JPM JPMorgan", "BAC Bank of America", "WFC Wells Fargo",
    "GS Goldman Sachs", "MS Morgan Stanley", "SCHW Charles Schwab", "AXP Amex",
    "MA Mastercard", "V Visa", "PYPL PayPal", "UBER Uber", "ABNB Airbnb",
    "LYFT Lyft", "XOM Exxon", "CVX Chevron", "COP ConocoPhillips", "WMT Walmart",
    "PG Procter", "KO Coca-Cola", "JNJ Johnson", "PFE Pfizer", "MRK Merck",
    "LLY Eli Lilly", "UNH UnitedHealth", "HD Home Depot", "LOW Lowes",
    "MCD McDonald", "SBUX Starbucks", "NKE Nike", "DIS Disney",
    "TSM TSM", "TCEHY Tencent", "ASML ASML", "SIEGY Siemens",
]


def _build_lookup(candidates: Iterable[str]) -> Dict[str, str]:
    lookup: Dict[str, str] = {}
    for c in candidates:
        c = str(c)
        sym = c.split()[0].upper()
        lookup[sym] = c
    return lookup


def ticker_search_input(
    placeholder: str = "Search ticker… (e.g. AAPL)",
    key: str = "pp_search",
    candidates: Optional[Iterable[str]] = None,
    limit: int = 8,
) -> Optional[str]:
    """Render a type-to-search box. Returns a ticker if the user picked one.

    ``candidates`` may be ``"SYMBOL Name"`` strings. When None, a liquid
    built-in list is used. Typing filters locally; a result's "View" button or
    the Open button opens the drawer via ``open_ticker``.
    """
    lookup = _build_lookup(candidates if candidates is not None else _DEFAULT_CANDIDATES)

    query = st.text_input(
        "Search",
        value="",
        placeholder=placeholder,
        key=key,
        label_visibility="collapsed",
    )
    q = (query or "").strip().upper()
    if not q:
        return None

    matches = [s for s in lookup if q in s][:limit]
    if not matches:
        # fall back to substring over the display string
        matches = [s for s, disp in lookup.items() if q in disp.upper()][:limit]
    if not matches:
        return None

    # Render results as a compact list; clicking View opens the drawer.
    for s in matches:
        c1, c2, c3 = st.columns([1.3, 3.4, 1.2])
        with c1:
            st.markdown(f'<span class="pp-tk">{s}</span>', unsafe_allow_html=True)
        with c2:
            disp = lookup[s]
            nm = disp.split(" ", 1)[1] if " " in disp else ""
            st.markdown(f'<span class="pp-nm">{nm}</span>', unsafe_allow_html=True)
        with c3:
            if st.button("View", key=f"{key}_v_{s}"):
                open_ticker(s)
                return s
    return None


# ---------------------------------------------------------------------------
# Drawer rendering
# ---------------------------------------------------------------------------
def _safe_analyze(ticker: str) -> Optional[Dict[str, Any]]:
    """Try to reuse ticker_analyzer; else None."""
    try:
        import datetime as _dt
        import ticker_analyzer as _ta
        return _ta._analyze_ticker(ticker, _dt.date.today().isoformat())
    except Exception:
        return None


def _fallback_price(ticker: str) -> Dict[str, Any]:
    """Minimal yfinance quote + daily sparkline with graceful degradation.
    For VIX, tries multiple symbols (^VIX, VIX, VXX) since ^VIX sometimes fails.
    """
    out: Dict[str, Any] = {"price": None, "change_pct": None, "spark": [], "label": ticker}
    try:
        import pandas as pd
        import yfinance as yf

        # VIX fallback symbols
        symbols = [ticker]
        if ticker.upper() == "^VIX":
            symbols = ["^VIX", "VIX", "VXX"]

        for sym in symbols:
            try:
                h = yf.download(sym, period="5d", interval="1d", progress=False, auto_adjust=True)
                if h is not None and not getattr(h, "empty", True):
                    if isinstance(h.columns, pd.MultiIndex):
                        h.columns = h.columns.get_level_values(0)
                    closes = list(h["Close"].dropna().astype(float))
                    if len(closes) >= 1:
                        out["price"] = closes[-1]
                        out["spark"] = closes
                        if len(closes) >= 2 and closes[-2]:
                            out["change_pct"] = (closes[-1] - closes[-2]) / closes[-2] * 100
                        break
            except Exception:
                continue
    except Exception:
        pass
    return out


def _svg_sparkline(
    values: List[float],
    width: int = 100,
    height: int = 110,
    color: Optional[str] = None,
) -> str:
    vals = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if len(vals) < 2:
        return '<div class="pp-meta">Not enough data for sparkline</div>'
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
        '<div style="height:110px;">'
        f'<svg viewBox="0 0 {width} {height}" preserveAspectRatio="none" '
        f'style="width:100%;height:100%;">'
        f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" '
        f'stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
        f"</svg></div>"
    )


def _mini_stats(
    quote: Dict[str, Any],
    analysis: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Key-stat tiles: change first, then ATR/RVOL/VWAP when available."""
    stats: List[Dict[str, Any]] = []
    change = quote.get("change_pct")
    if change is not None:
        stats.append({"k": "Change", "v": f"{change:+.2f}%"})
    if analysis:
        def _num(key, fmt=".2f", suffix=""):
            v = analysis.get(key)
            try:
                return f"{float(v):{fmt}}{suffix}"
            except (TypeError, ValueError):
                return "—"
        stats.append({"k": "ATR%", "v": _num("atr_pct", ".1f", "%")})
        stats.append({"k": "RVOL", "v": _num("rvol", ".2f")})
        _vwap = analysis.get("vwap")
        try:
            _vwap_s = f"${float(_vwap):,.2f}" if _vwap is not None else "—"
        except (TypeError, ValueError):
            _vwap_s = "—"
        stats.append({"k": "VWAP", "v": _vwap_s})
    if len(stats) < 3:
        # pad with whatever we have from the quote layer
        if quote.get("price") is not None:
            stats.append({"k": "Price", "v": f"{quote['price']:,.2f}"})
    return stats[:6]


def _render_drawer_body(ticker: str, T: Dict[str, Any]) -> None:
    """Render drawer contents for ``ticker``."""
    green = T.get("green", "#3FB950")
    red = T.get("red", "#F85149")
    yellow = T.get("yellow", "#F5C842")

    quote = _fallback_price(ticker)
    analysis = _safe_analyze(ticker)
    price = quote.get("price")
    change = quote.get("change_pct")
    spark = quote.get("spark", [])

    # Error state: no data available
    if price is None or len(spark) < 2:
        st.markdown(
            f'<span class="pp-close">✕</span>'
            f'<span class="pp-tk-huge">{ticker}</span>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div class="pp-error">'
            f'<span style="font-size:1.2rem;">⚠</span> '
            f'<span>No price data available for {ticker}</span>'
            f'<div class="pp-error-hint">Try a different ticker or check your connection.</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        if st.button("✕ Close", key=f"pp_drawer_close_{ticker}"):
            close_ticker()
            st.rerun()
        return

    up = change is not None and change >= 0
    chg_cls = "pp-up" if up else "pp-down"

    st.markdown(
        f'<span class="pp-close">✕</span>'
        f'<span class="pp-tk-huge">{ticker}</span> &nbsp; '
        f'<span class="pp-price">{f"{price:,.2f}" if price is not None else "—"}</span> '
        f'<span class="pp-chg {chg_cls}">{f"{change:+.2f}%" if change is not None else "—"}</span>',
        unsafe_allow_html=True,
    )

    st.markdown(_svg_sparkline(spark), unsafe_allow_html=True)

    stats = _mini_stats(quote, analysis)
    if stats:
        tiles = "".join(
            f'<div class="pp-stat"><div class="pp-k">{s["k"]}</div>'
            f'<div class="pp-v">{s["v"]}</div></div>'
            for s in stats
        )
        st.markdown(f'<div class="pp-stats">{tiles}</div>', unsafe_allow_html=True)

    st.markdown("**Quick actions**")
    a1, a2, a3 = st.columns(3)
    with a1:
        if st.button("➕ Watchlist", use_container_width=True, key=f"dd_wl_{ticker}"):
            try:
                import watchlist_manager as _wm
                _wm.init_watchlist_state()
                _wm.add_tickers_to_watchlist(_wm.get_active_watchlist(), [ticker])
                st.toast(f"Added {ticker} to watchlist")
            except Exception as _e:
                st.caption(f"Watchlist add failed: {_e}")
    with a2:
        if st.button("🔍 Analyze", use_container_width=True, key=f"dd_an_{ticker}"):
            try:
                import ticker_analyzer as _ta
                _ta.render_ticker_analyzer()
            except Exception as _e:
                st.caption(f"Analyzer unavailable: {_e}")
    with a3:
        if st.button("🎯 Plan Trade", use_container_width=True, key=f"dd_pl_{ticker}"):
            st.session_state["_pp_deep_link"] = ticker
            st.success(f"Plan trade for {ticker} — open the Today page to build a plan.")

    st.markdown(
        '<div class="pp-hint">Tip: use Close to dismiss. '
        '"Plan Trade" remembers this ticker on the Today page.</div>',
        unsafe_allow_html=True,
    )


def render_ticker_drawer(T: Dict[str, Any]) -> None:
    """Render the fixed drawer overlay if open. Call every run after the header."""
    if not ticker_drawer_open():
        return
    ticker = st.session_state.get("_pp_drawer_ticker")
    if not ticker:
        close_ticker()
        return

    # Backdrop + drawer container (fixed positioning via CSS)
    st.markdown(
        '<div class="pp-drawer-backdrop"></div>'
        '<div class="pp-drawer">',
        unsafe_allow_html=True,
    )
    _render_drawer_body(ticker, T)
    # Close (Streamlit-native, reliable) inside the drawer
    if st.button("✕ Close", key="pp_drawer_close"):
        close_ticker()
        st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Global header
# ---------------------------------------------------------------------------
def _equity_from_state() -> Optional[float]:
    """Best-effort equity/buying power from session state."""
    for key in ("equity", "total_equity", "portfolio_value", "account_value"):
        v = st.session_state.get(key)
        if isinstance(v, (int, float)):
            return float(v)
    return None


def render_global_header(
    T: Dict[str, Any],
    app_title: str = "Market Terminal Pro",
    nav: Optional[Iterable[str]] = None,
    show_equity: bool = True,
) -> None:
    """Render the persistent app bar: brand, session, equity, nav, search.

    ``PRO_CSS`` is injected once. A result of the search opens the ticker
    drawer; render ``render_ticker_drawer(T)`` on the next run (it auto-opens
    when state says so). The search is a compact control beneath the bar
    because Streamlit inputs cannot be positioned into a flex overlay.
    """
    st.markdown(PRO_CSS, unsafe_allow_html=True)

    label = session_label()
    eq = _equity_from_state() if show_equity else None
    eq_html = ""
    if eq is not None:
        eq_html = f'<div class="pp-eq">${eq:,.0f}<span class="pp-sub"> equity</span></div>'

    nav_html = ""
    if nav:
        chips = "".join(f'<span class="pp-chip">{n}</span>' for n in list(nav)[:8])
        nav_html = f'<div class="pp-nav">{chips}</div>'

    st.markdown(
        f'<div class="pp-header">'
        f'<div class="pp-brand"><span class="pp-dot">●</span> {app_title}</div>'
        f'<div class="pp-session {_session_css_class(label)}">{label}</div>'
        f'{eq_html}'
        f'<div class="pp-spacer"></div>'
        f'{nav_html}'
        f'</div>',
        unsafe_allow_html=True,
    )

    # Search control (compact, always visible)
    picked = ticker_search_input(key="pp_header_search")
    if picked:
        open_ticker(picked)
        st.rerun()

    # Drawer overlay (renders only when open)
    render_ticker_drawer(T)
