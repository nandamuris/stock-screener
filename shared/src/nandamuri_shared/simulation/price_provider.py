"""Daily OHLC provider backed by yfinance with Polygon/FMP fallbacks, with on-disk caching.

Pure helpers (next_trading_day_open, bars_after) take a DataFrame so they are
unit-testable without network access.
"""

from pathlib import Path
from typing import Optional, Tuple

import pandas as pd

# Import the fetcher with fallbacks
import sys
from pathlib import Path as _Path
_sys_path = _Path(__file__).resolve().parent.parent.parent
if str(_sys_path) not in sys.path:
    sys.path.insert(0, str(_sys_path))

from nandamuri_shared.data.fetcher import YahooFinanceFetcher

CACHE_DIR = Path("data/simulation/price_cache")

# Global fetcher instance with fallbacks
_fetcher = YahooFinanceFetcher(cache_dir=str(CACHE_DIR))


def next_trading_day_open(df: pd.DataFrame, scan_date: str) -> Tuple[Optional[pd.Timestamp], Optional[float]]:
    """Return (timestamp, open price) of the first bar strictly after scan_date."""
    cutoff = pd.Timestamp(scan_date, tz='UTC')
    future = df[df.index > cutoff]
    if future.empty:
        return None, None
    row = future.iloc[0]
    return future.index[0], float(row["Open"])


def bars_after(df: pd.DataFrame, date) -> pd.DataFrame:
    """Bars strictly after the given date (inclusive of later days)."""
    cutoff = pd.Timestamp(date, tz='UTC')
    return df[df.index > cutoff]


def get_history(ticker: str, start: str, end: Optional[str] = None,
                cache_dir: Path = CACHE_DIR) -> pd.DataFrame:
    """Fetch daily OHLC for ticker in [start, end], caching to disk as CSV.

    Uses the full fallback chain: Yahoo Finance → Polygon.io → Financial Modeling Prep.
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{ticker}_{start}_{end or 'now'}.csv"
    if cache_file.exists():
        return pd.read_csv(cache_file, index_col=0, parse_dates=True)

    # Use the fetcher with full fallback chain
    df = _fetcher.fetch_price_history(ticker, period='max')

    # Filter by date range
    # Ensure index is a DatetimeIndex and timezone-aware for comparison
    if not isinstance(df.index, pd.DatetimeIndex):
        # Try to convert index to DatetimeIndex
        try:
            df.index = pd.to_datetime(df.index, utc=True)
        except Exception:
            logger.warning(f"Could not convert index to DatetimeIndex for {ticker}")
            return pd.DataFrame()

    # Ensure timezone-aware for comparison
    if df.index.tz is None:
        df.index = df.index.tz_localize('UTC')

    start_ts = pd.Timestamp(start, tz='UTC')
    df = df[df.index >= start_ts]
    if end:
        end_ts = pd.Timestamp(end, tz='UTC')
        df = df[df.index <= end_ts]

    if df is None or df.empty:
        return pd.DataFrame()

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    # Keep only OHLC columns
    available_cols = ['Open', 'High', 'Low', 'Close']
    df = df[[col for col in available_cols if col in df.columns]]

    df.to_csv(cache_file)
    return df
