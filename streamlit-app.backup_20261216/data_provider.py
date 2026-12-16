"""
Professional Data Provider — Alpaca / Polygon (replaces yfinance)
=================================================================
Centralised, cached, rate-limited access to:
  - Historical OHLCV (1m, 5m, 15m, 1h, 1d)
  - Live quotes & snapshots
  - Fundamentals (via FMP, already in shared/)
  - Market status (open/closed, pre/post)

Configuration (env vars):
  ALPACA_API_KEY, ALPACA_SECRET_KEY, ALPACA_PAPER (true/false)
  POLYGON_API_KEY

Falls back gracefully to yfinance when keys absent (dev/testing).

Usage:
    from data_provider import get_bars, get_quote, is_market_open
"""
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
import streamlit as st

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
ALPACA_KEY_ID = os.getenv("ALPACA_API_KEY", "")
ALPACA_SECRET_KEY = os.getenv("ALPACA_SECRET_KEY", "")
ALPACA_PAPER = os.getenv("ALPACA_PAPER", "true").lower() == "true"
POLYGON_API_KEY = os.getenv("POLYGON_API_KEY", "")

ALPACA_BASE = "https://paper-api.alpaca.markets" if ALPACA_PAPER else "https://api.alpaca.markets"
ALPACA_DATA = "https://data.alpaca.markets"
POLYGON_BASE = "https://api.polygon.io"

try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    requests = None  # type: ignore
    REQUESTS_AVAILABLE = False

try:
    import yfinance as yf
    YF_AVAILABLE = True
except Exception:
    YF_AVAILABLE = False


def _alpaca_headers():
    return {
        "APCA-API-KEY-ID": ALPACA_KEY_ID,
        "APCA-API-SECRET-KEY": ALPACA_SECRET_KEY,
        "Content-Type": "application/json",
    }


def _rate_limited_get(url: str, headers: Dict, params: Dict = None, timeout: int = 15,
                      retries: int = 3) -> Optional[Dict]:
    """GET with exponential backoff; returns JSON dict or None."""
    if not REQUESTS_AVAILABLE:
        return None
    for attempt in range(retries):
        try:
            r = requests.get(url, headers=headers, params=params, timeout=timeout)
            if r.status_code == 429:
                time.sleep(2 ** attempt)
                continue
            r.raise_for_status()
            return r.json()
        except Exception:
            if attempt == retries - 1:
                return None
            time.sleep(1.5 ** attempt)
    return None


# ---------------------------------------------------------------------------
# Alpaca Data API
# ---------------------------------------------------------------------------

_ALPACA_TF_MAP = {
    "1m":  ("1Min", 600),
    "5m":  ("5Min", 600),
    "15m": ("15Min", 600),
    "1h":  ("1Hour", 600),
    "1d":  ("1Day", 600),
}


@st.cache_data(ttl=300, show_spinner=False)
def _alpaca_bars(ticker: str, timeframe: str = "1d", days: int = 252) -> Optional[pd.DataFrame]:
    """Fetch bars from Alpaca Data API."""
    if not ALPACA_KEY_ID or not REQUESTS_AVAILABLE:
        return None
    tf, _ = _ALPACA_TF_MAP.get(timeframe, ("1Day", 600))
    end = datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
    start_dt = datetime.utcnow() - timedelta(days=days * 1.4)
    start = start_dt.replace(microsecond=0).isoformat() + "Z"

    url = f"{ALPACA_DATA}/v2/stocks/{ticker}/bars"
    params = {
        "timeframe": tf,
        "start": start,
        "end": end,
        "limit": 10000,
        "feed": "iex",  # free tier; use "sip" for production
    }
    data = _rate_limited_get(url, _alpaca_headers(), params)
    if not data or "bars" not in data or not data["bars"]:
        return None

    bars = data["bars"]
    df = pd.DataFrame(bars)
    df["timestamp"] = pd.to_datetime(df["t"])
    df = df.rename(columns={"o": "Open", "h": "High", "l": "Low",
                            "c": "Close", "v": "Volume"})
    df = df.set_index("timestamp").sort_index()
    return df[["Open", "High", "Low", "Close", "Volume"]]


@st.cache_data(ttl=60, show_spinner=False)
def _alpaca_snapshot(ticker: str) -> Optional[Dict]:
    """Latest trade + quote for ticker."""
    if not ALPACA_KEY_ID or not REQUESTS_AVAILABLE:
        return None
    url = f"{ALPACA_DATA}/v2/stocks/{ticker}/snapshot"
    params = {"feed": "iex"}
    d = _rate_limited_get(url, _alpaca_headers(), params)
    if not d:
        return None
    latest = d.get("latestTrade", {})
    prev = d.get("prevDailyBar", {})
    daily = d.get("dailyBar", {})
    return {
        "price": latest.get("p"),
        "size": latest.get("s"),
        "timestamp": latest.get("t"),
        "prev_close": prev.get("c"),
        "open": daily.get("o"),
        "high": daily.get("h"),
        "low": daily.get("l"),
        "close": daily.get("c"),
        "volume": daily.get("v"),
    }


def is_market_open() -> bool:
    """Check Alpaca clock endpoint; fallback = weekday 9:30-16:00 ET."""
    if ALPACA_KEY_ID and REQUESTS_AVAILABLE:
        url = f"{ALPACA_BASE}/v2/clock"
        d = _rate_limited_get(url, _alpaca_headers(), timeout=10)
        if d and "is_open" in d:
            return bool(d["is_open"])
    # Fallback: approximate ET
    try:
        from zoneinfo import ZoneInfo
        now_et = datetime.now(ZoneInfo("America/New_York"))
    except Exception:
        now_et = datetime.now()
    return now_et.weekday() < 5 and 9 <= now_et.hour < 16


# ---------------------------------------------------------------------------
# Polygon.io
# ---------------------------------------------------------------------------

_POLYGON_TF_MAP = {
    "1m":  ("minute", 1),
    "5m":  ("minute", 5),
    "15m": ("minute", 15),
    "1h":  ("hour", 1),
    "1d":  ("day", 1),
}


@st.cache_data(ttl=300, show_spinner=False)
def _polygon_bars(ticker: str, timeframe: str = "1d", days: int = 252) -> Optional[pd.DataFrame]:
    if not POLYGON_API_KEY or not REQUESTS_AVAILABLE:
        return None
    mult_tf, mult = _POLYGON_TF_MAP.get(timeframe, ("day", 1))
    timespan = mult_tf
    to_dt = datetime.utcnow()
    from_dt = to_dt - timedelta(days=days * 1.4)
    to_s, from_s = to_dt.strftime("%Y-%m-%d"), from_dt.strftime("%Y-%m-%d")
    url = f"{POLYGON_BASE}/v2/aggs/ticker/{ticker}/range/{mult}/{timespan}/{from_s}/{to_s}"
    params = {"apiKey": POLYGON_API_KEY, "adjusted": "true", "sort": "asc", "limit": 50000}
    data = _rate_limited_get(url, {}, params)
    if not data or not data.get("results"):
        return None
    df = pd.DataFrame(data["results"])
    df["timestamp"] = pd.to_datetime(df["t"], unit="ms")
    df = df.rename(columns={"o": "Open", "h": "High", "l": "Low",
                            "c": "Close", "v": "Volume"})
    df = df.set_index("timestamp").sort_index()
    return df[["Open", "High", "Low", "Close", "Volume"]]


# ---------------------------------------------------------------------------
# yfinance fallback (dev / no keys)
# ---------------------------------------------------------------------------

@st.cache_data(ttl=300, show_spinner=False)
def _yfinance_bars(ticker: str, timeframe: str = "1d", days: int = 252) -> Optional[pd.DataFrame]:
    if not YF_AVAILABLE:
        return None
    yf_tf = {"1m": "1m", "5m": "5m", "15m": "15m", "1h": "60m", "1d": "1d"}.get(timeframe, "1d")
    period_map = {30: "1mo", 90: "3mo", 180: "6mo", 252: "1y", 504: "2y"}
    period = "1y" if days >= 252 else period_map.get(max([d for d in period_map if d <= days], default=30), "1mo")
    try:
        data = yf.download(ticker, period=period, interval=yf_tf,
                           progress=False, auto_adjust=True)
        if data is None or data.empty:
            return None
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.get_level_values(0)
        return data[["Open", "High", "Low", "Close", "Volume"]]
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_bars(ticker: str, timeframe: str = "1d", days: int = 252,
             source: str = "auto") -> Optional[pd.DataFrame]:
    """
    Unified OHLCV fetcher.
    source: 'auto' (Alpaca → Polygon → yfinance), 'alpaca', 'polygon', 'yfinance'
    """
    ticker = ticker.upper().strip()
    order = {
        "auto": ["alpaca", "polygon", "yfinance"],
        "alpaca": ["alpaca", "yfinance"],
        "polygon": ["polygon", "yfinance"],
        "yfinance": ["yfinance"],
    }.get(source, ["alpaca", "polygon", "yfinance"])

    for src in order:
        if src == "alpaca" and ALPACA_KEY_ID:
            df = _alpaca_bars(ticker, timeframe, days)
            if df is not None and not df.empty:
                return df
        elif src == "polygon" and POLYGON_API_KEY:
            df = _polygon_bars(ticker, timeframe, days)
            if df is not None and not df.empty:
                return df
        elif src == "yfinance":
            df = _yfinance_bars(ticker, timeframe, days)
            if df is not None and not df.empty:
                return df
    return None


@st.cache_data(ttl=60, show_spinner=False)
def _yfinance_quote(ticker: str) -> Optional[Dict]:
    if not YF_AVAILABLE:
        return None
    try:
        t = yf.Ticker(ticker)
        hist = t.history(period="1d", interval="1m")
        if hist.empty:
            return None
        last = hist.iloc[-1]
        prev = hist.iloc[-2] if len(hist) > 1 else last
        return {
            "price": float(last["Close"]),
            "prev_close": float(prev["Close"]),
            "open": float(hist["Open"].iloc[0]),
            "high": float(hist["High"].max()),
            "low": float(hist["Low"].min()),
            "volume": int(last["Volume"]),
        }
    except Exception:
        return None


def get_quote(ticker: str) -> Optional[Dict]:
    """Latest quote: Alpaca snapshot → yfinance fallback."""
    ticker = ticker.upper().strip()
    if ALPACA_KEY_ID:
        q = _alpaca_snapshot(ticker)
        if q and q.get("price"):
            return q
    return _yfinance_quote(ticker)


def get_bars_multi(tickers: List[str], timeframe: str = "1d", days: int = 252,
                   source: str = "auto", max_workers: int = 8) -> Dict[str, pd.DataFrame]:
    """Fetch bars for many tickers in parallel."""
    out: Dict[str, pd.DataFrame] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = {ex.submit(get_bars, t, timeframe, days, source): t for t in tickers}
        for fut in as_completed(futs):
            t = futs[fut]
            try:
                df = fut.result()
                if df is not None and not df.empty:
                    out[t] = df
            except Exception:
                pass
    return out


def get_returns(tickers: List[str], days: int = 252, source: str = "auto") -> Optional[pd.DataFrame]:
    """Daily close returns matrix (used by risk/correlation/HRP)."""
    bars = get_bars_multi(tickers, "1d", days, source)
    if not bars:
        return None
    closes = pd.DataFrame({t: df["Close"] for t, df in bars.items()})
    closes = closes.dropna(how="all")
    if len(closes) < 30:
        return None
    return closes.pct_change().dropna()


def compute_atr(bars: pd.DataFrame, period: int = 14) -> pd.Series:
    """Wilder ATR from OHLCV bars."""
    high_low = bars["High"] - bars["Low"]
    high_prev = (bars["High"] - bars["Close"].shift()).abs()
    low_prev = (bars["Low"] - bars["Close"].shift()).abs()
    tr = pd.concat([high_low, high_prev, low_prev], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False).mean()


def provider_status() -> Dict:
    """Diagnostic info for the settings panel."""
    return {
        "alpaca_configured": bool(ALPACA_KEY_ID),
        "alpaca_paper": ALPACA_PAPER,
        "polygon_configured": bool(POLYGON_API_KEY),
        "yfinance_available": YF_AVAILABLE,
        "requests_available": REQUESTS_AVAILABLE,
        "market_open": is_market_open(),
    }
