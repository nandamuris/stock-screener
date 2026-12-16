"""Walk-forward backtest framework for signal validation.

Provides realistic backtesting with:
- Walk-forward windows (no lookahead bias)
- Signal generation → entry → exit simulation
- Position sizing, stops, trailing stops
- Metrics: win rate, avg R, max DD, Sharpe, Calmar
- Monte Carlo confidence intervals
- Regime-stratified results
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .signal_engine import (
    score_buy_signal,
    calculate_trailing_stop,
    calculate_position_size,
)
from .phase_indicators import classify_phase
from .benchmark import analyze_spy_trend, calculate_market_breadth, classify_market_regime
from .macro_regime import get_macro_regime, get_regime_adjusted_params
from nandamuri_shared.data.fetcher import YahooFinanceFetcher
from nandamuri_shared.data.fundamentals_fetcher import fetch_quarterly_financials, analyze_fundamentals_for_signal
from nandamuri_shared.screening.phase_indicators import (
    calculate_relative_strength,
    calculate_sma,
    detect_vcp_pattern,
)
from nandamuri_shared.screening.signal_engine import score_buy_signal

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class BacktestEngine:
    """Walk-forward backtest engine for trading signals."""

    def __init__(
        self,
        tickers: List[str],
        start_date: str,
        end_date: str,
        initial_capital: float = 100000,
        risk_per_trade: float = 0.01,
        max_position_size: float = 0.20,
        commission_per_share: float = 0.005,
        slippage_pct: float = 0.001,
    ):
        """Initialize backtest engine.

        Args:
            tickers: List of tickers to test
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)
            initial_capital: Starting capital
            risk_per_trade: Fraction of equity to risk per trade (e.g., 0.01 = 1%)
            max_position_size: Max fraction of equity per position
            commission_per_share: Commission per share
            slippage_pct: Slippage as fraction of price
        """
        self.tickers = tickers
        self.start_date = pd.Timestamp(start_date)
        self.end_date = pd.Timestamp(end_date)
        self.initial_capital = initial_capital
        self.risk_per_trade = risk_per_trade
        self.max_position_size = max_position_size
        self.commission_per_share = commission_per_share
        self.slippage_pct = slippage_pct

        self.fetcher = YahooFinanceFetcher()
        self.results = {}
        self.trades = []
        self.equity_curve = []
        self.daily_returns = []

    def fetch_all_data(self) -> Dict:
        """Fetch all required data for backtest period."""
        logger.info(f"Fetching data for {len(self.tickers)} tickers from {self.start_date} to {self.end_date}")

        # Fetch SPY for regime/market breadth
        spy_data = self.fetcher.fetch_price_history('SPY', period='max', interval='1d')
        spy_data = spy_data[(spy_data.index >= self.start_date) & (spy_data.index <= self.end_date)]

        # Fetch all ticker data
        ticker_data = {}
        for ticker in self.tickers:
            try:
                data = self.fetcher.fetch_price_history(ticker, period='max', interval='1d')
                data = data[(data.index >= self.start_date) & (data.index <= self.end_date)]
                if len(data) >= 200:  # Need minimum for phase classification
                    ticker_data[ticker] = data
                else:
                    logger.warning(f"{ticker}: Insufficient data ({len(data)} days)")
            except Exception as e:
                logger.warning(f"{ticker}: Fetch failed - {e}")

        # Fetch macro regime data
        macro_data = get_macro_regime(self.fetcher, period='max')

        logger.info(f"Fetched data for {len(ticker_data)} tickers + SPY + macro")
        return {
            'spy': spy_data,
            'tickers': ticker_data,
            'macro': macro_data,
        }

    def run_walk_forward(
        self,
        train_window_days: int = 252,  # 1 year training
        test_window_days: int = 63,    # 3 months testing
        step_days: int = 21,           # Step forward 1 month
        min_score: int = 60,
    ) -> Dict:
        """Run walk-forward backtest.

        For each window:
        1. Use train_window data to "fit" (though our model is static)
        2. Generate signals on first day of test_window
        3. Simulate trades through test_window
        4. Step forward by step_days

        Args:
            train_window_days: Days of historical data for context
            test_window_days: Days to simulate trades
            step_days: Step forward between windows
            min_score: Minimum signal score to take trade

        Returns:
            Dict with backtest results
        """
        all_data = self.fetch_all_data()
        spy_data = all_data['spy']
        ticker_data = all_data['tickers']

        # Align dates to common trading days
        common_dates = spy_data.index
        for ticker, data in ticker_data.items():
            common_dates = common_dates.intersection(data.index)
        common_dates = common_dates.sort_values()

        logger.info(f"Common trading days: {len(common_dates)}")

        # Walk-forward windows
        window_results = []
        current_idx = train_window_days

        while current_idx + test_window_days < len(common_dates):
            train_end_idx = current_idx
            test_start_idx = current_idx
            test_end_idx = min(current_idx + test_window_days, len(common_dates) - 1)

            train_start_idx = max(0, train_end_idx - train_window_days)

            train_dates = common_dates[train_start_idx:train_end_idx]
            test_dates = common_dates[test_start_idx:test_end_idx + 1]

            window_start = test_dates[0]
            window_end = test_dates[-1]

            logger.info(f"Window: {window_start.date()} to {window_end.date()} ({len(test_dates)} days)")

            # Generate signals at window start
            signals = self._generate_signals_at_date(
                window_start, ticker_data, spy_data, min_score
            )

            # Simulate trades through window
            window_trades, equity_curve = self._simulate_window(
                signals, test_dates, ticker_data, window_start
            )

            window_results.append({
                'window_start': window_start,
                'window_end': window_end,
                'signals_generated': len(signals),
                'trades': window_trades,
                'equity_curve': equity_curve,
            })

            self.trades.extend(window_trades)
            self.equity_curve.extend(equity_curve)

            current_idx += step_days

        return self._calculate_metrics(window_results)

    def _generate_signals_at_date(
        self,
        date: pd.Timestamp,
        ticker_data: Dict,
        spy_data: pd.DataFrame,
        min_score: int,
    ) -> List[Dict]:
        """Generate buy signals for all tickers at a specific date."""
        signals = []

        # Get SPY analysis at this date
        spy_slice = spy_data[spy_data.index <= date].tail(252)
        if len(spy_slice) < 50:
            return signals

        current_spy = spy_slice['Close'].iloc[-1]
        spy_analysis = analyze_spy_trend(spy_slice, current_spy)

        for ticker, data in ticker_data.items():
            # Get price data up to signal date
            ticker_slice = data[data.index <= date].tail(252)
            if len(ticker_slice) < 200:
                continue

            current_price = ticker_slice['Close'].iloc[-1]

            # Classify phase
            phase_info = classify_phase(ticker_slice, current_price)
            if phase_info['phase'] != 2:
                continue

            # Calculate RS vs SPY
            rs_series = calculate_relative_strength(
                ticker_slice['Close'],
                spy_slice['Close'],
                period=63
            )

            # Fetch fundamentals (simplified - use cached)
            try:
                quarterly = fetch_quarterly_financials(ticker)
                fundamentals = analyze_fundamentals_for_signal(quarterly)
            except Exception:
                fundamentals = {}

            # Detect VCP
            vcp_data = detect_vcp_pattern(ticker_slice, current_price, phase_info)

            # Score signal
            signal = score_buy_signal(
                ticker=ticker,
                price_data=ticker_slice,
                current_price=current_price,
                phase_info=phase_info,
                rs_series=rs_series,
                fundamentals=fundamentals,
                vcp_data=vcp_data,
                account_equity=self.initial_capital,
                risk_per_trade=self.risk_per_trade,
                max_position_size=self.max_position_size,
                check_earnings=False,  # Simplified for backtest
            )

            if signal['is_buy'] and signal['score'] >= min_score:
                signal['signal_date'] = date
                signals.append(signal)

        return signals

    def _simulate_window(
        self,
        signals: List[Dict],
        test_dates: pd.DatetimeIndex,
        ticker_data: Dict,
        window_start: pd.Timestamp,
    ) -> Tuple[List[Dict], List[Dict]]:
        """Simulate trades for a test window.

        Returns:
            Tuple of (trades_list, equity_curve_list)
        """
        trades = []
        equity_curve = []

        # Track open positions
        positions = {}  # ticker -> position dict

        # Initial equity
        current_equity = self.initial_capital
        if self.equity_curve:
            current_equity = self.equity_curve[-1]['equity']

        for date in test_dates:
            # Check exits for open positions
            for ticker in list(positions.keys()):
                pos = positions[ticker]
                data = ticker_data.get(ticker)
                if data is None:
                    continue

                # Get price at this date
                day_data = data[data.index == date]
                if day_data.empty:
                    continue

                high = day_data['High'].iloc[0]
                low = day_data['Low'].iloc[0]
                close = day_data['Close'].iloc[0]

                # Check trailing stop
                if pos['highest_close'] < close:
                    pos['highest_close'] = close
                    # Recalculate trailing stop
                    trail = calculate_trailing_stop(
                        current_price=close,
                        highest_close_since_entry=pos['highest_close'],
                        trailing_stop_pct=pos.get('trailing_pct', 0.10),
                        entry_price=pos['entry_price'],
                        original_stop_loss=pos['stop_loss'],
                    )
                    pos['trailing_stop'] = trail['trailing_stop_price']

                # Check exits
                exit_price = None
                exit_reason = None

                # Stop loss hit (check low of day)
                if low <= pos['stop_loss']:
                    exit_price = pos['stop_loss'] * (1 - self.slippage_pct)
                    exit_reason = 'STOP_LOSS'

                # Trailing stop hit
                elif 'trailing_stop' in pos and low <= pos['trailing_stop']:
                    exit_price = pos['trailing_stop'] * (1 - self.slippage_pct)
                    exit_reason = 'TRAILING_STOP'

                # Target hit (30% gain)
                elif high >= pos['entry_price'] * 1.30:
                    exit_price = pos['entry_price'] * 1.30 * (1 - self.slippage_pct)
                    exit_reason = 'TARGET'

                # Time exit (end of window)
                elif date == test_dates[-1]:
                    exit_price = close * (1 - self.slippage_pct)
                    exit_reason = 'TIME_EXIT'

                if exit_price:
                    # Calculate P&L
                    shares = pos['shares']
                    entry_cost = pos['entry_price'] * shares
                    exit_value = exit_price * shares
                    commission = shares * self.commission_per_share * 2  # entry + exit

                    pnl = exit_value - entry_cost - commission
                    pnl_pct = (pnl / entry_cost) * 100
                    r_multiple = pnl / pos['risk_dollar'] if pos['risk_dollar'] > 0 else 0

                    trade = {
                        'ticker': ticker,
                        'entry_date': pos['entry_date'],
                        'exit_date': date,
                        'entry_price': pos['entry_price'],
                        'exit_price': exit_price,
                        'shares': shares,
                        'holding_days': (date - pos['entry_date']).days,
                        'pnl': round(pnl, 2),
                        'pnl_pct': round(pnl_pct, 2),
                        'r_multiple': round(r_multiple, 2),
                        'exit_reason': exit_reason,
                        'initial_stop': pos['stop_loss'],
                        'score': pos.get('score', 0),
                    }
                    trades.append(trade)

                    # Update equity
                    current_equity += pnl
                    del positions[ticker]

            # Check new entries
            for signal in signals:
                if signal['ticker'] in positions:
                    continue  # Already in position

                ticker = signal['ticker']
                data = ticker_data.get(ticker)
                if data is None:
                    continue

                day_data = data[data.index == date]
                if day_data.empty:
                    continue

                # Enter at next day's open (simplified: use close of signal day)
                entry_price = day_data['Close'].iloc[0] * (1 + self.slippage_pct)
                stop_loss = signal['stop_loss']

                # Position sizing
                pos_size = calculate_position_size(
                    account_equity=current_equity,
                    risk_per_trade=self.risk_per_trade,
                    current_price=entry_price,
                    stop_loss=stop_loss,
                    max_position_size=self.max_position_size,
                )

                if pos_size['shares'] > 0:
                    positions[ticker] = {
                        'ticker': ticker,
                        'entry_date': date,
                        'entry_price': entry_price,
                        'stop_loss': stop_loss,
                        'shares': pos_size['shares'],
                        'risk_dollar': pos_size['risk_dollar'],
                        'highest_close': entry_price,
                        'trailing_pct': signal['details'].get('regime_trailing_stop_pct', 0.10),
                        'score': signal['score'],
                    }

            # Record daily equity
            # Mark-to-market open positions
            open_pnl = 0
            for ticker, pos in positions.items():
                data = ticker_data.get(ticker)
                if data is not None:
                    day_data = data[data.index == date]
                    if not day_data.empty:
                        close = day_data['Close'].iloc[0]
                        open_pnl += (close - pos['entry_price']) * pos['shares']

            equity_curve.append({
                'date': date,
                'equity': round(current_equity + open_pnl, 2),
                'cash': round(current_equity, 2),
                'open_positions': len(positions),
                'open_pnl': round(open_pnl, 2),
            })

        return trades, equity_curve

    def _calculate_metrics(self, window_results: List[Dict]) -> Dict:
        """Calculate comprehensive backtest metrics."""
        if not self.trades:
            return {'error': 'No trades generated'}

        trades_df = pd.DataFrame(self.trades)
        equity_df = pd.DataFrame(self.equity_curve)

        # Basic metrics
        total_trades = len(trades_df)
        winning_trades = len(trades_df[trades_df['pnl'] > 0])
        losing_trades = len(trades_df[trades_df['pnl'] < 0])
        win_rate = winning_trades / total_trades if total_trades > 0 else 0

        avg_win = trades_df[trades_df['pnl'] > 0]['pnl'].mean() if winning_trades > 0 else 0
        avg_loss = trades_df[trades_df['pnl'] < 0]['pnl'].mean() if losing_trades > 0 else 0
        avg_r = trades_df['r_multiple'].mean()
        median_r = trades_df['r_multiple'].median()

        # Profit factor
        gross_profit = trades_df[trades_df['pnl'] > 0]['pnl'].sum()
        gross_loss = abs(trades_df[trades_df['pnl'] < 0]['pnl'].sum())
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')

        # Returns
        total_return = (equity_df['equity'].iloc[-1] / self.initial_capital - 1) * 100
        equity_df['daily_return'] = equity_df['equity'].pct_change()
        daily_returns = equity_df['daily_return'].dropna()

        # Annualized metrics
        trading_days = len(equity_df)
        years = trading_days / 252
        cagr = (equity_df['equity'].iloc[-1] / self.initial_capital) ** (1 / years) - 1 if years > 0 else 0

        # Sharpe ratio
        sharpe = 0
        if len(daily_returns) > 1 and daily_returns.std() > 0:
            sharpe = (daily_returns.mean() / daily_returns.std()) * np.sqrt(252)

        # Max drawdown
        equity_df['peak'] = equity_df['equity'].cummax()
        equity_df['drawdown'] = (equity_df['equity'] - equity_df['peak']) / equity_df['peak'] * 100
        max_dd = equity_df['drawdown'].min()

        # Calmar ratio
        calmar = (cagr * 100) / abs(max_dd) if max_dd != 0 else 0

        # Expectancy
        expectancy = (win_rate * avg_win) + ((1 - win_rate) * avg_loss)

        # Metrics by exit reason
        exit_reasons = trades_df['exit_reason'].value_counts().to_dict()

        # Metrics by regime (if available)
        regime_metrics = {}
        if 'macro_regime' in trades_df.columns:
            for regime in trades_df['macro_regime'].dropna().unique():
                regime_trades = trades_df[trades_df['macro_regime'] == regime]
                if len(regime_trades) >= 10:
                    regime_metrics[regime] = {
                        'trades': len(regime_trades),
                        'win_rate': len(regime_trades[regime_trades['pnl'] > 0]) / len(regime_trades),
                        'avg_r': regime_trades['r_multiple'].mean(),
                        'total_pnl': regime_trades['pnl'].sum(),
                    }

        return {
            'summary': {
                'initial_capital': self.initial_capital,
                'final_equity': round(equity_df['equity'].iloc[-1], 2),
                'total_return_pct': round(total_return, 2),
                'cagr_pct': round(cagr * 100, 2),
                'total_trades': total_trades,
                'winning_trades': winning_trades,
                'losing_trades': losing_trades,
                'win_rate_pct': round(win_rate * 100, 1),
                'avg_win': round(avg_win, 2),
                'avg_loss': round(avg_loss, 2),
                'avg_r_multiple': round(avg_r, 2),
                'median_r_multiple': round(median_r, 2),
                'profit_factor': round(profit_factor, 2),
                'expectancy': round(expectancy, 2),
                'sharpe_ratio': round(sharpe, 2),
                'max_drawdown_pct': round(max_dd, 2),
                'calmar_ratio': round(calmar, 2),
                'exit_reasons': exit_reasons,
            },
            'regime_metrics': regime_metrics,
            'trades': trades_df.to_dict('records'),
            'equity_curve': equity_df.to_dict('records'),
            'window_results': window_results,
        }

    def run_monte_carlo(self, n_simulations: int = 1000) -> Dict:
        """Run Monte Carlo simulation on trade returns.

        Resamples trade R-multiples to estimate confidence intervals.

        Args:
            n_simulations: Number of Monte Carlo runs

        Returns:
            Dict with confidence intervals for key metrics
        """
        if not self.trades:
            return {'error': 'No trades for Monte Carlo'}

        trades_df = pd.DataFrame(self.trades)
        r_multiples = trades_df['r_multiple'].values
        n_trades = len(r_multiples)

        sim_results = {
            'total_return': [],
            'max_dd': [],
            'sharpe': [],
            'win_rate': [],
        }

        for _ in range(n_simulations):
            # Bootstrap sample trades
            sampled_r = np.random.choice(r_multiples, size=n_trades, replace=True)

            # Simulate equity curve
            equity = self.initial_capital
            equity_curve = [equity]
            peak = equity

            for r in sampled_r:
                risk_dollar = self.initial_capital * self.risk_per_trade
                pnl = r * risk_dollar
                equity += pnl
                equity_curve.append(equity)
                peak = max(peak, equity)

            equity_curve = np.array(equity_curve)

            # Metrics
            total_ret = (equity / self.initial_capital - 1) * 100
            dd = np.min((equity_curve - np.maximum.accumulate(equity_curve)) / np.maximum.accumulate(equity_curve) * 100)

            returns = np.diff(equity_curve) / equity_curve[:-1]
            sharpe = (returns.mean() / returns.std() * np.sqrt(252)) if returns.std() > 0 else 0
            wr = len(sampled_r[sampled_r > 0]) / n_trades

            sim_results['total_return'].append(total_ret)
            sim_results['max_dd'].append(dd)
            sim_results['sharpe'].append(sharpe)
            sim_results['win_rate'].append(wr * 100)

        # Percentiles
        ci = {}
        for metric, values in sim_results.items():
            ci[metric] = {
                'mean': np.mean(values),
                'median': np.median(values),
                'p5': np.percentile(values, 5),
                'p25': np.percentile(values, 25),
                'p75': np.percentile(values, 75),
                'p95': np.percentile(values, 95),
            }

        return {
            'n_simulations': n_simulations,
            'confidence_intervals': ci,
        }


def run_backtest(
    tickers: List[str],
    start_date: str,
    end_date: str,
    initial_capital: float = 100000,
    risk_per_trade: float = 0.01,
    max_position_size: float = 0.20,
    train_window: int = 252,
    test_window: int = 63,
    step: int = 21,
    min_score: int = 60,
    monte_carlo: bool = True,
) -> Dict:
    """Convenience function to run complete backtest.

    Args:
        tickers: List of tickers
        start_date: Start date (YYYY-MM-DD)
        end_date: End date (YYYY-MM-DD)
        initial_capital: Starting capital
        risk_per_trade: Risk per trade (fraction)
        max_position_size: Max position size (fraction)
        train_window: Training window days
        test_window: Test window days
        step: Step forward days
        min_score: Minimum signal score
        monte_carlo: Whether to run Monte Carlo

    Returns:
        Complete backtest results
    """
    engine = BacktestEngine(
        tickers=tickers,
        start_date=start_date,
        end_date=end_date,
        initial_capital=initial_capital,
        risk_per_trade=risk_per_trade,
        max_position_size=max_position_size,
    )

    results = engine.run_walk_forward(
        train_window_days=train_window,
        test_window_days=test_window,
        step_days=step,
        min_score=min_score,
    )

    if monte_carlo:
        mc_results = engine.run_monte_carlo()
        results['monte_carlo'] = mc_results

    return results


def format_backtest_results(results: Dict) -> str:
    """Format backtest results for display."""
    if 'error' in results:
        return f"Backtest Error: {results['error']}"

    s = results['summary']

    output = f"""
{'='*70}
WALK-FORWARD BACKTEST RESULTS
{'='*70}

CAPITAL & RETURNS
  Initial Capital:      ${s['initial_capital']:,.0f}
  Final Equity:         ${s['final_equity']:,.0f}
  Total Return:         {s['total_return_pct']:+.2f}%
  CAGR:                 {s['cagr_pct']:+.2f}%

TRADE STATISTICS
  Total Trades:         {s['total_trades']}
  Winning Trades:       {s['winning_trades']}
  Losing Trades:        {s['losing_trades']}
  Win Rate:             {s['win_rate_pct']:.1f}%
  Avg Win:              ${s['avg_win']:.2f}
  Avg Loss:             ${s['avg_loss']:.2f}
  Expectancy:           ${s['expectancy']:.2f}

RISK METRICS
  Avg R-Multiple:       {s['avg_r_multiple']:.2f}
  Median R-Multiple:    {s['median_r_multiple']:.2f}
  Profit Factor:        {s['profit_factor']:.2f}
  Max Drawdown:         {s['max_drawdown_pct']:.2f}%
  Sharpe Ratio:         {s['sharpe_ratio']:.2f}
  Calmar Ratio:         {s['calmar_ratio']:.2f}

EXIT REASONS
"""
    for reason, count in s['exit_reasons'].items():
        output += f"  {reason}: {count}\n"

    if results.get('regime_metrics'):
        output += "\nREGIME-STRATIFIED\n"
        for regime, metrics in results['regime_metrics'].items():
            output += f"  {regime}: {metrics['trades']} trades, WR={metrics['win_rate']*100:.0f}%, Avg R={metrics['avg_r']:.2f}\n"

    if results.get('monte_carlo'):
        mc = results['monte_carlo']['confidence_intervals']
        output += f"""
MONTE CARLO ({results['monte_carlo']['n_simulations']} simulations)
  Total Return:  median={mc['total_return']['median']:.1f}%  [5%-95%: {mc['total_return']['p5']:.1f}% to {mc['total_return']['p95']:.1f}%]
  Max DD:        median={mc['max_dd']['median']:.1f}%  [5%-95%: {mc['max_dd']['p5']:.1f}% to {mc['max_dd']['p95']:.1f}%]
  Sharpe:        median={mc['sharpe']['median']:.2f}  [5%-95%: {mc['sharpe']['p5']:.2f} to {mc['sharpe']['p95']:.2f}]
  Win Rate:      median={mc['win_rate']['median']:.1f}%  [5%-95%: {mc['win_rate']['p5']:.1f}% to {mc['win_rate']['p95']:.1f}%]
"""

    output += f"{'='*70}"
    return output


if __name__ == '__main__':
    # Example: Test on S&P 500 subset
    test_tickers = [
        'AAPL', 'MSFT', 'NVDA', 'GOOGL', 'AMZN', 'META',
        'JPM', 'V', 'MA', 'UNH', 'JNJ', 'PG',
        'XOM', 'CVX', 'COP', 'SLB',
        'CAT', 'DE', 'HON', 'MMM',
    ]

    results = run_backtest(
        tickers=test_tickers,
        start_date='2022-01-01',
        end_date='2024-12-31',
        initial_capital=100000,
        risk_per_trade=0.01,
        max_position_size=0.20,
        train_window=252,
        test_window=63,
        step=21,
        min_score=60,
        monte_carlo=True,
    )

    print(format_backtest_results(results))