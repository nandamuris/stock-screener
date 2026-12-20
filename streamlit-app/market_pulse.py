"""
Market Pulse — Unified Market Context + Order Panel
===================================================
Designed for day/swing trading:

- Regime banner (SPY trend, VIX, breadth) — Risk-On / Caution / Risk-Off
- Sector strip — leaders vs laggards
- Order table sorted by R:R first, then score
- ATR(14) column ($ and % of price) — volatility context for stop placement
- Position sizing — shares @ user-defined risk % using ATR-based stops
- Premarket gap % and RVOL — day-trade context
- DOM link — open any ticker in Level 2 DOM panel

Uses st.components.v1.html so custom HTML/CSS renders reliably.
"""

import streamlit as st
import pandas as pd
import yfinance as yf
from typing import Optional, Dict, Any, Tuple
from datetime import datetime, timedelta


# ---------------------------------------------------------------------------
# Sector performance data (from user's sector view, 2026-12-19)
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
    yellow = T.get("yellow", "#DBAB09")
    blue = T.get("blue", "#539BF5")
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
        border-left: 3px solid {blue};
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

    /* Regime banner */
    .mp-regime-banner {{
        display: flex;
        align-items: center;
        gap: 14px;
        padding: 10px 14px;
        background: {card};
        border: 1px solid {border};
        border-radius: 10px;
        margin-bottom: 10px;
        flex-wrap: wrap;
    }}

    .mp-regime-item {{
        display: flex;
        flex-direction: column;
        gap: 2px;
        min-width: 110px;
    }}

    .mp-regime-label {{
        font-size: 0.68rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.3px;
        color: {text};
        opacity: 0.6;
        font-family: {sans};
    }}

    .mp-regime-value {{
        font-family: {mono};
        font-size: 1.05rem;
        font-weight: 700;
        color: {bright};
    }}

    .mp-regime-value.ok {{ color: {green}; }}
    .mp-regime-value.warn {{ color: {yellow}; }}
    .mp-regime-value.bad {{ color: {red}; }}

    .mp-regime-sep {{
        width: 1px;
        height: 20px;
        background: {border};
        opacity: 0.4;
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

    .mp-bloom-row .sec-chg.up {{ color: {green}; }}
    .mp-bloom-row .sec-chg.down {{ color: {red}; }}

    /* Order table */
    .mp-term-table {{
        width: 100%;
        border-collapse: collapse;
        font-size: 11px;
        font-family: {mono};
        background: {bg};
    }}

    .mp-term-table th {{
        text-align: left;
        color: {text};
        border-bottom: 0.5px solid {border};
        padding: 5px 6px;
        font-weight: 600;
        font-size: 9px;
        text-transform: uppercase;
        letter-spacing: 0.2px;
        background: {card};
        cursor: pointer;
    }}

    .mp-term-table td {{
        padding: 5px 6px;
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
        background: {blue}1a;
    }}

    .mp-ticker {{
        color: {bright};
        font-weight: 700;
    }}

    .mp-signal-pill {{
        display: inline-flex;
        align-items: center;
        gap: 4px;
        padding: 2px 7px;
        border-radius: 999px;
        font-size: 0.7rem;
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

    .rr-good {{ color: {green}; font-weight: 700; }}
    .rr-ok {{ color: {yellow}; font-weight: 700; }}
    .rr-bad {{ color: {red}; font-weight: 700; }}

    .atr-cell {{
        font-family: {mono};
        font-size: 10px;
        opacity: 0.8;
    }}

    .pos-size {{
        font-family: {mono};
        font-weight: 600;
    }}

    .risk-dollar {{
        font-family: {mono};
        font-size: 10px;
    }}

    .gap-up {{ color: {green}; font-weight: 600; }}
    .gap-down {{ color: {red}; font-weight: 600; }}
    .gap-flat {{ color: {text}; opacity: 0.6; }}

    .rvol-high {{ color: {green}; font-weight: 600; }}
    .rvol-low {{ color: {text}; opacity: 0.6; }}

    .stop-cell {{
        font-family: {mono};
        font-size: 10px;
    }}
    </style>
    """


# ---------------------------------------------------------------------------
# Regime data
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300, show_spinner=False)
def _fetch_regime_data() -> Dict[str, Any]:
    """Fetch SPY, VIX data for the regime banner."""
    result = {
        "spy_price": None,
        "spy_sma20": None,
        "spy_sma50": None,
        "spy_sma200": None,
        "vix": None,
    }

    try:
        spy = yf.download("SPY", period="260d", interval="1d", progress=False, auto_adjust=True)
        if not spy.empty:
            if isinstance(spy.columns, pd.MultiIndex):
                spy.columns = spy.columns.get_level_values(0)
            close = spy["Close"]
            result["spy_price"] = float(close.iloc[-1])
            result["spy_sma20"] = float(close.rolling(20).mean().iloc[-1])
            result["spy_sma50"] = float(close.rolling(50).mean().iloc[-1])
            result["spy_sma200"] = float(close.rolling(200).mean().iloc[-1])
    except Exception:
        pass

    try:
        vix = yf.download("^VIX", period="5d", interval="1d", progress=False, auto_adjust=True)
        if not vix.empty:
            if isinstance(vix.columns, pd.MultiIndex):
                vix.columns = vix.columns.get_level_values(0)
            result["vix"] = float(vix["Close"].iloc[-1])
    except Exception:
        pass

    return result


def _regime_status(spy_price, sma20, sma50, sma200, vix) -> Tuple[str, str]:
    """Return (regime_label, regime_color_class)."""
    score = 0
    if spy_price and sma200:
        score += 1 if spy_price > sma200 else -1
    if spy_price and sma50:
        score += 1 if spy_price > sma50 else -1
    if spy_price and sma20:
        score += 1 if spy_price > sma20 else -1
    if vix:
        score += 1 if vix < 15 else (-1 if vix > 25 else 0)

    if score >= 2:
        return "Risk-On", "ok"
    if score <= -2:
        return "Risk-Off", "bad"
    return "Caution", "warn"


def render_regime_banner(df: Optional[pd.DataFrame], T: dict) -> str:
    """Build HTML for the top regime banner."""
    data = _fetch_regime_data()
    label, cls = _regime_status(
        data["spy_price"], data["spy_sma20"], data["spy_sma50"],
        data["spy_sma200"], data["vix"],
    )

    green = T.get("green", "#3FB950")
    red = T.get("red", "#F85149")
    yellow = T.get("yellow", "#DBAB09")
    bright = T.get("bright", "#F9FAFB")
    mono = T.get("font-mono", "'SFMono-Regular', Consolas, monospace")

    adv = dec = 0
    if df is not None and not df.empty and "price_vs_sma50_pct" in df.columns:
        try:
            pct = pd.to_numeric(df["price_vs_sma50_pct"], errors="coerce")
            adv = int((pct > 0).sum())
            dec = int((pct < 0).sum())
        except Exception:
            pass

    vix_val = data["vix"]
    vix_str = f"{vix_val:.1f}" if vix_val else "—"
    vix_cls = "ok" if vix_val and vix_val < 20 else ("warn" if vix_val and vix_val < 30 else "bad")

    spy_str = f"${data['spy_price']:,.2f}" if data["spy_price"] else "—"
    sma20_str = f"${data['spy_sma20']:,.2f}" if data["spy_sma20"] else "—"
    sma50_str = f"${data['spy_sma50']:,.2f}" if data["spy_sma50"] else "—"
    sma200_str = f"${data['spy_sma200']:,.2f}" if data["spy_sma200"] else "—"

    html = '<div class="mp-section-title">🎯 Market Regime</div>'
    html += '<div class="mp-regime-banner">'

    html += f'''
    <div style="flex:1; min-width:140px; display:flex; align-items:center; gap:8px;">
        <span class="mp-regime-label">Regime</span>
        <span class="mp-regime-value {cls}">{label}</span>
    </div>
    <div class="mp-regime-sep"></div>
    '''

    html += f'''
    <div class="mp-regime-item">
        <span class="mp-regime-label">SPY</span>
        <span class="mp-regime-value">{spy_str}</span>
    </div>
    <div class="mp-regime-item">
        <span class="mp-regime-label">SMA20</span>
        <span class="mp-regime-value">{sma20_str}</span>
    </div>
    <div class="mp-regime-item">
        <span class="mp-regime-label">SMA50</span>
        <span class="mp-regime-value">{sma50_str}</span>
    </div>
    <div class="mp-regime-item">
        <span class="mp-regime-label">SMA200</span>
        <span class="mp-regime-value">{sma200_str}</span>
    </div>
    <div class="mp-regime-sep"></div>
    '''

    html += f'''
    <div class="mp-regime-item">
        <span class="mp-regime-label">VIX</span>
        <span class="mp-regime-value {vix_cls}">{vix_str}</span>
    </div>
    <div class="mp-regime-sep"></div>
    '''

    breadth_cls = "ok" if adv >= dec else ("warn" if adv > 0 else "bad")
    html += f'''
    <div class="mp-regime-item">
        <span class="mp-regime-label">Adv/Decl</span>
        <span class="mp-regime-value {breadth_cls}">{adv}/{dec}</span>
    </div>
    '''

    html += '</div>'
    html += '<div class="mp-caption">Regime = Risk-On when SPY above key SMAs and VIX < 15. Use to size aggression.</div>'
    return html


# ---------------------------------------------------------------------------
# ATR data
# ---------------------------------------------------------------------------
@st.cache_data(ttl=600, show_spinner=False)
def _fetch_atr_data(tickers: list[str]) -> Dict[str, Dict[str, float]]:
    """Fetch ATR(14) for a list of tickers."""
    result: Dict[str, Dict[str, float]] = {}
    if not tickers:
        return result

    try:
        data = yf.download(tickers, period="60d", interval="1d", progress=False, auto_adjust=True, group_by="ticker")
        if data.empty:
            return result

        if len(tickers) == 1:
            data = {tickers[0]: data}

        for tk in tickers:
            try:
                df_tk = data.get(tk)
                if df_tk is None or df_tk.empty:
                    continue
                if isinstance(df_tk.columns, pd.MultiIndex):
                    df_tk.columns = df_tk.columns.get_level_values(0)

                high = df_tk["High"]
                low = df_tk["Low"]
                close = df_tk["Close"]

                high_low = high - low
                high_prev = (high - close.shift()).abs()
                low_prev = (low - close.shift()).abs()
                tr = pd.concat([high_low, high_prev, low_prev], axis=1).max(axis=1)
                atr = tr.ewm(alpha=1 / 14, adjust=False).mean().iloc[-1]
                price = float(close.iloc[-1])

                if pd.notna(atr) and price > 0:
                    result[tk] = {
                        "atr": float(atr),
                        "atr_pct": float(atr / price * 100),
                    }
            except Exception:
                continue
    except Exception:
        pass

    return result


# ---------------------------------------------------------------------------
# Premarket gap / RVOL data
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300, show_spinner=False)
def _fetch_premarket_data(tickers: list[str]) -> Dict[str, Dict[str, float]]:
    """Fetch premarket gap % and relative volume for tickers."""
    result: Dict[str, Dict[str, float]] = {}
    if not tickers:
        return result

    try:
        data = yf.download(tickers, period="5d", interval="1d", progress=False, auto_adjust=True, group_by="ticker")
        if data.empty:
            return result

        if len(tickers) == 1:
            data = {tickers[0]: data}

        for tk in tickers:
            try:
                df_tk = data.get(tk)
                if df_tk is None or len(df_tk) < 2:
                    continue
                if isinstance(df_tk.columns, pd.MultiIndex):
                    df_tk.columns = df_tk.columns.get_level_values(0)

                close = df_tk["Close"]
                volume = df_tk["Volume"]

                prev_close = float(close.iloc[-2])
                last_close = float(close.iloc[-1])
                gap_pct = ((last_close - prev_close) / prev_close * 100) if prev_close else 0

                last_vol = float(volume.iloc[-1])
                avg_vol = float(volume.rolling(20).mean().iloc[-1]) if len(volume) >= 20 else last_vol
                rvol = last_vol / avg_vol if avg_vol > 0 else 0

                result[tk] = {
                    "gap_pct": float(gap_pct),
                    "rvol": float(rvol),
                }
            except Exception:
                continue
    except Exception:
        pass

    return result


# ---------------------------------------------------------------------------
# Position sizing helpers
# ---------------------------------------------------------------------------
def _position_size(entry: float, stop: float, equity: float, risk_pct: float) -> Dict[str, Any]:
    """Calculate shares to buy based on risk % and ATR stop.

    risk_dollars = equity × risk_pct
    risk_per_share = |entry - stop|
    shares = risk_dollars / risk_per_share
    """
    risk_dollars = equity * (risk_pct / 100.0)
    risk_per_share = abs(entry - stop)

    if risk_per_share <= 0:
        return {"shares": 0, "risk_dollars": 0.0, "position_value": 0.0}

    shares = int(risk_dollars / risk_per_share)
    position_value = shares * entry

    return {
        "shares": shares,
        "risk_dollars": risk_dollars,
        "position_value": position_value,
    }


# ---------------------------------------------------------------------------
# Order table
# ---------------------------------------------------------------------------
def render_order_table(
    df: pd.DataFrame,
    T: dict,
    signal_filter: str = "All",
    atr_data: Optional[Dict] = None,
    premarket_data: Optional[Dict] = None,
    sort_by: str = "rr",
    equity: float = 100000.0,
    risk_pct: float = 1.0,
    atr_mult: float = 2.0,
) -> str:
    """Build HTML for the BUY/SELL order panel table.

    Columns: Ticker, Signal, Price, ATR%, Suggested Stop, Position Size, Risk $, R:R, Gap %, RVOL
    Sorted by R:R first (then score).
    """
    if df is None or df.empty:
        return '<div class="mp-section-title">📋 Order Panel — Signals</div><div class="mp-caption">No signal data available.</div>'

    work = df.copy()
    work["_sig"] = work["signal"].apply(_norm_signal)

    if signal_filter != "All":
        work = work[work["_sig"] == signal_filter]

    work = work.drop_duplicates(subset=["ticker"], keep="first")

    # Compute R:R for sorting
    if "rr_ratio" not in work.columns or work["rr_ratio"].isna().all():
        cp = pd.to_numeric(work.get("current_price"), errors="coerce")
        sl = pd.to_numeric(work.get("stop_loss"), errors="coerce")
        tp = pd.to_numeric(work.get("target_price"), errors="coerce")
        risk = (cp - sl).abs()
        reward = (tp - cp).abs()
        work["_rr"] = reward / risk
    else:
        work["_rr"] = pd.to_numeric(work["rr_ratio"], errors="coerce")

    if "buy_score" in work.columns:
        work["_score_sort"] = pd.to_numeric(work["buy_score"], errors="coerce").fillna(0)
    else:
        work["_score_sort"] = pd.to_numeric(work.get("score", 0), errors="coerce").fillna(0)

    sig_order = {"BUY": 0, "SELL": 1, "HOLD": 2}
    work["_sig_order"] = work["_sig"].map(sig_order).fillna(99)

    if sort_by == "rr":
        work = work.sort_values(["_sig_order", "_rr", "_score_sort"], ascending=[True, False, False])
    else:
        work = work.sort_values(["_sig_order", "_score_sort", "_rr"], ascending=[True, False, False])

    work = work.head(25)

    green = T.get("green", "#3FB950")
    red = T.get("red", "#F85149")
    yellow = T.get("yellow", "#DBAB09")
    mono = T.get("font-mono", "'SFMono-Regular', Consolas, monospace")

    html = '<div class="mp-section-title">📋 Order Panel — Signals</div>'
    html += f'<div class="mp-caption">Sorted by R:R first · {len(work)} signal(s) · Filter: {signal_filter} · Risk: {risk_pct}% of ${equity:,.0f} equity · Stop: {atr_mult}×ATR</div>'
    html += '<table class="mp-term-table">'
    html += (
        '<thead><tr>'
        '<th>Ticker</th>'
        '<th>Signal</th>'
        '<th>Price</th>'
        '<th>ATR %</th>'
        '<th>Suggested Stop</th>'
        '<th>Position Size</th>'
        '<th>Risk $</th>'
        '<th>R:R</th>'
        '<th>Gap %</th>'
        '<th>RVOL</th>'
        '</tr></thead>'
        '<tbody>'
    )

    for _, r in work.iterrows():
        tk = r.get("ticker", "—")
        px = float(r.get("current_price", 0)) if pd.notna(r.get("current_price")) else 0
        px_str = f"${px:,.2f}" if px else "—"
        sig = r.get("_sig", "HOLD")
        sig_cls = "buy" if sig == "BUY" else ("sell" if sig == "SELL" else "hold")
        score = r.get("buy_score", r.get("score", 0))
        score_str = f"{float(score):.0f}" if pd.notna(score) else "—"
        phase = str(r.get("phase", "—"))

        rr = r.get("_rr")
        rr_val = float(rr) if pd.notna(rr) else 0
        if rr_val >= 2.0:
            rr_cls, rr_str = "rr-good", f"{rr_val:.2f}"
        elif rr_val >= 1.5:
            rr_cls, rr_str = "rr-ok", f"{rr_val:.2f}"
        else:
            rr_cls, rr_str = "rr-bad", f"{rr_val:.2f}"

        # ATR-based suggested stop
        atr_d = (atr_data or {}).get(tk, {})
        atr_val = atr_d.get("atr", 0)
        atr_pct = atr_d.get("atr_pct", 0)
        atr_str = f"{atr_pct:.1f}%" if atr_pct else "—"
        atr_cls = "ok" if atr_pct < 2 else ("warn" if atr_pct < 4 else "bad")

        # Suggested stop: entry - mult×ATR for BUY, entry + mult×ATR for SELL
        if sig == "BUY" and atr_val > 0 and px > 0:
            suggested_stop = px - (atr_mult * atr_val)
        elif sig == "SELL" and atr_val > 0 and px > 0:
            suggested_stop = px + (atr_mult * atr_val)
        else:
            suggested_stop = 0

        stop_str = f"${suggested_stop:,.2f}" if suggested_stop > 0 else "—"

        # Position sizing
        pos = _position_size(px, suggested_stop, equity, risk_pct) if suggested_stop > 0 and px > 0 else {"shares": 0, "risk_dollars": 0, "position_value": 0}
        shares = pos["shares"]
        shares_str = f"{shares:,}" if shares > 0 else "—"
        risk_dollars = pos["risk_dollars"]
        risk_str = f"${risk_dollars:,.0f}" if risk_dollars > 0 else "—"

        # Premarket gap / RVOL
        pm = (premarket_data or {}).get(tk, {})
        gap_pct = pm.get("gap_pct", 0)
        gap_str = f"{gap_pct:+.1f}%" if gap_pct else "—"
        gap_cls = "gap-up" if gap_pct > 1 else ("gap-down" if gap_pct < -1 else "gap-flat")

        rvol = pm.get("rvol", 0)
        rvol_str = f"{rvol:.1f}x" if rvol else "—"
        rvol_cls = "rvol-high" if rvol > 1.5 else ("rvol-low" if rvol else "")

        html += f'''
        <tr>
            <td class="mp-ticker">{tk}</td>
            <td><span class="mp-signal-pill {sig_cls}">{sig}</span></td>
            <td>{px_str}</td>
            <td class="atr-cell"><span class="{atr_cls}">{atr_str}</span></td>
            <td class="stop-cell">{stop_str}</td>
            <td class="pos-size">{shares_str}</td>
            <td class="risk-dollar">{risk_str}</td>
            <td class="{rr_cls}">{rr_str}</td>
            <td class="{gap_cls}">{gap_str}</td>
            <td class="{rvol_cls}">{rvol_str}</td>
        </tr>
        '''

    html += '</tbody></table>'

    # Total risk summary
    total_risk = sum(
        _position_size(
            float(r.get("current_price", 0)) if pd.notna(r.get("current_price")) else 0,
            (float(r.get("current_price", 0)) - atr_mult * ((atr_data or {}).get(r.get("ticker"), {}).get("atr", 0)))
            if (atr_data or {}).get(r.get("ticker"), {}).get("atr", 0) > 0 and float(r.get("current_price", 0)) > 0
            else 0,
            equity, risk_pct,
        )["risk_dollars"]
        for _, r in work.iterrows()
    )
    html += f'<div class="mp-caption">Total risk if all shown signals taken: ${total_risk:,.0f} ({total_risk/equity*100:.1f}% of equity)</div>'

    return html


# ---------------------------------------------------------------------------
# Main render
# ---------------------------------------------------------------------------
def render_market_pulse(
    df: Optional[pd.DataFrame] = None,
    T: Optional[dict] = None,
) -> None:
    """Render the unified Market Pulse dashboard page."""
    if T is None:
        T = {
            "green": "#3FB950",
            "red": "#F85149",
            "yellow": "#DBAB09",
            "blue": "#539BF5",
            "bg": "#0B0E14",
            "card": "#151B26",
            "header": "#1C2330",
            "border": "#2A3340",
            "text": "#E5E7EB",
            "bright": "#F9FAFB",
            "font-sans": "Inter, -apple-system, BlinkMacSystemFont, 'SF Pro Display', 'SF Pro Text', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
            "font-mono": "SFMono-Regular, Consolas, 'Liberation Mono', Menlo, monospace",
        }

    # --- Regime banner ---
    regime_html = render_regime_banner(df, T)

    # --- Sector strip ---
    sector_html = _build_sector_strip(T)

    # --- Prepare signal data ---
    work_df = None
    signal_tickers = []
    if df is not None and not df.empty:
        work_df = df.copy()
        work_df["_sig"] = work_df["signal"].apply(_norm_signal)
        sig_df = work_df[work_df["_sig"].isin(["BUY", "SELL"])]
        sig_df = sig_df.drop_duplicates(subset=["ticker"], keep="first")
        signal_tickers = sig_df["ticker"].tolist()[:25]

    # --- Fetch supporting data ---
    atr_data = _fetch_atr_data(signal_tickers) if signal_tickers else {}
    premarket_data = _fetch_premarket_data(signal_tickers) if signal_tickers else {}

    # --- User inputs for position sizing ---
    st.markdown("### ⚙️ Position Sizing")
    col_eq, col_risk, col_atr = st.columns(3)
    with col_eq:
        equity = st.number_input(
            "Account Equity ($)",
            min_value=1000.0,
            max_value=10000000.0,
            value=100000.0,
            step=1000.0,
            key="mp_equity",
            help="Total account value used for position sizing calculations",
        )
    with col_risk:
        risk_pct = st.number_input(
            "Risk per Trade (%)",
            min_value=0.1,
            max_value=10.0,
            value=1.0,
            step=0.1,
            format="%.1f%%",
            key="mp_risk_pct",
            help="Percentage of equity to risk on each trade",
        )
    with col_atr:
        atr_mult = st.number_input(
            "Stop = N×ATR",
            min_value=1.0,
            max_value=5.0,
            value=2.0,
            step=0.5,
            key="mp_atr_mult",
            help="Suggested stop = entry ± N×ATR(14)",
        )

    # --- Sort selector ---
    sort_by = st.selectbox(
        "Sort signals by",
        options=["R:R (Risk/Reward)", "Score"],
        index=0,
        key="mp_sort_by",
        help="Professional traders sort by R:R first — a high-score stock with poor R:R is a worse trade.",
    )
    sort_key = "rr" if sort_by.startswith("R:R") else "score"

    # --- Signal filter ---
    col_f, col_s = st.columns([1, 3])
    with col_f:
        signal_filter = st.selectbox(
            "Filter signals",
            options=["All", "BUY", "SELL"],
            index=0,
            key="mp_signal_filter",
        )

    # --- Order table ---
    table_html = render_order_table(
        work_df, T,
        signal_filter=signal_filter,
        atr_data=atr_data,
        premarket_data=premarket_data,
        sort_by=sort_key,
        equity=equity,
        risk_pct=risk_pct,
        atr_mult=atr_mult,
    )

    # --- DOM link ---
    dom_html = ""
    if signal_tickers:
        dom_html = """
        <div class="mp-section-title">🔗 Open in DOM Panel</div>
        <div class="mp-caption">Select a ticker to view its Level 2 order book (depth chart, heatmap, liquidity).</div>
        """

    # --- Assemble full HTML ---
    css = _theme_css(T)
    full_html = f"""
    <!DOCTYPE html>
    <html>
    <head><meta charset="UTF-8"></head>
    <body class="mp-root">
    {css}
    <div style="padding: 4px 0;">
        {regime_html}
        {sector_html}
        <div style="height: 12px;"></div>
        {table_html}
        {dom_html}
    </div>
    </body>
    </html>
    """

    st.components.v1.html(full_html, height=900, scrolling=True)

    # --- DOM link (Streamlit control) ---
    if signal_tickers:
        st.markdown("---")
        col_d1, col_d2 = st.columns([3, 1])
        with col_d1:
            dom_ticker = st.selectbox(
                "Ticker",
                options=signal_tickers,
                index=0,
                key="mp_dom_ticker",
                label_visibility="collapsed",
            )
        with col_d2:
            if st.button("Open in DOM →", key="mp_open_dom", use_container_width=True, type="primary"):
                from ticker_link import get_ticker_link
                get_ticker_link().set_ticker(dom_ticker)
                st.session_state["active_page"] = "📊 DOM Panel"
                st.rerun()


def _build_sector_strip(T: dict) -> str:
    """Build HTML for the sector performance strip."""
    ordered = sorted(SECTOR_PERFORMANCE, key=lambda s: s["change_pct"], reverse=True)
    leaders = [s for s in ordered if s["change_pct"] > 0]
    laggards = [s for s in ordered if s["change_pct"] < 0]

    green = T.get("green", "#3FB950")
    red = T.get("red", "#F85149")
    bright = T.get("bright", "#F9FAFB")
    text = T.get("text", "#E5E7EB")
    mono = T.get("font-mono", "'SFMono-Regular', Consolas, monospace")

    html = ''
    html += '<div class="mp-section-title">🌐 Market Context — Sector Performance</div>'
    html += '<div class="mp-caption">Sector ETF returns. Green = leading, Red = lagging. Use for regime awareness before sizing orders.</div>'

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
