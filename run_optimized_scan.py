#!/usr/bin/env python3
"""Optimized full market scanner with parallel processing.

This version uses parallel workers to achieve 10-25 TPS safely while
avoiding rate limits through:
- Thread pool with 5 workers
- Per-worker rate limiting (0.2s = 5 TPS each)
- Adaptive backoff on errors
- Session pooling

Expected runtime: 15-30 minutes for 3,800+ stocks

Usage:
    python run_optimized_scan.py
    python run_optimized_scan.py --workers 10  # Faster but riskier
    python run_optimized_scan.py --conservative  # Slower but safer (3 workers)
"""

# --- bootstrap nandamuri_shared on sys.path so it runs anywhere ---
import sys
from pathlib import Path
SHARED_SRC = Path(__file__).resolve().parent / "shared" / "src"
if SHARED_SRC.exists():
    sys.path.insert(0, str(SHARED_SRC))
else:
    # Fallback for when running from repo root in CI
    fallback = Path.cwd() / "shared" / "src"
    if fallback.exists():
        sys.path.insert(0, str(fallback))

import json
import pandas as pd
import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

from nandamuri_shared.simulation.json_writer import write_scan_json, rebuild_index
from nandamuri_shared.screening.optimized_batch_processor import OptimizedBatchProcessor
from nandamuri_shared.screening.benchmark import (
    analyze_spy_trend,
    calculate_market_breadth,
    format_benchmark_summary,
    should_generate_signals
)
from nandamuri_shared.screening.signal_engine import score_buy_signal, score_sell_signal
try:
    from nandamuri_shared.screening.signal_engine import calculate_trailing_stop
except ImportError:
    calculate_trailing_stop = None

try:
    from nandamuri_shared.trading.paper_trading import paper_tracker
    from nandamuri_shared.trading.signal_performance import signal_tracker
    from nandamuri_shared.trading.sector_rotation import sector_analyzer
    _TRADING_AVAILABLE = True
except ImportError:
    _TRADING_AVAILABLE = False
    paper_tracker = None
    signal_tracker = None
    sector_analyzer = None
from nandamuri_shared.data.enhanced_fundamentals import EnhancedFundamentalsFetcher
from nandamuri_shared.notifications.ntfy_notifier import NtfyNotifier, create_notifier_from_env

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def save_report(results, buy_signals, sell_signals, spy_analysis, breadth, output_dir="./data/daily_scans"):
    """Save comprehensive report."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    date_str = datetime.now().strftime('%Y-%m-%d')

    # ===== FULL UNIVERSE CSV - ALL ANALYZED STOCKS =====
    full_rows = []
    for analysis in results.get('analyses', []):
        ticker = analysis['ticker']
        pi = analysis.get('phase_info', {})
        current_price = analysis.get('current_price', 0)
        
        phase = pi.get('phase', 0)
        criteria = pi.get('criteria', {})
        passed = sum(1 for v in criteria.values() if v)
        
        row = {
            'ticker': ticker,
            'current_price': current_price,
            'phase': phase,
            'phase_name': {1:'Base',2:'Uptrend',3:'Top',4:'Decline'}.get(phase, 'Unknown'),
            'criteria_passed': f"{passed}/8",
            'criteria_details': json.dumps(criteria),
            'sma_50': pi.get('sma_50', 0),
            'sma_150': pi.get('sma_150', 0),
            'sma_200': pi.get('sma_200', 0),
            'price_vs_sma50_pct': round((current_price/pi.get('sma_50',1)-1)*100, 1) if pi.get('sma_50') else 0,
            'price_vs_sma200_pct': round((current_price/pi.get('sma_200',1)-1)*100, 1) if pi.get('sma_200') else 0,
            'week_52_high': pi.get('week_52_high', 0),
            'week_52_low': pi.get('week_52_low', 0),
            'distance_from_high_pct': pi.get('distance_from_52w_high_pct', 0),
            'distance_from_low_pct': pi.get('distance_from_52w_low_pct', 0),
            'volume_ratio': pi.get('volume_ratio', 0),
            'rs_slope': pi.get('rs_slope', 0),
            'buy_signal': False,
            'sell_signal': False,
            'buy_score': 0,
            'sell_score': 0,
        }
        
        # Check if this ticker has a buy/sell signal
        for bs in buy_signals:
            if bs['ticker'] == ticker:
                row['buy_signal'] = True
                row['buy_score'] = bs.get('score', 0)
                break
        for ss in sell_signals:
            if ss['ticker'] == ticker:
                row['sell_signal'] = True
                row['sell_score'] = ss.get('score', 0)
                break
        
        full_rows.append(row)
    
    # Save full universe CSV
    full_df = pd.DataFrame(full_rows)
    full_path = Path(output_dir) / f"full_universe_{timestamp}.csv"
    full_df.to_csv(full_path, index=False)
    logger.info(f"Full universe saved: {full_path} ({len(full_df)} stocks)")
    
    # Also save latest
    latest_full = Path(output_dir) / "latest_full_universe.csv"
    full_df.to_csv(latest_full, index=False)

    output = []
    output.append("="*80)
    output.append("OPTIMIZED FULL MARKET SCAN - ALL US STOCKS")
    output.append(f"Scan Date: {date_str}")
    output.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    output.append("="*80)
    output.append("")

    # Stats
    output.append("SCANNING STATISTICS")
    output.append("-"*80)
    output.append(f"Total Universe: {results['total_processed']:,} stocks")
    output.append(f"Analyzed: {results['total_analyzed']:,} stocks")
    output.append(f"Processing Time: {results['processing_time_seconds']/60:.1f} minutes")
    output.append(f"Actual TPS: {results['actual_tps']:.2f}")

    error_rate = results['error_rate'] * 100
    if error_rate < 1:
        error_emoji = "🟢"
    elif error_rate < 5:
        error_emoji = "🟡"
    else:
        error_emoji = "🔴"
    output.append(f"{error_emoji} Error Rate: {error_rate:.2f}%")

    # Buy/Sell signal counts with emoji
    if len(buy_signals) > 0:
        output.append(f"🟢 Buy Signals: {len(buy_signals)}")
    else:
        output.append(f"Buy Signals: {len(buy_signals)}")

    if len(sell_signals) > 0:
        output.append(f"🔴 Sell Signals: {len(sell_signals)}")
    else:
        output.append(f"Sell Signals: {len(sell_signals)}")
    output.append("")

    # Benchmark
    output.append(format_benchmark_summary(spy_analysis, breadth))
    output.append("")

    # Buy signals
    output.append("="*80)
    output.append(f"🟢 TOP BUY SIGNALS (Score >= 70) - {len(buy_signals)} Total")
    output.append("="*80)
    output.append("")

    if buy_signals:
        for i, signal in enumerate(buy_signals[:50], 1):
            score = signal['score']
            # Score-based emoji (green/yellow with star for exceptional)
            if score >= 90:
                score_emoji = "⭐"  # Exceptional - star
            elif score >= 80:
                score_emoji = "🟢"  # Very good - green
            elif score >= 70:
                score_emoji = "🟢"  # Good - green
            else:
                score_emoji = "🟡"  # Borderline - yellow

            output.append(f"\n{'#'*80}")
            output.append(f"{score_emoji} BUY #{i}: {signal['ticker']} | Score: {signal['score']}/125")
            output.append(f"{'#'*80}")
            output.append(f"Phase: {signal['phase']}")

            # Entry quality with emoji
            entry_quality = signal.get('entry_quality', 'Unknown')
            if entry_quality == 'Good':
                output.append(f"🟢 Entry Quality: {entry_quality}")
            elif entry_quality == 'Extended':
                output.append(f"🟡 Entry Quality: {entry_quality}")
            else:
                output.append(f"🔴 Entry Quality: {entry_quality}")

            # CRITICAL: Stop loss and R/R ratio
            if signal.get('stop_loss'):
                output.append(f"Stop Loss: ${signal['stop_loss']:.2f}")
                details = signal.get('details', {})
                risk_amt = details.get('risk_amount', 0)
                reward_amt = details.get('reward_amount', 0)
                rr_ratio = signal.get('risk_reward_ratio', 0)
                # R/R ratio emoji
                if rr_ratio >= 3:
                    rr_emoji = "🟢"  # Excellent R/R
                elif rr_ratio >= 2:
                    rr_emoji = "🟢"  # Good R/R
                else:
                    rr_emoji = "🟡"  # Poor R/R
                output.append(f"{rr_emoji} Risk/Reward: {rr_ratio:.1f}:1 (Risk ${risk_amt:.2f}, Reward ${reward_amt:.2f})")

            if signal.get('breakout_price'):
                output.append(f"Breakout: ${signal['breakout_price']:.2f}")

            details = signal.get('details', {})
            if 'rs_slope' in details and details['rs_slope'] is not None:
                rs_slope = details['rs_slope']
                if rs_slope > 0.5:
                    rs_emoji = "🟢"  # Strong RS
                elif rs_slope > 0:
                    rs_emoji = "🟡"  # Positive RS
                else:
                    rs_emoji = "🔴"  # Weak RS
                output.append(f"{rs_emoji} RS: {rs_slope:.3f}")
            if 'volume_ratio' in details:
                vol_ratio = details['volume_ratio']
                # Volume emoji
                if vol_ratio > 1.5:
                    vol_emoji = "🟢"  # High volume
                elif vol_ratio > 1.0:
                    vol_emoji = "🟡"  # Above average
                else:
                    vol_emoji = "🔴"  # Low volume
                output.append(f"{vol_emoji} Volume: {vol_ratio:.1f}x")

            # VCP pattern details if detected
            vcp_data = details.get('vcp_data')
            if vcp_data:
                vcp_quality = vcp_data.get('quality', 0)
                contractions = vcp_data.get('contractions', 0)
                pattern = vcp_data.get('pattern', 'N/A')

                if vcp_quality >= 80:
                    vcp_emoji = "⭐"  # Exceptional VCP
                elif vcp_quality >= 60:
                    vcp_emoji = "🟢"  # Good VCP
                elif vcp_quality >= 50:
                    vcp_emoji = "🟡"  # Marginal VCP
                else:
                    vcp_emoji = "🟡"  # Partial pattern

                if vcp_quality >= 50:
                    output.append(f"{vcp_emoji} VCP: {pattern} (quality: {vcp_quality:.0f}/100)")

            output.append("\nKey Reasons:")
            for reason in signal['reasons'][:7]:  # Show 7 instead of 5
                output.append(f"  • {reason}")

            if signal.get('fundamental_snapshot'):
                output.append(signal['fundamental_snapshot'])

        if len(buy_signals) > 50:
            output.append(f"\n{'='*80}")
            output.append(f"ADDITIONAL BUYS ({len(buy_signals)-50} more)")
            output.append(f"{'='*80}\n")
            remaining = [s['ticker'] for s in buy_signals[50:]]
            for i in range(0, len(remaining), 10):
                output.append(", ".join(remaining[i:i+10]))
    else:
        output.append("✗ NO BUY SIGNALS TODAY")

    # Sell signals
    output.append(f"\n\n{'='*80}")
    output.append(f"🔴 TOP SELL SIGNALS (Score >= 60) - {len(sell_signals)} Total")
    output.append(f"{'='*80}")
    output.append("")

    if sell_signals:
        for i, signal in enumerate(sell_signals[:30], 1):
            score = signal['score']
            severity = signal['severity']

            # Severity emoji (red/yellow with alarm for critical)
            if severity == 'critical':
                severity_emoji = "🚨"  # Critical - alarm
            elif severity == 'high':
                severity_emoji = "🔴"  # High - red
            else:
                severity_emoji = "🟡"  # Moderate - yellow

            # Score emoji (higher score = more urgent to sell)
            if score >= 80:
                score_emoji = "🚨"  # Very urgent - alarm
            elif score >= 70:
                score_emoji = "🔴"  # Urgent - red
            else:
                score_emoji = "🟡"  # Warning - yellow

            output.append(f"\n{'#'*80}")
            output.append(f"{score_emoji} SELL #{i}: {signal['ticker']} | Score: {signal['score']}/110")
            output.append(f"{'#'*80}")
            output.append(f"Phase: {signal['phase']} | {severity_emoji} Severity: {severity.upper()}")
            if signal.get('breakdown_level'):
                output.append(f"Breakdown: ${signal['breakdown_level']:.2f}")
            details = signal.get('details', {})
            if 'rs_slope' in details and details['rs_slope'] is not None:
                rs_slope = details['rs_slope']
                if rs_slope < -0.5:
                    rs_emoji = "🔴"  # Very weak RS
                elif rs_slope < 0:
                    rs_emoji = "🟡"  # Weak RS
                else:
                    rs_emoji = "🟢"  # Still positive RS (unusual for sell)
                output.append(f"{rs_emoji} RS: {rs_slope:.3f}")
            output.append("\nSell Reasons:")
            for reason in signal['reasons'][:5]:
                output.append(f"  • {reason}")

            if signal.get('fundamental_snapshot'):
                output.append(signal['fundamental_snapshot'])

        if len(sell_signals) > 30:
            output.append(f"\n{'='*80}")
            output.append(f"ADDITIONAL SELLS ({len(sell_signals)-30} more)")
            output.append(f"{'='*80}\n")
            remaining = [s['ticker'] for s in sell_signals[30:]]
            for i in range(0, len(remaining), 10):
                output.append(", ".join(remaining[i:i+10]))
    else:
        output.append("✗ NO SELL SIGNALS TODAY")

    output.append(f"\n\n{'='*80}")
    output.append("END OF SCAN")
    output.append(f"{'='*80}\n")

    report_text = "\n".join(output)

    # Save
    filepath = Path(output_dir) / f"optimized_scan_{timestamp}.txt"
    with open(filepath, 'w') as f:
        f.write(report_text)

    latest_path = Path(output_dir) / "latest_optimized_scan.txt"
    with open(latest_path, 'w') as f:
        f.write(report_text)

    logger.info(f"Report saved: {filepath}")

    # --- Structured JSON output (for Pages + simulation) ---
    def _buy_to_json(rank, s):
        details = s.get('details', {}) or {}
        breakout = s.get('breakout_price')
        reward = details.get('reward_amount')
        risk = details.get('risk_amount')
        stop = s.get('stop_loss')
        if breakout is not None and reward is not None:
            target = breakout + reward
        elif stop is not None and risk is not None and reward is not None:
            target = stop + risk + reward
        else:
            target = None
        return {
            "rank": rank, "ticker": s.get('ticker'), "score": s.get('score'),
            "phase": s.get('phase'), "entry_quality": s.get('entry_quality'),
            "stop_loss": stop, "breakout": breakout,
            "risk_amount": risk, "reward_amount": reward,
            "rr_ratio": s.get('risk_reward_ratio'), "target": target,
            "rs_slope": details.get('rs_slope'), "volume_ratio": details.get('volume_ratio'),
            "reasons": list(s.get('reasons', []))[:7],
        }

    def _sell_to_json(rank, s):
        return {
            "rank": rank, "ticker": s.get('ticker'), "score": s.get('score'),
            "phase": s.get('phase'), "severity": s.get('severity'),
            "breakdown_level": s.get('breakdown_level'),
        }

    parsed = {
        "scan_date": date_str,
        "generated_at": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        "market": {
            "spy_phase": spy_analysis.get('phase') if isinstance(spy_analysis, dict) else None,
        },
        "buys": [_buy_to_json(i, s) for i, s in enumerate(buy_signals, 1)],
        "sells": [_sell_to_json(i, s) for i, s in enumerate(sell_signals, 1)],
    }
    write_scan_json(parsed, output_dir=output_dir)
    rebuild_index(output_dir=output_dir)

    print(report_text)

    return filepath


def main():
    parser = argparse.ArgumentParser(description='Optimized Full Market Scanner')
    parser.add_argument('--workers', type=int, default=3, help='Parallel workers (default: 3)')
    parser.add_argument('--delay', type=float, default=0.5, help='Delay per worker (default: 0.5s)')
    parser.add_argument('--conservative', action='store_true', help='Ultra-conservative mode (2 workers, 1.0s delay)')
    parser.add_argument('--aggressive', action='store_true', help='Faster mode (5 workers, 0.3s delay) - MAY HIT RATE LIMITS!')
    parser.add_argument('--resume', action='store_true', help='Resume from progress')
    parser.add_argument('--clear-progress', action='store_true', help='Clear progress')
    parser.add_argument('--test-mode', action='store_true', help='Test with 100 stocks')
    parser.add_argument('--min-price', type=float, default=5.0, help='Min price')
    parser.add_argument('--min-volume', type=int, default=100000, help='Min volume')
    parser.add_argument('--use-fmp', action='store_true', help='Use FMP for enhanced fundamentals on buy signals')
    parser.add_argument('--git-storage', action='store_true', help='Use Git-based storage for fundamentals (recommended)')
    parser.add_argument('--account-equity', type=float, default=100000, help='Account equity for position sizing (default: 100000)')
    parser.add_argument('--risk-per-trade', type=float, default=0.01, help='Risk per trade as fraction (default: 0.01 = 1%%)')
    parser.add_argument('--max-position-size', type=float, default=0.20, help='Max position size as fraction (default: 0.20 = 20%%)')
    parser.add_argument('--no-earnings-filter', action='store_true', help='Disable earnings blackout filter')
    parser.add_argument('--enable-trailing-stop', action='store_true', help='Enable trailing stop recommendations')

    args = parser.parse_args()

    # Load position sizing from env if not overridden
    import os
    from dotenv import load_dotenv
    load_dotenv()
    if 'ACCOUNT_EQUITY' in os.environ and args.account_equity == 100000:
        args.account_equity = float(os.environ['ACCOUNT_EQUITY'])
    if 'RISK_PER_TRADE' in os.environ:
        args.risk_per_trade = float(os.environ['RISK_PER_TRADE'])
    if 'MAX_POSITION_SIZE' in os.environ:
        args.max_position_size = float(os.environ['MAX_POSITION_SIZE'])
    if 'ENABLE_EARNINGS_FILTER' in os.environ:
        args.no_earnings_filter = os.environ['ENABLE_EARNINGS_FILTER'].lower() != 'true'
    if 'ENABLE_TRAILING_STOP' in os.environ:
        args.enable_trailing_stop = os.environ['ENABLE_TRAILING_STOP'].lower() == 'true'

    # Presets
    if args.conservative:
        args.workers = 2
        args.delay = 1.0
        logger.info("Ultra-conservative mode: 2 workers, 1.0s delay (~2 TPS)")
    elif args.aggressive:
        args.workers = 5
        args.delay = 0.3
        logger.warning("Aggressive mode: 5 workers, 0.3s delay (~17 TPS) - MAY HIT RATE LIMITS!")

    effective_tps = args.workers / args.delay
    logger.info(f"Configuration: {args.workers} workers × {1/args.delay:.1f} TPS = ~{effective_tps:.1f} TPS effective")

    # Initialize enhanced fundamentals fetcher
    fundamentals_fetcher = EnhancedFundamentalsFetcher()
    if args.use_fmp and fundamentals_fetcher.fmp_available:
        logger.info("FMP enabled - will use for buy signal fundamentals")
    elif args.use_fmp:
        logger.warning("--use-fmp specified but FMP_API_KEY not set. Using yfinance only.")

    try:
        # Fetch universe from config.yaml (S&P 500)
        import yaml
        with open("config.yaml", "r") as f:
            config = yaml.safe_load(f)
        tickers = config.get("stock_universe", [])
        if not tickers:
            logger.error("No stock_universe found in config.yaml")
            sys.exit(1)
        logger.info(f"Using S&P 500 universe from config: {len(tickers)} stocks")

        if args.test_mode:
            tickers = tickers[:5]
            logger.info(f"TEST MODE: {len(tickers)} stocks")

        # Initialize processor
        processor = OptimizedBatchProcessor(
            max_workers=args.workers,
            rate_limit_delay=args.delay,
            use_git_storage=args.git_storage
        )

        if args.git_storage:
            logger.info("Git-based fundamental storage enabled - 74% API call reduction!")

        if args.clear_progress:
            processor.clear_progress()

        # Process
        results = processor.process_batch_parallel(
            tickers,
            resume=args.resume,
            min_price=args.min_price,
            min_volume=args.min_volume
        )

        if 'error' in results:
            logger.error(results['error'])
            sys.exit(1)

        # Analysis
        logger.info("Generating signals...")
        spy_analysis = analyze_spy_trend(processor.spy_data, processor.spy_price)
        breadth = calculate_market_breadth(results['phase_results'])
        signal_rec = should_generate_signals(spy_analysis, breadth)

        # ====================================================================
        # AUTO-CLOSE OPEN PAPER TRADES
        # Check if any open trades hit stop loss or target with latest prices
        # ====================================================================
        price_data_map = {}
        current_prices = {}
        for analysis in results.get('analyses', []):
            if 'price_data' in analysis:
                price_data_map[analysis['ticker']] = analysis['price_data']
                current_prices[analysis['ticker']] = analysis['current_price']

        # Auto-close using daily OHLCV data (catches intraday stop/target hits)
        if _TRADING_AVAILABLE and paper_tracker is not None:
            open_before = len(paper_tracker.get_open_trades())
            if price_data_map:
                date_str = datetime.now().strftime('%Y-%m-%d')
                paper_tracker.update_daily_prices(price_data_map, date_str)
            open_after = len(paper_tracker.get_open_trades())
            auto_closed = open_before - open_after
            if auto_closed > 0:
                logger.info(f"AUTO-CLOSED {auto_closed} paper trades (stop loss or target hit)")

        # Sector rotation analysis
        if _TRADING_AVAILABLE and sector_analyzer is not None and price_data_map and processor.spy_data is not None:
            sector_analyzer.calculate_sector_strength(
                price_data_map,
                processor.spy_data,
                lookback_days=20
            )

        # Buy signals
        buy_signals = []
        earnings_blocked_count = 0
        if signal_rec['should_generate_buys']:
            for analysis in results['analyses']:
                if analysis['phase_info']['phase'] in [1, 2]:
                    signal = score_buy_signal(
                        ticker=analysis['ticker'],
                        price_data=analysis['price_data'],
                        current_price=analysis['current_price'],
                        phase_info=analysis['phase_info'],
                        rs_series=analysis['rs_series'],
                        fundamentals=analysis.get('quarterly_data'),  # Pass raw quarterly data, not analyzed
                        vcp_data=analysis.get('vcp_data'),  # Added VCP data
                        account_equity=args.account_equity,
                        risk_per_trade=args.risk_per_trade,
                        max_position_size=args.max_position_size,
                        check_earnings=not args.no_earnings_filter,
                        acknowledged=False
                    )
                    # Track earnings-blocked signals separately
                    if not signal['is_buy'] and signal.get('earnings_blackout', {}).get('in_blackout'):
                        earnings_blocked_count += 1
                        logger.info(f"  ⚠ {analysis['ticker']} blocked by earnings filter: {signal.get('earnings_blackout', {}).get('reason', '')}")
                    if signal['is_buy']:
                        # Sector rotation check - filter out lagging sectors
                        if _TRADING_AVAILABLE and sector_analyzer is not None:
                            sector_info = sector_analyzer.get_sector_score(analysis['ticker'])
                            signal['sector_info'] = sector_info

                        # Use FMP for enhanced snapshot if requested and available
                        signal['fundamental_snapshot'] = fundamentals_fetcher.create_snapshot(
                            analysis['ticker'],
                            quarterly_data=analysis.get('quarterly_data', {}),
                            use_fmp=args.use_fmp
                        )

                        # Add trailing stop recommendation if enabled
                        if args.enable_trailing_stop and calculate_trailing_stop is not None:
                            signal['trailing_stop'] = calculate_trailing_stop(
                                current_price=analysis['current_price'],
                                highest_close_since_entry=analysis['price_data']['Close'].max(),
                                trailing_stop_pct=float(os.environ.get('TRAILING_STOP_PCT', '0.10'))
                            )

                        # Record signal for performance tracking
                        signal_id = None
                        if _TRADING_AVAILABLE and signal_tracker is not None:
                            signal_id = signal_tracker.record_signal(
                                ticker=analysis['ticker'],
                                signal_type='buy',
                                score=signal['score'],
                                phase=signal['phase'],
                                entry_price=signal['current_price'],
                                stop_loss=signal.get('stop_loss'),
                                target=signal.get('details', {}).get('reward_target'),
                                reason=signal.get('reasons', [None])[0],
                                details=signal.get('details', {}),
                                market_phase=spy_analysis.get('phase') if isinstance(spy_analysis, dict) else None,
                            )
                        signal['signal_id'] = signal_id

                        # Open paper trade
                        pos_sizing = signal.get('position_sizing')
                        if _TRADING_AVAILABLE and paper_tracker is not None and pos_sizing:
                            paper_tracker.open_trade(
                                ticker=analysis['ticker'],
                                entry_price=signal['current_price'],
                                entry_date=datetime.now().strftime('%Y-%m-%d'),
                                stop_loss=signal.get('stop_loss', 0),
                                target=signal.get('details', {}).get('reward_target', 0),
                                shares=int(pos_sizing.get('shares', 0)),
                                position_value=pos_sizing.get('position_value', 0),
                                risk_dollar=pos_sizing.get('risk_dollar', 0),
                                signal_score=signal['score'],
                                phase=signal['phase'],
                                reason=signal.get('reasons', [None])[0] or 'Technical breakout',
                                trade_id=signal_id,
                            )

                        buy_signals.append(signal)

        buy_signals = sorted(buy_signals, key=lambda x: x['score'], reverse=True)

        # Sell signals
        sell_signals = []
        if signal_rec['should_generate_sells']:
            for analysis in results['analyses']:
                if analysis['phase_info']['phase'] in [3, 4]:
                    signal = score_sell_signal(
                        ticker=analysis['ticker'],
                        price_data=analysis['price_data'],
                        current_price=analysis['current_price'],
                        phase_info=analysis['phase_info'],
                        rs_series=analysis['rs_series'],
                        fundamentals=analysis.get('quarterly_data'),  # Pass raw quarterly data, not analyzed
                        check_earnings=not args.no_earnings_filter,
                        acknowledged=False
                    )
                    if signal['is_sell']:
                        # Add fundamental snapshot
                        signal['fundamental_snapshot'] = fundamentals_fetcher.create_snapshot(
                            analysis['ticker'],
                            quarterly_data=analysis.get('quarterly_data', {}),
                            use_fmp=args.use_fmp
                        )
                        sell_signals.append(signal)

        sell_signals = sorted(sell_signals, key=lambda x: x['score'], reverse=True)

        if earnings_blocked_count > 0:
            logger.info(f"Earnings filter blocked {earnings_blocked_count} stocks from buy signals")

        logger.info(f"DEBUG: buy_signals={len(buy_signals)}, sell_signals={len(sell_signals)}")
        logger.info(f"DEBUG: signal_rec={signal_rec}")

        # Report
        save_report(results, buy_signals, sell_signals, spy_analysis, breadth)

        # Send ntfy notifications (if enabled)
        enable_ntfy = os.getenv('ENABLE_NTFY', 'true').strip().lower() in ('true', '1', 'yes', '')
        logger.info(f"NTFY check: ENABLE_NTFY={os.getenv('ENABLE_NTFY', 'NOT_SET')}, enable_ntfy={enable_ntfy}")
        if enable_ntfy:
            logger.info("Sending ntfy notifications...")
            try:
                notifier = create_notifier_from_env()

                # Send buy signals
                for buy in buy_signals:
                    details = buy.get('details', {})
                    _price = buy.get('current_price') or (buy.get('stop_loss') or 0) + (buy.get('risk_amount') or 0)
                    logger.info(f"ntfy buy: {buy['ticker']} price={_price}")
                    notifier.send_buy_signal(
                        ticker=buy['ticker'],
                        price=_price,
                        stop_loss=buy.get('stop_loss') or 0,
                        target=buy.get('details', {}).get('reward_target') or _price * 1.3,
                        score=int(buy['score']),
                        reason=buy['reasons'][0] if buy['reasons'] else 'Technical breakout',
                        phase=buy['phase'],
                        extra_details={
                            'rs_slope': details.get('rs_slope'),
                            'volume_ratio': details.get('volume_ratio'),
                            'breakout_price': buy.get('breakout_price'),
                            'position_sizing': signal.get('position_sizing'),
                        }
                    )

                # Send sell signals
                for sell in sell_signals:
                    details = sell.get('details', {})
                    _sprice = sell.get('current_price') or sell.get('breakdown_level') or 0
                    logger.info(f"ntfy sell: {sell['ticker']} price={_sprice}")
                    notifier.send_sell_signal(
                        ticker=sell['ticker'],
                        price=_sprice,
                        breakdown_level=sell.get('breakdown_level') or 0,
                        score=int(sell['score']),
                        severity=sell['severity'],
                        reason=sell['reasons'][0] if sell['reasons'] else 'Breakdown',
                        phase=sell['phase'],
                        extra_details={
                            'rs_slope': details.get('rs_slope'),
                            'volume_ratio': details.get('volume_ratio'),
                        }
                    )

                # Send daily summary
                if buy_signals or sell_signals:
                    top_buys = [
                        {'ticker': b['ticker'], 'score': b['score'], 'price': b.get('current_price') or 0}
                        for b in buy_signals[:5]
                    ]
                    top_sells = [
                        {'ticker': s['ticker'], 'score': s['score'], 'price': s.get('current_price') or 0}
                        for s in sell_signals[:3]
                    ]

                    notifier.send_daily_summary(
                        buy_count=len(buy_signals),
                        sell_count=len(sell_signals),
                        top_buys=top_buys,
                        top_sells=top_sells,
                        spy_trend=spy_analysis.get('trend', 'Unknown'),
                        market_breadth=breadth
                    )

                logger.info("ntfy notifications sent")

            except Exception as e:
                logger.error(f"Failed to send ntfy notifications: {e}")
        else:
            logger.info("ntfy notifications disabled (ENABLE_NTFY=false)")

        # Show FMP usage if enabled
        if args.use_fmp:
            usage = fundamentals_fetcher.get_api_usage()
            logger.info("="*60)
            logger.info("FMP API USAGE")
            logger.info(f"Calls used: {usage['fmp_calls_used']}/{usage['fmp_daily_limit']}")
            logger.info(f"Calls remaining: {usage['fmp_calls_remaining']}")
            if 'bandwidth_used_mb' in usage:
                logger.info(f"Bandwidth used: {usage['bandwidth_used_mb']:.1f} MB / {usage['bandwidth_limit_gb']:.1f} GB ({usage['bandwidth_pct_used']:.1f}%)")
                logger.info(f"Earnings season: {'Yes' if usage['is_earnings_season'] else 'No'} (cache: {usage['cache_hours']}h)")
            logger.info("="*60)

        logger.info("="*60)
        logger.info("SCAN COMPLETE")
        logger.info(f"Time: {results['processing_time_seconds']/60:.1f} minutes")
        logger.info(f"Actual TPS: {results['actual_tps']:.2f}")
        logger.info(f"Buy signals: {len(buy_signals)}")
        logger.info(f"Sell signals: {len(sell_signals)}")
        logger.info("="*60)

    except KeyboardInterrupt:
        logger.info("\nInterrupted - progress saved")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()

if __name__ == "__main__":
    main()
