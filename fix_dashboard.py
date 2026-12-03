with open('screener_dashboard.py', 'r') as f:
    content = f.read()

# Fix load_latest_scan to properly parse the JSON
old_load = '''    for base in possible_paths:
        if base.exists():
            files = list(base.glob("*.csv")) + list(base.glob("*.json"))
            if files:
                latest = max(files, key=lambda f: f.stat().st_mtime)
                try:
                    if latest.suffix == '.csv':
                        return pd.read_csv(latest)
                    elif latest.suffix == '.json':
                        data = pd.read_json(latest)
                        if 'buys' in data.columns:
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
                            return pd.DataFrame(rows)
                except Exception as e:
                    print(f"Error loading {latest}: {e}")
                    pass
    return None'''

content = content.replace(old_load, new_load)

# Fix metrics section
old_metrics = '''    if 'phase' in df.columns:
        df = df[df['phase'].isin(phase_filter)]
    if 'rs_rating' in df.columns:
        df = df[df['rs_rating'] >= min_rs]
    if 'rr_ratio' in df.columns:
        df = df[df['rr_ratio'] >= min_rr]

    sort_col = 'rs_rating' if 'rs_rating' in df.columns else df.columns[0]
    df = df.sort_values(sort_col, ascending=False)

    # ========== METRICS ROW ==========
    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.metric("Total Scanned", len(df))
    with col2:
        buys = len(df[df.get('signal', '') == '🟢 BUY']) if 'signal' in df.columns else len(df[df.get('phase', 0) == 2])
        st.metric("🟢 BUY Signals", buys)
    with col3:
        watches = len(df[df.get('signal', '') == '🟡 WATCH']) if 'signal' in df.columns else len(df[df.get('phase', 0) == 1])
        st.metric("🟡 WATCH", watches)
    with col4:
        avg_rr = df['rr_ratio'].mean() if 'rr_ratio' in df.columns else 0
        st.metric("Avg R/R", f"{avg_rr:.2f}")
    with col5:
        avg_rs = df['rs_rating'].mean() if 'rs_rating' in df.columns else 0
        st.metric("Avg RS", f"{avg_rs:.0f}")'''

new_metrics = '''    # Filter safely
    if 'phase' in df.columns:
        df = df[df['phase'].isin(phase_filter)]
    if 'rs_rating' in df.columns:
        df = df[df['rs_rating'] >= min_rs]
    if 'rr_ratio' in df.columns:
        df = df[df['rr_ratio'] >= min_rr]

    sort_col = 'rs_rating' if 'rs_rating' in df.columns else ('score' if 'score' in df.columns else df.columns[0])
    df = df.sort_values(sort_col, ascending=False)

    # ========== METRICS ROW ==========
    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.metric("Total Scanned", len(df))
    with col2:
        buys = len(df[df['signal'] == '🟢 BUY']) if 'signal' in df.columns else 0
        st.metric("🟢 BUY Signals", buys)
    with col3:
        sells = len(df[df['signal'] == '🔴 SELL']) if 'signal' in df.columns else 0
        st.metric("🔴 SELL Signals", sells)
    with col4:
        avg_rr = df['rr_ratio'].mean() if 'rr_ratio' in df.columns else 0
        st.metric("Avg R/R", f"{avg_rr:.2f}")
    with col5:
        avg_rs = df['rs_rating'].mean() if 'rs_rating' in df.columns else (df['score'].mean() if 'score' in df.columns else 0)
        st.metric("Avg RS/Score", f"{avg_rs:.0f}")'''

content = content.replace(old_metrics, new_metrics)

# Also update the paths to include data/daily_scans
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

with open('screener_dashboard.py', 'w') as f:
    f.write(content)

print("Dashboard fixed!")
