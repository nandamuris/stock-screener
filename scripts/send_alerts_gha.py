#!/usr/bin/env python3
"""Send daily screener alerts from GitHub Actions.

Reads the latest scan data, falls back to the newest dated scan that actually
contains signals when latest.json is empty, then sends one aggregated top-5 buy
message and one aggregated top-5 sell message to ntfy.sh.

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


def format_buy(signal):
    ticker = signal.get("ticker", "?")
    score = signal.get("score", 0)
    rr = signal.get("rr_ratio", 0)
    target = signal.get("target")
    stop = signal.get("stop_loss")
    reasons = signal.get("reasons") or []
    key_reason = reasons[0] if reasons else ""
    price = price_from_stop_risk(signal)
    parts = [f"{ticker} | Score: {score}/100 | R/R: {rr:.1f}:1"]
    if price is not None:
        parts.append(f"Price: ${price:,.2f}")
    if target is not None:
        parts.append(f"Target: ${target:,.2f}")
    if stop is not None:
        parts.append(f"Stop: ${stop:,.2f}")
    parts.append(f"Key: {key_reason}")
    return "  • " + " | ".join(parts)


def format_sell(signal):
    ticker = signal.get("ticker", "?")
    score = signal.get("score", 0)
    phase = signal.get("phase", "?")
    severity = signal.get("severity", "")
    reasons = signal.get("reasons") or []
    key_reason = reasons[0] if reasons else (f"Severity: {severity}" if severity else "")
    bd = signal.get("breakdown_level")
    parts = [f"{ticker} | Score: {score}/100 | Phase: {phase}"]
    if bd is not None:
        parts.append(f"Breakdown: ${bd:,.2f}")
    parts.append(f"Key: {key_reason}")
    return "  • " + " | ".join(parts)


def build_buy_message(buys, scan_date):
    lines = [f"📈 Top 5 Buy Signals — {scan_date}"]
    for b in top_n(buys, 5):
        lines.append(format_buy(b))
    return "\n".join(lines)


def build_sell_message(sells, scan_date):
    lines = [f"📉 Top 5 Sell Signals — {scan_date}"]
    for s in top_n(sells, 5):
        lines.append(format_sell(s))
    return "\n".join(lines)


def send_alerts():
    data, buys, sells = load_scan()
    scan_date = data.get("scan_date") or data.get("generated_at", "")[:10] or "unknown"
    counts = data.get("counts") or {}
    buy_count = counts.get("buy", len(buys))
    sell_count = counts.get("sell", len(sells))
    print(f"Scan date: {scan_date} | Buys: {buy_count} | Sells: {sell_count}")

    buy_msg = build_buy_message(buys, scan_date)
    sell_msg = build_sell_message(sells, scan_date)

    print("\n--- BUY ALERT ---")
    print(buy_msg)
    print("\n--- SELL ALERT ---")
    print(sell_msg)

    # Aggregated buy alert: priority 4, tags trending_up + alert
    buy_notifier = NtfyNotifier()
    buy_title = f"📈 Top 5 Buy Signals — {scan_date}"
    buy_ok = buy_notifier._send(
        buy_title, buy_msg, priority=4, tags=["trending_up", "alert"]
    )

    # Aggregated sell alert: priority 3, tags trending_down + alert
    sell_notifier = NtfyNotifier()
    sell_title = f"📉 Top 5 Sell Signals — {scan_date}"
    sell_ok = sell_notifier._send(
        sell_title, sell_msg, priority=3, tags=["trending_down", "alert"]
    )

    print(f"\nBuy alert sent: {buy_ok}")
    print(f"Sell alert sent: {sell_ok}")

    if not buy_ok or not sell_ok:
        print("WARNING: one or more ntfy sends failed (check NTFY_TOPIC/NTFY_SERVER secrets).")


if __name__ == "__main__":
    send_alerts()
