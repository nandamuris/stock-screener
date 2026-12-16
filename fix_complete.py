with open('run_optimized_scan.py', 'r') as f:
    content = f.read()

# Find the broken try block and replace entirely
old = '''    try:
        # Fetch universe from config.yaml (S&P 500)
        import yaml
        with open("config.yaml", "r") as f:
            config = yaml.safe_load(f)
        tickers = config.get("stock_universe", [])
        if not tickers:
            logger.error("No stock_universe found in config.yaml")
            sys.exit(1)
        logger.info(f"Using S&P 500 universe from config: {len(tickers)} stocks")
        except Exception as e:
            logger.error(f"Failed to load universe: {e}")
            sys.exit(1)'''

new = '''    try:
        # Fetch universe from config.yaml (S&P 500)
        import yaml
        with open("config.yaml", "r") as f:
            config = yaml.safe_load(f)
        tickers = config.get("stock_universe", [])
        if not tickers:
            logger.error("No stock_universe found in config.yaml")
            sys.exit(1)
        logger.info(f"Using S&P 500 universe from config: {len(tickers)} stocks")
    except Exception as e:
        logger.error(f"Failed to load universe: {e}")
        sys.exit(1)'''

content = content.replace(old, new)

# Also handle case where except was added but try block wasn't closed properly
old2 = '''    try:
        # Fetch universe from config.yaml (S&P 500)
        import yaml
        with open("config.yaml", "r") as f:
            config = yaml.safe_load(f)
        tickers = config.get("stock_universe", [])
        if not tickers:
            logger.error("No stock_universe found in config.yaml")
            sys.exit(1)
        logger.info(f"Using S&P 500 universe from config: {len(tickers)} stocks")
        except Exception as e:
            logger.error(f"Failed to load universe: {e}")
            sys.exit(1)'''

content = content.replace(old2, new)

with open('run_optimized_scan.py', 'w') as f:
    f.write(content)

print("Fixed!")
