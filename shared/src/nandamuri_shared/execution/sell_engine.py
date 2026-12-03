"""
Dedicated Sell Engine - State-Tracked Exits

This module provides an independent Sell Signal Engine with 5 automated exit rules
that run separately from the buy signal engine. It tracks open positions via
SQLite and manages the complete exit lifecycle.

The 5 Exit Rules:
1. SELL_STOP_LOSS: Hard stop at entry (max of VCP low or entry * 0.93)
2. SELL_PARTIAL_PROFIT: Sell 50% at +2.5R or +20%, move stop to breakeven
3. SELL_TRAILING_STOP: Trail 10-day EMA (fast) or 21-day EMA (standard) after +10% gain
4. SELL_CLIMAX_TOP: +25% in 1-2 weeks on huge volume, or wide-range down day on heavy volume
5. SELL_TIME_STOP: 15-20 days held with < +5% gain (dead money)
"""

import logging
import math
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum

import numpy as np
import pandas as pd

from .execution_engine import (
    Position, SellTrigger, SellReason, TriggerType,
    ExecutionEngine
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ==============================================================================
# SELL ENGINE CLASS
# ==============================================================================

class SellEngine:
    """
    Independent Sell Signal Engine with state-tracked exits.

    This engine runs independently from the buy signal engine and manages
    the complete exit lifecycle for all open positions.
    """

    def __init__(
        self,
        execution_engine: ExecutionEngine = None,
        stop_loss_method: str = "vcp_low_or_93",
        partial_profit_r_multiple: float = 2.5,
        partial_profit_pct: float = 20.0,
        partial_profit_sell_pct: float = 50.0,
        trailing_gain_threshold: float = 10.0,
        trailing_fast_gain_threshold: float = 25.0,
        trailing_fast_ema_span: int = 10,
        trailing_standard_ema_span: int = 21,
        climax_surge_pct: float = 25.0,
        climax_max_days: int = 10,
        climax_volume_threshold: float = 3.0,
        distribution_range_pct: float = 3.0,
        distribution_close_position: float = 0.2,
        distribution_volume_ratio: float = 1.5,
        time_stop_min_days: int = 15,
        time_stop_max_days: int = 20,
        time_stop_min_gain_pct: float = 5.0
    ):
        """
        Initialize the Sell Engine with all configurable parameters.

        Args:
            execution_engine: Parent ExecutionEngine instance (optional)
            stop_loss_method: "vcp_low_or_93" - use max(VCP low, entry*0.93)
            partial_profit_r_multiple: R-multiple for partial profit (2.5R)
            partial_profit_pct: Percentage gain for partial profit (20%)
            partial_profit_sell_pct: Percentage of shares to sell (50%)
            trailing_gain_threshold: Minimum gain to activate trailing stops (10%)
            trailing_fast_gain_threshold: Gain threshold for 10-day EMA (25%)
            trailing_fast_ema_span: Fast mover EMA span (10)
            trailing_standard_ema_span: Standard EMA span (21)
            climax_surge_pct: Minimum surge % for climax top (25%)
            climax_max_days: Max days for surge (10)
            climax_volume_threshold: Volume ratio for climax (3.0x)
            distribution_range_pct: Wide-range day minimum % (3%)
            distribution_close_position: Close position in range (0.2 = near low)
            distribution_volume_ratio: Volume ratio for distribution (1.5x)
            time_stop_min_days: Min days for time stop (15)
            time_stop_max_days: Max days for time stop (20)
            time_stop_min_gain_pct: Max gain for time stop (5%)
        """
        self.execution_engine = execution_engine
        self.stop_loss_method = stop_loss_method
        self.partial_profit_r_multiple = partial_profit_r_multiple
        self.partial_profit_pct = partial_profit_pct
        self.partial_profit_sell_pct = partial_profit_sell_pct
        self.trailing_gain_threshold = trailing_gain_threshold
        self.trailing_fast_gain_threshold = trailing_fast_gain_threshold
        self.trailing_fast_ema_span = trailing_fast_ema_span
        self.trailing_standard_ema_span = trailing_standard_ema_span
        self.climax_surge_pct = climax_surge_pct
        self.climax_max_days = climax_max_days
        self.climax_volume_threshold = climax_volume_threshold
        self.distribution_range_pct = distribution_range_pct
        self.distribution_close_position = distribution_close_position
        self.distribution_volume_ratio = distribution_volume_ratio
        self.time_stop_min_days = time_stop_min_days
        self.time_stop_max_days = time_stop_max_days
        self.time_stop_min_gain_pct = time_stop_min_gain_pct

    def calculate_initial_stop_loss(
        self,
        price_data: pd.DataFrame,
        entry_price: float,
        vcp_data: Optional[Dict] = None,
        phase_info: Optional[Dict] = None
    ) -> float:
        """
        Calculate initial stop loss at entry.

        Method: max(VCP low, entry_price * 0.93)
        - VCP low is the lowest low of the final contraction
        - 7% below entry is absolute floor
        """
        if self.stop_loss_method == "vcp_low_or_93":
            vcp_low = entry_price * 0.93  # Default 7% below entry

            if vcp_data and vcp_data.get('is_vcp'):
                # Get VCP low from final contraction
                contractions = vcp_data.get('contractions', [])
                if contractions:
                    # Find lowest low in the final contraction
                    final_contraction = contractions[-1]
                    if 'low_price' in final_contraction:
                        vcp_low = final_contraction['low_price']
                    elif 'contraction_low' in final_contraction:
                        vcp_low = final_contraction['contraction_low']

            # Also check recent price data for base low
            if len(price_data) >= 20:
                recent_low = price_data['Low'].iloc[-20:].min()
                vcp_low = max(vcp_low, recent_low * 0.995)  # Small buffer

            # Absolute floor at 7% below entry
            absolute_floor = entry_price * 0.93
            stop_loss = max(vcp_low, absolute_floor)

            logger.debug(f"Stop loss calculated: VCP low={vcp_low:.2f}, floor={absolute_floor:.2f}, final={stop_loss:.2f}")
            return round(stop_loss, 2)

        # Fallback to standard method
        return round(entry_price * 0.93, 2)

    def check_all_sell_rules(
        self,
        position: Position,
        price_data: pd.DataFrame
    ) -> List[SellTrigger]:
        """
        Check all 5 sell rules for a position.

        Returns list of triggered sell actions, ordered by urgency.
        """
        triggers = []
        current_price = position.current_price

        if len(price_data) < 2:
            return triggers

        # Update position metrics
        position.update_current_price(current_price)

        # =====================================================================
        # RULE 1: SELL_STOP_LOSS - Hard stop at current_stop
        # =====================================================================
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
                    "initial_stop": position.initial_stop,
                    "risk_per_share": position.risk_per_share,
                    "reason": f"Hard stop loss hit at ${position.current_stop:.2f} (initial: ${position.initial_stop:.2f})"
                }
            ))

        # =====================================================================
        # RULE 2: SELL_PARTIAL_PROFIT - Sell 50% at +2.5R or +20%
        # =====================================================================
        if not position.partial_sold and position.shares_remaining > 0:
            initial_risk = position.entry_price - position.initial_stop
            if initial_risk > 0:
                profit_target_r = position.entry_price + (self.partial_profit_r_multiple * initial_risk)
                profit_target_pct = position.entry_price * (1 + self.partial_profit_pct / 100)

                target_price = max(profit_target_r, profit_target_pct)

                if current_price >= target_price:
                    shares_to_sell = int(position.shares_remaining * (self.partial_profit_sell_pct / 100))

                    triggers.append(SellTrigger(
                        ticker=position.ticker,
                        trigger_type=TriggerType.PARTIAL_PROFIT,
                        trigger_price=round(current_price, 2),
                        shares_to_sell=shares_to_sell,
                        sell_reason=SellReason.PARTIAL_PROFIT,
                        urgency="SAME_DAY",
                        details={
                            "target_r_multiple": self.partial_profit_r_multiple,
                            "target_r_price": round(profit_target_r, 2),
                            "target_pct": self.partial_profit_pct,
                            "target_pct_price": round(profit_target_pct, 2),
                            "effective_target": round(target_price, 2),
                            "new_stop_loss": position.entry_price,  # Move to breakeven
                            "shares_to_sell": shares_to_sell,
                            "shares_remaining_after": position.shares_remaining - shares_to_sell,
                            "sell_pct": self.partial_profit_sell_pct,
                            "reason": f"Partial profit target hit ({self.partial_profit_r_multiple}R or +{self.partial_profit_pct}%)"
                        }
                    ))

        # =====================================================================
        # RULE 3: SELL_TRAILING_STOP - Trail EMA after +10% gain
        # =====================================================================
        if (position.max_gain_pct >= self.trailing_gain_threshold and
            position.shares_remaining > 0 and
            len(price_data) >= self.trailing_standard_ema_span):

            # Calculate both EMAs
            ema_fast = price_data['Close'].ewm(span=self.trailing_fast_ema_span, adjust=False).mean().iloc[-1]
            ema_standard = price_data['Close'].ewm(span=self.trailing_standard_ema_span, adjust=False).mean().iloc[-1]

            # Use fast EMA for strong movers (>25% gain), standard for others
            if position.max_gain_pct >= self.trailing_fast_gain_threshold:
                trailing_ema = ema_fast
                ema_name = f"{self.trailing_fast_ema_span}-day EMA (fast)"
            else:
                trailing_ema = ema_standard
                ema_name = f"{self.trailing_standard_ema_span}-day EMA (standard)"

            if current_price < trailing_ema:
                triggers.append(SellTrigger(
                    ticker=position.ticker,
                    trigger_type=TriggerType.TRAILING_STOP,
                    trigger_price=round(current_price, 2),
                    shares_to_sell=position.shares_remaining,
                    sell_reason=SellReason.TRAILING_STOP_10D if position.max_gain_pct >= self.trailing_fast_gain_threshold else SellReason.TRAILING_STOP_21D,
                    urgency="NEXT_OPEN",
                    details={
                        "trailing_ema": round(trailing_ema, 2),
                        "ema_type": ema_name,
                        "max_gain_pct": round(position.max_gain_pct, 1),
                        "current_price": round(current_price, 2),
                        "reason": f"Close below {ema_name} (${trailing_ema:.2f}) after +{position.max_gain_pct:.1f}% gain"
                    }
                ))

        # =====================================================================
        # RULE 4: SELL_CLIMAX_TOP - Climax top detection
        # =====================================================================
        if position.max_gain_pct >= self.climax_surge_pct and len(price_data) >= self.climax_max_days:
            # Check surge over recent period
            days_for_surge = min(self.climax_max_days, len(price_data))
            price_days_ago = price_data['Close'].iloc[-days_for_surge]
            surge_pct = ((current_price - price_days_ago) / price_days_ago) * 100

            if surge_pct >= self.climax_surge_pct and 'Volume' in price_data.columns:
                recent_volume = price_data['Volume'].iloc[-5:].mean()
                avg_volume = price_data['Volume'].iloc[-50:-5].mean() if len(price_data) >= 55 else price_data['Volume'].iloc[:-5].mean()
                volume_ratio = recent_volume / avg_volume if avg_volume > 0 else 1

                if volume_ratio >= self.climax_volume_threshold:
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

        # Also check for wide-range down day on heavy volume (distribution)
        if len(price_data) >= 2 and 'Volume' in price_data.columns:
            today_close = price_data['Close'].iloc[-1]
            today_open = price_data['Open'].iloc[-1]
            today_high = price_data['High'].iloc[-1]
            today_low = price_data['Low'].iloc[-1]
            today_volume = price_data['Volume'].iloc[-1]

            avg_volume = price_data['Volume'].iloc[-20:].mean()
            volume_ratio = today_volume / avg_volume if avg_volume > 0 else 1

            range_pct = ((today_high - today_low) / today_open) * 100
            close_position = (today_close - today_low) / (today_high - today_low) if today_high != today_low else 0.5

            if (range_pct >= self.distribution_range_pct and
                close_position <= self.distribution_close_position and
                volume_ratio >= self.distribution_volume_ratio):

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
                        "type": "distribution_day",
                        "reason": f"Wide-range down day on {volume_ratio:.1f}x volume (distribution)"
                    }
                ))

        # =====================================================================
        # RULE 5: SELL_TIME_STOP - Dead money (15-20 days, < +5%)
        # =====================================================================
        if (self.time_stop_min_days <= position.days_held <= self.time_stop_max_days and
            position.unrealized_pnl_pct < self.time_stop_min_gain_pct and
            position.shares_remaining > 0):

            triggers.append(SellTrigger(
                ticker=position.ticker,
                trigger_type=TriggerType.TIME_STOP,
                trigger_price=round(current_price, 2),
                shares_to_sell=position.shares_remaining,
                sell_reason=SellReason.TIME_STOP,
                urgency="NEXT_OPEN",
                details={
                    "days_held": position.days_held,
                    "min_days": self.time_stop_min_days,
                    "max_days": self.time_stop_max_days,
                    "gain_pct": round(position.unrealized_pnl_pct, 1),
                    "threshold_pct": self.time_stop_min_gain_pct,
                    "reason": f"Dead money: {position.days_held} days held, only +{position.unrealized_pnl_pct:.1f}%"
                }
            ))

        # Sort by urgency
        urgency_order = {"IMMEDIATE": 0, "SAME_DAY": 1, "NEXT_OPEN": 2}
        triggers.sort(key=lambda t: urgency_order.get(t.urgency, 3))

        return triggers

    def apply_sell_trigger(
        self,
        position: Position,
        trigger: SellTrigger
    ) -> Dict[str, Any]:
        """
        Apply a sell trigger to update position state.

        Returns dict with action taken and new position state.
        """
        result = {
            "action": "",
            "shares_sold": 0,
            "shares_remaining": position.shares_remaining,
            "new_stop": position.current_stop,
            "position_closed": False
        }

        if trigger.sell_reason == SellReason.STOP_LOSS:
            # Full exit
            result["action"] = "FULL_EXIT_STOP_LOSS"
            result["shares_sold"] = position.shares_remaining
            position.shares_remaining = 0
            result["position_closed"] = True

        elif trigger.sell_reason == SellReason.PARTIAL_PROFIT:
            # Sell 50%, move stop to breakeven
            result["action"] = "PARTIAL_PROFIT"
            result["shares_sold"] = trigger.shares_to_sell
            position.shares_remaining -= trigger.shares_to_sell
            position.current_stop = trigger.details.get('new_stop_loss', position.entry_price)
            position.partial_sold = True
            position.breakeven_stop_activated = True
            result["shares_remaining"] = position.shares_remaining
            result["new_stop"] = position.current_stop

        elif trigger.sell_reason in [
            SellReason.TRAILING_STOP_10D, SellReason.TRAILING_STOP_21D,
            SellReason.CLIMAX_TOP, SellReason.TIME_STOP
        ]:
            # Full exit
            result["action"] = f"FULL_EXIT_{trigger.sell_reason.value}"
            result["shares_sold"] = position.shares_remaining
            position.shares_remaining = 0
            result["position_closed"] = True

        return result

    def get_sell_recommendations(
        self,
        position: Position,
        price_data: pd.DataFrame
    ) -> Dict[str, Any]:
        """
        Get comprehensive sell analysis for a position without executing.

        Returns all triggers, distances to triggers, and recommendations.
        """
        position.update_current_price(price_data['Close'].iloc[-1] if len(price_data) > 0 else position.current_price)

        triggers = self.check_all_sell_rules(position, price_data)

        analysis = {
            "ticker": position.ticker,
            "current_price": position.current_price,
            "entry_price": position.entry_price,
            "unrealized_pnl_pct": position.unrealized_pnl_pct,
            "days_held": position.days_held,
            "max_gain_pct": position.max_gain_pct,
            "current_stop": position.current_stop,
            "initial_stop": position.initial_stop,
            "partial_sold": position.partial_sold,
            "breakeven_activated": position.breakeven_stop_activated,
            "triggers": [],
            "distances": {},
            "recommendation": "HOLD"
        }

        # Calculate distances to each trigger
        if not position.partial_sold and position.shares_remaining > 0:
            initial_risk = position.entry_price - position.initial_stop
            profit_target_r = position.entry_price + (self.partial_profit_r_multiple * initial_risk)
            profit_target_pct = position.entry_price * (1 + self.partial_profit_pct / 100)

            analysis["distances"]["to_partial_profit_r"] = round(((profit_target_r - position.current_price) / position.current_price) * 100, 2)
            analysis["distances"]["to_partial_profit_pct"] = round(((profit_target_pct - position.current_price) / position.current_price) * 100, 2)
            analysis["distances"]["to_stop_loss"] = round(((position.current_price - position.current_stop) / position.current_price) * 100, 2)

        # Trailing EMA distance
        if len(price_data) >= self.trailing_standard_ema_span:
            ema_fast = price_data['Close'].ewm(span=self.trailing_fast_ema_span, adjust=False).mean().iloc[-1]
            ema_standard = price_data['Close'].ewm(span=self.trailing_standard_ema_span, adjust=False).mean().iloc[-1]

            if position.max_gain_pct >= self.trailing_fast_gain_threshold:
                trailing_ema = ema_fast
            else:
                trailing_ema = ema_standard

            analysis["distances"]["to_trailing_ema"] = round(((position.current_price - trailing_ema) / position.current_price) * 100, 2)
            analysis["trailing_ema"] = round(trailing_ema, 2)

        # Time stop distance
        if position.days_held < self.time_stop_min_days:
            analysis["distances"]["days_to_time_stop"] = self.time_stop_min_days - position.days_held

        # Process active triggers
        for trigger in triggers:
            trigger_info = {
                "type": trigger.trigger_type.value,
                "reason": trigger.sell_reason.value,
                "urgency": trigger.urgency,
                "trigger_price": trigger.trigger_price,
                "shares_to_sell": trigger.shares_to_sell,
                "details": trigger.details
            }
            analysis["triggers"].append(trigger_info)

        # Determine recommendation
        if any(t.sell_reason == SellReason.STOP_LOSS for t in triggers):
            analysis["recommendation"] = "SELL_IMMEDIATE"
        elif any(t.sell_reason == SellReason.PARTIAL_PROFIT for t in triggers):
            analysis["recommendation"] = "SELL_PARTIAL"
        elif any(t.sell_reason in [SellReason.TRAILING_STOP_10D, SellReason.TRAILING_STOP_21D, SellReason.CLIMAX_TOP] for t in triggers):
            analysis["recommendation"] = "SELL_NOW"
        elif any(t.sell_reason == SellReason.TIME_STOP for t in triggers):
            analysis["recommendation"] = "SELL_NEXT_OPEN"
        elif position.unrealized_pnl_pct >= 20 and not position.partial_sold:
            analysis["recommendation"] = "WATCH_PARTIAL_PROFIT"
        elif position.unrealized_pnl_pct <= -5:
            analysis["recommendation"] = "WATCH_STOP_LOSS"
        else:
            analysis["recommendation"] = "HOLD"

        return analysis

    def format_sell_analysis(self, analysis: Dict) -> str:
        """Format sell analysis for display/ntfy"""
        lines = [
            f"\n{'='*60}",
            f"SELL ANALYSIS: {analysis['ticker']} | {analysis['recommendation']}",
            f"{'='*60}",
            f"Current: ${analysis['current_price']:.2f} | Entry: ${analysis['entry_price']:.2f}",
            f"P&L: {analysis['unrealized_pnl_pct']:+.1f}% | Days: {analysis['days_held']} | Max Gain: {analysis['max_gain_pct']:.1f}%",
            f"Stop: ${analysis['current_stop']:.2f} (Initial: ${analysis['initial_stop']:.2f})",
        ]

        if analysis.get('distances'):
            lines.append("\nDistances to Triggers:")
            for key, val in analysis['distances'].items():
                if isinstance(val, (int, float)):
                    lines.append(f"  {key}: {val:+.1f}%")

        if analysis.get('trailing_ema'):
            lines.append(f"  Trailing EMA: ${analysis['trailing_ema']:.2f} ({analysis['distances'].get('to_trailing_ema', 0):+.1f}%)")

        if analysis['triggers']:
            lines.append("\nACTIVE TRIGGERS:")
            for trigger in analysis['triggers']:
                lines.append(f"  🚨 {trigger['reason']} - {trigger['urgency']} - ${trigger['trigger_price']:.2f} x {trigger['shares_to_sell']} shares")
        else:
            lines.append("\nNo active sell triggers")

        return "\n".join(lines)


# ==============================================================================
# STANDALONE FUNCTIONS
# ==============================================================================

def create_sell_engine_from_config(config: Dict) -> SellEngine:
    """Factory function to create SellEngine from config dict"""
    return SellEngine(
        stop_loss_method=config.get('stop_loss_method', 'vcp_low_or_93'),
        partial_profit_r_multiple=config.get('partial_profit_r_multiple', 2.5),
        partial_profit_pct=config.get('partial_profit_pct', 20.0),
        partial_profit_sell_pct=config.get('partial_profit_sell_pct', 50.0),
        trailing_gain_threshold=config.get('trailing_gain_threshold', 10.0),
        trailing_fast_gain_threshold=config.get('trailing_fast_gain_threshold', 25.0),
        trailing_fast_ema_span=config.get('trailing_fast_ema_span', 10),
        trailing_standard_ema_span=config.get('trailing_standard_ema_span', 21),
        climax_surge_pct=config.get('climax_surge_pct', 25.0),
        climax_max_days=config.get('climax_max_days', 10),
        climax_volume_threshold=config.get('climax_volume_threshold', 3.0),
        distribution_range_pct=config.get('distribution_range_pct', 3.0),
        distribution_close_position=config.get('distribution_close_position', 0.2),
        distribution_volume_ratio=config.get('distribution_volume_ratio', 1.5),
        time_stop_min_days=config.get('time_stop_min_days', 15),
        time_stop_max_days=config.get('time_stop_max_days', 20),
        time_stop_min_gain_pct=config.get('time_stop_min_gain_pct', 5.0)
    )


def quick_sell_check(
    ticker: str,
    current_price: float,
    entry_price: float,
    initial_stop: float,
    current_stop: float,
    entry_date: datetime,
    highest_price: float,
    shares_remaining: int,
    partial_sold: bool,
    price_data: pd.DataFrame,
    config: Dict = None
) -> List[SellTrigger]:
    """
    Quick one-off sell check without full engine/state management.

    Useful for external integrations or testing.
    """
    engine = create_sell_engine_from_config(config or {})

    position = Position(
        ticker=ticker,
        entry_price=entry_price,
        entry_date=entry_date,
        shares=shares_remaining,
        initial_stop=initial_stop,
        current_stop=current_stop,
        highest_price_since_entry=highest_price,
        shares_remaining=shares_remaining,
        partial_sold=partial_sold,
        risk_per_share=entry_price - initial_stop,
        max_risk_dollars=(entry_price - initial_stop) * shares_remaining,
        account_equity_at_entry=entry_price * shares_remaining  # Approximation
    )

    return engine.check_all_sell_rules(position, price_data)