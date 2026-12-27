"""
Dashboard Features Package
===========================
Modular feature tabs for the trading dashboard.
"""

from .alerts import render_alerts_panel, AlertConfig
from .execution import render_execution_panel
from .sector_heatmap import render_sector_heatmap
from .sector_exposure import render_sector_exposure, integrate_sector_exposure_tab
from .market_internals import render_market_internals
from .vwap_chart import render_vwap_chart
from .walkforward_backtest import render_walkforward_backtest
from .setup_performance import render_setup_performance
from .webhook_alerts import render_webhook_alerts
from .options_flow import render_options_flow
from .short_locate import render_short_locate

# Features hub page (defined in today_page.py, re-exported here for the dashboard router)
from today_page import render_features_tab  # noqa: E402

__all__ = [
    "render_alerts_panel",
    "render_execution_panel",
    "render_sector_heatmap",
    "render_sector_exposure",
    "integrate_sector_exposure_tab",
    "render_market_internals",
    "render_vwap_chart",
    "render_walkforward_backtest",
    "render_setup_performance",
    "render_webhook_alerts",
    "render_options_flow",
    "render_short_locate",
    "render_features_tab",
]