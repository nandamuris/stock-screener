"""
Execution Engine Main Entry Point

This module runs the Execution Engine as a standalone service that:
1. Processes signals through the mechanical trading pipeline
2. Monitors open positions for sell triggers
3. Manages portfolio exposure and heat
4. Sends real-time alerts via ntfy/WebSocket
"""

import os
import sys
import asyncio
import signal
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

# Add src to path
sys.path.insert(0, str(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from .execution_engine import ExecutionEngine, create_execution_engine_from_config
from .sell_engine import SellEngine

import redis.asyncio as redis
import yfinance as yf
import pandas as pd
import numpy as np

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class ExecutionService:
    """
    Main execution service that runs the mechanical trading engine.
    """

    def __init__(self):
        self.running = False
        self.engine = None
        self.redis_client = None
        self.last_scan_time = None
        self.scan_interval = int(os.getenv("EXECUTION_INTERVAL_SECONDS", "60"))
        self.execution_mode = os.getenv("EXECUTION_MODE", "LIVE")  # LIVE, PAPER, BACKTEST

        # Configuration from environment
        self.config = {
            'account_equity': float(os.getenv("ACCOUNT_EQUITY", "100000")),
            'max_positions': int(os.getenv("MAX_POSITIONS", "8")),
            'max_portfolio_heat_pct': float(os.getenv("PORTFOLIO_HEAT_CAP", "4.5")),
            'risk_per_trade_pct': float(os.getenv("RISK_PER_TRADE", "0.75")),
            'max_position_size_pct': float(os.getenv("MAX_POSITION_SIZE", "25.0")),
            'max_chase_pct': float(os.getenv("MAX_CHASE_PCT", "3.0")),
            'volume_pace_threshold': float(os.getenv("VOLUME_PACE_THRESHOLD", "1.4")),
            'db_path': os.getenv("EXECUTION_DB_PATH", "./data/execution_engine.db"),
        }

        # Kill switches
        self.kill_switch_spy_50sma = os.getenv("KILL_SWITCH_SPY_50SMA", "true").lower() == "true"
        self.kill_switch_qqq_50sma = os.getenv("KILL_SWITCH_QQQ_50SMA", "true").lower() == "true"
        self.kill_switch_earnings_days = int(os.getenv("KILL_SWITCH_EARNINGS_DAYS", "7"))

    async def initialize(self):
        """Initialize the execution service."""
        logger.info(f"Initializing Execution Service in {self.execution_mode} mode...")

        # Initialize engine
        self.engine = create_execution_engine_from_config(self.config)
        logger.info(f"ExecutionEngine initialized with equity=${self.config['account_equity']:,.0f}")

        # Initialize Redis for pub/sub
        redis_url = os.getenv("REDIS_URL", "redis://redis:6379")
        self.redis_client = redis.from_url(redis_url, decode_responses=True)

        # Test Redis connection
        try:
            await self.redis_client.ping()
            logger.info("Redis connection established")
        except Exception as e:
            logger.warning(f"Redis connection failed: {e}")

        # Load initial signals from latest scan
        await self.load_latest_signals()

        self.running = True
        logger.info("Execution Service initialized successfully")

    async def load_latest_signals(self):
        """Load latest scan signals from database or cache."""
        # In production, this would load from PostgreSQL
        # For now, we'll use cached scan data if available
        pass

    async def fetch_market_data(self, tickers: List[str]) -> Dict[str, pd.DataFrame]:
        """Fetch current price data for tickers."""
        price_data = {}

        for ticker in tickers:
            try:
                stock = yf.Ticker(ticker)
                hist = stock.history(period="3mo", interval="1d", auto_adjust=True)
                if not hist.empty:
                    price_data[ticker] = hist
            except Exception as e:
                logger.warning(f"Failed to fetch {ticker}: {e}")

        return price_data

    async def check_kill_switches(self) -> Tuple[bool, str]:
        """Check all kill switch conditions."""
        try:
            # SPY 50 SMA check
            if self.kill_switch_spy_50sma:
                spy = yf.Ticker("SPY")
                spy_hist = spy.history(period="3mo", interval="1d", auto_adjust=True)
                if len(spy_hist) >= 50:
                    spy_close = spy_hist['Close'].iloc[-1]
                    spy_sma_50 = spy_hist['Close'].rolling(50).mean().iloc[-1]
                    if spy_close < spy_sma_50:
                        return True, f"SPY (${spy_close:.2f}) below 50 SMA (${spy_sma_50:.2f})"

            # QQQ 50 SMA check
            if self.kill_switch_qqq_50sma:
                qqq = yf.Ticker("QQQ")
                qqq_hist = qqq.history(period="3mo", interval="1d", auto_adjust=True)
                if len(qqq_hist) >= 50:
                    qqq_close = qqq_hist['Close'].iloc[-1]
                    qqq_sma_50 = qqq_hist['Close'].rolling(50).mean().iloc[-1]
                    if qqq_close < qqq_sma_50:
                        return True, f"QQQ (${qqq_close:.2f}) below 50 SMA (${qqq_sma_50:.2f})"

            return False, ""
        except Exception as e:
            logger.error(f"Kill switch check failed: {e}")
            return False, ""

    async def process_execution_cycle(self):
        """Run one complete execution cycle."""
        logger.info("Starting execution cycle...")

        # 1. Check kill switches
        kill_active, kill_reason = await self.check_kill_switches()
        if kill_active:
            logger.warning(f"KILL SWITCH ACTIVE: {kill_reason}")
            # Could publish to Redis for dashboard
            if self.redis_client:
                await self.redis_client.publish("execution:kill_switch", f"KILL_SWITCH: {kill_reason}")
            return

        # 2. Get current open positions
        open_tickers = list(self.engine.open_positions.keys())

        # 3. Get signals from latest scan (from database or cache)
        # In production, fetch from PostgreSQL signals table
        signals = await self.get_current_signals()

        # 4. Fetch price data for all relevant tickers
        all_tickers = list(set(open_tickers + [s['ticker'] for s in signals if s.get('is_buy')]))
        price_data_dict = await self.fetch_market_data(all_tickers)

        # 5. Get SPY/QQQ for benchmark and kill switches
        spy_data = price_data_dict.get("SPY")
        qqq_data = price_data_dict.get("QQQ")

        # 6. Process through execution engine
        exec_signals = self.engine.process_signals(
            signals=signals,
            price_data_dict=price_data_dict,
            spy_data=spy_data,
            qqq_data=qqq_data,
            earnings_calendar={},  # TODO: integrate earnings calendar
            intraday_prices=None,  # For LIVE mode, would come from Polygon/Alpaca
            intraday_volumes=None,
            time_of_day=datetime.now().strftime("%H:%M")
        )

        # 7. Handle execution signals
        for exec_sig in exec_signals:
            await self.handle_execution_signal(exec_sig)

        # 8. Update portfolio snapshot in Redis
        await self.publish_portfolio_snapshot()

        logger.info(f"Execution cycle complete. Processed {len(exec_signals)} signals.")

    async def get_current_signals(self) -> List[Dict]:
        """Get current buy/sell signals from database or cache."""
        # TODO: Implement database fetch from PostgreSQL
        # For now, return empty list - would be populated by scheduler scan
        return []

    async def handle_execution_signal(self, exec_sig):
        """Handle a single execution signal."""
        if exec_sig.signal_type == "BUY_NOW":
            logger.info(f"EXECUTE BUY: {exec_sig.buy_trigger.ticker} @ ${exec_sig.buy_trigger.current_price:.2f}")
            # In LIVE mode: submit order to broker (Alpaca/IB)
            # In PAPER mode: log and track
            if self.redis_client:
                await self.redis_client.publish("execution:buy", exec_sig.formatted_alert)

        elif exec_sig.signal_type == "SELL_NOW":
            for sell_trigger in exec_sig.sell_triggers:
                logger.info(f"EXECUTE SELL: {sell_trigger.ticker} @ ${sell_trigger.trigger_price:.2f} ({sell_trigger.sell_reason.value})")
                if self.redis_client:
                    await self.redis_client.publish("execution:sell", exec_sig.formatted_alert)

        elif exec_sig.signal_type == "WATCH":
            logger.debug(f"WATCH: {exec_sig.buy_trigger.ticker} awaiting trigger")

    async def publish_portfolio_snapshot(self):
        """Publish current portfolio state to Redis."""
        if not self.redis_client:
            return

        try:
            summary = self.engine.get_portfolio_summary()
            import json
            await self.redis_client.set("execution:portfolio_snapshot", json.dumps(summary, default=str))
            await self.redis_client.publish("execution:portfolio_update", json.dumps(summary, default=str))
        except Exception as e:
            logger.error(f"Failed to publish portfolio snapshot: {e}")

    async def run(self):
        """Main service loop."""
        logger.info(f"Starting Execution Service main loop (interval: {self.scan_interval}s)")

        while self.running:
            try:
                cycle_start = datetime.now()

                await self.process_execution_cycle()

                cycle_duration = (datetime.now() - cycle_start).total_seconds()
                sleep_time = max(0, self.scan_interval - cycle_duration)

                logger.info(f"Cycle completed in {cycle_duration:.1f}s, sleeping {sleep_time:.1f}s")
                await asyncio.sleep(sleep_time)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Execution cycle error: {e}", exc_info=True)
                await asyncio.sleep(5)  # Brief pause before retry

    async def shutdown(self):
        """Graceful shutdown."""
        logger.info("Shutting down Execution Service...")
        self.running = False

        if self.redis_client:
            await self.redis_client.close()


async def main():
    """Main entry point."""
    service = ExecutionService()

    # Setup signal handlers
    loop = asyncio.get_running_loop()

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, lambda: asyncio.create_task(service.shutdown()))

    try:
        await service.initialize()
        await service.run()
    except Exception as e:
        logger.error(f"Service error: {e}", exc_info=True)
        sys.exit(1)
    finally:
        service.shutdown()


if __name__ == "__main__":
    asyncio.run(main())