"""ntfy.sh notification module for sending screening alerts.

Sends formatted messages to ntfy.sh topics via HTTP POST.
No authentication required for public topics.
"""

import logging
import os
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd
import requests

# Try to load dotenv, but don't fail if not available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # Environment variables will be read directly from os.environ

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class NtfyNotifier:
    """Send screening results to ntfy.sh topics.

    Supports both public and self-hosted ntfy instances.

    Environment Variables:
        NTFY_TOPIC: ntfy topic name (e.g., "stock-screener" or "my-alerts")
        NTFY_SERVER: ntfy server URL (default: "https://ntfy.sh")

    Example:
        >>> notifier = NtfyNotifier(topic="stock-screener")
        >>> notifier.send_buy_signal("AAPL", 150.50, 140.25, 165.75, 78, "Bullish flag pattern")
    """

    def __init__(
        self,
        topic: Optional[str] = None,
        server: Optional[str] = None,
        priority: int = 3,
        tags: Optional[List[str]] = None
    ) -> None:
        """Initialize the ntfy notifier.

        Args:
            topic: ntfy topic name. Defaults to env NTFY_TOPIC or "stock-screener".
            server: ntfy server URL. Defaults to env NTFY_SERVER or "https://ntfy.sh".
            priority: Message priority 1-5 (default: 3 = normal).
            tags: List of emoji tags for the message.
        """
        self.topic = topic or os.getenv('NTFY_TOPIC', 'stock-screener')
        self.server = server or os.getenv('NTFY_SERVER', 'https://ntfy.sh')
        self.priority = priority
        self.tags = tags or ["chart_with_upwards_trend", "moneybag"]

        # Ensure server doesn't have trailing slash
        self.server = self.server.rstrip('/')
        self.url = f"{self.server}/{self.topic}"

        logger.info(f"NtfyNotifier initialized: {self.url} (priority: {priority})")

    def _send(
        self,
        title: str,
        message: str,
        priority: Optional[int] = None,
        tags: Optional[List[str]] = None,
        actions: Optional[List[Dict]] = None
    ) -> bool:
        """Send a message to ntfy.

        Args:
            title: Message title (shown in notification)
            message: Message body
            priority: Priority override (1-5)
            tags: Tags override
            actions: List of action buttons (URL, label)

        Returns:
            True if successful, False otherwise.
        """
        try:
            # Encode title for ntfy header (must be UTF-8, not latin-1)
            # ntfy expects Title header to be UTF-8 encoded
            encoded_title = title.encode('utf-8').decode('latin-1', errors='replace')

            headers = {
                "Title": encoded_title,
                "Priority": str(priority or self.priority),
                "Tags": ",".join(tags or self.tags),
            }

            if actions:
                import json
                headers["Actions"] = json.dumps(actions)

            response = requests.post(
                self.url,
                data=message.encode('utf-8'),
                headers=headers,
                timeout=10
            )

            if response.status_code == 200:
                logger.info(f"✓ ntfy message sent successfully to {self.topic}")
                return True
            else:
                logger.error(f"ntfy failed: {response.status_code} - {response.text}")
                return False

        except ImportError:
            logger.error("requests library not installed. Install with: pip install requests")
            return False
        except Exception as e:
            logger.error(f"ntfy send failed: {e}")
            return False

    def send_buy_signal(
        self,
        ticker: str,
        price: float,
        stop_loss: float,
        target: float,
        score: int,
        reason: str,
        phase: int = 2,
        extra_details: Optional[Dict] = None
    ) -> bool:
        """Send a formatted buy signal notification.

        Args:
            ticker: Stock ticker
            price: Current price
            stop_loss: Stop loss price
            target: Target price
            score: Signal score (0-100)
            reason: Signal reason/summary
            phase: Market phase (default: 2)
            extra_details: Additional details dict

        Returns:
            True if successful, False otherwise.
        """
        # Determine emoji based on score
        if score >= 85:
            emoji = "🔥"
            signal_strength = "STRONG BUY"
        elif score >= 75:
            emoji = "🟢"
            signal_strength = "BUY"
        elif score >= 70:
            emoji = "✅"
            signal_strength = "BUY"
        else:
            emoji = "⚡"
            signal_strength = "CONSIDER"

        # Calculate risk/reward
        risk = price - stop_loss if stop_loss else 0
        reward = target - price if target else 0
        rr_ratio = reward / risk if risk > 0 else 0

        title = f"{emoji} {ticker} {signal_strength} | Score: {score}/100"

        message = f"""Price: ${price:.2f}
Stop Loss: ${stop_loss:.2f} (-{risk/price*100:.1f}%)
Target: ${target:.2f} (+{reward/price*100:.1f}%)
R/R Ratio: {rr_ratio:.1f}:1
Phase: {phase}
Reason: {reason}"""

        if extra_details.get('position_sizing'):
            ps = extra_details['position_sizing']
            shares = ps.get('shares', 0)
            pos_val = ps.get('position_value', 0)
            risk_d = ps.get('risk_dollar', 0)
            message += f"\n\nPosition Sizing:"
            message += f"\n  Shares: {shares}"
            message += f"\n  Value: ${pos_val:,.0f}"
            message += f"\n  Risk: ${risk_d:,.0f}"

        if extra_details:
            if extra_details.get('rs_slope') is not None:
                message += f"\nRS Slope: {extra_details['rs_slope']:.3f}"
            if extra_details.get('volume_ratio') is not None:
                message += f"\nVolume: {extra_details['volume_ratio']:.1f}x avg"
            if extra_details.get('breakout_price') is not None:
                message += f"\nBreakout: ${extra_details['breakout_price']:.2f}"

        message += f"\n\n📊 Minervini Stage 2 | 🔍 Full analysis in app"

        # Add action buttons for mobile
        actions = [
            {"action": "view", "label": "📈 Chart", "url": f"https://www.tradingview.com/chart/?symbol={ticker}"},
            {"action": "view", "label": "📊 Yahoo Finance", "url": f"https://finance.yahoo.com/quote/{ticker}"},
            {"action": "view", "label": "🌐 Nandamuri Stocks", "url": "https://nandamuris.github.io/stock-screener/"}
        ]

        return self._send(title, message, tags=self.tags + ["white_check_mark"], actions=actions)

    def send_sell_signal(
        self,
        ticker: str,
        price: float,
        breakdown_level: float,
        score: int,
        severity: str,
        reason: str,
        phase: int = 3,
        extra_details: Optional[Dict] = None
    ) -> bool:
        """Send a formatted sell signal notification.

        Args:
            ticker: Stock ticker
            price: Current price
            breakdown_level: Breakdown price level
            score: Signal score (0-100)
            severity: Signal severity (critical/high/medium/low)
            reason: Signal reason/summary
            phase: Market phase (default: 3)
            extra_details: Additional details dict

        Returns:
            True if successful, False otherwise.
        """
        # Determine emoji based on severity
        severity_emoji = {
            'critical': '🔴',
            'high': '🟠',
            'medium': '🟡',
            'low': '⚠️'
        }.get(severity.lower(), '⚠️')

        title = f"{severity_emoji} {ticker} SELL | Score: {score}/100 | {severity.upper()}"

        pct_below = ((breakdown_level - price) / breakdown_level * 100) if breakdown_level > 0 else 0

        message = f"""Price: ${price:.2f}
Breakdown Level: ${breakdown_level:.2f} ({pct_below:.1f}% below)
Phase: {phase} ({'Distribution' if phase == 3 else 'Downtrend'})
Reason: {reason}"""

        if extra_details:
            if extra_details.get('rs_slope') is not None:
                message += f"\nRS Rollover: {extra_details['rs_slope']:.3f}"
            if extra_details.get('volume_ratio') is not None:
                message += f"\nVolume: {extra_details['volume_ratio']:.1f}x avg"

        message += f"\n\n⚠️ Consider reducing/exiting position"

        actions = [
            {"action": "view", "label": "📈 Chart", "url": f"https://www.tradingview.com/chart/?symbol={ticker}"},
            {"action": "view", "label": "📊 Yahoo Finance", "url": f"https://finance.yahoo.com/quote/{ticker}"},
            {"action": "view", "label": "🌐 Nandamuri Stocks", "url": "https://nandamuris.github.io/stock-screener/"}
        ]

        return self._send(title, message, priority=4, tags=["warning", "chart_with_downwards_trend"], actions=actions)

    def send_daily_summary(
        self,
        buy_count: int,
        sell_count: int,
        top_buys: List[Dict],
        top_sells: List[Dict],
        spy_trend: str,
        market_breadth: Dict
    ) -> bool:
        """Send a daily market scan summary.

        Args:
            buy_count: Number of buy signals
            sell_count: Number of sell signals
            top_buys: List of top buy signals (dict with ticker, score, price)
            top_sells: List of top sell signals
            spy_trend: SPY trend description
            market_breadth: Market breadth dict

        Returns:
            True if successful, False otherwise.
        """
        date_str = datetime.now().strftime('%B %d, %Y')

        # Determine overall emoji
        if buy_count > sell_count:
            emoji = "🟢"
        elif sell_count > buy_count:
            emoji = "🔴"
        else:
            emoji = "🟡"

        title = f"{emoji} Daily Market Scan - {date_str}"

        breadth_pct = market_breadth.get('phase2_pct', 0)

        message = f"""📈 Buy Signals: {buy_count}
📉 Sell Signals: {sell_count}
SPY Trend: {spy_trend}
Phase 2 Stocks: {breadth_pct:.1f}%

Top Buys:"""

        for i, buy in enumerate(top_buys[:5], 1):
            _p = buy.get('price') or 0
            message += f"\n  {i}. {buy['ticker']} - ${_p:.2f} (Score: {buy['score']})"

        if top_sells:
            message += "\n\nTop Sells:"
            for i, sell in enumerate(top_sells[:3], 1):
                _sp = sell.get('price') or 0
                message += f"\n  {i}. {sell['ticker']} - ${_sp:.2f} (Score: {sell['score']})"

        message += f"\n\n🤖 Auto-generated by Quant Engine"

        actions = [
            {"action": "view", "label": "📊 Full Report", "url": "https://github.com/nandamuris/stock-screener"},
        ]

        return self._send(title, message, tags=["calendar", "bar_chart"], actions=actions)

    def send_test_message(self) -> bool:
        """Send a test message to verify configuration.

        Returns:
            True if successful, False otherwise.
        """
        title = "🧪 Test Message from Stock Screener"
        message = f"ntfy integration is working!\nTime: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\nTopic: {self.topic}"
        return self._send(title, message, tags=["test_tube", "white_check_mark"])


def create_notifier_from_env() -> NtfyNotifier:
    """Create NtfyNotifier from environment variables.

    Reads:
        NTFY_TOPIC, NTFY_SERVER, NTFY_PRIORITY, NTFY_TAGS

    Returns:
        Configured NtfyNotifier instance.
    """
    topic = os.getenv('NTFY_TOPIC', 'stock-screener')
    server = os.getenv('NTFY_SERVER', 'https://ntfy.sh')
    priority = int(os.getenv('NTFY_PRIORITY', '3'))
    tags = os.getenv('NTFY_TAGS', 'chart_with_upwards_trend,moneybag').split(',')

    return NtfyNotifier(topic=topic, server=server, priority=priority, tags=tags)