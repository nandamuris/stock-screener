import os
import json
import sys
# Add project root to path
sys.path.insert(0, os.getcwd())

# nandamuri_shared is expected in shared/src
sys.path.insert(0, os.path.join(os.getcwd(), 'shared', 'src'))

from nandamuri_shared.notifications.ntfy_notifier import NtfyNotifier

def send_alerts():
    scan_path = 'data/daily_scans/latest.json'
    if not os.path.exists(scan_path):
        print(f"Error: Scan file not found at {scan_path}")
        return

    with open(scan_path, 'r') as f:
        data = json.load(f)

    buys = data.get('buys', [])[:5]
    sells = data.get('sells', [])[:5]

    # Initialize notifier - it reads NTFY_TOPIC, NTFY_SERVER from env
    notifier = NtfyNotifier()

    # Send buys
    for buy in buys:
        # Note: send_buy_signal maps ticker, price, sl, target, score, reason
        # Calculate price from SL+risk as in original script
        price = buy.get('stop_loss', 0) + buy.get('risk_amount', 0)
        notifier.send_buy_signal(
            ticker=buy['ticker'],
            price=price,
            stop_loss=buy.get('stop_loss', 0),
            target=buy.get('target', 0),
            score=int(buy['score']),
            reason='; '.join(buy.get('reasons', [])[:2]),
            phase=buy.get('phase', 2),
            extra_details={'rs_slope': buy.get('rs_slope'), 'volume_ratio': buy.get('volume_ratio')}
        )

    # Send sells
    for sell in sells:
        notifier.send_sell_signal(
            ticker=sell['ticker'],
            price=sell.get('breakdown_level', 0), # Simplified for sell
            breakdown_level=sell.get('breakdown_level', 0),
            score=int(sell['score']),
            severity=sell.get('severity', 'medium'),
            reason=f"Phase {sell.get('phase')}, Breakdown: ${sell.get('breakdown_level', 0)}",
            phase=sell.get('phase', 3)
        )

if __name__ == "__main__":
    send_alerts()
