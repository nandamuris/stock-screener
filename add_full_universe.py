with open('run_optimized_scan.py', 'r') as f:
    content = f.read()

# Find the save_report function and add full universe CSV export
old_save_start = '''def save_report(results, buy_signals, sell_signals, spy_analysis, breadth, output_dir="./data/daily_scans"):
    """Save comprehensive report."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    date_str = datetime.now().strftime('%Y-%m-%d')

    output = []'''

new_save_start = '''def save_report(results, buy_signals, sell_signals, spy_analysis, breadth, output_dir="./data/daily_scans"):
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

    output = []'''

content = content.replace(old_save_start, new_save_start)

# Need to add imports at top if not present
if 'import json' not in content.split('def save_report')[0]:
    content = content.replace('import json', 'import json\nimport pandas as pd')

with open('run_optimized_scan.py', 'w') as f:
    f.write(content)

print("Full universe CSV export added!")
