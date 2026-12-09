"""Buy Trigger Engine - Mechanical Entry Signal Generation

Implements the actionable buy triggers required for blind execution:

1. Pivot Breakout Trigger - Only emit BUY_NOW when live/intraday price crosses above pivot_price + $0.05
2. Intraday Volume Pace Filter - Require projected volume >= 1.4x 50-day average volume
3. Max Chase Limit - Suppress BUY if current_price > pivot_price * 1.03 (>3% extended)
4. Market & Earnings Kill-Switches - Block all BUY if SPY/QQQ below 50 SMA, or earnings within 7 days
"""
import logging
from typing import Dict, List, Optional, Tuple, NamedTuple
from datetime import datetime, timedelta

import pandas as pd
import numpy as np

from nandamuri_shared.screening.phase_indicators import (
    calculate_sma,
    calculate_rs_slope,
    find_base_high,
    find_pivot_high,
    detect_volatility_contraction,
    detect_breakout,
    calculate_volume_ratio,
)
from nandamuri_shared.screening.signal_engine import score_buy_signal

logger = logging.getLogger(__name__)


class BuyTrigger(NamedTuple):
    """Standardized buy trigger structure."""
    ticker: str
    action: str  # Always "BUY_NOW"
    entry_price: float
    stop_loss: float
    target_price: float
    shares: int
    score: int
    pivot_price: float
    max_chase_price: float
    reason: str
    details: dict


class BuyTriggerEngine:
    """Mechanical buy trigger engine that converts watchlist signals into actionable entries."""

    def __init__(self, db_context, account_equity: float = 100000.0):
        """
        Args:
            db_context: Database context manager for accessing position data
            account_equity: Total account equity for position sizing
        """
        self.db_context = db_context
        self.account_equity = account_equity

    def _get_price_data(self, ticker: str) -> pd.DataFrame:
        """Get recent price data for a ticker."""
        with self.db_context.get_db() as db:
            result = db.execute(
                "SELECT date, open, high, low, close, volume FROM price_history WHERE stock_id = (SELECT id FROM stocks WHERE ticker = :ticker) ORDER BY date DESC LIMIT 252",
                {"ticker": ticker.upper()}
            )
            df = pd.DataFrame(result.fetchall(), columns=["date", "open", "high", "low", "close", "volume"])
            df["date"] = pd.to_datetime(df["date"])
            df = df.set_index("date").sort_index()
            return df

    def _get_position_count(self) -> int:
        """Count currently open positions."""
        with self.db_context.get_db() as db:
            result = db.execute(
                "SELECT COUNT(*) FROM positions WHERE is_open = TRUE"
            )
            return result.fetchone()[0]

    def _get_total_portfolio_heat(self) -> float:
        """Calculate total portfolio heat: sum((current_price - current_stop) * shares) across all open positions."""
        total_heat = 0.0
        with self.db_context.get_db() as db:
            positions = db.execute(
                "SELECT p.quantity, p.avg_entry_price, p.stop_loss FROM positions p WHERE p.is_open = TRUE"
            )
            for row in positions:
                qty = float(row[0])
                entry = float(row[1])
                stop = float(row[2]) if row[2] else entry * 0.93
                risk_per_share = max(entry - stop, 0)
                total_heat += risk_per_share * qty
        return total_heat

    def _check_market_kill_switch(self) -> Tuple[bool, str]:
        """Check if market conditions block new BUY signals.

        Blocks BUY if SPY or QQQ below its 50-day SMA.
        """
        try:
            spy_data = self._get_price_data("SPY")
            qqq_data = self._get_price_data("QQQ")

            if spy_data.empty or qqq_data.empty:
                return False, "Market data unavailable - cannot verify kill switch"

            spy_close = spy_data["close"].iloc[-1]
            spy_sma50 = calculate_sma(spy_data["close"], 50).iloc[-1]
            qqq_close = qqq_data["close"].iloc[-1]
            qqq_sma50 = calculate_sma(qqq_data["close"], 50).iloc[-1]

            reasons = []
            block = False

            if spy_close < spy_sma50:
                block = True
                reasons.append(f"SPY (${spy_close:.2f}) below 50 SMA (${spy_sma50:.2f})")

            if qqq_close < qqq_sma50:
                block = True
                reasons.append(f"QQQ (${qqq_close:.2f}) below 50 SMA (${qqq_sma50:.2f})")

            if block:
                return True, "; ".join(reasons)

            return False, "Market conditions clear"

        except Exception as e:
            logger.error(f"Market kill switch check failed: {e}")
            return True, f"Market data error: {e}"

    def _check_earnings_kill_switch(self, ticker: str) -> Tuple[bool, str]:
        """Check if stock has earnings within next 7 trading days."""
        try:
            with self.db_context.get_db() as db:
                result = db.execute(
                    "SELECT next_earnings_date FROM fundamentals WHERE stock_id = (SELECT id FROM stocks WHERE ticker = :ticker)",
                    {"ticker": ticker.upper()}
                )
                row = result.fetchone()

            if row and row[0]:
                next_earnings = row[0]
                if isinstance(next_earnings, str):
                    next_earnings = datetime.strptime(next_earnings, "%Y-%m-%d").date()

                trading_days_ahead = 7
                cutoff_date = datetime.now().date() + timedelta(days=trading_days_ahead)

                if next_earnings <= cutoff_date:
                    return True, f"Earnings on {next_earnings} within {trading_days_ahead} trading days"

            return False, "No earnings kill switch"

        except Exception as e:
            logger.error(f"Earnings kill switch check failed: {e}")
            return True, f"Earnings data error: {e}"

    def _calculate_position_size(self, entry_price: float, stop_loss: float) -> int:
        """Calculate exact share count using risk-based position sizing.

        risk_per_share = entry_price - stop_loss_price
        max_risk_dollars = total_account_equity * 0.0075 (0.75% of account equity)
        shares = floor(max_risk_dollars / risk_per_share)
        Capped at max 25% position size of total equity.
        """
        risk_per_share = entry_price - stop_loss
        if risk_per_share <= 0:
            return 0

        max_risk_dollars = self.account_equity * 0.0075  # 0.75% risk per trade
        shares_raw = max_risk_dollars / risk_per_share
        shares = int(np.floor(shares_raw))

        # Cap at max 25% position size of total equity
        max_position_shares = int((self.account_equity * 0.25) / entry_price)
        shares = min(shares, max_position_shares)

        return max(0, shares)

    def _find_pivot_price(self, price_data: pd.DataFrame) -> Optional[float]:
        """Find the exact resistance pivot (highest high of the VCP consolidation).

        Uses VCP pattern analysis to find the most recent contraction peak,
        which represents the breakout resistance level.
        """
        vcp_data = detect_volatility_contraction(price_data["close"], 20)
        if not vcp_data.get("is_vcp", False):
            return None

        contractions = vcp_data.get("contractions", [])
        if not contractions:
            # Fall back to base high
            return find_base_high(price_data["close"], 60)

        # Use the most recent peak as pivot price
        return contractions[-1]["peak_price"]

    def _calculate_intraday_volume_pace(self, ticker: str) -> Tuple[float, float]:
        """Calculate projected intraday volume vs 50-day average volume.

        Returns: (projected_full_day_volume, volume_pace_ratio)
        """
        try:
            price_data = self._get_price_data(ticker)
            if price_data.empty:
                return 0.0, 0.0

            # Get today's intraday data if available, otherwise use today's daily volume
            today_date = pd.Timestamp(datetime.now().date())
            if today_date in price_data.index:
                today_volume = price_data["volume"].loc[today_date]
            else:
                today_volume = price_data["volume"].iloc[-1]

            # Calculate 50-day average volume
            avg_volume_50d = price_data["volume"].tail(50).mean()

            # Simple projection: current volume as ratio of 50-day average
            volume_ratio = today_volume / avg_volume_50d if avg_volume_50d > 0 else 0

            # For intraday pace: if we're partway through the day, project remaining volume
            # Using time-based projection
            now = datetime.now()
            market_open = now.replace(hour=9, minute=30, second=0, microsecond=0)
            market_close = now.replace(hour=16, minute=0, second=0, microsecond=0)

            if now < market_close:
                minutes_elapsed = max(1, (now - market_open).total_seconds() / 60)
                minutes_total = 390  # 6.5 hours
                pace_ratio = minutes_elapsed / minutes_total
                projected_full_day = today_volume / pace_ratio if pace_ratio > 0 else today_volume
            else:
                projected_full_day = today_volume

            projected_ratio = projected_full_day / avg_volume_50d if avg_volume_50d > 0 else 0

            return projected_full_day, projected_ratio

        except Exception as e:
            logger.error(f"Volume pace calculation failed for {ticker}: {e}")
            return 0.0, 0.0

    def _check_exposure_cap(self) -> Tuple[bool, str]:
        """Check portfolio exposure cap.

        Max Open Positions: Cap at 6-8 concurrent positions.
        Total Open Risk Cap: Sum((current_price - current_stop) * shares).
        Block if total portfolio heat exceeds 4-5% of account equity.
        """
        open_count = self._get_position_count()
        total_heat = self._get_total_portfolio_heat()
        max_risk_dollars = self.account_equity * 0.05  # 5% portfolio heat cap
        max_positions = 8

        if open_count >= max_positions:
            return True, f"Max open positions reached ({open_count}/{max_positions})"

        if total_heat >= max_risk_dollars:
            return True, f"Portfolio heat exceeded (${total_heat:.0f} of ${max_risk_dollars:.0f} cap)"

        return False, "Portfolio exposure clear"

    def generate_buy_trigger(self, ticker: str, price_data: pd.DataFrame,
                              current_price: float,
                              phase_info: Dict,
                              rs_series: pd.Series,
                              fundamentals: Optional[Dict] = None,
                              vcp_data: Optional[Dict] = None) -> Optional[BuyTrigger]:
        """Generate a mechanical buy trigger for a ticker.

        Returns None if any kill switch or filter suppresses the signal.
        Returns BuyTrigger if all conditions are met for BUY_NOW execution.
        """
        # Step 1: Market Kill-Switch Check
        market_blocked, market_reason = self._check_market_kill_switch()
        if market_blocked:
            logger.info(f"[Buy Trigger] {ticker}: BLOCKED by market kill switch - {market_reason}")
            return None

        # Step 2: Earnings Kill-Switch Check
        earnings_blocked, earnings_reason = self._check_earnings_kill_switch(ticker)
        if earnings_blocked:
            logger.info(f"[Buy Trigger] {ticker}: BLOCKED by earnings kill switch - {earnings_reason}")
            return None

        # Step 3: Portfolio Exposure Cap Check
        exposure_blocked, exposure_reason = self._check_exposure_cap()
        if exposure_blocked:
            logger.info(f"[Buy Trigger] {ticker}: BLOCKED by exposure cap - {exposure_reason}")
            return None

        # Step 4: Score buy signal (only if Phase 2 and passes Minervini)
        buy_signal = score_buy_signal(
            ticker=ticker,
            price_data=price_data,
            current_price=current_price,
            phase_info=phase_info,
            rs_series=rs_series,
            fundamentals=fundamentals,
            vcp_data=vcp_data,
        )

        if not buy_signal.get("is_buy"):
            logger.info(f"[Buy Trigger] {ticker}: Not a buy signal - {buy_signal.get('reason', 'Unknown')}")
            return None

        # Step 5: Find pivot price (resistance level)
        pivot_price = self._find_pivot_price(price_data)
        if not pivot_price:
            logger.info(f"[Buy Trigger] {ticker}: No valid pivot price found")
            return None

        # Step 6: Calculate max chase price (3% above pivot)
        max_chase_price = pivot_price * 1.03

        # Step 7: Check max chase limit
        if current_price > max_chase_price:
            logger.info(
                f"[Buy Trigger] {ticker}: BLOCKED by max chase limit "
                f"(current ${current_price:.2f} > max ${max_chase_price:.2f})"
            )
            return None

        # Step 8: Intraday Volume Pace Filter
        projected_volume, volume_ratio = self._calculate_intraday_volume_pace(ticker)
        if volume_ratio < 1.4:
            logger.info(
                f"[Buy Trigger] {ticker}: BLOCKED by volume pace filter "
                f"(projected volume {volume_ratio:.1f}x < 1.4x required)"
            )
            return None

        # Step 9: Calculate entry triggers
        buy_trigger_price = pivot_price + 0.05  # Buy when price crosses above pivot + $0.05

        # Check current price is above trigger
        if current_price <= buy_trigger_price:
            logger.info(
                f"[Buy Trigger] {ticker}: Waiting for trigger "
                f"(current ${current_price:.2f} <= trigger ${buy_trigger_price:.2f})"
            )
            return None

        # Step 10: Calculate stop loss and position size
        stop_loss = buy_signal.get("stop_loss", current_price * 0.97)
        shares = self._calculate_position_size(current_price, stop_loss)

        if shares <= 0:
            logger.info(f"[Buy Trigger] {ticker}: Position size too small")
            return None

        # Step 11: Build target price (2.5x risk or 20% gain)
        risk_amount = current_price - stop_loss
        target_price = current_price + max(2.5 * risk_amount, current_price * 0.20)

        # Step 12: Create buy trigger
        return BuyTrigger(
            ticker=ticker,
            action="BUY_NOW",
            entry_price=current_price,
            stop_loss=stop_loss,
            target_price=target_price,
            shares=shares,
            score=int(buy_signal.get("score", 0)),
            pivot_price=pivot_price,
            max_chase_price=max_chase_price,
            reason=f"Pivot breakout at ${pivot_price:.2f} with {volume_ratio:.1f}x volume",
            details={
                "pivot_price": pivot_price,
                "buy_trigger_price": buy_trigger_price,
                "volume_ratio": volume_ratio,
                "risk_per_share": risk_amount,
                "risk_reward_ratio": buy_signal.get("details", {}).get("risk_reward_ratio", 0),
                "phase": phase_info.get("phase", 2),
                "score": buy_signal.get("score", 0),
            },
        )

    def format_buy_trigger_notification(self, trigger: BuyTrigger) -> str:
        """Format buy trigger for ntfy notification."""
        risk_per_share = trigger.entry_price - trigger.stop_loss
        risk_pct = (risk_per_share / trigger.entry_price) * 100 if trigger.entry_price > 0 else 0

        output = (
            f"🟢 BUY_NOW: {trigger.ticker}\n"
            f"Entry: ${trigger.entry_price:.2f}\n"
            f"Shares: {trigger.shares}\n"
            f"Hard Stop: ${trigger.stop_loss:.2f} (-{risk_pct:.1f}%)\n"
            f"Partial Target (+2.5R): ${trigger.target_price:.2f}\n"
            f"Score: {trigger.score}/100\n"
            f"Pivot: ${trigger.pivot_price:.2f}\n"
            f"Max Chase: ${trigger.max_chase_price:.2f}\n"
            f"Reason: {trigger.reason}"
        )
        return output


def create_buy_trigger_engine(db_context, account_equity: float = 100000.0):
    """Factory function to create the BuyTriggerEngine instance."""
    return BuyTriggerEngine(db_context, account_equity=account_equity)