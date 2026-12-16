"""
Signal Tracker - Post-Trade Analysis & Feedback Loop

This module tracks the outcome of executed signals to:
1. Measure signal quality (win rate, avg R/R, MAE/MFE)
2. Identify false positives and missed opportunities
3. Feed results back to edge-signal-aggregator weights
4. Generate postmortem reports for continuous improvement
"""

import os
import sys
import json
import logging
import sqlite3
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path

import pandas as pd
import numpy as np

# Add src to path
sys.path.insert(0, str(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class TradeOutcome(Enum):
    WIN = "WIN"
    LOSS = "LOSS"
    BREAKEVEN = "BREAKEVEN"
    OPEN = "OPEN"


class ExitReason(Enum):
    STOP_LOSS = "STOP_LOSS"
    PARTIAL_PROFIT = "PARTIAL_PROFIT"
    TRAILING_STOP_10D = "TRAILING_STOP_10D"
    TRAILING_STOP_21D = "TRAILING_STOP_21D"
    CLIMAX_TOP = "CLIMAX_TOP"
    TIME_STOP = "TIME_STOP"
    MANUAL = "MANUAL"
    PORTFOLIO_HEAT = "PORTFOLIO_HEAT"


@dataclass
class TradeRecord:
    """Complete record of a closed trade."""
    id: int = 0
    ticker: str = ""
    entry_date: datetime = None
    exit_date: datetime = None
    entry_price: float = 0.0
    exit_price: float = 0.0
    shares: int = 0
    initial_stop: float = 0.0
    final_stop: float = 0.0
    highest_price: float = 0.0
    lowest_price: float = 0.0
    partial_sold: bool = False
    partial_exit_price: float = 0.0
    partial_shares: int = 0
    partial_exit_date: datetime = None

    # Risk metrics
    risk_per_share: float = 0.0
    max_risk_dollars: float = 0.0
    account_equity_at_entry: float = 0.0

    # Outcome
    outcome: TradeOutcome = TradeOutcome.OPEN
    exit_reason: ExitReason = None
    gross_pnl: float = 0.0
    gross_pnl_pct: float = 0.0
    net_pnl: float = 0.0  # After commissions
    r_multiple: float = 0.0  # P&L / initial risk
    max_favorable_excursion: float = 0.0  # MFE
    max_adverse_excursion: float = 0.0  # MAE
    max_favorable_excursion_pct: float = 0.0
    max_adverse_excursion_pct: float = 0.0
    days_held: int = 0

    # Signal quality at entry
    signal_score: float = 0.0
    signal_phase: int = 0
    pivot_price: float = 0.0
    vcp_quality: float = 0.0
    rs_slope: float = 0.0
    volume_pace_ratio: float = 0.0

    # Market context
    spy_phase_at_entry: int = 0
    market_breadth_at_entry: float = 0.0
    portfolio_heat_at_entry: float = 0.0


@dataclass
class SignalOutcome:
    """Outcome analysis for a specific signal setup."""
    setup_name: str = ""
    total_signals: int = 0
    trades_taken: int = 0
    win_rate: float = 0.0
    avg_r_multiple: float = 0.0
    avg_win_r: float = 0.0
    avg_loss_r: float = 0.0
    profit_factor: float = 0.0
    expectancy: float = 0.0
    avg_days_held: float = 0.0
    avg_mfe: float = 0.0
    avg_mae: float = 0.0
    mfe_mae_ratio: float = 0.0


class SignalTracker:
    """
    Tracks signal outcomes and provides feedback for edge improvement.
    """

    def __init__(self, db_path: str = "./data/signal_tracker.db"):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_database()

    def _init_database(self):
        """Initialize SQLite database for signal tracking."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker TEXT NOT NULL,
                    entry_date TEXT NOT NULL,
                    exit_date TEXT,
                    entry_price REAL NOT NULL,
                    exit_price REAL NOT NULL,
                    shares INTEGER NOT NULL,
                    initial_stop REAL NOT NULL,
                    final_stop REAL NOT NULL,
                    highest_price REAL NOT NULL,
                    lowest_price REAL NOT NULL,
                    partial_sold INTEGER DEFAULT 0,
                    partial_exit_price REAL,
                    partial_shares INTEGER,
                    partial_exit_date TEXT,
                    risk_per_share REAL NOT NULL,
                    max_risk_dollars REAL NOT NULL,
                    account_equity_at_entry REAL NOT NULL,
                    outcome TEXT,
                    exit_reason TEXT,
                    gross_pnl REAL NOT NULL,
                    gross_pnl_pct REAL NOT NULL,
                    net_pnl REAL NOT NULL,
                    r_multiple REAL NOT NULL,
                    max_favorable_excursion REAL NOT NULL,
                    max_adverse_excursion REAL NOT NULL,
                    max_favorable_excursion_pct REAL NOT NULL,
                    max_adverse_excursion_pct REAL NOT NULL,
                    days_held INTEGER NOT NULL,
                    signal_score REAL NOT NULL,
                    signal_phase INTEGER NOT NULL,
                    pivot_price REAL NOT NULL,
                    vcp_quality REAL NOT NULL,
                    rs_slope REAL NOT NULL,
                    volume_pace_ratio REAL NOT NULL,
                    spy_phase_at_entry INTEGER NOT NULL,
                    market_breadth_at_entry REAL NOT NULL,
                    portfolio_heat_at_entry REAL NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS signal_outcomes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    setup_name TEXT NOT NULL,
                    total_signals INTEGER NOT NULL,
                    trades_taken INTEGER NOT NULL,
                    win_rate REAL NOT NULL,
                    avg_r_multiple REAL NOT NULL,
                    avg_win_r REAL NOT NULL,
                    avg_loss_r REAL NOT NULL,
                    profit_factor REAL NOT NULL,
                    expectancy REAL NOT NULL,
                    avg_days_held REAL NOT NULL,
                    avg_mfe REAL NOT NULL,
                    avg_mae REAL NOT NULL,
                    mfe_mae_ratio REAL NOT NULL,
                    period_start TEXT NOT NULL,
                    period_end TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS false_positives (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker TEXT NOT NULL,
                    signal_date TEXT NOT NULL,
                    signal_score REAL NOT NULL,
                    signal_phase INTEGER NOT NULL,
                    reason TEXT NOT NULL,
                    max_drawdown_pct REAL,
                    days_to_drawdown INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS missed_opportunities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker TEXT NOT NULL,
                    signal_date TEXT NOT NULL,
                    signal_score REAL NOT NULL,
                    signal_phase INTEGER NOT NULL,
                    max_gain_pct REAL,
                    days_to_max_gain INTEGER,
                    reason_not_taken TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            conn.commit()

    def record_trade(self, trade: TradeRecord) -> int:
        """Record a completed trade."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("""
                INSERT INTO trades (
                    ticker, entry_date, exit_date, entry_price, exit_price,
                    shares, initial_stop, final_stop, highest_price, lowest_price,
                    partial_sold, partial_exit_price, partial_shares, partial_exit_date,
                    risk_per_share, max_risk_dollars, account_equity_at_entry,
                    outcome, exit_reason, gross_pnl, gross_pnl_pct, net_pnl, r_multiple,
                    max_favorable_excursion, max_adverse_excursion,
                    max_favorable_excursion_pct, max_adverse_excursion_pct,
                    days_held, signal_score, signal_phase, pivot_price,
                    vcp_quality, rs_slope, volume_pace_ratio,
                    spy_phase_at_entry, market_breadth_at_entry, portfolio_heat_at_entry
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                trade.ticker,
                trade.entry_date.isoformat() if trade.entry_date else None,
                trade.exit_date.isoformat() if trade.exit_date else None,
                trade.entry_price,
                trade.exit_price,
                trade.shares,
                trade.initial_stop,
                trade.final_stop,
                trade.highest_price,
                trade.lowest_price,
                int(trade.partial_sold),
                trade.partial_exit_price,
                trade.partial_shares,
                trade.partial_exit_date.isoformat() if trade.partial_exit_date else None,
                trade.risk_per_share,
                trade.max_risk_dollars,
                trade.account_equity_at_entry,
                trade.outcome.value if trade.outcome else None,
                trade.exit_reason.value if trade.exit_reason else None,
                trade.gross_pnl,
                trade.gross_pnl_pct,
                trade.net_pnl,
                trade.r_multiple,
                trade.max_favorable_excursion,
                trade.max_adverse_excursion,
                trade.max_favorable_excursion_pct,
                trade.max_adverse_excursion_pct,
                trade.days_held,
                trade.signal_score,
                trade.signal_phase,
                trade.pivot_price,
                trade.vcp_quality,
                trade.rs_slope,
                trade.volume_pace_ratio,
                trade.spy_phase_at_entry,
                trade.market_breadth_at_entry,
                trade.portfolio_heat_at_entry
            ))
            conn.commit()
            return cursor.lastrowid

    def record_false_positive(
        self,
        ticker: str,
        signal_date: datetime,
        signal_score: float,
        signal_phase: int,
        reason: str,
        max_drawdown_pct: float = None,
        days_to_drawdown: int = None
    ):
        """Record a signal that was generated but resulted in immediate loss."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO false_positives (ticker, signal_date, signal_score, signal_phase, reason, max_drawdown_pct, days_to_drawdown)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (ticker, signal_date.isoformat(), signal_score, signal_phase, reason, max_drawdown_pct, days_to_drawdown))
            conn.commit()

    def record_missed_opportunity(
        self,
        ticker: str,
        signal_date: datetime,
        signal_score: float,
        signal_phase: int,
        max_gain_pct: float = None,
        days_to_max_gain: int = None,
        reason_not_taken: str = ""
    ):
        """Record a high-quality signal that wasn't acted on."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO missed_opportunities (ticker, signal_date, signal_score, signal_phase, max_gain_pct, days_to_max_gain, reason_not_taken)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (ticker, signal_date.isoformat(), signal_score, signal_phase, max_gain_pct, days_to_max_gain, reason_not_taken))
            conn.commit()

    def get_trades(
        self,
        ticker: str = None,
        start_date: datetime = None,
        end_date: datetime = None,
        outcome: TradeOutcome = None,
        exit_reason: ExitReason = None
    ) -> List[TradeRecord]:
        """Query trades with filters."""
        query = "SELECT * FROM trades WHERE 1=1"
        params = []

        if ticker:
            query += " AND ticker = ?"
            params.append(ticker)
        if start_date:
            query += " AND entry_date >= ?"
            params.append(start_date.isoformat())
        if end_date:
            query += " AND entry_date <= ?"
            params.append(end_date.isoformat())
        if outcome:
            query += " AND outcome = ?"
            params.append(outcome.value)
        if exit_reason:
            query += " AND exit_reason = ?"
            params.append(exit_reason.value)

        query += " ORDER BY entry_date DESC"

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(query, params)
            trades = []

            for row in cursor:
                trade = TradeRecord(
                    id=row['id'],
                    ticker=row['ticker'],
                    entry_date=datetime.fromisoformat(row['entry_date']) if row['entry_date'] else None,
                    exit_date=datetime.fromisoformat(row['exit_date']) if row['exit_date'] else None,
                    entry_price=row['entry_price'],
                    exit_price=row['exit_price'],
                    shares=row['shares'],
                    initial_stop=row['initial_stop'],
                    final_stop=row['final_stop'],
                    highest_price=row['highest_price'],
                    lowest_price=row['lowest_price'],
                    partial_sold=bool(row['partial_sold']),
                    partial_exit_price=row['partial_exit_price'],
                    partial_shares=row['partial_shares'],
                    partial_exit_date=datetime.fromisoformat(row['partial_exit_date']) if row['partial_exit_date'] else None,
                    risk_per_share=row['risk_per_share'],
                    max_risk_dollars=row['max_risk_dollars'],
                    account_equity_at_entry=row['account_equity_at_entry'],
                    outcome=TradeOutcome(row['outcome']) if row['outcome'] else TradeOutcome.OPEN,
                    exit_reason=ExitReason(row['exit_reason']) if row['exit_reason'] else None,
                    gross_pnl=row['gross_pnl'],
                    gross_pnl_pct=row['gross_pnl_pct'],
                    net_pnl=row['net_pnl'],
                    r_multiple=row['r_multiple'],
                    max_favorable_excursion=row['max_favorable_excursion'],
                    max_adverse_excursion=row['max_adverse_excursion'],
                    max_favorable_excursion_pct=row['max_favorable_excursion_pct'],
                    max_adverse_excursion_pct=row['max_adverse_excursion_pct'],
                    days_held=row['days_held'],
                    signal_score=row['signal_score'],
                    signal_phase=row['signal_phase'],
                    pivot_price=row['pivot_price'],
                    vcp_quality=row['vcp_quality'],
                    rs_slope=row['rs_slope'],
                    volume_pace_ratio=row['volume_pace_ratio'],
                    spy_phase_at_entry=row['spy_phase_at_entry'],
                    market_breadth_at_entry=row['market_breadth_at_entry'],
                    portfolio_heat_at_entry=row['portfolio_heat_at_entry']
                )
                trades.append(trade)

            return trades

    def analyze_signal_quality(
        self,
        min_signal_score: float = 70,
        min_trades: int = 10,
        period_days: int = 90
    ) -> Dict[str, Any]:
        """
        Comprehensive analysis of signal quality across setups.

        Returns metrics for feedback to edge-signal-aggregator.
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(days=period_days)

        trades = self.get_trades(start_date=start_date, end_date=end_date)

        if len(trades) < min_trades:
            return {"error": f"Insufficient trades ({len(trades)} < {min_trades})"}

        # Filter by signal quality
        trades = [t for t in trades if t.signal_score >= min_signal_score]

        if len(trades) < min_trades:
            return {"error": f"Insufficient qualified trades ({len(trades)} < {min_trades})"}

        # Overall metrics
        wins = [t for t in trades if t.outcome == TradeOutcome.WIN]
        losses = [t for t in trades if t.outcome == TradeOutcome.LOSS]
        breakevens = [t for t in trades if t.outcome == TradeOutcome.BREAKEVEN]

        win_rate = len(wins) / len(trades) if trades else 0
        loss_rate = len(losses) / len(trades) if trades else 0

        avg_win_r = np.mean([t.r_multiple for t in wins]) if wins else 0
        avg_loss_r = np.mean([abs(t.r_multiple) for t in losses]) if losses else 0

        gross_profit = sum(t.gross_pnl for t in wins)
        gross_loss = sum(abs(t.gross_pnl) for t in losses)
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')

        expectancy = (win_rate * avg_win_r) - (loss_rate * avg_loss_r)

        avg_r_multiple = np.mean([t.r_multiple for t in trades])
        avg_days_held = np.mean([t.days_held for t in trades])
        avg_mfe = np.mean([t.max_favorable_excursion_pct for t in trades])
        avg_mae = np.mean([t.max_adverse_excursion_pct for t in trades])
        mfe_mae_ratio = avg_mfe / avg_mae if avg_mae > 0 else 0

        # By exit reason
        by_reason = {}
        for reason in ExitReason:
            reason_trades = [t for t in trades if t.exit_reason == reason]
            if reason_trades:
                by_reason[reason.value] = {
                    "count": len(reason_trades),
                    "win_rate": len([t for t in reason_trades if t.outcome == TradeOutcome.WIN]) / len(reason_trades),
                    "avg_r": np.mean([t.r_multiple for t in reason_trades]),
                    "avg_days": np.mean([t.days_held for t in reason_trades])
                }

        # By signal phase
        by_phase = {}
        for phase in [1, 2]:
            phase_trades = [t for t in trades if t.signal_phase == phase]
            if phase_trades:
                by_phase[f"Phase_{phase}"] = {
                    "count": len(phase_trades),
                    "win_rate": len([t for t in phase_trades if t.outcome == TradeOutcome.WIN]) / len(phase_trades),
                    "avg_r": np.mean([t.r_multiple for t in phase_trades]),
                    "avg_score": np.mean([t.signal_score for t in phase_trades])
                }

        # By VCP quality buckets
        by_vcp = {}
        for bucket in [(80, 100), (60, 80), (50, 60), (0, 50)]:
            bucket_trades = [t for t in trades if bucket[0] <= t.vcp_quality < bucket[1]]
            if bucket_trades:
                by_vcp[f"VCP_{bucket[0]}-{bucket[1]}"] = {
                    "count": len(bucket_trades),
                    "win_rate": len([t for t in bucket_trades if t.outcome == TradeOutcome.WIN]) / len(bucket_trades),
                    "avg_r": np.mean([t.r_multiple for t in bucket_trades])
                }

        # By market regime
        by_spy_phase = {}
        for phase in [1, 2, 3, 4]:
            phase_trades = [t for t in trades if t.spy_phase_at_entry == phase]
            if phase_trades:
                by_spy_phase[f"SPY_Phase_{phase}"] = {
                    "count": len(phase_trades),
                    "win_rate": len([t for t in phase_trades if t.outcome == TradeOutcome.WIN]) / len(phase_trades),
                    "avg_r": np.mean([t.r_multiple for t in phase_trades])
                }

        # By portfolio heat
        by_heat = {}
        for bucket in [(0, 2), (2, 4), (4, 6), (6, 100)]:
            bucket_trades = [t for t in trades if bucket[0] <= t.portfolio_heat_at_entry < bucket[1]]
            if bucket_trades:
                by_heat[f"Heat_{bucket[0]}-{bucket[1]}%"] = {
                    "count": len(bucket_trades),
                    "win_rate": len([t for t in bucket_trades if t.outcome == TradeOutcome.WIN]) / len(bucket_trades),
                    "avg_r": np.mean([t.r_multiple for t in bucket_trades])
                }

        return {
            "period": f"{start_date.date()} to {end_date.date()}",
            "total_trades": len(trades),
            "win_rate": round(win_rate, 4),
            "loss_rate": round(loss_rate, 4),
            "avg_r_multiple": round(avg_r_multiple, 2),
            "avg_win_r": round(avg_win_r, 2),
            "avg_loss_r": round(avg_loss_r, 2),
            "profit_factor": round(profit_factor, 2),
            "expectancy": round(expectancy, 4),
            "avg_days_held": round(avg_days_held, 1),
            "avg_mfe_pct": round(avg_mfe, 2),
            "avg_mae_pct": round(avg_mae, 2),
            "mfe_mae_ratio": round(mfe_mae_ratio, 2),
            "by_exit_reason": by_reason,
            "by_signal_phase": by_phase,
            "by_vcp_quality": by_vcp,
            "by_market_regime": by_spy_phase,
            "by_portfolio_heat": by_heat,
            "win_count": len(wins),
            "loss_count": len(losses),
            "breakeven_count": len(breakevens)
        }

    def generate_postmortem_report(self, period_days: int = 90) -> str:
        """Generate comprehensive postmortem report."""
        analysis = self.analyze_signal_quality(period_days=period_days)

        if "error" in analysis:
            return f"Postmortem Report\n{'='*60}\n{analysis['error']}"

        report = []
        report.append("="*70)
        report.append("SIGNAL POSTMORTEM REPORT")
        report.append(f"Period: {analysis['period']}")
        report.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append("="*70)
        report.append("")

        report.append("OVERALL PERFORMANCE")
        report.append("-"*70)
        report.append(f"Total Trades:     {analysis['total_trades']}")
        report.append(f"Win Rate:         {analysis['win_rate']*100:.1f}%")
        report.append(f"Loss Rate:        {analysis['loss_rate']*100:.1f}%")
        report.append(f"Avg R-Multiple:   {analysis['avg_r_multiple']:.2f}")
        report.append(f"Avg Win R:        {analysis['avg_win_r']:.2f}")
        report.append(f"Avg Loss R:       {analysis['avg_loss_r']:.2f}")
        report.append(f"Profit Factor:    {analysis['profit_factor']:.2f}")
        report.append(f"Expectancy:       {analysis['expectancy']:.4f} R")
        report.append(f"Avg Days Held:    {analysis['avg_days_held']:.1f}")
        report.append(f"Avg MFE:          {analysis['avg_mfe_pct']:.1f}%")
        report.append(f"Avg MAE:          {analysis['avg_mae_pct']:.1f}%")
        report.append(f"MFE/MAE Ratio:    {analysis['mfe_mae_ratio']:.2f}")
        report.append(f"Win/Loss/Break:   {analysis['win_count']}/{analysis['loss_count']}/{analysis['breakeven_count']}")
        report.append("")

        report.append("BY EXIT REASON")
        report.append("-"*70)
        for reason, data in analysis.get('by_exit_reason', {}).items():
            report.append(f"  {reason}: {data['count']} trades, WR={data['win_rate']*100:.1f}%, Avg R={data['avg_r']:.2f}, Avg Days={data['avg_days']:.1f}")
        report.append("")

        report.append("BY SIGNAL PHASE")
        report.append("-"*70)
        for phase, data in analysis.get('by_signal_phase', {}).items():
            report.append(f"  {phase}: {data['count']} trades, WR={data['win_rate']*100:.1f}%, Avg R={data['avg_r']:.2f}, Avg Score={data['avg_score']:.1f}")
        report.append("")

        report.append("BY VCP QUALITY")
        report.append("-"*70)
        for vcp, data in analysis.get('by_vcp_quality', {}).items():
            report.append(f"  {vcp}: {data['count']} trades, WR={data['win_rate']*100:.1f}%, Avg R={data['avg_r']:.2f}")
        report.append("")

        report.append("BY MARKET REGIME (SPY Phase)")
        report.append("-"*70)
        for regime, data in analysis.get('by_market_regime', {}).items():
            report.append(f"  {regime}: {data['count']} trades, WR={data['win_rate']*100:.1f}%, Avg R={data['avg_r']:.2f}")
        report.append("")

        report.append("BY PORTFOLIO HEAT AT ENTRY")
        report.append("-"*70)
        for heat, data in analysis.get('by_portfolio_heat', {}).items():
            report.append(f"  {heat}: {data['count']} trades, WR={data['win_rate']*100:.1f}%, Avg R={data['avg_r']:.2f}")
        report.append("")

        report.append("EDGE FEEDBACK RECOMMENDATIONS")
        report.append("-"*70)

        # Generate actionable recommendations
        recommendations = []

        if analysis['win_rate'] < 0.45:
            recommendations.append("⚠️ Win rate below 45% - consider tightening entry criteria or improving stop placement")

        if analysis['avg_r_multiple'] < 1.5:
            recommendations.append("⚠️ Avg R-multiple below 1.5 - exits may be too early or entries too late")

        if analysis['profit_factor'] < 1.5:
            recommendations.append("⚠️ Profit factor below 1.5 - risk management needs adjustment")

        if analysis['mfe_mae_ratio'] < 1.5:
            recommendations.append("⚠️ MFE/MAE ratio below 1.5 - trades not capturing enough upside relative to risk")

        # Exit reason analysis
        stop_loss_trades = analysis.get('by_exit_reason', {}).get('STOP_LOSS', {})
        if stop_loss_trades.get('count', 0) > 0 and stop_loss_trades.get('win_rate', 0) < 0.1:
            recommendations.append("💡 Stop losses rarely recover - consider wider initial stops or better entry timing")

        partial_profit = analysis.get('by_exit_reason', {}).get('PARTIAL_PROFIT', {})
        if partial_profit.get('count', 0) > 0:
            recommendations.append(f"✅ Partial profits working: {partial_profit['count']} trades, avg R={partial_profit['avg_r']:.2f}")

        trailing_10 = analysis.get('by_exit_reason', {}).get('TRAILING_STOP_10D', {})
        trailing_21 = analysis.get('by_exit_reason', {}).get('TRAILING_STOP_21D', {})
        if trailing_10.get('count', 0) + trailing_21.get('count', 0) > 0:
            recommendations.append("✅ Trailing stops capturing trends")

        time_stop = analysis.get('by_exit_reason', {}).get('TIME_STOP', {})
        if time_stop.get('count', 0) > len(trades) * 0.2:
            recommendations.append("⚠️ High time stop rate - consider longer hold periods or better position sizing")

        climax = analysis.get('by_exit_reason', {}).get('CLIMAX_TOP', {})
        if climax.get('count', 0) > 0:
            recommendations.append(f"✅ Climax top exits working: {climax['count']} trades")

        for rec in recommendations:
            report.append(f"  {rec}")

        if not recommendations:
            report.append("  ✅ No critical issues detected")

        report.append("")
        report.append("="*70)

        return "\n".join(report)

    def update_edge_weights(self) -> Dict[str, float]:
        """
        Calculate updated weights for edge-signal-aggregator based on outcomes.

        Returns dict of setup_name -> weight adjustment.
        """
        analysis = self.analyze_signal_quality(period_days=90)

        if "error" in analysis:
            return {}

        weights = {}

        # Exit reason weights (higher = more reliable)
        for reason, data in analysis.get('by_exit_reason', {}).items():
            if data['count'] >= 5:
                # Weight based on win rate and avg R
                weight = data['win_rate'] * (1 + max(0, data['avg_r']))
                weights[f"exit_{reason.lower()}"] = round(weight, 3)

        # Phase weights
        for phase, data in analysis.get('by_signal_phase', {}).items():
            if data['count'] >= 5:
                weight = data['win_rate'] * (1 + max(0, data['avg_r']))
                weights[f"phase_{phase.lower().replace(' ', '_')}"] = round(weight, 3)

        # VCP quality weights
        for vcp, data in analysis.get('by_vcp_quality', {}).items():
            if data['count'] >= 5:
                weight = data['win_rate'] * (1 + max(0, data['avg_r']))
                weights[f"vcp_{vcp.lower().replace(' ', '_').replace('-', '_')}"] = round(weight, 3)

        # Market regime weights
        for regime, data in analysis.get('by_market_regime', {}).items():
            if data['count'] >= 5:
                weight = data['win_rate'] * (1 + max(0, data['avg_r']))
                weights[f"regime_{regime.lower().replace(' ', '_')}"] = round(weight, 3)

        # Portfolio heat weights
        for heat, data in analysis.get('by_portfolio_heat', {}).items():
            if data['count'] >= 5:
                weight = data['win_rate'] * (1 + max(0, data['avg_r']))
                weights[f"heat_{heat.lower().replace(' ', '_').replace('%', 'pct')}"] = round(weight, 3)

        return weights


# ==============================================================================
# MAIN SERVICE
# ==============================================================================

class SignalTrackerService:
    """Background service that runs periodic signal outcome analysis."""

    def __init__(self, db_path: str = "./data/signal_tracker.db"):
        self.tracker = SignalTracker(db_path)
        self.running = False

    async def run_analysis_cycle(self):
        """Run one analysis cycle and publish results."""
        logger.info("Running signal outcome analysis...")

        # Generate postmortem
        report = self.tracker.generate_postmortem_report(period_days=90)
        logger.info("\n" + report)

        # Update edge weights
        weights = self.tracker.update_edge_weights()
        logger.info(f"Updated edge weights: {weights}")

        # Store weights for edge-signal-aggregator
        with sqlite3.connect(self.tracker.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS edge_weights (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    setup_name TEXT NOT NULL,
                    weight REAL NOT NULL,
                    period_start TEXT NOT NULL,
                    period_end TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            for setup, weight in weights.items():
                conn.execute("""
                    INSERT INTO edge_weights (setup_name, weight, period_start, period_end)
                    VALUES (?, ?, ?, ?)
                """, (setup, weight, (datetime.now() - timedelta(days=90)).isoformat(), datetime.now().isoformat()))
            conn.commit()

        return {
            "report": report,
            "weights": weights
        }

    async def run(self, interval_hours: int = 24):
        """Main service loop."""
        self.running = True
        logger.info(f"Signal Tracker Service started (interval: {interval_hours}h)")

        while self.running:
            try:
                await self.run_analysis_cycle()
                await asyncio.sleep(interval_hours * 3600)
            except Exception as e:
                logger.error(f"Signal tracker error: {e}", exc_info=True)
                await asyncio.sleep(3600)  # 1 hour on error

    def shutdown(self):
        self.running = False


async def main():
    """Main entry point for signal tracker service."""
    import asyncio
    import signal

    service = SignalTrackerService()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, lambda: asyncio.create_task(service.shutdown()))

    try:
        await service.run(interval_hours=24)
    except Exception as e:
        logger.error(f"Service error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())