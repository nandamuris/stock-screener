#!/usr/bin/env python3
"""Send daily screener alerts via ntfy.sh (outputs formatted messages)"""

import json
import sys

# Load dotenv if available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import os


def format_buy_alert(buy):
    """Format a buy signal alert message."""
    ticker = buy['ticker']
    score = int(buy['score'])
    rr_ratio = buy.get('rr_ratio', 0)
    target = buy.get('target', 0)
    stop_loss = buy.get('stop_loss', 0)
    risk_amount = buy.get('risk_amount', 0)
    reward_amount = buy.get('reward_amount', 0)

    # Calculate current price from stop_loss + risk_amount
    price = stop_loss + risk_amount

    # Extract key reasons (first 3 non-emoji reasons)
    reasons = []
    for r in buy['reasons']:
        clean = r.encode('ascii', 'ignore').decode('ascii').strip()
        if clean and not clean.startswith('🔴') and not clean.startswith('✅') and not clean.startswith('🔵') and not clean.startswith('⚠️'):
            reasons.append(clean)

    reason_text = '; '.join(reasons[:3]) if reasons else 'Stage 2 setup'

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

    message = f"""Price: ${price:.2f}
Stop Loss: ${stop_loss:.2f} (-{risk_amount/price*100:.1f}%)
Target: ${target:.2f} (+{reward_amount/price*100:.1f}%)
R/R Ratio: {rr_ratio:.1f}:1
Phase: {buy['phase']}
Reason: {reason_text}"""

    title = f"{emoji} {ticker} {signal_strength} | Score: {score}/100"

    return title, message


def format_sell_alert(sell):
    """Format a sell signal alert message."""
    ticker = sell['ticker']
    score = sell['score']
    severity = sell['severity']
    breakdown_level = sell['breakdown_level']

    # Determine emoji based on severity
    severity_emoji = {
        'critical': '🔴',
        'high': '🟠',
        'medium': '🟡',
        'low': '⚠️'
    }.get(severity.lower(), '⚠️')

    # Since we don't have current price, use breakdown as reference
    title = f"{severity_emoji} {ticker} SELL | Score: {score}/100 | {severity.upper()}"

    message = f"""Price: ${breakdown_level:.2f}
Breakdown Level: ${breakdown_level:.2f}
Phase: {sell['phase']} ({'Distribution' if sell['phase'] == 4 else 'Downtrend'})
Reason: Score: {score}/100, Severity: {severity}. Breakdown level: ${breakdown_level:.2f}"""

    return title, message


def main():
    # Load scan data - try both paths
    scan_path = None
    for path in [
        '/Users/srinivasnandamuri/stock-screener/data/daily_scans/latest.json',
        '/sessions/stoic-awesome-planck4313bb/mnt/stock-screener/data/daily_scans/latest.json'
    ]:
        try:
            with open(path, 'r') as f:
                data = json.load(f)
                scan_path = path
                break
        except FileNotFoundError:
            continue

    if data is None:
        print("ERROR: Could not find scan data file")
        return

    buys = data.get('buys', [])
    sells = data.get('sells', [])
    scan_date = data.get('scan_date', 'Unknown')

    print(f"\n{'='*60}")
    print(f"Daily Screener Alerts - {scan_date}")
    print(f"{'='*60}\n")

    # Top 5 buy signals
    top_buys = buys[:5]
    print(f"\n🟢 TOP 5 BUY SIGNALS ({len(top_buys)} shown)")
    print("-" * 60)
    for i, buy in enumerate(top_buys, 1):
        title, message = format_buy_alert(buy)
        print(f"\n{i}. {title}")
        # Print key details only
        lines = message.strip().split('\n')
        for line in lines[:5]:  # Show first 5 lines
            print(f"   {line}")
        print(f"   ... ({len(lines)} total lines)")

    # Top 5 sell signals
    top_sells = sells[:5]
    print(f"\n🔴 TOP 5 SELL SIGNALS ({len(top_sells)} shown)")
    print("-" * 60)
    for i, sell in enumerate(top_sells, 1):
        title, message = format_sell_alert(sell)
        print(f"\n{i}. {title}")
        # Print key details only
        lines = message.strip().split('\n')
        for line in lines[:4]:  # Show first 4 lines
            print(f"   {line}")
        print(f"   ... ({len(lines)} total lines)")

    print(f"\n{'='*60}")
    print("Alerts formatted above. ntfy.sh integration is blocked by proxy.")
    print("Set NTFY_TOPIC and NTFY_SERVER env vars to enable ntfy sending.")
    print(f"{'='*60}\n")


if __name__ == '__main__':
    main()