with open('screener_dashboard.py', 'r') as f:
    content = f.read()

# Update the load_latest_scan function to check data/daily_scans/
old_paths = '''    possible_paths = [
        Path("~/stock-screener/data/output").expanduser(),
        Path("~/stock-screener/output").expanduser(),
        Path("~/stock-screener/data").expanduser(),
        Path("data/output"),
        Path("output"),
        Path("data"),
    ]'''

new_paths = '''    possible_paths = [
        Path("~/stock-screener/data/daily_scans").expanduser(),
        Path("~/stock-screener/data/output").expanduser(),
        Path("~/stock-screener/output").expanduser(),
        Path("~/stock-screener/data").expanduser(),
        Path("data/daily_scans"),
        Path("data/output"),
        Path("output"),
        Path("data"),
    ]'''

content = content.replace(old_paths, new_paths)

# Also update the file loading to handle JSON properly
old_load = '''                try:
                    if latest.suffix == '.csv':
                        return pd.read_csv(latest)
                    else:
                        return pd.read_json(latest)
                except:
                    pass'''

new_load = '''                try:
                    if latest.suffix == '.csv':
                        return pd.read_csv(latest)
                    elif latest.suffix == '.json':
                        data = pd.read_json(latest)
                        # The JSON has "buys" and "sells" arrays - flatten to DataFrame
                        if 'buys' in data.columns:
                            # Combine buys and sells
                            buys_df = pd.json_normalize(data['buys'])
                            sells_df = pd.json_normalize(data['sells'])
                            buys_df['signal'] = '🟢 BUY'
                            sells_df['signal'] = '🔴 SELL'
                            combined = pd.concat([buys_df, sells_df], ignore_index=True)
                            return combined
                        return data
                except Exception as e:
                    print(f"Error loading {latest}: {e}")
                    pass'''

content = content.replace(old_load, new_load)

with open('screener_dashboard.py', 'w') as f:
    f.write(content)

print("Dashboard path fixed!")
