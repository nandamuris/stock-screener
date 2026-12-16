with open('screener_dashboard_fixed.py', 'r') as f:
    content = f.read()

# Fix the sell processing to add missing fields
old_sell = '''                        # Process sells
                        for s in data.get('sells', []):
                            row = s.copy()
                            row['signal'] = '🔴 SELL'
                            rows.append(row)'''

new_sell = '''                        # Process sells
                        for s in data.get('sells', []):
                            row = s.copy()
                            row['signal'] = '🔴 SELL'
                            # Add missing fields for sells
                            row['current_price'] = s.get('breakdown_level', 0)
                            row['stop_loss'] = s.get('breakdown_level', 0)
                            row['entry_quality'] = s.get('severity', 'N/A').capitalize()
                            row['rr_ratio'] = 0
                            row['target'] = 0
                            row['rs_slope'] = None
                            row['volume_ratio'] = None
                            row['reasons'] = [f"Severity: {s.get('severity', 'N/A')}", f"Breakdown: ${s.get('breakdown_level', 0):.2f}"]
                            rows.append(row)'''

content = content.replace(old_sell, new_sell)

with open('screener_dashboard_fixed.py', 'w') as f:
    f.write(content)

print("Sell data fixed!")
