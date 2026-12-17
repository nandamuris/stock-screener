#!/usr/bin/env python3
"""Send daily screener alerts from GitHub Actions.

Reads the latest scan data, falls back to the newest dated scan that actually
contains signals when latest.json is empty, then sends one individual ntfy
message per stock (top 5 buys and top 5 sells). Each message includes a chart
and Yahoo Finance link below the ticker.

Priority / tags (per spec):
  Buys   -> priority 4, tags ["trending_up", "alert"]
  Sells  -> priority 3, tags ["trending_down", "alert"]
"""

import glob
import json
import os
import sys
import types

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "shared", "src"))

# Load ntfy_notifier.py directly by file path so we bypass the notifications
# package __init__.py, which transitively imports scheduler -> data -> yfinance
# (not installed here). ntfy_notifier.py itself only needs requests + pandas +
# optional dotenv (all present in GHA via requirements.txt; dotenv shimmed
# below for local robustness).
import importlib.util

_NTFY_PATH = os.path.join(os.getcwd(), "shared", "src", "nandamuri_shared", "notifications", "ntfy_notifier.py")

# Minimal dotenv shim for environments where python-dotenv isn't installed.
if "dotenv" not in sys.modules:
    _dotenv_shim = types.ModuleType("dotenv")

    def _load_dotenv(*args, **kwargs):  # noqa: ARG001
        return False

    _dotenv_shim.load_dotenv = _load_dotenv
    sys.modules["dotenv"] = _dotenv_shim

spec = importlib.util.spec_from_file_location("ntfy_notifier_standalone", _NTFY_PATH)
_ntfy_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(_ntfy_module)
NtfyNotifier = _ntfy_module.NtfyNotifier

SCAN_DIR = "data/daily_scans"
LATEST_PATH = os.path.join(SCAN_DIR, "latest.json")


def load_scan():
    """Load latest.json; fall back to newest dated scan with signals if empty."""
    if os.path.exists(LATEST_PATH):
        with open(LATEST_PATH, "r") as fh:
            data = json.load(fh)
        buys = data.get("buys") or []
        sells = data.get("sells") or []
        if buys or sells:
            print(f"Using scan data: latest.json ({len(buys)} buys, {len(sells)} sells)")
            return data, buys, sells
        print("latest.json has no signals; falling back to newest dated scan.")

    scans = sorted(glob.glob(os.path.join(SCAN_DIR, "scan_*.json")))
    if not scans:
        raise SystemExit("No scan files found in daily_scans directory.")

    for path in reversed(scans):
        with open(path, "r") as fh:
            data = json.load(fh)
        buys = data.get("buys") or []
        sells = data.get("sells") or []
        if buys or sells:
            print(f"Using scan data: {os.path.basename(path)} ({len(buys)} buys, {len(sells)} sells)")
            return data, buys, sells

    # All scans empty — use newest anyway so the run still reports.
    latest_scan = scans[-1]
    print(f"All scans empty; using newest: {os.path.basename(latest_scan)}")
    with open(latest_scan, "r") as fh:
        data = json.load(fh)
    return data, data.get("buys") or [], data.get("sells") or []


def top_n(signals, n=5):
    return signals[:n]


def price_from_stop_risk(signal):
    stop = signal.get("stop_loss")
    risk = signal.get("risk_amount")
    if stop is not None and risk is not None:
        return stop + risk
    return None


def chart_url(ticker):
    return f"https://www.tradingview.com/chart/?symbol={ticker}"


def yahoo_url(ticker):
    return f"https://finance.yahoo.com/quote/{ticker}"


<<<<<<< HEAD
def format_buy(signal):
=======
def format_buy(signal, scan_date):
>>>>>>> aa01bf70d2412d4405fd783803a765d21c2369e3
    ticker = signal.get("ticker", "?")
    score = signal.get("score", 0)
    rr = signal.get("rr_ratio", 0)
    target = signal.get("target")
    stop = signal.get("stop_loss")
    reasons = signal.get("reasons") or []
    key_reason = reasons[0] if reasons else ""
    price = price_from_stop_risk(signal)
<<<<<<< HEAD
    lines = [
        f"📈 {ticker} — Score: {score}/100 | R/R: {rr:.1f}:1",
    ]
    if price is not None:
        lines.append(f"Price: ${price:,.2f}")
    if target is not None:
        lines.append(f"Target: ${target:,.2f}")
    if stop is not None:
        lines.append(f"Stop: ${stop:,.2f}")
    lines.append(f"Key: {key_reason}")
    lines.append(f"Chart: {chart_url(ticker)}")
    lines.append(f"Yahoo: {yahoo_url(ticker)}")
    return "\n".join(lines)


def format_sell(signal):
=======

    risk_pct = 0
    reward_pct = 0
    if price and price > 0:
        if stop: risk_pct = (price - stop) / price * 100
        if target: reward_pct = (target - price) / price * 100

    lines = [
        scan_date,
        f"Price: ${price:,.2f}" if price else "Price: ?",
    ]
    if stop is not None:
        lines.append(f"Stop Loss: ${stop:,.2f} (-{risk_pct:.1f}%)")
    if target is not None:
        lines.append(f"Target: ${target:,.2f} (+{reward_pct:.1f}%)")
    lines.append(f"R/R Ratio: {rr:.1f}:1")
    lines.append(f"Phase: {signal.get('phase', 2)}")
    lines.append(f"Reason: {key_reason}")

    rs_slope = signal.get("rs_slope")
    if rs_slope is not None:
        lines.append(f"RS Slope: {rs_slope:.3f}")

    lines.append("")
    lines.append("📊 Minervini Stage 2 | 🔍 Full analysis in app")
    return "\n".join(lines)


def format_sell(signal, scan_date):
>>>>>>> aa01bf70d2412d4405fd783803a765d21c2369e3
    ticker = signal.get("ticker", "?")
    score = signal.get("score", 0)
    phase = signal.get("phase", "?")
    severity = signal.get("severity", "")
    reasons = signal.get("reasons") or []
    key_reason = reasons[0] if reasons else (f"Severity: {severity}" if severity else "")
    bd = signal.get("breakdown_level")
<<<<<<< HEAD
    lines = [
        f"📉 {ticker} — Score: {score}/100 | Phase: {phase}",
    ]
    if bd is not None:
        lines.append(f"Breakdown: ${bd:,.2f}")
    lines.append(f"Key: {key_reason}")
    lines.append(f"Chart: {chart_url(ticker)}")
    lines.append(f"Yahoo: {yahoo_url(ticker)}")
=======
    price = signal.get("price")

    pct_below = 0
    if bd and price:
        pct_below = ((bd - price) / bd * 100) if bd > 0 else 0

    lines = [
        scan_date,
        f"Price: ${price:,.2f}" if price else "Price: ?",
    ]
    if bd is not None:
        lines.append(f"Breakdown: ${bd:,.2f} ({pct_below:.1f}% below)")
    lines.append(f"Phase: {phase}")
    lines.append(f"Reason: {key_reason}")

    lines.append("")
    lines.append("⚠️ Consider reducing/exiting position")
>>>>>>> aa01bf70d2412d4405fd783803a765d21c2369e3
    return "\n".join(lines)


def send_alerts():
    data, buys, sells = load_scan()
    scan_date = data.get("scan_date") or data.get("generated_at", "")[:10] or "unknown"
    counts = data.get("counts") or {}
    buy_count = counts.get("buy", len(buys))
    sell_count = counts.get("sell", len(sells))
    print(f"Scan date: {scan_date} | Buys: {buy_count} | Sells: {sell_count}")

    top_buys = top_n(buys, 5)
    top_sells = top_n(sells, 5)

<<<<<<< HEAD
    # Individual buy alerts: priority 4, tags trending_up + alert
    buy_ok = True
    buy_notifier = NtfyNotifier()
    for b in top_buys:
        msg = format_buy(b)
        print(f"\n--- BUY ALERT: {b['ticker']} ---")
        print(msg)
        ok = buy_notifier._send(
            f"📈 {b['ticker']} — Score {b.get('score')}/100",
            msg,
            priority=4,
            tags=["trending_up", "alert"],
        )
        buy_ok = buy_ok and ok

    # Individual sell alerts: priority 3, tags trending_down + alert
    sell_ok = True
    sell_notifier = NtfyNotifier()
    for s in top_sells:
        msg = format_sell(s)
        print(f"\n--- SELL ALERT: {s['ticker']} ---")
        print(msg)
        ok = sell_notifier._send(
            f"📉 {s['ticker']} — Score {s.get('score')}/100",
            msg,
            priority=3,
            tags=["trending_down", "alert"],
=======
    # Individual buy alerts
    buy_ok = True
    buy_notifier = NtfyNotifier()
    for b in top_buys:
        msg = format_buy(b, scan_date)
        ticker = b.get("ticker", "")
        score = b.get("score", 0)

        # Determine signal strength label
        if score >= 85:
            strength = "STRONG BUY"
            emoji = "🔥"
        else:
            strength = "BUY"
            emoji = "✅"

        title = f"📈 💰 ✅ {emoji} {ticker} {strength} | Score: {score}/100"

        chart_link = f"https://www.tradingview.com/chart/?symbol={ticker}"
        yahoo_link = f"https://finance.yahoo.com/quote/{ticker}"
        attach_url = f"https://elite.finviz.com/chart.ashx?t={ticker}&ty=c&ta=1&p=d&s=l"

        actions = [
            {"action": "view", "label": "📈 Chart", "url": chart_link},
            {"action": "view", "label": "📊 Yahoo Finance", "url": yahoo_link}
        ]

        print(f"\n--- BUY ALERT: {ticker} ---")
        print(msg)
        ok = buy_notifier._send(
            title,
            msg,
            priority=4,
            tags=["trending_up", "alert"],
            click=chart_link,
            attach=attach_url,
            actions=actions
        )
        buy_ok = buy_ok and ok

    # Individual sell alerts
    sell_ok = True
    sell_notifier = NtfyNotifier()
    for s in top_sells:
        msg = format_sell(s, scan_date)
        ticker = s.get("ticker", "")
        score = s.get("score", 0)
        severity = s.get("severity", "").lower()

        # Determine emoji and label
        if severity == 'critical':
            strength = "STRONG SELL"
            emoji = "🔴"
        else:
            strength = "SELL"
            emoji = "🟠"

        title = f"📉 💰 🔴 {emoji} {ticker} {strength} | Score: {score}/100"

        chart_link = f"https://www.tradingview.com/chart/?symbol={ticker}"
        yahoo_link = f"https://finance.yahoo.com/quote/{ticker}"
        attach_url = f"https://elite.finviz.com/chart.ashx?t={ticker}&ty=c&ta=1&p=d&s=l"

        actions = [
            {"action": "view", "label": "📈 Chart", "url": chart_link},
            {"action": "view", "label": "📊 Yahoo Finance", "url": yahoo_link}
        ]

        print(f"\n--- SELL ALERT: {ticker} ---")
        print(msg)
        ok = sell_notifier._send(
            title,
            msg,
            priority=3,
            tags=["trending_down", "alert"],
            click=chart_link,
            attach=attach_url,
            actions=actions
>>>>>>> aa01bf70d2412d4405fd783803a765d21c2369e3
        )
        sell_ok = sell_ok and ok

    print(f"\nBuy alerts sent: {buy_ok}")
    print(f"Sell alerts sent: {sell_ok}")

    if not buy_ok or not sell_ok:
        print("WARNING: one or more ntfy sends failed (check NTFY_TOPIC/NTFY_SERVER secrets).")


if __name__ == "__main__":
    send_alerts()
