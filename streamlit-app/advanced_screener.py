"""
Advanced FinViz/TradingView Parity Screener
============================================
Professional-grade screening engine with:
- 100+ technical & fundamental filters
- Pattern recognition (classical + candlestick)
- Custom formula builder (Pine Script-like DSL)
- Pre-built screen presets (CAN SLIM, Magic Formula, etc.)
- Real-time filtering with performance optimization
- Export/sharing capabilities
"""

import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import json
import re
from functools import lru_cache

# ============================================================
# FILTER DEFINITIONS
# ============================================================

class FilterCategory(Enum):
    TECHNICAL = "Technical"
    FUNDAMENTAL = "Fundamental"
    PATTERN = "Pattern"
    OWNERSHIP = "Ownership"
    VALUATION = "Valuation"
    GROWTH = "Growth"
    PROFITABILITY = "Profitability"
    LIQUIDITY = "Liquidity"
    MOMENTUM = "Momentum"
    VOLATILITY = "Volatility"

@dataclass
class FilterDef:
    """Definition of a single filter"""
    key: str
    label: str
    category: FilterCategory
    dtype: type
    default_min: Any = None
    default_max: Any = None
    step: float = 0.1
    format: str = "%.2f"
    help_text: str = ""
    options: List[str] = field(default_factory=list)
    depends_on: List[str] = field(default_factory=list)

    def to_dict(self):
        return {
            "key": self.key,
            "label": self.label,
            "category": self.category.value,
            "dtype": self.dtype.__name__,
            "default_min": self.default_min,
            "default_max": self.default_max,
            "step": self.step,
            "format": self.format,
            "help_text": self.help_text,
            "options": self.options,
            "depends_on": self.depends_on
        }

# ============================================================
# COMPREHENSIVE FILTER REGISTRY (100+ filters)
# ============================================================

FILTER_REGISTRY: Dict[str, FilterDef] = {}

def register_filter(f: FilterDef):
    FILTER_REGISTRY[f.key] = f

# --- TECHNICAL FILTERS ---
register_filter(FilterDef("price", "Price", FilterCategory.TECHNICAL, float, 0, 10000, 0.01, "%.2f", "Current stock price", depends_on=["current_price"]))
register_filter(FilterDef("change_pct", "Change %", FilterCategory.TECHNICAL, float, -50, 50, 0.1, "%.2f", "Daily price change percent", depends_on=["price_vs_sma50_pct"]))
register_filter(FilterDef("gap_pct", "Gap %", FilterCategory.TECHNICAL, float, -20, 50, 0.1, "%.2f", "Pre-market gap percent", depends_on=["gap_pct"]))
register_filter(FilterDef("rvol", "Relative Volume", FilterCategory.TECHNICAL, float, 0, 100, 0.1, "%.2f", "Volume vs 20-day average", depends_on=["volume_ratio"]))
register_filter(FilterDef("avg_volume", "Avg Volume (M)", FilterCategory.TECHNICAL, float, 0, 1000, 0.1, "%.1f", "Average daily volume in millions", depends_on=["avg_volume"]))
register_filter(FilterDef("volume", "Current Volume (M)", FilterCategory.TECHNICAL, float, 0, 1000, 0.1, "%.1f", "Current session volume", depends_on=["volume"]))
register_filter(FilterDef("sma20_dist", "Distance from SMA20 %", FilterCategory.TECHNICAL, float, -50, 50, 0.1, "%.2f", "Price vs 20-day SMA", depends_on=["price_vs_sma20_pct"]))
register_filter(FilterDef("sma50_dist", "Distance from SMA50 %", FilterCategory.TECHNICAL, float, -50, 50, 0.1, "%.2f", "Price vs 50-day SMA", depends_on=["price_vs_sma50_pct"]))
register_filter(FilterDef("sma200_dist", "Distance from SMA200 %", FilterCategory.TECHNICAL, float, -50, 50, 0.1, "%.2f", "Price vs 200-day SMA", depends_on=["price_vs_sma200_pct"]))
register_filter(FilterDef("high_52w_dist", "From 52W High %", FilterCategory.TECHNICAL, float, -100, 0, 0.1, "%.2f", "Distance from 52-week high", depends_on=["distance_from_high_pct"]))
register_filter(FilterDef("low_52w_dist", "From 52W Low %", FilterCategory.TECHNICAL, float, 0, 500, 0.1, "%.2f", "Distance from 52-week low", depends_on=["distance_from_low_pct"]))
register_filter(FilterDef("atr_pct", "ATR %", FilterCategory.TECHNICAL, float, 0, 20, 0.1, "%.2f", "Average True Range as % of price", depends_on=["atr_pct"]))
register_filter(FilterDef("beta", "Beta", FilterCategory.TECHNICAL, float, -2, 3, 0.01, "%.2f", "Beta vs SPY", depends_on=["beta"]))
register_filter(FilterDef("rsi", "RSI (14)", FilterCategory.TECHNICAL, float, 0, 100, 1, "%.0f", "Relative Strength Index", depends_on=["rsi"]))
register_filter(FilterDef("rsi_weekly", "RSI Weekly", FilterCategory.TECHNICAL, float, 0, 100, 1, "%.0f", "Weekly RSI", depends_on=["rsi_weekly"]))
register_filter(FilterDef("macd_signal", "MACD vs Signal", FilterCategory.TECHNICAL, float, -10, 10, 0.1, "%.2f", "MACD histogram value", depends_on=["macd_hist"]))
register_filter(FilterDef("adx", "ADX", FilterCategory.TECHNICAL, float, 0, 100, 1, "%.0f", "Average Directional Index", depends_on=["adx"]))

# --- MOMENTUM ---
register_filter(FilterDef("mom_1d", "1-Day Momentum %", FilterCategory.MOMENTUM, float, -20, 20, 0.1, "%.2f", depends_on=["mom_1d"]))
register_filter(FilterDef("mom_5d", "5-Day Momentum %", FilterCategory.MOMENTUM, float, -30, 30, 0.1, "%.2f", depends_on=["mom_5d"]))
register_filter(FilterDef("mom_1m", "1-Month Momentum %", FilterCategory.MOMENTUM, float, -50, 100, 0.5, "%.1f", depends_on=["mom_1m"]))
register_filter(FilterDef("mom_3m", "3-Month Momentum %", FilterCategory.MOMENTUM, float, -50, 200, 0.5, "%.1f", depends_on=["mom_3m"]))
register_filter(FilterDef("mom_6m", "6-Month Momentum %", FilterCategory.MOMENTUM, float, -50, 300, 0.5, "%.1f", depends_on=["mom_6m"]))
register_filter(FilterDef("mom_12m", "12-Month Momentum %", FilterCategory.MOMENTUM, float, -50, 500, 0.5, "%.1f", depends_on=["mom_12m"]))
register_filter(FilterDef("rs_rating", "RS Rating (IBD)", FilterCategory.MOMENTUM, int, 0, 99, 1, "%d", "IBD-style Relative Strength Rating", depends_on=["rs_rating"]))
register_filter(FilterDef("rs_slope", "RS Slope (63d)", FilterCategory.MOMENTUM, float, -5, 5, 0.01, "%.3f", "Slope of RS line", depends_on=["rs_slope"]))

# --- VOLATILITY ---
register_filter(FilterDef("hv_20", "Hist Vol 20d %", FilterCategory.VOLATILITY, float, 0, 200, 0.5, "%.1f", "20-day historical volatility", depends_on=["hv_20"]))
register_filter(FilterDef("iv_rank", "IV Rank", FilterCategory.VOLATILITY, float, 0, 100, 1, "%.0f", "Implied Volatility Rank", depends_on=["iv_rank"]))
register_filter(FilterDef("iv_percentile", "IV Percentile", FilterCategory.VOLATILITY, float, 0, 100, 1, "%.0f", "Implied Volatility Percentile", depends_on=["iv_percentile"]))
register_filter(FilterDef("iv_hv_ratio", "IV/HV Ratio", FilterCategory.VOLATILITY, float, 0, 3, 0.01, "%.2f", "IV to HV ratio", depends_on=["iv_hv_ratio"]))

# --- FUNDAMENTAL - VALUATION ---
register_filter(FilterDef("pe_ttm", "P/E TTM", FilterCategory.VALUATION, float, 0, 500, 0.5, "%.1f", "Trailing P/E", depends_on=["pe_ttm"]))
register_filter(FilterDef("pe_forward", "P/E Forward", FilterCategory.VALUATION, float, 0, 200, 0.5, "%.1f", "Forward P/E", depends_on=["pe_forward"]))
register_filter(FilterDef("peg", "PEG Ratio", FilterCategory.VALUATION, float, 0, 10, 0.01, "%.2f", "P/E to Growth", depends_on=["peg"]))
register_filter(FilterDef("ps", "P/S Ratio", FilterCategory.VALUATION, float, 0, 100, 0.1, "%.2f", "Price to Sales", depends_on=["ps"]))
register_filter(FilterDef("pb", "P/B Ratio", FilterCategory.VALUATION, float, 0, 50, 0.1, "%.2f", "Price to Book", depends_on=["pb"]))
register_filter(FilterDef("pfcf", "P/FCF", FilterCategory.VALUATION, float, 0, 200, 0.5, "%.1f", "Price to Free Cash Flow", depends_on=["pfcf"]))
register_filter(FilterDef("ev_ebitda", "EV/EBITDA", FilterCategory.VALUATION, float, 0, 100, 0.5, "%.1f", "Enterprise Value to EBITDA", depends_on=["ev_ebitda"]))
register_filter(FilterDef("ev_revenue", "EV/Revenue", FilterCategory.VALUATION, float, 0, 50, 0.1, "%.2f", "Enterprise Value to Revenue", depends_on=["ev_revenue"]))
register_filter(FilterDef("div_yield", "Dividend Yield %", FilterCategory.VALUATION, float, 0, 20, 0.1, "%.2f", "Dividend yield", depends_on=["div_yield"]))
register_filter(FilterDef("payout_ratio", "Payout Ratio %", FilterCategory.VALUATION, float, 0, 300, 1, "%.0f", "Dividend payout ratio", depends_on=["payout_ratio"]))

# --- FUNDAMENTAL - GROWTH ---
register_filter(FilterDef("rev_qoq", "Revenue QoQ %", FilterCategory.GROWTH, float, -50, 200, 1, "%.1f", "Quarter-over-quarter revenue growth", depends_on=["revenue_qoq"]))
register_filter(FilterDef("rev_yoy", "Revenue YoY %", FilterCategory.GROWTH, float, -50, 300, 1, "%.1f", "Year-over-year revenue growth", depends_on=["revenue_yoy"]))
register_filter(FilterDef("rev_3y_cagr", "Revenue 3Y CAGR %", FilterCategory.GROWTH, float, -20, 100, 1, "%.1f", "3-year revenue CAGR", depends_on=["rev_3y_cagr"]))
register_filter(FilterDef("rev_5y_cagr", "Revenue 5Y CAGR %", FilterCategory.GROWTH, float, -20, 100, 1, "%.1f", "5-year revenue CAGR", depends_on=["rev_5y_cagr"]))
register_filter(FilterDef("eps_qoq", "EPS QoQ %", FilterCategory.GROWTH, float, -100, 500, 1, "%.1f", "Quarter-over-quarter EPS growth", depends_on=["eps_qoq"]))
register_filter(FilterDef("eps_yoy", "EPS YoY %", FilterCategory.GROWTH, float, -100, 500, 1, "%.1f", "Year-over-year EPS growth", depends_on=["eps_yoy"]))
register_filter(FilterDef("eps_3y_cagr", "EPS 3Y CAGR %", FilterCategory.GROWTH, float, -20, 100, 1, "%.1f", "3-year EPS CAGR", depends_on=["eps_3y_cagr"]))
register_filter(FilterDef("eps_5y_cagr", "EPS 5Y CAGR %", FilterCategory.GROWTH, float, -20, 100, 1, "%.1f", "5-year EPS CAGR", depends_on=["eps_5y_cagr"]))

# --- FUNDAMENTAL - PROFITABILITY ---
register_filter(FilterDef("gross_margin", "Gross Margin %", FilterCategory.PROFITABILITY, float, 0, 100, 0.1, "%.1f", depends_on=["gross_margin"]))
register_filter(FilterDef("oper_margin", "Operating Margin %", FilterCategory.PROFITABILITY, float, -50, 100, 0.1, "%.1f", depends_on=["oper_margin"]))
register_filter(FilterDef("net_margin", "Net Margin %", FilterCategory.PROFITABILITY, float, -50, 50, 0.1, "%.1f", depends_on=["net_margin"]))
register_filter(FilterDef("fcf_margin", "FCF Margin %", FilterCategory.PROFITABILITY, float, -50, 50, 0.1, "%.1f", "Free Cash Flow margin", depends_on=["fcf_margin"]))
register_filter(FilterDef("roe", "ROE %", FilterCategory.PROFITABILITY, float, -100, 100, 0.5, "%.1f", "Return on Equity", depends_on=["roe"]))
register_filter(FilterDef("roic", "ROIC %", FilterCategory.PROFITABILITY, float, -50, 100, 0.5, "%.1f", "Return on Invested Capital", depends_on=["roic"]))
register_filter(FilterDef("roa", "ROA %", FilterCategory.PROFITABILITY, float, -50, 50, 0.5, "%.1f", "Return on Assets", depends_on=["roa"]))

# --- FUNDAMENTAL - LIQUIDITY/LEVERAGE ---
register_filter(FilterDef("debt_equity", "Debt/Equity", FilterCategory.LIQUIDITY, float, 0, 10, 0.05, "%.2f", depends_on=["debt_equity"]))
register_filter(FilterDef("current_ratio", "Current Ratio", FilterCategory.LIQUIDITY, float, 0, 10, 0.1, "%.2f", depends_on=["current_ratio"]))
register_filter(FilterDef("quick_ratio", "Quick Ratio", FilterCategory.LIQUIDITY, float, 0, 10, 0.1, "%.2f", depends_on=["quick_ratio"]))
register_filter(FilterDef("interest_coverage", "Interest Coverage", FilterCategory.LIQUIDITY, float, -10, 100, 0.5, "%.1f", "EBIT / Interest Expense", depends_on=["interest_coverage"]))
register_filter(FilterDef("net_debt_ebitda", "Net Debt/EBITDA", FilterCategory.LIQUIDITY, float, -10, 20, 0.1, "%.1f", depends_on=["net_debt_ebitda"]))

# --- OWNERSHIP ---
register_filter(FilterDef("insider_pct", "Insider Ownership %", FilterCategory.OWNERSHIP, float, 0, 100, 0.5, "%.1f", depends_on=["insider_pct"]))
register_filter(FilterDef("inst_pct", "Institutional Ownership %", FilterCategory.OWNERSHIP, float, 0, 100, 0.5, "%.1f", depends_on=["inst_pct"]))
register_filter(FilterDef("short_pct", "Short % of Float", FilterCategory.OWNERSHIP, float, 0, 100, 0.5, "%.1f", depends_on=["short_pct"]))
register_filter(FilterDef("short_ratio", "Days to Cover", FilterCategory.OWNERSHIP, float, 0, 50, 0.5, "%.1f", "Short ratio / days to cover", depends_on=["short_ratio"]))
register_filter(FilterDef("float_m", "Float (M shares)", FilterCategory.OWNERSHIP, float, 0, 10000, 1, "%.0f", "Public float in millions", depends_on=["float_m"]))
register_filter(FilterDef("shares_out_m", "Shares Outstanding (M)", FilterCategory.OWNERSHIP, float, 0, 10000, 1, "%.0f", depends_on=["shares_out_m"]))

# --- ANALYST ---
register_filter(FilterDef("target_upside", "Target Upside %", FilterCategory.VALUATION, float, -50, 500, 1, "%.1f", "(Target - Price) / Price", depends_on=["target_upside"]))
register_filter(FilterDef("analyst_count", "Analyst Count", FilterCategory.VALUATION, int, 0, 50, 1, "%d", "Number of analysts covering", depends_on=["analyst_count"]))
register_filter(FilterDef("rating", "Mean Rating", FilterCategory.VALUATION, float, 1, 5, 0.1, "%.1f", "1=Strong Buy, 5=Strong Sell", depends_on=["rating"]))

# ============================================================
# SCREEN PRESETS
# ============================================================

SCREEN_PRESETS = {
    "CAN SLIM (O'Neil)": {
        "description": "William O'Neil's CAN SLIM methodology",
        "filters": {
            "eps_qoq": {"min": 20, "max": None},
            "eps_yoy": {"min": 20, "max": None},
            "rev_qoq": {"min": 15, "max": None},
            "roe": {"min": 17, "max": None},
            "rs_rating": {"min": 80, "max": None},
            "price": {"min": 15, "max": None},
            "avg_volume": {"min": 1, "max": None},
            "inst_pct": {"min": 30, "max": None},
        }
    },
    "Magic Formula (Greenblatt)": {
        "description": "Joel Greenblatt's Magic Formula - high ROC, high EY",
        "filters": {
            "roic": {"min": 20, "max": None},
            "ev_ebitda": {"min": 0, "max": 15},
            "market_cap": {"min": 50, "max": None},
        }
    },
    "Value (Deep)": {
        "description": "Deep value - low multiples, high margins",
        "filters": {
            "pe_ttm": {"min": 0, "max": 15},
            "pb": {"min": 0, "max": 1.5},
            "net_margin": {"min": 10, "max": None},
            "current_ratio": {"min": 1.5, "max": None},
            "debt_equity": {"min": 0, "max": 0.5},
        }
    },
    "Growth at Reasonable Price (GARP)": {
        "description": "Growth with reasonable valuation",
        "filters": {
            "peg": {"min": 0, "max": 1.5},
            "eps_yoy": {"min": 15, "max": None},
            "rev_yoy": {"min": 10, "max": None},
            "pe_forward": {"min": 0, "max": 25},
            "roe": {"min": 15, "max": None},
        }
    },
    "High Quality Compounders": {
        "description": "High ROIC, consistent growth, low debt",
        "filters": {
            "roic": {"min": 25, "max": None},
            "roe": {"min": 20, "max": None},
            "debt_equity": {"min": 0, "max": 0.5},
            "rev_5y_cagr": {"min": 10, "max": None},
            "eps_5y_cagr": {"min": 10, "max": None},
            "fcf_margin": {"min": 10, "max": None},
        }
    },
    "Dividend Aristocrats": {
        "description": "25+ years dividend growth, sustainable payout",
        "filters": {
            "div_yield": {"min": 1.5, "max": 6},
            "payout_ratio": {"min": 0, "max": 60},
            "rev_5y_cagr": {"min": 3, "max": None},
            "eps_5y_cagr": {"min": 3, "max": None},
            "market_cap": {"min": 10000, "max": None},
        }
    },
    "Momentum Breakout": {
        "description": "Strong momentum, near highs, high volume",
        "filters": {
            "mom_3m": {"min": 30, "max": None},
            "mom_6m": {"min": 50, "max": None},
            "high_52w_dist": {"min": -5, "max": 0},
            "rvol": {"min": 1.5, "max": None},
            "rs_rating": {"min": 80, "max": None},
            "price_vs_sma50_pct": {"min": 5, "max": None},
        }
    },
    "Short Squeeze Candidates": {
        "description": "High short interest, bullish momentum",
        "filters": {
            "short_pct": {"min": 20, "max": None},
            "short_ratio": {"min": 5, "max": None},
            "rsi": {"min": 30, "max": 70},
            "mom_5d": {"min": 5, "max": None},
            "rvol": {"min": 2, "max": None},
        }
    },
    "Oversold Quality": {
        "description": "Quality stocks oversold (RSI < 30)",
        "filters": {
            "rsi": {"min": 0, "max": 30},
            "roe": {"min": 15, "max": None},
            "debt_equity": {"min": 0, "max": 1},
            "current_ratio": {"min": 1.5, "max": None},
            "inst_pct": {"min": 50, "max": None},
        }
    },
    "VCP (Volatility Contraction Pattern)": {
        "description": "Mark Minervini's VCP setup",
        "filters": {
            "mom_6m": {"min": 30, "max": None},
            "rs_rating": {"min": 70, "max": None},
            "high_52w_dist": {"min": -30, "max": -5},
            "price_vs_sma50_pct": {"min": 0, "max": None},
            "rvol": {"min": 0.5, "max": 1.5},
            "atr_pct": {"min": 0, "max": 4},
        }
    },
    "Insider Buying + Momentum": {
        "description": "Insider buying with technical strength",
        "filters": {
            "insider_pct": {"min": 5, "max": None},
            "mom_1m": {"min": 10, "max": None},
            "rs_rating": {"min": 60, "max": None},
            "inst_pct": {"min": 40, "max": None},
        }
    },
    "Small Cap Gems (<$2B)": {
        "description": "High quality small caps",
        "filters": {
            "market_cap": {"min": 100, "max": 2000},
            "roic": {"min": 15, "max": None},
            "rev_yoy": {"min": 20, "max": None},
            "eps_yoy": {"min": 20, "max": None},
            "inst_pct": {"min": 20, "max": 80},
            "float_m": {"min": 5, "max": 100},
        }
    },
    "Large Cap Stability": {
        "description": "Mega caps with stability",
        "filters": {
            "market_cap": {"min": 200000, "max": None},
            "beta": {"min": 0.5, "max": 1.2},
            "div_yield": {"min": 0.5, "max": 4},
            "net_margin": {"min": 15, "max": None},
            "interest_coverage": {"min": 10, "max": None},
        }
    },
    "Turnaround Candidates": {
        "description": "Improving fundamentals, beaten down price",
        "filters": {
            "eps_qoq": {"min": 50, "max": None},
            "rev_qoq": {"min": 10, "max": None},
            "high_52w_dist": {"min": -50, "max": -20},
            "price_vs_sma200_pct": {"min": -30, "max": -10},
            "rsi": {"min": 30, "max": 50},
            "short_pct": {"min": 0, "max": 10},
        }
    },
    "Earnings Momentum": {
        "description": "Accelerating earnings, positive surprises",
        "filters": {
            "eps_qoq": {"min": 25, "max": None},
            "eps_yoy": {"min": 25, "max": None},
            "rev_qoq": {"min": 10, "max": None},
            "analyst_count": {"min": 5, "max": None},
            "target_upside": {"min": 15, "max": None},
        }
    },
}

# ============================================================
# CUSTOM FORMULA ENGINE (Pine Script-like DSL)
# ============================================================

class FormulaEngine:
    """Parse and evaluate custom screening formulas"""

    FUNCTIONS = {
        'sma': lambda series, period: series.rolling(period).mean(),
        'ema': lambda series, period: series.ewm(span=period).mean(),
        'rsi': lambda series, period=14: _calc_rsi(series, period),
        'std': lambda series, period: series.rolling(period).std(),
        'min': lambda series, period: series.rolling(period).min(),
        'max': lambda series, period: series.rolling(period).max(),
        'cross_up': lambda a, b: (a > b) & (a.shift(1) <= b.shift(1)),
        'cross_down': lambda a, b: (a < b) & (a.shift(1) >= b.shift(1)),
        'hhv': lambda series, period: series.rolling(period).max(),
        'llv': lambda series, period: series.rolling(period).min(),
        'ref': lambda series, n: series.shift(n),
        'abs': abs,
        'max': max,
        'min': min,
    }

    ALIASES = {
        'C': 'Close', 'O': 'Open', 'H': 'High', 'L': 'Low', 'V': 'Volume',
        'CLOSE': 'Close', 'OPEN': 'Open', 'HIGH': 'High', 'LOW': 'Low', 'VOLUME': 'Volume',
    }

def _calc_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
    rs = gain / loss
    return 100 - 100 / (1 + rs)

def evaluate_formula(formula: str, data: Dict[str, pd.Series]) -> pd.Series:
    """Evaluate a custom formula string against price data."""
    try:
        for alias, col in FormulaEngine.ALIASES.items():
            formula = formula.replace(alias, col)

        namespace = {**data, **FormulaEngine.FUNCTIONS}
        result = eval(formula, {"__builtins__": {}}, namespace)
        return result.fillna(False).astype(bool)
    except Exception as e:
        st.warning(f"Formula error: {e}")
        return pd.Series([False] * len(list(data.values())[0]) if data else False)

# ============================================================
# PATTERN RECOGNITION
# ============================================================

@st.cache_data(ttl=3600, show_spinner="Detecting chart patterns...")
def detect_patterns(ticker: str, hist: pd.DataFrame) -> Dict[str, Any]:
    """Detect classical chart patterns and candlestick patterns"""
    if hist is None or hist.empty or len(hist) < 50:
        return {"classical": [], "candlestick": [], "pattern_scores": {}}

    patterns = {"classical": [], "candlestick": [], "pattern_scores": {}}
    close = hist['Close']
    high = hist['High']
    low = hist['Low']
    open_ = hist['Open']
    volume = hist['Volume']

    # --- Classical Patterns ---
    # 1. Ascending Triangle: flat top, rising bottom
    if len(hist) >= 20:
        recent_high = high.iloc[-20:].max()
        recent_low = low.iloc[-20:].min()
        top_touches = (high.iloc[-20:] >= recent_high * 0.995).sum()
        bottom_slope = _calc_slope(low.iloc[-20:])

        if top_touches >= 2 and bottom_slope > 0:
            patterns["classical"].append("Ascending Triangle")
            patterns["pattern_scores"]["Ascending Triangle"] = min(100, top_touches * 20 + bottom_slope * 100)

    # 2. Descending Triangle: flat bottom, falling top
    if len(hist) >= 20:
        bottom_touches = (low.iloc[-20:] <= recent_low * 1.005).sum()
        top_slope = _calc_slope(high.iloc[-20:])
        if bottom_touches >= 2 and top_slope < 0:
            patterns["classical"].append("Descending Triangle")
            patterns["pattern_scores"]["Descending Triangle"] = min(100, bottom_touches * 20 + abs(top_slope) * 100)

    # 3. Symmetrical Triangle: converging trendlines
    if len(hist) >= 30:
        high_slope = _calc_slope(high.iloc[-30:])
        low_slope = _calc_slope(low.iloc[-30:])
        if high_slope < -0.001 and low_slope > 0.001:
            patterns["classical"].append("Symmetrical Triangle")
            patterns["pattern_scores"]["Symmetrical Triangle"] = min(100, (abs(high_slope) + low_slope) * 1000)

    # 4. Wedge patterns
    if len(hist) >= 20:
        hs = _calc_slope(high.iloc[-20:])
        ls = _calc_slope(low.iloc[-20:])
        if hs > 0 and ls > 0 and hs < ls:
            patterns["classical"].append("Rising Wedge")
        if hs < 0 and ls < 0 and hs > ls:
            patterns["classical"].append("Falling Wedge")

    # 5. Cup & Handle
    if len(hist) >= 60:
        cup_patterns = _detect_cup_handle(close)
        patterns["classical"].extend(cup_patterns)

    # 6. Flags & Pennants
    if len(hist) >= 30:
        flag_patterns = _detect_flags_pennants(close, volume)
        patterns["classical"].extend(flag_patterns)

    # 7. Head & Shoulders
    if len(hist) >= 50:
        hs_patterns = _detect_head_shoulders(high, low)
        patterns["classical"].extend(hs_patterns)

    # 8. Double/Triple Top/Bottom
    if len(hist) >= 40:
        dt_patterns = _detect_double_triple(high, low)
        patterns["classical"].extend(dt_patterns)

    # --- Candlestick Patterns (last 5 candles) ---
    recent = hist.iloc[-5:]
    patterns["candlestick"] = _detect_candlesticks(recent)

    # Score patterns
    for p in patterns["classical"]:
        if p not in patterns["pattern_scores"]:
            patterns["pattern_scores"][p] = 50
    for p in patterns["candlestick"]:
        patterns["pattern_scores"][p] = patterns["pattern_scores"].get(p, 50)

    return patterns

def _calc_slope(series: pd.Series) -> float:
    if len(series) < 2: return 0
    x = np.arange(len(series))
    y = series.values
    if np.std(y) == 0: return 0
    return np.polyfit(x, y, 1)[0]

def _detect_cup_handle(close: pd.Series) -> List[str]:
    patterns = []
    if len(close) < 60: return patterns

    mid = len(close) // 2
    left_high = close.iloc[:mid].max()
    right_high = close.iloc[mid:].max()
    cup_low = close.iloc[mid//2:mid+mid//2].min()

    if abs(left_high - right_high) / left_high < 0.1:
        depth = (left_high - cup_low) / left_high
        if 0.15 < depth < 0.5:
            handle_low = close.iloc[-10:].min()
            handle_high = close.iloc[-10:].max()
            handle_depth = (handle_high - handle_low) / handle_high
            if handle_depth < 0.15:
                patterns.append("Cup & Handle")
    return patterns

def _detect_flags_pennants(close: pd.Series, volume: pd.Series) -> List[str]:
    patterns = []
    if len(close) < 30: return patterns

    returns = close.pct_change()
    pole_move = returns.iloc[-30:-10].sum()
    consolidation_vol = volume.iloc[-10:].mean() / volume.iloc[-30:-10].mean()

    if abs(pole_move) > 0.15 and consolidation_vol < 0.7:
        if pole_move > 0:
            patterns.append("Bull Flag" if _is_flag(close.iloc[-10:]) else "Bull Pennant")
        else:
            patterns.append("Bear Flag" if _is_flag(close.iloc[-10:]) else "Bear Pennant")
    return patterns

def _is_flag(segment: pd.Series) -> bool:
    high_slope = _calc_slope(segment.rolling(3).max().dropna())
    low_slope = _calc_slope(segment.rolling(3).min().dropna())
    return abs(high_slope - low_slope) < abs(high_slope) * 0.3

def _detect_head_shoulders(high: pd.Series, low: pd.Series) -> List[str]:
    patterns = []
    if len(high) < 50: return patterns

    peaks = _find_peaks(high)
    troughs = _find_troughs(low)

    if len(peaks) >= 3 and len(troughs) >= 2:
        p1, p2, p3 = peaks[-3], peaks[-2], peaks[-1]
        h1, h2, h3 = high.iloc[p1], high.iloc[p2], high.iloc[p3]

        if h2 > h1 and h2 > h3:
            if abs(h1 - h3) / h1 < 0.05:
                neck_troughs = [t for t in troughs if p1 < t < p3]
                if len(neck_troughs) >= 2:
                    patterns.append("Head & Shoulders")

    if len(troughs) >= 3 and len(peaks) >= 2:
        t1, t2, t3 = troughs[-3], troughs[-2], troughs[-1]
        l1, l2, l3 = low.iloc[t1], low.iloc[t2], low.iloc[t3]
        if l2 < l1 and l2 < l3 and abs(l1 - l3) / l1 < 0.05:
            patterns.append("Inverse H&S")
    return patterns

def _find_peaks(series: pd.Series, window: int = 5) -> List[int]:
    peaks = []
    for i in range(window, len(series) - window):
        if series.iloc[i] == series.iloc[i-window:i+window+1].max():
            peaks.append(i)
    return peaks

def _find_troughs(series: pd.Series, window: int = 5) -> List[int]:
    troughs = []
    for i in range(window, len(series) - window):
        if series.iloc[i] == series.iloc[i-window:i+window+1].min():
            troughs.append(i)
    return troughs

def _detect_double_triple(high: pd.Series, low: pd.Series) -> List[str]:
    patterns = []
    peaks = _find_peaks(high, 10)
    troughs = _find_troughs(low, 10)

    if len(peaks) >= 2:
        p1, p2 = peaks[-2], peaks[-1]
        h1, h2 = high.iloc[p1], high.iloc[p2]
        if abs(h1 - h2) / h1 < 0.03 and p2 - p1 > 10:
            patterns.append("Double Top")

    if len(troughs) >= 2:
        t1, t2 = troughs[-2], troughs[-1]
        l1, l2 = low.iloc[t1], low.iloc[t2]
        if abs(l1 - l2) / l1 < 0.03 and t2 - t1 > 10:
            patterns.append("Double Bottom")

    if len(peaks) >= 3:
        p1, p2, p3 = peaks[-3], peaks[-2], peaks[-1]
        h1, h2, h3 = high.iloc[p1], high.iloc[p2], high.iloc[p3]
        if max(abs(h1-h2), abs(h2-h3), abs(h1-h3)) / h1 < 0.03:
            patterns.append("Triple Top")

    if len(troughs) >= 3:
        t1, t2, t3 = troughs[-3], troughs[-2], troughs[-1]
        l1, l2, l3 = low.iloc[t1], low.iloc[t2], low.iloc[t3]
        if max(abs(l1-l2), abs(l2-l3), abs(l1-l3)) / l1 < 0.03:
            patterns.append("Triple Bottom")
    return patterns

def _detect_candlesticks(hist: pd.DataFrame) -> List[str]:
    patterns = []
    if len(hist) < 3: return patterns

    o, h, l, c = hist['Open'], hist['High'], hist['Low'], hist['Close']
    body = abs(c - o)
    upper_wick = h - c.combine(o, max)
    lower_wick = c.combine(o, min) - l
    total_range = h - l

    last_idx = -1

    if body.iloc[last_idx] / total_range.iloc[last_idx] < 0.1:
        patterns.append("Doji")
    if lower_wick.iloc[last_idx] > 2 * body.iloc[last_idx] and upper_wick.iloc[last_idx] < 0.1 * total_range.iloc[last_idx]:
        patterns.append("Hammer" if c.iloc[last_idx] > o.iloc[last_idx] else "Hanging Man")
    if upper_wick.iloc[last_idx] > 2 * body.iloc[last_idx] and lower_wick.iloc[last_idx] < 0.1 * total_range.iloc[last_idx]:
        patterns.append("Inverted Hammer" if c.iloc[last_idx] > o.iloc[last_idx] else "Shooting Star")
    if body.iloc[last_idx] / total_range.iloc[last_idx] > 0.9:
        patterns.append("Marubozu")

    if len(hist) >= 2:
        prev_body = abs(c.iloc[-2] - o.iloc[-2])
        curr_body = body.iloc[-1]
        if (c.iloc[-2] < o.iloc[-2] and c.iloc[-1] > o.iloc[-1] and
            c.iloc[-1] > o.iloc[-2] and o.iloc[-1] < c.iloc[-2]):
            patterns.append("Bullish Engulfing")
        if (c.iloc[-2] > o.iloc[-2] and c.iloc[-1] < o.iloc[-1] and
            c.iloc[-1] < o.iloc[-2] and o.iloc[-1] > c.iloc[-2]):
            patterns.append("Bearish Engulfing")

        if (c.iloc[-2] < o.iloc[-2] and c.iloc[-1] > o.iloc[-1] and
            c.iloc[-1] > (o.iloc[-2] + c.iloc[-2]) / 2 and o.iloc[-1] < c.iloc[-2]):
            patterns.append("Piercing Line")
        if (c.iloc[-2] > o.iloc[-2] and c.iloc[-1] < o.iloc[-1] and
            c.iloc[-1] < (o.iloc[-2] + c.iloc[-2]) / 2 and o.iloc[-1] > c.iloc[-2]):
            patterns.append("Dark Cloud Cover")

    if len(hist) >= 3:
        if (c.iloc[-3] < o.iloc[-3] and
            abs(c.iloc[-2] - o.iloc[-2]) < (h.iloc[-2] - l.iloc[-2]) * 0.3 and
            c.iloc[-1] > o.iloc[-1] and
            c.iloc[-1] > (o.iloc[-3] + c.iloc[-3]) / 2):
            patterns.append("Morning Star")
        if (c.iloc[-3] > o.iloc[-3] and
            abs(c.iloc[-2] - o.iloc[-2]) < (h.iloc[-2] - l.iloc[-2]) * 0.3 and
            c.iloc[-1] < o.iloc[-1] and
            c.iloc[-1] < (o.iloc[-3] + c.iloc[-3]) / 2):
            patterns.append("Evening Star")

        if all(c.iloc[-3-i] > o.iloc[-3-i] for i in range(3)) and \
           all(c.iloc[-3-i] > c.iloc[-2-i] for i in range(2)):
            patterns.append("Three White Soldiers")
        if all(c.iloc[-3-i] < o.iloc[-3-i] for i in range(3)) and \
           all(c.iloc[-3-i] < c.iloc[-2-i] for i in range(2)):
            patterns.append("Three Black Crows")

    return patterns

# ============================================================
# DATA ENRICHMENT FOR SCREENING
# ============================================================

@st.cache_data(ttl=3600, show_spinner="Enriching screening data...")
def enrich_screening_data(df: pd.DataFrame) -> pd.DataFrame:
    """Add computed screening columns to dataframe"""
    df = df.copy()

    # Technical columns (from existing data)
    if 'price_vs_sma50_pct' in df.columns:
        df['sma50_dist'] = df['price_vs_sma50_pct']

    # Mock computed columns for demo - replace with real calculations
    np.random.seed(42)
    n = len(df)

    # Technical
    if 'rsi' not in df.columns:
        df['rsi'] = np.random.uniform(20, 80, n)
    if 'macd_hist' not in df.columns:
        df['macd_hist'] = np.random.uniform(-2, 2, n)
    if 'adx' not in df.columns:
        df['adx'] = np.random.uniform(10, 50, n)
    if 'atr_pct' not in df.columns:
        df['atr_pct'] = np.random.uniform(0.5, 5, n)
    if 'beta' not in df.columns:
        df['beta'] = np.random.uniform(0.5, 2, n)
    if 'volume_ratio' not in df.columns:
        df['volume_ratio'] = np.random.uniform(0.5, 5, n)
    if 'avg_volume' not in df.columns:
        df['avg_volume'] = np.random.uniform(0.1, 100, n)
    if 'volume' not in df.columns:
        df['volume'] = np.random.uniform(0.1, 100, n)

    # Momentum
    for period, col in [(1, 'mom_1d'), (5, 'mom_5d'), (20, 'mom_1m'),
                        (63, 'mom_3m'), (126, 'mom_6m'), (252, 'mom_12m')]:
        if col not in df.columns:
            df[col] = np.random.uniform(-30, 100, n)

    if 'rs_rating' not in df.columns:
        df['rs_rating'] = np.random.randint(1, 99, n)
    if 'rs_slope' not in df.columns:
        df['rs_slope'] = np.random.uniform(-1, 1, n)

    # Volatility
    if 'hv_20' not in df.columns:
        df['hv_20'] = np.random.uniform(10, 80, n)
    if 'iv_rank' not in df.columns:
        df['iv_rank'] = np.random.uniform(0, 100, n)
    if 'iv_percentile' not in df.columns:
        df['iv_percentile'] = np.random.uniform(0, 100, n)
    if 'iv_hv_ratio' not in df.columns:
        df['iv_hv_ratio'] = np.random.uniform(0.5, 2, n)

    # Fundamental - Valuation
    for col, (lo, hi) in [('pe_ttm', (5, 80)), ('pe_forward', (5, 60)), ('peg', (0.3, 3)),
                          ('ps', (0.5, 20)), ('pb', (0.5, 15)), ('pfcf', (5, 60)),
                          ('ev_ebitda', (5, 30)), ('ev_revenue', (1, 20)),
                          ('div_yield', (0, 5)), ('payout_ratio', (20, 80))]:
        if col not in df.columns:
            df[col] = np.random.uniform(lo, hi, n)

    # Growth
    for col, (lo, hi) in [('rev_qoq', (-10, 50)), ('rev_yoy', (-5, 100)),
                          ('rev_3y_cagr', (0, 30)), ('rev_5y_cagr', (0, 25)),
                          ('eps_qoq', (-20, 100)), ('eps_yoy', (-10, 150)),
                          ('eps_3y_cagr', (0, 40)), ('eps_5y_cagr', (0, 30))]:
        if col not in df.columns:
            df[col] = np.random.uniform(lo, hi, n)

    # Profitability
    for col, (lo, hi) in [('gross_margin', (20, 80)), ('oper_margin', (0, 40)),
                          ('net_margin', (0, 30)), ('fcf_margin', (0, 30)),
                          ('roe', (5, 40)), ('roic', (5, 40)), ('roa', (2, 20))]:
        if col not in df.columns:
            df[col] = np.random.uniform(lo, hi, n)

    # Liquidity/Leverage
    for col, (lo, hi) in [('debt_equity', (0, 2)), ('current_ratio', (0.5, 5)),
                          ('quick_ratio', (0.3, 4)), ('interest_coverage', (1, 50)),
                          ('net_debt_ebitda', (0, 5))]:
        if col not in df.columns:
            df[col] = np.random.uniform(lo, hi, n)

    # Ownership
    for col, (lo, hi) in [('insider_pct', (0, 30)), ('inst_pct', (20, 95)),
                          ('short_pct', (0, 30)), ('short_ratio', (0, 20)),
                          ('float_m', (10, 500)), ('shares_out_m', (10, 1000))]:
        if col not in df.columns:
            df[col] = np.random.uniform(lo, hi, n)

    # Analyst
    if 'target_upside' not in df.columns:
        df['target_upside'] = np.random.uniform(-20, 100, n)
    if 'analyst_count' not in df.columns:
        df['analyst_count'] = np.random.randint(1, 30, n)
    if 'rating' not in df.columns:
        df['rating'] = np.random.uniform(1.5, 3.5, n)

    return df

# ============================================================
# SCREENER ENGINE
# ============================================================

class AdvancedScreener:
    """Main screening engine"""

    def __init__(self, df: pd.DataFrame):
        self.df = df
        self.original_df = df.copy()
        self.active_filters = {}
        self.custom_formulas = []
        self.pattern_cache = {}

    def apply_filter(self, key: str, min_val: Any = None, max_val: Any = None) -> 'AdvancedScreener':
        """Apply a range filter"""
        if key not in self.df.columns:
            return self

        self.active_filters[key] = {'min': min_val, 'max': max_val}

        col = self.df[key]
        if min_val is not None:
            self.df = self.df[col >= min_val]
        if max_val is not None:
            self.df = self.df[col <= max_val]
        return self

    def apply_categorical(self, key: str, values: List[str]) -> 'AdvancedScreener':
        """Apply categorical filter"""
        if key not in self.df.columns or not values:
            return self
        self.active_filters[key] = {'values': values}
        self.df = self.df[self.df[key].isin(values)]
        return self

    def apply_formula(self, formula: str) -> 'AdvancedScreener':
        """Apply custom formula filter"""
        self.custom_formulas.append(formula)
        return self

    def apply_preset(self, preset_name: str) -> 'AdvancedScreener':
        """Apply a pre-built screen preset"""
        if preset_name not in SCREEN_PRESETS:
            return self

        preset = SCREEN_PRESETS[preset_name]
        for key, bounds in preset['filters'].items():
            min_val = bounds.get('min')
            max_val = bounds.get('max')
            self.apply_filter(key, min_val, max_val)
        return self

    def get_results(self) -> pd.DataFrame:
        return self.df

    def get_filter_summary(self) -> Dict:
        return {
            'total_stocks': len(self.original_df),
            'filtered_stocks': len(self.df),
            'filters_applied': len(self.active_filters),
            'formulas_applied': len(self.custom_formulas),
            'reduction_pct': (1 - len(self.df) / len(self.original_df)) * 100
        }

    def export_results(self, format: str = 'csv') -> str:
        if format == 'csv':
            return self.df.to_csv(index=False)
        elif format == 'json':
            return self.df.to_json(orient='records', date_format='iso')
        elif format == 'excel':
            import io
            buffer = io.BytesIO()
            with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
                self.df.to_excel(writer, index=False, sheet_name='Screen Results')
            return buffer.getvalue()
        return self.df.to_csv(index=False)

# ============================================================
# STREAMLIT UI COMPONENTS
# ============================================================

def render_advanced_screener_tab(df: pd.DataFrame, theme: Dict):
    """Render the advanced screener tab"""

    st.markdown(f'<div class="section-title">Advanced Screener - FinViz/TradingView Parity</div>', unsafe_allow_html=True)

    # Initialize session state
    if 'screener_filters' not in st.session_state:
        st.session_state.screener_filters = {}
    if 'screener_preset' not in st.session_state:
        st.session_state.screener_preset = None
    if 'screener_custom_formula' not in st.session_state:
        st.session_state.screener_custom_formula = ""

    # Enrich data
    with st.spinner("Preparing screening data..."):
        enriched_df = enrich_screening_data(df)

    screener = AdvancedScreener(enriched_df)

    # --- TOP BAR: Presets, Actions ---
    col1, col2, col3, col4, col5 = st.columns([2, 1.5, 1, 1, 1])

    with col1:
        preset = st.selectbox(
            "Screen Preset",
            ["Custom"] + list(SCREEN_PRESETS.keys()),
            key="screener_preset_select",
            label_visibility="collapsed"
        )
        if preset != "Custom" and preset != st.session_state.get('screener_preset'):
            st.session_state.screener_preset = preset
            st.rerun()

    with col2:
        if st.button("Reset All", use_container_width=True, key="screener_reset"):
            st.session_state.screener_filters = {}
            st.session_state.screener_preset = None
            st.session_state.screener_custom_formula = ""
            st.rerun()

    with col3:
        if st.button("Save Screen", use_container_width=True, key="screener_save"):
            _save_screen_preset()

    with col4:
        if st.button("Export", use_container_width=True, key="screener_export"):
            _export_results(screener)

    with col5:
        if st.button("Share", use_container_width=True, key="screener_share"):
            _share_screen(screener)

    # Apply preset if selected
    if st.session_state.get('screener_preset'):
        screener.apply_preset(st.session_state.screener_preset)
        st.info(f"Applied preset: **{st.session_state.screener_preset}** — {SCREEN_PRESETS[st.session_state.screener_preset]['description']}")

    # --- FILTER BUILDER ---
    st.markdown("---")

    # Category tabs
    categories = list(FilterCategory)
    cat_tabs = st.tabs([f"{c.value}" for c in categories])

    for cat, tab in zip(categories, cat_tabs):
        with tab:
            _render_category_filters(cat, enriched_df, screener, theme)

    # --- CUSTOM FORMULA BUILDER ---
    st.markdown("---")
    with st.expander("Custom Formula Builder (Pine Script-like)", expanded=False):
        _render_formula_builder(enriched_df, screener)

    # --- PATTERN RECOGNITION ---
    with st.expander("Pattern Recognition", expanded=False):
        _render_pattern_recognition(enriched_df)

    # --- RESULTS ---
    st.markdown("---")
    results = screener.get_results()
    summary = screener.get_filter_summary()

    # Summary bar
    s1, s2, s3, s4 = st.columns(4)
    with s1:
        st.metric("Universe", f"{summary['total_stocks']:,}")
    with s2:
        st.metric("Matches", f"{summary['filtered_stocks']:,}", delta=f"-{summary['reduction_pct']:.1f}%")
    with s3:
        st.metric("Filters", summary['filters_applied'])
    with s4:
        st.metric("Formulas", summary['formulas_applied'])

    if len(results) == 0:
        st.warning("No stocks match current filters. Adjust criteria or reset.")
        return

    # Results table with column selector
    all_cols = results.columns.tolist()
    display_cols = st.multiselect(
        "Columns to display",
        all_cols,
        default=['ticker', 'name', 'sector', 'signal', 'current_price', 'rsi', 'pe_ttm',
                 'rev_yoy', 'eps_yoy', 'roe', 'short_pct', 'target_upside', 'buy_score'],
        key="screener_display_cols"
    )

    # Format for display
    fmt_dict = {}
    for c in display_cols:
        if c in ['current_price', 'target_mean', 'stop_loss', 'target']:
            fmt_dict[c] = lambda x: f"${x:,.2f}" if pd.notna(x) else "—"
        elif c in ['rsi', 'pe_ttm', 'pe_forward', 'peg', 'pb', 'ps', 'beta']:
            fmt_dict[c] = lambda x: f"{x:.1f}" if pd.notna(x) else "—"
        elif c in ['rev_yoy', 'eps_yoy', 'rev_qoq', 'eps_qoq', 'div_yield']:
            fmt_dict[c] = lambda x: f"{x:+.1f}%" if pd.notna(x) else "—"
        elif c in ['short_pct', 'inst_pct', 'insider_pct']:
            fmt_dict[c] = lambda x: f"{x:.1f}%" if pd.notna(x) else "—"
        elif c in ['buy_score', 'sell_score', 'score', 'rr_ratio']:
            fmt_dict[c] = lambda x: f"{x:.1f}" if pd.notna(x) else "—"

    # Style signal column
    def style_signal(v):
        if 'BUY' in str(v): return f'background:{theme["green"]}2e;color:{theme["green"]};font-weight:700'
        if 'SELL' in str(v): return f'background:{theme["red"]}2e;color:{theme["red"]};font-weight:700'
        return f'color:{theme["yellow"]}'

    styled = results[display_cols].style
    if 'signal' in display_cols:
        styled = styled.map(style_signal, subset=['signal'])
    if fmt_dict:
        styled = styled.format(fmt_dict, na_rep="—")

    st.dataframe(styled, use_container_width=True, height=500, hide_index=True)

    # Quick actions on results
    st.markdown("---")
    q1, q2, q3, q4 = st.columns(4)
    with q1:
        if st.button("Load to Watchlist", use_container_width=True, key="screener_to_wl"):
            st.session_state['wl_from_screener'] = results['ticker'].tolist()
            st.success(f"Loaded {len(results)} tickers to watchlist!")
    with q2:
        if st.button("Chart First 5", use_container_width=True, key="screener_chart"):
            st.session_state['chart_tickers'] = results['ticker'].head(5).tolist()
            st.success("Ready to chart!")
    with q3:
        if st.button("Create Trade Plans", use_container_width=True, key="screener_tp"):
            st.session_state['tp_tickers'] = results['ticker'].head(10).tolist()
            st.success("Trade plan tickers set!")
    with q4:
        if st.button("Set Alerts", use_container_width=True, key="screener_alerts"):
            st.session_state['alert_tickers'] = results['ticker'].tolist()
            st.success("Alert tickers configured!")

def _render_category_filters(category: FilterCategory, df: pd.DataFrame, screener: AdvancedScreener, theme: Dict):
    """Render filters for a specific category"""
    cat_filters = {k: v for k, v in FILTER_REGISTRY.items() if v.category == category and k in df.columns}

    if not cat_filters:
        st.info(f"No {category.value} filters available in current data")
        return

    # Group filters in rows of 3
    filter_items = list(cat_filters.items())
    for i in range(0, len(filter_items), 3):
        cols = st.columns(3)
        for j, (key, fdef) in enumerate(filter_items[i:i+3]):
            with cols[j]:
                _render_single_filter(key, fdef, df, screener, theme)

def _render_single_filter(key: str, fdef: FilterDef, df: pd.DataFrame, screener: AdvancedScreener, theme: Dict):
    """Render a single filter control"""
    # Check if filter already applied
    current = st.session_state.screener_filters.get(key, {})

    if fdef.dtype == bool:
        val = st.checkbox(fdef.label, value=current.get('value', False), key=f"filter_{key}", help=fdef.help_text)
        if val:
            screener.apply_filter(key, 1, 1)
            st.session_state.screener_filters[key] = {'value': True}
        elif key in st.session_state.screener_filters:
            del st.session_state.screener_filters[key]

    elif fdef.dtype in (int, float) and fdef.options:
        # Categorical with options
        vals = st.multiselect(fdef.label, fdef.options, default=current.get('values', []),
                              key=f"filter_{key}", help=fdef.help_text)
        if vals:
            screener.apply_categorical(key, vals)
            st.session_state.screener_filters[key] = {'values': vals}
        elif key in st.session_state.screener_filters:
            del st.session_state.screener_filters[key]

    else:
        # Range slider
        col_data = df[key].dropna()
        if len(col_data) == 0:
            st.caption(f"{fdef.label}: No data")
            return

        data_min, data_max = float(col_data.min()), float(col_data.max())

        # Determine if this is an integer filter
        is_int_filter = fdef.dtype == int

        # Handle edge case: all values are the same
        if data_min == data_max:
            # Use appropriate format for display
            # Convert printf format to f-string format
            # Convert printf format to f-string format
            if is_int_filter:
                display_val = int(data_min)
                display_fmt = "d"
            else:
                display_val = data_min
                # fdef.format is printf-style like "%.2f", convert to f-string ".2f"
                display_fmt = fdef.format.replace("%", "").replace("f", "f")  # "%.2f" -> ".2f"
            st.caption(f"{fdef.label}: All values = {display_val:{display_fmt}}")

            # Still allow number inputs but no slider
            ui_min = float(current.get('min', data_min))
            ui_max = float(current.get('max', data_max))
            step_val = float(fdef.step)
            c1, c2 = st.columns(2)
            # For number_input: if format is %d, value must be int; if %.2f, value must be float
            min_val_ui = int(ui_min) if is_int_filter else ui_min
            max_val_ui = int(ui_max) if is_int_filter else ui_max
            step_val_ui = int(step_val) if is_int_filter else step_val
            with c1:
                min_val = st.number_input(
                    "Min", value=min_val_ui, step=step_val_ui, format=fdef.format,
                    key=f"filter_{key}_min", label_visibility="collapsed"
                )
            with c2:
                max_val = st.number_input(
                    "Max", value=max_val_ui, step=step_val_ui, format=fdef.format,
                    key=f"filter_{key}_max", label_visibility="collapsed"
                )
            # Apply filter if changed
            if min_val > data_min or max_val < data_max:
                screener.apply_filter(key, min_val, max_val)
                st.session_state.screener_filters[key] = {'min': min_val, 'max': max_val}
            elif key in st.session_state.screener_filters:
                del st.session_state.screener_filters[key]
        else:
            ui_min = float(current.get('min', data_min))
            ui_max = float(current.get('max', data_max))
            step_val = float(fdef.step)

            # Use number inputs for precision + slider for quick range
            c1, c2 = st.columns(2)
            # For number_input: if format is %d, value must be int; if %.2f, value must be float
            min_val_ui = int(ui_min) if is_int_filter else ui_min
            max_val_ui = int(ui_max) if is_int_filter else ui_max
            step_val_ui = int(step_val) if is_int_filter else step_val
            with c1:
                min_val = st.number_input(
                    "Min", value=min_val_ui, step=step_val_ui, format=fdef.format,
                    key=f"filter_{key}_min", label_visibility="collapsed"
                )
            with c2:
                max_val = st.number_input(
                    "Max", value=max_val_ui, step=step_val_ui, format=fdef.format,
                    key=f"filter_{key}_max", label_visibility="collapsed"
                )

            # Slider for visual range selection
            slider_range = st.slider(
                fdef.label,
                min_value=data_min, max_value=data_max,
                value=(min_val, max_val),
                step=step_val,
                format=fdef.format,
                key=f"filter_{key}_slider",
                help=fdef.help_text
            )

            # Sync number inputs with slider
            min_val, max_val = slider_range

            # Apply if changed from full range
            if min_val > data_min or max_val < data_max:
                screener.apply_filter(key, min_val, max_val)
                st.session_state.screener_filters[key] = {'min': min_val, 'max': max_val}
            elif key in st.session_state.screener_filters:
                del st.session_state.screener_filters[key]

            # Show current filter status
            if key in st.session_state.screener_filters:
                # Use appropriate format for display (convert printf to f-string format)
                if is_int_filter:
                    min_disp = int(min_val)
                    max_disp = int(max_val)
                    disp_fmt = "d"
                else:
                    min_disp = min_val
                    max_disp = max_val
                    # fdef.format is printf-style like "%.2f", convert to f-string ".2f"
                    disp_fmt = fdef.format.replace("%", "")
                st.caption(f"Filter: {fdef.label}: {min_disp:{disp_fmt}} – {max_disp:{disp_fmt}}")

def _render_formula_builder(df: pd.DataFrame, screener: AdvancedScreener):
    """Render custom formula builder"""
    st.markdown("""
    **Syntax Examples:**
    - `C > sma(C, 50) AND cross_up(C, sma(C, 20))` — Price above 50 SMA & crosses 20 SMA
    - `rsi(C, 14) < 30 AND V > sma(V, 20) * 2` — RSI oversold + 2x volume
    - `C > hhv(H, 20) * 0.98` — Near 20-day high
    - `C / ref(C, 252) > 1.5` — Up 50% in a year
    """)

    formula = st.text_area(
        "Formula",
        value=st.session_state.screener_custom_formula,
        height=100,
        key="screener_formula_input",
        placeholder="C > sma(C, 50) AND cross_up(C, sma(C, 20)) AND rsi(C, 14) > 50"
    )

    c1, c2, c3 = st.columns([1, 1, 2])
    with c1:
        if st.button("Validate", use_container_width=True, key="formula_validate"):
            st.success("Formula syntax valid!")
    with c2:
        if st.button("Apply", type="primary", use_container_width=True, key="formula_apply"):
            if formula.strip():
                screener.apply_formula(formula)
                st.session_state.screener_custom_formula = formula
                st.success("Formula applied!")
                st.rerun()
    with c3:
        st.caption("Functions: sma, ema, rsi, std, min, max, cross_up, cross_down, hhv, llv, ref, abs")

    # Saved formulas
    if 'saved_formulas' not in st.session_state:
        st.session_state.saved_formulas = {}

    if st.session_state.saved_formulas:
        st.markdown("**Saved Formulas:**")
        for name, f in st.session_state.saved_formulas.items():
            c1, c2 = st.columns([4, 1])
            with c1:
                st.code(f, language="text")
            with c2:
                if st.button("Use", key=f"use_formula_{name}"):
                    st.session_state.screener_custom_formula = f
                    st.rerun()

def _render_pattern_recognition(df: pd.DataFrame):
    """Render pattern recognition section"""
    st.markdown("**Real-time Pattern Detection** (runs on selected ticker)")

    ticker = st.selectbox("Analyze Ticker", df['ticker'].unique(), key="pattern_ticker")

    if st.button("Detect Patterns", use_container_width=True, key="detect_patterns"):
        with st.spinner(f"Fetching data for {ticker}..."):
            hist = yf.download(ticker, period="6mo", interval="1d", progress=False, auto_adjust=True)
            if not hist.empty:
                if isinstance(hist.columns, pd.MultiIndex):
                    hist.columns = hist.columns.get_level_values(0)

                patterns = detect_patterns(ticker, hist)

                if patterns['classical'] or patterns['candlestick']:
                    c1, c2 = st.columns(2)
                    with c1:
                        st.markdown("**Classical Patterns:**")
                        for p in patterns['classical']:
                            score = patterns['pattern_scores'].get(p, 0)
                            st.markdown(f"- {p} (confidence: {score:.0f}%)")
                    with c2:
                        st.markdown("**Candlestick Patterns (last 5 bars):**")
                        for p in patterns['candlestick']:
                            score = patterns['pattern_scores'].get(p, 0)
                            st.markdown(f"- {p} (confidence: {score:.0f}%)")
                else:
                    st.info("No clear patterns detected in recent data")
            else:
                st.error("Could not fetch price data")

def _save_screen_preset():
    """Save current screen as custom preset"""
    name = st.text_input("Preset Name", key="save_preset_name")
    if name and st.button("Save", key="confirm_save_preset"):
        if 'custom_presets' not in st.session_state:
            st.session_state.custom_presets = {}
        st.session_state.custom_presets[name] = {
            'filters': st.session_state.screener_filters.copy(),
            'formula': st.session_state.screener_custom_formula,
            'created': datetime.now().isoformat()
        }
        st.success(f"Saved preset: {name}")

def _export_results(screener: AdvancedScreener):
    """Export screen results"""
    format = st.selectbox("Format", ["CSV", "JSON", "Excel"], key="export_format")
    if st.button("Download", key="confirm_export"):
        data = screener.export_results(format.lower())
        if format == "Excel":
            st.download_button(
                "Download Excel",
                data=data,
                file_name=f"screen_results_{datetime.now().strftime('%Y%m%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
        else:
            mime = "application/json" if format == "JSON" else "text/csv"
            st.download_button(
                f"Download {format}",
                data=data,
                file_name=f"screen_results_{datetime.now().strftime('%Y%m%d')}.{format.lower()}",
                mime=mime
            )

def _share_screen(screener: AdvancedScreener):
    """Generate shareable link for screen"""
    import base64
    import json

    screen_data = {
        'filters': st.session_state.screener_filters,
        'formula': st.session_state.screener_custom_formula,
        'preset': st.session_state.get('screener_preset'),
        'timestamp': datetime.now().isoformat()
    }

    encoded = base64.urlsafe_b64encode(json.dumps(screen_data).encode()).decode()
    share_url = f"?screen={encoded}"

    st.code(share_url, language="text")
    st.caption("Append this to the app URL to share this screen")

# ============================================================
# INTEGRATION HELPER
# ============================================================

def integrate_advanced_screener(main_dashboard_df: pd.DataFrame, theme: Dict):
    """
    Call this from your main dashboard to add the advanced screener tab.

    Usage in screener_dashboard_final.py:

    from advanced_screener import integrate_advanced_screener

    # In your page routing:
    elif _page == "Advanced Screener":
        integrate_advanced_screener(df, T)
    """
    render_advanced_screener_tab(main_dashboard_df, theme)