"""Earnings filter to avoid trading around earnings announcements.

This module checks upcoming earnings dates and filters out stocks
reporting within a configurable window to avoid earnings gap risk.
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import yfinance as yf

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class EarningsFilter:
    """Filter stocks based on upcoming earnings announcements."""

    def __init__(self, blackout_days: int = 7):
        """Initialize the earnings filter.

        Args:
            blackout_days: Number of days before/after earnings to avoid trading
        """
        self.blackout_days = blackout_days
        self._earnings_cache: Dict[str, Optional[datetime]] = {}

    def get_next_earnings_date(self, ticker: str) -> Optional[datetime]:
        """Get the next earnings date for a ticker.

        Args:
            ticker: Stock ticker symbol

        Returns:
            Next earnings date or None if not available
        """
        if ticker in self._earnings_cache:
            return self._earnings_cache[ticker]

        try:
            stock = yf.Ticker(ticker)
            calendar = stock.calendar

            if calendar is not None and hasattr(calendar, 'empty') and not calendar.empty:
                # Try to find earnings date in calendar
                for col in calendar.columns:
                    if 'Earnings' in str(col) or 'earnings' in str(col).lower():
                        val = calendar[col].iloc[0]
                        if pd_notna(val):
                            earnings_date = pd_to_datetime(val)
                            self._earnings_cache[ticker] = earnings_date
                            return earnings_date

            # Fallback: try to parse from earnings_dates
            earnings_dates = stock.earnings_dates
            if earnings_dates is not None and hasattr(earnings_dates, 'empty') and not earnings_dates.empty:
                # Get the most recent future date
                future_dates = earnings_dates[earnings_dates.index > datetime.now()]
                if len(future_dates) > 0:
                    next_date = future_dates.index[0]
                    self._earnings_cache[ticker] = next_date
                    return next_date

            self._earnings_cache[ticker] = None
            return None

        except Exception as e:
            logger.warning(f"Could not fetch earnings for {ticker}: {e}")
            self._earnings_cache[ticker] = None
            return None

    def is_in_blackout_window(self, ticker: str,
                               reference_date: Optional[datetime] = None) -> Dict:
        """Check if a ticker is in the earnings blackout window.

        Args:
            ticker: Stock ticker symbol
            reference_date: Reference date (defaults to now)

        Returns:
            Dict with 'in_blackout', 'days_to_earnings', 'earnings_date', 'reason'
        """
        if reference_date is None:
            reference_date = datetime.now()

        earnings_date = self.get_next_earnings_date(ticker)

        if earnings_date is None:
            # No earnings data available - allow trading but flag
            return {
                'in_blackout': False,
                'days_to_earnings': None,
                'earnings_date': None,
                'reason': 'No earnings data available',
                'allow_trade': True
            }

        # Handle timezone comparison safely
        try:
            if hasattr(earnings_date, 'tzinfo') and earnings_date.tzinfo is not None:
                if reference_date.tzinfo is None:
                    earnings_date = earnings_date.replace(tzinfo=None)
            days_to_earnings = (earnings_date - reference_date).days
        except Exception:
            days_to_earnings = 999

        # Check if earnings is within blackout window (before or after)
        if abs(days_to_earnings) <= self.blackout_days:
            return {
                'in_blackout': True,
                'days_to_earnings': days_to_earnings,
                'earnings_date': earnings_date,
                'reason': f"Earnings in {days_to_earnings} days (within {self.blackout_days}-day blackout)",
                'allow_trade': False
            }

        return {
            'in_blackout': False,
            'days_to_earnings': days_to_earnings,
            'earnings_date': earnings_date,
            'reason': f"Earnings in {days_to_earnings} days (outside blackout)",
            'allow_trade': True
        }

    def filter_tickers(self, tickers: List[str],
                       reference_date: Optional[datetime] = None) -> Dict[str, Dict]:
        """Filter a list of tickers, removing those in earnings blackout.

        Args:
            tickers: List of stock ticker symbols
            reference_date: Reference date (defaults to now)

        Returns:
            Dict with 'allowed' and 'blocked' ticker lists with details
        """
        allowed = []
        blocked = {}

        for ticker in tickers:
            result = self.is_in_blackout_window(ticker, reference_date)
            if result['allow_trade']:
                allowed.append(ticker)
            else:
                blocked[ticker] = result

        return {
            'allowed': allowed,
            'blocked': blocked,
            'total': len(tickers),
            'allowed_count': len(allowed),
            'blocked_count': len(blocked)
        }


# Helper functions for pandas compatibility
def pd_notna(val) -> bool:
    """Check if value is not NA (pandas compatible)."""
    try:
        import pandas as pd
        return pd.notna(val)
    except Exception:
        return val is not None and str(val) != 'NaT' and str(val) != 'nan'


def pd_to_datetime(val):
    """Convert value to datetime (pandas compatible)."""
    try:
        import pandas as pd
        return pd.to_datetime(val).to_pydatetime()
    except Exception:
        return val


# Global instance with default 7-day blackout
earnings_filter = EarningsFilter(blackout_days=7)
