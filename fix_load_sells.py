with open('screener_dashboard.py', 'r') as f:
    content = f.read()

# Find and replace the entire JSON loading section in load_latest_scan
old_json_load = '''                    elif latest.suffix == '.json':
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
                            # Add current_price (estimate from breakout or stop_loss)
                            if 'current_price' not in df.columns:
                                if 'breakout' in df.columns and df['breakout'].notna().any():
                                    df['current_price'] = df['breakout']
                                elif 'stop_loss' in df.columns and 'rr_ratio' in df.columns and 'risk_amount' in df.columns:
                                    df['current_price'] = df['stop_loss'] + df['risk_amount']
                                elif 'target' in df.columns and 'reward_amount' in df.columns:
                                    df['current_price'] = df['target'] - df['reward_amount']
                                elif 'breakdown_level' in df.columns:
                                    df['current_price'] = df['breakdown_level']  # For sells
                            # Add volume column
                            if 'volume' not in df.columns and 'volume_ratio' in df.columns:
                                df['volume'] = df['volume_ratio']  # Show ratio as volume indicator
                            # Fill missing columns for sells
                            if 'signal' not in df.columns:
                                df['signal'] = '🔴 SELL'  # Default, will be overridden by buys
                            if 'entry_quality' not in df.columns:
                                df['entry_quality'] = 'N/A'
                            if 'rr_ratio' not in df.columns:
                                df['rr_ratio'] = 0
                            if 'stop_loss' not in df.columns and 'breakdown_level' in df.columns:
                                df['stop_loss'] = df['breakdown_level']
                            if 'target' not in df.columns:
                                df['target'] = 0
                            return df'''

new_json_load = '''                    elif latest.suffix == '.json':
                        import json
                        with open(latest, 'r') as f:
                            data = json.load(f)
                        rows = []
                        # Process buys
                        for b in data.get('buys', []):
                            row = b.copy()
                            row['signal'] = '🟢 BUY'
                            rows.append(row)
                        # Process sells
                        for s in data.get('sells', []):
                            row = s.copy()
                            row['signal'] = '🔴 SELL'
                            rows.append(row)
                        if rows:
                            df = pd.DataFrame(rows)
                            # Map columns for dashboard compatibility
                            if 'score' in df.columns:
                                df['rs_rating'] = df['score']
                            # Add current_price
                            if 'current_price' not in df.columns:
                                if 'breakout' in df.columns and df['breakout'].notna().any():
                                    df['current_price'] = df['breakout']
                                elif 'stop_loss' in df.columns and 'rr_ratio' in df.columns and 'risk_amount' in df.columns:
                                    df['current_price'] = df['stop_loss'] + df['risk_amount']
                                elif 'target' in df.columns and 'reward_amount' in df.columns:
                                    df['current_price'] = df['target'] - df['reward_amount']
                                elif 'breakdown_level' in df.columns:
                                    df['current_price'] = df['breakdown_level']
                            # Add volume
                            if 'volume' not in df.columns and 'volume_ratio' in df.columns:
                                df['volume'] = df['volume_ratio']
                            # Fill missing columns
                            if 'entry_quality' not in df.columns:
                                df['entry_quality'] = 'N/A'
                            if 'rr_ratio' not in df.columns:
                                df['rr_ratio'] = 0
                            if 'stop_loss' not in df.columns and 'breakdown_level' in df.columns:
                                df['stop_loss'] = df['breakdown_level']
                            if 'target' not in df.columns:
                                df['target'] = 0
                            if 'phase' not in df.columns:
                                df['phase'] = 0
                            # DEBUG
                            import streamlit as st
                            st.sidebar.write(f"DEBUG: Loaded {len(df)} rows")
                            st.sidebar.write(f"DEBUG: Signals: {df['signal'].value_counts().to_dict()}")
                            st.sidebar.write(f"DEBUG: Phases: {df['phase'].value_counts().to_dict()}")
                            return df'''

content = content.replace(old_json_load, new_json_load)

with open('screener_dashboard.py', 'w') as f:
    f.write(content)

print("Fixed!")
