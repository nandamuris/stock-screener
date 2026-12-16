"""
Lazy-loaded data fetchers - only imported when needed.
Move @st.cache_data functions here to avoid loading on startup.
"""
import streamlit as st
import pandas as pd
import yfinance as yf
import numpy as np
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

# ============================================================
# PRE-MARKET / AFTER-HOURS
# ============================================================
@st.cache_data(ttl=60, show_spinner="Fetching pre-market data...")
def fetch_premarket_data(tickers: List[str]) -> pd.DataFrame:
    results = []
    for tk in tickers:
        try:
            ticker = yf.Ticker(tk)
            hist = ticker.history(period="1d", interval="1m", prepost=True)
            if hist.empty:
                continue
            hist.index = hist.index.tz_convert('US/Eastern') if hist.index.tz else hist.index.tz_localize('US/Eastern')
            now = datetime.now().astimezone()
            today_open = now.replace(hour=9, minute=30, second=0, microsecond=0)
            today_close = now.replace(hour=16, minute=0, second=0, microsecond=0)
            pre_market = hist[(hist.index < today_open) & (hist.index.date() == now.date())]
            regular = hist[(hist.index >= today_open) & (hist.index <= today_close)]
            after_hours = hist[(hist.index > today_close) & (hist.index.date() == now.date())]
            prev_close = ticker.info.get('previousClose', None)
            if prev_close is None and not regular.empty:
                prev_close = regular['Close'].iloc[0]
            curr_price = hist['Close'].iloc[-1]
            gap_pct = 0
            if prev_close and prev_close > 0:
                gap_pct = ((curr_price - prev_close) / prev_close) * 100
            pm_vol = pre_market['Volume'].sum() if not pre_market.empty else 0
            reg_vol = regular['Volume'].sum() if not regular.empty else 0
            hist_20d = ticker.history(period="20d", interval="1d")
            avg_20d_vol = hist_20d['Volume'].mean() if not hist_20d.empty else 1
            rvol = (reg_vol / avg_20d_vol) if avg_20d_vol > 0 else 0
            pm_high = pre_market['High'].max() if not pre_market.empty else None
            pm_low = pre_market['Low'].min() if not pre_market.empty else None
            results.append({
                'ticker': tk, 'price': curr_price, 'prev_close': prev_close,
                'gap_pct': gap_pct, 'pm_volume': pm_vol, 'reg_volume': reg_vol,
                'rvol': rvol, 'pm_high': pm_high, 'pm_low': pm_low,
                'pm_change': ((pm_high - prev_close) / prev_close * 100) if pm_high and prev_close else 0,
            })
        except:
            pass
    return pd.DataFrame(results)


# ============================================================
# VWAP BANDS & PIVOT POINTS
# ============================================================
def calculate_vwap_bands(hist: pd.DataFrame, periods: int = 20) -> Optional[Dict]:
    if hist.empty or len(hist) < 2:
        return None
    typical = (hist['High'] + hist['Low'] + hist['Close']) / 3
    vwap = (typical * hist['Volume']).cumsum() / hist['Volume'].cumsum()
    rolling_std = (hist['Close'] - vwap).rolling(periods).std()
    return {
        'vwap': vwap, 'upper_1': vwap + rolling_std, 'lower_1': vwap - rolling_std,
        'upper_2': vwap + 2 * rolling_std, 'lower_2': vwap - 2 * rolling_std,
    }

def calculate_pivot_points(high: float, low: float, close: float) -> Dict:
    pp = (high + low + close) / 3
    return {'PP': pp, 'R1': 2 * pp - low, 'R2': pp + (high - low),
            'R3': high + 2 * (pp - low), 'S1': 2 * pp - high,
            'S2': pp - (high - low), 'S3': low - 2 * (high - pp)}


# ============================================================
# CORRELATION MATRIX
# ============================================================
@st.cache_data(ttl=3600)
def calculate_correlation_matrix(tickers: List[str], period: str = "6mo") -> Optional[pd.DataFrame]:
    if len(tickers) < 2:
        return None
    try:
        data = yf.download(tickers, period=period, interval="1d", progress=False, auto_adjust=True, threads=True)
        if data.empty: return None
        if isinstance(data.columns, pd.MultiIndex): data.columns = data.columns.get_level_values(0)
        if len(tickers) == 1:
            returns = data['Close'].pct_change().dropna()
            return pd.DataFrame({tickers[0]: [1.0]}, index=[tickers[0]])
        returns = data['Close'].pct_change().dropna()
        if returns.empty: return None
        return returns.corr()
    except:
        return None


# ============================================================
# EARNINGS CALENDAR
# ============================================================
@st.cache_data(ttl=3600, show_spinner="Fetching earnings calendar...")
def fetch_earnings_calendar(days_ahead: int = 30, tickers: Optional[List[str]] = None) -> pd.DataFrame:
    if tickers is None:
        return pd.DataFrame()
    tickers = tickers[:200]
    results = []
    for tk in tickers:
        try:
            ticker = yf.Ticker(tk)
            info = ticker.info
            earnings_date = info.get('earningsDate')
            if not earnings_date: continue
            if isinstance(earnings_date, list): earnings_date = earnings_date[0]
            if hasattr(earnings_date, 'strftime'):
                earn_date = earnings_date
            else:
                try: earn_date = pd.Timestamp(earnings_date)
                except: continue
            days_until = (earn_date - pd.Timestamp.now()).days
            if days_until < 0 or days_until > days_ahead: continue
            eps_estimate = info.get('epsEstimateCurrentYear') or info.get('epsForward')
            revenue_estimate = info.get('revenueEstimateCurrentYear')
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
                'ticker': tk, 'earnings_date': earn_date.strftime('%Y-%m-%d'),
                'days_until': days_until, 'eps_estimate': eps_estimate,
                'revenue_estimate': revenue_estimate, 'avg_surprise_pct': avg_surprise,
                'surprise_consistency': surprise_consistency, 'num_surprises': len(surprises),
            })
        except:
            pass
    cols = ['ticker', 'earnings_date', 'days_until', 'eps_estimate', 'revenue_estimate',
            'avg_surprise_pct', 'surprise_consistency', 'num_surprises']
    return pd.DataFrame(results, columns=cols) if results else pd.DataFrame(columns=cols)


# ============================================================
# PRICE DATA (used by Execution Engine)
# ============================================================
@st.cache_data(ttl=300, show_spinner="Fetching price data...")
def fetch_price_data_cached(ticker: str, period: str = "3mo", interval: str = "1d") -> Optional[pd.DataFrame]:
    """Fetch price data for a ticker with caching."""
    try:
        hist = yf.download(ticker, period=period, interval=interval, progress=False, auto_adjust=True)
        if hist.empty:
            return None
        if isinstance(hist.columns, pd.MultiIndex):
            hist.columns = hist.columns.get_level_values(0)
        return hist
    except:
        return None


# ============================================================
# MARKET REGIME
# ============================================================
@st.cache_data(ttl=300, show_spinner="Analyzing market regime...")
def analyze_market_regime(df: pd.DataFrame) -> Dict:
    regime_data = {}
    try:
        vix = yf.Ticker('^VIX').info
        vix9d = yf.Ticker('^VIX9D').info
        vix3m = yf.Ticker('^VIX3M').info
        vix_spot = vix.get('regularMarketPrice', 0)
        vix_9d = vix9d.get('regularMarketPrice', 0) if vix9d else 0
        vix_3m = vix3m.get('regularMarketPrice', 0) if vix3m else 0
        term_structure = "Contango" if vix_3m > vix_spot else "Backwardation"
        vix_premium = vix_3m - vix_spot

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

        adv = int((df['price_vs_sma50_pct'] > 0).sum())
        dec = len(df) - adv
        breadth_pct = adv / (adv + dec) * 100 if (adv + dec) > 0 else 50
        nh = int((df['distance_from_high_pct'] > -2).sum())
        nl = int((df['distance_from_low_pct'] < 2).sum())

        try:
            pcr = yf.Ticker('^PCALL').info
            put_call_ratio = pcr.get('regularMarketPrice', 0.7)
        except:
            put_call_ratio = 0.7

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
            'regime': regime, 'score': score, 'vix_spot': vix_spot, 'vix_9d': vix_9d, 'vix_3m': vix_3m,
            'vix_term_structure': term_structure, 'vix_premium': vix_premium,
            'spy_trend': spy_trend, 'spy_above_50': spy_above_50, 'spy_above_200': spy_above_200,
            'breadth_pct': breadth_pct, 'advancing': adv, 'declining': dec,
            'new_highs': nh, 'new_lows': nl, 'put_call_ratio': put_call_ratio,
            'yield_10y': yield_10y, 'yield_2y': yield_2y, 'yield_spread': yield_spread,
            'yield_curve': yield_curve,
        }
    except Exception as e:
        regime_data = {'error': str(e)}
    return regime_data


# ============================================================
# ANALYST DATA
# ============================================================
@st.cache_data(ttl=3600, show_spinner="Fetching analyst data...")
def fetch_analyst_data(tickers: List[str]) -> pd.DataFrame:
    results = []
    for tk in tickers:
        try:
            ticker = yf.Ticker(tk)
            info = ticker.info
            target_mean = info.get('targetMeanPrice')
            target_median = info.get('targetMedianPrice')
            target_high = info.get('targetHighPrice')
            target_low = info.get('targetLowPrice')
            num_analysts = info.get('numberOfAnalystOpinions')
            eps_current = info.get('epsCurrentYear')
            eps_next = info.get('epsNextYear')
            eps_forward = info.get('forwardEps')
            eps_trailing = info.get('trailingEps')
            rev_current = info.get('revenueEstimates', {}).get('current') if info.get('revenueEstimates') else None
            rev_next = info.get('revenueEstimates', {}).get('next') if info.get('revenueEstimates') else None
            rec = info.get('recommendationMean')
            rec_key = {1: "Strong Buy", 1.5: "Buy", 2: "Buy", 2.5: "Hold", 3: "Hold", 3.5: "Sell", 4: "Sell", 4.5: "Strong Sell", 5: "Strong Sell"}
            recommendation = rec_key.get(round(rec * 2) / 2 if rec else None, "N/A")
            short_pct = info.get('shortPercentOfFloat', 0) * 100 if info.get('shortPercentOfFloat') else 0
            short_ratio = info.get('shortRatio')
            shares_short = info.get('sharesShort')
            shares_short_prev = info.get('sharesShortPriorMonth')
            short_change_pct = ((shares_short - shares_short_prev) / shares_short_prev * 100) if shares_short and shares_short_prev else 0
            inst_pct = info.get('heldPercentInstitutions', 0) * 100 if info.get('heldPercentInstitutions') else 0
            insider_pct = info.get('heldPercentInsiders', 0) * 100 if info.get('heldPercentInsiders') else 0
            earnings_date = info.get('earningsDate')
            if isinstance(earnings_date, list) and earnings_date:
                earnings_date = earnings_date[0]
                if hasattr(earnings_date, 'strftime'):
                    earnings_date = earnings_date.strftime('%Y-%m-%d')
            results.append({
                'ticker': tk, 'target_mean': target_mean, 'target_median': target_median,
                'target_high': target_high, 'target_low': target_low, 'num_analysts': num_analysts,
                'eps_current': eps_current, 'eps_next': eps_next, 'eps_forward': eps_forward,
                'eps_trailing': eps_trailing, 'rev_current': rev_current, 'rev_next': rev_next,
                'recommendation': recommendation, 'rec_mean': rec, 'short_pct': short_pct,
                'short_ratio': short_ratio, 'shares_short': shares_short,
                'short_change_pct': short_change_pct, 'inst_pct': inst_pct,
                'insider_pct': insider_pct, 'earnings_date': earnings_date,
            })
        except:
            pass
    return pd.DataFrame(results)


# ============================================================
# SEASONALITY
# ============================================================
@st.cache_data(ttl=86400, show_spinner="Computing seasonality...")
def compute_seasonality(ticker: str, years: int = 10) -> Optional[Dict]:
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
# SECTOR ETF PERFORMANCE
# ============================================================
SECTOR_ETFS = {
    'Technology': 'XLK', 'Financial': 'XLF', 'Healthcare': 'XLV',
    'Consumer Discretionary': 'XLY', 'Consumer Staples': 'XLP',
    'Energy': 'XLE', 'Industrial': 'XLI', 'Materials': 'XLB',
    'Utilities': 'XLU', 'Real Estate': 'XLRE', 'Communication': 'XLC'
}

TIP_ETFS = {
    'iShares TIPS Bond': 'TIP', 'Schwab US TIPS ETF': 'SCHP',
    'Vanguard ST Infl-Prot': 'VTIP', 'PIMCO 1-5yr TIPS': 'STPZ',
    'iShares 0-5yr TIPS': 'STIP', 'SPDR Bloomberg TIPS': 'SPIP',
}

MACRO_ETFS = {
    'S&P 500': 'SPY', 'NASDAQ 100': 'QQQ', 'Russell 2000': 'IWM',
    'Long-Term Treasury': 'TLT', '7-10yr Treasury': 'IEF',
    '1-3yr Treasury': 'SHY', 'High Yield Corp': 'HYG',
    'Investment Grade Corp': 'LQD', 'Emerging Markets': 'EEM',
    'Developed Intl': 'EFA', 'Gold': 'GLD', 'Silver': 'SLV',
    'Oil': 'USO', 'Dollar Index': 'UUP', 'Volatility (VIX)': 'VXX',
}

DIVIDEND_ETFS = {
    'SCHD': {'ticker': 'SCHD', 'name': 'Schwab US Dividend Equity', 'category': 'Dividend Growth'},
    'VYM': {'ticker': 'VYM', 'name': 'Vanguard High Dividend Yield', 'category': 'High Yield'},
    'DVY': {'ticker': 'DVY', 'name': 'iShares Select Dividend', 'category': 'High Yield'},
    'SDY': {'ticker': 'SDY', 'name': 'SPDR S&P Dividend', 'category': 'Dividend Growth'},
    'VIG': {'ticker': 'VIG', 'name': 'Vanguard Dividend Appreciation', 'category': 'Dividend Growth'},
    'DGRO': {'ticker': 'DGRO', 'name': 'iShares Core Dividend Growth', 'category': 'Dividend Growth'},
    'SDIV': {'ticker': 'SDIV', 'name': 'Global X SuperDividend', 'category': 'High Yield'},
    'JEPI': {'ticker': 'JEPI', 'name': 'JPMorgan Equity Premium', 'category': 'Covered Call'},
    'JEPQ': {'ticker': 'JEPQ', 'name': 'JPMorgan Nasdaq Equity Premium', 'category': 'Covered Call'},
    'SPYI': {'ticker': 'SPYI', 'name': 'NEOS S&P 500 High Income', 'category': 'Covered Call'},
}


@st.cache_data(ttl=3600)
def fetch_sector_performance(period: str = "1mo") -> pd.DataFrame:
    results = {}
    spy_hist = yf.download('SPY', period=period, interval="1d", progress=False, auto_adjust=True)
    spy_ret = 0
    if not spy_hist.empty:
        if isinstance(spy_hist.columns, pd.MultiIndex): spy_hist.columns = spy_hist.columns.get_level_values(0)
        spy_ret = (spy_hist['Close'].iloc[-1] / spy_hist['Close'].iloc[0] - 1) * 100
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


@st.cache_data(ttl=3600, show_spinner="Fetching TIPS data...")
def fetch_tips_performance(period: str = "1mo") -> pd.DataFrame:
    results = {}
    for name, etf in TIP_ETFS.items():
        try:
            hist = yf.download(etf, period=period, interval="1d", progress=False, auto_adjust=True)
            if not hist.empty:
                if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                ret = (hist['Close'].iloc[-1] / hist['Close'].iloc[0] - 1) * 100
                results[name] = {'return': ret, 'etf': etf, 'price': hist['Close'].iloc[-1]}
        except:
            pass
    return pd.DataFrame(results).T.sort_values('return', ascending=False)


@st.cache_data(ttl=3600, show_spinner="Fetching macro ETF data...")
def fetch_macro_performance(period: str = "1mo") -> pd.DataFrame:
    results = {}
    spy_ret = 0
    spy_hist = yf.download('SPY', period=period, interval="1d", progress=False, auto_adjust=True)
    if not spy_hist.empty:
        if isinstance(spy_hist.columns, pd.MultiIndex): spy_hist.columns = spy_hist.columns.get_level_values(0)
        spy_ret = (spy_hist['Close'].iloc[-1] / spy_hist['Close'].iloc[0] - 1) * 100
    for name, etf in MACRO_ETFS.items():
        try:
            hist = yf.download(etf, period=period, interval="1d", progress=False, auto_adjust=True)
            if not hist.empty:
                if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                ret = (hist['Close'].iloc[-1] / hist['Close'].iloc[0] - 1) * 100
                results[name] = {'return': ret, 'vs_spy': ret - spy_ret, 'etf': etf, 'price': hist['Close'].iloc[-1]}
        except:
            pass
    return pd.DataFrame(results).T.sort_values('return', ascending=False)


@st.cache_data(ttl=3600, show_spinner="Fetching dividend ETF data...")
def fetch_dividend_performance(period: str = "1mo") -> pd.DataFrame:
    results = {}
    spy_ret = 0
    spy_hist = yf.download('SPY', period=period, interval="1d", progress=False, auto_adjust=True)
    if not spy_hist.empty:
        if isinstance(spy_hist.columns, pd.MultiIndex): spy_hist.columns = spy_hist.columns.get_level_values(0)
        spy_ret = (spy_hist['Close'].iloc[-1] / spy_hist['Close'].iloc[0] - 1) * 100
    for ticker, info in DIVIDEND_ETFS.items():
        try:
            hist = yf.download(info['ticker'], period=period, interval="1d", progress=False, auto_adjust=True)
            if not hist.empty:
                if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
                ret = (hist['Close'].iloc[-1] / hist['Close'].iloc[0] - 1) * 100
                results[info['name']] = {'return': ret, 'vs_spy': ret - spy_ret, 'etf': info['ticker'], 'price': hist['Close'].iloc[-1], 'category': info['category']}
        except:
            pass
    return pd.DataFrame(results).T.sort_values('return', ascending=False)


@st.cache_data(ttl=3600, show_spinner="Computing cross-asset correlations...")
def fetch_all_correlations(tickers: List[str], period: str = "6mo") -> Optional[pd.DataFrame]:
    try:
        data = yf.download(tickers, period=period, interval="1d", progress=False, auto_adjust=True)
        if data.empty: return None
        if isinstance(data.columns, pd.MultiIndex): data.columns = data.columns.get_level_values(0)
        returns = data['Close'].pct_change().dropna()
        if returns.empty: return None
        return returns.corr()
    except:
        return None


# ============================================================
# INSIDER / CONGRESSIONAL
# ============================================================
@st.cache_data(ttl=3600, show_spinner="Fetching insider/congressional data...")
def fetch_insider_data(ticker: Optional[str], days: int = 30, min_val: int = 10000, source: str = "insider") -> pd.DataFrame:
    try:
        if source == "insider":
            if ticker:
                tickers = [ticker]
            else:
                return pd.DataFrame()  # Would need universe
            results = []
            for tk in tickers:
                try:
                    ticker_obj = yf.Ticker(tk)
                    insider = ticker_obj.insider_transactions
                    if insider is not None and not insider.empty:
                        insider['Filing Date'] = pd.to_datetime(insider['Filing Date'])
                        cutoff = pd.Timestamp.now() - pd.Timedelta(days=days)
                        insider = insider[insider['Filing Date'] >= cutoff]
                        if 'Value' in insider.columns:
                            insider = insider[insider['Value'].abs() >= min_val]
                        for _, row in insider.iterrows():
                            results.append({
                                'ticker': tk, 'insider': row.get('Insider', 'N/A'),
                                'title': row.get('Title', 'N/A'), 'transaction': row.get('Transaction', 'N/A'),
                                'shares': row.get('Shares', 0), 'price': row.get('Price', 0),
                                'value': row.get('Value', 0), 'filing_date': row.get('Filing Date', ''),
                                'source': 'Form 4'
                            })
                except:
                    pass
            return pd.DataFrame(results)
        else:
            return pd.DataFrame()
    except Exception as e:
        return pd.DataFrame({'error': [str(e)]})


# ============================================================
# ANALYST RATING CHANGES
# ============================================================
@st.cache_data(ttl=3600, show_spinner="Fetching analyst rating changes...")
def fetch_rating_changes(ticker: Optional[str], days: int = 30) -> pd.DataFrame:
    try:
        if ticker:
            tickers = [ticker]
        else:
            return pd.DataFrame()
        results = []
        cutoff = pd.Timestamp.now() - pd.Timedelta(days=days)
        for tk in tickers:
            try:
                ticker_obj = yf.Ticker(tk)
                recs = ticker_obj.recommendations
                if recs is not None and not recs.empty:
                    recs.index = pd.to_datetime(recs.index)
                    recs = recs[recs.index >= cutoff]
                    for date, row in recs.iterrows():
                        firm = row.get('Firm', 'N/A')
                        action = row.get('Action', row.get('To Grade', 'N/A'))
                        from_grade = row.get('From Grade', 'N/A')
                        to_grade = row.get('To Grade', 'N/A')
                        pt = row.get('Price Target', row.get('Current Price Target', None))
                        results.append({
                            'ticker': tk, 'date': date.strftime('%Y-%m-%d'), 'firm': firm,
                            'action': action, 'from_grade': from_grade, 'to_grade': to_grade,
                            'price_target': pt,
                        })
            except:
                pass
        return pd.DataFrame(results)
    except Exception as e:
        return pd.DataFrame({'error': [str(e)]})


# ============================================================
# GAP SCANNER
# ============================================================
@st.cache_data(ttl=300, show_spinner="Scanning gaps...")
def scan_gaps(tickers: List[str], min_gap_pct: float = 2.0, min_volume_ratio: float = 1.5) -> pd.DataFrame:
    results = []
    for tk in tickers:
        try:
            hist = yf.download(tk, period="5d", interval="1d", progress=False, auto_adjust=True)
            if hist.empty or len(hist) < 2: continue
            if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
            prev_close = hist['Close'].iloc[-2]
            curr_open = hist['Open'].iloc[-1]
            gap_pct = ((curr_open - prev_close) / prev_close) * 100
            curr_vol = hist['Volume'].iloc[-1]
            avg_vol = hist['Volume'].iloc[:-1].mean()
            vol_ratio = curr_vol / avg_vol if avg_vol > 0 else 0
            today_high = hist['High'].iloc[-1]
            today_low = hist['Low'].iloc[-1]
            today_close = hist['Close'].iloc[-1]
            gap_filled = (gap_pct > 0 and today_low <= prev_close) or (gap_pct < 0 and today_high >= prev_close)
            if abs(gap_pct) >= min_gap_pct and vol_ratio >= min_volume_ratio:
                results.append({
                    'ticker': tk, 'gap_pct': gap_pct, 'prev_close': prev_close,
                    'open': curr_open, 'high': today_high, 'low': today_low,
                    'close': today_close, 'volume': curr_vol, 'vol_ratio': vol_ratio,
                    'gap_filled': gap_filled, 'gap_type': 'Up' if gap_pct > 0 else 'Down'
                })
        except:
            pass
    return pd.DataFrame(results)


# ============================================================
# TRADE JOURNAL
# ============================================================
def init_trade_journal():
    import sqlite3
    from pathlib import Path
    db_path = Path('data/trade_journal.db')
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT NOT NULL, entry_date TEXT, exit_date TEXT,
            entry_price REAL, exit_price REAL, shares INTEGER,
            direction TEXT, strategy TEXT, pnl REAL, pnl_pct REAL,
            mae REAL, mfe REAL, notes TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    return conn

def add_trade(ticker, entry_date, exit_date, entry_price, exit_price, shares, direction, strategy, notes=""):
    import sqlite3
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
    import sqlite3
    conn = init_trade_journal()
    df = pd.read_sql("SELECT * FROM trades ORDER BY entry_date DESC", conn)
    conn.close()
    return df


# ============================================================
# ECONOMIC CALENDAR
# ============================================================
def get_economic_calendar() -> List[Dict]:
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
    today_idx = now.weekday()
    days = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    today = days[today_idx] if today_idx < 5 else "Mon"
    for e in events:
        e['is_today'] = (e['date'] == today)
    return events


# ============================================================
# LIVE PRICES
# ============================================================
@st.cache_data(ttl=60, show_spinner="Fetching live prices...")
def fetch_live_prices(tickers: List[str], interval: str = "1m", period: str = "1d") -> Dict:
    if not tickers: return {}
    try:
        data = yf.download(tickers, period=period, interval=interval, progress=False, auto_adjust=True, threads=True)
        if data.empty: return {}
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.swaplevel(0, 1)
            data.sort_index(axis=1, level=0, inplace=True)
        if len(tickers) == 1: return {tickers[0]: data}
        result = {}
        for tk in tickers:
            if tk in data.columns.get_level_values(0):
                try: result[tk] = data[tk].copy()
                except: pass
        return result
    except: return {}


def apply_live_prices(df: pd.DataFrame, live_data: Dict) -> pd.DataFrame:
    if not live_data: return df
    df = df.copy()
    for tk, hist in live_data.items():
        if hist is None or hist.empty: continue
        try:
            curr_price = hist['Close'].iloc[-1]
            prev_close = hist['Close'].iloc[0] if len(hist) > 1 else curr_price
            mask = df['ticker'] == tk
            if not mask.any(): continue
            df.loc[mask, 'current_price'] = curr_price
            df.loc[mask, 'live_price'] = curr_price
            df.loc[mask, 'live_change_pct'] = ((curr_price - prev_close) / prev_close * 100) if prev_close else 0
            if 'sma_50' in df.columns and pd.notna(df.loc[mask, 'sma_50'].values[0]):
                sma50 = df.loc[mask, 'sma_50'].values[0]
                df.loc[mask, 'price_vs_sma50_pct'] = ((curr_price - sma50) / sma50 * 100) if sma50 else 0
            if 'week_52_high' in df.columns and pd.notna(df.loc[mask, 'week_52_high'].values[0]):
                high52 = df.loc[mask, 'week_52_high'].values[0]
                df.loc[mask, 'distance_from_high_pct'] = ((curr_price - high52) / high52 * 100) if high52 else 0
            if 'week_52_low' in df.columns and pd.notna(df.loc[mask, 'week_52_low'].values[0]):
                low52 = df.loc[mask, 'week_52_low'].values[0]
                df.loc[mask, 'distance_from_low_pct'] = ((curr_price - low52) / low52 * 100) if low52 else 0
        except: pass
    return df


# ============================================================
# MARKET INDICES
# ============================================================
@st.cache_data(ttl=300)
def load_market_indices() -> Dict:
    tickers = {"S&P 500": "^GSPC", "NASDAQ": "^IXIC", "DOW": "^DJI", "VIX (Volatility)": "^VIX"}
    data = {}
    for name, tk in tickers.items():
        try:
            h = yf.download(tk, period="1d", interval="5m", progress=False, auto_adjust=True)
            if not h.empty:
                if isinstance(h.columns, pd.MultiIndex): h.columns = h.columns.get_level_values(0)
                data[name] = h
        except: pass
    return data


# ============================================================
# UNIVERSE LOADING
# ============================================================
@st.cache_data(ttl=300, show_spinner="Loading universe & financials...")
def load_universe():
    from pathlib import Path
    import pickle
    import json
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
    meta_cache = Path('data/cache/terminal_metadata.pkl')
    meta_map = {}
    if meta_cache.exists():
        try:
            with open(meta_cache, 'rb') as f:
                meta_map = pickle.load(f)
        except: pass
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
# CHART BUILDERS
# ============================================================
def index_sparkline(hist):
    if hist is None or hist.empty: return None
    curr, prev = hist['Close'].iloc[-1], hist['Close'].iloc[0]
    chg = curr - prev; pct = (chg/prev)*100
    color = "#3fb950" if chg >= 0 else "#f85149"
    import plotly.graph_objects as go
    fig = go.Figure(go.Scatter(x=hist.index, y=hist['Close'], line=dict(color=color, width=2),
                               fill='tozeroy', fillcolor=f"{color}1f"))
    fig.update_layout(margin=dict(l=0,r=0,t=0,b=0), height=65,
                      paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                      xaxis=dict(visible=False), yaxis=dict(visible=False), showlegend=False)
    return fig, curr, pct, color


def health_bar(l1, v1, l2, v2, c1=None, c2=None):
    c1 = c1 or "#3fb950"; c2 = c2 or "#f85149"
    total = (v1+v2) or 1
    p1 = v1/total*100
    import streamlit as st
    st.markdown(f"""
    <div class="health-bar-container">
        <div class="health-bar-labels"><span style="color:{c1}">{l1}: {v1:,}</span><span style="color:{c2}">{l2}: {v2:,}</span></div>
        <div class="health-bar-track"><div class="health-bar-fill" style="width:{p1}%; background:{c1}"></div>
        <div class="health-bar-fill" style="width:{100-p1}%; background:{c2}"></div></div>
    </div>""", unsafe_allow_html=True)


def treemap(df):
    d = df.copy()
    d['chg'] = pd.to_numeric(d.get('price_vs_sma50_pct', 0), errors='coerce').fillna(0)
    import plotly.express as px
    fig = px.treemap(d, path=['sector', 'ticker'], values='current_price', color='chg',
                     color_continuous_scale='RdYlGn', color_continuous_midpoint=0)
    fig.update_layout(template='plotly_dark', height=350, margin=dict(l=0,r=0,t=0,b=0),
                      paper_bgcolor='rgba(0,0,0,0)', font=dict(color='#adbac7'))
    fig.update_traces(textinfo="label", textfont_size=10)
    return fig


def candlestick_chart(ticker, df, strategy, interval, indicators):
    period_map = {"1m":"1d","5m":"5d","15m":"5d","1h":"1mo","1d":"6mo","1wk":"2y","1mo":"5y"}
    hist = yf.download(ticker, period=period_map.get(interval,"6mo"), interval=interval,
                       progress=False, auto_adjust=True)
    if hist.empty: return None
    if isinstance(hist.columns, pd.MultiIndex): hist.columns = hist.columns.get_level_values(0)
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
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    fig = make_subplots(rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=row_heights)
    fig.add_trace(go.Candlestick(x=hist.index, open=hist['Open'], high=hist['High'],
                                 low=hist['Low'], close=hist['Close'], name='Price',
                                 increasing_line_color="#3fb950", decreasing_line_color="#f85149"), row=1, col=1)
    row_data = df[df['ticker']==ticker]
    if not row_data.empty:
        sig = row_data.iloc[0]['signal']
        if sig == '🟢 BUY':
            fig.add_annotation(x=hist.index[-1], y=hist['Close'].iloc[-1], text="BUY", showarrow=True,
                               arrowhead=1, bgcolor="#3fb950", font=dict(color="white", size=10), row=1, col=1)
        elif sig == '🔴 SELL':
            fig.add_annotation(x=hist.index[-1], y=hist['Close'].iloc[-1], text="SELL", showarrow=True,
                               arrowhead=1, bgcolor="#f85149", font=dict(color="white", size=10), row=1, col=1)
    for m, col in mas:
        if len(hist) >= m:
            v = hist['Close'].ewm(span=m, adjust=False).mean() if "Day" in strategy else hist['Close'].rolling(m).mean()
            fig.add_trace(go.Scatter(x=hist.index, y=v, name=f'MA{m}', line=dict(color=col, width=1.3)), row=1, col=1)
    if has_vwap and interval in ["1m", "5m", "15m", "1h"]:
        vwap_data = calculate_vwap_bands(hist)
        if vwap_data:
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['vwap'], name='VWAP', line=dict(color="#dbab09", width=1.5)), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['upper_1'], name='VWAP +1σ', line=dict(color="#3fb950", width=1, dash='dot')), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['lower_1'], name='VWAP -1σ', line=dict(color="#f85149", width=1, dash='dot'), fill='tonexty', fillcolor="#3fb95010"), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['upper_2'], name='VWAP +2σ', line=dict(color="#3fb950", width=1, dash='dash')), row=1, col=1)
            fig.add_trace(go.Scatter(x=hist.index, y=vwap_data['lower_2'], name='VWAP -2σ', line=dict(color="#f85149", width=1, dash='dash')), row=1, col=1)
    if has_pivot and interval in ["1d", "1wk", "1mo"] and len(hist) >= 2:
        prev_high = hist['High'].iloc[-2]
        prev_low = hist['Low'].iloc[-2]
        prev_close = hist['Close'].iloc[-2]
        pivots = calculate_pivot_points(prev_high, prev_low, prev_close)
        for level_name, level_val in pivots.items():
            color = "#3fb950" if 'R' in level_name else ("#f85149" if 'S' in level_name else "#dbab09")
            fig.add_hline(y=level_val, line_dash="dash", line_color=color, line_width=1,
                          annotation_text=f"{level_name}: {level_val:.2f}", annotation_position="right", row=1, col=1)
    current_row = 2
    if has_vol:
        cols = ["#f85149" if o>c else "#3fb950" for o,c in zip(hist['Open'], hist['Close'])]
        fig.add_trace(go.Bar(x=hist.index, y=hist['Volume'], name='Vol', marker_color=cols), row=current_row, col=1); current_row += 1
    if has_rs and not spy.empty:
        common_idx = hist.index.intersection(spy.index)
        if len(common_idx) > 0:
            rs_ratio = (hist.loc[common_idx, 'Close'] / spy.loc[common_idx, 'Close']) * 100
            fig.add_trace(go.Scatter(x=common_idx, y=rs_ratio, name='RS vs SPY', line=dict(color="#39c5cf", width=1.5)), row=current_row, col=1)
            current_row += 1
    if has_rsi:
        delta = hist['Close'].diff(); g = delta.where(delta>0,0).rolling(14).mean(); l = (-delta.where(delta<0,0)).rolling(14).mean()
        rsi = 100 - 100/(1+g/l)
        fig.add_trace(go.Scatter(x=hist.index, y=rsi, name='RSI', line=dict(color="#a371f7", width=1.3)), row=current_row, col=1)
        fig.add_hline(y=70, line_dash="dot", line_color="#f85149", row=current_row, col=1)
        fig.add_hline(y=30, line_dash="dot", line_color="#3fb950", row=current_row, col=1); current_row += 1
    if has_macd:
        e1 = hist['Close'].ewm(span=12, adjust=False).mean(); e2 = hist['Close'].ewm(span=26, adjust=False).mean()
        macd = e1-e2; sig = macd.ewm(span=9, adjust=False).mean()
        fig.add_trace(go.Scatter(x=hist.index, y=macd, name='MACD', line=dict(color="#539bf5", width=1)), row=current_row, col=1)
        fig.add_trace(go.Scatter(x=hist.index, y=sig, name='Signal', line=dict(color="#dbab09", width=1)), row=current_row, col=1)
        fig.add_trace(go.Bar(x=hist.index, y=macd-sig, name='Hist', marker_color="#adbac7"), row=current_row, col=1)
    fig.update_layout(template='plotly_dark', title=f"{ticker} — {strategy} ({interval})", height=700,
                      xaxis_rangeslider_visible=True, hovermode='x unified', dragmode='pan',
                      margin=dict(l=0,r=50,t=40,b=0), paper_bgcolor='#1c2128', font=dict(color='#cdd9e1'),
                      xaxis=dict(gridcolor='#444c56'), yaxis=dict(gridcolor='#444c56'))
    return fig


def comparison_chart(tickers, period="6mo", interval="1d"):
    import plotly.graph_objects as go
    fig = go.Figure()
    colors = ["#539bf5", "#3fb950", "#f85149", "#dbab09", "#a371f7", "#39c5cf"]
    for i, tk in enumerate(tickers):
        h = yf.download(tk, period=period, interval=interval, progress=False, auto_adjust=True)
        if not h.empty and isinstance(h.columns, pd.MultiIndex): h.columns = h.columns.get_level_values(0)
        if not h.empty:
            fig.add_trace(go.Scatter(x=h.index, y=h['Close']/h['Close'].iloc[0]*100, name=tk,
                                     line=dict(color=colors[i%len(colors)], width=2)))
    fig.update_layout(template='plotly_dark', title="Relative Performance (Base = 100)", height=400,
                      hovermode='x unified', paper_bgcolor='#1c2128', font=dict(color='#cdd9e1'),
                      xaxis=dict(gridcolor='#444c56'), yaxis=dict(gridcolor='#444c56'),
                      margin=dict(l=0,r=20,t=40,b=0), legend=dict(orientation="h", y=1.02, x=1, xanchor="right"))
    return fig


# ============================================================
# FORMATTING HELPERS
# ============================================================
def fmt_price(x): return f"${x:,.2f}" if pd.notna(x) else "—"
def fmt_ratio(x): return f"{x:.2f}" if pd.notna(x) else "—"
def fmt_slope(x): return f"{x:.3f}" if pd.notna(x) else "—"
def fmt_pct(x): return f"{x:+.2f}%" if pd.notna(x) else "—"

def get_download_link(data, filename, text, mime="text/csv"):
    import base64
    content = data.to_csv(index=False) if isinstance(data, pd.DataFrame) else str(data)
    b64 = base64.b64encode(content.encode()).decode()
    return f'<a href="data:{mime};base64,{b64}" download="{filename}" style="color:#539bf5; text-decoration:none; font-size:0.72rem;">📥 {text}</a>'