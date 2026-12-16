with open('screener_dashboard.py', 'r') as f:
    content = f.read()

# Fix the load function to properly handle sells
old_load = '''                        if rows:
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

new_load = '''                        if rows:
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
                                df['volume'] = df['volume_ratio']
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

content = content.replace(old_load, new_load)

with open('screener_dashboard.py', 'w') as f:
    f.write(content)

print("Sell handling fixed!")
