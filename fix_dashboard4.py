with open('screener_dashboard.py', 'r') as f:
    content = f.read()

# Fix load_latest_scan to skip index.json
old_func = '''@st.cache_data(ttl=3600)
def load_latest_scan():
    """Load latest scan results from the screener output."""
    # Try multiple possible locations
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
                            if 'phase' in df.columns:
                                df['phase'] = df['phase']
                            return df
                except Exception as e:
                    st.error(f"Error loading {latest}: {e}")
                    pass
    return None'''

new_func = '''@st.cache_data(ttl=3600)
def load_latest_scan():
    """Load latest scan results from the screener output."""
    # Try multiple possible locations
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
            # Skip index.json and other non-scan files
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
                            if 'phase' in df.columns:
                                df['phase'] = df['phase']
                            return df
                except Exception as e:
                    st.error(f"Error loading {latest}: {e}")
                    pass
    return None'''

content = content.replace(old_func, new_func)

with open('screener_dashboard.py', 'w') as f:
    f.write(content)

print("Dashboard fixed - now skips index.json!")
