# Daily Screener Alerts — 2026-12-15 run (scan 2026-12-12)

Scheduled run at 2026-12-15 07:40 EST. Read `data/daily_scans/latest.json` (scan_date 2026-12-12, generated 2026-12-12 02:23:31, SPY phase 1, 35 buys / 76 sells). This is the latest scan available — no 2026-12-15 scan file exists yet.

Attempted to send both consolidated alerts to ntfy.sh topic `stock-screener` via `NtfyNotifier` (buy priority 4, tags trending_up/alert; sell priority 3, tags trending_down/alert). Both sends returned False: sandbox proxy blocks ntfy.sh (`403 host is not on the allow list`, same failure as the 2026-12-12 run). Formatted alerts below for manual forwarding / next run.

## Top 5 Buy Signals (priority 4, tags: trending_up, alert)

1. DLTR | Score 98.9 | R/R 6.28:1 | Target $192.24 | SL $140.81 | Phase 2 | Good Stage 2: 9.8% above 50 SMA; SMAs rising strongly (50:0.491, 200:0.086); Inventory neutral (-0.8% QoQ)
2. DAL | Score 93.2 | R/R 6.78:1 | Target $108.29 | SL $81.79 | Phase 2 | Good Stage 2: 3.6% above 50 SMA; SMAs rising strongly (50:0.054, 200:0.084); 50 SMA Breakout (volume confirmed)
3. IDXX | Score 93.1 | R/R 10.00:1 | Target $923.75 | SL $689.26 | Phase 2 | Strong Stage 2: 12.0% above 50 SMA; SMAs rising strongly (50:0.645, 200:0.061); Inventory neutral (-0.2% QoQ)
4. EW | Score 91.3 | R/R 10.00:1 | Target $137.58 | SL $102.66 | Phase 2 | Good Stage 2: 8.6% above 50 SMA; SMAs rising strongly (50:0.392, 200:0.151); Inventory neutral (2.5% QoQ)
5. NDAQ | Score 90.0 | R/R 8.88:1 | Target $144.73 | SL $107.57 | Phase 2 | Good Stage 2: 7.3% above 50 SMA; SMAs rising strongly (50:0.334, 200:0.148); Volume heavier on up days (5.0M vs 3.8M, ratio 1.30)

ntfy title: 🟢 Top 5 BUY Signals — 2026-12-12 (35 total)

## Top 5 Sell Signals (priority 3, tags: trending_down, alert)

1. ADBE | Score 100 | Phase 4 | CRITICAL | Breakdown $237.02 | Phase 4 (Distribution), severity critical — consider reducing/exiting
2. SLB | Score 100 | Phase 4 | CRITICAL | Breakdown $49.41 | Phase 4 (Distribution), severity critical — consider reducing/exiting
3. PNC | Score 100 | Phase 4 | CRITICAL | Breakdown $220.87 | Phase 4 (Distribution), severity critical — consider reducing/exiting
4. CEG | Score 100 | Phase 4 | CRITICAL | Breakdown $261.30 | Phase 4 (Distribution), severity critical — consider reducing/exiting
5. CF | Score 100 | Phase 4 | CRITICAL | Breakdown $117.72 | Phase 4 (Distribution), severity critical — consider reducing/exiting

ntfy title: 🔴 Top 5 SELL Signals — 2026-12-12 (76 total)

## Delivery status

- Buy alert: FAILED (proxy 403, host not on allow list)
- Sell alert: FAILED (proxy 403, host not on allow list)
- To deliver: allowlist ntfy.sh in the sandbox proxy, or run `send_daily_alerts.py` / the notifier from a host with unrestricted internet. The messages above are ready to paste into ntfy topic `stock-screener`.
