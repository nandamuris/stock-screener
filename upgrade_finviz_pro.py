with open('finviz_pro_final.py', 'r') as f:
    content = f.read()

# 1. Add Market Breadth to Sidebar
# Locate where to insert market health info (after st.title)
old_sidebar_title = 'st.title("📊 Finviz Pro Scanner")'
new_sidebar_health = '''st.title("📊 Finviz Pro Scanner")

# MARKET BREADTH (Institutional Feature)
with st.sidebar:
    st.markdown("### 🧭 Market Health")
    if 'phase' in df.columns:
        p2 = len(df[df['phase'] == 2])
        total = len(df)
        b_pct = (p2 / total) * 100
        
        # Color coding breadth
        if b_pct > 60: status = "🟢 Strong Bull"
        elif b_pct > 40: status = "🟡 Improving"
        else: status = "🔴 Defensive"
        
        st.metric("S&P 500 in Stage 2", f"{b_pct:.1f}%")
        st.progress(min(b_pct/100, 1.0))
        st.caption(f"Status: **{status}**")
        st.divider()'''

if old_sidebar_title in content:
    content = content.replace(old_sidebar_title, new_sidebar_health)

# 2. Add Fundamentals (EPS/Sales) to columns if they exist
old_cols = "['ticker', 'current_price', 'phase', 'score', 'entry_quality', 'stop_loss', 'target', 'rr_ratio', 'signal', 'rs_slope', 'volume_ratio', 'reasons']"
new_cols = "['ticker', 'current_price', 'phase', 'score', 'eps_growth', 'revenue_growth', 'entry_quality', 'stop_loss', 'rr_ratio', 'signal', 'rs_slope', 'volume_ratio', 'reasons']"

if old_cols in content:
    content = content.replace(old_cols, new_cols)

with open('finviz_pro_final.py', 'w') as f:
    f.write(content)

print("Market Breadth and Fundamentals columns added!")
