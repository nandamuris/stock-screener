# Modules wiring + TradingView charts — design (short)

Date: 2026-12-11. File: streamlit-app/screener_dashboard_final.py (backup: .bak_pre_modules_20261211_105357)

Intent: surface the four already-committed support modules in the dashboard and restyle price charts to TradingView defaults, without changing data or other pages.

Approaches considered:
- Options placement: new page (chosen) vs Stock Detail embed vs sidebar widget. Page chosen — full chain+Greeks needs main-area width; matches 31-page pattern.
- Chart scope: main candlesticks only (chosen) vs all Plotly charts vs template-only. Candlesticks only — highest value, lowest regression risk; ~90 non-price charts untouched.
- Palette/layout: sidebar toggle + Layout page (chosen) vs both-sidebar vs defer. Chosen pairing keeps sidebar compact.

What was built:
- Guarded imports (ALERTS/OPTIONS/PALETTE/LAYOUT_AVAILABLE flags + error strings); pages degrade to a warning if a module is missing.
- New pages via _nav_groups + elif dispatch: 🔗 Options Chain (Research, render_options_chain_panel), 🔔 Alerts (Portfolio & Trading, render_alert_manager(df)), 🖼️ Layout Manager (Risk & Models, render_layout_manager).
- Command palette: sidebar checkbox toggles render_command_palette() overlay in main area + register_command_palette_shortcut() hint. Streamlit cannot reliably capture Cmd/Ctrl+K, so toggle is the primary path.
- TradingView style: tv_candle()/tv_axes() helpers; up #26a69a / down #ef5350, solid wicks, faint horizontal grid, right $ axis, Inter font, TV MA colors (#2962ff/#ff6d00), direction-colored volume. Applied to candlestick_chart(), SuperTrend weekly, trailing-stop charts. Theme tokens (bg/grid/template) still respected for dark/light.
- tv_ohlc_legend() helper added for OHLC line (available; not yet injected into chart titles to avoid layout churn).

Constraints: no new dependencies (scipy already required); only selected page renders; existing widget keys preserved.

Verification: py_compile OK; nav↔dispatch 34 pages match (excluding comment example); AST cross-page audit 0 issues.

Left to builder/user: commit + push from Terminal (sandbox cannot reach GitHub SSH / delete git locks); future: inject OHLC legend into candlestick_chart header, extend TV axes to comparison_chart if desired.
