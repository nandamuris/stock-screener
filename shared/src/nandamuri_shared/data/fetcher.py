"""Data fetching module for retrieving stock data from Yahoo Finance, Polygon.io, and Financial Modeling Prep.

This module provides a robust interface for fetching stock fundamentals and
price history with caching, error handling, and retry logic. Yahoo Finance is
tried first; if it rate-limits (429), Polygon.io and Financial Modeling Prep
are used as fallbacks (requires POLYGON_API_KEY or FMP_API_KEY in env).
"""

import logging
import os
import pickle
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd
import requests
import yfinance as yf

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# API keys (read from environment)
POLYGON_API_KEY = os.getenv('POLYGON_API_KEY', '')
FMP_API_KEY = os.getenv('FMP_API_KEY', '')

# Map yfinance period strings to (days_back, multiplier, timespan)
PERIOD_MAP = {
    '1d': (1, 1, 'day'),
    '5d': (5, 1, 'day'),
    '1mo': (30, 1, 'day'),
    '3mo': (90, 1, 'day'),
    '6mo': (180, 1, 'day'),
    '1y': (365, 1, 'day'),
    '2y': (730, 1, 'day'),
    '5y': (1825, 1, 'day'),
    '10y': (3650, 1, 'day'),
    'ytd': None,  # handled specially below
    'max': None,  # handled specially below
}

# Multi-timeframe periods for phase alignment
MULTI_TIMEFRAME_PERIODS = {
    'daily': '2y',      # 2 years daily for Phase 1-4 classification
    'weekly': '5y',     # 5 years weekly for trend confirmation
    'monthly': '10y',   # 10 years monthly for secular trend
}

MULTI_TIMEFRAME_INTERVALS = {
    'daily': '1d',
    'weekly': '1wk',
    'monthly': '1mo',
}


def _period_to_date_range(period: str) -> Tuple[str, str]:
    """Convert a yfinance period string to (from_date, to_date) in YYYY-MM-DD."""
    today = datetime.now(timezone.utc).date()
    if period == 'ytd':
        from_date = datetime(today.year, 1, 1).date()
    elif period == 'max':
        from_date = datetime(2000, 1, 1).date()
    else:
        days_back = PERIOD_MAP.get(period, (365,))[0]
        from_date = today - timedelta(days=days_back)
    to_date = today
    return from_date.isoformat(), to_date.isoformat()


def _polygon_request(url: str, params: dict) -> Optional[dict]:
    """Make a request to Polygon.io API."""
    if not POLYGON_API_KEY:
        return None
    params = dict(params)
    params['apiKey'] = POLYGON_API_KEY
    try:
        resp = requests.get(url, params=params, timeout=30)
        if resp.status_code == 429:
            logger.warning('Polygon rate limited (429)')
            return None
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.warning(f'Polygon request failed: {e}')
        return None


def _fmp_request(url: str, params: dict) -> Optional[dict]:
    """Make a request to Financial Modeling Prep API."""
    if not FMP_API_KEY:
        return None
    params = dict(params)
    params['apikey'] = FMP_API_KEY
    try:
        resp = requests.get(url, params=params, timeout=30)
        if resp.status_code == 429:
            logger.warning('FMP rate limited (429)')
            return None
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.warning(f'FMP request failed: {e}')
        return None


class YahooFinanceFetcher:
    """Fetches stock data from Yahoo Finance with Polygon/FMP fallback.

    This class provides methods to fetch fundamental data and price history
    for stocks, with automatic caching to reduce API calls and retry logic
    for network failures. Yahoo Finance is tried first; on failure,
    Polygon.io and Financial Modeling Prep are used as fallbacks.

    Attributes:
        cache_dir: Directory path for storing cached data files.
        cache_expiry_hours: Number of hours before cache expires (default: 24).
        max_retries: Maximum number of retry attempts for API calls (default: 3).
        retry_delay: Delay in seconds between retry attempts (default: 2).

    Example:
        >>> fetcher = YahooFinanceFetcher()
        >>> fundamentals = fetcher.fetch_fundamentals("AAPL")
        >>> prices = fetcher.fetch_price_history("AAPL", period="5y")
        >>> all_data = fetcher.fetch_multiple(["AAPL", "MSFT", "GOOGL"])
    """

    def __init__(
        self,
        cache_dir: str = "./data/cache",
        cache_expiry_hours: int = 24,
        max_retries: int = 3,
        retry_delay: int = 2
    ) -> None:
        """Initialize the YahooFinanceFetcher.

        Args:
            cache_dir: Directory path for caching data. Created if it doesn't exist.
            cache_expiry_hours: Hours before cached data expires.
            max_retries: Maximum retry attempts for failed API calls.
            retry_delay: Seconds to wait between retries.
        """
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache_expiry_hours = cache_expiry_hours
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        logger.info(f"YahooFinanceFetcher initialized with cache_dir: {cache_dir}")

    def _get_cache_path(self, ticker: str, data_type: str) -> Path:
        """Get the cache file path for a given ticker and data type.

        Args:
            ticker: Stock ticker symbol.
            data_type: Type of data ('fundamentals' or 'prices').

        Returns:
            Path object for the cache file.
        """
        return self.cache_dir / f"{ticker}_{data_type}.pkl"

    def _is_cache_valid(self, cache_path: Path) -> bool:
        """Check if cached data is still valid.

        Args:
            cache_path: Path to the cache file.

        Returns:
            True if cache exists and hasn't expired, False otherwise.
        """
        if not cache_path.exists():
            return False

        file_modified = datetime.fromtimestamp(cache_path.stat().st_mtime)
        expiry_time = datetime.now() - timedelta(hours=self.cache_expiry_hours)

        is_valid = file_modified > expiry_time
        if is_valid:
            logger.debug(f"Cache valid for {cache_path.name}")
        else:
            logger.debug(f"Cache expired for {cache_path.name}")

        return is_valid

    def _load_from_cache(self, cache_path: Path) -> Optional[any]:
        """Load data from cache file.

        Args:
            cache_path: Path to the cache file.

        Returns:
            Cached data if successful, None otherwise.
        """
        try:
            with open(cache_path, 'rb') as f:
                data = pickle.load(f)
            logger.info(f"Loaded data from cache: {cache_path.name}")
            return data
        except Exception as e:
            logger.warning(f"Failed to load cache {cache_path.name}: {e}")
            return None

    def _save_to_cache(self, data: any, cache_path: Path) -> None:
        """Save data to cache file.

        Args:
            data: Data to cache.
            cache_path: Path to save the cache file.
        """
        try:
            with open(cache_path, 'wb') as f:
                pickle.dump(data, f)
            logger.info(f"Saved data to cache: {cache_path.name}")
        except Exception as e:
            logger.warning(f"Failed to save cache {cache_path.name}: {e}")

    # ------------------------------------------------------------------
    # Yahoo Finance methods (primary)
    # ------------------------------------------------------------------

    def _fetch_with_retry(self, ticker: str) -> Optional[yf.Ticker]:
        """Fetch ticker data with retry logic.

        Args:
            ticker: Stock ticker symbol.

        Returns:
            yfinance Ticker object if successful, None otherwise.
        """
        for attempt in range(self.max_retries):
            try:
                stock = yf.Ticker(ticker)
                # Test if ticker is valid by accessing info
                _ = stock.info
                return stock
            except Exception as e:
                error_str = str(e).lower()
                # Detect rate limiting - yfinance returns JSON parse error on 429
                is_rate_limited = (
                    '429' in error_str or
                    'too many requests' in error_str or
                    'expecting value' in error_str or
                    'json' in error_str
                )

                if is_rate_limited:
                    logger.warning(f"Rate limited (429) for {ticker} - will use fallback")
                    return None  # Trigger fallback to Polygon/FMP

                logger.warning(
                    f"Attempt {attempt + 1}/{self.max_retries} failed for {ticker}: {e}"
                )
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay)
                else:
                    logger.error(f"Failed to fetch {ticker} after {self.max_retries} attempts")
                    return None

    def fetch_price_history(
        self,
        ticker: str,
        period: str = "5y",
        interval: str = "1d"
    ) -> pd.DataFrame:
        """Fetch historical price data for a stock.

        Retrieves OHLCV (Open, High, Low, Close, Volume) data for the specified period.
        Tries Yahoo Finance first, then falls back to Polygon.io and Financial
        Modeling Prep if Yahoo rate-limits or fails.

        Args:
            ticker: Stock ticker symbol (e.g., 'AAPL').
            period: Time period for historical data. Valid values: 1d, 5d, 1mo, 3mo,
                   6mo, 1y, 2y, 5y, 10y, ytd, max. Default is '5y'.
            interval: Data interval. Valid values: 1m, 2m, 5m, 15m, 30m, 60m, 90m,
                     1h, 1d, 5d, 1wk, 1mo, 3mo. Default is '1d'.

        Returns:
            DataFrame with columns: Date (index), Open, High, Low, Close, Volume.
            Returns empty DataFrame on failure.

        Example:
            >>> fetcher = YahooFinanceFetcher()
            >>> prices = fetcher.fetch_price_history("AAPL", period="1y")
            >>> print(prices.head())
        """
        cache_path = self._get_cache_path(ticker, f'prices_{period}_{interval}')

        # Check cache first
        if self._is_cache_valid(cache_path):
            cached_data = self._load_from_cache(cache_path)
            if cached_data is not None and isinstance(cached_data, pd.DataFrame):
                return cached_data

        # Try Yahoo Finance first
        logger.info(f"Fetching price history for {ticker} (period={period}, interval={interval}) [Yahoo]")
        stock = self._fetch_with_retry(ticker)

        if stock is not None:
            try:
                hist = stock.history(period=period, interval=interval)

                if not hist.empty:
                    hist.columns = [col.capitalize() for col in hist.columns]

                    if not isinstance(hist.index, pd.DatetimeIndex):
                        logger.warning(f"{ticker}: yfinance returned non-DatetimeIndex: {type(hist.index)}")
                    else:
                        available_cols = ['Open', 'High', 'Low', 'Close', 'Volume']
                        hist = hist[[col for col in available_cols if col in hist.columns]]

                        # Cache the results
                        self._save_to_cache(hist, cache_path)

                        logger.info(f"Successfully fetched {len(hist)} price records for {ticker} [Yahoo]")
                        return hist
            except Exception as e:
                logger.warning(f"Yahoo price history error for {ticker}: {e}")

        # Fallback: Polygon.io
        df = self._fetch_price_history_polygon(ticker, period, interval)
        if df is not None and not df.empty:
            self._save_to_cache(df, cache_path)
            logger.info(f"Successfully fetched {len(df)} price records for {ticker} [Polygon]")
            return df
        else:
            logger.warning(f"Polygon fallback returned no data for {ticker}")

        # Fallback: Financial Modeling Prep
        df = self._fetch_price_history_fmp(ticker, period, interval)
        if df is not None and not df.empty:
            self._save_to_cache(df, cache_path)
            logger.info(f"Successfully fetched {len(df)} price records for {ticker} [FMP]")
            return df
        else:
            logger.warning(f"FMP fallback returned no data for {ticker}")

        logger.error(f"Could not fetch price history for {ticker} from any source")
        return pd.DataFrame()

    # ------------------------------------------------------------------
    # Polygon.io fallback
    # ------------------------------------------------------------------

    def _fetch_price_history_polygon(
        self,
        ticker: str,
        period: str,
        interval: str
    ) -> Optional[pd.DataFrame]:
        """Fetch price history from Polygon.io."""
        if not POLYGON_API_KEY:
            logger.debug(f"Polygon API key not set for {ticker}")
            return None

        from_date, to_date = _period_to_date_range(period)

        # Polygon uses multiplier/timespan for interval
        multiplier, timespan = 1, 'day'
        if interval in ('1m', '5m', '15m', '30m', '60m', '90m'):
            multiplier = int(interval.replace('m', ''))
            timespan = 'minute'
        elif interval == '1h':
            multiplier, timespan = 1, 'hour'
        elif interval == '1d':
            multiplier, timespan = 1, 'day'
        elif interval == '1wk':
            multiplier, timespan = 1, 'week'
        elif interval == '1mo':
            multiplier, timespan = 1, 'month'

        url = f"https://api.polygon.io/v2/aggs/ticker/{ticker}/range/{multiplier}/{timespan}/{from_date}/{to_date}"
        params = {
            'adjusted': 'true',
            'sort': 'asc',
            'limit': 50000,
        }

        data = _polygon_request(url, params)
        if data is None:
            logger.warning(f"Polygon request returned None for {ticker}")
            return None

        results = data.get('results', [])
        if not results:
            logger.warning(f"Polygon returned no results for {ticker}")
            return None

        rows = []
        for r in results:
            ts = datetime.fromtimestamp(r['t'] / 1000, tz=timezone.utc)
            rows.append({
                'Open': r.get('o'),
                'High': r.get('h'),
                'Low': r.get('l'),
                'Close': r.get('c'),
                'Volume': r.get('v'),
            })

        df = pd.DataFrame(rows, index=pd.to_datetime([r['t'] for r in results], unit='ms', utc=True))
        df.index.name = 'Date'
        logger.info(f"Polygon fetched {len(df)} records for {ticker}")
        return df

    # ------------------------------------------------------------------
    # Financial Modeling Prep fallback
    # ------------------------------------------------------------------

    def _fetch_price_history_fmp(
        self,
        ticker: str,
        period: str,
        interval: str
    ) -> Optional[pd.DataFrame]:
        """Fetch price history from Financial Modeling Prep."""
        if not FMP_API_KEY:
            logger.debug(f"FMP API key not set for {ticker}")
            return None

        # Try multiple FMP endpoints (new stable API, legacy v3, v4)
        endpoints = [
            f"https://financialmodelingprep.com/stable/historical-price-full/{ticker}",
            f"https://financialmodelingprep.com/api/v3/historical-price-full/{ticker}",
            f"https://financialmodelingprep.com/api/v4/historical-price-full/{ticker}",
        ]

        data = None
        for url in endpoints:
            data = _fmp_request(url, {})
            if data is not None:
                logger.debug(f"FMP succeeded with endpoint: {url}")
                break
            else:
                logger.debug(f"FMP endpoint failed: {url}")

        if data is None:
            logger.warning(f"FMP request returned None for {ticker} (all endpoints)")
            return None

        historical = data.get('historical', [])
        if not historical:
            logger.warning(f"FMP returned no historical data for {ticker}")
            return None

        # Filter by period date range
        from_date, to_date = _period_to_date_range(period)
        from_dt = datetime.fromisoformat(from_date)
        to_dt = datetime.fromisoformat(to_date)

        rows = []
        for h in historical:
            try:
                d = datetime.strptime(h['date'], '%Y-%m-%d')
            except (ValueError, KeyError):
                continue
            if from_dt <= d <= to_dt:
                rows.append({
                    'Open': h.get('open'),
                    'High': h.get('high'),
                    'Low': h.get('low'),
                    'Close': h.get('close'),
                    'Volume': h.get('volume'),
                })

        if not rows:
            logger.warning(f"FMP returned no valid rows for {ticker} after date filtering")
            return None

        dates = [h['date'] for h in historical if from_dt <= datetime.strptime(h['date'], '%Y-%m-%d') <= to_dt]
        df = pd.DataFrame(rows, index=pd.to_datetime(dates))
        df.index.name = 'Date'
        logger.info(f"FMP fetched {len(df)} records for {ticker}")
        return df

    # ------------------------------------------------------------------
    # Fundamentals
    # ------------------------------------------------------------------

    def fetch_fundamentals(self, ticker: str) -> Dict[str, any]:
        """Fetch fundamental data for a stock.

        Retrieves key fundamental metrics including current price, 52-week high/low,
        P/E ratio, P/B ratio, debt-to-equity, and free cash flow.

        Tries Yahoo Finance first, then falls back to Polygon.io and Financial
        Modeling Prep if Yahoo rate-limits or fails.

        Args:
            ticker: Stock ticker symbol (e.g., 'AAPL').

        Returns:
            Dictionary containing fundamental metrics. Returns empty dict on failure.

        Example:
            >>> fetcher = YahooFinanceFetcher()
            >>> data = fetcher.fetch_fundamentals("AAPL")
            >>> print(data['pe_ratio'])
        """
        cache_path = self._get_cache_path(ticker, 'fundamentals')

        # Check cache first
        if self._is_cache_valid(cache_path):
            cached_data = self._load_from_cache(cache_path)
            if cached_data is not None:
                return cached_data

        # Try Yahoo Finance first
        logger.info(f"Fetching fundamentals for {ticker} [Yahoo]")
        stock = self._fetch_with_retry(ticker)

        if stock is not None:
            try:
                info = stock.info

                fundamentals = {
                    'ticker': ticker,
                    'name': info.get('longName', ticker),
                    'sector': info.get('sector', 'Unknown'),
                    'current_price': info.get('currentPrice') or info.get('regularMarketPrice'),
                    'week_52_high': info.get('fiftyTwoWeekHigh'),
                    'week_52_low': info.get('fiftyTwoWeekLow'),
                    'pe_ratio': info.get('trailingPE') or info.get('forwardPE'),
                    'pb_ratio': info.get('priceToBook'),
                    'debt_to_equity': info.get('debtToEquity'),
                    'free_cash_flow': info.get('freeCashflow'),
                    'market_cap': info.get('marketCap'),
                    'trailing_eps': info.get('trailingEps'),
                    'forward_eps': info.get('forwardEps'),
                    'dividend_yield': info.get('dividendYield'),
                    'fetch_date': datetime.now().isoformat()
                }

                missing_fields = [k for k, v in fundamentals.items() if v is None and k not in ['ticker', 'name', 'sector', 'fetch_date']]
                if missing_fields:
                    logger.warning(f"Missing data for {ticker}: {', '.join(missing_fields)}")

                self._save_to_cache(fundamentals, cache_path)

                logger.info(f"Successfully fetched fundamentals for {ticker} [Yahoo]")
                return fundamentals

            except Exception as e:
                logger.warning(f"Yahoo fundamentals error for {ticker}: {e}")

        # Fallback: Polygon.io
        fund = self._fetch_fundamentals_polygon(ticker)
        if fund:
            self._save_to_cache(fund, cache_path)
            logger.info(f"Successfully fetched fundamentals for {ticker} [Polygon]")
            return fund

        # Fallback: Financial Modeling Prep
        fund = self._fetch_fundamentals_fmp(ticker)
        if fund:
            self._save_to_cache(fund, cache_path)
            logger.info(f"Successfully fetched fundamentals for {ticker} [FMP]")
            return fund

        logger.error(f"Could not fetch fundamentals for {ticker} from any source")
        return {}

    def _fetch_fundamentals_polygon(self, ticker: str) -> Optional[Dict[str, any]]:
        """Fetch fundamentals from Polygon.io."""
        if not POLYGON_API_KEY:
            return None

        # Get ticker details
        url = f"https://api.polygon.io/v3/reference/tickers/{ticker}"
        data = _polygon_request(url, {})
        if data is None:
            return None

        results = data.get('results', {})
        if not results:
            return None

        return {
            'ticker': ticker,
            'name': results.get('name', ticker),
            'sector': results.get('sector', 'Unknown'),
            'current_price': results.get('last_price') or results.get('market_cap') and None,
            'week_52_high': None,
            'week_52_low': None,
            'pe_ratio': None,
            'pb_ratio': None,
            'debt_to_equity': None,
            'free_cash_flow': None,
            'market_cap': results.get('market_cap'),
            'trailing_eps': None,
            'forward_eps': None,
            'dividend_yield': None,
            'fetch_date': datetime.now().isoformat(),
        }

    def _fetch_fundamentals_fmp(self, ticker: str) -> Optional[Dict[str, any]]:
        """Fetch fundamentals from Financial Modeling Prep."""
        if not FMP_API_KEY:
            return None

        url = f"https://financialmodelingprep.com/stable/profile/{ticker}"
        data = _fmp_request(url, {})
        if data is None:
            return None

        profile = data.get('profile', []) if isinstance(data, dict) else []
        if isinstance(profile, list) and len(profile) > 0:
            profile = profile[0]
        elif not isinstance(profile, dict):
            return None

        return {
            'ticker': ticker,
            'name': profile.get('companyName', ticker),
            'sector': profile.get('sector', 'Unknown'),
            'current_price': profile.get('price'),
            'week_52_high': profile.get('52WeekHigh'),
            'week_52_low': profile.get('52WeekLow'),
            'pe_ratio': profile.get('pe'),
            'pb_ratio': profile.get('pb'),
            'debt_to_equity': profile.get('debtToEquity'),
            'free_cash_flow': profile.get('freeCashFlow'),
            'market_cap': profile.get('mktCap'),
            'trailing_eps': profile.get('eps'),
            'forward_eps': None,
            'dividend_yield': profile.get('lastDiv'),
            'fetch_date': datetime.now().isoformat(),
        }

    # ------------------------------------------------------------------
    # Multi-ticker
    # ------------------------------------------------------------------

    def fetch_multiple(
        self,
        tickers: List[str],
        period: str = "5y"
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """Fetch fundamentals and price history for multiple stocks.

        Args:
            tickers: List of stock ticker symbols.
            period: Time period for historical data (default: '5y').

        Returns:
            Tuple of (fundamentals_df, prices_df):
                - fundamentals_df: DataFrame with one row per ticker
                - prices_df: DataFrame with all price data, includes 'ticker' column

        Example:
            >>> fetcher = YahooFinanceFetcher()
            >>> fundamentals, prices = fetcher.fetch_multiple(["AAPL", "MSFT", "GOOGL"])
            >>> print(fundamentals[['ticker', 'pe_ratio', 'pb_ratio']])
        """
        logger.info(f"Fetching data for {len(tickers)} tickers")

        all_fundamentals = []
        all_prices = []

        for ticker in tickers:
            # Fetch fundamentals
            fundamentals = self.fetch_fundamentals(ticker)
            if fundamentals:
                all_fundamentals.append(fundamentals)

            # Fetch price history
            prices = self.fetch_price_history(ticker, period=period)
            if not prices.empty:
                prices = prices.reset_index()  # Ensure Date is a column
                prices['ticker'] = ticker
                all_prices.append(prices)

        # Combine all data
        fundamentals_df = pd.DataFrame(all_fundamentals) if all_fundamentals else pd.DataFrame()
        prices_df = pd.concat(all_prices, ignore_index=True) if all_prices else pd.DataFrame()

        logger.info(
            f"Fetched {len(all_fundamentals)}/{len(tickers)} fundamentals, "
            f"{len(all_prices)}/{len(tickers)} price histories"
        )

        return fundamentals_df, prices_df

    def fetch_multi_timeframe(self, ticker: str) -> Dict[str, pd.DataFrame]:
        """Fetch price history for multiple timeframes (daily, weekly, monthly).

        Used for multi-timeframe phase alignment - requires daily 2 + weekly 2
        for strongest signal confirmation.

        Args:
            ticker: Stock ticker symbol.

        Returns:
            Dict with keys 'daily', 'weekly', 'monthly' containing OHLCV DataFrames.
        """
        result = {}

        for tf_name in ['daily', 'weekly', 'monthly']:
            period = MULTI_TIMEFRAME_PERIODS[tf_name]
            interval = MULTI_TIMEFRAME_INTERVALS[tf_name]
            cache_path = self._get_cache_path(ticker, f'prices_{period}_{interval}')

            # Check cache
            if self._is_cache_valid(cache_path):
                cached_data = self._load_from_cache(cache_path)
                if cached_data is not None and isinstance(cached_data, pd.DataFrame):
                    result[tf_name] = cached_data
                    continue

            # Fetch fresh
            logger.info(f"Fetching {tf_name} price history for {ticker} (period={period}, interval={interval})")
            stock = self._fetch_with_retry(ticker)

            if stock is not None:
                try:
                    hist = stock.history(period=period, interval=interval)
                    if not hist.empty:
                        hist.columns = [col.capitalize() for col in hist.columns]
                        if isinstance(hist.index, pd.DatetimeIndex):
                            available_cols = ['Open', 'High', 'Low', 'Close', 'Volume']
                            hist = hist[[col for col in available_cols if col in hist.columns]]
                            self._save_to_cache(hist, cache_path)
                            result[tf_name] = hist
                            continue
                except Exception as e:
                    logger.warning(f"Yahoo {tf_name} fetch error for {ticker}: {e}")

            # If Yahoo fails, use fallback (same logic as fetch_price_history but for specific period/interval)
            # For simplicity, fall back to Yahoo only for now
            result[tf_name] = pd.DataFrame()

        return result

    def clear_cache(self, ticker: Optional[str] = None) -> None:
        """Clear cached data.

        Args:
            ticker: If provided, clears cache only for this ticker.
                   If None, clears all cached data.

        Example:
            >>> fetcher = YahooFinanceFetcher()
            >>> fetcher.clear_cache("AAPL")  # Clear only AAPL cache
            >>> fetcher.clear_cache()  # Clear all cache
        """
        if ticker:
            # Clear cache for specific ticker
            pattern = f"{ticker}_*.pkl"
            removed = 0
            for cache_file in self.cache_dir.glob(pattern):
                try:
                    cache_file.unlink()
                    removed += 1
                except Exception as e:
                    logger.warning(f"Failed to remove cache file {cache_file}: {e}")
            logger.info(f"Cleared {removed} cache file(s) for {ticker}")
        else:
            # Clear all cache
            removed = 0
            for cache_file in self.cache_dir.glob("*.pkl"):
                try:
                    cache_file.unlink()
                    removed += 1
                except Exception as e:
                    logger.warning(f"Failed to remove cache file {cache_file}: {e}")
            logger.info(f"Cleared {removed} cache file(s)")
