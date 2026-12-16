with open('screener_dashboard.py', 'r') as f:
    content = f.read()

# 1. Fix the signal filter - show both BUY and SELL
old_signal_filter = '''    # ========== TABS ==========
    tab1, tab2, tab3, tab4 = st.tabs(["📊 Signals Table", "📈 Charts", "🎯 Phase Analysis", "⚙️ Criteria Breakdown"])

    with tab1:
        # Signals table with styling
        display_cols = ['ticker', 'price', 'phase', 'passed', 'rs_rating', 'stop_loss', 'target', 'rr_ratio', 'signal']
        available_cols = [c for c in display_cols if c in df.columns]'''

new_signal_filter = '''    # ========== TABS ==========
    tab1, tab2, tab3, tab4 = st.tabs(["📊 Signals Table", "📈 Charts", "🎯 Phase Analysis", "⚙️ Criteria Breakdown"])

    with tab1:
        # Add signal type filter
        signal_types = []
        if 'signal' in df.columns:
            signal_types = df['signal'].unique().tolist()
        selected_signals = st.multiselect("Signal Type", signal_types, default=signal_types)
        if selected_signals:
            df = df[df['signal'].isin(selected_signals)]

        # Signals table with styling
        display_cols = ['ticker', 'price', 'phase', 'score', 'entry_quality', 'stop_loss', 'target', 'rr_ratio', 'signal', 'rs_slope', 'volume_ratio', 'reasons']
        available_cols = [c for c in display_cols if c in df.columns]'''

content = content.replace(old_signal_filter, new_signal_filter)

# 2. Add current_price column from breakout/target data
old_load_end = '''                        if rows:
                            df = pd.DataFrame(rows)
                            # Map columns for dashboard compatibility
                            if 'score' in df.columns:
                                df['rs_rating'] = df['score']
                            return df'''

new_load_end = '''                        if rows:
                            df = pd.DataFrame(rows)
                            # Map columns for dashboard compatibility
                            if 'score' in df.columns:
                                df['rs_rating'] = df['score']
                            # Add current_price (estimate from breakout or stop_loss)
                            if 'current_price' not in df.columns:
                                if 'breakout' in df.columns and df['breakout'].notna().any():
                                    df['current_price'] = df['breakout']
                                elif 'stop_loss' in df.columns and 'rr_ratio' in df.columns and 'risk_amount' in df.columns:
                                    # Estimate: current = stop_loss + risk_amount
                                    df['current_price'] = df['stop_loss'] + df['risk_amount']
                                elif 'target' in df.columns and 'reward_amount' in df.columns:
                                    df['current_price'] = df['target'] - df['reward_amount']
                            # Add volume column
                            if 'volume' not in df.columns and 'volume_ratio' in df.columns:
                                df['volume'] = df['volume_ratio']  # Show ratio as volume indicator
                            return df'''

content = content.replace(old_load_end, new_load_end)

with open('screener_dashboard.py', 'w') as f:
    f.write(content)

print("All fixes applied!")
