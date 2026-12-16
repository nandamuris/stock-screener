"""
State-Machine Execution Engine for 100% Mechanical Trading.

This module transforms the stock screener from a "watchlist generator" into a complete
State-Machine Execution Engine that knows exact entry triggers, position sizes,
and sell triggers for fully automated, emotion-free execution.

Components:
1. Actionable Buy Triggers (Pivot Breakout + Volume Pace + Max Chase + Kill-Switches)
2. Dedicated Sell Engine (State-Tracked Exits with 5 automated rules)
3. Automated Position Sizing (Risk-based share calculation)
4. Portfolio Exposure Circuit Breakers (Max positions + Total heat cap)
"""

import logging
import sqlite3
import json
import math
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path

import numpy as np
import pandas as pd

from ..screening.signal_engine import (
    calculate_stop_loss,
    score_buy_signal,
    score_sell_signal,
)
from ..trading.paper_trading import PaperTradingTracker, PaperTrade
from .alpaca_broker import AlpacaBroker

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ==============================================================================
# ENUMS AND DATA CLASSES
# ==============================================================================

class OrderType(Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"
    STOP_LIMIT = "STOP_LIMIT"


class OrderSide(Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(Enum):
    PENDING = "PENDING"
    SUBMITTED = "SUBMITTED"
    PARTIAL = "PARTIAL"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


class TriggerType(Enum):
    """Types of automated triggers"""
    PIVOT_BREAKOUT = "PIVOT_BREAKOUT"
    VOLUME_PACE = "VOLUME_PACE"
    MAX_CHASE = "MAX_CHASE"
    MARKET_KILL_SWITCH = "MARKET_KILL_SWITCH"
    EARNINGS_KILL_SWITCH = "EARNINGS_KILL_SWITCH"
    STOP_LOSS = "STOP_LOSS"
    PARTIAL_PROFIT = "PARTIAL_PROFIT"
    TRAILING_STOP = "TRAILING_STOP"
    CLIMAX_TOP = "CLIMAX_TOP"
    TIME_STOP = "TIME_STOP"


class SellReason(Enum):
    """Categorized sell reasons for tracking"""
    STOP_LOSS = "STOP_LOSS"
    PARTIAL_PROFIT = "PARTIAL_PROFIT"
    TRAILING_STOP_10D = "TRAILING_STOP_10D"
    TRAILING_STOP_21D = "TRAILING_STOP_21D"
    CLIMAX_TOP = "CLIMAX_TOP"
    TIME_STOP = "TIME_STOP"
    MANUAL = "MANUAL"
    PORTFOLIO_HEAT = "PORTFOLIO_HEAT"


@dataclass
class Position:
    """Represents an open position in the portfolio"""
    ticker: str
    entry_price: float
    entry_date: datetime
    shares: int
    initial_stop: float
    current_stop: float
    highest_price_since_entry: float
    shares_remaining: int
    partial_sold: bool = False
    breakeven_stop_activated: bool = False
    highest_volume_day: Optional[float] = None
    risk_per_share: float = 0.0
    max_risk_dollars: float = 0.0
    account_equity_at_entry: float = 0.0
    current_price: float = 0.0
    unrealized_pnl: float = 0.0
    unrealized_pnl_pct: float = 0.0
    days_held: int = 0
    max_gain_pct: float = 0.0

    def update_current_price(self, price: float):
        """Update current price and derived metrics"""
        self.current_price = price
        self.unrealized_pnl = (price - self.entry_price) * self.shares_remaining
        self.unrealized_pnl_pct = ((price - self.entry_price) / self.entry_price) * 100
        if price > self.highest_price_since_entry:
            self.highest_price_since_entry = price
        self.max_gain_pct = ((self.highest_price_since_entry - self.entry_price) / self.entry_price) * 100
        self.days_held = (datetime.now() - self.entry_date).days


@dataclass
class BuyTrigger:
    """Actionable buy trigger with all execution parameters"""
    ticker: str
    pivot_price: float
    current_price: float
    volume_pace_50d_avg: float
    projected_volume_today: float
    volume_pace_ratio: float
    max_buy_price: float  # pivot * 1.03
    max_chase_pct: float = 3.0
    is_triggered: bool = False
    trigger_time: Optional[datetime] = None
    kill_switch_active: bool = False
    kill_switch_reason: str = ""

    # Position sizing
    stop_loss_price: float = 0.0
    risk_per_share: float = 0.0
    account_equity: float = 0.0
    max_risk_dollars: float = 0.0
    shares_to_buy: int = 0
    position_size_pct: float = 0.0

    # Metadata
    signal_score: float = 0.0
    signal_phase: int = 0
    vcp_quality: float = 0.0


@dataclass
class SellTrigger:
    """Actionable sell trigger for a specific position"""
    ticker: str
    trigger_type: TriggerType
    trigger_price: float
    shares_to_sell: int
    sell_reason: SellReason
    urgency: str  # IMMEDIATE, SAME_DAY, NEXT_OPEN
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExecutionSignal:
    """Complete execution signal combining all components"""
    ticker: str
    signal_type: str  # BUY_NOW, SELL_NOW, HOLD
    timestamp: datetime

    # Buy components
    buy_trigger: Optional[BuyTrigger] = None

    # Sell components
    sell_triggers: List[SellTrigger] = field(default_factory=list)

    # Portfolio context
    portfolio_heat_pct: float = 0.0
    open_positions_count: int = 0
    max_positions_allowed: int = 8

    # Kill switches
    market_kill_switch: bool = False
    earnings_kill_switch: bool = False

    # Formatted for ntfy/Alpaca
    formatted_alert: str = ""


# ==============================================================================
# EXECUTION ENGINE
# ==============================================================================

class ExecutionEngine:
    """
    Complete State-Machine Execution Engine.

    Transforms raw signals into actionable, mechanical execution instructions
    with zero discretion required at execution time.
    """

    def __init__(
        self,
        account_equity: float = 100000.0,
        max_positions: int = 8,
        max_portfolio_heat_pct: float = 4.5,
        risk_per_trade_pct: float = 0.75,
        max_position_size_pct: float = 25.0,
        max_chase_pct: float = 3.0,
        volume_pace_threshold: float = 1.4,
        db_path: str = "./data/execution_engine.db",
        # Quick wins - risk management
        max_daily_loss_pct: float = 2.0,  # Max daily loss as % of equity
        max_correlation: float = 0.7,  # Max correlation with existing positions
        enable_tca: bool = True,  # Enable Transaction Cost Analysis
    ):
        """
        Initialize the Execution Engine.

        Args:
            account_equity: Total account equity for position sizing
            max_positions: Maximum concurrent open positions
            max_portfolio_heat_pct: Max total open risk as % of equity
            risk_per_trade_pct: Risk per trade as % of equity (0.75% default)
            max_position_size_pct: Maximum single position as % of equity
            max_chase_pct: Max % above pivot to enter (3% default)
            volume_pace_threshold: Min projected volume ratio (1.4x default)
            db_path: Path to SQLite database for position tracking
        """
        self.account_equity = account_equity
        self.max_positions = max_positions
        self.max_portfolio_heat_pct = max_portfolio_heat_pct
        self.risk_per_trade_pct = risk_per_trade_pct
        self.max_position_size_pct = max_position_size_pct
        self.max_chase_pct = max_chase_pct
        self.volume_pace_threshold = volume_pace_threshold
        self.db_path = db_path

        # Quick wins - risk management
        self.max_daily_loss_pct = max_daily_loss_pct
        self.max_correlation = max_correlation
        self.enable_tca = enable_tca

        # TCA logging
        self.tca_log = []  # List of dicts with slippage data

        # Daily loss tracking
        self.daily_pnl = 0.0
        self.daily_trades = 0

        # Correlation tracking
        self.position_correlations = {}  # ticker -> correlation matrix

        # Initialize database
        self._init_database()

        # Load open positions from DB
        self.open_positions: Dict[str, Position] = self._load_open_positions()

        # Initialize Paper Trading Tracker
        paper_trading_path = Path(self.db_path).parent / "paper_trading"
        self.paper_tracker = PaperTradingTracker(str(paper_trading_path))

        logger.info(f"ExecutionEngine initialized:")
        logger.info(f"  Account Equity: ${account_equity:,.2f}")
        logger.info(f"  Max Positions: {max_positions}")
        logger.info(f"  Max Portfolio Heat: {max_portfolio_heat_pct}%")
        logger.info(f"  Risk per Trade: {risk_per_trade_pct}%")
        logger.info(f"  Max Position Size: {max_position_size_pct}%")
        logger.info(f"  Open Positions: {len(self.open_positions)}")

    def _init_database(self):
        """Initialize SQLite database for position tracking"""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker TEXT UNIQUE NOT NULL,
                    entry_price REAL NOT NULL,
                    entry_date TEXT NOT NULL,
                    shares INTEGER NOT NULL,
                    initial_stop REAL NOT NULL,
                    current_stop REAL NOT NULL,
                    highest_price_since_entry REAL NOT NULL,
                    shares_remaining INTEGER NOT NULL,
                    partial_sold INTEGER DEFAULT 0,
                    breakeven_stop_activated INTEGER DEFAULT 0,
                    highest_volume_day REAL,
                    risk_per_share REAL NOT NULL,
                    max_risk_dollars REAL NOT NULL,
                    account_equity_at_entry REAL NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS execution_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker TEXT NOT NULL,
                    action TEXT NOT NULL,  -- BUY, SELL, STOP_UPDATE, etc.
                    trigger_type TEXT NOT NULL,
                    price REAL NOT NULL,
                    shares INTEGER NOT NULL,
                    stop_price REAL,
                    reason TEXT,
                    details TEXT,
                    timestamp TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS portfolio_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    total_equity REAL NOT NULL,
                    open_positions INTEGER NOT NULL,
                    portfolio_heat_pct REAL NOT NULL,
                    total_unrealized_pnl REAL NOT NULL,
                    timestamp TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            conn.commit()

    def _load_open_positions(self) -> Dict[str, Position]:
        """Load open positions from database"""
        positions = {}

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM positions")

            for row in cursor:
                pos = Position(
                    ticker=row['ticker'],
                    entry_price=row['entry_price'],
                    entry_date=datetime.fromisoformat(row['entry_date']),
                    shares=row['shares'],
                    initial_stop=row['initial_stop'],
                    current_stop=row['current_stop'],
                    highest_price_since_entry=row['highest_price_since_entry'],
                    shares_remaining=row['shares_remaining'],
                    partial_sold=bool(row['partial_sold']),
                    breakeven_stop_activated=bool(row['breakeven_stop_activated']),
                    highest_volume_day=row['highest_volume_day'],
                    risk_per_share=row['risk_per_share'],
                    max_risk_dollars=row['max_risk_dollars'],
                    account_equity_at_entry=row['account_equity_at_entry']
                )
                positions[pos.ticker] = pos

        return positions

    def _save_position(self, position: Position):
        """Save or update position in database"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO positions (
                    ticker, entry_price, entry_date, shares,
                    initial_stop, current_stop, highest_price_since_entry,
                    shares_remaining, partial_sold, breakeven_stop_activated,
                    highest_volume_day, risk_per_share, max_risk_dollars,
                    account_equity_at_entry, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                position.ticker,
                position.entry_price,
                position.entry_date.isoformat(),
                position.shares,
                position.initial_stop,
                position.current_stop,
                position.highest_price_since_entry,
                position.shares_remaining,
                int(position.partial_sold),
                int(position.breakeven_stop_activated),
                position.highest_volume_day,
                position.risk_per_share,
                position.max_risk_dollars,
                position.account_equity_at_entry,
                datetime.now().isoformat()
            ))
            conn.commit()

    def _delete_position(self, ticker: str):
        """Remove closed position from database"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM positions WHERE ticker = ?", (ticker,))
            conn.commit()

    def _log_execution(
        self,
        ticker: str,
        action: str,
        trigger_type: str,
        price: float,
        shares: int,
        stop_price: Optional[float] = None,
        reason: str = "",
        details: Dict = None
    ):
        """Log execution action to database"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO execution_log (
                    ticker, action, trigger_type, price, shares,
                    stop_price, reason, details
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                ticker, action, trigger_type, price, shares,
                stop_price, reason, json.dumps(details) if details else None
            ))
            conn.commit()

    # ==========================================================================
    # KILL SWITCHES
    # ==========================================================================

    def check_market_kill_switch(self, spy_data: pd.DataFrame, qqq_data: pd.DataFrame = None) -> Tuple[bool, str]:
        """
        Check if market conditions block new buys.

        Args:
            spy_data: SPY price data with SMAs
            qqq_data: QQQ price data with SMAs (optional)

        Returns:
            (kill_switch_active, reason)
        """
        if len(spy_data) < 50:
            return False, ""

        spy_close = spy_data['Close'].iloc[-1]
        spy_sma_50 = spy_data['Close'].rolling(50).mean().iloc[-1]

        if spy_close < spy_sma_50:
            return True, f"SPY (${spy_close:.2f}) below 50 SMA (${spy_sma_50:.2f})"

        if qqq_data is not None and len(qqq_data) >= 50:
            qqq_close = qqq_data['Close'].iloc[-1]
            qqq_sma_50 = qqq_data['Close'].rolling(50).mean().iloc[-1]

            if qqq_close < qqq_sma_50:
                return True, f"QQQ (${qqq_close:.2f}) below 50 SMA (${qqq_sma_50:.2f})"

        return False, ""

    def check_earnings_kill_switch(self, ticker: str, earnings_calendar: Dict[str, datetime]) -> Tuple[bool, str]:
        """
        Check if stock has earnings within 7 trading days.

        Args:
            ticker: Stock ticker
            earnings_calendar: Dict of ticker -> earnings date

        Returns:
            (kill_switch_active, reason)
        """
        if ticker not in earnings_calendar:
            return False, ""

        earnings_date = earnings_calendar[ticker]
        days_until = (earnings_date - datetime.now()).days

        if 0 <= days_until <= 7:
            return True, f"Earnings in {days_until} days ({earnings_date.strftime('%Y-%m-%d')})"

        return False, ""

    # ==========================================================================
    # QUICK WINS - RISK MANAGEMENT
    # ==========================================================================

    def check_daily_loss_limit(self) -> Tuple[bool, str]:
        """
        Check if daily loss limit has been exceeded.

        Returns:
            (limit_exceeded, reason)
        """
        max_daily_loss = self.account_equity * (self.max_daily_loss_pct / 100)
        if self.daily_pnl <= -max_daily_loss:
            return True, f"Daily loss limit hit: ${self.daily_pnl:,.2f} exceeds limit ${self.account_equity * (self.max_daily_loss_pct / 100):,.2f} ({self.max_daily_loss_pct}% of equity)"
        return False, ""

    def check_correlation_limit(self, ticker: str, price_data: pd.DataFrame, existing_positions: Dict[str, Position], price_data_dict: Dict[str, pd.DataFrame]) -> Tuple[bool, str]:
        """
        Check if new position would exceed correlation limits with existing positions.

        Returns:
            (allowed, reason_if_blocked)
        """
        if ticker in existing_positions:
            return False, f"Already have position in {ticker}"

        if len(existing_positions) == 0:
            return True, ""

        # Calculate correlation with existing positions
        new_ticker_data = price_data['Close'].pct_change().dropna()

        max_corr = 0.0
        max_corr_ticker = ""

        for pos_ticker, position in existing_positions.items():
            if pos_ticker in self.position_correlations:
                corr = self.position_correlations[pos_ticker]
            elif pos_ticker in price_data_dict:
                existing_data = price_data_dict[pos_ticker]['Close'].pct_change().dropna()
                # Align dates
                common_dates = new_ticker_data.index.intersection(existing_data.index)
                if len(common_dates) >= 30:
                    corr = new_ticker_data.loc[common_dates].corr(existing_data.loc[common_dates])
                    self.position_correlations[pos_ticker] = corr
                else:
                    continue
            else:
                continue

            if corr > max_corr:
                max_corr = corr
                max_corr_ticker = pos_ticker

        if max_corr > self.max_correlation:
            return False, f"Correlation with {max_corr_ticker} ({max_corr:.2f}) exceeds limit ({self.max_correlation})"

        return True, ""

    def record_tca(self, ticker: str, expected_price: float, filled_price: float, shares: int, side: str):
        """
        Record Transaction Cost Analysis data for a fill.

        Args:
            ticker: Stock ticker
            expected_price: Expected fill price (signal price)
            filled_price: Actual fill price
            shares: Number of shares
            side: 'BUY' or 'SELL'
        """
        if not self.enable_tca:
            return

        slippage = (filled_price - expected_price) / expected_price
        if side == 'SELL':
            slippage = -slippage  # For sells, negative slippage is good

        slippage_bps = slippage * 10000  # basis points
        notional = filled_price * abs(shares)

        tca_entry = {
            'timestamp': datetime.now().isoformat(),
            'ticker': ticker,
            'side': side,
            'expected_price': expected_price,
            'filled_price': filled_price,
            'shares': shares,
            'notional': notional,
            'slippage_bps': round(slippage_bps, 1),
            'slippage_pct': round(slippage * 100, 4),
        }

        self.tca_log.append(tca_entry)

        # Log to database
        self._log_execution(
            ticker=ticker,
            action='TCA',
            trigger_type='TCA',
            price=filled_price,
            shares=shares,
            reason=f"Slippage: {slippage_bps:.1f} bps",
            details={'expected_price': expected_price, 'slippage_bps': slippage_bps}
        )

        logger.info(f"TCA: {ticker} {side} {shares} shares @ ${filled_price:.2f} (expected ${expected_price:.2f}) - Slippage: {slippage_bps:.1f} bps")

    def get_tca_summary(self) -> Dict:
        """Get TCA summary statistics."""
        if not self.tca_log:
            return {'total_trades': 0, 'avg_slippage_bps': 0, 'total_slippage_cost': 0}

        df = pd.DataFrame(self.tca_log)
        return {
            'total_trades': len(df),
            'avg_slippage_bps': round(df['slippage_bps'].mean(), 1),
            'median_slippage_bps': round(df['slippage_bps'].median(), 1),
            'max_slippage_bps': round(df['slippage_bps'].max(), 1),
            'total_slippage_cost': round((df['slippage_bps'] * df['notional'] / 10000).sum(), 2),
            'by_side': df.groupby('side')['slippage_bps'].mean().round(1).to_dict(),
        }

    def reset_daily_counters(self):
        """Reset daily P&L and trade counters (call at market open)."""
        self.daily_pnl = 0.0
        self.daily_trades = 0
        logger.info("Daily P&L and trade counters reset")

    def update_daily_pnl(self, pnl: float):
        """Update daily P&L tracker."""
        self.daily_pnl += pnl
        self.daily_trades += 1

    # ==========================================================================
    # BUY TRIGGER ENGINE
    # ==========================================================================

    def build_buy_trigger(
        self,
        ticker: str,
        price_data: pd.DataFrame,
        current_price: float,
        signal: Dict,
        spy_data: pd.DataFrame = None,
        qqq_data: pd.DataFrame = None,
        earnings_calendar: Dict = None,
        volume_50d_avg: float = None
    ) -> BuyTrigger:
        """
        Build a complete actionable Buy Trigger from a raw signal.

        This implements:
        1. Pivot Breakout Trigger (exact resistance level)
        2. Intraday Volume Pace Filter (1.4x projected volume)
        3. Max Chase Limit (3% above pivot)
        4. Market & Earnings Kill-Switches
        5. Automated Position Sizing
        """
        # Get pivot price from VCP data or calculate from recent high
        pivot_price = signal.get('breakout_price', 0)
        if pivot_price == 0 and 'vcp_data' in signal.get('details', {}):
            vcp = signal['details']['vcp_data']
            pivot_price = vcp.get('pivot_price', signal.get('current_price', current_price) * 1.02)

        # If no explicit pivot, use recent 20-day high as proxy
        if pivot_price == 0 and len(price_data) >= 20:
            pivot_price = price_data['High'].iloc[-20:].max()

        # Calculate volume metrics
        if volume_50d_avg is None and 'Volume' in price_data.columns:
            volume_50d_avg = price_data['Volume'].iloc[-50:].mean()

        # Calculate max buy price (3% above pivot)
        max_buy_price = pivot_price * (1 + self.max_chase_pct / 100)

        # Check kill switches
        market_kill, market_reason = self.check_market_kill_switch(spy_data, qqq_data) if spy_data is not None else (False, "")
        earnings_kill, earnings_reason = self.check_earnings_kill_switch(ticker, earnings_calendar or {})

        kill_switch_active = market_kill or earnings_kill
        kill_switch_reason = market_reason or earnings_reason

        # Quick wins: Check daily loss limit
        daily_loss_exceeded, daily_loss_reason = self.check_daily_loss_limit()
        if daily_loss_exceeded:
            kill_switch_active = True
            kill_switch_reason = f"Daily loss limit: {daily_loss_reason}"

        # Check correlation limit
        if price_data_dict is not None:
            corr_allowed, corr_reason = self.check_correlation_limit(ticker, price_data, self.open_positions, price_data_dict)
            if not corr_allowed:
                kill_switch_active = True
                kill_switch_reason = f"Correlation limit: {corr_reason}"

        # Calculate stop loss
        stop_loss_price = signal.get('stop_loss')
        if not stop_loss_price:
            stop_loss_price = calculate_stop_loss(price_data, current_price, signal.get('phase_info', {}), signal.get('phase', 2))

        # Safety: ensure stop_loss_price is a valid number
        if stop_loss_price is None or stop_loss_price <= 0:
            stop_loss_price = current_price * 0.90  # 10% default stop

        # Position sizing
        risk_per_share = current_price - stop_loss_price
        max_risk_dollars = self.account_equity * (self.risk_per_trade_pct / 100)
        shares_to_buy = int(math.floor(max_risk_dollars / risk_per_share)) if risk_per_share > 0 else 0

        # Cap at max position size
        max_position_dollars = self.account_equity * (self.max_position_size_pct / 100)
        max_shares_by_size = int(math.floor(max_position_dollars / current_price)) if current_price > 0 else 0
        shares_to_buy = min(shares_to_buy, max_shares_by_size)

        # Calculate position size % of equity
        position_size_pct = (shares_to_buy * current_price) / self.account_equity * 100 if self.account_equity > 0 else 0

        # Build trigger
        trigger = BuyTrigger(
            ticker=ticker,
            pivot_price=round(pivot_price, 2),
            current_price=round(current_price, 2),
            volume_pace_50d_avg=round(volume_50d_avg, 0) if volume_50d_avg else 0,
            projected_volume_today=0,  # Will be updated intraday
            volume_pace_ratio=0,  # Will be updated intraday
            max_buy_price=round(max_buy_price, 2),
            max_chase_pct=self.max_chase_pct,
            kill_switch_active=kill_switch_active,
            kill_switch_reason=kill_switch_reason,
            stop_loss_price=round(stop_loss_price, 2),
            risk_per_share=round(risk_per_share, 2),
            account_equity=self.account_equity,
            max_risk_dollars=round(max_risk_dollars, 2),
            shares_to_buy=shares_to_buy,
            position_size_pct=round(position_size_pct, 2),
            signal_score=signal.get('score', 0),
            signal_phase=signal.get('phase', 0),
            vcp_quality=signal.get('details', {}).get('vcp_data', {}).get('quality', 0)
        )

        return trigger

    def check_buy_trigger_intraday(
        self,
        trigger: BuyTrigger,
        current_price: float,
        current_volume_today: float,
        time_of_day: str = None  # "09:30", "10:00", etc.
    ) -> Tuple[bool, str]:
        """
        Check if buy trigger conditions are met intraday.

        Returns:
            (should_execute, reason)
        """
        # 1. Kill switch check
        if trigger.kill_switch_active:
            return False, f"Kill switch active: {trigger.kill_switch_reason}"

        # 2. Max chase check
        if current_price > trigger.max_buy_price:
            return False, f"Price ${current_price:.2f} exceeds max chase ${trigger.max_buy_price:.2f} ({trigger.max_chase_pct}% above pivot)"

        # 3. Pivot breakout check (with $0.05 buffer)
        if current_price < trigger.pivot_price + 0.05:
            return False, f"Price ${current_price:.2f} below pivot ${trigger.pivot_price:.2f} + $0.05"

        # 4. Volume pace check (if intraday volume available)
        if trigger.volume_pace_50d_avg > 0 and current_volume_today > 0:
            # Project full day volume based on current pace
            # Assume 6.5 hour trading day, scale based on time elapsed
            if time_of_day:
                try:
                    h, m = map(int, time_of_day.split(':'))
                    minutes_elapsed = (h - 9) * 60 + m - 30  # Market opens 9:30
                    if minutes_elapsed > 0:
                        projected_volume = current_volume_today * (390 / minutes_elapsed)  # 390 min = 6.5 hours
                        volume_pace_ratio = projected_volume / trigger.volume_pace_50d_avg
                        trigger.projected_volume_today = round(projected_volume, 0)
                        trigger.volume_pace_ratio = round(volume_pace_ratio, 2)

                        if volume_pace_ratio < self.volume_pace_threshold:
                            return False, f"Volume pace {volume_pace_ratio:.2f}x below threshold {self.volume_pace_threshold}x (projected: {projected_volume:,.0f})"
                except:
                    pass  # Skip volume check if time parsing fails

        # All checks passed
        trigger.is_triggered = True
        trigger.trigger_time = datetime.now()
        return True, f"BUY TRIGGERED: {trigger.ticker} @ ${current_price:.2f} (pivot: ${trigger.pivot_price:.2f}, volume pace: {trigger.volume_pace_ratio:.2f}x)"

    # ==========================================================================
    # SELL ENGINE
    # ==========================================================================

    def check_sell_triggers(self, position: Position, price_data: pd.DataFrame) -> List[SellTrigger]:
        """
        Check all 5 automated sell rules for a position.

        Returns list of triggered sell actions.
        """
        triggers = []
        current_price = position.current_price

        if len(price_data) < 2:
            return triggers

        # Update position with current data
        position.update_current_price(current_price)

        # 1. SELL_STOP_LOSS: current_price <= stop_loss_price
        if current_price <= position.current_stop:
            triggers.append(SellTrigger(
                ticker=position.ticker,
                trigger_type=TriggerType.STOP_LOSS,
                trigger_price=round(current_price, 2),
                shares_to_sell=position.shares_remaining,
                sell_reason=SellReason.STOP_LOSS,
                urgency="IMMEDIATE",
                details={
                    "stop_price": position.current_stop,
                    "entry_price": position.entry_price,
                    "risk_per_share": position.risk_per_share,
                    "reason": f"Hard stop loss hit at ${position.current_stop:.2f}"
                }
            ))

        # 2. SELL_PARTIAL_PROFIT: price >= entry + 2.5R (or +20% gain)
        initial_risk = position.entry_price - position.initial_stop
        profit_target_2_5r = position.entry_price + (2.5 * initial_risk)
        profit_target_20pct = position.entry_price * 1.20

        if not position.partial_sold and current_price >= max(profit_target_2_5r, profit_target_20pct):
            shares_to_sell = position.shares_remaining // 2  # Sell 50%
            new_stop = position.entry_price  # Move to breakeven

            triggers.append(SellTrigger(
                ticker=position.ticker,
                trigger_type=TriggerType.PARTIAL_PROFIT,
                trigger_price=round(current_price, 2),
                shares_to_sell=shares_to_sell,
                sell_reason=SellReason.PARTIAL_PROFIT,
                urgency="SAME_DAY",
                details={
                    "target_2_5r": round(profit_target_2_5r, 2),
                    "target_20pct": round(profit_target_20pct, 2),
                    "new_stop_loss": new_stop,
                    "shares_remaining_after": position.shares_remaining - shares_to_sell,
                    "reason": f"Partial profit target hit (2.5R or 20%)"
                }
            ))

        # 3. SELL_TRAILING_STOP: Close below 10-day EMA (fast) or 21-day EMA (standard)
        if position.max_gain_pct >= 10 and len(price_data) >= 21:
            ema_10 = price_data['Close'].ewm(span=10, adjust=False).mean().iloc[-1]
            ema_21 = price_data['Close'].ewm(span=21, adjust=False).mean().iloc[-1]

            # Use 10-day for fast movers (>25% gain), 21-day for standard
            trailing_ema = ema_10 if position.max_gain_pct >= 25 else ema_21
            ema_name = "10-day EMA" if position.max_gain_pct >= 25 else "21-day EMA"

            if current_price < trailing_ema:
                triggers.append(SellTrigger(
                    ticker=position.ticker,
                    trigger_type=TriggerType.TRAILING_STOP,
                    trigger_price=round(current_price, 2),
                    shares_to_sell=position.shares_remaining,
                    sell_reason=SellReason.TRAILING_STOP_10D if position.max_gain_pct >= 25 else SellReason.TRAILING_STOP_21D,
                    urgency="NEXT_OPEN",
                    details={
                        "trailing_ema": round(trailing_ema, 2),
                        "ema_type": ema_name,
                        "max_gain_pct": round(position.max_gain_pct, 1),
                        "reason": f"Close below {ema_name} (${trailing_ema:.2f}) after +{position.max_gain_pct:.1f}% gain"
                    }
                ))

        # 4. SELL_CLIMAX_TOP: +25% in 1-2 weeks on huge volume, or wide-range down day on heavy volume
        if position.max_gain_pct >= 25:
            # Check if surge happened in 5-10 trading days
            days_for_surge = min(10, len(price_data))
            price_days_ago = price_data['Close'].iloc[-days_for_surge]
            surge_pct = ((current_price - price_days_ago) / price_days_ago) * 100

            if surge_pct >= 25 and 'Volume' in price_data.columns:
                # Check volume
                recent_volume = price_data['Volume'].iloc[-5:].mean()
                avg_volume = price_data['Volume'].iloc[-50:-5].mean() if len(price_data) >= 55 else price_data['Volume'].iloc[:-5].mean()
                volume_ratio = recent_volume / avg_volume if avg_volume > 0 else 1

                if volume_ratio >= 3.0:  # Highest volume in months
                    triggers.append(SellTrigger(
                        ticker=position.ticker,
                        trigger_type=TriggerType.CLIMAX_TOP,
                        trigger_price=round(current_price, 2),
                        shares_to_sell=position.shares_remaining,
                        sell_reason=SellReason.CLIMAX_TOP,
                        urgency="SAME_DAY",
                        details={
                            "surge_pct": round(surge_pct, 1),
                            "days_for_surge": days_for_surge,
                            "volume_ratio": round(volume_ratio, 1),
                            "reason": f"Climax top: +{surge_pct:.1f}% in {days_for_surge} days on {volume_ratio:.1f}x volume"
                        }
                    ))

        # Also check for wide-range down day on heavy volume (distribution day)
        if len(price_data) >= 2:
            today_close = price_data['Close'].iloc[-1]
            today_open = price_data['Open'].iloc[-1]
            today_high = price_data['High'].iloc[-1]
            today_low = price_data['Low'].iloc[-1]

            if 'Volume' in price_data.columns:
                today_volume = price_data['Volume'].iloc[-1]
                avg_volume = price_data['Volume'].iloc[-20:].mean()
                volume_ratio = today_volume / avg_volume if avg_volume > 0 else 1

                # Wide-range down day: close near low, wide range, heavy volume
                range_pct = ((today_high - today_low) / today_open) * 100
                close_position = (today_close - today_low) / (today_high - today_low) if today_high != today_low else 0.5

                if range_pct >= 3 and close_position <= 0.2 and volume_ratio >= 1.5:
                    triggers.append(SellTrigger(
                        ticker=position.ticker,
                        trigger_type=TriggerType.CLIMAX_TOP,
                        trigger_price=round(current_price, 2),
                        shares_to_sell=position.shares_remaining,
                        sell_reason=SellReason.CLIMAX_TOP,
                        urgency="SAME_DAY",
                        details={
                            "range_pct": round(range_pct, 1),
                            "close_position": round(close_position, 2),
                            "volume_ratio": round(volume_ratio, 1),
                            "reason": f"Wide-range down day on {volume_ratio:.1f}x volume (distribution)"
                        }
                    ))

        # 5. SELL_TIME_STOP: 15-20 trading days with < +5% gain
        if position.days_held >= 15 and position.unrealized_pnl_pct < 5:
            triggers.append(SellTrigger(
                ticker=position.ticker,
                trigger_type=TriggerType.TIME_STOP,
                trigger_price=round(current_price, 2),
                shares_to_sell=position.shares_remaining,
                sell_reason=SellReason.TIME_STOP,
                urgency="NEXT_OPEN",
                details={
                    "days_held": position.days_held,
                    "gain_pct": round(position.unrealized_pnl_pct, 1),
                    "reason": f"Dead money: {position.days_held} days held, only +{position.unrealized_pnl_pct:.1f}%"
                }
            ))

        return triggers

    def apply_sell_trigger(self, position: Position, trigger: SellTrigger):
        """Apply a sell trigger to update position state"""
        if trigger.sell_reason == SellReason.STOP_LOSS:
            # Full exit
            position.shares_remaining = 0
            self._log_execution(
                position.ticker, "SELL", trigger.trigger_type.value,
                trigger.trigger_price, position.shares,
                stop_price=position.current_stop,
                reason=trigger.details.get('reason', ''),
                details=trigger.details
            )

        elif trigger.sell_reason == SellReason.PARTIAL_PROFIT:
            # Sell 50%, move stop to breakeven
            position.shares_remaining -= trigger.shares_to_sell
            position.current_stop = trigger.details.get('new_stop_loss', position.entry_price)
            position.partial_sold = True
            position.breakeven_stop_activated = True
            self._log_execution(
                position.ticker, "SELL_PARTIAL", trigger.trigger_type.value,
                trigger.trigger_price, trigger.shares_to_sell,
                stop_price=position.current_stop,
                reason=trigger.details.get('reason', ''),
                details=trigger.details
            )

        elif trigger.sell_reason in [SellReason.TRAILING_STOP_10D, SellReason.TRAILING_STOP_21D,
                                      SellReason.CLIMAX_TOP, SellReason.TIME_STOP]:
            # Full exit
            position.shares_remaining = 0
            self._log_execution(
                position.ticker, "SELL", trigger.trigger_type.value,
                trigger.trigger_price, position.shares,
                stop_price=None,
                reason=trigger.details.get('reason', ''),
                details=trigger.details
            )

    # ==========================================================================
    # PORTFOLIO EXPOSURE MANAGEMENT
    # ==========================================================================

    def calculate_portfolio_heat(self) -> float:
        """
        Calculate total portfolio heat (total open risk as % of equity).

        Heat = Sum((current_price - current_stop) * shares) / account_equity * 100
        """
        total_risk = 0.0

        for pos in self.open_positions.values():
            if pos.shares_remaining > 0 and pos.current_stop > 0:
                risk_per_share = pos.current_price - pos.current_stop
                if risk_per_share > 0:
                    total_risk += risk_per_share * pos.shares_remaining

        heat_pct = (total_risk / self.account_equity) * 100 if self.account_equity > 0 else 0
        return round(heat_pct, 2)

    def check_portfolio_exposure(self, new_trigger: BuyTrigger) -> Tuple[bool, str]:
        """
        Check if new position would exceed portfolio limits.

        Returns:
            (allowed, reason_if_blocked)
        """
        # 1. Max positions check
        if len(self.open_positions) >= self.max_positions:
            return False, f"Max positions ({self.max_positions}) reached"

        # 2. Portfolio heat check
        current_heat = self.calculate_portfolio_heat()
        new_position_risk = new_trigger.risk_per_share * new_trigger.shares_to_buy
        projected_heat = current_heat + (new_position_risk / self.account_equity) * 100

        if projected_heat > self.max_portfolio_heat_pct:
            return False, f"Portfolio heat would exceed {self.max_portfolio_heat_pct}% (current: {current_heat}%, projected: {projected_heat:.2f}%)"

        return True, ""

    def should_raise_stops_to_breakeven(self) -> bool:
        """Check if portfolio heat requires raising stops to breakeven"""
        heat = self.calculate_portfolio_heat()
        return heat > self.max_portfolio_heat_pct * 0.8  # At 80% of max heat

    # ==========================================================================
    # MAIN EXECUTION PIPELINE
    # ==========================================================================

    def process_signals(
        self,
        signals: List[Dict],
        price_data_dict: Dict[str, pd.DataFrame],
        spy_data: pd.DataFrame = None,
        qqq_data: pd.DataFrame = None,
        earnings_calendar: Dict = None,
        intraday_prices: Dict[str, float] = None,
        intraday_volumes: Dict[str, float] = None,
        time_of_day: str = None
    ) -> List[ExecutionSignal]:
        """
        Main execution pipeline - processes all signals and returns actionable execution signals.

        This is the entry point called by the dashboard/scheduler.
        """
        execution_signals = []

        # Update portfolio heat snapshot
        heat = self.calculate_portfolio_heat()

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO portfolio_snapshots (total_equity, open_positions, portfolio_heat_pct, total_unrealized_pnl)
                VALUES (?, ?, ?, ?)
            """, (self.account_equity, len(self.open_positions), heat, sum(p.unrealized_pnl for p in self.open_positions.values())))
            conn.commit()

        # Check if we need to raise stops to breakeven due to heat
        if self.should_raise_stops_to_breakeven():
            logger.warning(f"Portfolio heat ({heat}%) above 80% threshold - raising stops to breakeven")
            for pos in self.open_positions.values():
                if pos.shares_remaining > 0 and pos.current_stop < pos.entry_price:
                    pos.current_stop = pos.entry_price
                    self._save_position(pos)
                    self._log_execution(
                        pos.ticker, "STOP_UPDATE", "PORTFOLIO_HEAT",
                        pos.current_price, 0,
                        stop_price=pos.current_stop,
                        reason=f"Portfolio heat ({heat}%) triggered breakeven stops"
                    )

        # First: Check sell triggers for all open positions
        for ticker, position in list(self.open_positions.items()):
            if ticker in price_data_dict:
                price_data = price_data_dict[ticker]
                sell_triggers = self.check_sell_triggers(position, price_data)

                for trigger in sell_triggers:
                    self.apply_sell_trigger(position, trigger)
                    self._save_position(position)

                    # === AUTOMATIC PAPER TRADING - SELL ===
                    # Close paper trade via the PaperTradingTracker
                    try:
                        exit_type_map = {
                            'STOP_LOSS': 'stop_loss',
                            'PARTIAL_PROFIT': 'target',
                            'TRAILING_STOP_10D': 'trailing_stop',
                            'TRAILING_STOP_21D': 'trailing_stop',
                            'CLIMAX_TOP': 'trailing_stop',
                            'TIME_STOP': 'time_stop'
                        }
                        exit_type = exit_type_map.get(trigger.sell_reason.value, 'signal')
                        self.paper_tracker.close_trade(
                            ticker=ticker,
                            exit_price=trigger.trigger_price,
                            exit_date=datetime.now().strftime('%Y-%m-%d'),
                            exit_reason=trigger.details.get('reason', trigger.sell_reason.value),
                            exit_type=exit_type
                        )
                    except Exception as e:
                        logger.error(f"Paper trade close failed for {ticker}: {e}")

                    # Create execution signal
                    exec_signal = ExecutionSignal(
                        ticker=ticker,
                        signal_type="SELL_NOW",
                        timestamp=datetime.now(),
                        sell_triggers=[trigger],
                        portfolio_heat_pct=self.calculate_portfolio_heat(),
                        open_positions_count=len(self.open_positions),
                        max_positions_allowed=self.max_positions
                    )

                    # Format for ntfy/Alpaca
                    exec_signal.formatted_alert = self._format_sell_alert(trigger, position)
                    execution_signals.append(exec_signal)

                # Remove closed positions
                if position.shares_remaining == 0:
                    self._delete_position(ticker)
                    del self.open_positions[ticker]

        # Then: Process buy signals
        # Check market kill switches once
        market_kill, market_reason = self.check_market_kill_switch(spy_data, qqq_data) if spy_data is not None else (False, "")

        for signal in signals:
            if not signal.get('is_buy', False):
                continue

            ticker = signal['ticker']

            # Skip if already have position
            if ticker in self.open_positions:
                continue

            if ticker not in price_data_dict:
                continue

            price_data = price_data_dict[ticker]
            current_price = signal.get('current_price', price_data['Close'].iloc[-1])

            # Build buy trigger
            trigger = self.build_buy_trigger(
                ticker=ticker,
                price_data=price_data,
                current_price=current_price,
                signal=signal,
                spy_data=spy_data,
                qqq_data=qqq_data,
                earnings_calendar=earnings_calendar
            )

            # Check portfolio exposure
            allowed, reason = self.check_portfolio_exposure(trigger)
            if not allowed:
                logger.info(f"Buy blocked for {ticker}: {reason}")
                continue

            # Check intraday trigger if live data available
            should_execute = False
            execute_reason = ""

            if intraday_prices and ticker in intraday_prices:
                should_execute, execute_reason = self.check_buy_trigger_intraday(
                    trigger,
                    intraday_prices[ticker],
                    intraday_volumes.get(ticker, 0) if intraday_volumes else 0,
                    time_of_day
                )
            elif not market_kill:
                # For end-of-day/backtest: check if close price triggered
                if current_price >= trigger.pivot_price + 0.05 and current_price <= trigger.max_buy_price:
                    should_execute = True
                    execute_reason = f"Close price ${current_price:.2f} triggered pivot ${trigger.pivot_price:.2f}"

            if should_execute:
                # Execute the buy
                position = Position(
                    ticker=ticker,
                    entry_price=trigger.current_price,
                    entry_date=datetime.now(),
                    shares=trigger.shares_to_buy,
                    initial_stop=trigger.stop_loss_price,
                    current_stop=trigger.stop_loss_price,
                    highest_price_since_entry=trigger.current_price,
                    shares_remaining=trigger.shares_to_buy,
                    risk_per_share=trigger.risk_per_share,
                    max_risk_dollars=trigger.max_risk_dollars,
                    account_equity_at_entry=self.account_equity
                )

                self.open_positions[ticker] = position
                self._save_position(position)

                # === AUTOMATIC PAPER TRADING ===
                # Open paper trade via the PaperTradingTracker
                try:
                    self.paper_tracker.open_trade(
                        ticker=ticker,
                        entry_price=trigger.current_price,
                        entry_date=datetime.now().strftime('%Y-%m-%d'),
                        stop_loss=trigger.stop_loss_price,
                        target=trigger.current_price + (2.5 * trigger.risk_per_share),
                        shares=trigger.shares_to_buy,
                        position_value=trigger.shares_to_buy * trigger.current_price,
                        risk_dollar=trigger.risk_per_share * trigger.shares_to_buy,
                        signal_score=trigger.signal_score,
                        phase=trigger.signal_phase,
                        reason=execute_reason
                    )
                except Exception as e:
                    logger.error(f"Paper trade open failed for {ticker}: {e}")

                self._log_execution(
                    ticker, "BUY", TriggerType.PIVOT_BREAKOUT.value,
                    trigger.current_price, trigger.shares_to_buy,
                    stop_price=trigger.stop_loss_price,
                    reason=execute_reason,
                    details=asdict(trigger)
                )

                # Create execution signal
                exec_signal = ExecutionSignal(
                    ticker=ticker,
                    signal_type="BUY_NOW",
                    timestamp=datetime.now(),
                    buy_trigger=trigger,
                    portfolio_heat_pct=self.calculate_portfolio_heat(),
                    open_positions_count=len(self.open_positions),
                    max_positions_allowed=self.max_positions
                )

                # Format for ntfy/Alpaca
                exec_signal.formatted_alert = self._format_buy_alert(trigger, position)
                execution_signals.append(exec_signal)

                logger.info(f"EXECUTED BUY: {ticker} {trigger.shares_to_buy} shares @ ${trigger.current_price:.2f} (stop: ${trigger.stop_loss_price:.2f})")
            else:
                # Not triggered yet - add to watchlist
                exec_signal = ExecutionSignal(
                    ticker=ticker,
                    signal_type="WATCH",
                    timestamp=datetime.now(),
                    buy_trigger=trigger,
                    portfolio_heat_pct=self.calculate_portfolio_heat(),
                    open_positions_count=len(self.open_positions),
                    max_positions_allowed=self.max_positions
                )
                exec_signal.formatted_alert = self._format_watch_alert(trigger)
                execution_signals.append(exec_signal)

        return execution_signals

    def _format_buy_alert(self, trigger: BuyTrigger, position: Position) -> str:
        """Format buy alert for ntfy/Alpaca"""
        risk_pct = (trigger.risk_per_share / trigger.current_price) * 100
        target_price = trigger.current_price + (2.5 * trigger.risk_per_share)

        return (
            f"🟢 {trigger.ticker} BUY EXECUTED\n"
            f"Price: ${trigger.current_price:.2f}\n"
            f"Shares: {trigger.shares_to_buy}\n"
            f"Stop Loss: ${trigger.stop_loss_price:.2f} (-{risk_pct:.1f}%)\n"
            f"Risk/Share: ${trigger.risk_per_share:.2f}\n"
            f"Max Risk: ${trigger.max_risk_dollars:.2f} ({self.risk_per_trade_pct}% equity)\n"
            f"Partial Target (+2.5R): ${target_price:.2f}\n"
            f"Position Size: {trigger.position_size_pct:.1f}% of equity\n"
            f"Pivot: ${trigger.pivot_price:.2f} | Max Chase: ${trigger.max_buy_price:.2f}\n"
            f"Signal Score: {trigger.signal_score:.1f} | Phase: {trigger.signal_phase}"
        )

    def _format_sell_alert(self, trigger: SellTrigger, position: Position) -> str:
        """Format sell alert for ntfy/Alpaca"""
        pnl_pct = position.unrealized_pnl_pct
        pnl_emoji = "🟢" if pnl_pct >= 0 else "🔴"

        urgency_emoji = {
            "IMMEDIATE": "🚨",
            "SAME_DAY": "⚡",
            "NEXT_OPEN": "📋"
        }.get(trigger.urgency, "📋")

        return (
            f"{urgency_emoji} {trigger.ticker} SELL {trigger.sell_reason.value}\n"
            f"Price: ${trigger.trigger_price:.2f}\n"
            f"Shares: {trigger.shares_to_sell}\n"
            f"P&L: {pnl_emoji} {pnl_pct:+.1f}% (${position.unrealized_pnl:+,.2f})\n"
            f"Days Held: {position.days_held}\n"
            f"Max Gain: {position.max_gain_pct:.1f}%\n"
            f"Reason: {trigger.details.get('reason', 'N/A')}"
        )

    def _format_watch_alert(self, trigger: BuyTrigger) -> str:
        """Format watchlist alert for ntfy"""
        risk_pct = (trigger.risk_per_share / trigger.current_price) * 100
        dist_from_pivot = ((trigger.current_price - trigger.pivot_price) / trigger.pivot_price) * 100

        return (
            f"👀 {trigger.ticker} WATCH\n"
            f"Current: ${trigger.current_price:.2f} | Pivot: ${trigger.pivot_price:.2f} ({dist_from_pivot:+.1f}%)\n"
            f"Max Buy: ${trigger.max_buy_price:.2f}\n"
            f"Volume Pace: {trigger.volume_pace_ratio:.2f}x (need {self.volume_pace_threshold}x)\n"
            f"Shares if Triggered: {trigger.shares_to_buy}\n"
            f"Stop: ${trigger.stop_loss_price:.2f} (-{risk_pct:.1f}%)\n"
            f"Score: {trigger.signal_score:.1f} | Phase: {trigger.signal_phase}\n"
            f"Kill Switch: {'ACTIVE' if trigger.kill_switch_active else 'CLEAR'}"
        )

    # ==========================================================================
    # UTILITY METHODS
    # ==========================================================================

    def get_portfolio_summary(self) -> Dict:
        """Get complete portfolio summary"""
        total_unrealized = sum(p.unrealized_pnl for p in self.open_positions.values())
        total_value = sum(p.current_price * p.shares_remaining for p in self.open_positions.values())

        return {
            "account_equity": self.account_equity,
            "open_positions": len(self.open_positions),
            "max_positions": self.max_positions,
            "portfolio_heat_pct": self.calculate_portfolio_heat(),
            "max_heat_pct": self.max_portfolio_heat_pct,
            "total_unrealized_pnl": total_unrealized,
            "total_position_value": total_value,
            "positions": {
                ticker: {
                    "entry_price": pos.entry_price,
                    "current_price": pos.current_price,
                    "shares": pos.shares_remaining,
                    "unrealized_pnl": pos.unrealized_pnl,
                    "unrealized_pnl_pct": pos.unrealized_pnl_pct,
                    "days_held": pos.days_held,
                    "max_gain_pct": pos.max_gain_pct,
                    "stop_loss": pos.current_stop,
                    "partial_sold": pos.partial_sold,
                    "breakeven": pos.breakeven_stop_activated
                }
                for ticker, pos in self.open_positions.items()
            }
        }

    def update_account_equity(self, new_equity: float):
        """Update account equity (call after deposits/withdrawals)"""
        self.account_equity = new_equity
        logger.info(f"Account equity updated to ${new_equity:,.2f}")

    def close_position_manual(self, ticker: str, price: float, reason: str = "Manual close"):
        """Manually close a position"""
        if ticker in self.open_positions:
            pos = self.open_positions[ticker]
            pos.shares_remaining = 0
            self._log_execution(
                ticker, "SELL", "MANUAL",
                price, pos.shares,
                reason=reason
            )
            self._delete_position(ticker)
            del self.open_positions[ticker]
            logger.info(f"Manually closed {ticker} at ${price:.2f}")


# ==============================================================================
# HELPER FUNCTIONS
# ==============================================================================

def create_execution_engine_from_config(config: Dict) -> ExecutionEngine:
    """Factory function to create ExecutionEngine from config dict"""
    return ExecutionEngine(
        account_equity=config.get('account_equity', 100000.0),
        max_positions=config.get('max_positions', 8),
        max_portfolio_heat_pct=config.get('max_portfolio_heat_pct', 4.5),
        risk_per_trade_pct=config.get('risk_per_trade_pct', 0.75),
        max_position_size_pct=config.get('max_position_size_pct', 25.0),
        max_chase_pct=config.get('max_chase_pct', 3.0),
        volume_pace_threshold=config.get('volume_pace_threshold', 1.4),
        db_path=config.get('db_path', './data/execution_engine.db')
    )