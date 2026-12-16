"""Redis→ntfy Consumer.

Subscribes to Redis channels execution:buy, execution:sell, execution:kill_switch
and forwards formatted alerts to ntfy.sh.
"""
import asyncio
import json
import sys
import os

import redis.asyncio as redis

# Add path so ntfy_notifier can be imported
sys.path.insert(0, "/sessions/inspiring-zealous-kellerfd90c5/mnt/stock-screener/shared/src")
from nandamuri_shared.notifications.ntfy_notifier import create_notifier_from_env


async def consume_ntfy():
    """Main consumer loop — runs forever, subscribing to Redis channels."""
    redis_client = redis.from_url(os.getenv("REDIS_URL", "redis://redis:6379"), decode_responses=True)
    notifier = create_notifier_from_env()

    pubsub = redis_client.pubsub()
    # Subscribe to the three execution channels
    await pubsub.subscribe("execution:buy", "execution:sell", "execution:kill_switch")

    logger = __import__("logging").getLogger("ntfy.consumer")
    logger.info("🔔 Redis→ntfy consumer listening on execution:buy, execution:sell, execution:kill_switch")

    async for message in pubsub.listen():
        if msg["type"] != "message":
            continue

        channel = msg["channel"]
        data = msg["data"]
        try:
            # data comes as a JSON string from the execution engine
            alert = json.loads(data)
        except Exception:
            logger.error(f"Failed to parse {channel} data: {data}")
            continue

        title = ""
        msg = ""
        tags = []
        actions = None

        if channel == "execution:buy":
            title = f"🟢 {alert.get('ticker', '')} BUY EXECUTED"
            # Compose a readable message from the fields
            msg = (
                f"Price: ${alert.get('current_price', 0):.2f}\n"
                f"Shares: {alert.get('shares', 0)}\n"
                f"Stop Loss: ${alert.get('stop_loss', 0):.2f} (-{-alert.get('risk_per_share', 0)/alert.get('current_price', 1)*100:.1f}%)\n"
                f"Risk/Share: ${alert.get('risk_per_share', 0):.2f}\n"
                f"Max Risk: ${alert.get('max_risk_dollars', 0):.2f} ({alert.get('risk_per_trade_pct', 0.75)}% equity)\n"
                f"Partial Target (+2.5R): ${alert.get('target', 0):.2f}\n"
                f"Position Size: {alert.get('position_size_pct', 0):.1f}% of equity\n"
                f"Pivot: ${alert.get('pivot_price', 0):.2f} | Max Chase: ${alert.get('max_buy_price', 0):.2f}\n"
                f"Signal Score: {alert.get('signal_score', 0):.1f} | Phase: {alert.get('signal_phase', 0)}"
            )
            tags = ["white_check_mark", "chart_with_upwards_trend", "moneybag"]
            actions = [
                {"action": "view", "label": "📈 Chart", "url": f"https://www.tradingview.com/chart/?symbol={alert.get('ticker', '')}"},
                {"action": "view", "label": "📊 Yahoo Finance", "url": f"https://finance.yahoo.com/quote/{alert.get('ticker', '')}"},
                {"action": "view", "label": "🌐 Nandamuri Stocks", "url": "https://nandamuris.github.io/stock-screener/"}
            ]

        elif channel == "execution:sell":
            title = f"🔴 {alert.get('ticker', '')} SELL"
            pnl_pct = alert.get('pnl_pct', 0)
            urgency_emoji = "🚨" if pnl_pct < 0 else "⚡" if pnl_pct > 0 else "📋"
            message = (
                f"Price: ${alert.get('current_price', 0):.2f}\n"
                f"Shares: {alert.get('shares', 0)}\n"
                f"Sell Price: ${alert.get('trigger_price', 0):.2f}\n"
                f"P&L: {pnl_pct:+.1f}%\n"
                f"Days Held: {alert.get('days_held', 0)}\n"
                f"Max Gain: {alert.get('max_gain_pct', 0):.1f}%\n"
                f"Reason: {alert.get('reason', 'N/A')}"
            )
            tags = ["warning", "chart_with_downwards_trend"]
            actions = [
                {"action": "view", "label": "📈 Chart", "url": f"https://www.tradingview.com/chart/?symbol={alert.get('ticker', '')}"},
                {"action": "view", "label": "📊 Yahoo Finance", "url": f"https://finance.yahoo.com/quote/{alert.get('ticker', '')}"}
            ]

        elif channel == "execution:kill_switch":
            title = "🚨 KILL SWITCH ACTIVE"
            msg = data  # raw reason string
            tags = ["rotating_light", "critical"]
            actions = None

        # Send to ntfy
        try:
            success = notifier._send(title, msg, priority=4, tags=tags, actions=actions)
            if success:
                logger.info(f"✅ ntfy sent on channel {channel}")
            else:
                logger.warning(f"❌ ntfy failed on channel {channel}")
        except Exception as e:
            logger.error(f"❌ ntfy send error on {channel}: {e}")

        # Re-subscribe automatically (keep listening)
        await pubsub.subscribe(channel)


async def main():
    await consume_ntfy()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nConsumer stopped.")
        sys.exit(0)


if __name__ == "__main__":
    asyncio.run(main())
