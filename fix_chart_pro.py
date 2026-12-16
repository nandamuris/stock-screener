with open('finviz_pro_final.py', 'r') as f:
    content = f.read()

# Replace the layout update to be taller and have a rangeslider
old_layout = 'fig_c.update_layout(template=\'plotly_dark\', title=f"{ticker} - {strategy}", height=700, xaxis_rangeslider_visible=False)'
new_layout = 'fig_c.update_layout(template=\'plotly_dark\', title=f"{ticker} - {strategy}", height=800, xaxis_rangeslider_visible=True, margin=dict(t=50, b=50))'

content = content.replace(old_layout, new_layout)

with open('finviz_pro_final.py', 'w') as f:
    f.write(content)

print("Charts fixed with RangeSlider and better height!")
