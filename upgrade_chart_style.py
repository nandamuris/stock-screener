with open('finviz_pro_final.py', 'r') as f:
    content = f.read()

# Update the layout update to be more TradingView-like
old_layout = '''            fig_c.update_layout(template='plotly_dark', title=f"{ticker} - {strategy}", height=700, xaxis_rangeslider_visible=False)
            st.plotly_chart(fig_c, use_container_width=True)'''

new_layout = '''            fig_c.update_layout(
                template='plotly_dark',
                title=f"{ticker} - {strategy}",
                height=800,
                xaxis_rangeslider_visible=True,
                xaxis=dict(showgrid=True, gridcolor='#30363d', zeroline=False),
                yaxis=dict(showgrid=True, gridcolor='#30363d', zeroline=False),
                hovermode='x unified',
                dragmode='pan',
                margin=dict(l=0, r=50, t=50, b=0)
            )
            st.plotly_chart(fig_c, width='stretch')'''

content = content.replace(old_layout, new_layout)

with open('finviz_pro_final.py', 'w') as f:
    f.write(content)

print("Chart styling upgraded!")
