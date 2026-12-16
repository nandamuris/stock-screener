with open('screener_dashboard.py', 'r') as f:
    content = f.read()

# Fix the px.bar issue in Phase Analysis tab
old_bar = '''            fig = px.bar(
                x=[phase_labels.get(i, str(i)) for i in phase_counts.index],
                y=phase_counts.values,
                color=phase_counts.index,
                color_discrete_map=phase_colors,
                labels={'x': 'Phase', 'y': 'Count'}
            )
            fig.update_layout(template='plotly_dark', paper_bgcolor='#0d1117', height=400, showlegend=False)
            st.plotly_chart(fig, use_container_width=True)'''

new_bar = '''            import plotly.graph_objects as go
            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=[phase_labels.get(i, str(i)) for i in phase_counts.index],
                y=phase_counts.values,
                marker_color=[phase_colors.get(i, "#888") for i in phase_counts.index]
            ))
            fig.update_layout(
                template="plotly_dark",
                paper_bgcolor="#0d1117",
                plot_bgcolor="#0d1117",
                font_color="#e6edf3",
                height=400,
                showlegend=False,
                xaxis_title="Phase",
                yaxis_title="Count"
            )
            st.plotly_chart(fig, use_container_width=True)'''

content = content.replace(old_bar, new_bar)

with open('screener_dashboard.py', 'w') as f:
    f.write(content)

print("Plotly fix applied!")
