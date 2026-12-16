with open('screener_dashboard.py', 'r') as f:
    content = f.read()

# Fix load_latest_scan to properly parse the new JSON structure
old_load = '''    for base in possible_paths:
        if base.exists():
            files = list(base.glob("*.csv")) + list(base.glob("*.json"))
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
                            return pd.DataFrame(rows)
                except Exception as e:
                    print(f"Error loading {latest}: {e}")
                    pass
    return None'''

new_load = '''    for base in possible_paths:
        if base.exists():
            files = list(base.glob("*.csv")) + list(base.glob("*.json"))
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
                            # Map columns to expected names
                            if 'score' in df.columns:
                                df['rs_rating'] = df['score']
                            if 'phase' in df.columns:
                                df['phase'] = df['phase']
                            return df
                except Exception as e:
                    print(f"Error loading {latest}: {e}")
                    pass
    return None'''

content = content.replace(old_load, new_load)

with open('screener_dashboard.py', 'w') as f:
    f.write(content)

print("Dashboard fixed!")
