with open('screener_dashboard_fixed.py', 'r') as f:
    content = f.read()

# Add auto-refresh to sidebar
old_sidebar = '''# Sidebar
with st.sidebar:
    st.title("📈 Minervini Screener")
    st.caption("Trend Template Scanner")
    if st.button("🔄 Refresh", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    st.caption(f"Updated: {datetime.now().strftime('%H:%M:%S')}")'''

new_sidebar = '''# Sidebar
with st.sidebar:
    st.title("📈 Minervini Screener")
    st.caption("Trend Template Scanner")
    
    # Auto-refresh
    auto_refresh = st.checkbox("🔄 Auto-refresh", value=False)
    refresh_interval = st.selectbox("Interval", [30, 60, 300, 600], index=1, format_func=lambda x: f"{x//60} min" if x >= 60 else f"{x} sec")
    
    if st.button("🔄 Refresh Now", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    
    st.caption(f"Updated: {datetime.now().strftime('%H:%M:%S')}")
    
    # Auto-refresh logic
    if auto_refresh:
        import time
        time.sleep(refresh_interval)
        st.cache_data.clear()
        st.rerun()'''

content = content.replace(old_sidebar, new_sidebar)

with open('screener_dashboard_fixed.py', 'w') as f:
    f.write(content)

print("Auto-refresh added!")
