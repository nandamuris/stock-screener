"""ntfy notification sender for workers."""

import logging
import os
from typing import Optional, Dict, List

import requests

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class NtfyNotifier:
    """Send notifications via ntfy.sh."""

    def __init__(self):
        self.topic = os.getenv('NTFY_TOPIC', 'stock-screener')
        self.server = os.getenv('NTFY_SERVER', 'https://ntfy.sh')
        self.priority = int(os.getenv('NTFY_PRIORITY', '3'))
        self.tags = os.getenv('NTFY_TAGS', 'chart_with_upwards_trend,moneybag')
        self.url = f"{self.server.rstrip('/')}/{self.topic}"

    def _send(
        self,
        title: str,
        message: str,
        priority: Optional[int] = None,
        tags: Optional[List[str]] = None,
    ) -> bool:
        """Send a message to ntfy."""
        try:
            # Encode title for ntfy header (UTF-8 -> latin-1 safe)
            encoded_title = title.encode('utf-8').decode('latin-1', errors='replace')

            headers = {
                "Title": encoded_title,
                "Priority": str(priority or self.priority),
                "Tags": ",".join(tags or [self.tags]),
            }

            response = requests.post(
                self.url,
                data=message.encode('utf-8'),
                headers=headers,
                timeout=10,
            )

            if response.status_code == 200:
                logger.info(f"✓ ntfy message sent: {title[:50]}...")
                return True
            else:
                logger.error(f"ntfy failed: {response.status_code} - {response.text}")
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
        extra_details: Optional[Dict] = None,
    ) -> bool:
        """Send a buy signal notification."""
        if score >= 85:
            emoji = "🔥"
            strength = "STRONG BUY"
        elif score >= 75:
            emoji = "🟢"
            strength = "BUY"
        else:
            emoji = "✅"
            strength = "BUY"

        title = f"{emoji} {ticker} {strength} | Score: {score}/100"

        risk = price - stop_loss if stop_loss else 0
        reward = target - price if target else 0
        rr = reward / risk if risk > 0 else 0

        message = (
            f"Price: ${price:.2f}\n"
            f"Stop Loss: ${stop_loss:.2f} (-{risk/price*100:.1f}%)\n"
            f"Target: ${target:.2f} (+{reward/price*100:.1f}%)\n"
            f"R/R Ratio: {rr:.1f}:1\n"
            f"Phase: {phase}\n"
            f"Reason: {reason}"
        )

        if extra_details:
            if 'rs_slope' in extra_details and extra_details['rs_slope'] is not None:
                message += f"\nRS Slope: {extra_details['rs_slope']:.3f}"
            if 'volume_ratio' in extra_details and extra_details['volume_ratio'] is not None:
                message += f"\nVolume: {extra_details['volume_ratio']:.1f}x avg"

        message += f"\n\n📊 Minervini Stage 2 | 🔍 Full analysis in app"

        actions = [
            {"action": "view", "label": "📈 Chart", "url": f"https://www.tradingview.com/chart/?symbol={ticker}"},
            {"action": "view", "label": "📊 Yahoo Finance", "url": f"https://finance.yahoo.com/quote/{ticker}"}
        ]

        import json
        headers_extra = {"Actions": json.dumps(actions)}

        try:
            encoded_title = title.encode('utf-8').decode('latin-1', errors='replace')
            headers = {
                "Title": encoded_title,
                "Priority": "4",
                "Tags": "white_check_mark,chart_with_upwards_trend,moneybag",
                **headers_extra,
            }
            response = requests.post(
                self.url,
                data=message.encode('utf-8'),
                headers=headers,
                timeout=10,
            )
            return response.status_code == 200
        except Exception as e:
            logger.error(f"ntfy buy signal failed: {e}")
            return False

    def send_sell_signal(
        self,
        ticker: str,
        price: float,
        breakdown_level: float,
        score: int,
        severity: str,
        reason: str,
        phase: int = 3,
        extra_details: Optional[Dict] = None,
    ) -> bool:
        """Send a sell signal notification."""
        severity_emoji = {
            'critical': '🔴',
            'high': '🟠',
            'medium': '🟡',
            'low': '⚠️'
        }.get(severity.lower(), '⚠️')

        title = f"{severity_emoji} {ticker} SELL | Score: {score}/100 | {severity.upper()}"

        pct_below = ((breakdown_level - price) / breakdown_level * 100) if breakdown_level > 0 else 0

        message = (
            f"Price: ${price:.2f}\n"
            f"Breakdown Level: ${breakdown_level:.2f} ({pct_below:.1f}% below)\n"
            f"Phase: {phase} ({'Distribution' if phase == 3 else 'Downtrend'})\n"
            f"Reason: {reason}"
        )

        if extra_details:
            if 'rs_slope' in extra_details and extra_details['rs_slope'] is not None:
                message += f"\nRS Rollover: {extra_details['rs_slope']:.3f}"
            if 'volume_ratio' in extra_details and extra_details['volume_ratio'] is not None:
                message += f"\nVolume: {extra_details['volume_ratio']:.1f}x avg"

        message += f"\n\n⚠️ Consider reducing/exiting position"

        try:
            encoded_title = title.encode('utf-8').decode('latin-1', errors='replace')
            headers = {
                "Title": encoded_title,
                "Priority": "4",
                "Tags": "warning,chart_with_downwards_trend",
            }
            response = requests.post(
                self.url,
                data=message.encode('utf-8'),
                headers=headers,
                timeout=10,
            )
            return response.status_code == 200
        except Exception as e:
            logger.error(f"ntfy sell signal failed: {e}")
            return False

    def send_daily_summary(
        self,
        buy_count: int,
        sell_count: int,
        top_buys: List[Dict],
        top_sells: List[Dict],
        spy_trend: str,
        market_breadth: Dict,
    ) -> bool:
        """Send a daily market scan summary."""
        from datetime import datetime

        date_str = datetime.now().strftime('%B %d, %Y')

        if buy_count > sell_count:
            emoji = "🟢"
        elif sell_count > buy_count:
            emoji = "🔴"
        else:
            emoji = "🟡"

        title = f"{emoji} Daily Market Scan - {date_str}"

        breadth_pct = market_breadth.get('phase2_pct', 0)

        message = (
            f"📈 Buy Signals: {buy_count}\n"
            f"📉 Sell Signals: {sell_count}\n"
            f"SPY Trend: {spy_trend}\n"
            f"Phase 2 Stocks: {breadth_pct:.1f}%\n\n"
            f"Top Buys:\n"
        )

        for i, buy in enumerate(top_buys[:5], 1):
            message += f"  {i}. {buy['ticker']} - ${buy['price']:.2f} (Score: {buy['score']})\n"

        if top_sells:
            message += "\nTop Sells:\n"
            for i, sell in enumerate(top_sells[:3], 1):
                message += f"  {i}. {sell['ticker']} - ${sell['price']:.2f} (Score: {sell['score']})\n"

        message += f"\n\n🤖 Auto-generated by Quant Engine"

        try:
            encoded_title = title.encode('utf-8').decode('latin-1', errors='replace')
            headers = {
                "Title": encoded_title,
                "Tags": "calendar,bar_chart",
            }
            response = requests.post(
                self.url,
                data=message.encode('utf-8'),
                headers=headers,
                timeout=10,
            )
            return response.status_code == 200
        except Exception as e:
            logger.error(f"ntfy daily summary failed: {e}")
            return False

    def send_test_message(self) -> bool:
        """Send a test message."""
        from datetime import datetime
        title = "🧪 Test Message from Stock Screener"
        message = (
            f"ntfy integration is working!\n"
            f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"Topic: {self.topic}"
        )
        return self._send(title, message, tags=["test_tube", "white_check_mark"])


# Global notifier instance
ntfy_notifier = NtfyNotifier()