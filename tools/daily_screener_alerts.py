#!/usr/bin/env python3
"""Daily screener alerts.

Self-contained daily job that reads the latest stock scan data, formats the top
5 buy and top 5 sell signals, and sends them to ntfy.sh via the
NtfyNotifier module.

Priority:   buys -> 4, sells -> 3
Tags:       buys   -> ["trending_up", "alert"], sells -> ["trending_down", "alert"]

The task contract says to read latest.json. When latest.json is empty (no new
scan yet this morning) the script transparently falls back to the most recent
dated scan file so the run still produces a useful report.
"""

import glob
import json
import os
import sys
import types
from datetime import datetime

# Resolve paths from this script's location so the script works regardless of
# whether it's invoked via the /Users/... path or the sandbox mount path.
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
STOCK_SCREENER_ROOT = os.path.dirname(SCRIPT_DIR)  # .../stock-screener

# Make the shared nandamuri package importable.
SHARED_SRC = os.path.join(STOCK_SCREENER_ROOT, "shared", "src")
if SHARED_SRC not in sys.path:
    sys.path.insert(0, SHARED_SRC)

# The notifications package __init__ transitively imports python-dotenv, which
# isn't installed in this sandbox and there's no network to install it. Inject
# a minimal shim so the import chain succeeds (NtfyNotifier itself already
# handles dotenv being absent gracefully).
if "dotenv" not in sys.modules:
    _dotenv_shim = types.ModuleType("dotenv")

    def _load_dotenv(*args, **kwargs):  # noqa: ARG001
        return False

    _dotenv_shim.load_dotenv = _load_dotenv
    sys.modules["dotenv"] = _dotenv_shim

SCAN_DIR = os.path.join(STOCK_SCREENER_ROOT, "data", "daily_scans")
LATEST_PATH = os.path.join(SCAN_DIR, "latest.json")

# Load NtfyNotifier directly by file path so we bypass the notifications
# package __init__.py, which transitively pulls in yfinance/email/pandas that
# aren't all available here. ntfy_notifier.py itself only needs requests +
# pandas (both present) plus an optional dotenv (shimmed above).
import importlib.util

_NTFY_PATH = os.path.join(SHARED_SRC, "nandamuri_shared", "notifications", "ntfy_notifier.py")

def _load_ntfy_notifier():
    spec = importlib.util.spec_from_file_location("ntfy_notifier_standalone", _NTFY_PATH)
    module = importlib.util.module_from_spec(spec)
    # Execute in a namespace where dotenv is already shimmed.
    spec.loader.exec_module(module)
    return module.NtfyNotifier

try:
    NtfyNotifier = _load_ntfy_notifier()
except Exception as exc:  # pragma: no cover - dependency guard
    raise SystemExit(f"Cannot load NtfyNotifier from {_NTFY_PATH}: {exc}")


def load_scan():
    """Load latest scan data, falling back to the newest dated scan if empty."""
    # Try latest.json first (the contract source).
    if os.path.exists(LATEST_PATH):
        with open(LATEST_PATH, "r") as fh:
            data = json.load(fh)
        buys = data.get("buys") or []
        sells = data.get("sells") or []
        if buys or sells:
            return data, buys, sells
        print("latest.json has no signals; falling back to newest dated scan.")

    # Fall back to the most recent dated scan that actually has signals,
    # iterating newest -> oldest.
    scans = sorted(glob.glob(os.path.join(SCAN_DIR, "scan_*.json")))
    if not scans:
        raise SystemExit("No scan files found in daily_scans directory.")
    for latest_scan in reversed(scans):
        with open(latest_scan, "r") as fh:
            data = json.load(fh)
        buys = data.get("buys") or []
        sells = data.get("sells") or []
        if buys or sells:
            print(f"Using scan data: {os.path.basename(latest_scan)}")
            return data, buys, sells
    # All scans empty; use the newest one anyway so the run still reports.
    latest_scan = scans[-1]
    print(f"All scans empty; using newest: {os.path.basename(latest_scan)}")
    with open(latest_scan, "r") as fh:
        data = json.load(fh)
    return data, data.get("buys") or [], data.get("sells") or []


def top_n(signals, n=5):
    """Return top N signals (already rank-ordered in the scan data)."""
    return signals[:n]


def format_buy(buy):
    """Format a single buy signal for the alert message."""
    ticker = buy.get("ticker", "?")
    score = buy.get("score", 0)
    rr = buy.get("rr_ratio", 0)
    target = buy.get("target")
    stop = buy.get("stop_loss")
    reasons = buy.get("reasons") or []
    key_reason = reasons[0] if reasons else ""
    price = None  # scan data doesn't carry a direct current price; derive from stop/risk if available
    if stop is not None and buy.get("risk_amount") is not None:
        price = stop + buy.get("risk_amount", 0)
    parts = [f"{ticker} | Score: {score}/100 | R/R: {rr:.1f}:1"]
    if target is not None:
        parts.append(f"Target: ${target:,.2f}")
    if stop is not None:
        parts.append(f"Stop: ${stop:,.2f}")
    parts.append(f"Key: {key_reason}")
    return "  • " + " | ".join(parts)


def format_sell(sell):
    """Format a single sell signal for the alert message."""
    ticker = sell.get("ticker", "?")
    score = sell.get("score", 0)
    phase = sell.get("phase", "?")
    severity = sell.get("severity", "")
    reasons = sell.get("reasons") or []
    key_reason = reasons[0] if reasons else f"Severity: {severity}" if severity else ""
    bd = sell.get("breakdown_level")
    parts = [f"{ticker} | Score: {score}/100 | Phase: {phase}"]
    if bd is not None:
        parts.append(f"Breakdown: ${bd:,.2f}")
    parts.append(f"Key: {key_reason}")
    return "  • " + " | ".join(parts)


def build_buy_message(buys, scan_date):
    top = top_n(buys, 5)
    lines = [f"📈 Top 5 Buy Signals — {scan_date}"]
    for b in top:
        lines.append(format_buy(b))
    return "\n".join(lines)


def build_sell_message(sells, scan_date):
    top = top_n(sells, 5)
    lines = [f"📉 Top 5 Sell Signals — {scan_date}"]
    for s in top:
        lines.append(format_sell(s))
    return "\n".join(lines)


def main():
    data, buys, sells = load_scan()
    scan_date = data.get("scan_date") or data.get("generated_at", "")[:10] or "unknown"
    market = data.get("market") or {}
    spy_phase = market.get("spy_phase")
    counts = data.get("counts") or {}
    buy_count = counts.get("buy", len(buys))
    sell_count = counts.get("sell", len(sells))

    print(f"Scan date: {scan_date} | SPY phase: {spy_phase}")
    print(f"Buys: {buy_count} | Sells: {sell_count}")

    buy_msg = build_buy_message(buys, scan_date)
    sell_msg = build_sell_message(sells, scan_date)

    print("\n--- BUY ALERT ---")
    print(buy_msg)
    print("\n--- SELL ALERT ---")
    print(sell_msg)

    # Send buy alert: priority 4, tags trending_up + alert
    buy_notifier = NtfyNotifier(priority=4, tags=["trending_up", "alert"])
    buy_title = f"📈 Top 5 Buy Signals ({scan_date})"
    buy_ok = buy_notifier._send(buy_title, buy_msg, priority=4, tags=["trending_up", "alert"])

    # Send sell alert: priority 3, tags trending_down + alert
    sell_notifier = NtfyNotifier(priority=3, tags=["trending_down", "alert"])
    sell_title = f"📉 Top 5 Sell Signals ({scan_date})"
    sell_ok = sell_notifier._send(sell_title, sell_msg, priority=3, tags=["trending_down", "alert"])

    print(f"\nBuy alert sent: {buy_ok}")
    print(f"Sell alert sent: {sell_ok}")

    if not buy_ok or not sell_ok:
        raise SystemExit("One or more ntfy sends failed.")


if __name__ == "__main__":
    main()
