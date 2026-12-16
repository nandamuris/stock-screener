with open('screener_dashboard.py', 'r') as f:
    content = f.read()

# Fix the signal multiselect to include all signals by default
old_signal = '''        signal_types = []
        if 'signal' in df.columns:
            signal_types = df['signal'].unique().tolist()
        selected_signals = st.multiselect("Signal Type", signal_types, default=signal_types)'''

new_signal = '''        signal_types = []
        if 'signal' in df.columns:
            signal_types = sorted(df['signal'].unique().tolist())
        selected_signals = st.multiselect("Signal Type", signal_types, default=signal_types if signal_types else [])'''

content = content.replace(old_signal, new_signal)

with open('screener_dashboard.py', 'w') as f:
    f.write(content)

print("Signal filter fixed!")
