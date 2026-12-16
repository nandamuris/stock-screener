with open('screener_dashboard.py', 'r') as f:
    content = f.read()

# Add debug output after loading df
old_load_end = '''                        if rows:
                            df = pd.DataFrame(rows)
                            # Map columns for dashboard compatibility
                            if 'score' in df.columns:
                                df['rs_rating'] = df['score']
                            if 'phase' in df.columns:
                                df['phase'] = df['phase']
                            return df'''

new_load_end = '''                        if rows:
                            df = pd.DataFrame(rows)
                            # Map columns for dashboard compatibility
                            if 'score' in df.columns:
                                df['rs_rating'] = df['score']
                            if 'phase' in df.columns:
                                df['phase'] = df['phase']
                            # DEBUG
                            import streamlit as st
                            st.sidebar.write(f"DEBUG: Loaded {len(df)} rows")
                            st.sidebar.write(f"DEBUG: Columns: {list(df.columns)}")
                            return df'''

content = content.replace(old_load_end, new_load_end)

with open('screener_dashboard.py', 'w') as f:
    f.write(content)

print("Debug added!")
