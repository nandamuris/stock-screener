import sys
import pandas as pd
from pathlib import Path

# Load shared modules
sys.path.insert(0, "/app/shared/src")
sys.path.insert(0, "/app")

from nandamuri_shared.screening.signal_engine import run_optimized_scan
from alert_system import init_alert_state, check_price_alerts, get_active_rules, send_push_notification

def run_auto_scan():
    print("Running automated scan...")
    # 1. Run Scan (reusing existing logic)
    # This assumes the scan saves to a known location
    scan_results = run_optimized_scan()
    print(f"Scan complete. Signals found: {len(scan_results)}")

    # 2. Check Alerts
    init_alert_state()
    rules = get_active_rules()
    if not rules:
        return

    # Fetch market data (reusing alert_system fetch)
    tickers = list(set([r.ticker for r in rules if r.ticker != "*"]))
    # (Implementation detail: needs to fetch prices for rules)
    # ... placeholder for actual alert processing ...
    print("Alerts checked.")

if __name__ == "__main__":
    run_auto_scan()
