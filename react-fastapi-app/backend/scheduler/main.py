"""Scheduler - runs scheduled jobs (daily scan, signal outcomes, etc.).

Uses APScheduler with cron triggers.
- Daily scan at 6:30 AM weekdays (before market open)
- Signal outcome updates every hour
- Market breadth updates every 15 minutes
"""

import asyncio
import logging
from datetime import datetime
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from core.config import settings
from core.database import close_db
from workers.scanner import scan_ticker_batch
from workers.signal_outcomes import update_signal_outcomes
from workers.market_breadth import update_market_breadth
from workers.notifier import ntfy_notifier

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


async def daily_scan_job():
    """Run the daily scan for all configured tickers."""
    from core.config import get_screening_tickers
    from core.database import get_db_context
    from workers.scanner import _save_price_history, _save_fundamentals, _persist_signal
    from sqlalchemy import select
    from models.sql import Stock, Signal, PriceHistory, Fundamental
    from nandamuri_shared.screening.signal_engine import score_buy_signal, score_sell_signal
    from nandamuri_shared.data.fetcher import YahooFinanceFetcher
    from nandamuri_shared.data.fundamentals_fetcher import (
        fetch_quarterly_financials,
        analyze_fundamentals_for_signal
    )
    from nandamuri_shared.screening.phase_indicators import (
        classify_phase,
        calculate_relative_strength
    )
    from nandamuri_shared.data.earnings_filter import earnings_filter
    from nandamuri_shared.trading.paper_trading import paper_tracker

    logger.info("=" * 60)
    logger.info("DAILY SCAN STARTED")
    logger.info(f"Time: {datetime.utcnow().isoformat()}")
    logger.info("=" * 60)

    tickers = get_screening_tickers()
    fetcher = YahooFinanceFetcher()

    strong_buys = []
    critical_sells = []
    all_buys = []
    all_sells = []

    async with get_db_context() as db:
        for ticker in tickers:
            try:
                logger.info(f"Scanning {ticker}...")

                # Fetch price data
                price_data = fetcher.fetch_price_history(ticker, period='2y')
                if price_data.empty or len(price_data) < 200:
                    logger.warning(f"{ticker}: Insufficient data")
                    continue

                current_price = float(price_data['Close'].iloc[-1])

                # Get or create stock
                result = await db.execute(
                    select(Stock).where(Stock.ticker == ticker.upper())
                )
                stock = result.scalar_one_or_none()
                if not stock:
                    stock = Stock(ticker=ticker.upper())
                    db.add(stock)
                    await db.flush()

                # Save price history
                await _save_price_history(db, stock.id, price_data)

                # Classify phase
                phase_info = classify_phase(price_data, current_price)
                phase = phase_info.get('phase', 1)

                # Calculate RS
                rs_series = calculate_relative_strength(
                    price_data['Close'],
                    price_data['Close'],
                    period=63
                )

                # Fetch fundamentals for Phase 1/2
                fundamentals = None
                if phase in [1, 2]:
                    quarterly_data = fetch_quarterly_financials(ticker)
                    fundamentals = analyze_fundamentals_for_signal(quarterly_data)
                    await _save_fundamentals(db, stock.id, quarterly_data)

                # Earnings blackout check before scoring
                earnings_result = earnings_filter.is_in_blackout_window(ticker)
                if earnings_result['in_blackout']:
                    logger.info(f"{ticker}: Skipped - {earnings_result['reason']}")
                    await db.commit()
                    continue

                # Score buy signal
                if phase == 2:
                    buy_signal = score_buy_signal(
                        ticker=ticker,
                        price_data=price_data,
                        current_price=current_price,
                        phase_info=phase_info,
                        rs_series=rs_series,
                        fundamentals=fundamentals,
                        check_earnings=False,  # Already checked above
                    )

                    if buy_signal.get('is_buy'):
                        await _persist_signal(
                            db, stock, buy_signal, phase_info, price_data, fundamentals
                        )
                        all_buys.append({
                            'ticker': ticker,
                            'score': buy_signal.get('score', 0),
                            'price': current_price,
                        })

                        # High conviction buy (score >= 85)
                        score = buy_signal.get('score', 0)
                        if score >= 85:
                            strong_buys.append({
                                'ticker': ticker,
                                'score': score,
                                'price': current_price,
                                'stop_loss': buy_signal.get('stop_loss', 0),
                                'target': buy_signal.get('details', {}).get('reward_target', current_price * 1.3),
                                'reason': buy_signal.get('reasons', ['Technical breakout'])[0] if buy_signal.get('reasons') else 'Technical breakout',
                                'phase': phase,
                                'details': buy_signal.get('details', {}),
                            })

                # Score sell signal
                elif phase in [3, 4]:
                    sell_signal = score_sell_signal(
                        ticker=ticker,
                        price_data=price_data,
                        current_price=current_price,
                        phase_info=phase_info,
                        rs_series=rs_series,
                        check_earnings=False,  # Already checked above
                    )

                    if sell_signal.get('is_sell'):
                        await _persist_signal(
                            db, stock, sell_signal, phase_info, price_data, fundamentals
                        )
                        all_sells.append({
                            'ticker': ticker,
                            'score': sell_signal.get('score', 0),
                            'price': current_price,
                        })

                        # High conviction sell (score >= 80)
                        score = sell_signal.get('score', 0)
                        severity = sell_signal.get('severity', 'low')
                        if score >= 80 and severity in ['critical', 'high']:
                            critical_sells.append({
                                'ticker': ticker,
                                'score': score,
                                'price': current_price,
                                'breakdown_level': sell_signal.get('breakdown_level', 0),
                                'severity': severity,
                                'reason': sell_signal.get('reasons', ['Breakdown'])[0] if sell_signal.get('reasons') else 'Breakdown',
                                'phase': phase,
                                'details': sell_signal.get('details', {}),
                            })

                await db.commit()

            except Exception as e:
                logger.error(f"Error scanning {ticker}: {e}", exc_info=True)
                await db.rollback()

    # Auto-close open paper trades if stop loss or target hit
    logger.info("Checking open paper trades for auto-close...")
    try:
        open_before = len([t for t in paper_tracker.trades if t.status == 'open'])
        # Auto-close using current prices from the scan
        close_results = paper_tracker.auto_close_open_trades(
            current_prices={b['ticker']: b['price'] for b in all_buys + all_sells}
        )
        open_after = len([t for t in paper_tracker.trades if t.status == 'open'])
        auto_closed = open_before - open_after
        if auto_closed > 0:
            logger.info(f"AUTO-CLOSED {auto_closed} paper trades (stop loss or target hit)")
            for cr in close_results:
                logger.info(
                    f"  {cr['ticker']} {cr['exit_type']} @ ${cr['exit_price']:.2f} "
                    f"P&L: ${cr['pnl_dollar']:.2f} ({cr['pnl_pct']:.2f}%)"
                )
    except Exception as e:
        logger.error(f"Error auto-closing paper trades: {e}")

    # Send ntfy notifications for high conviction signals
    logger.info("Sending ntfy notifications...")

    for buy in strong_buys[:5]:  # Max 5 immediate
        details = buy.get('details', {})
        await asyncio.to_thread(
            ntfy_notifier.send_buy_signal,
            ticker=buy['ticker'],
            price=buy['price'],
            stop_loss=buy['stop_loss'],
            target=buy['target'],
            score=buy['score'],
            reason=buy['reason'],
            phase=buy['phase'],
            extra_details={
                'rs_slope': details.get('rs_slope'),
                'volume_ratio': details.get('volume_ratio'),
            }
        )

    for sell in critical_sells[:3]:  # Max 3 immediate
        details = sell.get('details', {})
        await asyncio.to_thread(
            ntfy_notifier.send_sell_signal,
            ticker=sell['ticker'],
            price=sell['price'],
            breakdown_level=sell['breakdown_level'],
            score=sell['score'],
            severity=sell['severity'],
            reason=sell['reason'],
            phase=sell['phase'],
            extra_details={
                'rs_slope': details.get('rs_slope'),
                'volume_ratio': details.get('volume_ratio'),
            }
        )

    # Send daily summary
    if all_buys or all_sells:
        await asyncio.to_thread(
            ntfy_notifier.send_daily_summary,
            buy_count=len(all_buys),
            sell_count=len(all_sells),
            top_buys=all_buys[:10],
            top_sells=all_sells[:5],
            spy_trend="Unknown",  # Would come from SPY analysis
            market_breadth={'phase2_pct': 0},  # Would come from breadth worker
        )

    logger.info("=" * 60)
    logger.info(f"DAILY SCAN COMPLETE - Buys: {len(all_buys)}, Sells: {len(all_sells)}")
    logger.info(f"Strong buys: {len(strong_buys)}, Critical sells: {len(critical_sells)}")
    logger.info("=" * 60)


async def signal_outcomes_job():
    """Update signal outcomes (MFE/MAE)."""
    logger.info("Running signal outcomes update...")
    await update_signal_outcomes()


async def market_breadth_job():
    """Update market breadth data."""
    logger.info("Running market breadth update...")
    await update_market_breadth()


async def main():
    """Main scheduler entry point."""
    logger.info("Starting Stock Screener Scheduler...")

    # Schedule jobs
    # Daily scan: 6:30 AM weekdays (Mon-Fri)
    scheduler.add_job(
        daily_scan_job,
        CronTrigger(hour=6, minute=30, day_of_week='mon-fri'),
        id='daily_scan',
        replace_existing=True,
    )

    # Signal outcomes: every hour
    scheduler.add_job(
        signal_outcomes_job,
        CronTrigger(minute=0),
        id='signal_outcomes',
        replace_existing=True,
    )

    # Market breadth: every 15 minutes
    scheduler.add_job(
        market_breadth_job,
        CronTrigger(minute='*/15'),
        id='market_breadth',
        replace_existing=True,
    )

    # Print scheduled jobs
    for job in scheduler.get_jobs():
        logger.info(f"Scheduled: {job.id} -> {job.trigger}")

    # Start scheduler
    scheduler.start()
    logger.info("Scheduler started. Press Ctrl+C to stop.")

    try:
        # Keep running
        while True:
            await asyncio.sleep(60)
    except (KeyboardInterrupt, SystemExit):
        logger.info("Shutting down scheduler...")
        scheduler.shutdown()
        await close_db()
        logger.info("Scheduler stopped")


if __name__ == "__main__":
    asyncio.run(main())