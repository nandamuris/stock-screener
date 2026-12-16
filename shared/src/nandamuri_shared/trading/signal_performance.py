"""Signal Performance Report - Analyze how well buy/sell signals perform over time.

Tracks signal outcomes, win rates by score tier, phase, and market conditions.
Generates reports to help tune strategy parameters.
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd


def json_serializable(obj):
    """Convert non-serializable objects to JSON-serializable types."""
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.integer, np.floating)):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, pd.Timestamp):
        return obj.isoformat()
    if hasattr(obj, '__dict__'):
        return obj.__dict__
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class SignalPerformanceTracker:
    """Tracks signal performance for strategy analysis and tuning."""

    def __init__(self, data_dir: str = "./data/signal_performance"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.signals_file = self.data_dir / "signal_performance.json"
        self.signals: List[Dict] = self._load_signals()

    def _load_signals(self) -> List[Dict]:
        """Load signal records from disk."""
        if not self.signals_file.exists():
            return []
        try:
            with open(self.signals_file, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading signals: {e}")
            return []

    def _save_signals(self) -> None:
        """Save signals to disk."""
        with open(self.signals_file, 'w') as f:
            json.dump(self.signals, f, indent=2, default=json_serializable)

    def record_signal(
        self,
        ticker: str,
        signal_type: str,  # 'buy' or 'sell'
        score: float,
        phase: int,
        entry_price: float,
        stop_loss: Optional[float] = None,
        target: Optional[float] = None,
        signal_date: Optional[str] = None,
        reason: Optional[str] = None,
        details: Optional[Dict] = None,
        market_phase: Optional[str] = None,
        spy_trend: Optional[str] = None
    ) -> str:
        """Record a signal for future performance tracking.

        Args:
            ticker: Stock ticker
            signal_type: 'buy' or 'sell'
            score: Signal score
            phase: Market phase (1-4)
            entry_price: Entry price at signal time
            stop_loss: Stop loss price
            target: Target price
            signal_date: Date of signal (defaults to today)
            reason: Signal reason
            details: Additional signal details
            market_phase: Overall market phase
            spy_trend: SPY trend direction

        Returns:
            Signal ID for later outcome tracking
        """
        signal_date = signal_date or datetime.now().strftime('%Y-%m-%d')
        signal_id = f"{ticker}_{signal_type}_{signal_date}"

        record = {
            'signal_id': signal_id,
            'ticker': ticker,
            'signal_type': signal_type,
            'score': round(score, 1),
            'phase': phase,
            'entry_price': round(entry_price, 2),
            'stop_loss': round(stop_loss, 2) if stop_loss else None,
            'target': round(target, 2) if target else None,
            'signal_date': signal_date,
            'reason': reason,
            'details': details or {},
            'market_phase': market_phase,
            'spy_trend': spy_trend,
            'outcome': None,  # To be filled later
            'exit_price': None,
            'exit_date': None,
            'pnl_pct': None,
            'r_multiple': None,
            'days_held': None,
            'hit_target': None,
            'hit_stop': None,
        }

        self.signals.append(record)
        self._save_signals()
        logger.info(f"Recorded {signal_type} signal: {ticker} score={score}")
        return signal_id

    def update_outcome(
        self,
        signal_id: str,
        exit_price: float,
        exit_date: str,
        outcome: str,  # 'win', 'loss', 'break_even'
        exit_reason: Optional[str] = None
    ) -> None:
        """Update a signal with its outcome."""
        for record in self.signals:
            if record['signal_id'] == signal_id:
                record['outcome'] = outcome
                record['exit_price'] = round(exit_price, 2)
                record['exit_date'] = exit_date
                record['exit_reason'] = exit_reason

                # Calculate P&L
                entry = record['entry_price']
                if record['signal_type'] == 'buy':
                    record['pnl_pct'] = round((exit_price - entry) / entry * 100, 2)
                    risk = entry - (record.get('stop_loss') or entry * 0.95)
                    if risk > 0:
                        record['r_multiple'] = round((exit_price - entry) / risk, 2)
                    record['hit_target'] = exit_price >= (record.get('target') or float('inf'))
                    record['hit_stop'] = exit_price <= (record.get('stop_loss') or 0)
                else:  # sell
                    record['pnl_pct'] = round((entry - exit_price) / entry * 100, 2)
                    record['hit_target'] = True  # Sell signals are exits
                    record['hit_stop'] = False

                # Days held
                try:
                    d1 = datetime.strptime(record['signal_date'], '%Y-%m-%d')
                    d2 = datetime.strptime(exit_date, '%Y-%m-%d')
                    record['days_held'] = (d2 - d1).days
                except Exception:
                    record['days_held'] = None

                self._save_signals()
                logger.info(f"Updated outcome for {signal_id}: {outcome} P&L={record['pnl_pct']}%")
                return

        logger.warning(f"Signal not found: {signal_id}")

    def generate_report(self) -> Dict:
        """Generate comprehensive signal performance report."""
        if not self.signals:
            return {'message': 'No signals recorded yet'}

        df = pd.DataFrame(self.signals)
        completed = df[df['outcome'].notna()]

        report = {
            'total_signals': len(df),
            'completed_signals': len(completed),
            'open_signals': len(df) - len(completed),
        }

        if completed.empty:
            report['message'] = 'No completed signals yet'
            return report

        # Overall stats
        wins = completed[completed['outcome'] == 'win']
        losses = completed[completed['outcome'] == 'loss']
        be = completed[completed['outcome'] == 'break_even']

        report['win_rate_pct'] = round(len(wins) / len(completed) * 100, 2)
        report['avg_pnl_pct'] = round(completed['pnl_pct'].mean(), 2)
        report['total_pnl_pct'] = round(completed['pnl_pct'].sum(), 2)
        report['median_hold_days'] = round(completed['days_held'].median(), 1) if 'days_held' in completed else None

        # By signal type
        for sig_type in ['buy', 'sell']:
            type_df = completed[completed['signal_type'] == sig_type]
            if not type_df.empty:
                type_wins = type_df[type_df['outcome'] == 'win']
                report[f'{sig_type}_win_rate'] = round(len(type_wins) / len(type_df) * 100, 2)
                report[f'{sig_type}_avg_pnl'] = round(type_df['pnl_pct'].mean(), 2)
                report[f'{sig_type}_count'] = len(type_df)

        # By score tier
        score_tiers = [
            (90, 125, '90+ (Exceptional)'),
            (80, 90, '80-89 (Strong)'),
            (70, 80, '70-79 (Good)'),
            (60, 70, '60-69 (Marginal)'),
        ]
        tier_results = {}
        for min_s, max_s, label in score_tiers:
            tier_df = completed[(completed['score'] >= min_s) & (completed['score'] < max_s)]
            if not tier_df.empty:
                tier_wins = tier_df[tier_df['outcome'] == 'win']
                tier_results[label] = {
                    'count': len(tier_df),
                    'win_rate_pct': round(len(tier_wins) / len(tier_df) * 100, 2),
                    'avg_pnl_pct': round(tier_df['pnl_pct'].mean(), 2),
                }
        report['by_score_tier'] = tier_results

        # By phase
        phase_results = {}
        for phase in [1, 2, 3, 4]:
            phase_df = completed[completed['phase'] == phase]
            if not phase_df.empty:
                phase_wins = phase_df[phase_df['outcome'] == 'win']
                phase_results[f'Phase {phase}'] = {
                    'count': len(phase_df),
                    'win_rate_pct': round(len(phase_wins) / len(phase_df) * 100, 2),
                    'avg_pnl_pct': round(phase_df['pnl_pct'].mean(), 2),
                }
        report['by_phase'] = phase_results

        # R multiple stats
        r_values = completed['r_multiple'].dropna()
        if not r_values.empty:
            report['avg_r_multiple'] = round(r_values.mean(), 2)
            report['r_1_plus_pct'] = round((r_values >= 1.0).mean() * 100, 2)
            report['r_2_plus_pct'] = round((r_values >= 2.0).mean() * 100, 2)
            report['r_3_plus_pct'] = round((r_values >= 3.0).mean() * 100, 2)

        # Best and worst
        if not completed.empty:
            best = completed.loc[completed['pnl_pct'].idxmax()]
            worst = completed.loc[completed['pnl_pct'].idxmin()]
            report['best_trade'] = {
                'ticker': best['ticker'],
                'pnl_pct': best['pnl_pct'],
                'signal_date': best['signal_date'],
            }
            report['worst_trade'] = {
                'ticker': worst['ticker'],
                'pnl_pct': worst['pnl_pct'],
                'signal_date': worst['signal_date'],
            }

        return report

    def print_report(self) -> None:
        """Print formatted signal performance report."""
        report = self.generate_report()
        if 'message' in report:
            print(report['message'])
            return

        print("\n" + "=" * 60)
        print("SIGNAL PERFORMANCE REPORT")
        print("=" * 60)
        print(f"Total Signals: {report['total_signals']}")
        print(f"Completed: {report['completed_signals']}")
        print(f"Open: {report['open_signals']}")
        print(f"Win Rate: {report['win_rate_pct']:.1f}%")
        print(f"Avg P&L: {report['avg_pnl_pct']:.2f}%")
        print(f"Total P&L: {report['total_pnl_pct']:.2f}%")
        print(f"Median Hold Days: {report['median_hold_days']}")

        if 'buy_win_rate' in report:
            print(f"\nBuy Signals: {report.get('buy_count', 0)} trades, {report['buy_win_rate']:.1f}% win rate, avg {report.get('buy_avg_pnl', 0):.2f}%")
        if 'sell_win_rate' in report:
            print(f"Sell Signals: {report.get('sell_count', 0)} trades, {report['sell_win_rate']:.1f}% win rate, avg {report.get('sell_avg_pnl', 0):.2f}%")

        print("\nBy Score Tier:")
        for tier, stats in report.get('by_score_tier', {}).items():
            print(f"  {tier}: {stats['count']} trades, {stats['win_rate_pct']:.1f}% WR, avg {stats['avg_pnl_pct']:.2f}%")

        print("\nBy Phase:")
        for phase, stats in report.get('by_phase', {}).items():
            print(f"  {phase}: {stats['count']} trades, {stats['win_rate_pct']:.1f}% WR, avg {stats['avg_pnl_pct']:.2f}%")

        if 'avg_r_multiple' in report:
            print(f"\nAvg R Multiple: {report['avg_r_multiple']:.2f}R")
            print(f"Trades >= 1R: {report['r_1_plus_pct']:.1f}%")
            print(f"Trades >= 2R: {report['r_2_plus_pct']:.1f}%")
            print(f"Trades >= 3R: {report['r_3_plus_pct']:.1f}%")

        if 'best_trade' in report:
            print(f"\nBest: {report['best_trade']['ticker']} (+{report['best_trade']['pnl_pct']:.2f}%)")
            print(f"Worst: {report['worst_trade']['ticker']} ({report['worst_trade']['pnl_pct']:.2f}%)")

        print("=" * 60 + "\n")


# Global instance
signal_tracker = SignalPerformanceTracker()
