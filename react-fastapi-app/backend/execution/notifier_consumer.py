"""Redis-to-ntfy Consumer for Execution Engine Alerts.

Subscribes to Redis pub/sub channels from the Execution Engine and forwards
formatted alerts to ntfy.sh for mobile push notifications.

Channels:
- execution:buy      → BUY_NOW signals (pivot breakout + volume pace + kill switch clear)
- execution:sell     → SELL_NOW signals (stop loss, partial profit, trailing stop, climax, time stop)
- execution:kill_switch → Market/earnings kill switch activations
- execution:portfolio_update → Portfolio heat snapshots (optional)
"""

import asyncio
import json
import logging
import os
import signal
import sys
from datetime import datetime
from typing import Dict, List, Optional

import redis.asyncio as redis

# Add src to path
sys.path.insert(0, str(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from nandamuri_shared.notifications.ntfy_notifier import create_notifier_from_env

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class ExecutionNtfyConsumer:
    """Consumes execution engine Redis channels and forwards to ntfy."""

    def __init__(self):
        self.running = False
        self.redis_client = None
        self.pubsub = None
        self.ntfy = create_notifier_from_env()

        # Channel subscriptions
        self.channels = [
            "execution:buy",
            "execution:sell",
            "execution:kill_switch",
            "execution:portfolio_update",
        ]

    async def initialize(self):
        """Initialize Redis connection and ntfy notifier."""
        redis_url = os.getenv("REDIS_URL", "redis://redis:6379")
        self.redis_client = redis.from_url(redis_url, decode_responses=True)

        # Test connections
        try:
            await self.redis_client.ping()
            logger.info("Redis connection established")
        except Exception as e:
            logger.error(f"Redis connection failed: {e}")
            raise

        # Test ntfy
        try:
            test_ok = self.ntfy.send_test_message()
            if test_ok:
                logger.info("ntfy connection verified")
            else:
                logger.warning("ntfy test message failed")
        except Exception as e:
            logger.warning(f"ntfy test failed: {e}")

        self.pubsub = self.redis_client.pubsub()
        await self.pubsub.subscribe(*self.channels)
        logger.info(f"Subscribed to channels: {self.channels}")

    async def _parse_buy_alert(self, alert: Dict) -> bool:
        """Parse BUY execution alert and send to ntfy."""
        try:
            ticker = alert.get("ticker", "")
            price = float(alert.get("price", 0))
            stop_loss = float(alert.get("stop_loss", 0))
            target = float(alert.get("target", 0))
            score = int(alert.get("score", 0))
            phase = int(alert.get("phase", 2))
            shares = int(alert.get("shares", 0))
            pivot = float(alert.get("pivot", 0))
            max_chase = float(alert.get("max_chase", 0))
            volume_pace = float(alert.get("volume_pace", 0))
            risk_per_share = float(alert.get("risk_per_share", 0))
            max_risk = float(alert.get("max_risk", 0))
            position_pct = float(alert.get("position_pct", 0))
            reason = alert.get("reason", "")

            # Build extra details for ntfy
            extra = {
                "position_sizing": {
                    "shares": shares,
                    "position_value": round(shares * alert.get("price", 0), 0),
                    "risk_dollar": alert.get("max_risk", 0),
                },
                "breakout_price": pivot,
                "volume_ratio": alert.get("volume_pace", 0),
                "extra_fields": {
                    "max_chase": max_chase,
                    "risk_per_share": risk_per_share,
                    "max_risk": max_risk,
                    "position_pct": position_pct,
                }
            }

            return self.ntfy.send_buy_signal(
                ticker=ticker,
                price=alert.get("price", 0),
                stop_loss=stop_loss,
                target=target,
                score=score,
                reason=reason,
                phase=phase,
                extra_details=extra
            )
        except Exception as e:
            logger.error(f"Failed to parse/send BUY alert: {e}")
            return False

    async def _parse_sell_alert(self, alert: Dict) -> bool:
        """Parse SELL execution alert and send to ntfy."""
        try:
            ticker = alert.get("ticker", "")
            price = float(alert.get("price", 0))
            breakdown = float(alert.get("breakdown", 0))
            score = int(alert.get("score", 0))
            severity = alert.get("severity", "high")
            reason = alert.get("reason", "")
            phase = int(alert.get("phase", 3))

            extra = {
                "rs_slope": alert.get("rs_slope"),
                "volume_ratio": alert.get("volume_ratio"),
            }

            return self.ntfy.send_sell_signal(
                ticker=ticker,
                price=alert.get("price", 0),
                breakdown_level=breakdown,
                score=score,
                severity=severity,
                reason=reason,
                phase=phase,
                extra_details=extra
            )
        except Exception as e:
            logger.error(f"Failed to parse/send SELL alert: {e}")
            return False

    async def _handle_kill_switch(self, message: str) -> bool:
        """Handle kill switch activation."""
        try:
            from nandamuri_shared.notifications.ntfy_notifier import NtfyNotifier
            # Use the underlying _send method for custom priority/tags
            ntfy = NtfyNotifier(
                topic=os.getenv('NTFY_TOPIC', 'stock-screener'),
                server=os.getenv('NTFY_SERVER', 'https://ntfy.sh'),
                priority=5,
                tags=["rotating_light", "warning", "chart_with_downwards_trend"]
            )
            return ntfy._send(
                title="🚨 KILL SWITCH ACTIVATED",
                message=f"{message}\n\n⚠️ All new BUY signals blocked.\nExisting positions will still be managed.",
                priority=5,
                tags=["rotating_light", "warning", "chart_with_downwards_trend", "siren"]
            )
        except Exception as e:
            logger.error(f"Failed to send kill switch alert: {e}")
            return False

    async def _handle_portfolio_update(self, message: str) -> bool:
        """Handle portfolio snapshot update (optional - lower priority)."""
        try:
            # Only log locally, don't spam ntfy for every portfolio update
            # Could send periodic summary instead
            logger.debug(f"Portfolio update: {message[:200]}")
            return True
        except Exception as e:
            logger.error(f"Failed to handle portfolio update: {e}")
            return False

    async def process_message(self, channel: str, data: str):
        """Route message to appropriate handler."""
        try:
            alert = json.loads(data)
        except json.JSONDecodeError:
            logger.warning(f"Invalid JSON on {channel}: {data[:100]}")
            return

        try:
            if channel == "execution:buy":
                success = await self._parse_buy_alert(alert)
                if success:
                    logger.info(f"✓ BUY alert sent to ntfy: {alert.get('ticker', '?')}")
                else:
                    logger.warning(f"✗ BUY alert failed: {alert.get('ticker', '?')}")

            elif channel == "execution:sell":
                success = await self._parse_sell_alert(alert)
                if success:
                    logger.info(f"✓ SELL alert sent to ntfy: {alert.get('ticker', '?')}")
                else:
                    logger.warning(f"✗ SELL alert failed: {alert.get('ticker', '?')}")

            elif channel == "execution:kill_switch":
                success = await self._handle_kill_switch(data if isinstance(data, str) else alert.get("message", "Kill switch activated"))
                if success:
                    logger.info("✓ KILL_SWITCH alert sent to ntfy")
                else:
                    logger.warning("✗ KILL_SWITCH alert failed")

            elif channel == "execution:portfolio_update":
                await self._handle_portfolio_update(data if isinstance(data, str) else str(alert))

        except Exception as e:
            logger.error(f"Error processing {channel} message: {e}")

    async def run(self):
        """Main consumer loop."""
        self.running = True
        logger.info("Execution Ntfy Consumer started")

        try:
            async for message in self.pubsub.listen():
                if not self.running:
                    break

                if message["type"] != "message":
                    continue

                channel = message["channel"]
                data = message["data"]

                if isinstance(data, int):  # Subscription confirmation
                    continue

                await self.process_message(channel, data)

        except asyncio.CancelledError:
            logger.info("Consumer cancelled")
        except Exception as e:
            logger.error(f"Consumer error: {e}", exc_info=True)
        finally:
            await self.shutdown()

    async def shutdown(self):
        """Graceful shutdown."""
        self.running = False
        if self.pubsub:
            await self.pubsub.unsubscribe(*self.channels)
            await self.pubsub.close()
        if self.redis_client:
            await self.redis_client.close()
        logger.info("Execution Ntfy Consumer stopped")


async def main():
    """Main entry point."""
    consumer = ExecutionNtfyConsumer()

    # Setup signal handlers
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, lambda: asyncio.create_task(consumer.shutdown()))

    try:
        await consumer.initialize()
        await consumer.run()
    except Exception as e:
        logger.error(f"Consumer service error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())