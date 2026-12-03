"""Market breadth updater worker."""

import logging
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from core.database import get_db_context
from models.sql import MarketBreadth, Stock, PriceHistory

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def update_market_breadth():
    """Update daily market breadth snapshot."""
    async with get_db_context() as db:
        try:
            # Get all active stocks
            stocks_result = await db.execute(
                select(Stock).where(Stock.is_active == True)
            )
            stocks = stocks_result.scalars().all()

            if not stocks:
                logger.warning("No stocks in database for breadth calculation")
                return

            today = datetime.utcnow().date()

            # Check if breadth already exists for today
            existing = await db.execute(
                select(MarketBreadth).where(MarketBreadth.date == today)
            )
            if existing.scalar_one_or_none():
                logger.info(f"Market breadth already exists for {today}")
                return

            # Get latest close price for each stock
            advancers = 0
            decliners = 0
            unchanged = 0
            new_highs_52w = 0
            new_lows_52w = 0
            stocks_above_sma20 = 0
            stocks_above_sma50 = 0
            stocks_above_sma200 = 0
            phase2_count = 0
            phase3_count = 0
            total_volume = 0
            total_volume_up = 0
            total_volume_down = 0

            for stock in stocks:
                # Get latest price
                price_result = await db.execute(
                    select(PriceHistory)
                    .where(PriceHistory.stock_id == stock.id)
                    .order_by(PriceHistory.date.desc())
                    .limit(2)
                )
                prices = price_result.scalars().all()

                if len(prices) < 2:
                    continue

                latest = prices[0]
                previous = prices[1]

                # Count advancers/decliners
                if latest.close and previous.close:
                    if latest.close > previous.close:
                        advancers += 1
                        total_volume_up += latest.volume or 0
                    elif latest.close < previous.close:
                        decliners += 1
                        total_volume_down += latest.volume or 0
                    else:
                        unchanged += 1

                    total_volume += latest.volume or 0

                    # Check 52-week high/low (simplified - using last 252 days)
                    high_result = await db.execute(
                        select(PriceHistory.high)
                        .where(PriceHistory.stock_id == stock.id)
                        .order_by(PriceHistory.date.desc())
                        .limit(252)
                    )
                    highs = [float(h) for h in high_result.scalars().all() if h]

                    low_result = await db.execute(
                        select(PriceHistory.low)
                        .where(PriceHistory.stock_id == stock.id)
                        .order_by(PriceHistory.date.desc())
                        .limit(252)
                    )
                    lows = [float(l) for l in low_result.scalars().all() if l]

                    if highs and latest.close >= max(highs) * 0.99:
                        new_highs_52w += 1
                    if lows and latest.close <= min(lows) * 1.01:
                        new_lows_52w += 1

                # SMA checks (simplified - would need SMA values from phase indicators)
                # For now, use close vs recent average as proxy
                if len(prices) >= 20:
                    recent_closes = [float(p.close) for p in prices[:20] if p.close]
                    if recent_closes:
                        sma20 = sum(recent_closes) / len(recent_closes)
                        if latest.close and latest.close > sma20:
                            stocks_above_sma20 += 1

                if len(prices) >= 50:
                    recent_closes = [float(p.close) for p in prices[:50] if p.close]
                    if recent_closes:
                        sma50 = sum(recent_closes) / len(recent_closes)
                        if latest.close and latest.close > sma50:
                            stocks_above_sma50 += 1

                if len(prices) >= 200:
                    recent_closes = [float(p.close) for p in prices[:200] if p.close]
                    if recent_closes:
                        sma200 = sum(recent_closes) / len(recent_closes)
                        if latest.close and latest.close > sma200:
                            stocks_above_sma200 += 1

            total_stocks = advancers + decliners + unchanged
            phase2_pct = (phase2_count / total_stocks * 100) if total_stocks > 0 else 0
            phase3_pct = (phase3_count / total_stocks * 100) if total_stocks > 0 else 0
            uptrend_ratio = (stocks_above_sma200 / total_stocks * 100) if total_stocks > 0 else 0

            breadth = MarketBreadth(
                date=today,
                spy_close=None,  # Would need SPY price
                spy_change_pct=None,
                advancers=advancers,
                decliners=decliners,
                unchanged=unchanged,
                new_highs_52w=new_highs_52w,
                new_lows_52w=new_lows_52w,
                volume_total=total_volume,
                volume_up=total_volume_up,
                volume_down=total_volume_down,
                stocks_above_sma20=stocks_above_sma20,
                stocks_above_sma50=stocks_above_sma50,
                stocks_above_sma200=stocks_above_sma200,
                phase2_pct=round(phase2_pct, 2),
                phase3_pct=round(phase3_pct, 2),
                uptrend_ratio=round(uptrend_ratio, 2),
            )
            db.add(breadth)
            await db.commit()

            logger.info(f"Market breadth updated for {today}: {advancers} up, {decliners} down, {phase2_pct:.1f}% Phase 2")

        except Exception as e:
            logger.error(f"Error updating market breadth: {e}", exc_info=True)