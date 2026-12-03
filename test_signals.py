import requests
import random

# Mock signal data with price, stop loss, target for 10 stocks
signals = [
    # BUY signals
    {"ticker": "AAPL", "signal": "BUY", "price": 150.50, "stop_loss": 140.25, "target": 165.75, "score": 78, "reason": "Bullish flag pattern, RSI 55"},
    {"ticker": "MSFT", "signal": "BUY", "price": 380.25, "stop_loss": 355.00, "target": 420.50, "score": 82, "reason": "Breakout above 200 SMA, strong earnings"},
    {"ticker": "NVDA", "signal": "BUY", "price": 485.30, "stop_loss": 440.00, "target": 550.00, "score": 85, "reason": "AI momentum, high volume breakout"},
    {"ticker": "GOOGL", "signal": "BUY", "price": 142.80, "stop_loss": 132.00, "target": 158.50, "score": 72, "reason": "Oversold bounce, support at 130"},
    
    # SELL signals
    {"ticker": "TSLA", "signal": "SELL", "price": 245.60, "stop_loss": 265.00, "target": 220.00, "score": 68, "reason": "Broken support, bearish divergence"},
    {"ticker": "AMZN", "signal": "SELL", "price": 148.90, "stop_loss": 158.00, "target": 135.00, "score": 65, "reason": "Head and shoulders pattern confirmed"},
    {"ticker": "META", "signal": "SELL", "price": 325.40, "stop_loss": 345.00, "target": 295.00, "score": 70, "reason": "Double top, RSI overbought"},
    {"ticker": "NFLX", "signal": "SELL", "price": 485.20, "stop_loss": 510.00, "target": 440.00, "score": 68, "reason": "Broken 50-day SMA, volume decline"},
    
    # HOLD signals
    {"ticker": "JPM", "signal": "HOLD", "price": 185.50, "stop_loss": 172.00, "target": 205.00, "score": 55, "reason": "Range bound, waiting for breakout"},
    {"ticker": "V", "signal": "HOLD", "price": 265.80, "stop_loss": 248.00, "target": 290.00, "score": 52, "reason": "Consolidating above 200 SMA"},
]

topic = 'stock-screener'
url = f'https://ntfy.sh/{topic}'

print(f"Sending {len(signals)} signals to ntfy...")

for i, s in enumerate(signals, 1):
    # Format message
    emoji = "🟢" if s["signal"] == "BUY" else ("🔴" if s["signal"] == "SELL" else "🟡")
    
    message = (f"{emoji} {s['ticker']} {s['signal']} SIGNAL\n"
               f"Price: ${s['price']:.2f}\n"
               f"Stop Loss: ${s['stop_loss']:.2f}\n"
               f"Target: ${s['target']:.2f}\n"
               f"Score: {s['score']}/100\n"
               f"Reason: {s['reason']}")
    
    # Send via ntfy
    response = requests.post(
        f'https://ntfy.sh/stock-screener',
        data=message,
        headers={
            'Title': f'{s["signal"]} SIGNAL: {s["ticker"]}',
            'Tags': 'warning',
        },
        timeout=10
    )
    
    status = "✅" if response.status_code == 200 else "❌"
    print(f"[{i}/{len(signals)}] {s['ticker']} {s['signal']}: {status}")

print(f"\nSent {len(signals)} signals! Check your ntfy app.")
