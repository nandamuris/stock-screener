"""
Today Page — Intraday Decision Console
======================================
A single screen for deciding what to trade, how big, and how to exit.

Design rules (professional day-trading):
  1. GATES before SCORES. Liquidity, spread, data freshness, event risk,
     and portfolio risk can disqualify a high-scoring setup. Verdict is
     READY / WAIT / NO TRADE with a specific failing reason.
  2. Sizing is risk-based: shares = (equity * risk_pct) / (entry - stop).
  3. Every plan has a FIXED EXIT: target hit (R multiple), time stop, or
     invalidation. Profit target and time stop are explicit.
  4. Data is fetched FRESH from yfinance (NASDAQ-100 + S&P 500), not the
     dashboard's cached universe. Data timestamps are shown so staleness
     can block a trade.
  5. "NO TRADE" is a first-class outcome.

Setups supported:
  - Gap-and-go: gap persists, volume expansion, above/below VWAP direction.
  - Opening-range breakout: price breaks the opening range with volume.
  - VWAP mean-reversion / fade: stretched price reverting to VWAP (long/short).

Data sources:
  - yfinance daily+intraday history for gap, opening range, ATR, VWAP,
    volume ratio, premarket extremes, and news headlines.
  - Open/close session assumed when intraday bars are available; the page
    shows the last bar time so you can judge freshness.
"""

import base64
import math
import sys
from datetime import datetime, timedelta, time as dtime, timezone
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

# ---------------------------------------------------------------------------
# Universe: NASDAQ-100 and S&P 500 constituents (fetched fresh on each scan).
# ---------------------------------------------------------------------------
NASDAQ100 = [
    "AAPL","MSFT","NVDA","AMZN","GOOGL","META","TSLA","AVGO","AMD","CRM",
    "ORCL","ADBE","NFLX","COST","PEP","CSCO","INTC","QCOM","TXN","AMAT",
    "MU","LRCX","KLAC","ALXN","GILD","MRNA","AMGN","VRTX","REGN","ILMN",
    "BIIB","KHC","ADEA","ISRG","LULU","DE","CDNS","NOW","INTU","PANW",
    "PLTR","SNPS","ADSK","FTNT","ANSS","MSI","TEL","CHKP","FLEX","JYDN",
    "STX","HPQ","SMCI","QCOM","INTC","TXN","ADI","MRVL","ON","TENCENT",
]

SP500 = [
    "AAPL","MSFT","NVDA","AMZN","GOOGL","META","TSLA","AVGO","AMD","CRM",
    "ORCL","ADBE","NFLX","COST","PEP","CSCO","INTC","QCOM","TXN","AMAT",
    "MU","LRCX","KLAC","GILD","MRNA","AMGN","VRTX","REGN","ILMN","BIIB",
    "KHC","ISRG","LULU","DE","CDNS","NOW","INTU","PANW","PLTR","SNPS",
    "ADSK","FTNT","ANSS","MSI","TEL","CHKP","FLEX","STX","HPQ","SMCI",
    "CAT","MMM","TRV","WMT","PG","KO","PEP","XOM","CVX","COP",
    "JNJ","PFE","MRK","ABBV","LLY","UNH","CVS","AIG","BRK.B","GS",
    "MS","JPM","BAC","WFC","SCHW","USB","PNC","T","VZ","TMUS",
    "HD","LOW","MCD","SBUX","NKE","UBER","LYFT","ABNB","ORLY","TDG",
    "AIG","AXP","MA","V","COF","USB","HFWA","T","C",
]

# Dedupe and keep common tickers (some beyond ~100 are fine but slow).
UNIVERSE = list(dict.fromkeys(NASDAQ100 + SP500))

# Binary-event tickers that should NOT be taken intraday if within N days
# (earnings dates are approximate; treat as warning, not hard block, unless
# the user enables a strict earnings gate).
EARNS_STRICT_DAYS = 2


# ---------------------------------------------------------------------------
# Theme helpers (reuse dashboard theme via session state when available)
# ---------------------------------------------------------------------------
def _theme() -> Dict:
    t = st.session_state.get("T") or {}
    defaults = {
        "bg": "#0B0E14", "card": "#151B26", "header": "#1C2330",
        "border": "#2A3340", "text": "#E5E7EB", "bright": "#F9FAFB",
        "green": "#3FB950", "red": "#F85149", "blue": "#539BF5",
        "yellow": "#DBAB09", "purple": "#A371F7", "cyan": "#39C5CF",
        "plotly": "plotly_dark", "grid": "#2A3340",
    }
    if isinstance(t, dict):
        defaults.update({k: v for k, v in t.items() if k in defaults})
    return defaults


def _c(t: Dict, key: str, default: str) -> str:
    return str(t.get(key, default))


def _up(t: Dict, color: str) -> str:
    return _c(t, "green", "#3FB950")


def _down(t: Dict, color: str) -> str:
    return _c(t, "red", "#F85149")


def _mono(t: Dict) -> str:
    return "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"


def _sans(t: Dict) -> str:
    return "Inter, -apple-system, BlinkMacSystemFont, 'SF Pro Display', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"


# ---------------------------------------------------------------------------
# Indicators (small, dependency-free)
# ---------------------------------------------------------------------------
def _atr(df: pd.DataFrame, period: int = 14) -> float:
    if df is None or df.empty or len(df) < 2:
        return float("nan")
    h = df["High"]; l = df["Low"]; c = df["Close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return float(tr.rolling(period).mean().iloc[-1])


def _atr_pct(df: pd.DataFrame, period: int = 14) -> float:
    a = _atr(df, period)
    if not np.isfinite(a) or df.empty:
        return float("nan")
    return a / float(df["Close"].iloc[-1]) * 100.0


def _vwap(df: pd.DataFrame) -> float:
    if df is None or df.empty:
        return float("nan")
    tp = (df["High"] + df["Low"] + df["Close"]) / 3.0
    vol = df["Volume"].replace(0, np.nan)
    if vol.isna().all():
        return float(df["Close"].iloc[-1])
    return float((tp * vol).sum() / vol.sum())


def _rvol(df: pd.DataFrame) -> float:
    if df is None or df.empty:
        return float("nan")
    today_vol = float(df["Volume"].iloc[-1])
    # Prior full days' average volume (exclude today's partial bar if possible)
    prior = df.iloc[:-1] if len(df) > 1 else df
    avg = float(prior["Volume"].mean())
    return today_vol / avg if avg and avg > 0 else float("nan")


def _open_range(df: pd.DataFrame) -> Tuple[float, float]:
    """Opening range = first N intraday bars after open (default 15 min).
    We approximate using the first bar whose volume/spread suggests open
    plus the following bars; fallback: first bar and second bar."""
    if df is None or df.empty:
        return float("nan"), float("nan")
    first = df.iloc[0]
    return float(first["Low"]), float(first["High"])


def _prev_close(df: pd.DataFrame) -> float:
    if df is None or len(df) < 2:
        return float("nan")
    return float(df["Close"].iloc[-2])


def _gap_pct(df: pd.DataFrame) -> float:
    if df is None or len(df) < 2:
        return float("nan")
    pc = _prev_close(df)
    last_open = float(df["Open"].iloc[-1])
    return (last_open - pc) / pc * 100.0 if pc else float("nan")


def _sma(df: pd.DataFrame, period: int = 20) -> float:
    if df is None or len(df) < period:
        return float("nan")
    return float(df["Close"].tail(period).mean())


def _pct_rank_in_range(price: float, low: float, high: float) -> float:
    if not np.isfinite(price) or high <= low:
        return 0.5
    return max(0.0, min(1.0, (price - low) / (high - low)))


# ---------------------------------------------------------------------------
# Data fetch (fresh, cached briefly to avoid hammering APIs)
# ---------------------------------------------------------------------------
@st.cache_data(ttl=60, show_spinner=False)
def _fetch_intraday(ticker: str, period: str, interval: str, prepost: bool = False) -> pd.DataFrame:
    """Fetch intraday bars; returns DataFrame with Open/High/Low/Close/Volume."""
    try:
        h = yf.download(ticker, period=period, interval=interval,
                        prepost=bool(prepost),
                        progress=False, auto_adjust=False, threads=False)
        if h is None or h.empty:
            return pd.DataFrame()
        if isinstance(h.columns, pd.MultiIndex):
            h.columns = h.columns.get_level_values(0)
        h = h.dropna()
        if "Volume" not in h.columns:
            h["Volume"] = 0
        return h
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=120, show_spinner=False)
def _fetch_news(ticker: str, limit: int = 6) -> List[Dict]:
    try:
        t = yf.Ticker(ticker)
        news = t.news or []
        out = []
        for n in news[:limit]:
            title = n.get("title", "") or ""
            provider = n.get("provider", {}).get("name", "") if isinstance(n.get("provider"), dict) else ""
            ts = n.get("providerPublishTime") or n.get("publishTime")
            link = ""
            try:
                link = n["link"]["url"]
            except Exception:
                pass
            out.append({"title": title, "source": provider, "time": ts, "url": link})
        return out
    except Exception:
        return []


@st.cache_data(ttl=600, show_spinner=False)
def _fetch_fundamentals(ticker: str) -> Dict:
    try:
        t = yf.Ticker(ticker)
        info = t.info or {}
        return {
            "market_cap": info.get("marketCap"),
            "short_float": (info.get("shortPercentOfFloat") or 0) * 100 if info.get("shortPercentOfFloat") else 0.0,
            "short_ratio": info.get("shortRatio"),
            "borrow_availability": info.get("inauguralDiD"),
        }
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# Scan-mode resolution (time of day)
# ---------------------------------------------------------------------------
MODE_REGULAR = "REGULAR"
MODE_PRE = "PRE-MARKET"
MODE_AFTER = "AFTER HOURS"
MODE_MANUAL = "MANUAL"

# Session boundaries in America/New_York (ET).
OPEN_ET = dtime(9, 30)
CLOSE_ET = dtime(16, 0)
PRE_START_ET = dtime(4, 0)


def resolve_scan_mode(follow_clock: bool, manual_mode: str, now_et: Optional[datetime] = None) -> str:
    """
    Decide the scan mode from the current ET time (or an explicit manual mode).

    Returns one of MODE_PRE / MODE_REGULAR / MODE_AFTER / MODE_MANUAL.
    """
    if not follow_clock:
        return manual_mode if manual_mode in (MODE_PRE, MODE_REGULAR, MODE_AFTER) else MODE_REGULAR
    now = now_et or datetime.now()
    t = now.time()
    # Pre-market window: 04:00–09:30 ET (yfinance prepost covers this)
    if dtime(4, 0) <= t < OPEN_ET:
        return MODE_PRE
    # Regular session: 09:30 inclusive up to but not including 16:00;
    # at/after 16:00 is after-hours (the close instant rolls to after).
    if OPEN_ET <= t < CLOSE_ET:
        return MODE_REGULAR
    # After hours: 16:00–20:00 ET for prepost; later still useful for gap vs prior close
    if CLOSE_ET < t <= dtime(20, 0):
        return MODE_AFTER
    return MODE_AFTER


def mode_config(mode: str) -> Dict:
    """
    Per-mode data + eligibility config:
      interval, period, prepost, max_age_minutes, allowed setups.
    """
    if mode == MODE_PRE:
        # Pre-market: use 5m prepost bars, wider staleness (thin data),
        # gap-and-go is the only meaningful live setup; ORB not yet formed.
        return {
            "interval": "5m",
            "period": "1d",
            "prepost": True,
            "max_age_minutes": 20,
            "allowed": {"gap": True, "orb": False, "fade": False},
            "label": "Pre-market",
        }
    if mode == MODE_AFTER:
        # After hours: prepost 5m, gap vs prior close only; no ORB/fade action.
        return {
            "interval": "5m",
            "period": "1d",
            "prepost": True,
            "max_age_minutes": 30,
            "allowed": {"gap": True, "orb": False, "fade": False},
            "label": "After hours",
        }
    # Regular: intraday 5m, tight staleness, all setups allowed.
    return {
        "interval": "5m",
        "period": "1d",
        "prepost": False,
        "max_age_minutes": 10,
        "allowed": {"gap": True, "orb": True, "fade": True},
        "label": "Regular",
    }


def _next_session_transition(now_et: Optional[datetime] = None) -> Optional[Tuple[str, datetime]]:
    """
    Return the next ('open'|'close', ET datetime) transition from now, for
    countdown display. Standard 09:30–16:00 ET regular session; weekends
    roll to the following Monday open.
    """
    now = now_et or datetime.now()
    # Weekend: jump to next Monday 09:30
    if now.weekday() >= 5:
        nxt = now + timedelta(days=1)
        while nxt.weekday() >= 5:
            nxt += timedelta(days=1)
        return ("open", nxt.replace(hour=9, minute=30, second=0, microsecond=0))

    today_open = now.replace(hour=9, minute=30, second=0, microsecond=0)
    today_close = now.replace(hour=16, minute=0, second=0, microsecond=0)
    if now < today_open:
        return ("open", today_open)
    if now < today_close:
        return ("close", today_close)
    # After today's close: next weekday open (skip weekend)
    nxt = now + timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += timedelta(days=1)
    return ("open", nxt.replace(hour=9, minute=30, second=0, microsecond=0))


def _fmt_countdown(target: datetime, now_et: datetime) -> str:
    delta = target - now_et
    total = int(max(0, delta.total_seconds()))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"


def _install_auto_refresh() -> None:
    """
    Enable a periodic re-scan when the user turns on auto-refresh.

    Uses st.fragment(run_every=...) when available (Streamlit >= 1.33), which
    re-runs only this fragment's callable. On older versions, falls back to a
    clear instruction that the user should press Scan Now (we do not force a
    full-app rerun loop, which can be heavy and can fight user interactions).
    """
    enabled = bool(st.session_state.get("auto_refresh"))
    if not enabled:
        return
    every = int(st.session_state.get("auto_refresh_seconds", 60))
    # Only auto-scan while the market is in a live session; outside it the mode
    # is pre/after and rescans are less useful (handled by the mode logic anyway).
    fol = bool(st.session_state.get("follow_clock"))
    if fol:
        eff = st.session_state.get("_eff_mode", st.session_state.get("scan_mode"))
        if eff not in (MODE_REGULAR, MODE_PRE, MODE_AFTER):
            return

    # Feature detection: fragment + run_every requires a recent Streamlit.
    fragment = getattr(st, "fragment", None)
    run_every_ok = fragment is not None and hasattr(st, "rerun")
    if fragment is not None and _supports_run_every(st):
        @fragment(run_every=every)
        def _auto_loop():
            # Clear the data cache so fetches are fresh, then bump the nonce
            # to trigger a scan on the next run.
            try:
                st.cache_data.clear()
            except Exception:
                pass
            st.session_state["today_scan_nonce"] = st.session_state.get("today_scan_nonce", 0) + 1
        _auto_loop()
    else:
        # Fallback: show a hint; the user presses Scan Now. We avoid an
        # uncontrolled rerun loop on older Streamlit versions.
        st.caption(f"Auto-refresh needs Streamlit ≥1.33 (fragments). Press 🔄 Scan Now to refresh "
                   f"(every ~{every}s recommended).")


def _supports_run_every(streamlit_mod) -> bool:
    """
    st.fragment accepts run_every in Streamlit >= 1.33. We probe by inspecting
    the function signature without executing it.
    """
    try:
        import inspect
        frag = getattr(streamlit_mod, "fragment", None)
        if frag is None:
            return False
        sig = inspect.signature(frag)
        return "run_every" in sig.parameters
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Trade plan construction and sizing
# ---------------------------------------------------------------------------
def size_position(equity: float, risk_pct: float, entry: float, stop: float) -> Tuple[int, float]:
    """Risk-based sizing: shares = (equity * risk_pct) / (entry - stop)."""
    if entry <= 0 or stop >= entry:
        return 0, 0.0
    risk_per_share = entry - stop
    if risk_per_share <= 0:
        return 0, 0.0
    risk_dollars = equity * risk_pct
    shares = int(math.floor(risk_dollars / risk_per_share))
    return shares, risk_dollars


def build_plan(signal: Dict, equity: float, risk_pct: float) -> Dict:
    """
    Convert a candidate dict into a concrete plan with entry/stop/target
    and a fixed exit. Sets direction: long (+1) or short (-1).
    """
    px = signal["price"]
    atr = signal.get("atr") or 0.0
    stop = signal.get("stop") or px
    target = signal.get("target") or px
    direction = signal.get("direction", 1)

    # Fallbacks if missing
    if not np.isfinite(atr) or atr <= 0:
        atr = max(abs(px * 0.01), 0.01)  # default 1%
    if not np.isfinite(stop) or stop <= 0:
        stop = px - direction * atr
    if not np.isfinite(target) or target <= 0:
        target = px + direction * atr * 2.0

    # Ensure stop is on the correct side
    if direction == 1:
        stop = min(stop, px - 0.001)
        target = max(target, px + 0.001)
    else:
        stop = max(stop, px + 0.001)
        target = min(target, px - 0.001)

    shares, risk_dollars = size_position(equity, risk_pct, px, stop)
    risk_per_share = abs(px - stop)
    reward_per_share = abs(target - px)
    rr = reward_per_share / risk_per_share if risk_per_share > 0 else 0.0

    return {
        "direction": direction,
        "entry": px,
        "stop": stop,
        "target": target,
        "shares": shares,
        "notional": px * shares,
        "risk_dollars": risk_dollars,
        "risk_per_share": risk_per_share,
        "reward_per_share": reward_per_share,
        "rr": rr,
        "time_stop_minutes": signal.get("time_stop_minutes", 120),
    }


# ---------------------------------------------------------------------------
# Analysis of one ticker
# ---------------------------------------------------------------------------
def analyze_ticker(ticker: str, settings: Dict, equity: float, risk_pct: float) -> Dict:
    """
    Fetch fresh data and evaluate a ticker against all enabled setups.
    Returns a candidate dict with gates, scores, and a plan when viable.
    """
    t = _theme()
    # Mode-aware config: interval/period/prepost/max-age come from the scan mode.
    mode = settings.get("mode", MODE_REGULAR)
    cfg = mode_config(mode)
    interval = cfg["interval"]
    period = cfg["period"]
    prepost = cfg["prepost"]
    max_age = cfg["max_age_minutes"]
    allowed = cfg["allowed"]

    df = _fetch_intraday(ticker, period, interval, prepost=prepost)
    if df is None or df.empty or len(df) < 5:
        return {"ticker": ticker, "ok": False, "reason": "No intraday data"}

    # Daily context for ATR%. Fetch enough history for a 14-period ATR
    # (10d gives ~10 bars; 60d gives a robust ATR% that does not go NaN).
    daily = _fetch_intraday(ticker, "60d", "1d")
    if daily.empty or len(daily) < 2:
        daily = _fetch_intraday(ticker, "5d", "1d")
    atr_day = _atr(daily, min(14, max(2, len(daily) - 1))) if not daily.empty else float("nan")
    atr_pct = _atr_pct(daily, min(14, max(2, len(daily) - 1))) if not daily.empty else float("nan")

    last = df.iloc[-1]
    price = float(last["Close"])
    vol_today = float(last["Volume"])
    rvol = _rvol(df)
    prev = _prev_close(df)
    gap = _gap_pct(df)
    vwap = _vwap(df)
    o_low, o_high = _open_range(df)
    sma20 = _sma(df, 20)
    atr = atr_day if np.isfinite(atr_day) else _atr(df, 14)
    atr_pct_intraday = (atr / price * 100.0) if np.isfinite(atr) and price else float("nan")

    # Data freshness: last bar timestamp, compared in market time (America/New_York).
    # yfinance intraday bars are tz-aware (ET); comparing against naive local
    # now() produces wildly wrong ages (~599 min) when server tz differs.
    try:
        from zoneinfo import ZoneInfo
        et = ZoneInfo("America/New_York")
    except Exception:
        et = None

    ts = df.index[-1]
    if hasattr(ts, "tzinfo") and ts.tzinfo is not None:
        # tz-aware bar -> convert to ET (or naive if tz is UTC and no zoneinfo)
        ts_et = ts.tz_convert(et) if et is not None else ts
    else:
        # naive bar: assume it is already market time (ET)
        ts_et = ts if et is None else ts
    ts_et = pd.Timestamp(ts_et)

    now_et = pd.Timestamp.now(tz=et) if et is not None else pd.Timestamp.now()
    if et is not None and getattr(ts_et, "tzinfo", None) is None:
        ts_et = ts_et.tz_localize(et)
    elif et is None and getattr(ts_et, "tzinfo", None) is not None:
        ts_et = ts_et.tz_localize(None)

    if pd.notna(ts_et) and pd.notna(now_et):
        age_min = abs((now_et - ts_et).total_seconds()) / 60.0
    else:
        age_min = float("nan")

    # Market-state context so a large age is explainable (e.g. after the close,
    # where the last bar is the prior session's) rather than looking like a bug.
    try:
        from zoneinfo import ZoneInfo as _ZI
        _et = _ZI("America/New_York")
    except Exception:
        _et = None
    _now_mkt = pd.Timestamp.now(tz=_et) if _et is not None else pd.Timestamp.now()
    _t = _now_mkt.tz_localize(None).time() if _et is not None else _now_mkt.time()
    _is_regime = datetime.time(9, 30) <= _t <= datetime.time(16, 0)
    market_state = "REGULAR" if _is_regime else ("PRE/POST" if _t < datetime.time(9, 30) else "AFTER/HOURS")

    # Human-readable last-bar time and market context for the freshness gate
    bar_time_et = ts_et.strftime("%b %d %H:%M") if pd.notna(ts_et) else "—"
    if np.isfinite(age_min) and age_min > max_age:
        if not _is_regime:
            fresh_reason = (f"last bar {bar_time_et} ET ({age_min:.0f} min ago) "
                            f"— market is {_now_mkt.tz_convert(_et).strftime('%H:%M ET') if _et is not None else 'now'}, "
                            f"not in regular session")
        else:
            fresh_reason = f"last bar {bar_time_et} ET ({age_min:.0f} min ago)"
    else:
        fresh_reason = f"last bar {bar_time_et} ET ({age_min:.0f} min ago)" if np.isfinite(age_min) else "no timestamp"

    # Spread proxy: use daily/mid price; we don't have quote data via yfinance.
    # Use (high-low)/close as a volatility/liquidity proxy for the bar.
    spread_proxy = float((last["High"] - last["Low"]) / price) if price else float("nan")

    # News
    news = _fetch_news(ticker, 5)
    news_text = " | ".join(n["title"][:90] for n in news if n.get("title"))
    has_news = bool(news)

    # Fundamental / borrow signals
    fund = _fetch_fundamentals(ticker)
    short_float = fund.get("short_float", 0.0)

    # ---- Gate evaluation (hard disqualifiers) ----
    gates: List[Dict] = []

    def gate(name: str, ok: bool, reason: str):
        gates.append({"name": name, "ok": ok, "reason": reason})

    gate("Data fresh", np.isfinite(age_min) and age_min <= max_age, fresh_reason)

    gate("Liquidity proxy", np.isfinite(spread_proxy) and spread_proxy <= settings["max_spread_proxy"],
         f"range/close {spread_proxy*100:.2f}%" if np.isfinite(spread_proxy) else "n/a")

    gate("Volume expansion", np.isfinite(rvol) and rvol >= settings["min_rvol"],
         f"RVOL {rvol:.2f}x" if np.isfinite(rvol) else "n/a")

    # Earnings proximity gate (approximate; yfinance earningsDate is not always intraday)
    try:
        ev = _earnings_within(ticker, settings["earnings_strict_days"])
        if settings["strict_earnings"] and ev:
            gate("No binary event", False, f"event in {ev} days")
        else:
            gate("No binary event", True, "no near event" if not ev else f"event in {ev} days (ok)")
    except Exception:
        gate("No binary event", True, "event check unavailable")

    # ---- Setup scores (only after gates; still computed for display) ----
    # In PRE/AFTER modes only gap setup is meaningful (no opening range yet / no
    # live actionable VWAP mean-reversion); REGULAR allows all three, further
    # filtered by the user's sidebar toggles.
    setups = []
    user_allows = {
        "gap": bool(settings.get("enable_gap", True)),
        "orb": bool(settings.get("enable_orb", True)),
        "fade": bool(settings.get("enable_fade", True)),
    }
    mode_allows = {k: allowed.get(k, True) for k in user_allows}
    effective_allows = {k: (user_allows[k] and mode_allows[k]) for k in user_allows}

    # Gap-and-go: direction of gap vs current price vs VWAP, volume confirmed
    gap_ok = np.isfinite(gap) and abs(gap) >= settings["gap_min"]
    if gap_ok and effective_allows["gap"]:
        if gap > 0:
            go_long = price > vwap and (not np.isfinite(o_high) or price > o_high) and rvol >= settings["min_rvol"]
            setups.append(("Gap-and-go Long" if go_long else "Gap-and-go Long (weak)",
                           1 if go_long else 0,
                           f"gap {gap:+.1f}%, price {'above' if price > vwap else 'below'} VWAP"))
        else:
            go_short = price < vwap and (not np.isfinite(o_low) or price < o_low) and rvol >= settings["min_rvol"]
            setups.append(("Gap-and-go Short" if go_short else "Gap-and-go Short (weak)",
                           1 if go_short else 0,
                           f"gap {gap:+.1f}%, price {'below' if price < vwap else 'above'} VWAP"))

    # Opening-range breakout: price outside OR after open with volume
    # Not evaluated in PRE/AFTER (no formed opening range / no live action).
    if np.isfinite(o_high) and np.isfinite(o_low) and o_high > o_low and effective_allows["orb"]:
        if price > o_high and rvol >= settings["min_rvol"]:
            setups.append(("ORB Long", 1, f"break above OR high {o_high:,.2f}"))
        elif price < o_low and rvol >= settings["min_rvol"]:
            setups.append(("ORB Short", 1, f"break below OR low {o_low:,.2f}"))
        else:
            setups.append(("Opening range (no breakout)", 0,
                           f"inside OR [{o_low:,.2f}–{o_high:,.2f}]"))

    # VWAP mean-reversion / fade: stretched vs VWAP with volume
    # Only in REGULAR mode (pre/post volume/price action is too thin/unreliable).
    if np.isfinite(vwap) and price > 0 and effective_allows["fade"]:
        z = (price - vwap) / vwap * 100.0
        if z >= settings["fade_extreme_pct"] and rvol >= settings["min_rvol"]:
            setups.append(("VWAP Fade Long", 1, f"price {z:+.1f}% above VWAP — revert"))
        elif z <= -settings["fade_extreme_pct"] and rvol >= settings["min_rvol"]:
            setups.append(("VWAP Fade Short", 1, f"price {z:+.1f}% below VWAP — revert"))
        else:
            setups.append(("VWAP reversion (mild)", 0, f"z {z:+.1f}% vs VWAP"))

    # Choose best setup by (score, abs(gap), rvol)
    best = None
    for name, sc, note in setups:
        strength = abs(gap) if np.isfinite(gap) else 0.0
        key = (sc, strength, rvol if np.isfinite(rvol) else 0.0)
        if best is None or key > best[0]:
            best = (key, name, sc, note)

    if best is None:
        return {"ticker": ticker, "ok": False, "reason": "No setups evaluated", "gates": gates}

    _, name, sc, note = best

    # Direction from setup name
    direction = 1
    lname = name.lower()
    if "short" in lname or "fade" in lname and "above" not in lname:
        # decide by price vs VWAP for fades, else from gap sign
        if "gap-and-go short" in lname or ("fade" in lname and price > vwap):
            direction = -1
        elif "fade" in lname:
            direction = 1 if price < vwap else -1
    if "gap-and-go short" in lname:
        direction = -1
    if "orb short" in lname:
        direction = -1

    # Set stop/target: ATR-based, or from OR levels for ORB
    stop = price - direction * atr if np.isfinite(atr) and atr > 0 else price * 0.99
    target = price + direction * atr * settings["target_r"]
    if "orb" in lname and np.isfinite(o_low) and np.isfinite(o_high):
        if direction == 1:
            stop = min(stop, o_low) if o_low > 0 else stop
            target = max(target, o_high + atr * 1.5)
        else:
            stop = max(stop, o_high) if o_high > 0 else stop
            target = min(target, o_low - atr * 1.5)

    # Enforce stop on correct side
    if direction == 1:
        stop = min(stop, price - 0.005)
        target = max(target, price + 0.005)
    else:
        stop = max(stop, price + 0.005)
        target = min(target, price - 0.005)

    cand = {
        "ticker": ticker,
        "ok": True,
        "name": name,
        "setup_score": sc,
        "note": note,
        "gates": gates,
        "price": price,
        "prev_close": prev,
        "gap": gap,
        "vwap": vwap,
        "atr": atr,
        "atr_pct": atr_pct,
        "atr_pct_intraday": atr_pct_intraday,
        "rvol": rvol,
        "open_low": o_low,
        "open_high": o_high,
        "sma20": sma20,
        "spread_proxy": spread_proxy,
        "age_min": age_min,
        "last_ts": ts,
        "bar_time_et": bar_time_et + " ET" if pd.notna(ts_et) else "—",
        "market_state": market_state,
        "mode": mode,
        "news": news_text,
        "short_float": short_float,
        "volume": vol_today,
        "direction": direction,
        "stop": stop,
        "target": target,
        "ts": ts,
        "daily": daily,
        "intraday": df,
    }

    # Final verdict: all gates must pass and setup must be strong (score 1)
    failed = [g for g in gates if not g["ok"]]
    if failed:
        cand["verdict"] = "NO TRADE"
        cand["verdict_reason"] = "; ".join(g["reason"] for g in failed)
    elif sc == 1:
        cand["verdict"] = "READY"
        cand["verdict_reason"] = "all gates pass + setup confirmed"
    else:
        cand["verdict"] = "WAIT"
        cand["verdict_reason"] = "setup not confirmed (score 0)"

    # Build plan only if viable
    if cand["verdict"] == "READY":
        cand["plan"] = build_plan(cand, equity, risk_pct)
    else:
        cand["plan"] = None

    return cand


def _earnings_within(ticker: str, days: int) -> Optional[int]:
    """Approx earnings date from yfinance; returns days until event or None."""
    try:
        t = yf.Ticker(ticker)
        cal = t.calendar
        if not cal:
            return None
        dates = None
        if isinstance(cal, dict):
            for k in ("Earnings Date", "earningsDate"):
                if k in cal:
                    dates = cal[k]
                    break
        elif isinstance(cal, (list, tuple)) and cal:
            dates = cal[0]
        if dates is None:
            return None
        if isinstance(dates, (list, tuple)) and dates:
            d = dates[0]
        else:
            d = dates
        if hasattr(d, "date"):
            d = d.date()
        if hasattr(d, "timetuple"):
            d = datetime(d.year, d.month, d.day)
        if not isinstance(d, datetime):
            d = datetime.strptime(str(d)[:10], "%Y-%m-%d")
        delta = (d.date() - datetime.now().date()).days
        return delta if 0 <= delta <= days else None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
def _inject_css(t: Dict) -> None:
    """Inject Today page CSS using unified design system tokens (--ds-*)."""
    bg = _c(t, "bg", "#0B0E14")
    card = _c(t, "card", "#151B26")
    header = _c(t, "header", "#1C2330")
    border = _c(t, "border", "#2A3340")
    text = _c(t, "text", "#E5E7EB")
    bright = _c(t, "bright", "#F9FAFB")
    green = _c(t, "green", "#3FB950")
    red = _c(t, "red", "#F85149")
    blue = _c(t, "blue", "#539BF5")
    yellow = _c(t, "yellow", "#DBAB09")
    sans = _sans(t)
    mono = _mono(t)

    st.markdown(f"""
    <style>
    .today-wrap {{ font-family: {sans}; color: {text}; }}
    .today-header {{
        background: linear-gradient(90deg, {card}, {header});
        border: 1px solid {border}; border-left: 4px solid {blue};
        border-radius: 10px; padding: 12px 16px; margin-bottom: 12px;
    }}
    .today-title {{ font-size: 1.15rem; font-weight: 800; color: {bright}; letter-spacing: -0.2px; }}
    .today-sub {{ font-size: 0.78rem; color: {text}; opacity: 0.7; margin-top: 2px; }}
    .today-meta {{ display:flex; gap:18px; flex-wrap:wrap; margin-top:8px; font-size:0.75rem; }}
    .today-meta .k {{ color: {text}; opacity: 0.55; }}
    .today-meta .v {{ color: {bright}; font-weight: 700; font-family: {mono}; }}

    .mag-panel {{
        background: {card}; border: 1px solid {border}; border-left: 4px solid {blue};
        border-radius: 10px; padding: 10px 14px; margin-bottom: 12px;
    }}
    .mag-title {{
        font-size: 0.8rem; font-weight: 800; text-transform: uppercase;
        letter-spacing: 0.5px; color: {bright}; margin-bottom: 8px;
    }}
    .mag-grid {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap:12px; }}
    .mag-card {{
        background: {header}; border: 1px solid {border}; border-radius: 8px;
        padding: 8px 10px;
    }}
    .mag-label {{ font-size: 0.72rem; color: {text}; opacity: 0.65; margin-bottom: 4px; }}
    .mag-value {{ font-size: 1.1rem; font-weight: 800; font-family: {mono}; margin-bottom: 2px; }}
    .mag-sub {{ font-size: 0.68rem; color: {text}; opacity: 0.5; }}

    .rail {{
        background: {card}; border: 1px solid {border}; border-radius: 10px;
        padding: 10px 12px; margin-bottom: 10px;
    }}
    .rail-title {{
        font-size: 0.72rem; font-weight: 700; text-transform: uppercase;
        letter-spacing: 0.5px; color: {bright}; margin-bottom: 6px;
    }}
    .rail-grid {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap:8px; }}
    .rail-cell {{ background: {header}; border: 1px solid {border}; border-radius: 8px; padding: 6px 8px; }}
    .rail-cell .k {{ font-size: 0.68rem; color: {text}; opacity: 0.6; }}
    .rail-cell .v {{ font-size: 0.95rem; font-weight: 700; font-family: {mono}; color: {bright}; }}

    .verdict {{ font-weight: 800; font-size: 0.78rem; padding: 2px 8px; border-radius: 999px; border: 1px solid; white-space: nowrap; }}
    .v-ready {{ color: {green}; background: {green}1a; border-color: {green}55; }}
    .v-wait {{ color: {yellow}; background: {yellow}1a; border-color: {yellow}55; }}
    .v-none {{ color: {red}; background: {red}1a; border-color: {red}55; }}

    .plan-box {{
        background: {header}; border: 1px solid {border}; border-radius: 10px;
        padding: 10px 12px; margin-top: 8px;
    }}
    .plan-row {{ display:flex; justify-content:space-between; gap:10px; padding:3px 0; font-size:0.82rem; }}
    .plan-row .k {{ color: {text}; opacity: 0.75; }}
    .plan-row .v {{ font-family: {mono}; font-weight: 700; color: {bright}; }}
    .plan-row .v.good {{ color: {green}; }}
    .plan-row .v.bad {{ color: {red}; }}

    .gate-list {{ font-size: 0.78rem; }}
    .gate-list .ok {{ color: {green}; }}
    .gate-list .no {{ color: {red}; }}
    .gate-list .wn {{ color: {yellow}; }}

    .today-table {{ width: 100%; border-collapse: collapse; font-size: 0.82rem; }}
    .today-table th {{
        text-align: left; background: {header}; color: {bright};
        font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.4px;
        padding: 7px 8px; border-bottom: 1px solid {border};
    }}
    .today-table td {{
        padding: 6px 8px; border-bottom: 0.5px solid {border}; color: {text};
        vertical-align: top;
    }}
    .today-table tr:hover td {{ background: {blue}0d; }}
    .today-table .tk {{ font-family: {mono}; font-weight: 800; color: {bright}; }}

    .banner {{
        border: 1px solid {border}; border-radius: 10px; padding: 10px 14px; margin-bottom: 10px;
    }}
    .banner-info {{ background: {card}; border-left: 4px solid {blue}; }}
    .banner-warn {{ background: {card}; border-left: 4px solid {yellow}; }}
    .banner-bad {{ background: {card}; border-left: 4px solid {red}; }}
    .banner-title {{ font-weight: 800; font-size: 0.9rem; color: {bright}; margin-bottom: 4px; }}
    .banner-body {{ font-size: 0.82rem; color: {text}; opacity: 0.9; }}
    </style>
    """, unsafe_allow_html=True)


def _verdict_badge(verdict: str) -> str:
    cls = {"READY": "v-ready", "WAIT": "v-wait", "NO TRADE": "v-none"}.get(verdict, "v-none")
    return f'<span class="verdict {cls}">{verdict}</span>'


def _fmt_money(v) -> str:
    try:
        fv = float(v)
    except (TypeError, ValueError):
        return "—"
    return f"${fv:,.2f}" if math.isfinite(fv) else "—"


def _fmt_pct(v) -> str:
    try:
        fv = float(v)
    except (TypeError, ValueError):
        return "—"
    return f"{fv:+.2f}%" if math.isfinite(fv) else "—"


def _fmt_num(v) -> str:
    try:
        fv = float(v)
    except (TypeError, ValueError):
        return "—"
    return f"{fv:,.2f}" if math.isfinite(fv) else "—"


def _fmt_age(v) -> str:
    """Data age in minutes; shows '—' when unknown/non-finite."""
    try:
        fv = float(v)
    except (TypeError, ValueError):
        return "—"
    return f"{fv:.0f} min" if math.isfinite(fv) else "—"


def render_today_page() -> None:
    """
    Entry point for the Today page. Called by the dashboard router.
    """
    t = _theme()
    _inject_css(t)

    st.markdown('<div class="today-wrap">', unsafe_allow_html=True)

    # ---- Header ----
    now_et = datetime.now(ET)
    _mode_now = st.session_state.get("_eff_mode", st.session_state.get("scan_mode", MODE_REGULAR))
    _mode_cfg = mode_config(_mode_now)
    _mode_label = _mode_cfg["label"]
    _in_reg = dtime(9, 30) <= now_et.time() <= dtime(16, 0)
    _sess_label = "OPEN" if _in_reg else ("PRE-MARKET" if now_et.time() < dtime(9, 30) else "AFTER HOURS")
    st.markdown(f"""
    <div class="today-header">
        <div class="today-title">🎯 Today — Intraday Decision Console</div>
        <div class="today-sub">Scan fresh NASDAQ-100 + S&amp;P 500, apply hard gates, get a plan with a fixed exit.</div>
        <div class="today-meta">
            <span><span class="k">Time (ET)</span> <span class="v">{now_et.strftime('%H:%M:%S')}</span></span>
            <span><span class="k">Mode</span> <span class="v">{_mode_label} ({_sess_label})</span></span>
            <span><span class="k">Setup focus</span> <span class="v">{_mode_cfg['allowed']['gap'] and 'Gap' or ''}{_mode_cfg['allowed']['orb'] and ' · ORB' or ''}{_mode_cfg['allowed']['fade'] and ' · Fade' or ''}</span></span>
            <span><span class="k">Universe</span> <span class="v">{len(UNIVERSE)}</span></span>
            <span><span class="k">Last refresh</span> <span class="v">{now_et.strftime('%H:%M:%S')} ET</span></span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # ---- Session state defaults ----
    defaults = {
        "equity": 100_000.0,
        "risk_pct": 0.005,          # 0.5% per trade
        "max_positions": 3,
        "daily_loss_limit_pct": 0.02,  # stop after -2% on the day
        "open_risk_usd": 0.0,       # user-set from open positions
        "interval": "5m",
        "period": "1d",
        "max_age_minutes": 10,
        "min_rvol": 1.2,
        "max_spread_proxy": 0.015,
        "gap_min": 1.0,
        "target_r": 2.0,
        "fade_extreme_pct": 3.0,
        "time_stop_minutes": 120,
        "strict_earnings": False,
        "earnings_strict_days": EARNS_STRICT_DAYS,
        "enable_gap": True,
        "enable_orb": True,
        "enable_fade": True,
        "scan_mode": MODE_REGULAR,
        "follow_clock": True,
        "auto_refresh": False,
        "auto_refresh_seconds": 60,
        "next_transition_in": None,
        "last_mode": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    # ---- Market-at-a-Glance panel ----
    @st.cache_data(ttl=60, show_spinner=False)
    def _mag_snapshot():
        try:
            spy = yf.download("SPY", period="260d", interval="1d", progress=False, auto_adjust=True)
            if isinstance(spy.columns, pd.MultiIndex):
                spy.columns = spy.columns.get_level_values(0)
            spy_close = float(spy["Close"].iloc[-1]) if not spy.empty else None
            spy_sma200 = float(spy["Close"].rolling(200).mean().iloc[-1]) if not spy.empty and len(spy) >= 200 else None
            spy_bullish = spy_close > spy_sma200 if spy_close is not None and spy_sma200 is not None else None
        except Exception:
            spy_close = spy_sma200 = None
            spy_bullish = None

        breadth_pct = 0.0
        adv = dec = 0
        for tkr in UNIVERSE[:50]:
            try:
                d = yf.download(tkr, period="60d", interval="1d", progress=False, auto_adjust=True)
                if isinstance(d.columns, pd.MultiIndex):
                    d.columns = d.columns.get_level_values(0)
                if d.empty:
                    continue
                px = float(d["Close"].iloc[-1])
                sma50 = float(d["Close"].rolling(50).mean().iloc[-1]) if len(d) >= 50 else px
                if px > sma50:
                    adv += 1
                else:
                    dec += 1
            except Exception:
                continue
        total = adv + dec
        breadth_pct = round(adv / total * 100, 1) if total else 0.0

        return {
            "breadth_pct": breadth_pct,
            "adv": adv,
            "dec": dec,
            "spy_close": spy_close,
            "spy_sma200": spy_sma200,
            "spy_phase": "Bullish" if spy_bullish is True else ("Bearish" if spy_bullish is False else "N/A"),
        }

    _mag = _mag_snapshot()
    _breadth_color = "#00d4aa" if _mag["breadth_pct"] >= 40 else ("#ffb74d" if _mag["breadth_pct"] >= 20 else "#ff6b6b")
    _spy_color = "#00d4aa" if _mag["spy_phase"] == "Bullish" else ("#ff6b6b" if _mag["spy_phase"] == "Bearish" else "#ffb74d")

    st.markdown(f"""
    <div class="mag-panel">
        <div class="mag-title">Market-at-a-Glance</div>
        <div class="mag-grid">
            <div class="mag-card">
                <div class="mag-label">Breadth %</div>
                <div class="mag-value" style="color:{_breadth_color}">{_mag['breadth_pct']:.1f}%</div>
                <div class="mag-sub">{_mag['adv']} advancing / {_mag['dec']} declining (top 50)</div>
            </div>
            <div class="mag-card">
                <div class="mag-label">SPY Phase</div>
                <div class="mag-value" style="color:{_spy_color}">{_mag['spy_phase']}</div>
                <div class="mag-sub">price vs 200-day MA</div>
            </div>
            <div class="mag-card">
                <div class="mag-label">Active Signals</div>
                <div class="mag-value" style="color:#58a6ff">—</div>
                <div class="mag-sub">signals from screener universe</div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # ---- Controls (sidebar) ----
    with st.sidebar:
        st.markdown("### ⚙️ Trading Controls")
        st.session_state.equity = st.number_input("Account Equity", min_value=1000.0, value=float(st.session_state.equity), step=1000.0, format="%.0f")
        st.session_state.risk_pct = st.slider("Risk per trade (% of equity)", 0.10, 2.0, float(st.session_state.risk_pct * 100), 0.10) / 100.0
        st.session_state.max_positions = st.slider("Max open positions", 1, 6, int(st.session_state.max_positions))
        st.session_state.daily_loss_limit_pct = st.slider("Daily loss limit (% of equity)", 0.5, 10.0, float(st.session_state.daily_loss_limit_pct * 100), 0.5) / 100.0
        st.session_state.open_risk_usd = st.number_input(
            "Open risk (USD) from live positions",
            min_value=0.0,
            value=float(st.session_state.get("today_open_risk", 0.0)) or float(st.session_state.get("open_risk_usd", 0.0)),
            step=50.0, format="%.0f",
        )

        st.markdown("### 🕘 Scan Mode")
        st.session_state.follow_clock = st.checkbox("Follow clock (auto by time of day)",
                                                   value=bool(st.session_state.follow_clock))
        mode_opts = [MODE_PRE, MODE_REGULAR, MODE_AFTER]
        if not st.session_state.follow_clock:
            st.session_state.scan_mode = st.selectbox(
                "Scan mode", mode_opts, index=mode_opts.index(st.session_state.scan_mode),
            )
        # Resolve effective mode and apply its data config
        eff_mode = resolve_scan_mode(bool(st.session_state.follow_clock), st.session_state.scan_mode)
        st.session_state["_eff_mode"] = eff_mode
        _cfg = mode_config(eff_mode)
        st.session_state.interval = _cfg["interval"]
        st.session_state.period = _cfg["period"]
        st.session_state.max_age_minutes = _cfg["max_age_minutes"]
        st.session_state.mode = eff_mode
        st.session_state.prepost = _cfg["prepost"]

        st.markdown("### 📊 Data")
        st.caption(f"Mode: **{_cfg['label']}** · {_cfg['interval']} bars · "
                   f"prepost={'on' if _cfg['prepost'] else 'off'} · max age {_cfg['max_age_minutes']} min")
        if not st.session_state.follow_clock:
            st.session_state.interval = st.selectbox("Intraday bar", ["1m", "5m", "15m"],
                                                    index=["1m", "5m", "15m"].index(st.session_state.interval),
                                                    key="today_interval")
            st.session_state.period = st.selectbox("History period", ["1d", "5d"], index=0, key="today_period")
            st.session_state.max_age_minutes = st.slider("Max data age (min)", 1, 120,
                                                        int(st.session_state.max_age_minutes))

        st.markdown("### 🎯 Setup Settings")
        st.session_state.enable_gap = st.checkbox("Gap-and-go", value=bool(st.session_state.enable_gap))
        st.session_state.enable_orb = st.checkbox("Opening-range breakout", value=bool(st.session_state.enable_orb))
        st.session_state.enable_fade = st.checkbox("VWAP fade / mean-reversion", value=bool(st.session_state.enable_fade))
        st.session_state.gap_min = st.slider("Min gap %", 0.25, 10.0, float(st.session_state.gap_min), 0.25)
        st.session_state.min_rvol = st.slider("Min RVOL", 0.5, 5.0, float(st.session_state.min_rvol), 0.1)
        st.session_state.max_spread_proxy = st.slider("Max range/close (proxy)", 0.005, 0.05, float(st.session_state.max_spread_proxy), 0.001)
        st.session_state.target_r = st.slider("Target (R multiple)", 1.0, 5.0, float(st.session_state.target_r), 0.5)
        st.session_state.fade_extreme_pct = st.slider("Fade extreme (% from VWAP)", 1.0, 10.0, float(st.session_state.fade_extreme_pct), 0.5)
        st.session_state.time_stop_minutes = st.slider("Time stop (min)", 30, 480, int(st.session_state.time_stop_minutes), 30)

        st.markdown("### 🛡️ Risk & Events")
        st.session_state.strict_earnings = st.checkbox("Strict: block if earnings/event soon", value=bool(st.session_state.strict_earnings))
        st.session_state.earnings_strict_days = st.slider("Event window (days)", 1, 10, int(st.session_state.earnings_strict_days))

        st.markdown("---")
        st.session_state.auto_refresh = st.checkbox("Auto-refresh (re-scan periodically)",
                                                   value=bool(st.session_state.auto_refresh))
        if st.session_state.auto_refresh:
            st.session_state.auto_refresh_seconds = st.slider(
                "Auto-rescan every (sec)", 15, 600, int(st.session_state.auto_refresh_seconds), 15)
        if st.button("🔄 Scan Now", type="primary", use_container_width=True):
            st.cache_data.clear()
            st.session_state["today_scan_nonce"] = st.session_state.get("today_scan_nonce", 0) + 1
        st.caption("Scan refreshes fresh yfinance data. Raises on API limits if run too often.")

    # ---- Auto-refresh + session-transition countdown ----
    _now_dt = datetime.now(ET)
    _eff_now = st.session_state.get("_eff_mode", st.session_state.get("scan_mode", MODE_REGULAR))
    _cfg_now = mode_config(_eff_now)

    if st.session_state.get("auto_refresh"):
        _install_auto_refresh()
        st.caption(f"Auto-rescan every {int(st.session_state.auto_refresh_seconds)}s "
                   f"(mode: {_cfg_now['label']}).")

    # Prominent countdown when a session transition is imminent
    _trans = _next_session_transition(_now_dt) if st.session_state.get("follow_clock") else None
    _is_imminent = bool(_trans and (_trans[1] - _now_dt).total_seconds() <= 600)
    if _trans is not None:
        _kind, _target = _trans
        _cd = _fmt_countdown(_target, _now_dt)
        _label = "Open" if _kind == "open" else "Close"
        _focus = ("Gap-and-go only" if not (_cfg_now["allowed"]["orb"] or _cfg_now["allowed"]["fade"])
                  else ("All setups" if (_cfg_now["allowed"]["orb"] and _cfg_now["allowed"]["fade"]) else "Partial setups"))
        _cls = "banner-warn" if _is_imminent else "banner-info"
        _auto_txt = ("Auto-rescan active near the transition." if st.session_state.get("auto_refresh")
                     else "Auto-rescan is off; press Scan Now to refresh.")
        st.markdown(f"""
        <div class="banner {_cls}">
            <div class="banner-title">⏱ Next session {_label}: {_cd} (now {_now_dt.strftime('%H:%M')} ET)</div>
            <div class="banner-body">
                Mode is **{_cfg_now['label']}**. Setups available: {_focus}. {_auto_txt}
            </div>
        </div>
        """, unsafe_allow_html=True)

    # ---- Risk rail ----
    equity = float(st.session_state.equity)
    risk_pct = float(st.session_state.risk_pct)
    max_pos = int(st.session_state.max_positions)
    loss_limit = float(st.session_state.daily_loss_limit_pct)
    # Open risk can be set manually (sidebar) or accumulated by simulated fills
    open_risk = float(st.session_state.get("today_open_risk", 0.0)) or float(st.session_state.get("open_risk_usd", 0.0))

    daily_pnl_pct = st.session_state.get("today_pnl_pct", 0.0)
    kill_switch = daily_pnl_pct <= -loss_limit * 100

    rail_items = [
        ("Equity", _fmt_money(equity)),
        ("Risk / trade", f"{risk_pct*100:.2f}%"),
        ("Max positions", str(max_pos)),
        ("Open risk", _fmt_money(open_risk)),
        ("Open risk %", f"{(open_risk/equity*100) if equity else 0:.2f}%"),
        ("Daily P&L", f"{daily_pnl_pct:+.2f}%"),
        ("Day limit", f"-{loss_limit*100:.1f}%"),
        ("Status", "KILL SWITCH" if kill_switch else "ACTIVE"),
    ]
    def _rail_cell(k: str, v: str) -> str:
        color = ""
        if k == "Status" and kill_switch:
            color = f' style="color:{_down(t, "")}"'
        return (f'<div class="rail-cell"><div class="k">{k}</div>'
                f'<div class="v"{color}>{v}</div></div>')

    cells = "".join(_rail_cell(k, v) for k, v in rail_items)
    st.markdown(f'<div class="rail"><div class="rail-title">📊 Risk Rail</div><div class="rail-grid">{cells}</div></div>', unsafe_allow_html=True)

    if kill_switch:
        st.markdown("""
        <div class="banner banner-bad">
            <div class="banner-title">🛑 Daily loss limit hit — no new risk</div>
            <div class="banner-body">
                The session is stopped for new positions. Exit or manage open risk per your plan.
                Reset when the next trading day begins (or override only if you have a documented reason).
            </div>
        </div>
        """, unsafe_allow_html=True)

    if open_risk / equity > risk_pct * max_pos:
        st.markdown("""
        <div class="banner banner-warn">
            <div class="banner-title">⚠️ Open risk approaching/exceeding configured max</div>
            <div class="banner-body">
                Reduce size or close the weakest setup before adding more risk.
            </div>
        </div>
        """, unsafe_allow_html=True)

    # ---- Scan ----
    nonce = st.session_state.get("today_scan_nonce", 0)
    st.session_state.setdefault("today_candidates", [])
    st.session_state.setdefault("today_meta", {})

    if nonce == 0 or st.session_state.get("today_scan_ran") != nonce:
        st.session_state["today_scan_ran"] = nonce
        _eff = st.session_state.get("_eff_mode", st.session_state.get("scan_mode", MODE_REGULAR))
        _cfg = mode_config(_eff)
        with st.spinner(f"Scanning {len(UNIVERSE)} tickers ({_cfg['label']} mode, {_cfg['interval']} bars)…"):
            cands = []
            for i, tk in enumerate(UNIVERSE):
                try:
                    cand = analyze_ticker(tk, st.session_state, equity, risk_pct)
                    if cand.get("ok"):
                        cands.append(cand)
                except Exception:
                    continue
                if (i + 1) % 25 == 0:
                    st.caption(f"Scanned {i+1}/{len(UNIVERSE)}…")

            # Rank: READY first, then WAIT, then NO TRADE; within that by score then RVOL
            rank_order = {"READY": 0, "WAIT": 1, "NO TRADE": 2}
            for c in cands:
                c["_rank"] = rank_order.get(c.get("verdict"), 3)
                c["_key"] = (c["_rank"], c.get("setup_score", 0), c.get("rvol", 0) if np.isfinite(c.get("rvol", 0)) else 0.0)
            cands.sort(key=lambda c: c["_key"], reverse=True)

            st.session_state["today_candidates"] = cands
            st.session_state["today_meta"] = {"count": len(cands), "scan_time": now_et.isoformat(),
                                             "mode": _eff}

    cands = st.session_state["today_candidates"]
    meta = st.session_state.get("today_meta", {})

    # ---- Summary strip ----
    ready = [c for c in cands if c.get("verdict") == "READY"]
    wait = [c for c in cands if c.get("verdict") == "WAIT"]
    no_trade = [c for c in cands if c.get("verdict") == "NO TRADE"]
    _eff_mode = meta.get("mode", st.session_state.get("_eff_mode", MODE_REGULAR))
    _cfg_now = mode_config(_eff_mode)
    _focus_txt = "Gap-and-go only" if not (_cfg_now["allowed"]["orb"] or _cfg_now["allowed"]["fade"]) else \
                 ("All setups" if (_cfg_now["allowed"]["orb"] and _cfg_now["allowed"]["fade"]) else "Partial setups")
    st.markdown(f"""
    <div class="rail">
        <div class="rail-title">🕘 Mode: {_cfg_now['label']} · {_focus_txt} · {_cfg_now['interval']} bars · prepost {'on' if _cfg_now['prepost'] else 'off'}</div>
        <div class="rail-grid">
            <div class="rail-cell"><div class="k">Tickers scanned (data ok)</div><div class="v">{len(cands)}</div></div>
            <div class="rail-cell"><div class="k">READY</div><div class="v" style="color:{_up(t,'')}">{len(ready)}</div></div>
            <div class="rail-cell"><div class="k">WAIT</div><div class="v" style="color:{_c(t,'yellow','#DBAB09')}">{len(wait)}</div></div>
            <div class="rail-cell"><div class="k">NO TRADE</div><div class="v" style="color:{_down(t,'')}">{len(no_trade)}</div></div>
            <div class="rail-cell"><div class="k">Scan time</div><div class="v">{meta.get('scan_time','—')}</div></div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    if _eff_mode in (MODE_PRE, MODE_AFTER):
        st.markdown("""
        <div class="banner banner-info">
            <div class="banner-title">Pre/post-market scan mode</div>
            <div class="banner-body">
                Outside the regular session, gap-vs-prior-close is the main actionable signal;
                opening-range and VWAP-fade setups are not evaluated (no formed opening range / thin volume).
                Data is fetched with pre/post market bars, and a larger staleness allowance is used
                because pre/post volume is thinner. Real entries should wait for the regular session.
            </div>
        </div>
        """, unsafe_allow_html=True)

    # ---- Morning Routine Checklist (persisted per calendar day) ----
    today_str = datetime.now().strftime("%Y-%m-%d")
    routine_state = _load_routine(today_str)
    with st.expander("✅ Morning Routine", expanded=True):
        st.markdown('<div class="rail">', unsafe_allow_html=True)
        _all_done = True
        for _key, _label in ROUTINE_STEPS:
            _val = st.checkbox(_label, key=f"routine_{today_str}_{_key}",
                               value=routine_state.get(_key, False))
            if not _val:
                _all_done = False
            # Persist on every change (also persists when re-rendered with same value)
            if routine_state.get(_key, False) != _val:
                routine_state[_key] = _val
                _save_routine(today_str, routine_state)
        # Quick actions
        _c1, _c2, _c3 = st.columns(3)
        with _c1:
            if st.button("Reset today's checks", key="routine_reset"):
                routine_state = {k: False for k, _ in ROUTINE_STEPS}
                _save_routine(today_str, routine_state)
                st.rerun()
        with _c2:
            st.caption(f"{sum(routine_state.values())}/{len(ROUTINE_STEPS)} checked"
                       + (" — all done" if _all_done else ""))
        with _c3:
            st.caption(f"Date: {today_str}")
        st.markdown('</div>', unsafe_allow_html=True)
        if _all_done:
            st.success("Morning routine complete for today. Proceed with the scan.")

    # ---- Candidate table ----
    st.markdown("### Candidates (ranked: READY → WAIT → NO TRADE)")
    if not cands:
        st.info("No candidates with sufficient data yet. Press **Scan Now** (or wait for intraday bars to populate).")
        st.markdown('</div>', unsafe_allow_html=True)
        return

    # Build table HTML
    rows_html = []
    for c in cands:
        name = c.get("name", "")
        verdict = c.get("verdict", "NO TRADE")
        vbadge = _verdict_badge(verdict)
        gap = c.get("gap", float("nan"))
        gap_s = _fmt_pct(gap) if np.isfinite(gap) else "—"
        price = c.get("price", float("nan"))
        rvol = c.get("rvol", float("nan"))
        atr_pct = c.get("atr_pct", float("nan"))
        stop = c.get("stop", float("nan"))
        target = c.get("target", float("nan"))
        rr = (abs(target - price) / abs(price - stop)) if (np.isfinite(stop) and np.isfinite(target) and abs(price - stop) > 0) else float("nan")

        # Gate summary
        gate_short = []
        for g in c.get("gates", []):
            if g["ok"]:
                gate_short.append("✅")
            else:
                gate_short.append("❌")
        gates_txt = " ".join(gate_short)

        # Plan summary if ready
        plan_txt = ""
        if c.get("plan") and verdict == "READY":
            p = c["plan"]
            plan_txt = f'{_fmt_money(p["entry"])} / stop {_fmt_money(p["stop"])} / tgt {_fmt_money(p["target"])} · {p["shares"]:,} sh · R:R {p["rr"]:.2f}'

        rows_html.append(
            "<tr>"
            f'<td class="tk">{c.get("ticker","")}</td>'
            f'<td>{name}<br><span style="opacity:0.6;font-size:0.72rem;">{c.get("note","")}</span></td>'
            f'<td>{gap_s}</td>'
            f'<td>{_fmt_money(price)}</td>'
            f'<td>{_fmt_num(rvol)}x</td>'
            f'<td>{_fmt_pct(atr_pct)}</td>'
            f'<td>{gates_txt}</td>'
            f'<td>{vbadge}</td>'
            f'<td style="font-size:0.72rem;">{plan_txt or c.get("verdict_reason","")}</td>'
            "</tr>"
        )

    st.markdown(
        '<table class="today-table"><thead><tr>'
        '<th>Ticker</th><th>Setup / note</th><th>Gap</th><th>Price</th>'
        '<th>RVOL</th><th>ATR%</th><th>Gates</th><th>Verdict</th><th>Plan / reason</th>'
        '</tr></thead><tbody>' + "".join(rows_html) + '</tbody></table>',
        unsafe_allow_html=True,
    )

    # ---- Decision panel ----
    st.markdown("### Decision panel — click a candidate (select below)")
    options = [c["ticker"] for c in cands if c.get("verdict") == "READY"] or [c["ticker"] for c in cands]
    if not options:
        st.info("No candidates selected yet.")
        st.markdown('</div>', unsafe_allow_html=True)
        return

    sel = st.selectbox("Ticker", options, index=0, key="today_selected")
    cand = next((c for c in cands if c.get("ticker") == sel), None)
    if cand is None:
        st.markdown('</div>', unsafe_allow_html=True)
        return

    # Detail header
    direction = cand.get("direction", 1)
    dir_word = "LONG" if direction == 1 else "SHORT"
    dir_color = _up(t, "") if direction == 1 else _down(t, "")
    st.markdown(f"""
    <div class="rail">
        <div class="rail-grid">
            <div class="rail-cell"><div class="k">Ticker</div><div class="v">{cand.get("ticker","")}</div></div>
            <div class="rail-cell"><div class="k">Setup</div><div class="v">{cand.get("name","")}</div></div>
            <div class="rail-cell"><div class="k">Direction</div><div class="v" style="color:{dir_color}">{dir_word}</div></div>
            <div class="rail-cell"><div class="k">Price</div><div class="v">{_fmt_money(cand.get("price"))}</div></div>
            <div class="rail-cell"><div class="k">VWAP</div><div class="v">{_fmt_money(cand.get("vwap"))}</div></div>
            <div class="rail-cell"><div class="k">ATR%</div><div class="v">{_fmt_pct(cand.get("atr_pct"))}</div></div>
            <div class="rail-cell"><div class="k">RVOL</div><div class="v">{_fmt_num(cand.get("rvol"))}x</div></div>
            <div class="rail-cell"><div class="k">Gap</div><div class="v">{_fmt_pct(cand.get("gap"))}</div></div>
            <div class="rail-cell"><div class="k">Open range</div><div class="v">{_fmt_money(cand.get("open_low"))} – {_fmt_money(cand.get("open_high"))}</div></div>
            <div class="rail-cell"><div class="k">Data age</div><div class="v">{_fmt_age(cand.get("age_min"))}</div></div>
            <div class="rail-cell"><div class="k">Last bar (ET)</div><div class="v">{cand.get("bar_time_et", "—")}</div></div>
            <div class="rail-cell"><div class="k">Market state</div><div class="v">{cand.get("market_state", "—")}</div></div>
            <div class="rail-cell"><div class="k">Scan mode</div><div class="v">{cand.get("mode", "—")}</div></div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Gates detail
    st.markdown("**Gates**")
    gate_html = "".join(
        f'<div class="gate-list"><span class="{"ok" if g["ok"] else "no"}">{"✅" if g["ok"] else "❌"}</span> '
        f'<b>{g["name"]}</b> — {g["reason"]}</div>'
        for g in cand.get("gates", [])
    )
    st.markdown(gate_html, unsafe_allow_html=True)

    # Plan
    if cand.get("plan") and cand.get("verdict") == "READY":
        p = cand["plan"]
        st.markdown("**Plan (fixed exit)**")
        exit_rule = "Exit at target (R), time stop, or invalidation — whichever first."
        st.markdown(f"""
        <div class="plan-box">
            <div class="plan-row"><span class="k">Direction</span><span class="v">{dir_word}</span></div>
            <div class="plan-row"><span class="k">Entry</span><span class="v">{_fmt_money(p["entry"])}</span></div>
            <div class="plan-row"><span class="k">Stop (structure/ATR)</span><span class="v bad">{_fmt_money(p["stop"])}</span></div>
            <div class="plan-row"><span class="k">Target ({cand.get("target_r", 2.0):.1f}R)</span><span class="v good">{_fmt_money(p["target"])}</span></div>
            <div class="plan-row"><span class="k">Shares (risk-based)</span><span class="v">{p["shares"]:,}</span></div>
            <div class="plan-row"><span class="k">Risk per share</span><span class="v">{_fmt_money(p["risk_per_share"])}</span></div>
            <div class="plan-row"><span class="k">Risk at stop</span><span class="v">{_fmt_money(p["risk_dollars"])}</span></div>
            <div class="plan-row"><span class="k">Notional</span><span class="v">{_fmt_money(p["notional"])}</span></div>
            <div class="plan-row"><span class="k">Reward / risk</span><span class="v good">{p["rr"]:.2f}</span></div>
            <div class="plan-row"><span class="k">Time stop</span><span class="v">{p["time_stop_minutes"]} min</span></div>
            <div class="plan-row"><span class="k">Exit rule</span><span class="v">{exit_rule}</span></div>
            <div class="plan-row"><span class="k">Invalidation</span><span class="v bad">Close beyond stop (long: below stop; short: above stop) or timeframe close defeats the setup</span></div>
            <div class="plan-row"><span class="k">Profit target</span><span class="v good">{_fmt_money(p["target"])}</span></div>
            <div class="plan-row"><span class="k">Stop-loss (hard)</span><span class="v bad">{_fmt_money(p["stop"])}</span></div>
        </div>
        """, unsafe_allow_html=True)

        # Actions
        col1, col2, col3 = st.columns(3)
        with col1:
            if st.button("✅ Log Plan (paper)", use_container_width=True, key="log_plan"):
                _log_trade_plan(cand, p, "paper")
                st.success("Plan logged to trade journal.")
        with col2:
            if st.button("📈 Mark Filled", use_container_width=True, key="mark_filled"):
                _log_trade_fill(cand, p)
                st.success("Filled and open risk updated (simulated).")
        with col3:
            if st.button("🛑 Exit Now (simulated)", use_container_width=True, key="exit_now"):
                _log_trade_exit(cand, p, "manual")
                st.success("Exit logged.")
    else:
        st.markdown(f"""
        <div class="banner banner-warn">
            <div class="banner-title">No plan yet — {cand.get("verdict","NO TRADE")}</div>
            <div class="banner-body">{cand.get("verdict_reason","")}</div>
        </div>
        """, unsafe_allow_html=True)

    # News / context
    if cand.get("news"):
        st.markdown("**Recent news**")
        st.markdown(f'<div style="font-size:0.78rem;opacity:0.85;">{cand["news"]}</div>', unsafe_allow_html=True)

    # Mini chart (price + VWAP-ish) if intraday available
    intra = cand.get("intraday")
    if intra is not None and not intra.empty:
        try:
            fig = go.Figure()
            fig.add_trace(go.Candlestick(
                x=intra.index, open=intra["Open"], high=intra["High"],
                low=intra["Low"], close=intra["Close"], name="Price",
            ))
            # VWAP line approximated by cumulative VWAP of the bars
            tp = (intra["High"] + intra["Low"] + intra["Close"]) / 3.0
            vol = intra["Volume"].replace(0, np.nan)
            vwap_series = (tp * vol).cumsum() / vol.cumsum() if vol.notna().any() else intra["Close"]
            fig.add_trace(go.Scatter(x=intra.index, y=vwap_series, name="VWAP", line=dict(color=_c(t,'yellow','#DBAB09'), width=1.5)))
            if np.isfinite(cand.get("vwap", float("nan"))):
                fig.add_hline(y=cand["vwap"], line_dash="dot", line_color=_c(t,'yellow','#DBAB09'), annotation_text="VWAP")
            fig.add_hline(y=cand.get("stop", float("nan")), line_dash="dash", line_color=_down(t, ""), annotation_text="Stop")
            fig.add_hline(y=cand.get("target", float("nan")), line_dash="dash", line_color=_up(t, ""), annotation_text="Target")
            fig.update_layout(
                height=360, margin=dict(l=0, r=0, t=10, b=0),
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                xaxis_rangeslider_visible=False, legend=dict(orientation="h", y=1.1),
                template="plotly_dark" if t.get("plotly") == "plotly_dark" else "plotly_white",
            )
            fig.update_xaxes(showgrid=False)
            fig.update_yaxes(showgrid=True, gridcolor=_c(t, "grid", "#2A3340"))
            st.plotly_chart(fig, use_container_width=True, key=f"today_chart_{sel}")
        except Exception as e:
            st.caption(f"Chart unavailable: {e}")

    # ---- Expectancy & Analytics Panel ----
    render_analytics_panel(t)

    st.markdown('</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Journal integration (persists to a local JSON/CSV so plans and outcomes
# can be reviewed later; swap for the existing trade_journal if preferred)
# ---------------------------------------------------------------------------
_JOURNAL_PATH = Path("data") / "today_journal.csv"


def _ensure_journal() -> None:
    if not _JOURNAL_PATH.exists():
        _JOURNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(columns=[
            "ts", "ticker", "verdict", "setup", "direction", "entry", "stop", "target",
            "shares", "risk_dollars", "rr", "exit_type", "exit_price", "pnl", "note",
        ]).to_csv(_JOURNAL_PATH, index=False)


# ---------------------------------------------------------------------------
# Morning Routine persistence (per-calendar-day)
# ---------------------------------------------------------------------------
_ROUTINE_PATH = Path("data") / "today_routine.json"

# Stable keys + labels for each routine step. Keys are used as the storage
# identifiers; labels are what the user sees.
ROUTINE_STEPS: List[Tuple[str, str]] = [
    ("equity", "Check account equity & risk settings in sidebar"),
    ("freshness", "Verify connectivity & data age in header"),
    ("scan", "Scan for READY candidates"),
    ("events", "Confirm 'No binary event' gate for target tickers"),
    ("plan", "Validate plan R:R & stop-loss levels"),
    ("risk", "Check open risk & daily loss limit"),
]


def _routine_file_path() -> Path:
    """Directory may not exist yet; ensure it before reading/writing."""
    _ROUTINE_PATH.parent.mkdir(parents=True, exist_ok=True)
    return _ROUTINE_PATH


def _load_routine(date_str: str) -> Dict[str, bool]:
    """Load the check state for a given calendar date (YYYY-MM-DD)."""
    p = _routine_file_path()
    if not p.exists():
        return {k: False for k, _ in ROUTINE_STEPS}
    try:
        import json
        with open(p) as f:
            data = json.load(f)
        day = data.get(date_str, {})
        # Only return keys we know; unknown keys are ignored.
        return {k: bool(day.get(k, False)) for k, _ in ROUTINE_STEPS}
    except Exception:
        return {k: False for k, _ in ROUTINE_STEPS}


def _save_routine(date_str: str, state: Dict[str, bool]) -> None:
    """Persist check state for a date, preserving other days' entries."""
    p = _routine_file_path()
    data = {}
    if p.exists():
        try:
            import json
            with open(p) as f:
                data = json.load(f)
        except Exception:
            data = {}
    data[date_str] = {k: bool(state.get(k, False)) for k, _ in ROUTINE_STEPS}
    # Keep the file from growing unbounded: retain the last 30 days.
    try:
        days = sorted(data.keys(), reverse=True)[:30]
        data = {d: data[d] for d in days}
    except Exception:
        pass
    try:
        import json
        with open(p, "w") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def _log_trade_plan(cand: Dict, plan: Dict, mode: str = "paper") -> None:
    """Log a pre-trade plan to the CSV (decision record)."""
    _ensure_journal()
    row = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "ticker": cand.get("ticker"),
        "verdict": cand.get("verdict"),
        "setup": cand.get("name"),
        "direction": plan.get("direction"),
        "entry": plan.get("entry"),
        "stop": plan.get("stop"),
        "target": plan.get("target"),
        "shares": plan.get("shares"),
        "risk_dollars": plan.get("risk_dollars"),
        "rr": plan.get("rr"),
        "exit_type": "plan",
        "exit_price": None,
        "pnl": None,
        "note": f"mode={mode}",
    }
    pd.DataFrame([row]).to_csv(_JOURNAL_PATH, mode="a", header=False, index=False)


def _trade_journal_module():
    """Lazily import the shared SQLite trade journal (real expectancy stats)."""
    try:
        import trade_journal as tj  # same directory (streamlit-app)
        if not hasattr(tj, "init_journal"):
            return None
        tj.init_journal()
        return tj
    except Exception:
        return None


def _log_trade_fill(cand: Dict, plan: Dict) -> Optional[int]:
    """
    Record a fill in the shared SQLite journal (open position).
    Returns the trade_id so the exit can update the same row.
    """
    tj = _trade_journal_module()
    tid = None
    if tj is not None:
        try:
            tid = tj.add_trade(
                ticker=cand.get("ticker", ""),
                entry_date=datetime.now().date().isoformat(),
                exit_date=None,
                entry_price=float(plan.get("entry") or 0),
                exit_price=None,  # open until _log_trade_exit
                shares=int(plan.get("shares") or 0),
                direction="LONG" if plan.get("direction") == 1 else "SHORT",
                strategy="Today Console",
                setup=cand.get("name", ""),
                notes=f"verdict={cand.get('verdict')} rr={plan.get('rr'):.2f} risk=${plan.get('risk_dollars', 0):.2f}",
                signal_score=None,
                signal_rr=float(plan.get("rr")) if plan.get("rr") is not None else None,
            )
        except Exception:
            tid = None

    # Always mirror to CSV too (simple, portable record)
    _ensure_journal()
    row = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "ticker": cand.get("ticker"),
        "verdict": cand.get("verdict"),
        "setup": cand.get("name"),
        "direction": plan.get("direction"),
        "entry": plan.get("entry"),
        "stop": plan.get("stop"),
        "target": plan.get("target"),
        "shares": plan.get("shares"),
        "risk_dollars": plan.get("risk_dollars"),
        "rr": plan.get("rr"),
        "exit_type": "fill",
        "exit_price": None,
        "pnl": None,
        "note": f"filled at entry; journal_id={tid}",
    }
    pd.DataFrame([row]).to_csv(_JOURNAL_PATH, mode="a", header=False, index=False)

    # Simulate open risk for this position
    st.session_state["today_open_risk"] = st.session_state.get("today_open_risk", 0.0) + (plan.get("risk_dollars") or 0.0)
    st.session_state["today_open_pos"] = st.session_state.get("today_open_pos", 0) + 1
    if tid is not None:
        st.session_state.setdefault("today_trade_ids", {})[cand.get("ticker")] = tid
    return tid


def _log_trade_exit(cand: Dict, plan: Dict, reason: str = "manual", exit_price: Optional[float] = None) -> bool:
    """
    Close the position in the shared SQLite journal (updates P&L) and mirror
    to CSV. Returns True if the SQLite journal was updated.
    """
    tj = _trade_journal_module()
    tid = st.session_state.get("today_trade_ids", {}).get(cand.get("ticker"))
    ok = False
    if tj is not None and tid is not None:
        try:
            xp = float(exit_price) if exit_price is not None else float(plan.get("entry") or 0)
            # compute realized pnl for the CSV mirror and journal notes
            shares = int(plan.get("shares") or 0)
            direction = int(plan.get("direction") or 1)
            entry = float(plan.get("entry") or 0)
            pnl = (xp - entry) * shares * direction
            tj.update_trade_exit(
                trade_id=int(tid),
                exit_date=datetime.now().date().isoformat(),
                exit_price=xp,
                notes=f"exit_{reason} pnl=${pnl:.2f}",
            )
            ok = True
        except Exception:
            ok = False

    _ensure_journal()
    xp_out = exit_price if exit_price is not None else None
    row = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "ticker": cand.get("ticker"),
        "verdict": cand.get("verdict"),
        "setup": cand.get("name"),
        "direction": plan.get("direction"),
        "entry": plan.get("entry"),
        "stop": plan.get("stop"),
        "target": plan.get("target"),
        "shares": plan.get("shares"),
        "risk_dollars": plan.get("risk_dollars"),
        "rr": plan.get("rr"),
        "exit_type": f"exit_{reason}",
        "exit_price": xp_out,
        "pnl": (None if (xp_out is None) else (xp_out - float(plan.get("entry") or 0)) * int(plan.get("shares") or 0) * int(plan.get("direction") or 1)),
        "note": f"journal_id={tid}",
    }
    pd.DataFrame([row]).to_csv(_JOURNAL_PATH, mode="a", header=False, index=False)

    # Clear open-risk tracking for this ticker
    st.session_state["today_open_pos"] = max(0, st.session_state.get("today_open_pos", 1) - 1)
    st.session_state["today_open_risk"] = max(0.0, st.session_state.get("today_open_risk", 0.0) - (plan.get("risk_dollars") or 0.0))
    st.session_state.get("today_trade_ids", {}).pop(cand.get("ticker"), None)
    return ok


# ---------------------------------------------------------------------------
# Backtest & Analytics
# ---------------------------------------------------------------------------
def _analyze_expectancy() -> Dict[str, Any]:
    """Compute expectancy stats specifically for 'Today Console' trades."""
    tj = _trade_journal_module()
    if tj is None:
        return {"status": "module_missing"}
    try:
        df = tj.get_trades(closed_only=True)
        if df.empty:
            return {"status": "no_data"}
        # Filter to trades from this console (strategy column)
        df = df[df["strategy"] == "Today Console"]
        if df.empty:
            return {"status": "no_today_data"}
        return tj.compute_expectancy(df)
    except Exception as e:
        return {"status": "error", "message": str(e)}


def render_analytics_panel(T: Dict) -> None:
    """Render a persistent expectancy and backtest panel."""
    st.markdown("### 📊 Expectancy & Forward Test")
    stats = _analyze_expectancy()

    if stats.get("status") == "ok":
        st.markdown('<div class="rail">', unsafe_allow_html=True)
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.metric("Total Console Trades", stats["total_trades"])
        with c2:
            st.metric("Win Rate", f"{stats['win_rate']:.1f}%")
        with c3:
            st.metric("Profit Factor", f"{stats['profit_factor']:.2f}")
        with c4:
            st.metric("Expectancy / Trade", f"${stats['expectancy']:,.2f}")
        st.markdown('</div>', unsafe_allow_html=True)

        if stats["profit_factor"] > 1.2:
            st.success("✅ Today Console edge is verified positive.")
        elif stats["profit_factor"] > 0:
            st.warning("⚠️ Edge is marginal or negative. Adjust setup parameters.")
    elif stats.get("status") == "no_today_data":
        st.info("No Today Console trades logged in the main journal yet. Log some exits to see stats.")
    else:
        st.caption(f"Expectancy data unavailable: {stats.get('status')} {stats.get('message','')}")

    # Signal history (from CSV)
    if _JOURNAL_PATH.exists():
        with st.expander("📝 Decision Record (CSV Journal)", expanded=False):
            try:
                hist = pd.read_csv(_JOURNAL_PATH).tail(50)
                st.dataframe(hist, use_container_width=True, hide_index=True)
            except Exception:
                st.caption("Unable to read CSV journal.")


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------
def render_today_page_router(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None) -> None:
    """Router entry used by screener_dashboard_final.py."""
    if T:
        st.session_state["T"] = T
    render_today_page()
def render_features_tab(T: Dict) -> None:
    """Render the Features hub page."""
    import streamlit as st

    st.markdown("### 🛠️ Features Dashboard")
    st.markdown("Select a feature panel from the tabs below:")

    # Import all feature modules
    from features.alerts import render_alerts_panel
    from features.execution import render_execution_panel
    from features.sector_heatmap import render_sector_heatmap
    from features.market_internals import render_market_internals
    from features.vwap_chart import render_vwap_chart
    from features.walkforward_backtest import render_walkforward_backtest
    from features.setup_performance import render_setup_performance
    from features.webhook_alerts import render_webhook_alerts
    from features.options_flow import render_options_flow
    from features.short_locate import render_short_locate

    tab_labels = [
        "🔔 Alerts",
        "💰 Execution",
        "📊 Sector Heatmap",
        "📊 Market Internals",
        "📈 VWAP Chart",
        "📈 Walk-Forward Backtest",
        "📊 Setup Performance",
        "📡 Webhook Alerts",
        "📈 Options Flow",
        "📉 Short Locate",
    ]

    tabs = st.tabs(tab_labels)

    with tabs[0]:
        render_alerts_panel(T)
    with tabs[1]:
        render_execution_panel(T)
    with tabs[2]:
        render_sector_heatmap(T)
    with tabs[3]:
        render_market_internals(T)
    with tabs[4]:
        render_vwap_chart(T)
    with tabs[5]:
        render_walkforward_backtest(T)
    with tabs[6]:
        render_setup_performance(T)
    with tabs[7]:
        render_webhook_alerts(T)
    with tabs[8]:
        render_options_flow(T)
    with tabs[9]:
        render_short_locate(T)
