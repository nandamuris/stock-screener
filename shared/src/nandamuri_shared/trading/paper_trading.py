"""Paper Trading Tracker - Track virtual trades without risking real capital.

Records buy/sell signals as paper trades, tracks P&L, MAE/MFE, win rate,
and other performance metrics for strategy validation before live trading.
"""

import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class PaperTrade:
    """Represents a single paper trade."""

    def __init__(
        self,
        ticker: str,
        entry_price: float,
        entry_date: str,
        stop_loss: float,
        target: float,
        shares: int,
        position_value: float,
        risk_dollar: float,
        signal_score: float,
        phase: int,
        reason: str,
        trade_id: Optional[str] = None
    ):
        self.trade_id = trade_id or f"{ticker}_{entry_date}"
        self.ticker = ticker
        self.entry_price = entry_price
        self.entry_date = entry_date
        self.stop_loss = stop_loss
        self.target = target
        self.shares = shares
        self.position_value = position_value
        self.risk_dollar = risk_dollar
        self.signal_score = signal_score
        self.phase = phase
        self.entry_reason = reason

        # Exit tracking
        self.exit_price: Optional[float] = None
        self.exit_date: Optional[str] = None
        self.exit_reason: Optional[str] = None
        self.exit_type: Optional[str] = None  # 'stop_loss', 'target', 'trailing_stop', 'manual', 'signal'

        # MAE/MFE tracking
        self.max_adverse_excursion: Optional[float] = None  # Max % down from entry
        self.max_favorable_excursion: Optional[float] = None  # Max % up from entry

        # Current status
        self.status = 'open'  # 'open', 'closed'
        self.pnl_dollar: Optional[float] = None
        self.pnl_pct: Optional[float] = None
        self.r_multiple: Optional[float] = None  # Profit/loss in R units

    def update_daily(
        self,
        high_price: float,
        low_price: float,
        close_price: float,
        date_str: str
    ) -> None:
        """Update MAE/MFE with daily price data."""
        if self.status != 'open':
            return

        # Calculate adverse excursion (max drawdown from entry)
        adverse_pct = ((self.entry_price - low_price) / self.entry_price * 100)
        if self.max_adverse_excursion is None or adverse_pct > self.max_adverse_excursion:
            self.max_adverse_excursion = round(adverse_pct, 2)

        # Calculate favorable excursion (max gain from entry)
        favorable_pct = ((high_price - self.entry_price) / self.entry_price * 100)
        if self.max_favorable_excursion is None or favorable_pct > self.max_favorable_excursion:
            self.max_favorable_excursion = round(favorable_pct, 2)

    def close(
        self,
        exit_price: float,
        exit_date: str,
        exit_reason: str,
        exit_type: str = 'signal'
    ) -> None:
        """Close the trade and calculate P&L."""
        self.exit_price = exit_price
        self.exit_date = exit_date
        self.exit_reason = exit_reason
        self.exit_type = exit_type
        self.status = 'closed'

        # Calculate P&L
        self.pnl_dollar = round((exit_price - self.entry_price) * self.shares, 2)
        self.pnl_pct = round((exit_price - self.entry_price) / self.entry_price * 100, 2)

        # Calculate R multiple
        risk_per_share = self.entry_price - self.stop_loss
        if risk_per_share > 0:
            self.r_multiple = round((exit_price - self.entry_price) / risk_per_share, 2)

    def to_dict(self) -> Dict:
        """Convert trade to dictionary for serialization."""
        return {
            'trade_id': self.trade_id,
            'ticker': self.ticker,
            'entry_price': self.entry_price,
            'entry_date': self.entry_date,
            'stop_loss': self.stop_loss,
            'target': self.target,
            'shares': self.shares,
            'position_value': self.position_value,
            'risk_dollar': self.risk_dollar,
            'signal_score': self.signal_score,
            'phase': self.phase,
            'entry_reason': self.entry_reason,
            'exit_price': self.exit_price,
            'exit_date': self.exit_date,
            'exit_reason': self.exit_reason,
            'exit_type': self.exit_type,
            'max_adverse_excursion': self.max_adverse_excursion,
            'max_favorable_excursion': self.max_favorable_excursion,
            'status': self.status,
            'pnl_dollar': self.pnl_dollar,
            'pnl_pct': self.pnl_pct,
            'r_multiple': self.r_multiple,
        }


class PaperTradingTracker:
    """Manages paper trades - open, close, update, and performance reporting."""

    def __init__(self, data_dir: str = "./data/paper_trading"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.trades_file = self.data_dir / "paper_trades.json"
        self.trades: List[PaperTrade] = self._load_trades()

    def _load_trades(self) -> List[PaperTrade]:
        """Load existing trades from disk."""
        if not self.trades_file.exists():
            return []
        try:
            with open(self.trades_file, 'r') as f:
                data = json.load(f)
            trades = []
            for item in data:
                trade = PaperTrade(
                    ticker=item['ticker'],
                    entry_price=item['entry_price'],
                    entry_date=item['entry_date'],
                    stop_loss=item['stop_loss'],
                    target=item['target'],
                    shares=item['shares'],
                    position_value=item['position_value'],
                    risk_dollar=item['risk_dollar'],
                    signal_score=item['signal_score'],
                    phase=item['phase'],
                    reason=item['entry_reason'],
                    trade_id=item['trade_id']
                )
                # Restore optional fields
                trade.exit_price = item.get('exit_price')
                trade.exit_date = item.get('exit_date')
                trade.exit_reason = item.get('exit_reason')
                trade.exit_type = item.get('exit_type')
                trade.max_adverse_excursion = item.get('max_adverse_excursion')
                trade.max_favorable_excursion = item.get('max_favorable_excursion')
                trade.status = item.get('status', 'open')
                trade.pnl_dollar = item.get('pnl_dollar')
                trade.pnl_pct = item.get('pnl_pct')
                trade.r_multiple = item.get('r_multiple')
                trades.append(trade)
            logger.info(f"Loaded {len(trades)} paper trades")
            return trades
        except Exception as e:
            logger.error(f"Error loading trades: {e}")
            return []

    def _save_trades(self) -> None:
        """Save trades to disk."""
        data = [t.to_dict() for t in self.trades]
        with open(self.trades_file, 'w') as f:
            json.dump(data, f, indent=2)

    def open_trade(
        self,
        ticker: str,
        entry_price: float,
        entry_date: str,
        stop_loss: float,
        target: float,
        shares: int,
        position_value: float,
        risk_dollar: float,
        signal_score: float,
        phase: int,
        reason: str,
        trade_id: Optional[str] = None
    ) -> PaperTrade:
        """Open a new paper trade."""
        # Check if we already have an open trade for this ticker
        existing = [t for t in self.trades if t.ticker == ticker and t.status == 'open']
        if existing:
            logger.warning(f"Open trade already exists for {ticker}, closing it first")
            self.close_trade(ticker, entry_price, entry_date, 'New signal replaced old', 'signal_replaced')

        trade = PaperTrade(
            ticker=ticker,
            entry_price=entry_price,
            entry_date=entry_date,
            stop_loss=stop_loss,
            target=target,
            shares=shares,
            position_value=position_value,
            risk_dollar=risk_dollar,
            signal_score=signal_score,
            phase=phase,
            reason=reason,
            trade_id=trade_id
        )
        self.trades.append(trade)
        self._save_trades()
        logger.info(f"Paper trade opened: {ticker} @ ${entry_price:.2f} ({shares} shares)")
        return trade

    def close_trade(
        self,
        ticker: str,
        exit_price: float,
        exit_date: str,
        exit_reason: str,
        exit_type: str = 'signal'
    ) -> Optional[PaperTrade]:
        """Close an open paper trade."""
        for trade in self.trades:
            if trade.ticker == ticker and trade.status == 'open':
                trade.close(exit_price, exit_date, exit_reason, exit_type)
                self._save_trades()
                logger.info(
                    f"Paper trade closed: {ticker} @ ${exit_price:.2f} "
                    f"P&L: ${trade.pnl_dollar:.2f} ({trade.pnl_pct:.2f}%) "
                    f"R: {trade.r_multiple} Reason: {exit_reason}"
                )
                return trade
        logger.warning(f"No open trade found for {ticker}")
        return None

    def update_daily_prices(
        self,
        price_data: Dict[str, pd.DataFrame],
        date_str: str
    ) -> None:
        """Update MAE/MFE and auto-close open trades if stop loss or target is hit."""
        for trade in self.trades:
            if trade.status != 'open':
                continue
            if trade.ticker not in price_data:
                continue
            df = price_data[trade.ticker]
            if df.empty:
                continue
            # Get the row for the date or the latest
            try:
                row = df.loc[date_str] if date_str in df.index else df.iloc[-1]
                high_price = float(row['High'])
                low_price = float(row['Low'])
                close_price = float(row['Close'])
                trade.update_daily(
                    high_price=high_price,
                    low_price=low_price,
                    close_price=close_price,
                    date_str=date_str
                )

                # ============================================================
                # AUTO-CLOSE: Check if stop loss or target was hit
                # ============================================================
                # Check stop loss first (protect capital)
                if low_price <= trade.stop_loss:
                    exit_price = trade.stop_loss
                    self.close_trade(
                        ticker=trade.ticker,
                        exit_price=exit_price,
                        exit_date=date_str,
                        exit_reason=f'Stop loss hit (${exit_price:.2f})',
                        exit_type='stop_loss'
                    )
                    logger.info(
                        f"AUTO-CLOSE STOP LOSS: {trade.ticker} @ ${exit_price:.2f} "
                        f"P&L: ${trade.pnl_dollar:.2f} ({trade.pnl_pct:.2f}%)"
                    )
                    continue

                # Check target hit
                if high_price >= trade.target:
                    exit_price = trade.target
                    self.close_trade(
                        ticker=trade.ticker,
                        exit_price=exit_price,
                        exit_date=date_str,
                        exit_reason=f'Target hit (${exit_price:.2f})',
                        exit_type='target'
                    )
                    logger.info(
                        f"AUTO-CLOSE TARGET: {trade.ticker} @ ${exit_price:.2f} "
                        f"P&L: ${trade.pnl_dollar:.2f} ({trade.pnl_pct:.2f}%)"
                    )
                    continue

            except Exception as e:
                logger.error(f"Error updating/auto-closing {trade.ticker}: {e}")
                continue
        self._save_trades()

    def auto_close_open_trades(
        self,
        current_prices: Dict[str, float],
        date_str: Optional[str] = None
    ) -> List[Dict]:
        """Manually auto-close open trades using current prices.

        This is useful for intra-day checks or end-of-day reconciliation
        when you have current prices but not full OHLCV data.

        Args:
            current_prices: Dict of ticker -> current price
            date_str: Date string for the close (defaults to today)

        Returns:
            List of closed trade summaries
        """
        if date_str is None:
            date_str = datetime.now().strftime('%Y-%m-%d')

        closed = []
        for trade in self.trades:
            if trade.status != 'open':
                continue
            if trade.ticker not in current_prices:
                continue

            price = current_prices[trade.ticker]

            # Check stop loss
            if price <= trade.stop_loss:
                result = self.close_trade(
                    ticker=trade.ticker,
                    exit_price=trade.stop_loss,
                    exit_date=date_str,
                    exit_reason=f'Stop loss hit (${trade.stop_loss:.2f})',
                    exit_type='stop_loss'
                )
                if result:
                    closed.append({
                        'ticker': trade.ticker,
                        'exit_price': trade.stop_loss,
                        'exit_type': 'stop_loss',
                        'pnl_dollar': result.pnl_dollar,
                        'pnl_pct': result.pnl_pct,
                        'r_multiple': result.r_multiple,
                    })

            # Check target
            elif price >= trade.target:
                result = self.close_trade(
                    ticker=trade.ticker,
                    exit_price=trade.target,
                    exit_date=date_str,
                    exit_reason=f'Target hit (${trade.target:.2f})',
                    exit_type='target'
                )
                if result:
                    closed.append({
                        'ticker': trade.ticker,
                        'exit_price': trade.target,
                        'exit_type': 'target',
                        'pnl_dollar': result.pnl_dollar,
                        'pnl_pct': result.pnl_pct,
                        'r_multiple': result.r_multiple,
                    })

        return closed

    def get_open_trades(self) -> List[PaperTrade]:
        """Get all open paper trades."""
        return [t for t in self.trades if t.status == 'open']

    def get_closed_trades(self) -> List[PaperTrade]:
        """Get all closed paper trades."""
        return [t for t in self.trades if t.status == 'closed']

    def get_performance_report(self) -> Dict:
        """Generate comprehensive performance report."""
        closed = self.get_closed_trades()
        open_trades = self.get_open_trades()

        if not closed:
            return {
                'total_trades': 0,
                'closed_trades': 0,
                'open_trades': len(open_trades),
                'message': 'No closed trades yet'
            }

        wins = [t for t in closed if t.pnl_dollar and t.pnl_dollar > 0]
        losses = [t for t in closed if t.pnl_dollar and t.pnl_dollar < 0]
        break_even = [t for t in closed if t.pnl_dollar and t.pnl_dollar == 0]

        total_pnl = sum(t.pnl_dollar for t in closed if t.pnl_dollar)
        total_r = sum(t.r_multiple for t in closed if t.r_multiple is not None)

        win_rate = len(wins) / len(closed) * 100 if closed else 0
        avg_win = sum(t.pnl_dollar for t in wins) / len(wins) if wins else 0
        avg_loss = sum(t.pnl_dollar for t in losses) / len(losses) if losses else 0
        avg_r = total_r / len(closed) if closed else 0

        # Best and worst trades
        best = max(closed, key=lambda t: t.pnl_dollar or 0) if closed else None
        worst = min(closed, key=lambda t: t.pnl_dollar or 0) if closed else None

        # R multiple distribution
        r_multiples = [t.r_multiple for t in closed if t.r_multiple is not None]
        r_1_plus = len([r for r in r_multiples if r >= 1.0])
        r_2_plus = len([r for r in r_multiples if r >= 2.0])
        r_3_plus = len([r for r in r_multiples if r >= 3.0])

        # MAE/MFE stats
        mae_values = [t.max_adverse_excursion for t in closed if t.max_adverse_excursion is not None]
        mfe_values = [t.max_favorable_excursion for t in closed if t.max_favorable_excursion is not None]
        avg_mae = sum(mae_values) / len(mae_values) if mae_values else 0
        avg_mfe = sum(mfe_values) / len(mfe_values) if mfe_values else 0

        # Profit factor
        gross_profit = sum(t.pnl_dollar for t in wins) if wins else 0
        gross_loss = abs(sum(t.pnl_dollar for t in losses)) if losses else 0
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')

        return {
            'total_trades': len(closed),
            'closed_trades': len(closed),
            'open_trades': len(open_trades),
            'win_rate_pct': round(win_rate, 2),
            'total_pnl_dollar': round(total_pnl, 2),
            'total_r_multiple': round(total_r, 2),
            'avg_r_per_trade': round(avg_r, 2),
            'avg_win_dollar': round(avg_win, 2),
            'avg_loss_dollar': round(avg_loss, 2),
            'profit_factor': round(profit_factor, 2),
            'gross_profit': round(gross_profit, 2),
            'gross_loss': round(gross_loss, 2),
            'best_trade': {
                'ticker': best.ticker,
                'pnl_dollar': best.pnl_dollar,
                'pnl_pct': best.pnl_pct,
                'r_multiple': best.r_multiple,
            } if best else None,
            'worst_trade': {
                'ticker': worst.ticker,
                'pnl_dollar': worst.pnl_dollar,
                'pnl_pct': worst.pnl_pct,
                'r_multiple': worst.r_multiple,
            } if worst else None,
            'r_1_plus_count': r_1_plus,
            'r_2_plus_count': r_2_plus,
            'r_3_plus_count': r_3_plus,
            'avg_mae_pct': round(avg_mae, 2),
            'avg_mfe_pct': round(avg_mfe, 2),
            'avg_hold_days': self._calc_avg_hold_days(closed),
        }

    def _calc_avg_hold_days(self, trades: List[PaperTrade]) -> float:
        """Calculate average holding period in days."""
        hold_days = []
        for t in trades:
            if t.entry_date and t.exit_date:
                try:
                    d1 = datetime.strptime(t.entry_date, '%Y-%m-%d')
                    d2 = datetime.strptime(t.exit_date, '%Y-%m-%d')
                    hold_days.append((d2 - d1).days)
                except Exception:
                    continue
        return round(sum(hold_days) / len(hold_days), 1) if hold_days else 0

    def print_report(self) -> None:
        """Print formatted performance report."""
        report = self.get_performance_report()
        if 'message' in report:
            print(report['message'])
            return

        print("\n" + "=" * 60)
        print("PAPER TRADING PERFORMANCE REPORT")
        print("=" * 60)
        print(f"Total Closed Trades: {report['total_trades']}")
        print(f"Open Trades: {report['open_trades']}")
        print(f"Win Rate: {report['win_rate_pct']:.1f}%")
        print(f"Total P&L: ${report['total_pnl_dollar']:,.2f}")
        print(f"Total R Multiple: {report['total_r_multiple']:.2f}R")
        print(f"Avg R per Trade: {report['avg_r_per_trade']:.2f}R")
        print(f"Avg Win: ${report['avg_win_dollar']:,.2f}")
        print(f"Avg Loss: ${report['avg_loss_dollar']:,.2f}")
        print(f"Profit Factor: {report['profit_factor']:.2f}")
        print(f"Gross Profit: ${report['gross_profit']:,.2f}")
        print(f"Gross Loss: ${report['gross_loss']:,.2f}")
        print(f"Best Trade: {report['best_trade']['ticker']} (+${report['best_trade']['pnl_dollar']:,.2f}, {report['best_trade']['r_multiple']}R)")
        print(f"Worst Trade: {report['worst_trade']['ticker']} (-${abs(report['worst_trade']['pnl_dollar']):,.2f}, {report['worst_trade']['r_multiple']}R)")
        print(f"Trades >= 1R: {report['r_1_plus_count']}")
        print(f"Trades >= 2R: {report['r_2_plus_count']}")
        print(f"Trades >= 3R: {report['r_3_plus_count']}")
        print(f"Avg MAE: {report['avg_mae_pct']:.2f}%")
        print(f"Avg MFE: {report['avg_mfe_pct']:.2f}%")
        print(f"Avg Hold Days: {report['avg_hold_days']}")
        print("=" * 60 + "\n")


# Global instance
paper_tracker = PaperTradingTracker()
