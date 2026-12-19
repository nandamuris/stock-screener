"""
Trusted Signals Tab — Master Filter & Decision Engine
======================================================
Single tab combining ALL filters:
1. Strategy Attribution — only profitable setups (SCALE UP/KEEP)
2. Regime-Aware Risk Budget — regime-adjusted sizing
3. Correlation Limits — blocks correlated adds
4. Sector/Industry Caps — blocks concentration
5. Position Sizer — exact share count + ATR stop
6. Phase 2 Fundamentals & Valuation — quality grades & vetoes

Output: ONLY BUY/SELL signals you can trust with exact position size.
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

# --- Imports with graceful fallbacks ---
try:
    from nandamuri_shared.risk import (
        RiskBudget, RegimeType, create_default_risk_budget,
        check_concentration, CONCENTRATION_LIMITS,
        check_correlation_concentration
    )
    RISK_AVAILABLE = True
except Exception:
    RISK_AVAILABLE = False

try:
    from nandamuri_shared.trading.paper_trading import paper_tracker
    PAPER_TRADING_AVAILABLE = True
except Exception:
    PAPER_TRADING_AVAILABLE = False

try:
    from nandamuri_shared.screening.macro_regime import analyze_macro_regime
    MACRO_REGIME_AVAILABLE = True
except Exception:
    MACRO_REGIME_AVAILABLE = False

try:
    import yfinance as yf
    YF_AVAILABLE = True
except Exception:
    YF_AVAILABLE = False


# ---------------------------------------------------------------------------
# Defaults & Helpers
# ---------------------------------------------------------------------------

DEFAULT_REGIME_PARAMS = {
    "Risk-On": {"risk_pct": 1.0, "max_positions": 10, "budget_mult": 1.2},
    "Neutral": {"risk_pct": 0.75, "max_positions": 8, "budget_mult": 1.0},
    "Risk-Off": {"risk_pct": 0.5, "max_positions": 5, "budget_mult": 0.7},
    "High Risk": {"risk_pct": 0.3, "max_positions": 3, "budget_mult": 0.5},
}

SECTOR_LIMIT = 0.25
SECTOR_WARN = 0.20
INDUSTRY_LIMIT = 0.15
INDUSTRY_WARN = 0.12
CORR_LIMIT = 0.70
CORR_WARN = 0.60
SINGLE_NAME_LIMIT = 0.10
SINGLE_NAME_WARN = 0.08


def _theme() -> Dict:
    t = st.session_state.get("T") or {}
    defaults = {
        "bg": "#1c2128", "card": "#22272e", "header": "#2d333b",
        "border": "#444c56", "text": "#adbac7", "bright": "#cdd9e1",
        "green": "#3fb950", "red": "#f85149", "blue": "#539bf5",
        "yellow": "#dbab09", "purple": "#a371f7", "cyan": "#39c5cf",
        "plotly": "plotly_dark", "grid": "#444c56",
    }
    defaults.update({k: v for k, v in t.items() if k in defaults})
    return defaults


def _regime_color(regime: str, T: Dict) -> str:
    return {"Risk-On": T["green"], "Neutral": T["blue"],
            "Risk-Off": T["yellow"], "High Risk": T["red"]}.get(regime, T["text"])


def _get_current_regime() -> Dict:
    """Get current macro regime with fallback."""
    if MACRO_REGIME_AVAILABLE:
        try:
            result = analyze_macro_regime()
            return {
                "regime": result.get("regime", "Neutral"),
                "score": result.get("score", 0),
                "source": "live",
            }
        except Exception:
            pass
    return {"regime": "Neutral", "score": 0, "source": "fallback"}


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_atr_price(ticker: str) -> Dict:
    """Fetch ATR(14) and current price (Alpaca/Polygon → yfinance)."""
    try:
        from data_provider import get_bars, compute_atr
        data = get_bars(ticker, "1d", days=126)
        if data is not None and not data.empty and len(data) >= 20:
            return {"atr": float(compute_atr(data).iloc[-1]),
                    "price": float(data['Close'].iloc[-1])}
    except Exception:
        pass
    if not YF_AVAILABLE:
        return {"atr": 2.5, "price": 150.0}
    try:
        data = yf.download(ticker, period="6mo", interval="1d",
                           progress=False, auto_adjust=True)
        if data is None or data.empty or len(data) < 20:
            return {"atr": 2.5, "price": 150.0}
        # ATR(14)
        high_low = data['High'] - data['Low']
        high_close = (data['High'] - data['Close'].shift()).abs()
        low_close = (data['Low'] - data['Close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = float(tr.rolling(14).mean().iloc[-1])
        price = float(data['Close'].iloc[-1])
        return {"atr": atr, "price": price}
    except Exception:
        return {"atr": 2.5, "price": 150.0}


def _load_strategy_performance() -> Dict[str, Dict]:
    """Load strategy performance from paper trades. Returns dict keyed by 'Phase Reason'."""
    if not PAPER_TRADING_AVAILABLE:
        return {}
    try:
        tracker = paper_tracker
        closed = [t for t in tracker.trades if t.status == 'closed']
        if not closed:
            return {}

        # Group by phase + entry_reason
        perf = {}
        for t in closed:
            key = f"P{t.phase}: {t.entry_reason}"
            if key not in perf:
                perf[key] = {'trades': [], 'wins': 0, 'losses': 0, 'total_r': 0.0,
                             'total_pnl': 0.0, 'r_list': []}
            perf[key]['trades'].append(t)
            if t.pnl_dollar and t.pnl_dollar > 0:
                perf[key]['wins'] += 1
            elif t.pnl_dollar and t.pnl_dollar < 0:
                perf[key]['losses'] += 1
            if t.r_multiple is not None:
                perf[key]['total_r'] += t.r_multiple
                perf[key]['r_list'].append(t.r_multiple)
            if t.pnl_dollar:
                perf[key]['total_pnl'] += t.pnl_dollar

        # Compute metrics
        out = {}
        for key, data in perf.items():
            n = len(data['trades'])
            if n == 0:
                continue
            win_rate = data['wins'] / n * 100
            avg_r = data['total_r'] / n if n else 0
            expectancy = (win_rate/100 * (data['total_pnl']/data['wins'] if data['wins'] else 0) +
                          (1-win_rate/100) * (data['total_pnl']/data['losses'] if data['losses'] else 0))
            profit_factor = 0
            if data['losses'] > 0:
                gross_profit = sum(t.pnl_dollar for t in data['trades'] if t.pnl_dollar and t.pnl_dollar > 0)
                gross_loss = abs(sum(t.pnl_dollar for t in data['trades'] if t.pnl_dollar and t.pnl_dollar < 0))
                profit_factor = gross_profit / gross_loss if gross_loss > 0 else 99.9

            # Recommendation
            if n >= 10 and expectancy > 0 and profit_factor > 1.5 and win_rate > 50:
                action = "🚀 SCALE UP"
            elif n >= 5 and expectancy > 0 and profit_factor > 1.0:
                action = "✅ KEEP"
            elif expectancy > 0:
                action = "🔧 OPTIMIZE"
            elif profit_factor > 1.0:
                action = "🔧 OPTIMIZE"
            else:
                action = "🛑 KILL"

            out[key] = {
                'trades': n, 'win_rate': round(win_rate, 1), 'avg_r': round(avg_r, 2),
                'expectancy': round(expectancy, 2), 'profit_factor': round(profit_factor, 2),
                'action': action, 'recommend': action in ("🚀 SCALE UP", "✅ KEEP")
            }
        return out
    except Exception:
        return {}


def _get_portfolio_positions(main_df: pd.DataFrame) -> pd.DataFrame:
    """Build portfolio from session risk_portfolio or BUY signals."""
    if "risk_portfolio" in st.session_state:
        port = st.session_state.risk_portfolio
        if isinstance(port, pd.DataFrame) and not port.empty:
            return port.copy()

    # Build from BUY signals
    if main_df is not None and not main_df.empty and 'signal' in main_df.columns:
        buys = main_df[main_df['signal'] == '🟢 BUY'].copy()
        if not buys.empty:
            buys = buys.dropna(subset=['current_price'])
            buys = buys[pd.to_numeric(buys['current_price'], errors='coerce') > 0]
            if not buys.empty:
                industry_col = buys['industry'] if 'industry' in buys.columns else buys.get('sector', 'Unknown')
                portfolio = pd.DataFrame({
                    'ticker': buys['ticker'].values,
                    'current_price': pd.to_numeric(buys['current_price'], errors='coerce').values,
                    'sector': buys['sector'].values if 'sector' in buys.columns else 'Unknown',
                    'industry': np.asarray(industry_col),
                })
                portfolio_value = 1_000_000.0
                position_size = portfolio_value / max(len(portfolio), 1)
                portfolio['shares'] = (position_size / portfolio['current_price']).astype(int)
                portfolio['market_value'] = portfolio['shares'] * portfolio['current_price']
                rng = np.random.default_rng(42)
                portfolio['beta'] = rng.uniform(0.8, 1.5, len(portfolio))
                return portfolio
    return pd.DataFrame(columns=['ticker', 'current_price', 'sector', 'industry',
                                  'shares', 'market_value', 'beta'])


def _check_concentration_gates(portfolio: pd.DataFrame, new_ticker: str,
                                new_shares: int, new_price: float,
                                new_sector: str, new_industry: str) -> Dict:
    """Check if adding this position breaches concentration limits."""
    if portfolio.empty:
        return {'ok': True, 'warnings': [], 'breaches': []}

    # Simulate adding the new position
    new_row = pd.DataFrame([{
        'ticker': new_ticker,
        'market_value': new_shares * new_price,
        'sector': new_sector,
        'industry': new_industry,
    }])
    combined = pd.concat([portfolio[['ticker', 'market_value', 'sector', 'industry']], new_row], ignore_index=True)
    total_value = combined['market_value'].sum()

    warnings, breaches = [], []

    # Single name
    weight = new_row['market_value'].iloc[0] / total_value
    if weight >= SINGLE_NAME_LIMIT:
        breaches.append(f"Single name {weight:.1%} ≥ {SINGLE_NAME_LIMIT:.0%} limit")
    elif weight >= SINGLE_NAME_WARN:
        warnings.append(f"Single name {weight:.1%} approaching {SINGLE_NAME_LIMIT:.0%} limit")

    # Sector
    sector_weights = combined.groupby('sector')['market_value'].sum() / total_value
    sec_w = sector_weights.get(new_sector, 0)
    if sec_w >= SECTOR_LIMIT:
        breaches.append(f"Sector {new_sector} {sec_w:.1%} ≥ {SECTOR_LIMIT:.0%} limit")
    elif sec_w >= SECTOR_WARN:
        warnings.append(f"Sector {new_sector} {sec_w:.1%} approaching {SECTOR_LIMIT:.0%} limit")

    # Industry
    industry_weights = combined.groupby('industry')['market_value'].sum() / total_value
    ind_w = industry_weights.get(new_industry, 0)
    if ind_w >= INDUSTRY_LIMIT:
        breaches.append(f"Industry {new_industry} {ind_w:.1%} ≥ {INDUSTRY_LIMIT:.0%} limit")
    elif ind_w >= INDUSTRY_WARN:
        warnings.append(f"Industry {new_industry} {ind_w:.1%} approaching {INDUSTRY_LIMIT:.0%} limit")

    return {
        'ok': len(breaches) == 0,
        'warnings': warnings,
        'breaches': breaches,
        'sector_weight': sec_w,
        'industry_weight': ind_w,
        'single_weight': weight,
    }


def _calculate_position_size(equity: float, entry: float, stop: float,
                              risk_pct: float, regime_mult: float) -> Dict:
    """Calculate shares using fixed fractional with regime multiplier."""
    if entry <= 0 or stop <= 0 or entry <= stop:
        return {'shares': 0, 'position_value': 0, 'risk_dollars': 0}
    risk_per_share = entry - stop
    risk_dollars = equity * (risk_pct / 100.0) * regime_mult
    shares = int(risk_dollars / risk_per_share)
    return {
        'shares': max(shares, 0),
        'position_value': shares * entry,
        'risk_dollars': risk_dollars,
    }


# ---------------------------------------------------------------------------
# Phase 1: Setup quality grade, hard vetoes, true correlation, portfolio risk
# ---------------------------------------------------------------------------

def _grade_setup(row: pd.Series, universe: pd.DataFrame) -> Dict:
    """
    A-D setup quality from screener fields (no extra fetches):
      trend     : price vs SMA50 (price_vs_sma50_pct)
      RS        : rs_slope / rs_rating vs universe percentile
      volume    : volume_ratio
      extension : % above SMA50 (chase risk)
      score     : screener buy_score/score
    Returns letter grade + points + reason fragments.
    """
    def _f(col, default=None):
        try:
            v = row.get(col)
            return float(v) if v is not None and not (isinstance(v, float) and np.isnan(v)) else default
        except Exception:
            return default

    pts, reasons = 0.0, []
    ext = _f('price_vs_sma50_pct')
    if ext is not None:
        if 0 < ext <= 10:
            pts += 2.0; reasons.append(f"+2 trend/ext ok ({ext:+.1f}% vs SMA50)")
        elif ext > 10:
            chasers_penalty = -2.0 if ext > 20 else -1.0
            pts += chasers_penalty
            reasons.append(f"{chasers_penalty:+.0f} extended ({ext:+.1f}% vs SMA50)")
        elif ext <= 0:
            pts -= 1.0; reasons.append(f"-1 below SMA50 ({ext:+.1f}%)")
    # RS percentile within universe
    for col in ('rs_rating', 'rs_slope', 'rs_score'):
        if col in universe.columns and _f(col) is not None:
            series = pd.to_numeric(universe[col], errors='coerce').dropna()
            if len(series) >= 10:
                pct = float((series <= _f(col)).mean() * 100)
                if pct >= 80:
                    pts += 2.0; reasons.append(f"+2 RS top quintile ({pct:.0f}th pct)")
                elif pct >= 60:
                    pts += 1.0; reasons.append(f"+1 RS solid ({pct:.0f}th pct)")
                elif pct < 40:
                    pts -= 1.0; reasons.append(f"-1 RS weak ({pct:.0f}th pct)")
            break
    vol = _f('volume_ratio')
    if vol is not None:
        if vol >= 1.5:
            pts += 1.5; reasons.append(f"+1.5 volume {vol:.1f}x")
        elif vol >= 1.0:
            pts += 0.5; reasons.append(f"+0.5 volume {vol:.1f}x")
        elif vol < 0.6:
            pts -= 1.0; reasons.append(f"-1 dry volume {vol:.1f}x")
    score = _f('buy_score') or _f('score')
    if score is not None:
        norm = score / 100.0 if score > 1 else score  # scores may be 0-1 or 0-100
        if norm >= 0.75:
            pts += 1.5; reasons.append(f"+1.5 signal score {score:.0f}" if score > 1 else f"+1.5 signal score {score:.2f}")
        elif norm >= 0.55:
            pts += 0.5; reasons.append("signal score ok")
        elif norm < 0.4:
            pts -= 1.0; reasons.append("weak signal score")
    grade = 'A' if pts >= 5 else 'B' if pts >= 3 else 'C' if pts >= 1 else 'D'
    return {'grade': grade, 'points': round(pts, 1), 'reasons': '; '.join(reasons) or '—',
            'extension_pct': ext}


@st.cache_data(ttl=3600, show_spinner=False)
def _next_earnings_days(ticker: str) -> Optional[int]:
    """Days until next earnings (None = unknown). BUYs vetoed inside window."""
    if not YF_AVAILABLE:
        return None
    try:
        import yfinance as _yf
        t = _yf.Ticker(ticker)
        cal = getattr(t, "earnings_calendar", None)
        if cal is not None and not cal.empty:
            future = cal[cal.index >= pd.Timestamp.today().normalize()]
            if not future.empty:
                return int((future.index[0] - pd.Timestamp.today()).days)
    except Exception:
        pass
    return None


def _portfolio_risk_metrics(returns: pd.DataFrame, weights: pd.Series) -> Dict:
    """Annualised vol + 95% 1-day VaR (%) from weighted historical returns."""
    cols = [c for c in weights.index if c in returns.columns]
    if not cols or returns.empty:
        return {'ann_vol': None, 'var95': None}
    w = weights[cols] / weights[cols].sum()
    port = (returns[cols] @ w).dropna()
    if len(port) < 30:
        return {'ann_vol': None, 'var95': None}
    ann_vol = float(port.std() * np.sqrt(252) * 100)
    var95 = float(-port.quantile(0.05) * 100)
    return {'ann_vol': round(ann_vol, 1), 'var95': round(var95, 2)}


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_holdings_returns(tickers: tuple, days: int = 126) -> Optional[pd.DataFrame]:
    """Returns for holdings + candidates via professional provider (yfinance fallback)."""
    if not tickers:
        return None
    try:
        from data_provider import get_returns as _dp_rets
        rets = _dp_rets(list(tickers), days=days)
        if rets is not None and not rets.empty and len(rets) >= 30:
            return rets
    except Exception:
        pass
    if not YF_AVAILABLE:
        return None
    try:
        import yfinance as _yf
        data = _yf.download(list(tickers), period="6mo", interval="1d",
                            progress=False, auto_adjust=True, threads=True)
        if data is None or data.empty:
            return None
        if isinstance(data.columns, pd.MultiIndex):
            top = data.columns.get_level_values(0)
            close = pd.DataFrame({t: data[t]["Close"] for t in tickers if t in top})
        else:
            close = data[[c for c in tickers if c in data.columns]]
        close = close.dropna(how="all")
        return close.pct_change().dropna() if len(close) >= 30 else None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Phase 2: fundamentals, valuation, sector leadership, revisions
# ---------------------------------------------------------------------------

_FUND_CACHE: Dict[str, Dict] = {}


def _fetch_fundamentals(ticker: str) -> Dict:
    """Fundamentals via shared fetcher (Yahoo→Polygon→FMP, disk-cached).
    Falls back to a minimal yfinance read. Cached in-process + TTL via fetcher."""
    if ticker in _FUND_CACHE:
        return _FUND_CACHE[ticker]
    out: Dict = {}
    try:
        from nandamuri_shared.data.fetcher import YahooFinanceFetcher
        out = YahooFinanceFetcher().fetch_fundamentals(ticker) or {}
    except Exception:
        out = {}
    if not out and YF_AVAILABLE:
        try:
            import yfinance as _yf
            info = _yf.Ticker(ticker).info or {}
            out = {
                'pe_ratio': info.get('trailingPE') or info.get('forwardPE'),
                'forward_pe': info.get('forwardPE'),
                'pb_ratio': info.get('priceToBook'),
                'debt_to_equity': info.get('debtToEquity'),
                'free_cash_flow': info.get('freeCashflow'),
                'trailing_eps': info.get('trailingEps'),
                'forward_eps': info.get('forwardEps'),
                'revenue_growth': info.get('revenueGrowth'),
                'earnings_growth': info.get('earningsGrowth'),
                'gross_margins': info.get('grossMargins'),
                'operating_margins': info.get('operatingMargins'),
                'return_on_equity': info.get('returnOnEquity'),
                'dividend_yield': info.get('dividendYield'),
            }
        except Exception:
            out = {}
    _FUND_CACHE[ticker] = out
    return out


def _fundamental_quality(f: Dict) -> Dict:
    """0-100 quality score from growth/margins/ROE/FCF/debt. Missing fields neutral."""
    score, parts = 50.0, []

    def _add(val, lo, hi, pts, label):
        nonlocal score
        if val is None:
            return
        try:
            v = float(val)
        except Exception:
            return
        frac = max(0.0, min(1.0, (v - lo) / (hi - lo))) if hi != lo else 0.5
        score += (frac - 0.5) * pts * 2
        parts.append(f"{label} {v:.0%}" if abs(v) < 2 else f"{label} {v:.1f}")

    _add(f.get('revenue_growth'), -0.10, 0.30, 6, 'revG')
    _add(f.get('earnings_growth'), -0.20, 0.40, 6, 'epsG')
    _add(f.get('gross_margins'), 0.10, 0.70, 4, 'GM')
    _add(f.get('return_on_equity'), -0.05, 0.35, 4, 'ROE')
    dte = f.get('debt_to_equity')
    if dte is not None:
        try:
            v = float(dte)
            score += max(-8.0, min(8.0, (1.0 - v) * 8))
            parts.append(f"D/E {v:.1f}")
        except Exception:
            pass
    fcf = f.get('free_cash_flow')
    if fcf is not None:
        try:
            score += 4.0 if float(fcf) > 0 else -4.0
            parts.append('FCF+' if float(fcf) > 0 else 'FCF-')
        except Exception:
            pass
    score = max(0.0, min(100.0, score))
    grade = 'A' if score >= 75 else 'B' if score >= 62 else 'C' if score >= 45 else 'D'
    return {'score': round(score, 0), 'grade': grade, 'parts': '; '.join(parts) or '—'}


def _valuation_percentile(ticker: str, f: Dict, sector: str, universe: pd.DataFrame) -> Dict:
    """
    Valuation cheapness 0-100 (100 = cheapest vs own 5y PE history if available,
    else vs sector median from screener P/E if present, else neutral 50).
    Uses cached profile P/E from screener rows when available.
    """
    pe = f.get('pe_ratio') or f.get('forward_pe')
    if pe is None:
        return {'score': None, 'label': '—', 'pe': None}
    try:
        pe = float(pe)
    except Exception:
        return {'score': None, 'label': '—', 'pe': None}

    # Sector-relative: compare against universe P/E distribution if column exists
    pe_col = next((c for c in ('pe_ratio', 'forward_pe', 'trailing_pe') if c in universe.columns), None)
    if pe_col and sector:
        sec = pd.to_numeric(universe.loc[universe.get('sector') == sector, pe_col], errors='coerce').dropna()
        sec = sec[(sec > 0) & (sec < 200)]
        if len(sec) >= 5:
            pct_cheap = float((sec >= pe).mean() * 100)  # higher = cheaper vs peers
            label = 'CHEAP' if pct_cheap >= 70 else 'FAIR' if pct_cheap >= 40 else 'EXPENSIVE'
            return {'score': round(pct_cheap, 0), 'label': label, 'pe': round(pe, 1)}
    # Absolute heuristic
    if pe <= 12:
        return {'score': 85, 'label': 'CHEAP', 'pe': round(pe, 1)}
    if pe <= 20:
        return {'score': 65, 'label': 'FAIR+', 'pe': round(pe, 1)}
    if pe <= 30:
        return {'score': 45, 'label': 'FAIR', 'pe': round(pe, 1)}
    return {'score': 25, 'label': 'EXPENSIVE', 'pe': round(pe, 1)}


def _sector_leadership(sector: str, universe: pd.DataFrame) -> Dict:
    """Rank the ticker's sector by mean RS / price_vs_sma50 within universe."""
    col = next((c for c in ('rs_slope', 'rs_rating', 'price_vs_sma50_pct') if c in universe.columns), None)
    if not col or not sector or sector == 'Unknown':
        return {'rank': None, 'pct': None, 'label': '—', 'n_sectors': 0}
    u = universe.copy()
    u['_v'] = pd.to_numeric(u[col], errors='coerce')
    means = u.groupby('sector')['_v'].mean().dropna().sort_values(ascending=False)
    if sector not in means.index or len(means) < 2:
        return {'rank': None, 'pct': None, 'label': '—', 'n_sectors': len(means)}
    rank = int(list(means.index).index(sector) + 1)
    # pct = share of sectors at-or-above this one (100 = strongest sector)
    pct = float((means >= means[sector]).mean() * 100)
    label = 'LEADER' if pct >= 67 else 'MID' if pct >= 34 else 'LAGGARD'
    return {'rank': rank, 'pct': round(pct, 0), 'label': label, 'n_sectors': len(means)}


@st.cache_data(ttl=3600, show_spinner=False)
def _revision_momentum(ticker: str) -> Dict:
    """Analyst upgrades/downgrades last 90d: net momentum + counts."""
    out = {'net': 0, 'up': 0, 'down': 0, 'label': '—'}
    if not YF_AVAILABLE:
        return out
    try:
        import yfinance as _yf
        df = _yf.Ticker(ticker).upgrades_downgrades
        if df is None or df.empty:
            return out
        cutoff = pd.Timestamp.now(tz=getattr(df.index, 'tz', None)) - pd.Timedelta(days=90)
        recent = df[df.index >= cutoff]
        txt = recent.astype(str).apply(lambda r: ' '.join(r).lower(), axis=1)
        out['up'] = int(txt.str.contains('upgrade|outperform|buy', na=False).sum())
        out['down'] = int(txt.str.contains('downgrade|underperform|sell', na=False).sum())
        out['net'] = out['up'] - out['down']
        out['label'] = 'POSITIVE' if out['net'] > 0 else 'NEGATIVE' if out['net'] < 0 else 'FLAT'
    except Exception:
        pass
    return out


def _true_correlation_gate(new_ticker: str, portfolio: pd.DataFrame,
                           returns: Optional[pd.DataFrame], max_corr_limit: float) -> Dict:
    """True pairwise correlation of candidate vs each holding."""
    out = {'ok': True, 'reason': '', 'max_corr': None, 'avg_corr': None, 'worst': ''}
    if new_ticker in portfolio['ticker'].values:
        return {'ok': False, 'reason': f'Already hold {new_ticker}', 'max_corr': 1.0,
                'avg_corr': 1.0, 'worst': new_ticker}
    if returns is None or new_ticker not in returns.columns:
        return out  # unknown -> pass, shown as —
    holdings = [t for t in portfolio['ticker'] if t in returns.columns and t != new_ticker]
    if not holdings:
        return out
    sub = returns[[new_ticker] + holdings].dropna()
    if len(sub) < 30:
        return out
    corrs = sub.corr()[new_ticker].drop(new_ticker).dropna()
    if corrs.empty:
        return out
    out['max_corr'] = round(float(corrs.abs().max()), 2)
    out['avg_corr'] = round(float(corrs.abs().mean()), 2)
    out['worst'] = str(corrs.abs().idxmax())
    if out['max_corr'] >= max_corr_limit:
        out['ok'] = False
        out['reason'] = f"Corr {out['worst']} {out['max_corr']:.2f} ≥ {max_corr_limit:.2f} limit"
    return out


# ---------------------------------------------------------------------------
# Router export (called from dashboard as render_trusted_signals_tab(df, T))
# ---------------------------------------------------------------------------
def render_trusted_signals_tab(main_df: pd.DataFrame = None, T: Optional[Dict] = None):
    # Handle both DataFrame and dict (from session_state)
    if main_df is None:
        st.error("No screener data available.")
        return
    if isinstance(main_df, dict):
        # Check if dict contains scalar values (single row) vs lists/arrays
        if main_df and all(not isinstance(v, (list, tuple, np.ndarray, pd.Series)) for v in main_df.values()):
            main_df = pd.DataFrame([main_df])  # wrap in list for single row
        else:
            main_df = pd.DataFrame(main_df)
    if main_df.empty:
        st.error("No screener data available.")
        return

    # Normalize signal column: accept both bracketed [GREEN] BUY (screener df)
    # and emoji 🟢 BUY / 🔴 SELL (legacy) so the module works with either source.
    if 'signal' in main_df.columns:
        def _norm_sig(s):
            t = str(s).upper()
            if 'BUY' in t and 'SELL' not in t:
                return '🟢 BUY'
            if 'SELL' in t and 'BUY' not in t:
                return '🔴 SELL'
            if 'HOLD' in t or 'YELLOW' in t or 'NONE' in t or t == 'NAN':
                return '🟡 HOLD'
            return str(s)
        main_df = main_df.copy()
        main_df['signal'] = main_df['signal'].apply(_norm_sig)

    # --- Inputs ---
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        equity = st.number_input("Account Equity ($)", min_value=1000.0, value=100_000.0,
                                 step=1000.0, format="%.0f", key="ts_equity")
    with c2:
        atr_mult = st.slider("ATR Multiplier (stop = entry - N×ATR)", 1.0, 3.0, 2.0, 0.1, key="ts_atr_mult")
    with c3:
        min_strategy_trades = st.number_input("Min trades for strategy trust", 1, 50, 5, 1, key="ts_min_trades")
    with c4:
        show_rejected = st.checkbox("Show rejected (debug)", False, key="ts_show_rej")

    # --- Phase 1 quality controls ---
    q1, q2, q3, q4 = st.columns(4)
    with q1:
        min_grade = st.selectbox("Min setup grade", ["A", "B", "C", "D (any)"], index=3, key="ts_min_grade_ph1")
    with q2:
        earn_window = st.slider("Earnings veto window (days, BUY only)", 0, 21, 5, 1, key="ts_earn_window")
    with q3:
        max_corr_limit = st.slider("Max corr vs holdings", 0.5, 0.95, 0.80, 0.05, key="ts_corr_limit")
    with q4:
        min_adv = st.number_input("Min avg $ volume ($M)", min_value=0, value=5, step=1, key="ts_min_adv") * 1_000_000

    # Phase 2 soft gates (display + optional veto)
    p1, p2, p3, p4 = st.columns(4)
    with p1:
        min_fund_q = st.slider("Min fundamental quality (0=off)", 0, 100, 0, 5, key="ts_min_fundq")
    with p2:
        veto_laggard = st.checkbox("Veto laggard sectors", False, key="ts_veto_laggard")
    with p3:
        veto_expensive = st.checkbox("Veto EXPENSIVE valuation", False, key="ts_veto_expensive")
    with p4:
        veto_neg_rev = st.checkbox("Veto negative revisions", False, key="ts_veto_negrev")

    # --- Load all filter data ---
    with st.spinner("Loading filters…"):
        regime_data = _get_current_regime()
        current_regime = regime_data["regime"]
        regime_params = DEFAULT_REGIME_PARAMS[current_regime]
        risk_pct = regime_params["risk_pct"]
        regime_mult = regime_params["budget_mult"]

        strategy_perf = _load_strategy_performance()
        portfolio = _get_portfolio_positions(main_df)

    # Phase 1: holdings returns shared by correlation gate + portfolio risk
    _port_tickers = tuple(portfolio['ticker'].tolist()) if not portfolio.empty else ()
    holdings_returns = _fetch_holdings_returns(_port_tickers) if _port_tickers else None
    _port_weights = pd.Series(dtype=float)
    if not portfolio.empty and 'market_value' in portfolio.columns:
        _port_weights = portfolio.set_index('ticker')['market_value']
    base_risk = _portfolio_risk_metrics(holdings_returns, _port_weights) if holdings_returns is not None else {'ann_vol': None, 'var95': None}

    # --- Regime banner ---
    rc = _regime_color(current_regime, T)
    st.markdown(f"""
    <div style="display:flex;align-items:center;gap:1rem;padding:0.75rem 1rem;
                background:{rc}15;border:1px solid {rc};border-radius:6px;margin-bottom:1rem;">
        <span style="font-size:1.25rem;font-weight:700;color:{rc};">{current_regime}</span>
        <span style="color:{T['text']};">Score: {regime_data['score']} | Risk/trade: {risk_pct}% | Budget mult: {regime_mult:.2f}x</span>
        <span style="margin-left:auto;color:{T['text']};font-size:0.8rem;">Source: {regime_data['source']}</span>
    </div>
    """, unsafe_allow_html=True)

    # --- Filter signals ---
    signal_col = None
    for col in ['signal', 'Signal', 'SIGNAL', 'buy_sell_signal', 'action']:
        if col in main_df.columns:
            signal_col = col
            break

    if signal_col is None:
        st.warning("No signal column found in data. Available columns: " + ", ".join(main_df.columns.tolist()[:20]))
        return

    signals = main_df[main_df[signal_col].isin(['🟢 BUY', '🔴 SELL'])].copy()
    if signals.empty:
        st.info("No BUY/SELL signals in current scan.")
        return

    # Process each signal
    results = []
    for _, row in signals.iterrows():
        ticker = row['ticker']
        signal = row['signal']
        phase = row.get('phase', '?')
        reason = row.get('top_reason', row.get('name', 'Unknown'))
        strat_key = f"P{phase}: {reason}"

        # 1. Strategy Attribution gate
        strat = strategy_perf.get(strat_key, {})
        strat_ok = strat.get('recommend', False) or strat.get('trades', 0) < min_strategy_trades
        strat_action = strat.get('action', '⏳ NO DATA')
        strat_trades = strat.get('trades', 0)

        # 2. Get entry/stop via ATR
        mkt = _fetch_atr_price(ticker)
        entry = mkt['price']
        atr = mkt['atr']
        stop = entry - atr_mult * atr
        if stop <= 0:
            stop = entry * 0.92  # fallback 8% stop

        # 3. Position size
        size = _calculate_position_size(equity, entry, stop, risk_pct, regime_mult)
        shares = size['shares']
        position_value = size['position_value']
        risk_dollars = size['risk_dollars']

        # 4. Concentration gates
        sector = row.get('sector', 'Unknown')
        industry = row.get('industry', sector)
        conc = _check_concentration_gates(portfolio, ticker, shares, entry, sector, industry)

        # 5. Correlation gate — true pairwise vs holdings (fetches candidate returns)
        cand_rets = None
        if signal == '🟢 BUY' and not portfolio.empty:
            cand_rets = _fetch_holdings_returns((ticker,) + _port_tickers)
        corr = _true_correlation_gate(ticker, portfolio, cand_rets, max_corr_limit)

        # 5b. Setup quality grade (A-D) + hard vetoes
        g = _grade_setup(row, main_df)
        grade = g['grade']
        grade_rank = {'A': 0, 'B': 1, 'C': 2, 'D': 3}
        min_rank = {'A': 0, 'B': 1, 'C': 2, 'D (any)': 3}.get(min_grade, 3)
        vetoes = []
        if grade_rank[grade] > min_rank:
            vetoes.append(f"Grade {grade} < min {min_grade} ({g['points']} pts)")
        ext = g.get('extension_pct')
        if signal == '🟢 BUY' and ext is not None and ext > 20:
            vetoes.append(f"Extended {ext:+.1f}% vs SMA50 (>20% chase veto)")
        earn_days = _next_earnings_days(ticker) if signal == '🟢 BUY' else None
        if signal == '🟢 BUY' and earn_days is not None and earn_days <= earn_window:
            vetoes.append(f"Earnings in {earn_days}d (≤{earn_window}d veto)")
        # Liquidity: average dollar volume from screener volume × price
        try:
            _vol = float(row.get('volume')) if pd.notna(row.get('volume')) else None
        except Exception:
            _vol = None
        adv = (_vol * entry) if (_vol and entry) else None
        if signal == '🟢 BUY' and adv is not None and adv < min_adv:
            vetoes.append(f"Illiquid: ${adv/1e6:.0f}M < ${min_adv/1e6:.0f}M min $ volume")

        # 5c. Portfolio risk impact (BUY only): before → after this position
        after_vol = after_var = None
        if signal == '🟢 BUY' and cand_rets is not None and position_value > 0:
            tot = float(portfolio['market_value'].sum()) if not portfolio.empty else 0.0
            w_after = _port_weights.copy()
            w_after[ticker] = w_after.get(ticker, 0.0) + position_value
            # renormalise over old equity + new position
            scale = tot / (tot + position_value) if (tot + position_value) > 0 else 1.0
            w_after = w_after.copy()
            for _t in list(w_after.index):
                if _t != ticker:
                    w_after[_t] = w_after[_t] * scale
            after = _portfolio_risk_metrics(cand_rets, w_after)
            after_vol, after_var = after.get('ann_vol'), after.get('var95')

        # 5d. Phase 2: fundamentals, valuation, sector leadership, revisions (BUY-scored)
        _fund = _fetch_fundamentals(ticker) if signal == '🟢 BUY' else {}
        _fq = _fundamental_quality(_fund) if signal == '🟢 BUY' else {'score': None, 'grade': '—', 'parts': '—'}
        _val = _valuation_percentile(ticker, _fund, sector, main_df) if signal == '🟢 BUY' else {'score': None, 'label': '—', 'pe': None}
        _lead = _sector_leadership(sector, main_df)
        _rev = _revision_momentum(ticker) if signal == '🟢 BUY' else {'net': 0, 'label': '—', 'up': 0, 'down': 0}
        if signal == '🟢 BUY':
            if min_fund_q > 0 and _fq['score'] is not None and _fq['score'] < min_fund_q:
                vetoes.append(f"Weak fundamentals {_fq['grade']} ({_fq['score']:.0f} < {min_fund_q})")
            if veto_laggard and _lead['label'] == 'LAGGARD':
                vetoes.append(f"Laggard sector {_lead['label']} (rank {_lead['rank']}/{_lead['n_sectors']})")
            if veto_expensive and _val['label'] == 'EXPENSIVE':
                vetoes.append(f"Expensive valuation P/E {_val['pe']} (pct {_val['score']})")
            if veto_neg_rev and _rev['label'] == 'NEGATIVE':
                vetoes.append(f"Negative estimate revisions (net {_rev['net']:+d})")

        # Execution plan (long-side maths; mirrored for SELL in display via sign)
        risk_ps = max(entry - stop, 0.0)
        t1, t2, t3 = entry + risk_ps, entry + 2 * risk_ps, entry + 3 * risk_ps

        # Overall decision
        all_ok = strat_ok and conc['ok'] and corr['ok'] and shares > 0 and not vetoes
        decision = "✅ TRUSTED" if all_ok else "❌ REJECTED"
        reject_reasons = []
        if not strat_ok:
            reject_reasons.append(f"Strategy: {strat_action} ({strat_trades} trades)")
        if not conc['ok']:
            reject_reasons.extend(conc['breaches'])
        if not corr['ok']:
            reject_reasons.append(corr['reason'])
        reject_reasons.extend(vetoes)
        if shares == 0:
            reject_reasons.append("Position size = 0")

        results.append({
            'Decision': decision,
            'Verdict': ("🚀 Strong Setup" if all_ok and g['points']>=5 else "✅ Entry Plan Valid" if all_ok else "🛑 Vetoed: " + (reject_reasons[0] if reject_reasons else "Unknown")),
            'Signal': signal,
            'Ticker': ticker,
            'Phase': phase,
            'Setup': reason,
            'Strategy Action': strat_action,
            'Strat Trades': strat_trades,
            'Entry': round(entry, 2),
            'Stop': round(stop, 2),
            'ATR': round(atr, 2),
            'Shares': shares,
            'Pos Value': round(position_value, 0),
            'Risk $': round(risk_dollars, 0),
            'Risk %': round(risk_dollars/equity*100, 2) if equity else 0,
            'Sector': sector,
            'Sector Wt': f"{conc.get('sector_weight', 0):.1%}",
            'Industry': industry,
            'Ind Wt': f"{conc.get('industry_weight', 0):.1%}",
            'Grade': f"{grade} ({g['points']})",
            'Grade Why': g['reasons'],
            'Max Corr': (f"{corr['max_corr']:.2f} ({corr['worst']})" if corr.get('max_corr') is not None else '—'),
            'Avg Corr': (f"{corr['avg_corr']:.2f}" if corr.get('avg_corr') is not None else '—'),
            'Earn In (d)': (earn_days if earn_days is not None else '—'),
            'Ext %': (f"{ext:+.1f}%" if ext is not None else '—'),
            'ADV $M': (f"{adv/1e6:.0f}" if adv else '—'),
            'Port Vol Δ': (f"{base_risk.get('ann_vol')}→{after_vol}%" if (base_risk.get('ann_vol') is not None and after_vol is not None) else '—'),
            'Port VaR Δ': (f"{base_risk.get('var95')}→{after_var}%" if (base_risk.get('var95') is not None and after_var is not None) else '—'),
            '1R Target': round(t1, 2),
            '2R Target': round(t2, 2),
            '3R Target': round(t3, 2),
            'Fund Grade': (f"{_fq['grade']} ({_fq['score']:.0f})" if _fq['score'] is not None else '—'),
            'Fund Why': _fq.get('parts', '—'),
            'Valuation': (f"{_val['label']} P/E {_val['pe']}" if _val.get('pe') is not None else '—'),
            'Sector Rank': (f"#{_lead['rank']}/{_lead['n_sectors']} {_lead['label']}" if _lead.get('rank') else '—'),
            'Revisions': (f"{_rev['label']} ({_rev.get('net', 0):+d})" if signal == '🟢 BUY' else '—'),
            'Reject Reasons': '; '.join(reject_reasons) if reject_reasons else '—',
        })

    results_df = pd.DataFrame(results)

    # --- Summary metrics ---
    trusted = results_df[results_df['Decision'] == '✅ TRUSTED']
    rejected = results_df[results_df['Decision'] == '❌ REJECTED']
    buys = results_df[results_df['Signal'] == '🟢 BUY']
    sells = results_df[results_df['Signal'] == '🔴 SELL']

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Total Signals", len(results_df))
    m2.metric("✅ Trusted BUYs", len(trusted[trusted['Signal'] == '🟢 BUY']))
    m3.metric("✅ Trusted SELLs", len(trusted[trusted['Signal'] == '🔴 SELL']))
    m4.metric("❌ Rejected", len(rejected))
    m5.metric("Regime", current_regime)

    # --- Trusted Signals Table ---
    st.markdown("### 🎯 Trusted Signals (Ready to Trade)")
    if not trusted.empty:
        display = trusted.copy()
        # Color by signal
        def _sig_color(v):
            if v == '🟢 BUY': return f'color:{T["green"]};font-weight:700'
            if v == '🔴 SELL': return f'color:{T["red"]};font-weight:700'
            return ''
        def _dec_color(v):
            if v == '✅ TRUSTED': return f'background:{T["green"]}2e;color:{T["green"]};font-weight:700'
            return ''

        def _grade_color(v):
            g = str(v)[:1]
            if g == 'A': return f'background:{T["green"]}2e;color:{T["green"]};font-weight:800'
            if g == 'B': return f'color:{T["blue"]};font-weight:700'
            if g == 'C': return f'color:{T["yellow"]};font-weight:700'
            if g == 'D': return f'background:{T["red"]}2e;color:{T["red"]};font-weight:700'
            return ''

        st.dataframe(display.style.map(_sig_color, subset=['Signal'])
                                .map(_dec_color, subset=['Decision'])
                                .map(_grade_color, subset=['Grade']),
                     use_container_width=True, hide_index=True,
                     column_config={
                         'Verdict': st.column_config.TextColumn('Verdict', width='medium'),
                         'Ticker': st.column_config.TextColumn('Ticker', width='small'),
                         'Setup': st.column_config.TextColumn('Setup', width='medium'),
                         'Strategy Action': st.column_config.TextColumn('Strategy', width='small'),
                         'Entry': st.column_config.NumberColumn('Entry', format='$%.2f'),
                         'Stop': st.column_config.NumberColumn('Stop', format='$%.2f'),
                         'Shares': st.column_config.NumberColumn('Shares', format='%,d'),
                         'Pos Value': st.column_config.NumberColumn('Position $', format='$%,.0f'),
                         'Risk $': st.column_config.NumberColumn('Risk $', format='$%,.0f'),
                         'Sector Wt': st.column_config.TextColumn('Sec %', width='small'),
                         'Ind Wt': st.column_config.TextColumn('Ind %', width='small'),
                     })

        # --- One-Click Broker Execution ---
        st.markdown("### 🚀 One-Click Broker Execution (Alpaca)")
        st.caption("Select a trusted signal below to instantly submit a market order with its exact share count.")

        trusted_tickers = trusted['Ticker'].tolist()
        if trusted_tickers:
            col_ex1, col_ex2, col_ex3 = st.columns([2, 1, 1])
            with col_ex1:
                exec_ticker = st.selectbox("Select Ticker to Execute", trusted_tickers, key="ts_exec_ticker")
            with col_ex2:
                # Get shares for selected ticker
                row_data = trusted[trusted['Ticker'] == exec_ticker].iloc[0]
                exec_shares = int(row_data['Shares'])
                exec_side = "BUY" if row_data['Signal'] == '🟢 BUY' else "SELL"
                st.write(f"**Action:** {exec_side} {exec_shares:,} shares of {exec_ticker}")
            with col_ex3:
                if st.button("🚀 Execute via Alpaca", type="primary", key="ts_exec_btn", use_container_width=True):
                    try:
                        from nandamuri_shared.execution.alpaca_broker import AlpacaBroker
                        broker = AlpacaBroker()
                        if not broker.client:
                            st.error("Alpaca broker not configured. Add ALPACA_API_KEY and ALPACA_SECRET_KEY to your environment.")
                        else:
                            res = broker.place_order(exec_ticker, exec_shares, exec_side)
                            if res:
                                st.success(f"Successfully placed {exec_side} order for {exec_shares} shares of {exec_ticker}!")
                            else:
                                st.error("Order submission failed. Check logs.")
                    except Exception as e:
                        st.error(f"Execution error: {e}")
    else:
        st.warning("No trusted signals in current scan. Check rejected reasons below.")

    # --- Rejected (debug) ---
    if show_rejected and not rejected.empty:
        st.markdown("### 🔍 Rejected Signals (Debug)")
        st.dataframe(rejected[['Signal', 'Ticker', 'Setup', 'Grade', 'Max Corr', 'Earn In (d)', 'Strategy Action', 'Reject Reasons']],
                     use_container_width=True, hide_index=True)

    # --- Grade breakdown explainer ---
    with st.expander("📐 How grades & vetoes work", expanded=False):
        st.caption(
            "**Grade (A-D):** points from trend/extension vs SMA50 (±2), RS percentile "
            "within universe (±2), volume ratio (+1.5 strong / -1 dry), screener score (+1.5). "
            "A ≥5, B ≥3, C ≥1, D <1. "
            "**Hard vetoes (BUY):** grade below your minimum, >20% extended vs SMA50, "
            "earnings inside your window, or dollar volume below your minimum. "
            "**Correlation:** true pairwise correlation of the candidate vs each holding "
            "(professional provider returns); veto when max |corr| ≥ your limit. "
            "**Portfolio Δ:** annualised volatility and 95% 1-day VaR before → after adding the position. "
            "**Phase 2:** Fundamental grade from revenue/EPS growth, margins, ROE, FCF, D/E "
            "(shared fetcher: Yahoo→Polygon→FMP). Valuation percentile vs sector P/E distribution "
            "when available, else absolute P/E bands. Sector rank by mean RS within your universe. "
            "Revisions = net upgrades-downgrades last 90 days. Phase 2 gates are OFF by default — "
            "enable the vetoes/minimums you want; scores always display."
        )

    # --- Portfolio Impact Preview ---
    if not trusted.empty:
        st.markdown("### 📊 Portfolio Impact (If All Trusted BUYs Executed)")
        new_positions = portfolio.copy()
        for _, row in trusted[trusted['Signal'] == '🟢 BUY'].iterrows():
            new_row = pd.DataFrame([{
                'ticker': row['Ticker'],
                'market_value': row['Pos Value'],
                'sector': row['Sector'],
                'industry': row['Industry'],
            }])
            new_positions = pd.concat([new_positions, new_row], ignore_index=True)

        total_val = new_positions['market_value'].sum()
        sector_wts = new_positions.groupby('sector')['market_value'].sum() / total_val * 100
        industry_wts = new_positions.groupby('industry')['market_value'].sum() / total_val * 100

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Sector Allocation After**")
            sec_df = pd.DataFrame({'Sector': sector_wts.index, 'Weight %': sector_wts.values.round(1)})
            sec_df = sec_df.sort_values('Weight %', ascending=False)
            st.dataframe(sec_df, use_container_width=True, hide_index=True)
        with c2:
            st.markdown("**Top 10 Industry Allocation After**")
            ind_df = pd.DataFrame({'Industry': industry_wts.index, 'Weight %': industry_wts.values.round(1)})
            ind_df = ind_df.sort_values('Weight %', ascending=False).head(10)
            st.dataframe(ind_df, use_container_width=True, hide_index=True)

    # --- Export ---
    st.markdown("---")
    c1, c2 = st.columns(2)
    with c1:
        csv = trusted.to_csv(index=False)
        st.download_button("📥 Download Trusted Signals (CSV)", csv,
                           f"trusted_signals_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
                           "text/csv", use_container_width=True)
    with c2:
        if st.button("🔄 Refresh All Data", use_container_width=True, key="ts_refresh"):
            st.cache_data.clear()
            st.rerun()


# Router export - dashboard calls render_trusted_signals_tab(df, T) with 2 args
# BUT sometimes args get swapped (T, df). Detect which is which.
def render_trusted_signals_tab_router(*args, **kwargs):
    main_df = None
    T = None

    if len(args) == 3:
        # render_tab(page, df, T)
        _, main_df, T = args
    elif len(args) == 2:
        # render_tab(df, T) OR render_tab(T, df) - detect by content
        a, b = args
        if isinstance(a, dict) and 'bg' in a and 'green' in a:
            # a is theme dict, b is dataframe
            T, main_df = a, b
        elif isinstance(b, dict) and 'bg' in b and 'green' in b:
            # b is theme dict, a is dataframe
            main_df, T = a, b
        elif isinstance(a, pd.DataFrame):
            main_df, T = a, b
        else:
            main_df, T = a, b
    else:
        main_df = kwargs.get('main_df')
        T = kwargs.get('T')

    render_trusted_signals_tab(main_df, T)
