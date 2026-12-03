with open('screener_dashboard_fixed.py', 'r') as f:
    content = f.read()

# Fix the metric display to skip non-numeric values
old_metric = '''        for k,v in row.items():
            st.metric(k, v)'''

new_metric = '''        for k,v in row.items():
            # Skip lists, dicts, and None values
            if isinstance(v, (list, dict)) or v is None:
                continue
            # Format numbers
            if isinstance(v, float):
                st.metric(k, f"{v:.2f}")
            elif isinstance(v, int):
                st.metric(k, v)
            else:
                st.write(f"**{k}**: {v}")'''

content = content.replace(old_metric, new_metric)

with open('screener_dashboard_fixed.py', 'w') as f:
    f.write(content)

print("Fixed!")
