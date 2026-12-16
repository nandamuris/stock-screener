#!/usr/bin/env python3
"""View paper trading performance report and open/closed trades."""

import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.trading.paper_trading import paper_tracker
from src.trading.signal_performance import signal_tracker


def main():
    print("\n" + "=" * 60)
    print("PAPER TRADING DASHBOARD")
    print("=" * 60)

    # Show performance report
    paper_tracker.print_report()

    # Show signal performance report
    signal_tracker.print_report()

    # Show open trades detail
    open_trades = paper_tracker.get_open_trades()
    if open_trades:
        print("\n" + "=" * 60)
        print("OPEN PAPER TRADES")
        print("=" * 60)
        print(f"{'Ticker':<8} {'Entry':<10} {'Stop Loss':<10} {'Target':<10} {'Shares':<8} {'Position $':<12} {'Risk $':<10} {'Score':<6}")
        print("-" * 60)
        for t in open_trades:
            print(
                f"{t.ticker:<8} "
                f"${t.entry_price:<9.2f} "
                f"${t.stop_loss:<9.2f} "
                f"${t.target:<9.2f} "
                f"{t.shares:<8} "
                f"${t.position_value:<11,.2f} "
                f"${t.risk_dollar:<9.2f} "
                f"{t.signal_score:<6}"
            )
        print("=" * 60 + "\n")

    # Show recent closed trades
    closed_trades = paper_tracker.get_closed_trades()
    if closed_trades:
        print("\n" + "=" * 60)
        print("RECENT CLOSED PAPER TRADES (last 10)")
        print("=" * 60)
        print(f"{'Ticker':<8} {'Entry':<10} {'Exit':<10} {'P&L $':<10} {'P&L %':<8} {'R':<6} {'Exit Type':<15} {'Date':<12}")
        print("-" * 60)
        recent = closed_trades[-10:]
        for t in recent:
            pnl = t.pnl_dollar or 0
            pnl_pct = t.pnl_pct or 0
            r = t.r_multiple or 0
            exit_date = t.exit_date or 'N/A'
            exit_type = t.exit_type or 'N/A'
            print(
                f"{t.ticker:<8} "
                f"${t.entry_price:<9.2f} "
                f"${(t.exit_price or 0):<9.2f} "
                f"${pnl:<9,.2f} "
                f"{pnl_pct:<+7.2f}% "
                f"{r:<6} "
                f"{exit_type:<15} "
                f"{exit_date:<12}"
            )
        print("=" * 60 + "\n")

    # Show where data is stored
    print(f"\nData file: data/paper_trading/paper_trades.json")
    print(f"Signal file: data/signal_performance/signal_performance.json")


if __name__ == '__main__':
    main()
