"""FMP-based analyst data fetcher - replaces yfinance ticker.info calls.

This module provides the same data fields that fetch_analyst_data() uses,
but pulls them from Financial Modeling Prep (FMP) which is far more reliable
than yfinance for institutional-grade estimates and short interest data.

Usage:
    from nandamuri_shared.data.fmp_analyst_fetcher import FMPAnalystFetcher
    fetcher = FMPAnalystFetcher()
    data = fetcher.fetch_analyst_data(["AAPL", "MSFT"])
"""
import logging
import os
import time
from datetime import datetime
from typing import Dict, List, Optional

import requests
from dotenv import load_dotenv

# Caching integration
from nandamuri_shared.data.fmp_cache import FHMCacheWrapper

load_dotenv()

logger = logging.getLogger(__name__)


class FMPAnalystFetcher:
    """Fetch analyst estimates, price targets, and short interest from FMP."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv('FMP_API_KEY')
        if not self.api_key:
            logger.warning(
                "No FMP API key found! Set FMP_API_KEY environment variable.\n"
                "Get free key at: https://site.financialmodelingprep.com/developer/docs"
            )
        self.base_url = "https://financialmodelingprep.com/api/v3"

    def _fetch(self, endpoint: str, params: Dict = None) -> Optional[Dict]:
        """Fetch from FMP API with basic rate limiting."""
        if not self.api_key:
            return None

        try:
            params = params or {}
            params['apikey'] = self.api_key

            url = f"{self.base_url}/{endpoint}"
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            # FMP returns list for most endpoints
            if isinstance(data, list) and len(data) > 0:
                return data[0]
            return data

        except Exception as e:
            logger.error(f"Error fetching from FMP analyst: {e}")
            return None

    def fetch_analyst_data(self, tickers: List[str]) -> Dict[str, Dict]:
        """Fetch analyst estimates for a list of tickers.

        Returns a dict keyed by ticker with the same structure that
        fetch_analyst_data() in screener_dashboard_final.py expects.
        """
        results = {}
        for tk in tickers:
            try:
                # FMP endpoint for quote includes most of what we need
                data = self._fetch(f"quote/{tk}")
                if not data:
                    continue

                # Analyst estimates from FMP
                target_mean = data.get('targetMeanPrice')
                target_median = data.get('targetMedianPrice')
                target_high = data.get('targetHighPrice')
                target_low = data.get('targetLowPrice')
                num_analysts = data.get('numberOfAnalystOpinions')

                # EPS estimates
                eps_current = data.get('epsCurrentQuarter') or data.get('epsCurrentYear')
                eps_next = data.get('epsNextQuarter') or data.get('epsNextYear')
                eps_forward = data.get('forwardEps')
                eps_trailing = data.get('trailingTwelveMonthsEps')

                # Revenue estimates
                rev_current = data.get('revenueCurrentQuarter') or data.get('revenueCurrentYear')
                rev_next = data.get('revenueNextQuarter') or data.get('revenueNextYear')

                # Recommendation
                rec = data.get('recommendationKey')  # 1=Strong Buy, 5=Strong Sell
                rec_key = {
                    1: "Strong Buy", 2: "Buy", 3: "Hold",
                    4: "Sell", 5: "Strong Sell"
                }
                recommendation = rec_key.get(int(rec) if rec else None, "N/A")

                # Short interest
                short_pct = data.get('shortPercentFloat', 0) * 100 if data.get('shortPercentFloat') else 0
                short_ratio = data.get('shortRatio', 0)  # Days to cover
                shares_short = data.get('sharesShort')
                shares_short_prev = data.get('sharesShortPriorMonth')
                short_change_pct = (
                    ((shares_short - shares_short_prev) / shares_short_prev * 100)
                    if shares_short and shares_short_prev else 0
                )

                # Institutional ownership
                inst_pct = data.get('heldPercentInstitutions', 0) * 100 if data.get('heldPercentInstitutions') else 0
                insider_pct = data.get('heldPercentInsiders', 0) * 100 if data.get('heldPercentInsiders') else 0

                # Earnings date
                earnings_date = data.get('earningsDate')
                if earnings_date:
                    if isinstance(earnings_date, list) and earnings_date:
                        earnings_date = earnings_date[0]
                    if hasattr(earnings_date, 'strftime'):
                        earnings_date = earnings_date.strftime('%Y-%m-%d')
                    else:
                        try:
                            earnings_date = datetime.strptime(str(earnings_date), '%Y-%m-%d').strftime('%Y-%m-%d')
                        except:
                            earnings_date = None

                results[tk] = {
                    'ticker': tk,
                    'target_mean': target_mean,
                    'target_median': target_median,
                    'target_high': target_high,
                    'target_low': target_low,
                    'num_analysts': num_analysts,
                    'eps_current': eps_current,
                    'eps_next': eps_next,
                    'eps_forward': eps_forward,
                    'eps_trailing': eps_trailing,
                    'rev_current': rev_current,
                    'rev_next': rev_next,
                    'recommendation': recommendation,
                    'rec_mean': int(rec) if rec else None,
                    'short_pct': short_pct,
                    'short_ratio': short_ratio,
                    'shares_short': shares_short,
                    'short_change_pct': short_change_pct,
                    'inst_pct': inst_pct,
                    'insider_pct': insider_pct,
                    'earnings_date': earnings_date,
                }

            except Exception as e:
                logger.error(f"Error fetching analyst data for {tk}: {e}")
                continue

        return results

    def fetch_batch_analyst_data(self, tickers: List[str], batch_size: int = 50) -> Dict[str, Dict]:
        """Fetch analyst data in batches to respect FMP rate limits."""
        all_results = {}
        for i in range(0, len(tickers), batch_size):
            batch = tickers[i:i + batch_size]
            batch_results = self.fetch_analyst_data(batch)
            all_results.update(batch_results)
            # Respect FMP rate limits (~250 calls/day free tier)
            time.sleep(0.5)
        return all_results