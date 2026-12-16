"""FMP-based historical price and market data fetcher.

Replaces yfinance calls for historical price data, analyst estimates,
and fundamental metrics. FMP's free tier provides 250 calls/day which
is sufficient for most screening applications.

Key replacements from yfinance:
- get_historical_data() : replaces yf.download() for OHLCV history
- get_live_quote()    : replaces yf.Ticker().info for real-time quotes
- get_earnings_date() : replaces yf.Ticker().info earningsDate
"""
import logging
import os
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import pandas as pd
import requests
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


class FMPHistoricalFetcher:
    """Fetch historical price data and market data from FMP API."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv('FMP_API_KEY')
        if not self.api_key:
            logger.warning(
                "No FMP API key found! Set FMP_API_KEY environment variable.\n"
                "Get free key at: https://site.financialmodelingprep.com/developer/docs"
            )
        self.base_url = "https://financialmodelingprep.com/api/v3"

    def _fetch(self, endpoint: str, params: Dict = None, retries: int = 2) -> Optional[Dict]:
        """Fetch from FMP API with rate limiting and retries."""
        if not self.api_key:
            return None

        try:
            params = params or {}
            params['apikey'] = self.api_key

            url = f"{self.base_url}/{endpoint}"

            # FMP free tier: ~250 calls/day; add small delay
            time.sleep(0.1)

            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            if isinstance(data, dict) and 'Error Message' in data:
                logger.error(f"FMP API error: {data['Error Message']}")
                return None

            return data

        except Exception as e:
            logger.error(f"Error fetching from FMP historical: {e}")
            if retries > 0:
                time.sleep(1)
                return self._fetch(endpoint, params, retries - 1)
            return None

    def get_historical_data(self, ticker: str, interval: str = "1d",
                           from_date: Optional[str] = None, to_date: Optional[str] = None) -> Optional[pd.DataFrame]:
        """Fetch historical OHLCV data for a ticker.

        Replaces yf.download() pattern. FMP endpoint:
        /historical-price-full/{ticker}?serietype=candle&apikey=...

        Args:
            ticker: Stock ticker symbol
            interval: "1d", "1wk", "1mo" (FMP supports these)
            from_date: Start date "YYYY-MM-DD" (optional)
            to_date: End date "YYYY-MM-DD" (optional)

        Returns:
            DataFrame with columns: date, open, high, low, close, volume,
            or None if fetch fails
        """
        endpoint = f"historical-price-full/{ticker}"
        params = {'serietype': 'candle', 'interval': interval}

        if from_date:
            params['from'] = from_date
        if to_date:
            params['to'] = to_date

        data = self._fetch(endpoint, params)

        if not data or not isinstance(data, dict):
            return None

        # FMP returns: {symbol, historical: [...]} or direct historical array
        historical = data.get('historical', [])
        if not historical:
            # Try alternative structure
            historical = data.get('historical_data', [])

        if not historical:
            logger.warning(f"No historical data returned for {ticker}")
            return None

        # Convert to DataFrame
        import pandas as pd
        records = []
        for item in historical:
            try:
                # FMP date format varies; handle both datetime and string
                date_str = item.get('date', item.get('date_time', ''))
                if isinstance(date_str, datetime):
                    date = date_str
                elif isinstance(date_str, str):
                    date = datetime.strptime(date_str, '%Y-%m-%d').date()
                else:
                    continue

                record = {
                    'date': date,
                    'open': float(item.get('open', 0)),
                    'high': float(item.get('high', 0)),
                    'low': float(item.get('low', 0)),
                    'close': float(item.get('close', 0)),
                    'volume': int(item.get('volume', 0)),
                }
                records.append(record)
            except (ValueError, TypeError, KeyError) as e:
                logger.debug(f"Error parsing FMP historical item: {e}")
                continue

        if not records:
            return None

        df = pd.DataFrame(records)
        df = df.sort_values('date').reset_index(drop=True)
        return df

    def get_live_quote(self, ticker: str) -> Optional[Dict]:
        """Fetch live/real-time quote data for a ticker.

        Replaces yf.Ticker(ticker).info pattern.
        Returns dict with: price, market_cap, pe_ratio, etc.
        """
        endpoint = f"quote/{ticker}"
        data = self._fetch(endpoint)

        if not data:
            return None

        # Extract key fields that screener typically uses
        quote = {
            'price': data.get('price', 0),
            'change': data.get('change', 0),
            'change_pct': data.get('changesPercentage', 0) * 100,
            'market_cap': data.get('marketCap', 0),
            'pe_ratio': data.get('peRatio', 0),
            'eps': data.get('eps', 0),
            'earnings_date': data.get('earningsDate'),
            '52_week_high': data.get('52WeekHigh', 0),
            '52_week_low': data.get('52WeekLow', 0),
            'volume': data.get('volume', 0),
            'avg_volume': data.get('averageVolume', 0),
            'day_range': data.get('dayRange', ''),
            '52_week_range': data.get('52WeekRange', ''),
        }

        # Format earnings date if present
        if quote['earnings_date']:
            if isinstance(quote['earnings_date'], datetime):
                quote['earnings_date_str'] = quote['earnings_date'].strftime('%Y-%m-%d')
            elif isinstance(quote['earnings_date'], str):
                try:
                    quote['earnings_date_str'] = datetime.strptime(
                        quote['earnings_date'], '%Y-%m-%d'
                    ).strftime('%Y-%m-%d')
                except:
                    quote['earnings_date_str'] = quote['earnings_date']
            else:
                quote['earnings_date_str'] = str(quote['earnings_date'])
        else:
            quote['earnings_date_str'] = None

        return quote

    def get_earnings_calendar(self, ticker: str) -> Optional[Dict]:
        """Fetch upcoming earnings dates for a ticker.

        Replaces reliance on yf.Ticker().info['earningsDate']
        which can be None or malformed.
        """
        endpoint = f"earnings/{ticker}"
        data = self._fetch(endpoint)

        if not data or not isinstance(data, list):
            return None

        # FMP returns list of earnings events
        for event in data:
            try:
                start_date = event.get('startDate', '')
                end_date = event.get('endDate', '')
                if start_date:
                    if isinstance(start_date, datetime):
                        start_str = start_date.strftime('%Y-%m-%d')
                    elif isinstance(start_date, str):
                        start_str = start_date[:10]
                    else:
                        start_str = str(start_date)[:10]
                else:
                    start_str = None

                eps_estimate = event.get('epsEstimate', 0)
                surprise_pct = event.get('surprisePercentage', 0)

                return {
                    'ticker': ticker,
                    'start_date': start_str,
                    'eps_estimate': eps_estimate,
                    'surprise_pct': surprise_pct,
                    'raw_data': event,
                }
            except Exception:
                continue

        return None

    def get_key_metrics(self, ticker: str) -> Optional[Dict]:
        """Fetch key financial metrics and ratios from FMP.

        Includes: profit margins, growth rates, valuation metrics.
        """
        endpoint = f"key-metrics/{ticker}"
        data = self._fetch(endpoint)

        if not data or not isinstance(data, list) or len(data) == 0:
            return None

        # FMP typically returns latest period first
        metrics = data[0]

        return {
            'return_on_equity': metrics.get('returnOnEquity', 0) * 100 if metrics.get('returnOnEquity') else 0,
            'return_on_assets': metrics.get('returnOnAssets', 0) * 100 if metrics.get('returnOnAssets') else 0,
            'profit_margin': metrics.get('profitMargin', 0) * 100 if metrics.get('profitMargin') else 0,
            'operating_margin': metrics.get('operatingMargin', 0) * 100 if metrics.get('operatingMargin') else 0,
            'gross_margin': metrics.get('grossProfitMargin', 0) * 100 if metrics.get('grossProfitMargin') else 0,
            'revenue_growth': metrics.get('revenueGrowth', 0) * 100 if metrics.get('revenueGrowth') else 0,
            'earnings_growth': metrics.get('earningsGrowth', 0) * 100 if metrics.get('earningsGrowth') else 0,
            'debt_to_equity': metrics.get('debtToEquity', 0) if metrics.get('debtToEquity') else None,
            'current_ratio': metrics.get('currentRatio', 0) if metrics.get('currentRatio') else None,
            'book_value_per_share': metrics.get('bookValuePerShare', 0) if metrics.get('bookValuePerShare') else None,
        }


class FMPDataProvider:
    """Unified data provider combining historical, quote, and fundamental data from FMP.

    This is designed to be injected into the screener dashboard to replace
    direct yfinance dependencies.
    """

    def __init__(self, api_key: Optional[str] = None):
        self.historical = FMPHistoricalFetcher(api_key)
        self.quote = FMPHistoricalFetcher(api_key)  # reuse same pattern
        self.key_metrics = FMPHistoricalFetcher(api_key)

    def fetch_ticker_profile(self, ticker: str) -> Dict:
        """Fetch comprehensive ticker profile combining quote + key metrics.

        Returns a dict that can be used to populate screener columns
        previously sourced from yf.Ticker().info
        """
        quote = self.quote.get_live_quote(ticker)
        metrics = self.key_metrics.get_key_metrics(ticker)

        profile = {}
        if quote:
            profile.update({
                'current_price': quote.get('price'),
                'price_vs_52w_high': ((quote.get('price', 0) - quote.get('52_week_high', 0)) / quote.get('52_week_high', 1) * 100) if quote.get('52_week_high') else None,
                'price_vs_52w_low': ((quote.get('price', 0) - quote.get('52_week_low', 0)) / quote.get('52_week_low', 1) * 100) if quote.get('52_week_low') else None,
                'volume': quote.get('volume'),
                'avg_volume': quote.get('avg_volume'),
                'day_range': quote.get('day_range'),
                '52_week_range': quote.get('52_week_range'),
            })

        if metrics:
            profile.update({
                'return_on_equity': metrics.get('return_on_equity'),
                'profit_margin': metrics.get('profit_margin'),
                'operating_margin': metrics.get('operating_margin'),
                'gross_margin': metrics.get('gross_margin'),
                'revenue_growth': metrics.get('revenue_growth'),
                'earnings_growth': metrics.get('earnings_growth'),
                'debt_to_equity': metrics.get('debt_to_equity'),
                'current_ratio': metrics.get('current_ratio'),
                'book_value_per_share': metrics.get('book_value_per_share'),
            })

        return profile