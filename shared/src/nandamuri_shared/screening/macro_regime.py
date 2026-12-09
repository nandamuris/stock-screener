"""Macro regime analysis module.

Provides macroeconomic indicators for market regime classification:
- Yield curve (10Y-2Y spread) - recession signal
- Credit spreads (HYG/LQD ratio) - risk appetite
- Dollar index (DXY) - commodity/EM impact
- VIX level & term structure - fear gauge
- SPY weekly RSI - overbought/oversold
- Put/call ratio - sentiment

All data from Yahoo Finance (free).
"""

import logging
from datetime import datetime
from typing import Dict, Optional

import pandas as pd
import yfinance as yf

from .phase_indicators import calculate_rsi

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# Macro tickers
MACRO_TICKERS = {
    'yield_10y': '^TNX',      # 10-Year Treasury Yield
    'yield_2y': '^IRX',       # 3-Month Treasury (proxy for 2Y)
    'vix': '^VIX',            # CBOE Volatility Index
    'vix_3m': '^VIX3M',       # 3-Month VIX (term structure)
    'dxy': 'DX-Y.NYB',        # US Dollar Index
    'spy': 'SPY',             # S&P 500 ETF
    'hyg': 'HYG',             # High Yield Corporate Bond ETF
    'lqd': 'LQD',             # Investment Grade Corporate Bond ETF
    'tlt': 'TLT',             # 20+ Year Treasury ETF
    'gld': 'GLD',             # Gold ETF
}


def fetch_macro_data(fetcher, period: str = '2y') -> Dict[str, pd.DataFrame]:
    """Fetch all macro indicator data.

    Args:
        fetcher: YahooFinanceFetcher instance
        period: Time period for data

    Returns:
        Dict of DataFrames for each macro indicator
    """
    macro_data = {}

    for name, ticker in MACRO_TICKERS.items():
        try:
            data = fetcher.fetch_price_history(ticker, period=period, interval='1d')
            if not data.empty:
                macro_data[name] = data
                logger.debug(f"Fetched {len(data)} records for {name} ({ticker})")
            else:
                logger.warning(f"No data for {name} ({ticker})")
                macro_data[name] = pd.DataFrame()
        except Exception as e:
            logger.warning(f"Error fetching {name} ({ticker}): {e}")
            macro_data[name] = pd.DataFrame()

    return macro_data


def calculate_yield_curve(macro_data: Dict) -> Dict:
    """Calculate yield curve metrics (10Y-2Y spread).

    Normal: 10Y > 2Y (positive spread)
    Inverted: 10Y < 2Y (negative spread = recession signal)
    Steepening: Spread widening
    Flattening: Spread narrowing
    """
    result = {
        'yield_10y': None,
        'yield_2y': None,
        'spread_10y_2y': None,
        'spread_trend': 'unknown',  # steepening, flattening, stable
        'inverted': False,
        'recession_signal': False,
    }

    tnx = macro_data.get('yield_10y')
    irx = macro_data.get('yield_2y')

    if tnx is not None and not tnx.empty and 'Close' in tnx.columns:
        result['yield_10y'] = round(tnx['Close'].iloc[-1], 2)

    if irx is not None and not irx.empty and 'Close' in irx.columns:
        result['yield_2y'] = round(irx['Close'].iloc[-1], 2)

    if result['yield_10y'] is not None and result['yield_2y'] is not None:
        spread = result['yield_10y'] - result['yield_2y']
        result['spread_10y_2y'] = round(spread, 2)
        result['inverted'] = spread < 0

        # Check trend (last 20 days)
        if len(tnx) >= 20 and len(irx) >= 20:
            tnx_recent = tnx['Close'].iloc[-20:]
            irx_recent = irx['Close'].iloc[-20:]

            # Align dates
            common_dates = tnx_recent.index.intersection(irx_recent.index)
            if len(common_dates) >= 10:
                tnx_aligned = tnx_recent.loc[common_dates]
                irx_aligned = irx_recent.loc[common_dates]

                spread_series = tnx_aligned - irx_aligned
                spread_change = spread_series.iloc[-1] - spread_series.iloc[0]

                if spread_change > 0.1:
                    result['spread_trend'] = 'steepening'
                elif spread_change < -0.1:
                    result['spread_trend'] = 'flattening'
                else:
                    result['spread_trend'] = 'stable'

        # Recession signal: inverted for extended period
        if result['inverted'] and result['spread_trend'] == 'flattening':
            result['recession_signal'] = True

    return result


def calculate_credit_spread(macro_data: Dict) -> Dict:
    """Calculate credit spread (HYG/LQD ratio).

    HYG = High yield bonds (risk-on)
    LQD = Investment grade bonds (quality)
    Ratio rising = risk appetite increasing
    Ratio falling = flight to quality (risk-off)
    """
    result = {
        'hyg_price': None,
        'lqd_price': None,
        'hyg_lqd_ratio': None,
        'ratio_trend': 'unknown',
        'risk_appetite': 'neutral',
    }

    hyg = macro_data.get('hyg')
    lqd = macro_data.get('lqd')

    if hyg is not None and not hyg.empty and 'Close' in hyg.columns:
        result['hyg_price'] = round(hyg['Close'].iloc[-1], 2)

    if lqd is not None and not lqd.empty and 'Close' in lqd.columns:
        result['lqd_price'] = round(lqd['Close'].iloc[-1], 2)

    if result['hyg_price'] is not None and result['lqd_price'] is not None:
        ratio = result['hyg_price'] / result['lqd_price']
        result['hyg_lqd_ratio'] = round(ratio, 4)

        # Trend over 20 days
        if len(hyg) >= 20 and len(lqd) >= 20:
            hyg_recent = hyg['Close'].iloc[-20:]
            lqd_recent = lqd['Close'].iloc[-20:]

            common_dates = hyg_recent.index.intersection(lqd_recent.index)
            if len(common_dates) >= 10:
                hyg_aligned = hyg_recent.loc[common_dates]
                lqd_aligned = lqd_recent.loc[common_dates]

                ratio_series = hyg_aligned / lqd_aligned
                ratio_change_pct = (ratio_series.iloc[-1] / ratio_series.iloc[0] - 1) * 100

                if ratio_change_pct > 2:
                    result['ratio_trend'] = 'improving'
                    result['risk_appetite'] = 'risk_on'
                elif ratio_change_pct < -2:
                    result['ratio_trend'] = 'deteriorating'
                    result['risk_appetite'] = 'risk_off'
                else:
                    result['ratio_trend'] = 'stable'
                    result['risk_appetite'] = 'neutral'

    return result


def calculate_vix_term_structure(macro_data: Dict) -> Dict:
    """Analyze VIX term structure (spot VIX vs 3M VIX).

    Contango: VIX < VIX3M (normal, complacent)
    Backwardation: VIX > VIX3M (stress, fear)
    """
    result = {
        'vix': None,
        'vix_3m': None,
        'term_structure': 'unknown',  # contango, backwardation
        'fear_level': 'unknown',      # low, medium, high, extreme
    }

    vix = macro_data.get('vix')
    vix_3m = macro_data.get('vix_3m')

    if vix is not None and not vix.empty and 'Close' in vix.columns:
        result['vix'] = round(vix['Close'].iloc[-1], 2)

    if vix_3m is not None and not vix_3m.empty and 'Close' in vix_3m.columns:
        result['vix_3m'] = round(vix_3m['Close'].iloc[-1], 2)

    if result['vix'] is not None:
        # Fear levels
        vix_val = result['vix']
        if vix_val < 15:
            result['fear_level'] = 'low'
        elif vix_val < 25:
            result['fear_level'] = 'medium'
        elif vix_val < 35:
            result['fear_level'] = 'high'
        else:
            result['fear_level'] = 'extreme'

    if result['vix'] is not None and result['vix_3m'] is not None:
        if result['vix'] > result['vix_3m']:
            result['term_structure'] = 'backwardation'  # Stress
        else:
            result['term_structure'] = 'contango'  # Normal

    return result


def calculate_dollar_index(macro_data: Dict) -> Dict:
    """Analyze Dollar Index (DXY).

    Strong dollar = headwinds for commodities, EM, multinationals
    Weak dollar = tailwinds for commodities, EM, exporters
    """
    result = {
        'dxy': None,
        'dxy_trend': 'unknown',
        'dollar_regime': 'neutral',
    }

    dxy = macro_data.get('dxy')

    if dxy is not None and not dxy.empty and 'Close' in dxy.columns:
        result['dxy'] = round(dxy['Close'].iloc[-1], 2)

        # 20-day trend
        if len(dxy) >= 20:
            dxy_recent = dxy['Close'].iloc[-20:]
            dxy_change_pct = (dxy_recent.iloc[-1] / dxy_recent.iloc[0] - 1) * 100

            if dxy_change_pct > 2:
                result['dxy_trend'] = 'strengthening'
                result['dollar_regime'] = 'strong'
            elif dxy_change_pct < -2:
                result['dxy_trend'] = 'weakening'
                result['dollar_regime'] = 'weak'
            else:
                result['dxy_trend'] = 'stable'
                result['dollar_regime'] = 'neutral'

    return result


def calculate_spy_rsi_weekly(macro_data: Dict) -> Dict:
    """Calculate SPY weekly RSI for overbought/oversold.

    Uses weekly data for bigger picture.
    """
    result = {
        'spy_weekly_rsi': None,
        'rsi_signal': 'neutral',  # oversold, neutral, overbought
    }

    spy = macro_data.get('spy')

    if spy is not None and not spy.empty and 'Close' in spy.columns:
        # Resample to weekly
        spy_weekly = spy['Close'].resample('W').last()
        if len(spy_weekly) >= 15:
            rsi_weekly = calculate_rsi(spy_weekly, period=14)
            result['spy_weekly_rsi'] = round(rsi_weekly.iloc[-1], 1)

            rsi_val = result['spy_weekly_rsi']
            if rsi_val < 30:
                result['rsi_signal'] = 'oversold'
            elif rsi_val > 70:
                result['rsi_signal'] = 'overbought'
            else:
                result['rsi_signal'] = 'neutral'

    return result


def get_macro_regime(fetcher, period: str = '2y') -> Dict:
    """Comprehensive macro regime analysis.

    Returns a complete picture of macro conditions for regime-aware trading.
    """
    macro_data = fetch_macro_data(fetcher, period)

    yield_curve = calculate_yield_curve(macro_data)
    credit_spread = calculate_credit_spread(macro_data)
    vix_structure = calculate_vix_term_structure(macro_data)
    dollar = calculate_dollar_index(macro_data)
    spy_rsi = calculate_spy_rsi_weekly(macro_data)

    # Overall regime classification
    risk_on_signals = 0
    risk_off_signals = 0

    # Yield curve
    if yield_curve['spread_trend'] == 'steepening':
        risk_on_signals += 1
    elif yield_curve['inverted'] or yield_curve['recession_signal']:
        risk_off_signals += 2  # Weighted heavier

    # Credit spreads
    if credit_spread['risk_appetite'] == 'risk_on':
        risk_on_signals += 2
    elif credit_spread['risk_appetite'] == 'risk_off':
        risk_off_signals += 2

    # VIX
    if vix_structure['fear_level'] == 'low' and vix_structure['term_structure'] == 'contango':
        risk_on_signals += 1
    elif vix_structure['fear_level'] in ['high', 'extreme'] or vix_structure['term_structure'] == 'backwardation':
        risk_off_signals += 2

    # Dollar
    if dollar['dollar_regime'] == 'weak':
        risk_on_signals += 1  # Weak dollar = risk on for commodities/EM
    elif dollar['dollar_regime'] == 'strong':
        risk_off_signals += 1

    # SPY RSI
    if spy_rsi['rsi_signal'] == 'oversold':
        risk_on_signals += 1
    elif spy_rsi['rsi_signal'] == 'overbought':
        risk_off_signals += 1

    # Determine regime
    net_score = risk_on_signals - risk_off_signals

    if net_score >= 3:
        regime = 'RISK-ON (Strong)'
    elif net_score >= 1:
        regime = 'RISK-ON (Moderate)'
    elif net_score >= -1:
        regime = 'TRANSITIONAL / Mixed'
    elif net_score >= -3:
        regime = 'RISK-OFF (Moderate)'
    else:
        regime = 'RISK-OFF (Strong)'

    return {
        'regime': regime,
        'net_score': net_score,
        'risk_on_signals': risk_on_signals,
        'risk_off_signals': risk_off_signals,
        'yield_curve': yield_curve,
        'credit_spread': credit_spread,
        'vix_term_structure': vix_structure,
        'dollar_index': dollar,
        'spy_weekly_rsi': spy_rsi,
        'timestamp': datetime.now().isoformat(),
    }


def get_regime_adjusted_params(regime: str) -> Dict:
    """Get trading parameters adjusted for macro regime.

    Args:
        regime: Macro regime string from get_macro_regime()

    Returns:
        Dict with adjusted parameters
    """
    params = {
        'RISK-ON (Strong)': {
            'min_score': 55,
            'min_rr': 2.0,
            'max_position_size': 0.25,
            'trailing_stop_pct': 0.10,
            'allow_breakouts': True,
            'allow_pullbacks': True,
            'partial_profit_taking': True,
            'max_portfolio_risk': 0.06,  # 6% portfolio risk
        },
        'RISK-ON (Moderate)': {
            'min_score': 60,
            'min_rr': 2.5,
            'max_position_size': 0.20,
            'trailing_stop_pct': 0.12,
            'allow_breakouts': True,
            'allow_pullbacks': True,
            'partial_profit_taking': True,
            'max_portfolio_risk': 0.05,
        },
        'TRANSITIONAL / Mixed': {
            'min_score': 65,
            'min_rr': 3.0,
            'max_position_size': 0.15,
            'trailing_stop_pct': 0.15,
            'allow_breakouts': True,
            'allow_pullbacks': False,
            'partial_profit_taking': True,
            'max_portfolio_risk': 0.04,
        },
        'RISK-OFF (Moderate)': {
            'min_score': 70,
            'min_rr': 3.5,
            'max_position_size': 0.10,
            'trailing_stop_pct': 0.15,
            'allow_breakouts': False,
            'allow_pullbacks': False,
            'partial_profit_taking': True,
            'max_portfolio_risk': 0.03,
        },
        'RISK-OFF (Strong)': {
            'min_score': 80,
            'min_rr': 4.0,
            'max_position_size': 0.05,
            'trailing_stop_pct': 0.08,
            'allow_breakouts': False,
            'allow_pullbacks': False,
            'partial_profit_taking': True,
            'max_portfolio_risk': 0.02,
        },
    }

    return params.get(regime, params['RISK-OFF (Strong)'])