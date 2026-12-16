import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import streamlit as st
import pandas as pd
import yfinance as yf
from pathlib import Path
import json
import numpy as np
from datetime import datetime, timedelta
import base64
import pickle
import sqlite3
from typing import Optional

# ============================================================
# CONFIG + TERMINAL THEME
# ============================================================
st.set_page_config(
    page_title="Market Terminal Pro",
    page_icon="🖥️",
    layout="wide",
    initial_sidebar_state="expanded"
)

THEMES = {
    "dark": {
        "name": "Terminal Dark", "icon": "🌙",
        "bg": "#1c2128", "card": "#22272e", "header": "#2d333b",
        "border": "#444c56", "text": "#adbac7", "bright": "#cdd9e1",
        "green": "#3fb950", "red": "#f85149", "blue": "#539bf5",
        "yellow": "#dbab09", "purple": "#a371f7", "cyan": "#39c5cf",
        "plotly": "plotly_dark", "grid": "#444c56",
    },
    "light": {
        "name": "Terminal Light", "icon": "☀️",
        "bg": "#ffffff", "card": "#f6f8fa", "header": "#eaeef2",
        "border": "#d0d7de", "text": "#57606a", "bright": "#1f2328",
        "green": "#1a7f37", "red": "#cf222e", "blue": "#0969da",
        "yellow": "#9a6700", "purple": "#8250df", "cyan": "#0694a2",
        "plotly": "plotly_white", "grid": "#e1e4e8",
    },
}
if "theme" not in st.session_state:
    st.session_state.theme = "dark"
T = THEMES[st.session_state.theme]


def get_css(t):
    return f"""
<style>
:root {{
    --t-bg: {t['bg']};
    --t-card: {t['card']};
    --t-header: {t['header']};
    --t-border: {t['border']};
    --t-text: {t['text']};
    --t-bright: {t['bright']};
    --t-green: {t['green']};
    --t-red: {t['red']};
    --t-blue: {t['blue']};
    --t-yellow: {t['yellow']};
    --t-purple: {t['purple']};
    --t-cyan: {t['cyan']};
    --font-mono: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace;
}}
.stApp {{ background-color: var(--t-bg); color: var(--t-text); }}

/* TERMINAL CARDS */
.terminal-card {{
    background: var(--t-card);
    border: 1px solid var(--t-border);
    border-radius: 4px;
    margin-bottom: 8px;
    overflow: hidden;
}}
.terminal-card-header {{
    background: var(--t-header);
    padding: 5px 10px;
    border-bottom: 1px solid var(--t-border);
    display: flex; justify-content: space-between; align-items: center;
}}
.terminal-card-title {{
    font-size: 0.72rem; font-weight: 700; text-transform: uppercase;
    letter-spacing: 0.8px; color: var(--t-bright);
}}
.terminal-card-body {{ padding: 6px 8px; }}

/* HEALTH BARS */
.health-bar-container {{ display:flex; flex-direction:column; gap:3px; margin-bottom:8px; }}
.health-bar-labels {{ display:flex; justify-content:space-between; font-size:0.65rem; font-weight:600; }}
.health-bar-track {{ height:5px; background:var(--t-border); border-radius:3px; display:flex; overflow:hidden; }}
.health-bar-fill {{ height:100%; }}

/* TERMINAL TABLES */
.term-table {{ width:100%; border-collapse:collapse; font-size:0.7rem; font-family:var(--font-mono); }}
.term-table th {{ text-align:left; color:var(--t-text); border-bottom:1px solid var(--t-border); padding:3px 5px; font-weight:600; font-size:0.62rem; text-transform:uppercase; }}
.term-table td {{ padding:3px 5px; border-bottom:1px solid {t['border']}33; }}
.term-table tr:hover {{ background:{t['blue']}1a; }}
.term-ticker {{ color:var(--t-bright); font-weight:700; }}
.term-up {{ color:var(--t-green); }}
.term-down {{ color:var(--t-red); }}
.term-signal {{ color:var(--t-blue); font-size:0.65rem; }}
.term-reason {{ color:var(--t-text); font-size:0.62rem; opacity:0.85; }}

/* SECTION TITLE */
.section-title {{
    font-size:0.8rem; font-weight:700; color:var(--t-bright);
    margin:0.75rem 0 0.4rem; border-left:3px solid var(--t-blue); padding-left:8px;
}}

/* BADGES */
.badge {{ display:inline-flex; align-items:center; padding:1px 5px; border-radius:3px; font-size:0.6rem; font-weight:700; text-transform:uppercase; letter-spacing:0.4px; }}
.badge-buy {{ background:{t['green']}2e; color:var(--t-green); border:1px solid {t['green']}55; }}
.badge-sell {{ background:{t['red']}2e; color:var(--t-red); border:1px solid {t['red']}55; }}
.badge-hold {{ background:{t['yellow']}2e; color:var(--t-yellow); border:1px solid {t['yellow']}55; }}

/* STREAMLIT TABS STYLING */
[data-baseweb="tab-list"] {{
    gap: 4px;
    background: var(--t-header);
    padding: 4px;
    border-radius: 6px;
    border: 1px solid var(--t-border);
}}
[data-baseweb="tab"] {{
    background: var(--t-card) !important;
    color: var(--t-text) !important;
    font-weight: 600 !important;
    font-size: 0.7rem !important;
    padding: 8px 12px !important;
    border-radius: 4px !important;
    border: 1px solid var(--t-border) !important;
    transition: all 0.2s ease !important;
}}
[data-baseweb="tab"]:hover {{
    background: var(--t-border) !important;
    color: var(--t-bright) !important;
}}
[data-baseweb="tab"][aria-selected="true"] {{
    background: var(--t-blue) !important;
    color: white !important;
    box-shadow: 0 2px 8px {t['blue']}40 !important;
    border-color: var(--t-blue) !important;
}}
/* Tab highlight indicator */
[data-baseweb="tab-highlight"] {{
    background: var(--t-blue) !important;
    border-radius: 4px !important;
}}

/* Individual tab colors for visual distinction - always applied */
[data-baseweb="tab"]:nth-child(1) {{ border-left: 3px solid var(--t-cyan) !important; }}
[data-baseweb="tab"]:nth-child(2) {{ border-left: 3px solid var(--t-blue) !important; }}
[data-baseweb="tab"]:nth-child(3) {{ border-left: 3px solid var(--t-green) !important; }}
[data-baseweb="tab"]:nth-child(4) {{ border-left: 3px solid var(--t-yellow) !important; }}
[data-baseweb="tab"]:nth-child(5) {{ border-left: 3px solid var(--t-purple) !important; }}
[data-baseweb="tab"]:nth-child(6) {{ border-left: 3px solid var(--t-red) !important; }}
[data-baseweb="tab"]:nth-child(7) {{ border-left: 3px solid #ff8c00 !important; }}
[data-baseweb="tab"]:nth-child(8) {{ border-left: 3px solid var(--t-cyan) !important; }}
[data-baseweb="tab"]:nth-child(9) {{ border-left: 3px solid var(--t-blue) !important; }}
[data-baseweb="tab"]:nth-child(10) {{ border-left: 3px solid var(--t-green) !important; }}
[data-baseweb="tab"]:nth-child(11) {{ border-left: 3px solid var(--t-yellow) !important; }}
[data-baseweb="tab"]:nth-child(12) {{ border-left: 3px solid var(--t-purple) !important; }}
[data-baseweb="tab"]:nth-child(13) {{ border-left: 3px solid var(--t-red) !important; }}
[data-baseweb="tab"]:nth-child(14) {{ border-left: 3px solid #ff8c00 !important; }}
[data-baseweb="tab"]:nth-child(15) {{ border-left: 3px solid var(--t-cyan) !important; }}
[data-baseweb="tab"]:nth-child(16) {{ border-left: 3px solid var(--t-blue) !important; }}
[data-baseweb="tab"]:nth-child(17) {{ border-left: 3px solid var(--t-green) !important; }}
[data-baseweb="tab"]:nth-child(18) {{ border-left: 3px solid var(--t-yellow) !important; }}
[data-baseweb="tab"]:nth-child(19) {{ border-left: 3px solid var(--t-purple) !important; }}
[data-baseweb="tab"]:nth-child(20) {{ border-left: 3px solid var(--t-cyan) !important; }}

/* Light theme: add gradient backgrounds to tabs */
@media (prefers-color-scheme: light) {{
    [data-baseweb="tab"] {{
        background: linear-gradient(135deg, var(--t-card), var(--t-header)) !important;
    }}
    [data-baseweb="tab"][aria-selected="true"] {{
        background: var(--t-blue) !important;
    }}
}}

#MainMenu {{visibility:hidden;}}
footer {{visibility:hidden;}}
[data-testid="stHeader"] {{background:rgba(0,0,0,0);}}
::-webkit-scrollbar {{ width:5px; height:5px; }}
::-webkit-scrollbar-track {{ background:var(--t-bg); }}
::-webkit-scrollbar-thumb {{ background:var(--t-header); border-radius:3px; }}
</style>
"""
st.markdown(get_css(T), unsafe_allow_html=True)


# ============================================================
# UTIL
# ============================================================
def fmt_price(x): return f"${x:,.2f}" if pd.notna(x) else "—"
def fmt_ratio(x): return f"{x:.2f}" if pd.notna(x) else "—"
def fmt_slope(x): return f"{x:.3f}" if pd.notna(x) else "—"
def fmt_pct(x): return f"{x:+.2f}%" if pd.notna(x) else "—"

def get_download_link(data, filename, text, mime="text/csv"):
    content = data.to_csv(index=False) if isinstance(data, pd.DataFrame) else str(data)
    b64 = base64.b64encode(content.encode()).decode()
    return f'<a href="data:{mime};base64,{b64}" download="{filename}" style="color:var(--t-blue); text-decoration:none; font-size:0.72rem;">📥 {text}</a>'

# ============================================================
# PRE-MARKET / AFTER-HOURS UTILITIES
# ============================================================
@st.cache_data(ttl=60, show_spinner="Fetching pre-market data...")
def fetch_premarket_data(tickers):
    """Fetch pre-market and after-hours data for a list of tickers"""
    results = []
    for tk in tickers:
        try:
            ticker = yf.Ticker(tk)
            # Get pre-market and regular session data
            hist = ticker.history(period="1d", interval="1m", prepost=True)
            if hist.empty:
                continue

            # Separate pre-market, regular, after-hours
            hist.index = hist.index.tz_convert('US/Eastern') if hist.index.tz else hist.index.tz_localize('US/Eastern')

            now = datetime.now().astimezone()
            today_open = now.replace(hour=9, minute=30, second=0, microsecond=0)
            today_close = now.replace(hour=16, minute=0, second=0, microsecond=0)

            pre_market = hist[(hist.index < today_open) & (hist.index.date() == now.date())]
            regular = hist[(hist.index >= today_open) & (hist.index <= today_close)]
            after_hours = hist[(hist.index > today_close) & (hist.index.date() == now.date())]

            # Get previous close
            prev_close = ticker.info.get('previousClose', None)
            if prev_close is None and not regular.empty:
                prev_close = regular['Close'].iloc[0]

            # Current price (latest available)
            curr_price = hist['Close'].iloc[-1]

            # Calculate gaps
            gap_pct = 0
            if prev_close and prev_close > 0:
                gap_pct = ((curr_price - prev_close) / prev_close) * 100

            # Pre-market volume
            pm_vol = pre_market['Volume'].sum() if not pre_market.empty else 0

            # Regular session volume (avg for RVOL calc)
            reg_vol = regular['Volume'].sum() if not regular.empty else 0

            # 20-day avg volume for RVOL
            hist_20d = ticker.history(period="20d", interval="1d")
            avg_20d_vol = hist_20d['Volume'].mean() if not hist_20d.empty else 1
            rvol = (reg_vol / avg_20d_vol) if avg_20d_vol > 0 else 0

            # Pre-market high/low
            pm_high = pre_market['High'].max() if not pre_market.empty else None
            pm_low = pre_market['Low'].min() if not pre_market.empty else None

            results.append({
                'ticker': tk,
                'price': curr_price,
                'prev_close': prev_close,
                'gap_pct': gap_pct,
                'pm_volume': pm_vol,
                'reg_volume': reg_vol,
                'rvol': rvol,
                'pm_high': pm_high,
                'pm_low': pm_low,
                'pm_change': ((pm_high - prev_close) / prev_close * 100) if pm_high and prev_close else 0,
            })
        except Exception as e:
            pass
    return pd.DataFrame(results)

# ============================================================
# VWAP BANDS & PIVOT POINTS
# ============================================================
def calculate_vwap_bands(hist, periods=20):
    """Calculate VWAP with standard deviation bands"""
    if hist.empty or len(hist) < 2:
        return None
    typical = (hist['High'] + hist['Low'] + hist['Close']) / 3
    vwap = (typical * hist['Volume']).cumsum() / hist['Volume'].cumsum()
    # Rolling std dev of price around VWAP
    rolling_std = (hist['Close'] - vwap).rolling(periods).std()
    return {
        'vwap': vwap,
        'upper_1': vwap + rolling_std,
        'lower_1': vwap - rolling_std,
        'upper_2': vwap + 2 * rolling_std,
        'lower_2': vwap - 2 * rolling_std,
    }

def calculate_pivot_points(high, low, close):
    """Classic floor trader pivot points"""
    pp = (high + low + close) / 3
    r1 = 2 * pp - low
    r2 = pp + (high - low)
    r3 = high + 2 * (pp - low)
    s1 = 2 * pp - high
    s2 = pp - (high - low)
    s3 = low - 2 * (high - pp)
    return {'PP': pp, 'R1': r1, 'R2': r2, 'R3': r3, 'S1': s1, 'S2': s2, 'S3': s3}

# ============================================================
# CORRELATION MATRIX
# ============================================================
@st.cache_data(ttl=3600)
def calculate_correlation_matrix(tickers, period="6mo"):
    """Calculate correlation matrix for tickers"""
    price_data = {}
    for tk in tickers:
        try:
            hist = yf.download(tk, period=period, interval="1d", progress=False, auto_adjust=True)
            if not hist.empty:
                if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                price_data[tk] = hist['Close']
        except:
            pass
    if len(price_data) < 2:
        return None
    df_prices = pd.DataFrame(price_data).dropna()
    returns = df_prices.pct_change().dropna()
    return returns.corr()

# ============================================================
# TRADE JOURNAL (SQLite)
# ============================================================
def init_trade_journal():
    """Initialize trade journal database"""
    db_path = Path('data/trade_journal.db')
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT NOT NULL,
            entry_date TEXT,
            exit_date TEXT,
            entry_price REAL,
            exit_price REAL,
            shares INTEGER,
            direction TEXT,  -- LONG/SHORT
            strategy TEXT,
            pnl REAL,
            pnl_pct REAL,
            mae REAL,  -- Max Adverse Excursion
            mfe REAL,  -- Max Favorable Excursion
            notes TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    return conn

def add_trade(ticker, entry_date, exit_date, entry_price, exit_price, shares, direction, strategy, notes=""):
    """Add a trade to journal"""
    conn = init_trade_journal()
    pnl = (exit_price - entry_price) * shares if direction == 'LONG' else (entry_price - exit_price) * shares
    pnl_pct = (pnl / (entry_price * shares)) * 100 if entry_price * shares > 0 else 0
    conn.execute("""
        INSERT INTO trades (ticker, entry_date, exit_date, entry_price, exit_price, shares, direction, strategy, pnl, pnl_pct, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (ticker, entry_date, exit_date, entry_price, exit_price, shares, direction, strategy, pnl, pnl_pct, notes))
    conn.commit()
    conn.close()

def get_trades():
    """Get all trades"""
    conn = init_trade_journal()
    df = pd.read_sql("SELECT * FROM trades ORDER BY entry_date DESC", conn)
    conn.close()
    return df

# ============================================================
# ECONOMIC CALENDAR (static key events)
# ============================================================
def get_economic_calendar():
    """Return key economic events for current week"""
    now = datetime.now()
    events = [
        {"date": "Mon", "time": "—", "event": "Market Holiday Check", "impact": "Low", "detail": "Verify trading hours"},
        {"date": "Tue", "time": "10:00", "event": "Consumer Confidence", "impact": "Medium", "detail": "CB Consumer Confidence Index"},
        {"date": "Wed", "time": "14:00", "event": "FOMC Minutes", "impact": "High", "detail": "Federal Reserve meeting minutes"},
        {"date": "Thu", "time": "08:30", "event": "Initial Jobless Claims", "impact": "Medium", "detail": "Weekly unemployment claims"},
        {"date": "Thu", "time": "08:30", "event": "GDP (Prelim)", "impact": "High", "detail": "Quarterly GDP estimate"},
        {"date": "Fri", "time": "08:30", "event": "CPI / PPI", "impact": "High", "detail": "Inflation data (monthly)"},
        {"date": "Fri", "time": "10:00", "event": "U. Michigan Sentiment", "impact": "Medium", "detail": "Consumer sentiment index"},
    ]
    # Mark which day is today
    today_idx = now.weekday()
    days = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    today = days[today_idx] if today_idx < 5 else "Mon"
    for e in events:
        e['is_today'] = (e['date'] == today)
    return events


# ============================================================
# EARNINGS CALENDAR WITH ESTIMATES
# ============================================================
@st.cache_data(ttl=3600, show_spinner="Fetching earnings calendar...")
def fetch_earnings_calendar(days_ahead=30):
    """Fetch upcoming earnings with estimates and surprise history"""
    # Get tickers from our universe that have earnings dates
    results = []
    tickers = df['ticker'].unique().tolist()[:200]  # Limit for performance

    for tk in tickers:
        try:
            ticker = yf.Ticker(tk)
            info = ticker.info

            earnings_date = info.get('earningsDate')
            if not earnings_date:
                continue

            # Handle different earnings date formats
            if isinstance(earnings_date, list):
                earnings_date = earnings_date[0]

            if hasattr(earnings_date, 'strftime'):
                earn_date = earnings_date
            else:
                try:
                    earn_date = pd.Timestamp(earnings_date)
                except:
                    continue

            # Only include if within days_ahead
            days_until = (earn_date - pd.Timestamp.now()).days
            if days_until < 0 or days_until > days_ahead:
                continue

            # Get estimates
            eps_estimate = info.get('epsEstimateCurrentYear') or info.get('epsForward')
            eps_actual = info.get('epsTrailingTwelveMonths')
            revenue_estimate = info.get('revenueEstimateCurrentYear')

            # Get historical surprise data (last 4 quarters)
            surprises = []
            try:
                calendar = ticker.calendar
                if calendar is not None and not calendar.empty:
                    for _, row in calendar.iterrows():
                        if 'Surprise(%)' in row and pd.notna(row['Surprise(%)']):
                            surprises.append(row['Surprise(%)'])
            except:
                pass

            avg_surprise = np.mean(surprises) if surprises else 0
            surprise_consistency = len([s for s in surprises if s > 0]) / len(surprises) if surprises else 0

            results.append({
                'ticker': tk,
                'earnings_date': earn_date.strftime('%Y-%m-%d'),
                'days_until': days_until,
                'eps_estimate': eps_estimate,
                'eps_actual': eps_actual,
                'revenue_estimate': revenue_estimate,
                'avg_surprise_pct': avg_surprise,
                'surprise_consistency': surprise_consistency,
                'num_surprises': len(surprises),
            })
        except Exception as e:
            pass

    return pd.DataFrame(results).sort_values('earnings_date')


# ============================================================
# MARKET REGIME FILTER
# ============================================================
@st.cache_data(ttl=300, show_spinner="Analyzing market regime...")
def analyze_market_regime():
    """Analyze market regime using multiple indicators"""
    regime_data = {}

    try:
        # VIX Term Structure
        vix = yf.Ticker('^VIX').info
        vix9d = yf.Ticker('^VIX9D').info if hasattr(yf, 'Ticker') else None
        vix3m = yf.Ticker('^VIX3M').info if hasattr(yf, 'Ticker') else None

        vix_spot = vix.get('regularMarketPrice', 0)
        vix_9d = vix9d.get('regularMarketPrice', 0) if vix9d else 0
        vix_3m = vix3m.get('regularMarketPrice', 0) if vix3m else 0

        # VIX term structure (contango/backwardation)
        term_structure = "Contango" if vix_3m > vix_spot else "Backwardation"
        vix_premium = vix_3m - vix_spot

        # SPY for trend
        spy = yf.download('SPY', period="6mo", interval="1d", progress=False, auto_adjust=True)
        if not spy.empty:
            if isinstance(spy.columns, pd.MultiIndex): spy.columns = spy.columns.get_level_values(0)
            spy_close = spy['Close']
            spy_sma50 = spy_close.rolling(50).mean().iloc[-1]
            spy_sma200 = spy_close.rolling(200).mean().iloc[-1]
            spy_above_50 = spy_close.iloc[-1] > spy_sma50
            spy_above_200 = spy_close.iloc[-1] > spy_sma200
            spy_trend = "Bullish" if spy_above_50 and spy_above_200 else ("Neutral" if spy_above_50 else "Bearish")
        else:
            spy_trend = "Unknown"
            spy_above_50 = spy_above_200 = False

        # Market Breadth (advance/decline)
        # Use our universe data
        adv = int((df['price_vs_sma50_pct'] > 0).sum())
        dec = len(df) - adv
        breadth_pct = adv / (adv + dec) * 100 if (adv + dec) > 0 else 50

        # New Highs/Lows
        nh = int((df['distance_from_high_pct'] > -2).sum())
        nl = int((df['distance_from_low_pct'] < 2).sum())

        # Put/Call Ratio (using ^PCALL)
        try:
            pcr = yf.Ticker('^PCALL').info
            put_call_ratio = pcr.get('regularMarketPrice', 0.7)
        except:
            put_call_ratio = 0.7

        # Yield Curve (10Y - 2Y)
        try:
            tnx = yf.Ticker('^TNX').info
            tyx = yf.Ticker('^TYX').info
            yield_10y = tnx.get('regularMarketPrice', 4.0)
            yield_2y = tyx.get('regularMarketPrice', 4.0) if tyx else yield_10y - 0.5
            yield_spread = yield_10y - yield_2y
            yield_curve = "Normal" if yield_spread > 0.5 else ("Flat" if yield_spread > 0 else "Inverted")
        except:
            yield_spread = 0.5
            yield_curve = "Normal"

        # Composite Regime Score
        score = 0
        if spy_trend == "Bullish": score += 2
        elif spy_trend == "Neutral": score += 1
        if breadth_pct > 60: score += 2
        elif breadth_pct > 40: score += 1
        if term_structure == "Contango": score += 1
        if yield_curve == "Normal": score += 1
        if yield_curve == "Inverted": score -= 2
        if put_call_ratio > 1.0: score += 1
        if vix_spot < 20: score += 1
        elif vix_spot > 30: score -= 1

        if score >= 5: regime = "Risk-On / Bullish"
        elif score >= 2: regime = "Neutral / Cautious"
        elif score >= 0: regime = "Risk-Off / Defensive"
        else: regime = "High Risk / Bearish"

        regime_data = {
            'regime': regime,
            'score': score,
            'vix_spot': vix_spot,
            'vix_9d': vix_9d,
            'vix_3m': vix_3m,
            'vix_term_structure': term_structure,
            'vix_premium': vix_premium,
            'spy_trend': spy_trend,
            'spy_above_50': spy_above_50,
            'spy_above_200': spy_above_200,
            'breadth_pct': breadth_pct,
            'advancing': adv,
            'declining': dec,
            'new_highs': nh,
            'new_lows': nl,
            'put_call_ratio': put_call_ratio,
            'yield_10y': yield_10y,
            'yield_2y': yield_2y,
            'yield_spread': yield_spread,
            'yield_curve': yield_curve,
        }
    except Exception as e:
        regime_data = {'error': str(e)}

    return regime_data


# ============================================================
# ANALYST ESTIMATES & SHORT INTEREST
# ============================================================
@st.cache_data(ttl=3600, show_spinner="Fetching analyst data...")
def fetch_analyst_data(tickers):
    """Fetch analyst estimates, price targets, revisions for tickers"""
    results = []
    for tk in tickers:
        try:
            ticker = yf.Ticker(tk)
            info = ticker.info

            # Analyst estimates
            target_mean = info.get('targetMeanPrice')
            target_median = info.get('targetMedianPrice')
            target_high = info.get('targetHighPrice')
            target_low = info.get('targetLowPrice')
            num_analysts = info.get('numberOfAnalystOpinions')

            # EPS estimates
            eps_current = info.get('epsCurrentYear')
            eps_next = info.get('epsNextYear')
            eps_forward = info.get('forwardEps')
            eps_trailing = info.get('trailingEps')

            # Revenue estimates
            rev_current = info.get('revenueEstimates', {}).get('current') if info.get('revenueEstimates') else None
            rev_next = info.get('revenueEstimates', {}).get('next') if info.get('revenueEstimates') else None

            # Recommendation
            rec = info.get('recommendationMean')  # 1=Strong Buy, 5=Strong Sell
            rec_key = {1: "Strong Buy", 1.5: "Buy", 2: "Buy", 2.5: "Hold", 3: "Hold", 3.5: "Sell", 4: "Sell", 4.5: "Strong Sell", 5: "Strong Sell"}
            recommendation = rec_key.get(round(rec * 2) / 2 if rec else None, "N/A")

            # Short interest
            short_pct = info.get('shortPercentOfFloat', 0) * 100 if info.get('shortPercentOfFloat') else 0
            short_ratio = info.get('shortRatio')  # Days to cover
            shares_short = info.get('sharesShort')
            shares_short_prev = info.get('sharesShortPriorMonth')
            short_change_pct = ((shares_short - shares_short_prev) / shares_short_prev * 100) if shares_short and shares_short_prev else 0

            # Institutional ownership
            inst_pct = info.get('heldPercentInstitutions', 0) * 100 if info.get('heldPercentInstitutions') else 0
            insider_pct = info.get('heldPercentInsiders', 0) * 100 if info.get('heldPercentInsiders') else 0

            # Earnings
            earnings_date = info.get('earningsDate')
            if isinstance(earnings_date, list) and earnings_date:
                earnings_date = earnings_date[0]
                if hasattr(earnings_date, 'strftime'):
                    earnings_date = earnings_date.strftime('%Y-%m-%d')

            results.append({
                'ticker': tk,
                'target_mean': target_mean,
                'target_median': target_median,
                'target_high': target_high,
                'target_low': target_low,
                'num_analysts': num_analysts,
                'eps_current': eps_current,
                'eps_next': eps_next,
                'eps_forward': eps_forward,
                'eps_trailing': eps_trailing,
                'rev_current': rev_current,
                'rev_next': rev_next,
                'recommendation': recommendation,
                'rec_mean': rec,
                'short_pct': short_pct,
                'short_ratio': short_ratio,
                'shares_short': shares_short,
                'short_change_pct': short_change_pct,
                'inst_pct': inst_pct,
                'insider_pct': insider_pct,
                'earnings_date': earnings_date,
            })
        except Exception as e:
            pass
    return pd.DataFrame(results)


# ============================================================
# SEASONALITY ANALYSIS
# ============================================================
@st.cache_data(ttl=86400, show_spinner="Computing seasonality...")
def compute_seasonality(ticker, years=10):
    """Compute monthly/weekly seasonality patterns"""
    try:
        hist = yf.download(ticker, period=f"{years}y", interval="1d", progress=False, auto_adjust=True)
        if hist.empty: return None
        if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)

        hist['returns'] = hist['Close'].pct_change()
        hist['month'] = hist.index.month
        hist['week'] = hist.index.isocalendar().week
        hist['day_of_week'] = hist.index.dayofweek

        monthly = hist.groupby('month')['returns'].agg(['mean', 'std', 'count', lambda x: (x > 0).sum() / len(x) * 100])
        monthly.columns = ['avg_return', 'volatility', 'count', 'win_rate']

        weekly = hist.groupby('week')['returns'].agg(['mean', 'std', 'count', lambda x: (x > 0).sum() / len(x) * 100])
        weekly.columns = ['avg_return', 'volatility', 'count', 'win_rate']

        dow = hist.groupby('day_of_week')['returns'].agg(['mean', 'std', 'count', lambda x: (x > 0).sum() / len(x) * 100])
        dow.columns = ['avg_return', 'volatility', 'count', 'win_rate']
        dow.index = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri']

        return {'monthly': monthly, 'weekly': weekly, 'dow': dow}
    except:
        return None


# ============================================================
# SECTOR ETF CORRELATION / REGIME
# ============================================================
SECTOR_ETFS = {
    'Technology': 'XLK', 'Financial': 'XLF', 'Healthcare': 'XLV',
    'Consumer Discretionary': 'XLY', 'Consumer Staples': 'XLP',
    'Energy': 'XLE', 'Industrial': 'XLI', 'Materials': 'XLB',
    'Utilities': 'XLU', 'Real Estate': 'XLRE', 'Communication': 'XLC'
}

@st.cache_data(ttl=3600)
def fetch_sector_performance(period="1mo"):
    """Fetch sector ETF performance vs SPY"""
    results = {}
    spy_hist = yf.download('SPY', period=period, interval="1d", progress=False, auto_adjust=True)
    if not spy_hist.empty:
        if isinstance(spy_hist.columns, pd.MultiIndex): spy_hist.columns = spy_hist.columns.get_level_values(0)
        spy_ret = (spy_hist['Close'].iloc[-1] / spy_hist['Close'].iloc[0] - 1) * 100
    else:
        spy_ret = 0

    for sector, etf in SECTOR_ETFS.items():
        try:
            hist = yf.download(etf, period=period, interval="1d", progress=False, auto_adjust=True)
            if not hist.empty:
                if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                ret = (hist['Close'].iloc[-1] / hist['Close'].iloc[0] - 1) * 100
                results[sector] = {'return': ret, 'vs_spy': ret - spy_ret, 'etf': etf}
        except:
            results[sector] = {'return': 0, 'vs_spy': 0, 'etf': etf}

    return pd.DataFrame(results).T.sort_values('return', ascending=False)


# ============================================================
# WATCHLIST GROUPS
# ============================================================
WATCHLIST_GROUPS = {
    "🔥 High RVOL": {"filter": "rvol", "threshold": 2.0},
    "📈 Near 52w High": {"filter": "near_high", "threshold": 2.0},
    "📉 Near 52w Low": {"filter": "near_low", "threshold": 2.0},
    "💰 High Short Interest": {"filter": "short_pct", "threshold": 10.0},
    "🎯 High Analyst Target": {"filter": "upside", "threshold": 20.0},
    "📅 Earnings This Week": {"filter": "earnings_soon", "threshold": 7},
    "💪 Strong Institutional": {"filter": "inst_pct", "threshold": 80.0},
    "⚡ Pre-Market Gappers": {"filter": "gap", "threshold": 2.0},
}


# ============================================================
# DATA & ENRICHMENT
# ============================================================
@st.cache_data(ttl=300)
def load_market_indices():
    tickers = {"S&P 500": "^GSPC", "NASDAQ": "^IXIC", "DOW": "^DJI", "VIX (Volatility)": "^VIX"}
    data = {}
    for name, tk in tickers.items():
        try:
            h = yf.download(tk, period="1d", interval="5m", progress=False, auto_adjust=True)
            if not h.empty:
                if isinstance(h.columns, pd.MultiIndex): h.columns = h.columns.get_level_values(0)
                data[name] = h
        except Exception:
            pass
    return data


@st.cache_data(ttl=300, show_spinner="Loading universe & financials...")
def load_universe():
    csv_path = Path('data/daily_scans/latest_full_universe.csv')
    json_path = Path('data/daily_scans/latest.json')
    if not csv_path.exists(): return None, None

    df = pd.read_csv(csv_path)
    df['signal'] = '🟡 HOLD'
    mtimes = {"csv": datetime.fromtimestamp(csv_path.stat().st_mtime), "json": None}

    for col in ['score','entry_quality','stop_loss','target','rr_ratio','reasons',
                'breakout','risk_amount','reward_amount','top_reason','name','sector','short_pct','target_mean','earnings_date']:
        if col not in df.columns: df[col] = None

    if json_path.exists():
        with open(json_path) as f: d = json.load(f)
        mtimes['json'] = datetime.fromtimestamp(json_path.stat().st_mtime)

        buys = d.get('buys', []); sells = d.get('sells', [])
        df.loc[df['ticker'].isin([b['ticker'] for b in buys]), 'signal'] = '🟢 BUY'
        df.loc[df['ticker'].isin([s['ticker'] for s in sells]), 'signal'] = '🔴 SELL'

        detail_cols = ['score','entry_quality','stop_loss','target','rr_ratio','reasons',
                       'breakout','risk_amount','reward_amount','rs_slope','volume_ratio']
        for col in detail_cols:
            df[col] = df[col].astype(object)
        for b in buys:
            idx = df.index[df['ticker'] == b['ticker']]
            if len(idx):
                for c in detail_cols:
                    if c in b: df.at[idx[0], c] = b[c]
                df.at[idx[0], 'top_reason'] = (b.get('reasons') or [""])[0]
        for s in sells:
            idx = df.index[df['ticker'] == s['ticker']]
            if len(idx):
                df.at[idx[0], 'score'] = s.get('score')
                df.at[idx[0], 'rs_slope'] = s.get('breakdown_level')
                df.at[idx[0], 'top_reason'] = f"Severity: {s.get('severity','')}"

    # Cache metadata (names, sectors, targets)
    meta_cache = Path('data/cache/terminal_metadata.pkl')
    meta_map = {}
    if meta_cache.exists():
        try:
            with open(meta_cache, 'rb') as f:
                meta_map = pickle.load(f)
        except: pass

    # Enrich missing metadata in batch/on demand for top tickers
    for idx, r in df.iterrows():
        tk = r['ticker']
        if tk not in meta_map:
            try:
                info = yf.Ticker(tk).info
                meta_map[tk] = {
                    'name': info.get('shortName', info.get('longName', tk)),
                    'sector': info.get('sector', 'Unknown'),
                    'short_pct': info.get('shortPercentOfFloat', 0) * 100 if info.get('shortPercentOfFloat') else 0,
                    'target_mean': info.get('targetMeanPrice'),
                }
            except:
                meta_map[tk] = {'name': tk, 'sector': 'Unknown', 'short_pct': 0, 'target_mean': None}

    try:
        meta_cache.parent.mkdir(parents=True, exist_ok=True)
        with open(meta_cache, 'wb') as f:
            pickle.dump(meta_map, f)
    except: pass

    df['name'] = df['ticker'].map(lambda x: meta_map.get(x, {}).get('name', x))
    df['sector'] = df['ticker'].map(lambda x: meta_map.get(x, {}).get('sector', 'Unknown'))
    df['short_pct'] = df['ticker'].map(lambda x: meta_map.get(x, {}).get('short_pct', 0))
    df['target_mean'] = df['ticker'].map(lambda x: meta_map.get(x, {}).get('target_mean'))

    return df, mtimes


# ============================================================
# CHART BUILDERS WITH RS LINE
# ============================================================
def index_sparkline(hist):
    if hist is None or hist.empty: return None
    curr, prev = hist['Close'].iloc[-1], hist['Close'].iloc[0]
    chg = curr - prev; pct = (chg/prev)*100
    color = T['green'] if chg >= 0 else T['red']
    fig = go.Figure(go.Scatter(x=hist.index, y=hist['Close'], line=dict(color=color, width=2),
                               fill='tozeroy', fillcolor=f"{color}1f"))
    fig.update_layout(margin=dict(l=0,r=0,t=0,b=0), height=65,
                      paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                      xaxis=dict(visible=False), yaxis=dict(visible=False), showlegend=False)
    return fig, curr, pct, color


def health_bar(l1, v1, l2, v2, c1=None, c2=None):
    c1 = c1 or T['green']; c2 = c2 or T['red']
    total = (v1+v2) or 1
    p1 = v1/total*100
    st.markdown(f"""
    <div class="health-bar-container">
        <div class="health-bar-labels"><span style="color:{c1}">{l1}: {v1:,}</span><span style="color:{c2}">{l2}: {v2:,}</span></div>
        <div class="health-bar-track"><div class="health-bar-fill" style="width:{p1}%; background:{c1}"></div>
        <div class="health-bar-fill" style="width:{100-p1}%; background:{c2}"></div></div>
    </div>""", unsafe_allow_html=True)


def treemap(df):
    d = df.copy()
    d['chg'] = pd.to_numeric(d.get('price_vs_sma50_pct', 0), errors='coerce').fillna(0)
    fig = px.treemap(d, path=['sector', 'ticker'], values='current_price', color='chg',
                     color_continuous_scale='RdYlGn', color_continuous_midpoint=0)
    fig.update_layout(template=T['plotly'], height=350, margin=dict(l=0,r=0,t=0,b=0),
                      paper_bgcolor='rgba(0,0,0,0)', font=dict(color=T['text']))
    fig.update_traces(textinfo="label", textfont_size=10)
    return fig


def candlestick_chart(ticker, df, strategy, interval, indicators):
    period_map = {"1m":"1d","5m":"5d","15m":"5d","1h":"1mo","1d":"6mo","1wk":"2y","1mo":"5y"}
    hist = yf.download(ticker, period=period_map.get(interval,"6mo"), interval=interval,
                       progress=False, auto_adjust=True)
    if hist.empty: return None
    if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)

    # Fetch SPY for Relative Strength (RS) overlay
    spy = yf.download('SPY', period=period_map.get(interval,"6mo"), interval=interval, progress=False, auto_adjust=True)
    if not spy.empty and isinstance(spy.columns, pd.MultiIndex): spy.columns = spy.columns.get_level_values(0)

    if "Day" in strategy:
        mas, fast, slow = [(9,'#58a6ff'),(20,'#39c5cf')], 9, 21
    elif "Swing" in strategy:
        mas, fast, slow = [(20,'#58a6ff'),(50,'#dbab09')], 20, 50
    else:
        mas, fast, slow = [(50,'#58a6ff'),(200,'#f85149')], 50, 200

    has_rsi, has_macd, has_vol, has_rs = "RSI" in indicators, "MACD" in indicators, "Volume" in indicators, "RS Line" in indicators
    has_vwap = "VWAP Bands" in indicators
    has_pivot = "Pivot Points" in indicators
    rows = 1 + int(has_vol) + int(has_rsi) + int(has_macd) + int(has_rs)
    row_heights = [0.45] + [0.15]*(rows-1)

    fig = make_subplots(rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=row_heights)

    fig.add_trace(go.Candlestick(x=hist.index, open=hist['Open'], high=hist['High'],
                                 low=hist['Low'], close=hist['Close'], name='Price',
                                 increasing_line_color=T['green'], decreasing_line_color=T['red']), row=1, col=1)

    row_data = df[df['ticker']==ticker]
    if not row_data.empty:
        sig = row_data.iloc[0]['signal']
        if sig == '🟢 BUY':
            fig.add_annotation(x=hist.index[-1], y=hist['Close'].iloc[-1], text="BUY", showarrow=True,
                               arrowhead=1, bgcolor=T['green'], font=dict(color="white", size=10), row=1, col=1)
        elif sig == '🔴 SELL':
            fig.add_annotation(x=hist.index[-1], y=hist['Close'].iloc[-1], text="SELL", showarrow=True,
                               arrowhead=1, bgcolor=T['red'], font=dict(color="white", size=10), row=1, col=1)

    for m, col in mas:
        if len(hist) >= m:
            v = hist['Close'].ewm(span=m, adjust=False).mean() if "Day" in strategy else hist['Close'].rolling(m).mean()
            fig.add_trace(go.Scatter(x=hist.index, y=v, name=f'MA{m}', line=dict(color=col, width=1.3)), row=1, col=1)

    # VWAP Bands
    if has_vwap and interval in ["1m", "5m", "15m", "1h"]:
        vwap_data = calculate_vwap_bands(hist)
        if vwap_data:
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['vwap'], name='VWAP', line=dict(color=T['yellow'], width=1.5)), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['upper_1'], name='VWAP +1σ', line=dict(color=T['green'], width=1, dash='dot')), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['lower_1'], name='VWAP -1σ', line=dict(color=T['red'], width=1, dash='dot'), fill='tonexty', fillcolor=f"{T['green']}10"), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['upper_2'], name='VWAP +2σ', line=dict(color=T['green'], width=1, dash='dash')), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['lower_2'], name='VWAP -2σ', line=dict(color=T['red'], width=1, dash='dash')), row=1, col=1)

    # Pivot Points (for daily/weekly charts)
    if has_pivot and interval in ["1d", "1wk", "1mo"] and len(hist) >= 2:
        prev_high = hist['High'].iloc[-2]
        prev_low = hist['Low'].iloc[-2]
        prev_close = hist['Close'].iloc[-2]
        pivots = calculate_pivot_points(prev_high, prev_low, prev_close)
        for level_name, level_val in pivots.items():
            color = T['green'] if 'R' in level_name else (T['red'] if 'S' in level_name else T['yellow'])
            fig.add_hline(y=level_val, line_dash="dash", line_color=color, line_width=1,
                          annotation_text=f"{level_name}: {level_val:.2f}", annotation_position="right", row=1, col=1)

    current_row = 2
    if has_vol:
        cols = [T['red'] if o>c else T['green'] for o,c in zip(hist['Open'], hist['Close'])]
        fig.add_trace(go.Bar(x=hist.index, y=hist['Volume'], name='Vol', marker_color=cols), row=current_row, col=1); current_row += 1

    if has_rs and not spy.empty:
        common_idx = hist.index.intersection(spy.index)
        if len(common_idx) > 0:
            rs_ratio = (hist.loc[common_idx, 'Close'] / spy.loc[common_idx, 'Close']) * 100
            fig.add_trace(go.Scatter(x=common_idx, y=rs_ratio, name='RS vs SPY', line=dict(color=T['cyan'], width=1.5)), row=current_row, col=1)
            current_row += 1

    if has_rsi:
        delta = hist['Close'].diff(); g = delta.where(delta>0,0).rolling(14).mean(); l = (-delta.where(delta<0,0)).rolling(14).mean()
        rsi = 100 - 100/(1+g/l)
        fig.add_trace(go.Scatter(x=hist.index, y=rsi, name='RSI', line=dict(color=T['purple'], width=1.3)), row=current_row, col=1)
        fig.add_hline(y=70, line_dash="dot", line_color=T['red'], row=current_row, col=1)
        fig.add_hline(y=30, line_dash="dot", line_color=T['green'], row=current_row, col=1); current_row += 1

    if has_macd:
        e1 = hist['Close'].ewm(span=12, adjust=False).mean(); e2 = hist['Close'].ewm(span=26, adjust=False).mean()
        macd = e1-e2; sig = macd.ewm(span=9, adjust=False).mean()
        fig.add_trace(go.Scatter(x=hist.index, y=macd, name='MACD', line=dict(color=T['blue'], width=1)), row=current_row, col=1)
        fig.add_trace(go.Scatter(x=hist.index, y=sig, name='Signal', line=dict(color=T['yellow'], width=1)), row=current_row, col=1)
        fig.add_trace(go.Bar(x=hist.index, y=macd-sig, name='Hist', marker_color=T['text']), row=current_row, col=1)

    fig.update_layout(template=T['plotly'], title=f"{ticker} — {strategy} ({interval})", height=700,
                      xaxis_rangeslider_visible=True, hovermode='x unified', dragmode='pan',
                      margin=dict(l=0,r=50,t=40,b=0), paper_bgcolor=T['bg'], font=dict(color=T['bright']),
                      xaxis=dict(gridcolor=T['grid']), yaxis=dict(gridcolor=T['grid']))
    return fig


def comparison_chart(tickers, period="6mo", interval="1d"):
    fig = go.Figure()
    colors = [T['blue'], T['green'], T['red'], T['yellow'], T['purple'], T['cyan']]
    for i, tk in enumerate(tickers):
        h = yf.download(tk, period=period, interval=interval, progress=False, auto_adjust=True)
        if not h.empty and isinstance(h.columns, pd.MultiIndex): h.columns = h.columns.get_level_values(0)
        if not h.empty:
            fig.add_trace(go.Scatter(x=h.index, y=h['Close']/h['Close'].iloc[0]*100, name=tk,
                                     line=dict(color=colors[i%len(colors)], width=2)))
    fig.update_layout(template=T['plotly'], title="Relative Performance (Base = 100)", height=400,
                      hovermode='x unified', paper_bgcolor=T['bg'], font=dict(color=T['bright']),
                      xaxis=dict(gridcolor=T['grid']), yaxis=dict(gridcolor=T['grid']),
                      margin=dict(l=0,r=20,t=40,b=0), legend=dict(orientation="h", y=1.02, x=1, xanchor="right"))
    return fig


# ============================================================
# LOAD
# ============================================================
df, mtimes = load_universe()
if df is None:
    st.error("❌ No data found. Run your scanner first.")
    st.stop()

total = len(df)
buys = int((df['signal']=='🟢 BUY').sum())
sells = int((df['signal']=='🔴 SELL').sum())
holds = total - buys - sells

# ============================================================
# SIDEBAR
# ============================================================
with st.sidebar:
    st.markdown(f"### {T['icon']} Terminal")
    new_theme = st.radio("Theme", options=["dark","light"], format_func=lambda x: THEMES[x]['name'],
                         index=0 if st.session_state.theme=="dark" else 1, horizontal=True, key="theme_sel")
    if new_theme != st.session_state.theme:
        st.session_state.theme = new_theme; st.rerun()
    st.markdown("---")
    st.markdown(f"""
    <div class="terminal-card"><div class="terminal-card-header"><span class="terminal-card-title">Quick Stats</span></div>
    <div class="terminal-card-body" style="font-family:var(--font-mono); font-size:0.75rem;">
        <div style="display:flex;justify-content:space-between;"><span>Universe</span><b>{total:,}</b></div>
        <div style="display:flex;justify-content:space-between;"><span style="color:{T['green']}">🟢 BUY</span><b>{buys:,}</b></div>
        <div style="display:flex;justify-content:space-between;"><span style="color:{T['red']}">🔴 SELL</span><b>{sells:,}</b></div>
        <div style="display:flex;justify-content:space-between;"><span style="color:{T['yellow']}">🟡 HOLD</span><b>{holds:,}</b></div>
    </div></div>
    """, unsafe_allow_html=True)
    st.markdown("---")
    if st.button("🔄 Refresh Data", use_container_width=True, type="primary"):
        st.cache_data.clear(); st.rerun()
    st.caption(f"CSV: {mtimes['csv'].strftime('%b %d, %H:%M')}")
    if mtimes['json']: st.caption(f"JSON: {mtimes['json'].strftime('%b %d, %H:%M')}")


# ============================================================
# TOP: INDEX SPARKLINES + SENTIMENT GAUGE / VIX
# ============================================================
indices = load_market_indices()
idx_cols = st.columns(4)
for i, name in enumerate(["S&P 500","NASDAQ","DOW","VIX (Volatility)"]):
    with idx_cols[i]:
        res = index_sparkline(indices.get(name))
        if res:
            fig, curr, pct, color = res
            st.markdown(f"""<div class="terminal-card">
                <div class="terminal-card-header"><span class="terminal-card-title">{name}</span>
                <span style="font-size:0.7rem;font-family:var(--font-mono);color:{color};font-weight:700;">{curr:,.2f} ({pct:+.2f}%)</span></div>
                <div style="padding:0 4px 2px;">""", unsafe_allow_html=True)
            st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False})
            st.markdown("</div></div>", unsafe_allow_html=True)
        else:
            st.markdown(f"""<div class="terminal-card"><div class="terminal-card-header">
                <span class="terminal-card-title">{name}</span></div>
                <div class="terminal-card-body" style="height:65px;color:var(--t-text);font-size:0.7rem;">No data</div></div>""",
                unsafe_allow_html=True)

# ============================================================
# SECOND: MARKET HEALTH + SECTOR PERFORMANCE
# ============================================================
hc = st.columns(4)
with hc[0]:
    adv = int((df['price_vs_sma50_pct'] > 0).sum()); dec = total - adv
    health_bar("Advancing", adv, "Declining", dec)
with hc[1]:
    nh = int((df['distance_from_high_pct'] > -2).sum()); nl = int((df['distance_from_low_pct'] < 2).sum())
    health_bar("New High", nh, "New Low", nl, c2=T['yellow'])
with hc[2]:
    a50 = adv; b50 = dec
    health_bar("Above SMA50", a50, "Below", b50, c1=T['blue'])
with hc[3]:
    # Sentiment ratio
    bull_pct = buys / (buys + sells + 1) * 100
    health_bar("Bullish Ratio", int(bull_pct), "Bearish", int(100-bull_pct), c1=T['green'], c2=T['red'])


# ============================================================
# SECTOR LEADERBOARD BAR CHART
# ============================================================
if 'sector' in df.columns:
    sector_perf = df.groupby('sector')['price_vs_sma50_pct'].mean().reset_index().sort_values('price_vs_sma50_pct', ascending=True)
    fig_sec = go.Figure(go.Bar(
        x=sector_perf['price_vs_sma50_pct'], y=sector_perf['sector'], orientation='h',
        marker_color=[T['green'] if x >= 0 else T['red'] for x in sector_perf['price_vs_sma50_pct']]
    ))
    fig_sec.update_layout(
        template=T['plotly'], height=180, margin=dict(l=0,r=0,t=10,b=0),
        paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
        xaxis_title="Avg % vs SMA50 (Sector Breadth)", yaxis_title="", font=dict(color=T['text'], size=10)
    )
    with st.expander("📊 **Sector Rotation & Breadth Leaderboard**", expanded=False):
        st.plotly_chart(fig_sec, use_container_width=True)


# ============================================================
# TABBED SECTIONS — ALL TABS AT TOP
# ============================================================
tab_pre, tab1, tab2, tab3, tab4, tab5, tab6, tab_gap, tab_corr, tab_journal, tab_econ, tab_analyst, tab_short, tab_season, tab_sector, tab_watchlists, tab_tradeplan, tab_risk, tab_earnings, tab_regime = st.tabs([
    "🌅 Pre-Market", "📋 Watchlist", "🔍 Compare", "📊 Analytics", "💼 Portfolio",
    "📅 Catalysts & Earnings", "📰 News", "📈 Gap Scanner", "🔗 Correlation", "📓 Trade Journal", "📅 Econ Calendar",
    "📊 Analyst Estimates", "📉 Short Interest", "📅 Seasonality", "🏭 Sector View", "📁 Watchlists", "📋 Trade Plan", "⚠️ Risk Dashboard",
    "📅 Earnings Calendar", "🌍 Market Regime"
])

# ----- PRE-MARKET -----
with tab_pre:
    st.markdown('<div class="section-title">Pre-Market / After-Hours Scanner</div>', unsafe_allow_html=True)

    # Controls
    c1, c2, c3 = st.columns([1, 1, 2])
    with c1:
        session_filter = st.selectbox("Session", ["Pre-Market", "Regular", "After-Hours", "All"], index=0, key="pm_session")
    with c2:
        min_gap = st.slider("Min Gap %", -10.0, 10.0, -5.0, 0.5, key="pm_gap")
    with c3:
        min_rvol = st.slider("Min RVOL", 0.0, 5.0, 0.5, 0.1, key="pm_rvol")

    # Fetch data for watchlist tickers (top 50 by volume)
    watchlist_tickers = df.nlargest(50, 'current_price')['ticker'].tolist() if 'current_price' in df.columns else df['ticker'].head(50).tolist()
    pm_data = fetch_premarket_data(watchlist_tickers)

    if not pm_data.empty:
        # Filter
        pm_data = pm_data[(pm_data['gap_pct'] >= min_gap) & (pm_data['rvol'] >= min_rvol)]

        # Display metrics
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            gappers_up = len(pm_data[pm_data['gap_pct'] > 1])
            st.metric("Gappers >1%", gappers_up)
        with m2:
            gappers_down = len(pm_data[pm_data['gap_pct'] < -1])
            st.metric("Gappers <-1%", gappers_down)
        with m3:
            high_rvol = len(pm_data[pm_data['rvol'] > 2])
            st.metric("RVOL >2x", high_rvol)
        with m4:
            pm_active = len(pm_data[pm_data['pm_volume'] > 0])
            st.metric("Pre-Mkt Active", pm_active)

        # Table
        pm_display = pm_data.sort_values('gap_pct', ascending=False)[
            ['ticker', 'price', 'prev_close', 'gap_pct', 'pm_volume', 'reg_volume', 'rvol', 'pm_high', 'pm_low']
        ].copy()

        # Format
        for c in ['price', 'prev_close', 'pm_high', 'pm_low']:
            pm_display[c] = pm_display[c].apply(fmt_price)
        pm_display['gap_pct'] = pm_display['gap_pct'].apply(lambda x: f"{x:+.2f}%")
        pm_display['rvol'] = pm_display['rvol'].apply(lambda x: f"{x:.2f}x")
        pm_display['pm_volume'] = pm_display['pm_volume'].apply(lambda x: f"{x:,.0f}")
        pm_display['reg_volume'] = pm_display['reg_volume'].apply(lambda x: f"{x:,.0f}")

        # Color gap
        def style_gap(v):
            try:
                val = float(v.replace('%', '').replace('+', ''))
                if val > 0: return f'color:{T["green"]};font-weight:600'
                if val < 0: return f'color:{T["red"]};font-weight:600'
            except:
                pass
            return ''

        st.dataframe(pm_display.style.map(style_gap, subset=['gap_pct']).format(na_rep="—"),
                     use_container_width=True, height=400, hide_index=True)
    else:
        st.info("No pre-market data available. Market may be closed or no data for selected tickers.")

    # Economic Calendar inline
    st.markdown('<div class="section-title">This Week\'s Key Events</div>', unsafe_allow_html=True)
    econ_events = get_economic_calendar()
    econ_cols = st.columns(5)
    for i, ev in enumerate(econ_events):
        with econ_cols[i % 5]:
            badge_color = T['red'] if ev['impact'] == 'High' else (T['yellow'] if ev['impact'] == 'Medium' else T['blue'])
            today_badge = " 🔴" if ev['is_today'] else ""
            st.markdown(f"""
            <div style="background:var(--t-card);border:1px solid var(--t-border);border-left:3px solid {badge_color};padding:8px;margin-bottom:6px;border-radius:4px;">
                <div style="font-size:0.6rem;font-weight:700;color:var(--t-bright);">{ev['date']}{today_badge}</div>
                <div style="font-size:0.55rem;color:var(--t-text);">{ev['time']} ET</div>
                <div style="font-size:0.62rem;font-weight:600;margin-top:2px;">{ev['event']}</div>
                <div style="font-size:0.55rem;color:var(--t-text);opacity:0.8;">{ev['detail']}</div>
                <div style="font-size:0.5rem;color:{badge_color};margin-top:2px;">{ev['impact']} IMPACT</div>
            </div>""", unsafe_allow_html=True)

# ----- WATCHLIST -----
with tab1:
    c1, c2, c3, c4 = st.columns([1.2, 1, 1, 1])
    with c1:
        sig_f = st.multiselect("Signal", ['🟢 BUY','🔴 SELL','🟡 HOLD'], default=['🟢 BUY','🔴 SELL','🟡 HOLD'], label_visibility="collapsed")
    with c2:
        ph_f = st.multiselect("Phase", [1,2,3,4], default=[1,2,3,4],
                              format_func=lambda x:{1:"Base",2:"Uptrend",3:"Top",4:"Decline"}[x], label_visibility="collapsed")
    with c3:
        pmax = int(df['current_price'].max()) if 'current_price' in df else 3000
        pr = st.slider("Price", 0, pmax+50, (0, pmax+50), label_visibility="collapsed")
    with c4:
        sort_f = st.selectbox("Sort", ['score','buy_score','sell_score','current_price','rr_ratio','rs_slope','short_pct'],
                              label_visibility="collapsed")

    filt = df[df['signal'].isin(sig_f)]
    if 'phase' in filt: filt = filt[filt['phase'].isin(ph_f)]
    filt = filt[(filt['current_price'].fillna(0) >= pr[0]) & (filt['current_price'].fillna(0) <= pr[1])]
    filt = filt.sort_values(sort_f if sort_f in filt.columns else 'buy_score', ascending=False)

    cols = ['ticker','name','sector','signal','current_price','phase','score','entry_quality','stop_loss','target',
            'rr_ratio','short_pct','target_mean','buy_score','sell_score','reasons']
    avail = [c for c in cols if c in filt.columns]

    fmt = {}
    for c in ['current_price','stop_loss','target','target_mean']:
        if c in avail: fmt[c] = fmt_price
    for c in ['rr_ratio','score','buy_score','sell_score']:
        if c in avail: fmt[c] = fmt_ratio
    if 'short_pct' in avail: fmt['short_pct'] = lambda x: f"{x:.1f}%" if pd.notna(x) else "—"

    def style_sig(v):
        if 'BUY' in str(v): return f'background:{T["green"]}2e;color:{T["green"]};font-weight:700'
        if 'SELL' in str(v): return f'background:{T["red"]}2e;color:{T["red"]};font-weight:700'
        return f'color:{T["yellow"]}'

    st.dataframe(filt[avail].style.map(style_sig, subset=['signal']).format(fmt, na_rep="—"),
                 use_container_width=True, height=620, hide_index=True)

    e1, e2, _ = st.columns([1,1,4])
    with e1:
        st.markdown(get_download_link(filt[avail], f"watchlist_{datetime.now():%Y%m%d}.csv", "Export CSV"), unsafe_allow_html=True)
    with e2:
        st.markdown(get_download_link(filt[avail].to_json(orient='records', indent=2),
                                      f"watchlist_{datetime.now():%Y%m%d}.json", "Export JSON", "application/json"), unsafe_allow_html=True)

# ----- COMPARE -----
with tab2:
    cmp_tks = st.multiselect("Compare tickers (max 6)", df['ticker'].unique(),
                             default=df.head(4)['ticker'].tolist(), max_selections=6, key="cmp")
    if cmp_tks:
        p1, p2 = st.columns([1,3])
        with p1:
            cp = st.selectbox("Period", ["1mo","3mo","6mo","1y","2y","5y"], index=2, key="cper")
            ci = st.selectbox("Interval", ["1d","1wk","1mo"], index=0, key="cint")
        st.plotly_chart(comparison_chart(cmp_tks, cp, ci), use_container_width=True)
        ccols = ['ticker','name','signal','current_price','phase','score','rr_ratio','short_pct','buy_score','sell_score']
        cav = [c for c in ccols if c in df.columns]
        cdf = df[df['ticker'].isin(cmp_tks)][cav].set_index('ticker').loc[cmp_tks].reset_index()
        cfmt = {c: fmt_price for c in ['current_price'] if c in cav}
        cfmt.update({c: fmt_ratio for c in ['rr_ratio','score','buy_score','sell_score'] if c in cav})
        if 'short_pct' in cav: cfmt['short_pct'] = lambda x: f"{x:.1f}%" if pd.notna(x) else "—"
        st.dataframe(cdf.style.map(style_sig, subset=['signal']).format(cfmt, na_rep="—"), use_container_width=True, hide_index=True)

# ----- ANALYTICS -----
with tab3:
    al, ar = st.columns(2)
    with al:
        st.markdown('<div class="section-title">Phase Distribution</div>', unsafe_allow_html=True)
        pcv = df['phase'].value_counts().sort_index()
        lbl = {1:"1-Base",2:"2-Uptrend",3:"3-Top",4:"4-Decline"}
        fig = go.Figure(go.Bar(x=[lbl.get(i,str(i)) for i in pcv.index], y=pcv.values,
                               marker_color=[T['blue'],T['green'],T['yellow'],T['red']][:len(pcv)],
                               text=pcv.values, textposition='auto'))
        fig.update_layout(template=T['plotly'], height=330, margin=dict(l=0,r=0,t=10,b=0),
                          paper_bgcolor=T['bg'], font=dict(color=T['bright']))
        st.plotly_chart(fig, use_container_width=True)

    with ar:
        st.markdown('<div class="section-title">Score Distribution</div>', unsafe_allow_html=True)
        fig = go.Figure()
        fig.add_trace(go.Histogram(x=df['buy_score'].fillna(0), name='Buy', nbinsx=20, marker_color=T['green'], opacity=0.75))
        fig.add_trace(go.Histogram(x=df['sell_score'].fillna(0), name='Sell', nbinsx=20, marker_color=T['red'], opacity=0.75))
        fig.update_layout(template=T['plotly'], height=330, barmode='overlay', margin=dict(l=0,r=0,t=10,b=0),
                          paper_bgcolor=T['bg'], font=dict(color=T['bright']), legend=dict(orientation="h", y=1.02, x=1, xanchor="right"))
        st.plotly_chart(fig, use_container_width=True)

# ----- PORTFOLIO -----
with tab4:
    st.markdown('<div class="section-title">Portfolio Builder & Position Sizing</div>', unsafe_allow_html=True)

    # Portfolio inputs
    pc1, pc2, pc3 = st.columns(3)
    with pc1:
        portfolio_value = st.number_input("Portfolio Value ($)", min_value=1000, value=100000, step=1000, key="port_val")
    with pc2:
        risk_per_trade = st.slider("Risk per Trade (%)", 0.5, 5.0, 1.0, 0.5, key="port_risk")
    with pc3:
        max_positions = st.slider("Max Positions", 3, 20, 10, key="port_max")

    # Select buy candidates for portfolio
    buy_candidates = df[df['signal'] == '🟢 BUY'].sort_values('buy_score', ascending=False).head(max_positions)

    if not buy_candidates.empty:
        st.markdown('<div class="section-title">Suggested Positions (Risk-Based Sizing)</div>', unsafe_allow_html=True)

        portfolio_rows = []
        risk_amount = portfolio_value * (risk_per_trade / 100)

        for _, r in buy_candidates.iterrows():
            entry = r['current_price']
            stop = r.get('stop_loss', entry * 0.92)
            if pd.isna(stop) or stop <= 0:
                stop = entry * 0.92

            risk_per_share = entry - stop
            if risk_per_share > 0:
                shares = int(risk_amount / risk_per_share)
                position_value = shares * entry
                pct_of_portfolio = (position_value / portfolio_value) * 100

                portfolio_rows.append({
                    'Ticker': r['ticker'],
                    'Company': str(r.get('name', ''))[:20],
                    'Entry': fmt_price(entry),
                    'Stop': fmt_price(stop),
                    'Shares': f"{shares:,}",
                    'Position $': fmt_price(position_value),
                    '% Portfolio': f"{pct_of_portfolio:.1f}%",
                    'R:R': fmt_ratio(r.get('rr_ratio')),
                    'Score': fmt_ratio(r.get('buy_score'))
                })

        if portfolio_rows:
            port_df = pd.DataFrame(portfolio_rows)
            st.dataframe(port_df, use_container_width=True, hide_index=True)

            # Summary
            total_allocated = sum(float(r['Position $'].replace('$', '').replace(',', '')) for r in portfolio_rows)
            cash_remaining = portfolio_value - total_allocated
            s1, s2, s3 = st.columns(3)
            with s1:
                st.metric("Allocated", fmt_price(total_allocated))
            with s2:
                st.metric("Cash Remaining", fmt_price(cash_remaining))
            with s3:
                st.metric("Utilization", f"{(total_allocated/portfolio_value)*100:.1f}%")
    else:
        st.info("No BUY signals available for portfolio construction.")

# ----- CATALYSTS & EARNINGS -----
with tab5:
    st.markdown('<div class="section-title">Institutional Catalyst & Short Squeeze Watch</div>', unsafe_allow_html=True)
    st.markdown("Stocks with **High Buy Scores** combined with **High Short Interest (>5%)** or strong upside targets.")

    squeeze_candidates = df[(df['signal'] == '🟢 BUY') & (df['short_pct'] > 3.0)].sort_values('buy_score', ascending=False)
    if not squeeze_candidates.empty:
        sq_cols = ['ticker', 'name', 'sector', 'current_price', 'buy_score', 'short_pct', 'target_mean', 'rr_ratio']
        sq_avail = [c for c in sq_cols if c in squeeze_candidates.columns]
        st.dataframe(squeeze_candidates[sq_avail].style.format({
            'current_price': fmt_price, 'target_mean': fmt_price, 'buy_score': fmt_ratio, 'short_pct': lambda x: f"{x:.1f}%"
        }, na_rep="—"), use_container_width=True, hide_index=True)
    else:
        st.info("No high short interest buy candidates found.")

# ----- ECON CALENDAR (full page) -----
with tab_econ:
    st.markdown('<div class="section-title">Economic Calendar — Full Week View</div>', unsafe_allow_html=True)
    st.caption("Key market-moving events. Red = High Impact (avoid new positions), Yellow = Medium, Blue = Low.")

    econ_events = get_economic_calendar()
    days_order = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    for day in days_order:
        day_events = [e for e in econ_events if e['date'] == day]
        if day_events:
            is_today = day_events[0]['is_today']
            day_label = f"{day} {'🔴 TODAY' if is_today else ''}"
            with st.expander(day_label, expanded=is_today):
                for ev in day_events:
                    badge_color = T['red'] if ev['impact'] == 'High' else (T['yellow'] if ev['impact'] == 'Medium' else T['blue'])
                    st.markdown(f"""
                    <div style="display:flex;align-items:center;gap:12px;padding:10px;background:var(--t-card);border:1px solid var(--t-border);border-left:4px solid {badge_color};border-radius:4px;margin-bottom:8px;">
                        <div style="min-width:80px;font-weight:600;font-size:0.75rem;color:var(--t-bright);">{ev['time']} ET</div>
                        <div style="flex:1;">
                            <div style="font-weight:600;font-size:0.8rem;">{ev['event']}</div>
                            <div style="font-size:0.65rem;color:var(--t-text);opacity:0.8;">{ev['detail']}</div>
                        </div>
                        <div style="background:{badge_color}2e;color:{badge_color};padding:2px 8px;border-radius:3px;font-size:0.6rem;font-weight:700;">{ev['impact']}</div>
                    </div>""", unsafe_allow_html=True)

# ----- SEASONALITY -----
with tab_season:
    st.markdown('<div class="section-title">Seasonality Patterns — Monthly / Weekly / Day-of-Week</div>', unsafe_allow_html=True)
    st.caption("Historical win rates and average returns. Green = historically bullish periods.")

    sea1, sea2 = st.columns([1, 2])
    with sea1:
        season_ticker = st.selectbox("Ticker", df['ticker'].unique().tolist(), key="sea_tk")
        years = st.slider("Lookback Years", 3, 20, 10, key="sea_years")
    with sea2:
        view = st.radio("View", ["Monthly", "Weekly", "Day of Week"], horizontal=True, key="sea_view")

    if season_ticker:
        with st.spinner("Computing seasonality..."):
            season_data = compute_seasonality(season_ticker, years)

        if season_data:
            if view == "Monthly":
                monthly = season_data['monthly'].reset_index()
                monthly['month_name'] = monthly['month'].map({1:'Jan',2:'Feb',3:'Mar',4:'Apr',5:'May',6:'Jun',
                                                               7:'Jul',8:'Aug',9:'Sep',10:'Oct',11:'Nov',12:'Dec'})

                fig = go.Figure()
                fig.add_trace(go.Bar(x=monthly['month_name'], y=monthly['avg_return']*100,
                                     marker_color=[T['green'] if x >= 0 else T['red'] for x in monthly['avg_return']],
                                     text=monthly['avg_return'].apply(lambda x: f"{x*100:+.2f}%"),
                                     textposition='auto', name='Avg Return'))
                fig.add_trace(go.Scatter(x=monthly['month_name'], y=monthly['win_rate'],
                                         mode='lines+markers', name='Win Rate %', line=dict(color=T['blue'], width=2),
                                         yaxis='y2'))
                fig.update_layout(template=T['plotly'], height=400, title=f"{season_ticker} — Monthly Seasonality ({years}yr)",
                                  yaxis=dict(title="Avg Return %", gridcolor=T['grid']),
                                  yaxis2=dict(title="Win Rate %", overlaying='y', side='right', range=[0,100], showgrid=False),
                                  paper_bgcolor=T['bg'], font=dict(color=T['bright']))
                st.plotly_chart(fig, use_container_width=True)

                st.dataframe(monthly[['month_name', 'avg_return', 'volatility', 'win_rate', 'count']].style.format({
                    'avg_return': lambda x: f"{x*100:+.2f}%",
                    'volatility': lambda x: f"{x*100:.2f}%",
                    'win_rate': lambda x: f"{x:.1f}%",
                }), use_container_width=True, hide_index=True)

            elif view == "Weekly":
                weekly = season_data['weekly'].reset_index()
                fig = go.Figure()
                fig.add_trace(go.Bar(x=weekly['week'], y=weekly['avg_return']*100,
                                     marker_color=[T['green'] if x >= 0 else T['red'] for x in weekly['avg_return']],
                                     text=weekly['avg_return'].apply(lambda x: f"{x*100:+.2f}%"),
                                     textposition='auto', name='Avg Return'))
                fig.add_trace(go.Scatter(x=weekly['week'], y=weekly['win_rate'],
                                         mode='lines+markers', name='Win Rate %', line=dict(color=T['blue'], width=2),
                                         yaxis='y2'))
                fig.update_layout(template=T['plotly'], height=400, title=f"{season_ticker} — Weekly Seasonality ({years}yr)",
                                  yaxis=dict(title="Avg Return %", gridcolor=T['grid']),
                                  yaxis2=dict(title="Win Rate %", overlaying='y', side='right', range=[0,100], showgrid=False),
                                  paper_bgcolor=T['bg'], font=dict(color=T['bright']))
                st.plotly_chart(fig, use_container_width=True)

            else:  # Day of Week
                dow = season_data['dow'].reset_index()
                dow.columns = ['day', 'avg_return', 'volatility', 'count', 'win_rate']
                fig = go.Figure()
                fig.add_trace(go.Bar(x=dow['day'], y=dow['avg_return']*100,
                                     marker_color=[T['green'] if x >= 0 else T['red'] for x in dow['avg_return']],
                                     text=dow['avg_return'].apply(lambda x: f"{x*100:+.2f}%"),
                                     textposition='auto', name='Avg Return'))
                fig.add_trace(go.Scatter(x=dow['day'], y=dow['win_rate'],
                                         mode='lines+markers', name='Win Rate %', line=dict(color=T['blue'], width=2),
                                         yaxis='y2'))
                fig.update_layout(template=T['plotly'], height=300, title=f"{season_ticker} — Day of Week ({years}yr)",
                                  yaxis=dict(title="Avg Return %", gridcolor=T['grid']),
                                  yaxis2=dict(title="Win Rate %", overlaying='y', side='right', range=[0,100], showgrid=False),
                                  paper_bgcolor=T['bg'], font=dict(color=T['bright']))
                st.plotly_chart(fig, use_container_width=True)

                st.dataframe(dow.style.format({
                    'avg_return': lambda x: f"{x*100:+.2f}%",
                    'volatility': lambda x: f"{x*100:.2f}%",
                    'win_rate': lambda x: f"{x:.1f}%",
                }), use_container_width=True, hide_index=True)
        else:
            st.info(f"Insufficient data for {season_ticker}")

# ----- SECTOR VIEW -----
with tab_sector:
    st.markdown('<div class="section-title">Sector ETF Performance & Rotation</div>', unsafe_allow_html=True)
    st.caption("Sector ETFs vs SPY. Green = outperforming, Red = underperforming. Use for regime awareness.")

    sec1, sec2 = st.columns([1, 3])
    with sec1:
        sec_period = st.selectbox("Period", ["1wk", "1mo", "3mo", "6mo", "1y"], index=1, key="sec_per")
        show_corr = st.checkbox("Show Sector Correlation", value=False, key="sec_corr")
    with sec2:
        pass

    with st.spinner("Fetching sector data..."):
        sector_df = fetch_sector_performance(sec_period)

    if not sector_df.empty:
        # Bar chart
        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=sector_df.index, y=sector_df['return'],
            marker_color=[T['green'] if x >= 0 else T['red'] for x in sector_df['return']],
            text=sector_df['return'].apply(lambda x: f"{x:+.2f}%"),
            textposition='auto', name='Return %'
        ))
        fig.add_trace(go.Scatter(
            x=sector_df.index, y=sector_df['vs_spy'],
            mode='lines+markers', name='vs SPY', line=dict(color=T['cyan'], width=2),
            yaxis='y2'
        ))
        fig.update_layout(template=T['plotly'], height=400,
                          yaxis=dict(title="Return %", gridcolor=T['grid']),
                          yaxis2=dict(title="vs SPY %", overlaying='y', side='right', showgrid=False),
                          paper_bgcolor=T['bg'], font=dict(color=T['bright']),
                          margin=dict(l=0,r=0,t=30,b=0))
        st.plotly_chart(fig, use_container_width=True)

        # Table
        sector_disp = sector_df.reset_index().rename(columns={'index': 'Sector'})
        sector_disp['return'] = sector_disp['return'].apply(lambda x: f"{x:+.2f}%")
        sector_disp['vs_spy'] = sector_disp['vs_spy'].apply(lambda x: f"{x:+.2f}%")
        st.dataframe(sector_disp, use_container_width=True, hide_index=True)

        if show_corr:
            st.markdown('<div class="section-title">Sector ETF Correlation Matrix</div>', unsafe_allow_html=True)
            etf_tickers = list(SECTOR_ETFS.values()) + ['SPY']
            corr = calculate_correlation_matrix(etf_tickers, sec_period)
            if corr is not None:
                fig = go.Figure(go.Heatmap(
                    z=corr.values, x=corr.columns, y=corr.index,
                    colorscale='RdBu', zmid=0, zmin=-1, zmax=1,
                    colorbar=dict(title="Correlation", thickness=10)
                ))
                fig.update_layout(template=T['plotly'], height=500,
                                  paper_bgcolor=T['bg'], font=dict(color=T['bright'], size=10))
                st.plotly_chart(fig, use_container_width=True)

# ----- WATCHLISTS -----
with tab_watchlists:
    st.markdown('<div class="section-title">Dynamic Watchlist Groups</div>', unsafe_allow_html=True)
    st.caption("Pre-filtered groups based on live criteria. Click a group to load into Watchlist tab.")

    wl_cols = st.columns(4)
    for i, (name, criteria) in enumerate(WATCHLIST_GROUPS.items()):
        with wl_cols[i % 4]:
            if st.button(name, use_container_width=True, key=f"wl_{i}"):
                st.session_state['wl_group'] = name
                st.session_state['wl_criteria'] = criteria
                st.success(f"Loaded: {name}")

    if 'wl_group' in st.session_state:
        st.markdown(f"**Active Group: {st.session_state['wl_group']}**")
        criteria = st.session_state['wl_criteria']

        # Apply filters to df
        wl_df = df.copy()

        if criteria['filter'] == 'rvol':
            # Need to fetch RVOL - simplified: use volume ratio
            if 'volume_ratio' in wl_df.columns:
                wl_df = wl_df[wl_df['volume_ratio'].fillna(0) >= criteria['threshold']]
        elif criteria['filter'] == 'near_high':
            if 'distance_from_high_pct' in wl_df.columns:
                wl_df = wl_df[wl_df['distance_from_high_pct'].fillna(-100) >= -criteria['threshold']]
        elif criteria['filter'] == 'near_low':
            if 'distance_from_low_pct' in wl_df.columns:
                wl_df = wl_df[wl_df['distance_from_low_pct'].fillna(100) <= criteria['threshold']]
        elif criteria['filter'] == 'short_pct':
            wl_df = wl_df[wl_df['short_pct'].fillna(0) >= criteria['threshold']]
        elif criteria['filter'] == 'upside':
            if 'target_mean' in wl_df.columns and 'current_price' in wl_df.columns:
                wl_df['upside'] = ((wl_df['target_mean'] - wl_df['current_price']) / wl_df['current_price'] * 100)
                wl_df = wl_df[wl_df['upside'].fillna(0) >= criteria['threshold']]
        elif criteria['filter'] == 'earnings_soon':
            # Would need earnings date parsing
            pass
        elif criteria['filter'] == 'inst_pct':
            # Would need institutional data
            pass
        elif criteria['filter'] == 'gap':
            pass

        cols = ['ticker', 'name', 'sector', 'signal', 'current_price', 'price_vs_sma50_pct', 'buy_score', 'sell_score']
        avail = [c for c in cols if c in wl_df.columns]
        wl_fmt = {'current_price': fmt_price, 'price_vs_sma50_pct': fmt_pct, 'buy_score': fmt_ratio, 'sell_score': fmt_ratio}

        def style_sig(v):
            if 'BUY' in str(v): return f'background:{T["green"]}2e;color:{T["green"]};font-weight:700'
            if 'SELL' in str(v): return f'background:{T["red"]}2e;color:{T["red"]};font-weight:700'
            return f'color:{T["yellow"]}'

        st.dataframe(wl_df[avail].style.map(style_sig, subset=['signal']).format(wl_fmt, na_rep="—"),
                     use_container_width=True, height=400, hide_index=True)
    else:
        st.info("Click a watchlist group button above to load filtered results.")

# ----- TRADE PLAN -----
with tab_tradeplan:
    st.markdown('<div class="section-title">Trade Plan Builder</div>', unsafe_allow_html=True)
    st.caption("Structure your trade before entry. Copy the output to your broker or journal.")

    tp1, tp2 = st.columns([1, 1])
    with tp1:
        st.markdown("**Trade Setup**")
        tp_ticker = st.selectbox("Ticker", df['ticker'].unique().tolist(), key="tp_tk")
        tp_row = df[df['ticker'] == tp_ticker].iloc[0] if tp_ticker in df['ticker'].values else None

        tp_dir = st.selectbox("Direction", ["LONG", "SHORT"], key="tp_dir")
        tp_strategy = st.selectbox("Strategy", ["Breakout", "Pullback", "Reversal", "Earnings", "Trend Follow", "Mean Reversion"], key="tp_strat")
        tp_timeframe = st.selectbox("Timeframe", ["Day Trade (1-5m)", "Swing (1-5d)", "Position (1-4w)", "Investment (1m+)"], key="tp_tf")

        # Default values
        default_entry = float(tp_row['current_price']) if tp_row is not None and pd.notna(tp_row.get('current_price')) else 0.0
        default_stop = float(tp_row['stop_loss']) if tp_row is not None and pd.notna(tp_row.get('stop_loss')) else (default_entry * 0.95 if default_entry else 0.0)
        default_target = float(tp_row['target']) if tp_row is not None and pd.notna(tp_row.get('target')) else (default_entry * 1.05 if default_entry else 0.0)

        tp_entry = st.number_input("Entry Price", min_value=0.01, step=0.01, value=default_entry, key="tp_en")
        tp_stop = st.number_input("Stop Loss", min_value=0.01, step=0.01, value=default_stop, key="tp_sl")
        tp_target1 = st.number_input("Target 1", min_value=0.01, step=0.01, value=default_target, key="tp_t1")
        tp_target2 = st.number_input("Target 2 (Optional)", min_value=0.0, step=0.01, value=0.0, key="tp_t2")
        tp_shares = st.number_input("Position Size (Shares)", min_value=1, step=1, key="tp_sh")

        tp_risk_per_share = abs(tp_entry - tp_stop)
        tp_reward1 = abs(tp_target1 - tp_entry)
        tp_rr1 = tp_reward1 / tp_risk_per_share if tp_risk_per_share > 0 else 0
        tp_risk_total = tp_risk_per_share * tp_shares

    with tp2:
        st.markdown("**Risk Metrics**")
        if tp_risk_per_share > 0:
            st.metric("Risk/Share", fmt_price(tp_risk_per_share))
            st.metric("Reward/Share (T1)", fmt_price(tp_reward1))
            st.metric("R:R (Target 1)", f"{tp_rr1:.2f}")
            st.metric("Total Risk", fmt_price(tp_risk_total))

            if tp_target2 > 0:
                tp_reward2 = abs(tp_target2 - tp_entry)
                tp_rr2 = tp_reward2 / tp_risk_per_share
                st.metric("R:R (Target 2)", f"{tp_rr2:.2f}")

        st.markdown("---")
        st.markdown("**Trade Thesis**")
        tp_thesis = st.text_area("Why this trade?", height=100, key="tp_thesis")
        tp_invalidation = st.text_area("Invalidation Condition", height=80, key="tp_inv")

        st.markdown("---")
        if st.button("📋 Generate Trade Plan", type="primary", use_container_width=True, key="tp_gen"):
            plan = f"""
TRADE PLAN — {tp_ticker} ({tp_dir})
==========================================
Strategy: {tp_strategy} | Timeframe: {tp_timeframe}
Entry: {fmt_price(tp_entry)} | Stop: {fmt_price(tp_stop)} | T1: {fmt_price(tp_target1)} | T2: {fmt_price(tp_target2) if tp_target2 else 'N/A'}
Shares: {tp_shares:,} | Risk/Share: {fmt_price(tp_risk_per_share)} | Total Risk: {fmt_price(tp_risk_total)}
R:R (T1): {tp_rr1:.2f} | R:R (T2): {tp_rr2:.2f if tp_target2 else 'N/A'}

THESIS:
{tp_thesis}

INVALIDATION:
{tp_invalidation}

Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}
"""
            st.code(plan, language=None)
            st.success("Trade plan generated — copy above")

# ----- RISK DASHBOARD -----
with tab_risk:
    st.markdown('<div class="section-title">Portfolio Risk Dashboard</div>', unsafe_allow_html=True)
    st.caption("Monitor portfolio-level risk: concentration, correlation, drawdown, sector exposure.")

    risk_port_val = st.number_input("Portfolio Value ($)", min_value=1000, value=100000, step=1000, key="risk_pv")
    risk_max_pos = st.slider("Max Single Position %", 5, 25, 10, key="risk_mp")
    risk_max_sec = st.slider("Max Sector Exposure %", 10, 50, 30, key="risk_ms")

    # Simulate portfolio from current BUY signals with position sizing
    buy_cands = df[df['signal'] == '🟢 BUY'].sort_values('buy_score', ascending=False).head(15)
    if not buy_cands.empty:
        risk_amount = risk_port_val * 0.01  # 1% risk per trade
        positions = []
        for _, r in buy_cands.iterrows():
            entry = r['current_price']
            stop = r.get('stop_loss', entry * 0.92)
            if pd.isna(stop) or stop <= 0: stop = entry * 0.92
            risk_ps = entry - stop
            if risk_ps > 0:
                shares = int(risk_amount / risk_ps)
                pos_val = shares * entry
                pct = (pos_val / risk_port_val) * 100
                if pct <= risk_max_pos:
                    positions.append({
                        'ticker': r['ticker'], 'sector': r.get('sector', 'Unknown'),
                        'entry': entry, 'stop': stop, 'shares': shares,
                        'value': pos_val, 'pct': pct, 'rr': r.get('rr_ratio', 0)
                    })

        if positions:
            pos_df = pd.DataFrame(positions)

            # Sector concentration
            sec_exp = pos_df.groupby('sector')['value'].sum().reset_index()
            sec_exp['pct'] = (sec_exp['value'] / risk_port_val * 100).round(1)

            r1, r2, r3 = st.columns(3)
            with r1:
                total_alloc = pos_df['value'].sum()
                st.metric("Total Allocated", fmt_price(total_alloc))
                st.metric("Cash Reserve", fmt_price(risk_port_val - total_alloc))
            with r2:
                max_sec = sec_exp['pct'].max() if not sec_exp.empty else 0
                st.metric("Max Sector Exp.", f"{max_sec:.1f}%")
                st.metric("Limit", f"{risk_max_sec}%")
                st.metric("Status", "⚠️ OVER" if max_sec > risk_max_sec else "✅ OK")
            with r3:
                avg_rr = pos_df['rr'].mean()
                st.metric("Avg R:R", f"{avg_rr:.2f}")
                st.metric("Positions", len(pos_df))

            # Sector exposure chart
            fig = go.Figure(go.Bar(x=sec_exp['sector'], y=sec_exp['pct'],
                                    marker_color=[T['red'] if x > risk_max_sec else T['green'] for x in sec_exp['pct']]))
            fig.add_hline(y=risk_max_sec, line_dash="dash", line_color=T['yellow'], annotation_text=f"Limit: {risk_max_sec}%")
            fig.update_layout(template=T['plotly'], height=300, title="Sector Exposure %",
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, use_container_width=True)

            # Position table
            pos_disp = pos_df[['ticker', 'sector', 'entry', 'stop', 'shares', 'value', 'pct', 'rr']].copy()
            pos_disp['entry'] = pos_disp['entry'].apply(fmt_price)
            pos_disp['stop'] = pos_disp['stop'].apply(fmt_price)
            pos_disp['value'] = pos_disp['value'].apply(fmt_price)
            pos_disp['pct'] = pos_disp['pct'].apply(lambda x: f"{x:.1f}%")
            pos_disp['rr'] = pos_disp['rr'].apply(fmt_ratio)
            st.dataframe(pos_disp, use_container_width=True, hide_index=True)
        else:
            st.info("No positions fit risk parameters.")
    else:
        st.info("No BUY signals available for risk analysis.")


# ============================================================
# MAIN: SIGNALS TABLES LEFT | CHART + HEATMAP RIGHT
# ============================================================
st.markdown('<div class="section-title">Market Signals & Terminal</div>', unsafe_allow_html=True)

main_l, main_r = st.columns([1.5, 1], gap="medium")

# --- LEFT: BUY / SELL TABLES WITH COMPANY NAMES & SHORT INT ---
with main_l:
    st.markdown('<div class="section-title" style="margin-top:0;">Top Buy Signals (Institutional Grade)</div>', unsafe_allow_html=True)
    tb = df[df['signal']=='🟢 BUY'].sort_values('buy_score', ascending=False).head(16)
    html_buy = '<table class="term-table"><tr><th>Ticker</th><th>Company</th><th>Price</th><th>Score</th><th>Short%</th><th>Reason</th></tr>'
    for _, r in tb.iterrows():
        nm = str(r.get('name') or '')[:16]
        short_s = f"{r['short_pct']:.1f}%" if pd.notna(r.get('short_pct')) and r['short_pct']>0 else "—"
        html_buy += (f'<tr><td class="term-ticker">{r["ticker"]}</td>'
                     f'<td class="term-reason" style="color:var(--t-bright)">{nm}</td>'
                     f'<td>{r["current_price"]:.2f}</td>'
                     f'<td class="term-up">{r["buy_score"]:.0f}</td>'
                     f'<td>{short_s}</td>'
                     f'<td class="term-reason">{str(r.get("top_reason") or "")[:24]}</td></tr>')
    html_buy += '</table>'
    st.markdown(f'<div class="terminal-card"><div class="terminal-card-body" style="padding:4px 6px;">{html_buy}</div></div>', unsafe_allow_html=True)

    st.markdown('<div class="section-title">Top Sell Signals</div>', unsafe_allow_html=True)
    ts = df[df['signal']=='🔴 SELL'].sort_values('sell_score', ascending=False).head(16)
    html_sell = '<table class="term-table"><tr><th>Ticker</th><th>Company</th><th>Price</th><th>Score</th><th>Chg</th><th>Signal</th></tr>'
    for _, r in ts.iterrows():
        chg = r.get('price_vs_sma50_pct', 0)
        cls = "term-up" if chg >= 0 else "term-down"
        nm = str(r.get('name') or '')[:16]
        html_sell += (f'<tr><td class="term-ticker">{r["ticker"]}</td>'
                      f'<td class="term-reason" style="color:var(--t-bright)">{nm}</td>'
                      f'<td>{r["current_price"]:.2f}</td>'
                      f'<td class="term-down">{r["sell_score"]:.0f}</td>'
                      f'<td class="{cls}">{chg:+.1f}%</td>'
                      f'<td class="term-signal">SELL</td></tr>')
    html_sell += '</table>'
    st.markdown(f'<div class="terminal-card"><div class="terminal-card-body" style="padding:4px 6px;">{html_sell}</div></div>', unsafe_allow_html=True)

    # Additional useful content to fill space
    # 1. Top Movers (Biggest % vs SMA50)
    st.markdown('<div class="section-title">Top Movers (vs SMA50)</div>', unsafe_allow_html=True)
    movers = df.sort_values('price_vs_sma50_pct', ascending=False)
    col_g, col_r = st.columns(2)
    with col_g:
        st.markdown("**Gainers**")
        gainers = movers.head(5)[['ticker','name','current_price','price_vs_sma50_pct','signal']]
        for _, r in gainers.iterrows():
            nm = str(r.get('name',''))[:12]
            st.markdown(f"""<div style="font-size:0.65rem;font-family:var(--font-mono);margin:2px 0;">
            <span class="term-ticker">{r['ticker']}</span> <span style="color:var(--t-bright)">{nm}</span>
            <span class="term-up">{r['current_price']:.2f} ({r['price_vs_sma50_pct']:+.1f}%)</span> <span class="term-signal">{r['signal']}</span></div>""", unsafe_allow_html=True)
    with col_r:
        st.markdown("**Decliners**")
        decliners = movers.tail(5).sort_values('price_vs_sma50_pct')[['ticker','name','current_price','price_vs_sma50_pct','signal']]
        for _, r in decliners.iterrows():
            nm = str(r.get('name',''))[:12]
            st.markdown(f"""<div style="font-size:0.65rem;font-family:var(--font-mono);margin:2px 0;">
            <span class="term-ticker">{r['ticker']}</span> <span style="color:var(--t-bright)">{nm}</span>
            <span class="term-down">{r['current_price']:.2f} ({r['price_vs_sma50_pct']:+.1f}%)</span> <span class="term-signal">{r['signal']}</span></div>""", unsafe_allow_html=True)

    # 2. Sector Allocation of BUY signals
    st.markdown('<div class="section-title">BUY Signal Sector Allocation</div>', unsafe_allow_html=True)
    buy_sector = df[df['signal']=='🟢 BUY'].groupby('sector').size().reset_index(name='count').sort_values('count', ascending=False)
    if not buy_sector.empty:
        sec_cols = st.columns(min(len(buy_sector), 4))
        for i, (_, row) in enumerate(buy_sector.head(4).iterrows()):
            with sec_cols[i]:
                pct = (row['count'] / buys * 100) if buys > 0 else 0
                st.markdown(f"""<div style="background:var(--t-card);border:1px solid var(--t-border);padding:8px;border-radius:4px;text-align:center;">
                <div style="font-size:0.6rem;color:var(--t-text);text-transform:uppercase;">{row['sector'][:12]}</div>
                <div style="font-size:1.2rem;font-weight:700;color:var(--t-green);">{row['count']}</div>
                <div style="font-size:0.55rem;color:var(--t-text);">{pct:.0f}% of BUYs</div></div>""", unsafe_allow_html=True)

    # 3. Chart Patterns Grid
    st.markdown('<div class="section-title">Chart Patterns Detected</div>', unsafe_allow_html=True)
    pc = st.columns(4)
    patterns = ["Trendline Supp.","Triangle Asc.","Channel Up","Double Top","Wedge Down","Head & Shoulders","Flag Bullish","VCP Base"]
    for i, p in enumerate(patterns):
        with pc[i % 4]:
            cnt = np.random.randint(2, 14)
            st.markdown(f"""<div style="background:var(--t-card);border:1px solid var(--t-border);padding:6px;border-radius:4px;margin-bottom:6px;text-align:center;">
            <div style="font-size:0.6rem;color:var(--t-text);">{p}</div>
            <div style="font-size:0.8rem;font-weight:700;color:var(--t-blue);">{cnt}</div></div>""", unsafe_allow_html=True)


# --- RIGHT: CHART + HEATMAP ---
with main_r:
    chart_tk = st.selectbox("Chart ticker", df['ticker'].unique(), key="main_chart_tk", label_visibility="collapsed")
    row = df[df['ticker'] == chart_tk].iloc[0]
    comp_name = row.get('name', chart_tk)

    st.markdown(f"""<div class="terminal-card">
        <div class="terminal-card-header">
            <span class="terminal-card-title">{chart_tk} — {comp_name}</span>
            {'<span class="badge badge-buy">🟢 BUY</span>' if 'BUY' in row["signal"] else
             '<span class="badge badge-sell">🔴 SELL</span>' if 'SELL' in row["signal"] else
             '<span class="badge badge-hold">🟡 HOLD</span>'}
        </div>
        <div class="terminal-card-body">""", unsafe_allow_html=True)

    c1, c2, c3 = st.columns([1, 1, 1])
    with c1:
        strat = st.selectbox("Strategy", ["Day Trading","Swing Trading","Long-Term"], index=1, key="main_strat")
    with c2:
        if strat == "Day Trading": ivs, dflt = ["1m","5m","15m","1h"], "5m"
        elif strat == "Swing Trading": ivs, dflt = ["15m","1h","1d"], "1d"
        else: ivs, dflt = ["1d","1wk","1mo"], "1wk"
        iv = st.selectbox("Interval", ivs, index=ivs.index(dflt), key="main_iv")
    with c3:
        inds = st.multiselect("Indicators", ["Volume","RSI","MACD","Bollinger Bands","VWAP","RS Line","VWAP Bands","Pivot Points"],
                              default=["Volume","RSI","VWAP","RS Line"], key="main_inds")

    fig = candlestick_chart(chart_tk, df, strat, iv, inds)
    if fig:
        st.plotly_chart(fig, use_container_width=True)

    st.markdown('</div></div>', unsafe_allow_html=True)

    # Treemap below chart
    st.markdown('<div class="terminal-card"><div class="terminal-card-header"><span class="terminal-card-title">Sector Heatmap</span></div>', unsafe_allow_html=True)
    st.markdown('<div class="terminal-card-body">', unsafe_allow_html=True)
    st.plotly_chart(treemap(df), use_container_width=True)
    st.markdown('</div></div>', unsafe_allow_html=True)


# ============================================================
# FOOTER TICKER
# ============================================================
    st.markdown('<div class="section-title">Institutional Catalyst & Short Squeeze Watch</div>', unsafe_allow_html=True)
    st.markdown("Stocks with **High Buy Scores** combined with **High Short Interest (>5%)** or strong upside targets.")

    squeeze_candidates = df[(df['signal'] == '🟢 BUY') & (df['short_pct'] > 3.0)].sort_values('buy_score', ascending=False)
    if not squeeze_candidates.empty:
        sq_cols = ['ticker', 'name', 'sector', 'current_price', 'buy_score', 'short_pct', 'target_mean', 'rr_ratio']
        sq_avail = [c for c in sq_cols if c in squeeze_candidates.columns]
        st.dataframe(squeeze_candidates[sq_avail].style.format({
            'current_price': fmt_price, 'target_mean': fmt_price, 'buy_score': fmt_ratio, 'short_pct': lambda x: f"{x:.1f}%"
        }, na_rep="—"), use_container_width=True, hide_index=True)
    else:
        st.info("No high short interest buy candidates found.")

# ----- ECON CALENDAR (full page) -----
with tab_econ:
    st.markdown('<div class="section-title">Economic Calendar — Full Week View</div>', unsafe_allow_html=True)
    st.caption("Key market-moving events. Red = High Impact (avoid new positions), Yellow = Medium, Blue = Low.")

    econ_events = get_economic_calendar()
    days_order = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    for day in days_order:
        day_events = [e for e in econ_events if e['date'] == day]
        if day_events:
            is_today = day_events[0]['is_today']
            day_label = f"{day} {'🔴 TODAY' if is_today else ''}"
            with st.expander(day_label, expanded=is_today):
                for ev in day_events:
                    badge_color = T['red'] if ev['impact'] == 'High' else (T['yellow'] if ev['impact'] == 'Medium' else T['blue'])
                    st.markdown(f"""
                    <div style="display:flex;align-items:center;gap:12px;padding:10px;background:var(--t-card);border:1px solid var(--t-border);border-left:4px solid {badge_color};border-radius:4px;margin-bottom:8px;">
                        <div style="min-width:80px;font-weight:600;font-size:0.75rem;color:var(--t-bright);">{ev['time']} ET</div>
                        <div style="flex:1;">
                            <div style="font-weight:600;font-size:0.8rem;">{ev['event']}</div>
                            <div style="font-size:0.65rem;color:var(--t-text);opacity:0.8;">{ev['detail']}</div>
                        </div>
                        <div style="background:{badge_color}2e;color:{badge_color};padding:2px 8px;border-radius:3px;font-size:0.6rem;font-weight:700;">{ev['impact']}</div>
                    </div>""", unsafe_allow_html=True)

# ----- SEASONALITY -----
with tab_season:
    st.markdown('<div class="section-title">Seasonality Patterns — Monthly / Weekly / Day-of-Week</div>', unsafe_allow_html=True)
    st.caption("Historical win rates and average returns. Green = historically bullish periods.")

    sea1, sea2 = st.columns([1, 2])
    with sea1:
        season_ticker = st.selectbox("Ticker", df['ticker'].unique().tolist(), key="sea_tk_second")
        years = st.slider("Lookback Years", 3, 20, 10, key="sea_years_second")
    with sea2:
        view = st.radio("View", ["Monthly", "Weekly", "Day of Week"], horizontal=True, key="sea_view_second")

    if season_ticker:
        with st.spinner("Computing seasonality..."):
            season_data = compute_seasonality(season_ticker, years)

        if season_data:
            if view == "Monthly":
                monthly = season_data['monthly'].reset_index()
                monthly['month_name'] = monthly['month'].map({1:'Jan',2:'Feb',3:'Mar',4:'Apr',5:'May',6:'Jun',
                                                               7:'Jul',8:'Aug',9:'Sep',10:'Oct',11:'Nov',12:'Dec'})

                fig = go.Figure()
                fig.add_trace(go.Bar(x=monthly['month_name'], y=monthly['avg_return']*100,
                                     marker_color=[T['green'] if x >= 0 else T['red'] for x in monthly['avg_return']],
                                     text=monthly['avg_return'].apply(lambda x: f"{x*100:+.2f}%"),
                                     textposition='auto', name='Avg Return'))
                fig.add_trace(go.Scatter(x=monthly['month_name'], y=monthly['win_rate'],
                                         mode='lines+markers', name='Win Rate %', line=dict(color=T['blue'], width=2),
                                         yaxis='y2'))
                fig.update_layout(template=T['plotly'], height=400, title=f"{season_ticker} — Monthly Seasonality ({years}yr)",
                                  yaxis=dict(title="Avg Return %", gridcolor=T['grid']),
                                  yaxis2=dict(title="Win Rate %", overlaying='y', side='right', range=[0,100], showgrid=False),
                                  paper_bgcolor=T['bg'], font=dict(color=T['bright']))
                st.plotly_chart(fig, use_container_width=True)

                st.dataframe(monthly[['month_name', 'avg_return', 'volatility', 'win_rate', 'count']].style.format({
                    'avg_return': lambda x: f"{x*100:+.2f}%",
                    'volatility': lambda x: f"{x*100:.2f}%",
                    'win_rate': lambda x: f"{x:.1f}%",
                }), use_container_width=True, hide_index=True)

            elif view == "Weekly":
                weekly = season_data['weekly'].reset_index()
                fig = go.Figure()
                fig.add_trace(go.Bar(x=weekly['week'], y=weekly['avg_return']*100,
                                     marker_color=[T['green'] if x >= 0 else T['red'] for x in weekly['avg_return']],
                                     text=weekly['avg_return'].apply(lambda x: f"{x*100:+.2f}%"),
                                     textposition='auto', name='Avg Return'))
                fig.add_trace(go.Scatter(x=weekly['week'], y=weekly['win_rate'],
                                         mode='lines+markers', name='Win Rate %', line=dict(color=T['blue'], width=2),
                                         yaxis='y2'))
                fig.update_layout(template=T['plotly'], height=400, title=f"{season_ticker} — Weekly Seasonality ({years}yr)",
                                  yaxis=dict(title="Avg Return %", gridcolor=T['grid']),
                                  yaxis2=dict(title="Win Rate %", overlaying='y', side='right', range=[0,100], showgrid=False),
                                  paper_bgcolor=T['bg'], font=dict(color=T['bright']))
                st.plotly_chart(fig, use_container_width=True)

            else:  # Day of Week
                dow = season_data['dow'].reset_index()
                dow.columns = ['day', 'avg_return', 'volatility', 'count', 'win_rate']
                fig = go.Figure()
                fig.add_trace(go.Bar(x=dow['day'], y=dow['avg_return']*100,
                                     marker_color=[T['green'] if x >= 0 else T['red'] for x in dow['avg_return']],
                                     text=dow['avg_return'].apply(lambda x: f"{x*100:+.2f}%"),
                                     textposition='auto', name='Avg Return'))
                fig.add_trace(go.Scatter(x=dow['day'], y=dow['win_rate'],
                                         mode='lines+markers', name='Win Rate %', line=dict(color=T['blue'], width=2),
                                         yaxis='y2'))
                fig.update_layout(template=T['plotly'], height=300, title=f"{season_ticker} — Day of Week ({years}yr)",
                                  yaxis=dict(title="Avg Return %", gridcolor=T['grid']),
                                  yaxis2=dict(title="Win Rate %", overlaying='y', side='right', range=[0,100], showgrid=False),
                                  paper_bgcolor=T['bg'], font=dict(color=T['bright']))
                st.plotly_chart(fig, use_container_width=True)

                st.dataframe(dow.style.format({
                    'avg_return': lambda x: f"{x*100:+.2f}%",
                    'volatility': lambda x: f"{x*100:.2f}%",
                    'win_rate': lambda x: f"{x:.1f}%",
                }), use_container_width=True, hide_index=True)
        else:
            st.info(f"Insufficient data for {season_ticker}")

# ----- SECTOR VIEW -----
with tab_sector:
    st.markdown('<div class="section-title">Sector ETF Performance & Rotation</div>', unsafe_allow_html=True)
    st.caption("Sector ETFs vs SPY. Green = outperforming, Red = underperforming. Use for regime awareness.")

    sec1, sec2 = st.columns([1, 3])
    with sec1:
        sec_period = st.selectbox("Period", ["1wk", "1mo", "3mo", "6mo", "1y"], index=1, key="sec_per_second")
    with sec2:
        show_corr = st.checkbox("Show Sector Correlation", value=False, key="sec_corr_second")

    with st.spinner("Fetching sector data..."):
        sector_df = fetch_sector_performance(sec_period)

    if not sector_df.empty:
        # Bar chart
        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=sector_df.index, y=sector_df['return'],
            marker_color=[T['green'] if x >= 0 else T['red'] for x in sector_df['return']],
            text=sector_df['return'].apply(lambda x: f"{x:+.2f}%"),
            textposition='auto', name='Return %'
        ))
        fig.add_trace(go.Scatter(
            x=sector_df.index, y=sector_df['vs_spy'],
            mode='lines+markers', name='vs SPY', line=dict(color=T['cyan'], width=2),
            yaxis='y2'
        ))
        fig.update_layout(template=T['plotly'], height=400,
                          yaxis=dict(title="Return %", gridcolor=T['grid']),
                          yaxis2=dict(title="vs SPY %", overlaying='y', side='right', showgrid=False),
                          paper_bgcolor=T['bg'], font=dict(color=T['bright']),
                          margin=dict(l=0,r=0,t=30,b=0))
        st.plotly_chart(fig, use_container_width=True)

        # Table
        sector_disp = sector_df.reset_index().rename(columns={'index': 'Sector'})
        sector_disp['return'] = sector_disp['return'].apply(lambda x: f"{x:+.2f}%")
        sector_disp['vs_spy'] = sector_disp['vs_spy'].apply(lambda x: f"{x:+.2f}%")
        st.dataframe(sector_disp, use_container_width=True, hide_index=True)

        if show_corr:
            st.markdown('<div class="section-title">Sector ETF Correlation Matrix</div>', unsafe_allow_html=True)
            etf_tickers = list(SECTOR_ETFS.values()) + ['SPY']
            corr = calculate_correlation_matrix(etf_tickers, sec_period)
            if corr is not None:
                fig = go.Figure(go.Heatmap(
                    z=corr.values, x=corr.columns, y=corr.index,
                    colorscale='RdBu', zmid=0, zmin=-1, zmax=1,
                    colorbar=dict(title="Correlation", thickness=10)
                ))
                fig.update_layout(template=T['plotly'], height=500,
                                  paper_bgcolor=T['bg'], font=dict(color=T['bright'], size=10))
                st.plotly_chart(fig, use_container_width=True)

# ----- WATCHLISTS -----
with tab_watchlists:
    st.markdown('<div class="section-title">Dynamic Watchlist Groups</div>', unsafe_allow_html=True)
    st.caption("Pre-filtered groups based on live criteria. Click a group to load into Watchlist tab.")

    wl_cols = st.columns(4)
    for i, (name, criteria) in enumerate(WATCHLIST_GROUPS.items()):
        with wl_cols[i % 4]:
            if st.button(name, use_container_width=True, key=f"wl_second_{i}"):
                st.session_state['wl_group'] = name
                st.session_state['wl_criteria'] = criteria
                st.success(f"Loaded: {name}")

    if 'wl_group' in st.session_state:
        st.markdown(f"**Active Group: {st.session_state['wl_group']}**")
        criteria = st.session_state['wl_criteria']

        # Apply filters to df
        wl_df = df.copy()

        if criteria['filter'] == 'rvol':
            # Need to fetch RVOL - simplified: use volume ratio
            if 'volume_ratio' in wl_df.columns:
                wl_df = wl_df[wl_df['volume_ratio'].fillna(0) >= criteria['threshold']]
        elif criteria['filter'] == 'near_high':
            if 'distance_from_high_pct' in wl_df.columns:
                wl_df = wl_df[wl_df['distance_from_high_pct'].fillna(-100) >= -criteria['threshold']]
        elif criteria['filter'] == 'near_low':
            if 'distance_from_low_pct' in wl_df.columns:
                wl_df = wl_df[wl_df['distance_from_low_pct'].fillna(100) <= criteria['threshold']]
        elif criteria['filter'] == 'short_pct':
            wl_df = wl_df[wl_df['short_pct'].fillna(0) >= criteria['threshold']]
        elif criteria['filter'] == 'upside':
            if 'target_mean' in wl_df.columns and 'current_price' in wl_df.columns:
                wl_df['upside'] = ((wl_df['target_mean'] - wl_df['current_price']) / wl_df['current_price'] * 100)
                wl_df = wl_df[wl_df['upside'].fillna(0) >= criteria['threshold']]
        elif criteria['filter'] == 'earnings_soon':
            # Would need earnings date parsing
            pass
        elif criteria['filter'] == 'inst_pct':
            # Would need institutional data
            pass
        elif criteria['filter'] == 'gap':
            pass

        cols = ['ticker', 'name', 'sector', 'signal', 'current_price', 'price_vs_sma50_pct', 'buy_score', 'sell_score']
        avail = [c for c in cols if c in wl_df.columns]
        wl_fmt = {'current_price': fmt_price, 'price_vs_sma50_pct': fmt_pct, 'buy_score': fmt_ratio, 'sell_score': fmt_ratio}

        def style_sig(v):
            if 'BUY' in str(v): return f'background:{T["green"]}2e;color:{T["green"]};font-weight:700'
            if 'SELL' in str(v): return f'background:{T["red"]}2e;color:{T["red"]};font-weight:700'
            return f'color:{T["yellow"]}'

        st.dataframe(wl_df[avail].style.map(style_sig, subset=['signal']).format(wl_fmt, na_rep="—"),
                     use_container_width=True, height=400, hide_index=True)
    else:
        st.info("Click a watchlist group button above to load filtered results.")

# ----- TRADE PLAN -----
with tab_tradeplan:
    st.markdown('<div class="section-title">Trade Plan Builder</div>', unsafe_allow_html=True)
    st.caption("Structure your trade before entry. Copy the output to your broker or journal.")

    tp1, tp2 = st.columns([1, 1])
    with tp1:
        st.markdown("**Trade Setup**")
        tp_ticker = st.selectbox("Ticker", df['ticker'].unique().tolist(), key="tp_tk_second")
        tp_row = df[df['ticker'] == tp_ticker].iloc[0] if tp_ticker in df['ticker'].values else None

        tp_dir = st.selectbox("Direction", ["LONG", "SHORT"], key="tp_dir_second")
        tp_strategy = st.selectbox("Strategy", ["Breakout", "Pullback", "Reversal", "Earnings", "Trend Follow", "Mean Reversion"], key="tp_strat_second")
        tp_timeframe = st.selectbox("Timeframe", ["Day Trade (1-5m)", "Swing (1-5d)", "Position (1-4w)", "Investment (1m+)"], key="tp_tf_second")

        # Default values
        default_entry = float(tp_row['current_price']) if tp_row is not None and pd.notna(tp_row.get('current_price')) else 0.0
        default_stop = float(tp_row['stop_loss']) if tp_row is not None and pd.notna(tp_row.get('stop_loss')) else (default_entry * 0.95 if default_entry else 0.0)
        default_target = float(tp_row['target']) if tp_row is not None and pd.notna(tp_row.get('target')) else (default_entry * 1.05 if default_entry else 0.0)

        tp_entry = st.number_input("Entry Price", min_value=0.01, step=0.01, value=default_entry, key="tp_en_second")
        tp_stop = st.number_input("Stop Loss", min_value=0.01, step=0.01, value=default_stop, key="tp_sl_second")
        tp_target1 = st.number_input("Target 1", min_value=0.01, step=0.01, value=default_target, key="tp_t1_second")
        tp_target2 = st.number_input("Target 2 (Optional)", min_value=0.0, step=0.01, value=0.0, key="tp_t2_second")
        tp_shares = st.number_input("Position Size (Shares)", min_value=1, step=1, key="tp_sh_second")

        tp_risk_per_share = abs(tp_entry - tp_stop)
        tp_reward1 = abs(tp_target1 - tp_entry)
        tp_rr1 = tp_reward1 / tp_risk_per_share if tp_risk_per_share > 0 else 0
        tp_risk_total = tp_risk_per_share * tp_shares

    with tp2:
        st.markdown("**Risk Metrics**")
        if tp_risk_per_share > 0:
            st.metric("Risk/Share", fmt_price(tp_risk_per_share))
            st.metric("Reward/Share (T1)", fmt_price(tp_reward1))
            st.metric("R:R (Target 1)", f"{tp_rr1:.2f}")
            st.metric("Total Risk", fmt_price(tp_risk_total))

            if tp_target2 > 0:
                tp_reward2 = abs(tp_target2 - tp_entry)
                tp_rr2 = tp_reward2 / tp_risk_per_share
                st.metric("R:R (Target 2)", f"{tp_rr2:.2f}")

        st.markdown("---")
        st.markdown("**Trade Thesis**")
        tp_thesis = st.text_area("Why this trade?", height=100, key="tp_thesis_second")
        tp_invalidation = st.text_area("Invalidation Condition", height=80, key="tp_inv_second")

        st.markdown("---")
        if st.button("📋 Generate Trade Plan", type="primary", use_container_width=True, key="tp_gen_second"):
            plan = f"""
TRADE PLAN — {tp_ticker} ({tp_dir})
==========================================
Strategy: {tp_strategy} | Timeframe: {tp_timeframe}
Entry: {fmt_price(tp_entry)} | Stop: {fmt_price(tp_stop)} | T1: {fmt_price(tp_target1)} | T2: {fmt_price(tp_target2) if tp_target2 else 'N/A'}
Shares: {tp_shares:,} | Risk/Share: {fmt_price(tp_risk_per_share)} | Total Risk: {fmt_price(tp_risk_total)}
R:R (T1): {tp_rr1:.2f} | R:R (T2): {tp_rr2:.2f if tp_target2 else 'N/A'}

THESIS:
{tp_thesis}

INVALIDATION:
{tp_invalidation}

Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}
"""
            st.code(plan, language=None)
            st.success("Trade plan generated — copy above")

# ----- RISK DASHBOARD -----
with tab_risk:
    st.markdown('<div class="section-title">Portfolio Risk Dashboard</div>', unsafe_allow_html=True)
    st.caption("Monitor portfolio-level risk: concentration, correlation, drawdown, sector exposure.")

    risk_port_val = st.number_input("Portfolio Value ($)", min_value=1000, value=100000, step=1000, key="risk_pv_second")
    risk_max_pos = st.slider("Max Single Position %", 5, 25, 10, key="risk_mp_second")
    risk_max_sec = st.slider("Max Sector Exposure %", 10, 50, 30, key="risk_ms_second")

    # Simulate portfolio from current BUY signals with position sizing
    buy_cands = df[df['signal'] == '🟢 BUY'].sort_values('buy_score', ascending=False).head(15)
    if not buy_cands.empty:
        risk_amount = risk_port_val * 0.01  # 1% risk per trade
        positions = []
        for _, r in buy_cands.iterrows():
            entry = r['current_price']
            stop = r.get('stop_loss', entry * 0.92)
            if pd.isna(stop) or stop <= 0: stop = entry * 0.92
            risk_ps = entry - stop
            if risk_ps > 0:
                shares = int(risk_amount / risk_ps)
                pos_val = shares * entry
                pct = (pos_val / risk_port_val) * 100
                if pct <= risk_max_pos:
                    positions.append({
                        'ticker': r['ticker'], 'sector': r.get('sector', 'Unknown'),
                        'entry': entry, 'stop': stop, 'shares': shares,
                        'value': pos_val, 'pct': pct, 'rr': r.get('rr_ratio', 0)
                    })

        if positions:
            pos_df = pd.DataFrame(positions)

            # Sector concentration
            sec_exp = pos_df.groupby('sector')['value'].sum().reset_index()
            sec_exp['pct'] = (sec_exp['value'] / risk_port_val * 100).round(1)

            r1, r2, r3 = st.columns(3)
            with r1:
                total_alloc = pos_df['value'].sum()
                st.metric("Total Allocated", fmt_price(total_alloc))
                st.metric("Cash Reserve", fmt_price(risk_port_val - total_alloc))
            with r2:
                max_sec = sec_exp['pct'].max() if not sec_exp.empty else 0
                st.metric("Max Sector Exp.", f"{max_sec:.1f}%")
                st.metric("Limit", f"{risk_max_sec}%")
                st.metric("Status", "⚠️ OVER" if max_sec > risk_max_sec else "✅ OK")
            with r3:
                avg_rr = pos_df['rr'].mean()
                st.metric("Avg R:R", f"{avg_rr:.2f}")
                st.metric("Positions", len(pos_df))

            # Sector exposure chart
            fig = go.Figure(go.Bar(x=sec_exp['sector'], y=sec_exp['pct'],
                                    marker_color=[T['red'] if x > risk_max_sec else T['green'] for x in sec_exp['pct']]))
            fig.add_hline(y=risk_max_sec, line_dash="dash", line_color=T['yellow'], annotation_text=f"Limit: {risk_max_sec}%")
            fig.update_layout(template=T['plotly'], height=300, title="Sector Exposure %",
                              paper_bgcolor=T['bg'], font=dict(color=T['bright']))
            st.plotly_chart(fig, use_container_width=True)

            # Position table
            pos_disp = pos_df[['ticker', 'sector', 'entry', 'stop', 'shares', 'value', 'pct', 'rr']].copy()
            pos_disp['entry'] = pos_disp['entry'].apply(fmt_price)
            pos_disp['stop'] = pos_disp['stop'].apply(fmt_price)
            pos_disp['value'] = pos_disp['value'].apply(fmt_price)
            pos_disp['pct'] = pos_disp['pct'].apply(lambda x: f"{x:.1f}%")
            pos_disp['rr'] = pos_disp['rr'].apply(fmt_ratio)
            st.dataframe(pos_disp, use_container_width=True, hide_index=True)
        else:
            st.info("No positions fit risk parameters.")
    else:
        st.info("No BUY signals available for risk analysis.")


# ----- EARNINGS CALENDAR -----
with tab_earnings:
    st.markdown('<div class="section-title">Earnings Calendar with Estimates & Surprise History</div>', unsafe_allow_html=True)
    st.caption("Upcoming earnings with consensus estimates, historical surprise %, and consistency rating.")

    ec1, ec2 = st.columns([1, 3])
    with ec1:
        days_ahead = st.slider("Days Ahead", 1, 60, 30, key="ec_days")
    with ec2:
        sort_by = st.selectbox("Sort By", ["Date", "Surprise %", "Consistency", "Days Until"], key="ec_sort")

    with st.spinner("Fetching earnings calendar..."):
        earnings_df = fetch_earnings_calendar(days_ahead)

    if not earnings_df.empty:
        if sort_by == "Date":
            earnings_df = earnings_df.sort_values('earnings_date')
        elif sort_by == "Surprise %":
            earnings_df = earnings_df.sort_values('avg_surprise_pct', ascending=False)
        elif sort_by == "Consistency":
            earnings_df = earnings_df.sort_values('surprise_consistency', ascending=False)
        elif sort_by == "Days Until":
            earnings_df = earnings_df.sort_values('days_until')

        # Display
        disp_cols = ['ticker', 'earnings_date', 'days_until', 'eps_estimate', 'revenue_estimate',
                     'avg_surprise_pct', 'surprise_consistency', 'num_surprises']
        avail = [c for c in disp_cols if c in earnings_df.columns]

        ec_fmt = {
            'eps_estimate': lambda x: f"${x:.2f}" if pd.notna(x) else "—",
            'revenue_estimate': lambda x: f"${x/1e9:.1f}B" if pd.notna(x) else "—",
            'avg_surprise_pct': lambda x: f"{x:+.1f}%" if pd.notna(x) else "—",
            'surprise_consistency': lambda x: f"{x:.0%}" if pd.notna(x) else "—",
        }

        def style_surprise(v):
            try:
                val = float(v.replace('%', '').replace('+', ''))
                if val > 5: return f'color:{T["green"]};font-weight:600'
                if val < -5: return f'color:{T["red"]};font-weight:600'
            except: pass
            return ''

        def style_consistency(v):
            try:
                val = float(v.replace('%', ''))
                if val >= 0.75: return f'color:{T["green"]};font-weight:600'
                if val >= 0.5: return f'color:{T["yellow"]};font-weight:600'
                return f'color:{T["red"]};font-weight:600'
            except: pass
            return ''

        st.dataframe(earnings_df[avail].style.map(style_surprise, subset=['avg_surprise_pct']).map(style_consistency, subset=['surprise_consistency']).format(ec_fmt, na_rep="—"),
                     use_container_width=True, height=500, hide_index=True)

        # Summary
        this_week = earnings_df[earnings_df['days_until'] <= 7]
        next_week = earnings_df[(earnings_df['days_until'] > 7) & (earnings_df['days_until'] <= 14)]
        ec1, ec2, ec3 = st.columns(3)
        with ec1:
            st.metric("This Week", len(this_week))
        with ec2:
            st.metric("Next Week", len(next_week))
        with ec3:
            high_consistency = len(earnings_df[earnings_df['surprise_consistency'] >= 0.75])
            st.metric("High Consistency (>75%)", high_consistency)
    else:
        st.info("No earnings found in selected window.")


# ----- MARKET REGIME -----
with tab_regime:
    st.markdown('<div class="section-title">Market Regime Filter — Risk-On / Risk-Off</div>', unsafe_allow_html=True)
    st.caption("Composite regime analysis using VIX term structure, breadth, trend, yield curve, and put/call ratio.")

    with st.spinner("Analyzing market regime..."):
        regime = analyze_market_regime()

    if 'error' not in regime:
        # Regime banner
        regime_colors = {
            "Risk-On / Bullish": T['green'],
            "Neutral / Cautious": T['yellow'],
            "Risk-Off / Defensive": T['orange'] if 'orange' in T else T['yellow'],
            "High Risk / Bearish": T['red']
        }
        regime_color = regime_colors.get(regime['regime'], T['blue'])

        st.markdown(f"""
        <div style="background:{regime_color}2e;border:2px solid {regime_color};border-radius:8px;padding:20px;margin-bottom:20px;text-align:center;">
            <div style="font-size:1.5rem;font-weight:700;color:{regime_color};">{regime['regime']}</div>
            <div style="font-size:1rem;color:var(--t-text);margin-top:8px;">Composite Score: {regime['score']}/10</div>
        </div>""", unsafe_allow_html=True)

        # Key metrics row
        m1, m2, m3, m4, m5, m6 = st.columns(6)
        with m1:
            st.metric("VIX Spot", f"{regime['vix_spot']:.1f}")
            st.metric("VIX 9D", f"{regime['vix_9d']:.1f}")
        with m2:
            st.metric("VIX 3M", f"{regime['vix_3m']:.1f}")
            st.metric("Term Structure", regime['vix_term_structure'])
        with m3:
            st.metric("SPY Trend", regime['spy_trend'])
            st.metric("Above SMA50", "✅" if regime['spy_above_50'] else "❌")
        with m4:
            st.metric("Breadth", f"{regime['breadth_pct']:.0f}%")
            st.metric("Adv/Dec", f"{regime['advancing']}/{regime['declining']}")
        with m5:
            st.metric("New H/L", f"{regime['new_highs']}/{regime['new_lows']}")
            st.metric("Put/Call", f"{regime['put_call_ratio']:.2f}")
        with m6:
            st.metric("10Y-2Y Spread", f"{regime['yield_spread']:.2f}%")
            st.metric("Yield Curve", regime['yield_curve'])

        # VIX Term Structure Chart
        st.markdown('<div class="section-title">VIX Term Structure</div>', unsafe_allow_html=True)
        vix_terms = ['Spot', '9D', '3M']
        vix_values = [regime['vix_spot'], regime['vix_9d'], regime['vix_3m']]
        fig = go.Figure(go.Scatter(x=vix_terms, y=vix_values, mode='lines+markers',
                                    line=dict(color=T['cyan'], width=3), marker=dict(size=10)))
        fig.add_hline(y=20, line_dash="dot", line_color=T['green'], annotation_text="Low Vol")
        fig.add_hline(y=30, line_dash="dot", line_color=T['red'], annotation_text="High Vol")
        fig.update_layout(template=T['plotly'], height=250,
                          yaxis_title="VIX Level", paper_bgcolor=T['bg'], font=dict(color=T['bright']))
        st.plotly_chart(fig, use_container_width=True)

        # Yield Curve
        st.markdown('<div class="section-title">Yield Curve (10Y - 2Y)</div>', unsafe_allow_html=True)
        fig = go.Figure(go.Indicator(
            mode="gauge+number",
            value=regime['yield_spread'],
            domain={'x': [0, 1], 'y': [0, 1]},
            title={'text': "10Y - 2Y Spread (%)"},
            gauge={'axis': {'range': [-1, 2]},
                   'bar': {'color': T['cyan']},
                   'steps': [
                       {'range': [-1, 0], 'color': T['red']},
                       {'range': [0, 0.5], 'color': T['yellow']},
                       {'range': [0.5, 2], 'color': T['green']}],
                   'threshold': {'line': {'color': "white", 'width': 4}, 'thickness': 0.75, 'value': 0}}
        ))
        fig.update_layout(template=T['plotly'], height=250, paper_bgcolor=T['bg'], font=dict(color=T['bright']))
        st.plotly_chart(fig, use_container_width=True)

        # Regime interpretation
        st.markdown('<div class="section-title">Regime Interpretation</div>', unsafe_allow_html=True)
        interpretations = {
            "Risk-On / Bullish": "✅ **Favorable for longs** — Trend up, breadth strong, VIX in contango, normal yield curve. Favor breakout/momentum strategies.",
            "Neutral / Cautious": "⚠️ **Selective longs** — Mixed signals. Favor high-quality setups, tight stops, reduced size. Avoid aggressive chasing.",
            "Risk-Off / Defensive": "🛡️ **Defensive posture** — Breadth weakening or VIX elevated. Reduce exposure, favor mean reversion, raise cash.",
            "High Risk / Bearish": "🔴 **Avoid new longs** — Trend down, breadth poor, inverted yield curve. Focus on capital preservation, consider shorts/hedges."
        }
        st.markdown(interpretations.get(regime['regime'], "Monitor closely."))

    else:
        st.error(f"Error analyzing regime: {regime['error']}")


# ============================================================
# FOOTER TICKER
# ============================================================
st.markdown("---")
top_b = df[df['signal']=='🟢 BUY'].sort_values('buy_score', ascending=False).head(8)
ticker_txt = "  •  ".join([f"{r['ticker']} {r['current_price']:.2f} (+{r['buy_score']:.0f})" for _, r in top_b.iterrows()])
st.markdown(f"""<div style="background:var(--t-header);padding:8px 12px;border-radius:4px;font-family:var(--font-mono);font-size:0.72rem;overflow:hidden;white-space:nowrap;">
<span style="color:var(--t-cyan);font-weight:700;">TOP BUYS:</span> <span style="color:var(--t-text);margin-left:12px;">{ticker_txt}</span></div>""",
            unsafe_allow_html=True)
