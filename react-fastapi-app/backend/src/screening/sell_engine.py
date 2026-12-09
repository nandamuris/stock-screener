"""Sell Engine - State-Tracked Exit Rules Implementation

This module implements the four automated exit rules described by the user:
1. SELL_STOP_LOSS - Hard stop at calculated stop loss price
2. SELL_PARTIAL_PROFIT - Trail to breakeven at 2.5x risk or 20% gain
3. SELL_TRAILING_STOP - EMA-based trailing stops for fast movers
4. SELL_CLIMAX_TOP - Volume-based climax top pattern
5. SELL_TIME_STOP - Time-based exit for dead money positions

The engine tracks open positions in a SQLite database and applies these rules
dynamically to generate sell recommendations.
"""
import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from typing import NamedTuple

import pandas as pd
import numpy as np

from nandamuri_shared.screening.phase_indicators import (
    calculate_sma,
    calculate_slope,
    detect_volatility_contraction,
    find_base_high,
    find_pivot_high,
    calculate_volume_ratio,
)

from nandamuri_shared.screening.signal_engine import score_sell_signal, calculate_stop_loss

logger = logging.getLogger(__name__)


class ExitAction(NamedTuple):
    """Standardized exit action structure."""
    ticker: str
    action: str  # "SELL_STOP_LOSS", "SELL_PARTIAL_PROFIT", "SELL_TRAILING_STOP", "SELL_CLIMAX_TOP", "SELL_TIME_STOP"
    price: float
    shares: int
    reason: str
    details: dict


class SellEngine:
    """State-tracked sell engine with four automated exit rules."""

    def __init__(self, db_context):
        """
        Args:
            db_context: Database context manager for accessing position data
        """
        self.db_context = db_context
        self.position_cache = {}  # In-memory cache for performance

    def _get_position(self, ticker: str) -> Optional[Dict]:
        """Retrieve position data for a ticker."""
        with self.db_context.get_db() as db:
            result = db.execute(
                "SELECT * FROM positions WHERE stock_id = (SELECT id FROM stocks WHERE ticker = :ticker)"
                " AND is_open = TRUE",
                {"ticker": ticker.upper()}
            )
            row = result.fetchone()
            if row:
                return {
                    "stock_id": row[0],
                    "ticker": row[1],
                    "quantity": float(row[2]),
                    "avg_entry_price": float(row[3]),
                    "entry_date": row[4],
                    "entry_date_exact": row[5],
                    "stop_loss": float(row[6]),
                    "target_price": float(row[7]),
                    "position_type": row[8],
                    "strategy_tag": row[9],
                    "notes": row[10],
                    "is_open": bool(row[11]),
                    "closed_at": row[12],
                    "closed_price": float(row[13]),
                    "realized_pnl": float(row[14]),
                }
            return None

    def _get_position_cache(self, ticker: str) -> Dict:
        """Get position with caching for performance."""
        if ticker not in self.position_cache:
            self.position_cache[ticker] = self._get_position(ticker)
        return self.position_cache[ticker]

    def _get_price_data(self, ticker: str) -> pd.DataFrame:
        """Get recent price data for a ticker."""
        with self.db_context.get_db() as db:
            result = db.execute(
                "SELECT date, open, high, low, close, volume FROM price_history WHERE stock_id = (SELECT id FROM stocks WHERE ticker = :ticker) ORDER BY date DESC LIMIT 60",
                {"ticker": ticker.upper()}
            )
            df = pd.DataFrame(result.fetchall(), columns=["date", "open", "high", "low", "close", "volume"])
            df["date"] = pd.to_datetime(df["date"])
            df = df.set_index("date").sort_index()
            return df

    def _calculate_stop_loss(self, price_data: pd.DataFrame, current_price: float, phase: int) -> float:
        """Calculate logical stop loss level."""
        return calculate_stop_loss(price_data, current_price, phase)

    def _detect_climax_top(self, price_data: pd.DataFrame, current_price: float) -> bool:
        """Detect climax top pattern: +25% surge in 1-2 weeks with highest volume in months."""
        if len(price_data) < 14:  # Need at least 2 weeks
            return False

        # Calculate weekly highs
        weekly_highs = price_data["high"].resample("W-MON").max()
        if len(weekly_highs) < 2:
            return False

        # Check for +25% surge in 1-2 weeks
        recent_weeks = weekly_highs.tail(2)
        if len(weekly_highs) >= 2:
            week1_high = weekly_highs.iloc[-2]
            week2_high = weekly_highs.iloc[-1]
            surge_pct = ((week2_high - week1_high) / week1_high) * 100
            if surge_pct >= 25:
                # Check volume: current week volume should be highest in last 3 months
                recent_volume = price_data["volume"].tail(7 * 2).sum()
                three_months_volume = price_data["volume"].tail(30 * 7).sum()
                if recent_volume > 1.2 * three_months_volume:
                    return True

        return False

    def _detect_time_stop(self, position: Dict, current_date: datetime, current_price: float) -> bool:
        """Check if 15-20 days have passed since entry with <5% gain."""
        days_open = (current_date - position["entry_date"]).days
        days_held = days_open
        gain_pct = ((current_price - position["avg_entry_price"]) / position["avg_entry_price"]) * 100

        return 15 <= days_held <= 20 and gain_pct < 5

    def analyze_exit_rules(self, ticker: str) -> List[ExitAction]:
        """Analyze all exit rules for a ticker and return actionable sell recommendations."""
        actions = []
        price_data = self._get_price_data(ticker)
        position = self._get_position(ticker)

        if not position:
            return actions

        current_price = price_data["close"].iloc[-1]
        current_date = datetime.now()

        # 1. SELL_STOP_LOSS
        stop_loss_price = self._calculate_stop_loss(price_data, current_price, position["phase"])
        if current_price <= stop_loss_price:
            actions.append(
                ExitAction(
                    ticker=ticker,
                    action="SELL_STOP_LOSS",
                    price=stop_loss_price,
                    shares=int(position["quantity"]),
                    reason="Price breached stop loss level",
                    details={
                        "current_price": current_price,
                        "stop_loss_price": stop_loss_price,
                        "risk_pct": ((current_price - stop_loss_price) / current_price) * 100,
                    },
                )

        # 2. SELL_PARTIAL_PROFIT
        entry_price = position["avg_entry_price"]
        stop_loss = position["stop_loss"]
        current_price = current_price
        risk_amount = current_price - stop_loss
        if risk_amount > 0:
            # Calculate 2.5x risk or 20% gain threshold
            target_1 = stop_loss + (2.5 * risk_amount)
            target_2 = position["avg_entry_price"] + (2.0 * risk_amount)  # 20% gain
            if current_price >= target_1 or current_price >= position["avg_entry_price"] * 1.20:
                # Sell 50% of shares
                shares_to_sell = int(position["quantity"] * 0.5)
                actions.append(
                    ExitAction(
                        ticker=ticker,
                        action="SELL_PARTIAL_PROFIT",
                        price=current_price,
                        shares=shares_to_sell,
                        reason="Reached 2.5x risk or 20% gain threshold",
                        details={
                            "current_price": current_price,
                            "target_1": target_1,
                            "target_2": target_2,
                            "risk_amount": risk_amount,
                            "position_quantity": int(position["quantity"]),
                        },
                    )

        # 2. SELL_TRAILING_STOP
        # Calculate EMA-based trailing stop
        if len(price_data) >= 14:
            ema_10 = calculate_sma(price_data["close"], 10)
            ema_21 = calculate_sma(price_data["close"], 21)
            trailing_stop = min(ema_10.iloc[-1], ema_21.iloc[-1])

            # Only apply if gain > 10%
            if (current_price - position["avg_entry_price"]) / position["avg_entry_price"] > 0.10:
                if current_price <= trailing_stop:
                    actions.append(
                        ExitAction(
                            ticker=ticker,
                            action="SELL_TRAILING_STOP",
                            price=trailing_stop,
                            shares=int(position["quantity"]),
                            reason="Trailing stop hit",
                            details={
                                "current_price": current_price,
                                "trailing_stop": trailing_stop,
                                "ema_10": float(ema_10.iloc[-1]),
                                "ema_21": float(ema_21.iloc[-1]),
                            },
                        )

        # 3. SELL_CLIMAX_TOP
        if self._detect_climax_top(price_data, current_price):
            actions.append(
                ExitAction(
                    ticker=ticker,
                    action="SELL_CLIMAX_TOP",
                    price=current_price,
                    shares=int(position["quantity"]),
                    reason="Climax top pattern detected",
                    details={
                        "current_price": current_price,
                        "price_change_1w": ((current_price - price_data["close"].iloc[-7]) / price_data["close"].iloc[-7]) * 100,
                        "volume_spike": price_data["volume"].iloc[-7:].sum() > price_data["volume"].iloc[-30:].sum() * 1.5,
                    },
                )

        # 4. SELL_TIME_STOP
        if self._detect_time_stop(position, current_date, current_price):
            actions.append(
                ExitAction(
                    ticker=ticker,
                    action="SELL_TIME_STOP",
                    price=current_price,
                    shares=int(position["quantity"]),
                    reason="Time-based exit - 15-20 days with <5% gain",
                    details={
                        "days_held": (current_date - position["entry_date"]).days,
                        "gain_pct": ((current_price - position["avg_entry_price"]) / position["avg_entry_price"]) * 100,
                    },
                )

        return actions


def create_sell_engine(db_context):
    """Factory function to create the SellEngine instance."""
    return SellEngine(db_context)