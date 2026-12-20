"""
Market Pulse — Unified Market Context + Order Panel
===================================================
Combines sector performance (market regime awareness) with the BUY/SELL
order panel into a single dashboard page.

Uses st.components.v1.html so custom HTML/CSS renders reliably instead of
being escaped as literal text by st.markdown.
"""

import streamlit as st
import pandas as pd
from typing import Optional, Dict, Any


# ---------------------------------------------------------------------------
# Sector performance data (from user's sector view, 2026-12-19)
# Each entry: name, symbol, change_pct
# ---------------------------------------------------------------------------
SECTOR_PERFORMANCE = [
    {"name": "Communication", "symbol": "XLC", "change_pct": 10.93},
    {"name": "Technology", "symbol": "XLK", "change_pct": 4.72},
    {"name": "Real Estate", "symbol": "XLRE", "change_pct": 3.31},
    {"name": "Industrial", "symbol": "XLI", "change_pct": 2.86},
    {"name": "Consumer Discretionary", "symbol": "XLY", "change_pct": 1.54},
    {"name": "Healthcare", "symbol": "XLV", "change_pct": 0.33},
    {"name": "Utilities", "symbol": "XLU", "change_pct": -0.09},
    {"name": "Consumer Staples", "symbol": "XLP", "change_pct": -0.80},
    {"name": "Materials", "symbol": "XLB", "change_pct": -0.93},
    {"name": "Financial", "symbol": "XLF", "change_pct": -1.21},
    {"name": "Energy", "symbol": "XLE", "change_pct": -1.38},
]


def _norm_signal(sig: str) -> str:
    """Normalize a raw signal string to BUY / SELL / HOLD."""
    t = str(sig).upper()
    if "BUY" in t and "SELL" not in t:
        return "BUY"
    if "SELL" in t and "BUY" not in t:
        return "SELL"
    return "HOLD"


def _theme_css(T: dict) -> str:
    """Build inline CSS from theme dict so the component is self-contained."""
    green = T.get("green", "#3FB950")
    red = T.get("red", "#F85149")
    bg = T.get("bg", "#0B0E14")
    card = T.get("card", "#151B26")
    header = T.get("header", "#1C2330")
    border = T.get("border", "#2A3340")
    text = T.get("text", "#E5E7EB")
    bright = T.get("bright", "#F9FAFB")
    mono = T.get("font-mono", "'SFMono-Regular', Consolas, monospace")
    sans = T.get("font-sans", "Inter, -apple-system, sans-serif")

    return f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=SF+Mono&display=swap');

    .mp-root {{
        font-family: {sans};
        font-size: 13px;
        color: {text};
        background: {bg};
    }}

    .mp-section-title {{
        font-size: 0.85rem;
        font-weight: 600;
        color: {bright};
        margin: 0.75rem 0 0.4rem;
        border-left: 3px solid #539BF5;
        padding-left: 8px;
        font-family: {sans};
    }}

    .mp-caption {{
        font-size: 0.72rem;
        color: {text};
        opacity: 0.6;
        margin-bottom: 0.75rem;
        font-family: {sans};
    }}

    /* Sector strip */
    .mp-bloom-wrap {{
        background: {bg};
        border: 1px solid {border};
        border-radius: 10px;
        overflow: hidden;
        margin-bottom: 6px;
    }}

    .mp-bloom-row {{
        display: flex;
        align-items: center;
        gap: 12px;
        padding: 6px 12px;
        border-bottom: 0.5px solid {border}33;
        font-family: {mono};
        font-size: 12px;
    }}

    .mp-bloom-row:last-child {{
        border-bottom: none;
    }}

    .mp-bloom-row .sec-link {{
        flex: 0 0 auto;
        min-width: 150px;
        text-decoration: none;
        color: {bright};
        font-weight: 700;
    }}

    .mp-bloom-row .sec-sym {{
        flex: 0 0 auto;
        min-width: 60px;
        color: {text};
        opacity: 0.6;
        font-weight: 600;
    }}

    .mp-bloom-row .sec-price {{
        flex: 0 0 auto;
        min-width: 90px;
        text-align: right;
        font-weight: 700;
        color: {bright};
    }}

    .mp-bloom-row .sec-chg {{
        flex: 0 0 auto;
        min-width: 70px;
        text-align: right;
        font-weight: 700;
    }}

    .mp-bloom-row .sec-chg.up {{
        color: {green};
    }}

    .mp-bloom-row .sec-chg.down {{
        color: {red};
    }}

    /* Order table */
    .mp-term-table {{
        width: 100%;
        border-collapse: collapse;
        font-size: 12px;
        font-family: {mono};
        background: {bg};
    }}

    .mp-term-table th {{
        text-align: left;
        color: {text};
        border-bottom: 0.5px solid {border};
        padding: 6px 8px;
        font-weight: 600;
        font-size: 10px;
        text-transform: uppercase;
        letter-spacing: 0.3px;
        background: {card};
    }}

    .mp-term-table td {{
        padding: 6px 8px;
        border-bottom: 0.5px solid {border}33;
        color: {text};
    }}

    .mp-term-table tr:nth-child(even) td {{
        background: {card};
    }}

    .mp-term-table tr:nth-child(odd) td {{
        background: {bg};
    }}

    .mp-term-table tr:hover td {{
        background: #539BF51a;
    }}

    .mp-ticker {{
        color: {bright};
        font-weight: 700;
    }}

    .mp-signal-pill {{
        display: inline-flex;
        align-items: center;
        gap: 4px;
        padding: 2px 8px;
        border-radius: 999px;
        font-size: 0.72rem;
        font-weight: 700;
        font-family: {mono};
    }}

    .mp-signal-pill.buy {{
        background: {green}18;
        color: {green};
        border: 0.5px solid {green}55;
    }}

    .mp-signal-pill.sell {{
        background: {red}18;
        color: {red};
        border: 0.5px solid {red}55;
    }}

    .mp-filter-wrap {{
        display: flex;
        gap: 8px;
        align-items: center;
        margin-bottom: 0.5rem;
    }}
    </style>
    """


def render_sector_strip(sectors: list[dict], T: dict) -> str:
    """Build HTML for the top sector performance strip."""
    ordered = sorted(sectors, key=lambda s: s["change_pct"], reverse=True)
    leaders = [s for s in ordered if s["change_pct"] > 0]
    laggards = [s for s in ordered if s["change_pct"] < 0]

    html = ''
    html += '<div class="mp-section-title">🌐 Market Context — Sector Performance</div>'
    html += '<div class="mp-caption">Sector ETF returns. Green = leading, Red = lagging. Use for regime awareness before sizing orders.</div>'

    # Leaders row
    if leaders:
        html += '<div class="mp-bloom-wrap">'
        for s in leaders:
            chg = s["change_pct"]
            html += f"""
            <div class="mp-bloom-row">
                <span class="sec-link">{s['name']}</span>
                <span class="sec-sym">{s['symbol']}</span>
                <span class="sec-price">—</span>
                <span class="sec-chg up">+{chg:+.2f}%</span>
            </div>
            """
        html += '</div>'

    # Laggards row
    if laggards:
        html += '<div class="mp-bloom-wrap">'
        for s in laggards:
            chg = s["change_pct"]
            html += f"""
            <div class="mp-bloom-row">
                <span class="sec-link">{s['name']}</span>
                <span class="sec-sym">{s['symbol']}</span>
                <span class="sec-price">—</span>
                <span class="sec-chg down">{chg:+.2f}%</span>
            </div>
            """
        html += '</div>'

    return html


def render_order_table(df: pd.DataFrame, T: dict, signal_filter: str = "All") -> str:
    """Build HTML for the BUY/SELL order panel table."""
    if df is None or df.empty:
        return '<div class="mp-section-title">📋 Order Panel — Signals</div><div class="mp-caption">No signal data available.</div>'

    work = df.copy()
    work["_sig"] = work["signal"].apply(_norm_signal)

    if signal_filter != "All":
        work = work[work["_sig"] == signal_filter]

    work = work.drop_duplicates(subset=["ticker"], keep="first")

    sig_order = {"BUY": 0, "SELL": 1, "HOLD": 2}
    work["_sig_order"] = work["_sig"].map(sig_order).fillna(99)
    if "buy_score" in work.columns:
        work["_score_sort"] = pd.to_numeric(work["buy_score"], errors="coerce").fillna(
            pd.to_numeric(work.get("score", 0), errors="coerce").fillna(0)
        )
    else:
        work["_score_sort"] = pd.to_numeric(work.get("score", 0), errors="coerce").fillna(0)
    work = work.sort_values(["_sig_order", "_score_sort"], ascending=[True, False])
    work = work.head(25)

    html = '<div class="mp-section-title">📋 Order Panel — Signals</div>'
    html += '<table class="mp-term-table">'
    html += '<thead><tr><th>Ticker</th><th>Signal</th><th>Price</th><th>Score</th><th>Phase</th><th>R:R</th></tr></thead>'
    html += '<tbody>'

    for _, r in work.iterrows():
        tk = r.get("ticker", "—")
        px = float(r.get("current_price", 0)) if pd.notna(r.get("current_price")) else 0
        px_str = f"${px:,.2f}" if px else "—"
        sig = r.get("_sig", "HOLD")
        sig_cls = "buy" if sig == "BUY" else ("sell" if sig == "SELL" else "hold")
        score = r.get("buy_score", r.get("score", 0))
        score_str = f"{float(score):.0f}" if pd.notna(score) else "—"
        phase = str(r.get("phase", "—"))
        rr = r.get("rr_ratio")
        rr_str = f"{float(rr):.2f}" if pd.notna(rr) else "—"

        html += f'''
        <tr>
            <td class="mp-ticker">{tk}</td>
            <td><span class="mp-signal-pill {sig_cls}">{sig}</span></td>
            <td>{px_str}</td>
            <td>{score_str}</td>
            <td>{phase}</td>
            <td>{rr_str}</td>
        </tr>
        '''

    html += '</tbody></table>'
    html += f'<div class="mp-caption">{len(work)} signal(s) shown · Filter: {signal_filter}</div>'
    return html


def render_market_pulse(df: Optional[pd.DataFrame] = None, T: Optional[dict] = None) -> None:
    """Render the unified Market Pulse dashboard page.

    Args:
        df: Screener DataFrame with signal data (ticker, signal, current_price, etc.)
        T: Theme dict with color tokens (green, red, bg, card, etc.)
    """
    if T is None:
        T = {
            "green": "#3FB950",
            "red": "#F85149",
            "bg": "#0B0E14",
            "card": "#151B26",
            "header": "#1C2330",
            "border": "#2A3340",
            "text": "#E5E7EB",
            "bright": "#F9FAFB",
            "font-sans": "Inter, -apple-system, BlinkMacSystemFont, 'SF Pro Display', 'SF Pro Text', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
            "font-mono": "SFMono-Regular, Consolas, 'Liberation Mono', Menlo, monospace",
        }

    css = _theme_css(T)
    sector_html = render_sector_strip(SECTOR_PERFORMANCE, T)
    table_html = render_order_table(df, T)

    # Build a single HTML document with inline CSS so it renders reliably
    full_html = f"""
    <!DOCTYPE html>
    <html>
    <head><meta charset="UTF-8"></head>
    <body class="mp-root">
    {css}
    <div style="padding: 4px 0;">
        {sector_html}
        <div style="height: 16px;"></div>
        {table_html}
    </div>
    </body>
    </html>
    """

    st.components.v1.html(full_html, height=700, scrolling=True)
