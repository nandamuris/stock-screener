with open('run_optimized_scan.py', 'r') as f:
    content = f.read()

old = '''    try:
        # Fetch universe from config.yaml (S&P 500)
q1        import yaml
        with open("config.yaml", "r") as f:
            config = yaml.safe_load(f)
        tickers = config.get("stock_universe", [])
        if not tickers:
            logger.error("No stock_universe found in config.yaml")
            sys.exit(1)
        logger.info(f"Using S&P 500 universe from config: {len(tickers)} stocks")'''

new = '''    try:
        # Fetch universe from config.yaml (S&P 500)
        import yaml
        with open("config.yaml", "r") as f:
            config = yaml.safe_load(f)
        tickers = config.get("stock_universe", [])
        if not tickers:
            logger.error("No stock_universe found in config.yaml")
            sys.exit(1)
        logger.info(f"Using S&P 500 universe from config: {len(tickers)} stocks")'''

content = content.replace(old, new)

with open('run_optimized_scan.py', 'w') as f:
    f.write(content)

print("Fixed!")
