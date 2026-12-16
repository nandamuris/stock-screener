"""
AG Grid Professional Data Grid Components for Nandamuri Alpha Terminal
Provides institutional-grade tables with frozen columns, context menus, keyboard nav, real-time flashing
"""
import streamlit as st
import pandas as pd
import numpy as np
from st_aggrid import AgGrid, GridOptionsBuilder, GridUpdateMode, DataReturnMode, JsCode
from st_aggrid.shared import GridUpdateMode

# Color definitions for cell flashing
FLASH_GREEN_JS = JsCode("""
function(params) {
    if (params.value !== undefined && params.value !== null) {
        const val = parseFloat(params.value);
        if (!isNaN(val)) {
            if (val > 0) {
                return {'backgroundColor': 'rgba(0, 212, 170, 0.15)', 'color': '#00d4aa', 'fontWeight': '600'};
            } else if (val < 0) {
                return {'backgroundColor': 'rgba(255, 107, 107, 0.15)', 'color': '#ff6b6b', 'fontWeight': '600'};
            }
        }
    }
    return null;
}
""")

FLASH_CHANGE_JS = JsCode("""
function(params) {
    if (params.value !== undefined && params.value !== null) {
        const val = parseFloat(params.value);
        if (!isNaN(val)) {
            if (val > 0) return {'color': '#00d4aa', 'fontWeight': '600'};
            if (val < 0) return {'color': '#ff6b6b', 'fontWeight': '600'};
        }
    }
    return null;
}
""")

SIGNAL_BADGE_JS = JsCode("""
function(params) {
    if (params.value === '🟢 BUY') return {'backgroundColor': 'rgba(0,212,170,0.18)', 'color': '#00d4aa', 'border': '1px solid rgba(0,212,170,0.35)'};
    if (params.value === '🔴 SELL') return {'backgroundColor': 'rgba(255,107,107,0.18)', 'color': '#ff6b6b', 'border': '1px solid rgba(255,107,107,0.35)'};
    if (params.value === '🟡 HOLD' || params.value === '🟡 WATCH') return {'backgroundColor': 'rgba(255,183,77,0.18)', 'color': '#ffb74d', 'border': '1px solid rgba(255,183,77,0.35)'};
    return null;
}
""")

def create_aggrid_options(df: pd.DataFrame, grid_key: str, frozen_cols: list = None, height: int = 400) -> dict:
    """Build AG Grid options with professional features"""

    gb = GridOptionsBuilder.from_dataframe(df)

    # Configure default column properties
    gb.configure_default_column(
        wrapText=False,
        autoHeight=False,
        sortable=True,
        filter=True,
        resizable=True,
        suppressMenu=False,
        cellStyle={'fontSize': '0.75rem', 'fontFamily': 'var(--font-mono)'},
        headerClass='ag-header-custom'
    )

    # Configure grid options
    gb.configure_grid_options(
        domLayout='normal',
        rowHeight=32,
        headerHeight=36,
        enableRangeSelection=True,
        enableCellTextSelection=True,
        suppressRowClickSelection=False,
        rowSelection='single',
        suppressColumnVirtualisation=False,
        suppressRowVirtualisation=False,
        animateRows=True,
        pagination=False,
        suppressDragLeaveHidesColumns=True,
        # Keyboard navigation
        navigateToNextHeader=JsCode("function(params) { return params.nextHeaderPos; }"),
        tabToNextCell=JsCode("function(params) { return params.nextCellPos; }"),
        # Context menu
        getContextMenuItems=JsCode("""
        function(params) {
            var result = ['copy', 'copyWithHeaders', 'paste', 'separator', 'export'];
            if (params.column && params.column.colDef.field === 'ticker') {
                var ticker = params.node.data.ticker;
                result.push({
                    name: '📈 Open Chart',
                    action: function() { window.parent.postMessage({type: 'OPEN_CHART', ticker: ticker}, '*'); },
                    icon: '<img src="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 24 24%22 fill=%22none%22 stroke=%22currentColor%22 stroke-width=%222%22><path d=%22M18 20V10%22/><path d=%22M12 20V4%22/><path d=%22M6 20v-6%22/></svg>" style="width:16px;height:16px;">'
                }, {
                    name: '📰 News',
                    action: function() { window.open(`https://finance.yahoo.com/quote/${ticker}/news`, '_blank'); },
                    icon: '<img src="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 24 24%22 fill=%22none%22 stroke=%22currentColor%22 stroke-width=%222%22><path d=%22M4 19.5A2.5 2.5 0 0 1 6.5 17H20%22/><path d=%22M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z%22/></svg>" style="width:16px;height:16px;">'
                }, {
                    name: '⚡ Options Chain',
                    action: function() { window.open(`https://finance.yahoo.com/quote/${ticker}/options`, '_blank'); },
                    icon: '<img src="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 24 24%22 fill=%22none%22 stroke=%22currentColor%22 stroke-width=%222%22><rect x=%223%22 y=%223%22 width=%2218%22 height=%2218%22 rx=%222%22 ry=%222%22/><line x1=%223%22 y1=%229%22 x2=%2221%22 y2=%229%22/><line x1=%229%22 y1=%2221%22 x2=%229%22 y2=%229%22/></svg>" style="width:16px;height:16px;">'
                }, {
                    name: '➕ Add to Watchlist',
                    action: function() { window.parent.postMessage({type: 'ADD_WATCHLIST', ticker: ticker}, '*'); },
                    icon: '<img src="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 24 24%22 fill=%22none%22 stroke=%22currentColor%22 stroke-width=%222%22><line x1=%2212%22 y1=%225%22 x2=%2212%22 y2=%2219%22/><line x1=%225%22 y1=%2212%22 x2=%2219%22 y2=%2212%22/></svg>" style="width:16px;height:16px;">'
                });
            }
            return result;
        }
        """),
        # Row styling
        getRowStyle=JsCode("""
        function(params) {
            if (params.data && params.data.signal) {
                if (params.data.signal === '🟢 BUY') return {'borderLeft': '3px solid #00d4aa'};
                if (params.data.signal === '🔴 SELL') return {'borderLeft': '3px solid #ff6b6b'};
            }
            return null;
        }
        """),
    )

    # Column-specific configurations
    for col in df.columns:
        col_lower = col.lower()

        if col == 'ticker':
            gb.configure_column(
                col,
                headerName='Ticker',
                pinned='left',
                width=80,
                minWidth=70,
                maxWidth=100,
                cellClass='ag-ticker-cell',
                cellStyle={'fontWeight': '700', 'fontSize': '0.8rem', 'color': 'var(--t-text-primary)'},
            )
        elif 'price' in col_lower or col in ['current_price', 'target', 'stop_loss', 'target_mean', 'breakout']:
            gb.configure_column(
                col,
                headerName=col.replace('_', ' ').title(),
                width=90,
                valueFormatter=JsCode("function(params) { return params.value ? '$' + params.value.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2}) : '—'; }"),
                cellStyle=FLASH_GREEN_JS,
                type=['numericColumn', 'rightAligned'],
            )
        elif 'pct' in col_lower or 'change' in col_lower or 'chg' in col_lower:
            gb.configure_column(
                col,
                headerName=col.replace('_', ' ').title(),
                width=85,
                valueFormatter=JsCode("function(params) { return params.value !== null && params.value !== undefined ? (params.value >= 0 ? '+' : '') + params.value.toFixed(2) + '%' : '—'; }"),
                cellStyle=FLASH_CHANGE_JS,
                type=['numericColumn', 'centerAligned'],
            )
        elif 'score' in col_lower:
            gb.configure_column(
                col,
                headerName=col.replace('_', ' ').title(),
                width=70,
                cellStyle={'fontWeight': '600', 'textAlign': 'center'},
                type=['numericColumn', 'centerAligned'],
            )
        elif 'short' in col_lower:
            gb.configure_column(
                col,
                headerName='Short %',
                width=80,
                valueFormatter=JsCode("function(params) { return params.value ? params.value.toFixed(1) + '%' : '—'; }"),
                cellStyle=JsCode("function(params) { if (params.value > 10) return {'color': '#ff6b6b', 'fontWeight': '600'}; if (params.value > 5) return {'color': '#ffb74d', 'fontWeight': '600'}; return null; }"),
                type=['numericColumn', 'centerAligned'],
            )
        elif 'volume' in col_lower or 'rvol' in col_lower:
            gb.configure_column(
                col,
                headerName=col.replace('_', ' ').title(),
                width=90,
                valueFormatter=JsCode("function(params) { return params.value ? (params.value >= 1 ? params.value.toFixed(2) + 'x' : params.value.toFixed(0)) : '—'; }"),
                type=['numericColumn', 'rightAligned'],
            )
        elif col == 'signal':
            gb.configure_column(
                col,
                headerName='Signal',
                width=90,
                cellStyle=SIGNAL_BADGE_JS,
                cellClass='ag-signal-cell',
            )
        elif col == 'name':
            gb.configure_column(
                col,
                headerName='Company',
                width=140,
                cellStyle={'color': 'var(--t-text-secondary)', 'fontSize': '0.7rem', 'whiteSpace': 'nowrap', 'overflow': 'hidden', 'textOverflow': 'ellipsis'},
            )
        elif 'reason' in col_lower:
            gb.configure_column(
                col,
                headerName='Reason',
                width=180,
                cellStyle={'color': 'var(--t-text-secondary)', 'fontSize': '0.65rem', 'whiteSpace': 'nowrap', 'overflow': 'hidden', 'textOverflow': 'ellipsis'},
                tooltipField=col,
            )
        elif col_lower in ['stop_loss', 'target']:
            gb.configure_column(
                col,
                headerName=col.replace('_', ' ').title(),
                width=90,
                valueFormatter=JsCode("function(params) { return params.value ? '$' + params.value.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2}) : '—'; }"),
                cellStyle=FLASH_GREEN_JS,
                type=['numericColumn', 'rightAligned'],
            )
        elif 'rr' in col_lower:
            gb.configure_column(
                col,
                headerName='R/R',
                width=70,
                valueFormatter=JsCode("function(params) { return params.value ? params.value.toFixed(2) : '—'; }"),
                cellStyle=JsCode("function(params) { if (params.value >= 3) return {'color': '#00d4aa', 'fontWeight': '600'}; if (params.value >= 2) return {'color': '#ffb74d'}; return null; }"),
                type=['numericColumn', 'centerAligned'],
            )
        else:
            gb.configure_column(col, width=100)

    # Build final options
    grid_options = gb.build()

    # Frozen column count
    if frozen_cols:
        grid_options['pinnedLeftColCount'] = len([c for c in frozen_cols if c in df.columns])

    return grid_options


def render_signals_grid(df: pd.DataFrame, signal_type: str = 'BUY', grid_key: str = 'signals', height: int = 400):
    """Render professional AG Grid for buy/sell signals"""

    # Filter for signal type
    if signal_type == 'BUY':
        filtered = df[df['signal'] == '🟢 BUY'].sort_values('buy_score', ascending=False).head(20)
        cols = ['ticker', 'name', 'current_price', 'stop_loss', 'target', 'rr_ratio', 'buy_score', 'short_pct', 'top_reason']
    else:
        filtered = df[df['signal'] == '🔴 SELL'].sort_values('sell_score', ascending=False).head(20)
        cols = ['ticker', 'name', 'current_price', 'stop_loss', 'target', 'rr_ratio', 'sell_score', 'price_vs_sma50_pct', 'top_reason', 'signal']

    # Select available columns
    avail_cols = [c for c in cols if c in filtered.columns]
    grid_df = filtered[avail_cols].copy()

    # Rename for display
    rename_map = {
        'current_price': 'Price',
        'buy_score': 'Buy Score',
        'sell_score': 'Sell Score',
        'short_pct': 'Short %',
        'price_vs_sma50_pct': 'vs SMA50 %',
        'top_reason': 'Reason',
        'name': 'Company',
        'ticker': 'Ticker',
        'signal': 'Signal',
        'stop_loss': 'Stop Loss',
        'target': 'Target',
        'rr_ratio': 'R/R',
    }
    grid_df = grid_df.rename(columns=rename_map)

    # Build grid options
    frozen = ['Ticker'] if 'Ticker' in grid_df.columns else []
    grid_options = create_aggrid_options(grid_df, grid_key, frozen_cols=frozen, height=height)

    # Custom CSS for AG Grid
    custom_css = {
        ".ag-root-wrapper": {"font-family": "var(--font-sans)", "--ag-font-size": "12px"},
        ".ag-header": {"background-color": "var(--t-bg-hover)", "border-bottom": "1px solid var(--t-border)"},
        ".ag-header-cell": {"color": "var(--t-text-primary)", "font-weight": "600", "font-size": "0.65rem", "text-transform": "uppercase", "letter-spacing": "0.05em"},
        ".ag-cell": {"border-bottom": "1px solid rgba(48,54,61,0.2)", "display": "flex", "align-items": "center"},
        ".ag-row:hover": {"background-color": "rgba(88,166,255,0.08)"},
        ".ag-row-selected": {"background-color": "rgba(88,166,255,0.15) !important"},
        ".ag-ticker-cell": {"font-weight": "700", "font-size": "0.8rem", "color": "var(--t-text-primary)"},
        ".ag-signal-cell": {"display": "flex", "align-items": "center", "justify-content": "center", "border-radius": "3px", "padding": "2px 8px", "font-weight": "700", "font-size": "0.65rem", "text-transform": "uppercase"},
        ".ag-pinned-left-cols-container": {"border-right": "2px solid var(--t-border)"},
        ".ag-theme-streamlit": {"--ag-font-size": "12px", "--ag-row-height": "32px", "--ag-header-height": "36px"},
    }

    # Render grid
    grid_response = AgGrid(
        grid_df,
        gridOptions=grid_options,
        height=height,
        width='100%',
        data_return_mode=DataReturnMode.FILTERED_AND_SORTED,
        update_mode=GridUpdateMode.MODEL_CHANGED,
        fit_columns_on_grid_load=False,
        allow_unsafe_jscode=True,
        enable_enterprise_modules=False,
        theme='streamlit',
        custom_css=custom_css,
        key=grid_key,
        reload_data=False,
    )

    return grid_response


def render_full_signals_grid(df: pd.DataFrame, grid_key: str = 'full_signals', height: int = 500):
    """Render full signals grid with all columns for detailed analysis"""

    # Select relevant columns
    cols = ['ticker', 'name', 'sector', 'signal', 'current_price', 'buy_score', 'sell_score',
            'short_pct', 'price_vs_sma50_pct', 'rr_ratio', 'target', 'stop_loss', 'top_reason']
    avail_cols = [c for c in cols if c in df.columns]
    grid_df = df[avail_cols].copy()

    # Rename for display
    rename_map = {
        'current_price': 'Price',
        'buy_score': 'Buy Score',
        'sell_score': 'Sell Score',
        'short_pct': 'Short %',
        'price_vs_sma50_pct': 'vs SMA50 %',
        'rr_ratio': 'R/R',
        'target': 'Target',
        'stop_loss': 'Stop',
        'top_reason': 'Reason',
        'name': 'Company',
        'ticker': 'Ticker',
        'signal': 'Signal',
        'sector': 'Sector',
    }
    grid_df = grid_df.rename(columns=rename_map)

    # Sort by signal priority
    signal_order = {'🟢 BUY': 0, '🟡 HOLD': 1, '🟡 WATCH': 1, '🔴 SELL': 2, '🔴 AVOID': 2}
    grid_df['_sort'] = grid_df['Signal'].map(signal_order).fillna(3)
    grid_df = grid_df.sort_values(['_sort', 'Buy Score'], ascending=[True, False]).drop('_sort', axis=1)

    frozen = ['Ticker'] if 'Ticker' in grid_df.columns else []
    grid_options = create_aggrid_options(grid_df, grid_key, frozen_cols=frozen, height=height)

    custom_css = {
        ".ag-root-wrapper": {"font-family": "var(--font-sans)", "--ag-font-size": "12px"},
        ".ag-header": {"background-color": "var(--t-bg-hover)", "border-bottom": "1px solid var(--t-border)"},
        ".ag-header-cell": {"color": "var(--t-text-primary)", "font-weight": "600", "font-size": "0.65rem", "text-transform": "uppercase", "letter-spacing": "0.05em"},
        ".ag-cell": {"border-bottom": "1px solid rgba(48,54,61,0.2)"},
        ".ag-row:hover": {"background-color": "rgba(88,166,255,0.08)"},
        ".ag-ticker-cell": {"font-weight": "700", "font-size": "0.8rem"},
        ".ag-signal-cell": {"display": "flex", "align-items": "center", "justify-content": "center", "border-radius": "3px", "padding": "2px 8px", "font-weight": "700", "font-size": "0.65rem", "text-transform": "uppercase"},
        ".ag-pinned-left-cols-container": {"border-right": "2px solid var(--t-border)"},
    }

    grid_response = AgGrid(
        grid_df,
        gridOptions=grid_options,
        height=height,
        width='100%',
        data_return_mode=DataReturnMode.FILTERED_AND_SORTED,
        update_mode=GridUpdateMode.MODEL_CHANGED,
        fit_columns_on_grid_load=False,
        allow_unsafe_jscode=True,
        enable_enterprise_modules=False,
        theme='streamlit',
        custom_css=custom_css,
        key=grid_key,
        reload_data=False,
    )

    return grid_response