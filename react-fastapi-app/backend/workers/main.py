"""Background worker main entry point.

Runs multiple parallel workers that:
1. Scan stocks from the queue
2. Update signal outcomes daily
3. Fetch market breadth data
4. Push ntfy notifications for high-conviction signals
"""

import asyncio
import logging
import signal
import sys
from typing import List

from core.config import settings, get_screening_tickers
from core.database import get_db_context, close_db
from workers.scanner import scan_ticker_batch
from workers.signal_outcomes import update_signal_outcomes
from workers.market_breadth import update_market_breadth

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Shutdown event
shutdown_event = asyncio.Event()


def handle_shutdown(signum, frame):
    """Handle shutdown signals gracefully."""
    logger.info(f"Received signal {signum}, shutting down...")
    shutdown_event.set()


async def worker_loop(worker_id: int, tickers: List[str]):
    """Main loop for a single worker."""
    logger.info(f"Worker {worker_id} started with {len(tickers)} tickers")

    while not shutdown_event.is_set():
        try:
            # Scan this worker's assigned tickers
            await scan_ticker_batch(worker_id, tickers)

            # Wait before next scan cycle
            scan_interval = settings.SCAN_INTERVAL_MINUTES * 60
            logger.info(f"Worker {worker_id} scan complete. Next scan in {scan_interval // 60} minutes")

            # Sleep in small chunks to respond to shutdown
            elapsed = 0
            while elapsed < scan_interval and not shutdown_event.is_set():
                await asyncio.sleep(min(30, scan_interval - elapsed))
                elapsed += 30

        except Exception as e:
            logger.error(f"Worker {worker_id} error: {e}", exc_info=True)
            await asyncio.sleep(60)  # Wait before retry

    logger.info(f"Worker {worker_id} stopped")


async def outcomes_worker():
    """Dedicated worker for updating signal outcomes (MFE/MAE)."""
    logger.info("Signal outcomes worker started")

    while not shutdown_event.is_set():
        try:
            await update_signal_outcomes()
            # Run every hour during market hours
            await asyncio.sleep(3600)
        except Exception as e:
            logger.error(f"Outcomes worker error: {e}", exc_info=True)
            await asyncio.sleep(300)


async def breadth_worker():
    """Dedicated worker for updating market breadth data."""
    logger.info("Market breadth worker started")

    while not shutdown_event.is_set():
        try:
            await update_market_breadth()
            # Run every 15 minutes during market hours
            await asyncio.sleep(900)
        except Exception as e:
            logger.error(f"Breadth worker error: {e}", exc_info=True)
            await asyncio.sleep(300)


async def main():
    """Main entry point for workers."""
    logger.info("Starting Stock Screener Workers...")

    # Register signal handlers
    loop = asyncio.get_event_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, handle_shutdown, sig, None)

    # Split tickers across workers
    tickers = get_screening_tickers()
    worker_count = min(settings.WORKER_COUNT, len(tickers))

    if worker_count == 0:
        logger.error("No tickers configured! Set SCREENING_TICKERS in .env")
        return

    # Distribute tickers round-robin
    worker_tickers = [[] for _ in range(worker_count)]
    for i, ticker in enumerate(tickers):
        worker_tickers[i % worker_count].append(ticker)

    logger.info(f"Distributed {len(tickers)} tickers across {worker_count} workers")

    # Start all workers concurrently
    tasks = []

    # Scanner workers
    for i in range(worker_count):
        tasks.append(asyncio.create_task(worker_loop(i, worker_tickers[i])))

    # Outcomes worker
    tasks.append(asyncio.create_task(outcomes_worker()))

    # Breadth worker
    tasks.append(asyncio.create_task(breadth_worker()))

    # Wait for shutdown
    try:
        await shutdown_event.wait()
    except asyncio.CancelledError:
        pass

    # Cancel all tasks
    logger.info("Cancelling all worker tasks...")
    for task in tasks:
        task.cancel()

    # Wait for tasks to finish
    await asyncio.gather(*tasks, return_exceptions=True)

    # Close database
    await close_db()
    logger.info("All workers stopped")


if __name__ == "__main__":
    asyncio.run(main())