"""Sector Rotation Overlay - Analyze sector strength to filter signals.

Provides sector-level analysis to help avoid buying stocks in weak sectors
and favor stocks in leading sectors. Adds sector context to buy/sell signals.
"""

import logging
from collections import defaultdict
from typing import Dict, List, Optional

import pandas as pd

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class SectorRotationAnalyzer:
    """Analyzes sector strength and rotation for signal filtering."""

    # Sector mapping for common S&P 500 tickers
    SECTOR_MAP = {
        # Technology
        'AAPL': 'Technology', 'MSFT': 'Technology', 'NVDA': 'Technology',
        'GOOGL': 'Technology', 'GOOG': 'Technology', 'META': 'Technology',
        'AVGO': 'Technology', 'ADBE': 'Technology', 'CSCO': 'Technology',
        'ACN': 'Technology', 'TXN': 'Technology', 'QCOM': 'Technology',
        'AMD': 'Technology', 'INTU': 'Technology', 'ADI': 'Technology',
        'ANET': 'Technology', 'MRVL': 'Technology', 'CRWD': 'Technology',
        'PLTR': 'Technology', 'SNPS': 'Technology', 'CDNS': 'Technology',
        'TEAM': 'Technology', 'ADSK': 'Technology', 'ORCL': 'Technology',
        'IBM': 'Technology', 'HPQ': 'Technology', 'INTC': 'Technology',
        'SMCI': 'Technology', 'DELL': 'Technology', 'HP': 'Technology',

        # Communication Services
        'NFLX': 'Communication Services', 'DIS': 'Communication Services',
        'CMCSA': 'Communication Services', 'T': 'Communication Services',
        'VZ': 'Communication Services', 'TMUS': 'Communication Services',
        'CHTR': 'Communication Services', 'PARA': 'Communication Services',
        'WBD': 'Communication Services', 'SNAP': 'Communication Services',
        'PINS': 'Communication Services', 'ROKU': 'Communication Services',

        # Consumer Discretionary
        'AMZN': 'Consumer Discretionary', 'TSLA': 'Consumer Discretionary',
        'HD': 'Consumer Discretionary', 'MCD': 'Consumer Discretionary',
        'NKE': 'Consumer Discretionary', 'SBUX': 'Consumer Discretionary',
        'TJX': 'Consumer Discretionary', 'BKNG': 'Consumer Discretionary',
        'MAR': 'Consumer Discretionary', 'HLT': 'Consumer Discretionary',
        'LOW': 'Consumer Discretionary', 'F': 'Consumer Discretionary',
        'GM': 'Consumer Discretionary', 'RIVN': 'Consumer Discretionary',
        'LCID': 'Consumer Discretionary', 'CCL': 'Consumer Discretionary',
        'NCLH': 'Consumer Discretionary', 'RCL': 'Consumer Discretionary',
        'DAL': 'Consumer Discretionary', 'AAL': 'Consumer Discretionary',
        'UAL': 'Consumer Discretionary', 'LUV': 'Consumer Discretionary',
        'MGM': 'Consumer Discretionary', 'WYNN': 'Consumer Discretionary',
        'LVS': 'Consumer Discretionary', 'CZR': 'Consumer Discretionary',
        'BYD': 'Consumer Discretionary',

        # Consumer Staples
        'PG': 'Consumer Staples', 'KO': 'Consumer Staples', 'PEP': 'Consumer Staples',
        'WMT': 'Consumer Staples', 'COST': 'Consumer Staples', 'PEP': 'Consumer Staples',
        'CL': 'Consumer Staples', 'KMB': 'Consumer Staples', 'GIS': 'Consumer Staples',
        'K': 'Consumer Staples', 'HRL': 'Consumer Staples', 'SJM': 'Consumer Staples',
        'MKC': 'Consumer Staples', 'HSY': 'Consumer Staples', 'CLX': 'Consumer Staples',
        'CHD': 'Consumer Staples', 'ED': 'Consumer Staples',

        # Health Care
        'UNH': 'Health Care', 'JNJ': 'Health Care', 'LLY': 'Health Care',
        'ABBV': 'Health Care', 'MRK': 'Health Care', 'TMO': 'Health Care',
        'ABT': 'Health Care', 'MDT': 'Health Care', 'DHR': 'Health Care',
        'BMY': 'Health Care', 'AMGN': 'Health Care', 'GILD': 'Health Care',
        'CVS': 'Health Care', 'CI': 'Health Care', 'HUM': 'Health Care',
        'ISRG': 'Health Care', 'ZTS': 'Health Care', 'SYK': 'Health Care',
        'BSX': 'Health Care', 'IDXX': 'Health Care', 'BIIB': 'Health Care',
        'REGN': 'Health Care', 'VRTX': 'Health Care', 'ILMN': 'Health Care',
        'MOD': 'Health Care', 'DXCM': 'Health Care', 'RMD': 'Health Care',
        'HOLX': 'Health Care', 'PODD': 'Health Care', 'ALGN': 'Health Care',

        # Financials
        'JPM': 'Financials', 'V': 'Financials', 'MA': 'Financials', 'BAC': 'Financials',
        'WFC': 'Financials', 'SPGI': 'Financials', 'BLK': 'Financials', 'GS': 'Financials',
        'AXP': 'Financials', 'PLD': 'Financials', 'CB': 'Financials', 'MCO': 'Financials',
        'PNC': 'Financials', 'USB': 'Financials', 'TFC': 'Financials', 'COF': 'Financials',
        'AJG': 'Financials', 'MMC': 'Financials', 'AON': 'Financials', 'WTW': 'Financials',
        'TRV': 'Financials', 'PGR': 'Financials', 'ALL': 'Financials', 'MET': 'Financials',
        'PRU': 'Financials', 'AIG': 'Financials', 'CBRE': 'Financials', 'VICI': 'Financials',
        'O': 'Financials', 'PLD': 'Financials', 'WELL': 'Financials', 'EXR': 'Financials',
        'EQIX': 'Financials', 'DLR': 'Financials', 'SBAC': 'Financials', 'AMT': 'Financials',
        'CROWN': 'Financials', 'SPG': 'Financials', 'VNO': 'Financials',

        # Industrials
        'BA': 'Industrials', 'CAT': 'Industrials', 'GE': 'Industrials', 'MMM': 'Industrials',
        'HON': 'Industrials', 'UPS': 'Industrials', 'LMT': 'Industrials', 'RTX': 'Industrials',
        'UNP': 'Industrials', 'NSC': 'Industrials', 'CSX': 'Industrials', 'GD': 'Industrials',
        'NOC': 'Industrials', 'LHX': 'Industrials', 'TDG': 'Industrials', 'ROK': 'Industrials',
        'ITW': 'Industrials', 'EMR': 'Industrials', 'ETN': 'Industrials', 'PH': 'Industrials',
        'CARR': 'Industrials', 'OTIS': 'Industrials', 'AL': 'Industrials', 'WRB': 'Industrials',
        'FAST': 'Industrials', 'VRSK': 'Industrials', 'VRSN': 'Industrials', 'CMI': 'Industrials',
        'XYL': 'Industrials', 'AOS': 'Industrials', 'FLS': 'Industrials', 'IEX': 'Industrials',
        'DOV': 'Industrials', 'XYZ': 'Industrials', 'URI': 'Industrials', 'GWW': 'Industrials',

        # Energy
        'XOM': 'Energy', 'CVX': 'Energy', 'COP': 'Energy', 'EOG': 'Energy',
        'SLB': 'Energy', 'PXD': 'Energy', 'KMI': 'Energy', 'WMB': 'Energy',
        'OKE': 'Energy', 'EPD': 'Energy', 'MPLX': 'Energy', 'VLO': 'Energy',
        'MPC': 'Energy', 'PSX': 'Energy', 'HES': 'Energy', 'DVN': 'Energy',
        'FANG': 'Energy', 'CTRA': 'Energy', 'MRO': 'Energy', 'APA': 'Energy',
        'OXY': 'Energy', 'BKR': 'Energy', 'HAL': 'Energy', 'NOV': 'Energy',

        # Materials
        'LIN': 'Materials', 'APD': 'Materials', 'FCX': 'Materials', 'NEM': 'Materials',
        'NUE': 'Materials', 'CTVA': 'Materials', 'ECL': 'Materials', 'SHW': 'Materials',
        'FMC': 'Materials', 'ALB': 'Materials', 'MOS': 'Materials', 'NTR': 'Materials',
        'IFF': 'Materials', 'DOW': 'Materials', 'DD': 'Materials', 'AVY': 'Materials',
        'PKG': 'Materials', 'WRK': 'Materials', 'IP': 'International Paper',

        # Real Estate
        'SPG': 'Real Estate', 'PLD': 'Real Estate', 'EQIX': 'Real Estate', 'WELL': 'Real Estate',
        'DLR': 'Real Estate', 'AMT': 'Real Estate', 'SBAC': 'Real Estate', 'CROWN': 'Real Estate',
        'VNO': 'Real Estate', 'O': 'Real Estate', 'VICI': 'Real Estate', 'EXR': 'Real Estate',
        'AVB': 'Real Estate', 'EQR': 'Real Estate', 'UDR': 'Real Estate', 'MAA': 'Real Estate',
        'WRE': 'Real Estate', 'REG': 'Real Estate', 'KIM': 'Real Estate', 'FRT': 'Real Estate',

        # Utilities
        'NEE': 'Utilities', 'DUK': 'Utilities', 'SO': 'Utilities', 'D': 'Utilities',
        'EXC': 'Utilities', 'XEL': 'Utilities', 'WEC': 'Utilities', 'PEG': 'Utilities',
        'SRE': 'Utilities', 'AEP': 'Utilities', 'ED': 'Utilities', 'CMS': 'Utilities',
        'DTE': 'Utilities', 'FE': 'Utilities', 'ATO': 'Utilities', 'NI': 'Utilities',
        'OGE': 'Utilities', 'PNW': 'Utilities', 'AWR': 'Utilities', 'Y': 'Utilities',

        # Energy (additional)
        'SLB': 'Energy', 'HAL': 'Energy', 'BKR': 'Energy', 'NOV': 'Energy',
    }

    def __init__(self):
        self.sector_performance: Dict[str, Dict] = {}
        self.sector_rankings: List[Dict] = []

    def get_sector(self, ticker: str) -> str:
        """Get sector for a ticker, returns 'Unknown' if not mapped."""
        return self.SECTOR_MAP.get(ticker.upper(), 'Unknown')

    def calculate_sector_strength(
        self,
        price_data: Dict[str, pd.DataFrame],
        spy_data: pd.DataFrame,
        lookback_days: int = 20
    ) -> Dict[str, Dict]:
        """Calculate relative strength for each sector vs SPY.

        Args:
            price_data: Dict of ticker -> OHLCV DataFrame
            spy_data: SPY OHLCV DataFrame
            lookback_days: Number of days to look back for performance

        Returns:
            Dict of sector -> performance metrics
        """
        # Calculate SPY return over lookback period
        if len(spy_data) < lookback_days:
            spy_return = 0
        else:
            spy_start = spy_data['Close'].iloc[-lookback_days]
            spy_end = spy_data['Close'].iloc[-1]
            spy_return = ((spy_end - spy_start) / spy_start) * 100

        # Group tickers by sector
        sector_stocks: Dict[str, List[str]] = defaultdict(list)
        for ticker in price_data:
            sector = self.get_sector(ticker)
            sector_stocks[sector].append(ticker)

        # Calculate sector average return
        sector_results = {}
        for sector, tickers in sector_stocks.items():
            returns = []
            for ticker in tickers:
                df = price_data[ticker]
                if len(df) < lookback_days:
                    continue
                start_price = df['Close'].iloc[-lookback_days]
                end_price = df['Close'].iloc[-1]
                ret = ((end_price - start_price) / start_price) * 100
                returns.append(ret)

            if not returns:
                continue

            avg_return = sum(returns) / len(returns)
            relative_strength = avg_return - spy_return

            sector_results[sector] = {
                'avg_return_pct': round(avg_return, 2),
                'relative_strength_vs_spy': round(relative_strength, 2),
                'spy_return_pct': round(spy_return, 2),
                'stock_count': len(returns),
                'tickers': tickers,
            }

        # Rank sectors by relative strength
        ranked = sorted(
            sector_results.items(),
            key=lambda x: x[1]['relative_strength_vs_spy'],
            reverse=True
        )

        self.sector_performance = sector_results
        self.sector_rankings = [
            {
                'rank': i + 1,
                'sector': sector,
                'relative_strength': data['relative_strength_vs_spy'],
                'avg_return': data['avg_return_pct'],
                'stock_count': data['stock_count'],
            }
            for i, (sector, data) in enumerate(ranked)
        ]

        return sector_results

    def get_sector_score(self, ticker: str) -> Dict:
        """Get sector strength score for a single ticker.

        Args:
            ticker: Stock ticker

        Returns:
            Dict with sector, rank, relative_strength, strength_label
        """
        sector = self.get_sector(ticker)

        if not self.sector_rankings:
            return {
                'sector': sector,
                'rank': None,
                'relative_strength': None,
                'strength_label': 'Unknown',
                'filter_signal': False,
            }

        # Find sector in rankings
        sector_info = None
        for item in self.sector_rankings:
            if item['sector'] == sector:
                sector_info = item
                break

        if sector_info is None:
            return {
                'sector': sector,
                'rank': None,
                'relative_strength': None,
                'strength_label': 'Unknown',
                'filter_signal': False,
            }

        rs = sector_info['relative_strength']
        rank = sector_info['rank']

        # Determine strength label
        if rs >= 5:
            label = 'Leading'
        elif rs >= 2:
            label = 'Strong'
        elif rs >= -2:
            label = 'Neutral'
        elif rs >= -5:
            label = 'Weak'
        else:
            label = 'Lagging'

        # Filter signal if sector is lagging (rs < -5)
        filter_signal = rs < -5

        return {
            'sector': sector,
            'rank': rank,
            'relative_strength': rs,
            'strength_label': label,
            'filter_signal': filter_signal,
            'total_sectors': len(self.sector_rankings),
        }

    def print_sector_rankings(self) -> None:
        """Print sector strength rankings."""
        if not self.sector_rankings:
            print("No sector data available. Run calculate_sector_strength first.")
            return

        print("\n" + "=" * 70)
        print("SECTOR ROTATION ANALYSIS")
        print("=" * 70)
        print(f"{'Rank':<6} {'Sector':<30} {'Rel Strength':<14} {'Avg Return':<12} {'Stocks':<8}")
        print("-" * 70)
        for item in self.sector_rankings:
            rs = item['relative_strength']
            rs_str = f"{rs:+.2f}%" if rs is not None else "N/A"
            print(
                f"{item['rank']:<6} {item['sector']:<30} {rs_str:<14} "
                f"{item['avg_return']:+.2f}%   {item['stock_count']:<8}"
            )
        print("=" * 70 + "\n")


# Global instance
sector_analyzer = SectorRotationAnalyzer()
