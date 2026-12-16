with open('screener_dashboard.py', 'r') as f:
    content = f.read()

# Replace the entire load_latest_scan function
old_func = '''@st.cache_data(ttl=3600)
def load_latest_scan():
    """Load latest scan results from the screener output."""
    possible_paths = [
        Path("~/stock-screener/data/daily_scans").expanduser(),
        Path("~/stock-screener/data/output").expanduser(),
        Path("~/stock-screener/output").expanduser(),
        Path("~/stock-screener/data").expanduser(),
        Path("data/daily_scans"),
        Path("data/output"),
        Path("output"),
        Path("data"),
    ]

    for base in possible_paths:
        if base.exists():
            files = list(base.glob("*.csv")) + list(base.glob("*.json"))
            if files:
                latest = max(files, key=lambda f: f.stat().st_mtime)
                try:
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
                    pass
    return None'''

new_func = '''@st.cache_data(ttl=3600)
def load_latest_scan():
    """Load latest scan results from the screener output."""
    possible_paths = [
        Path("~/stock-screener/data/daily_scans").expanduser(),
        Path("~/stock-screener/data/output").expanduser(),
        Path("~/stock-screener/output").expanduser(),
        Path("~/stock-screener/data").expanduser(),
        Path("data/daily_scans"),
        Path("data/output"),
        Path("output"),
        Path("data"),
    ]

    for base in possible_paths:
        if base.exists():
            files = list(base.glob("*.csv")) + list(base.glob("*.json"))
            # Skip index.json and latest.json
            files = [f for f in files if not f.name.startswith('index') and not f.name.startswith('latest')]
            if files:
                latest = max(files, key=lambda f: f.stat().st_mtime)
                try:
                    if latest.suffix == '.csv':
                        return pd.read_csv(latest)
                    elif latest.suffix == '.json':
                        import json
                        with open(latest, 'r') as f:
                            data = json.load(f)
                        rows = []
                        for b in data.get('buys', []):
                            row = b.copy()
                            row['signal'] = '🟢 BUY'
                            rows.append(row)
                        for s in data.get('sells', []):
                            row = s.copy()
                            row['signal'] = '🔴 SELL'
                            rows.append(row)
                        if rows:
                            df = pd.DataFrame(rows)
                            # Map columns for dashboard compatibility
                            if 'score' in df.columns:
                                df['rs_rating'] = df['score']
                            return df
                except Exception as e:
                    print(f"Error loading {latest}: {e}")
                    pass
    return None'''

content = content.replace(old_func, new_func)

with open('screener_dashboard.py', 'w') as f:
    f.write(content)

print("Dashboard fixed!")
