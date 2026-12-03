"""Signal outcome tracker - updates MFE/MAE for open signals."""

import logging
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select, update, desc
from core.database import get_db_context
from models.sql import Signal, PriceHistory, Stock

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def update_signal_outcomes():
    """Update MFE/MAE for all open signals based on current price data."""
    async with get_db_context() as db:
        # Get all open signals
        result = await db.execute(
            select(Signal).where(Signal.status == 'open')
        )
        signals = result.scalars().all()

        if not signals:
            logger.info("No open signals to update")
            return

        logger.info(f"Updating outcomes for {len(signals)} open signals")

        for signal in signals:
            try:
                # Get price data since signal date
                price_result = await db.execute(
                    select(PriceHistory)
                    .where(
                        PriceHistory.stock_id == signal.stock_id,
                        PriceHistory.date >= signal.signal_date,
                    )
                    .order_by(PriceHistory.date)
                )
                prices = price_result.scalars().all()

                if not prices:
                    continue

                entry_price = signal.entry_price
                if not entry_price or entry_price <= 0:
                    continue

                # Calculate MFE and MAE
                highs = [float(p.high) for p in prices if p.high]
                lows = [float(p.low) for p in prices if p.low]
                closes = [float(p.close) for p in prices if p.close]

                if not highs or not lows:
                    continue

                max_high = max(highs)
                min_low = min(lows)
                latest_close = closes[-1] if closes else 0

                if signal.signal_type == 'buy':
                    mfe_pct = (max_high - entry_price) / entry_price * 100
                    mae_pct = (min_low - entry_price) / entry_price * 100
                    return_pct = (latest_close - entry_price) / entry_price * 100
                else:  # sell
                    mfe_pct = (entry_price - min_low) / entry_price * 100
                    mae_pct = (entry_price - max_high) / entry_price * 100
                    return_pct = (entry_price - latest_close) / entry_price * 100

                # Check if stop or target hit
                exit_reason = None
                if signal.stop_loss and signal.signal_type == 'buy' and min_low <= float(signal.stop_loss):
                    exit_reason = 'stop'
                elif signal.target_price and signal.signal_type == 'buy' and max_high >= float(signal.target_price):
                    exit_reason = 'target'
                elif signal.stop_loss and signal.signal_type == 'sell' and max_high >= float(signal.stop_loss):
                    exit_reason = 'stop'
                elif signal.target_price and signal.signal_type == 'sell' and min_low <= float(signal.target_price):
                    exit_reason = 'target'

                # Update signal
                await db.execute(
                    update(Signal)
                    .where(Signal.id == signal.id)
                    .values(
                        max_favorable_pct=round(mfe_pct, 4),
                        max_adverse_pct=round(mae_pct, 4),
                        return_pct=round(return_pct, 4),
                        exit_reason=exit_reason,
                        status='closed' if exit_reason else 'open',
                        exit_date=datetime.utcnow().date() if exit_reason else None,
                    )
                )

            except Exception as e:
                logger.error(f"Error updating signal {signal.id}: {e}")

        await db.commit()
        logger.info("Signal outcomes updated")