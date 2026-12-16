with open('run_optimized_scan.py.restored', 'r') as f:
    content = f.read()

# 1. Replace universe_fetcher with config.yaml S&P 500
old_universe = '''    try:
        # Fetch universe
        universe_fetcher = USStockUniverseFetcher()
        logger.info("Fetching stock universe...")
        tickers = universe_fetcher.fetch_universe()

        if not tickers:
            logger.error("Failed to fetch universe")
            sys.exit(1)

        logger.info(f"Universe: {len(tickers):,} stocks")'''

new_universe = '''    try:
        # Fetch universe from config.yaml (S&P 500)
        import yaml
        with open("config.yaml", "r") as f:
            config = yaml.safe_load(f)
        tickers = config.get("stock_universe", [])
        if not tickers:
            logger.error("No stock_universe found in config.yaml")
            sys.exit(1)
        logger.info(f"Using S&P 500 universe from config: {len(tickers)} stocks")'''

content = content.replace(old_universe, new_universe)

# 2. Remove the test mode limit
old_test = '''        if args.test_mode:
            tickers = tickers[:100]
            logger.info(f"TEST MODE: {len(tickers)} stocks")'''

new_test = '''        if args.test_mode:
            # tickers = tickers[:100]  # REMOVED: use full S&P 500 even in test mode
            logger.info(f"TEST MODE: {len(tickers)} stocks (full universe)")'''

content = content.replace(old_test, new_test)

# 3. Fix rs_slope None comparisons in save_report
content = content.replace('if rs_slope > 0.5:', 'if rs_slope is not None and rs_slope > 0.5:')
content = content.replace('elif rs_slope > 0:', 'elif rs_slope is not None and rs_slope > 0:')
content = content.replace('if rs_slope < -0.5:', 'if rs_slope is not None and rs_slope < -0.5:')
content = content.replace('elif rs_slope < 0:', 'elif rs_slope is not None and rs_slope < 0:')

# 4. Remove the universe_fetcher import
content = content.replace('from src.data.universe_fetcher import USStockUniverseFetcher\n', '')

# 5. Ensure main() is called at the end
if 'if __name__ == "__main__":' not in content:
    content += '\nif __name__ == "__main__":\n    main()\n'

with open('run_optimized_scan.py', 'w') as f:
    f.write(content)

print("Fixed version written to run_optimized_scan.py")
print(f"Lines: {len(content.splitlines())}")
