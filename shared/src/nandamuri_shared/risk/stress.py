"""
Stress Testing Module
=====================
Historical scenario analysis and custom stress testing.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Union
from dataclasses import dataclass, field


@dataclass
class StressScenario:
    """Definition of a stress scenario"""
    name: str
    market_shock: float  # Market return shock (e.g., -0.20 = -20%)
    sector_shocks: Dict[str, float] = field(default_factory=dict)  # Sector-specific shocks
    factor_shocks: Dict[str, float] = field(default_factory=dict)  # Factor shocks (value, momentum, etc.)
    vol_shock: float = 1.0  # Volatility multiplier
    correlation_shock: float = 1.0  # Correlation multiplier
    description: str = ""


# Pre-defined historical stress scenarios
STRESS_SCENARIOS: Dict[str, StressScenario] = {
    "2008 Financial Crisis": StressScenario(
        name="2008 Financial Crisis",
        market_shock=-0.52,
        sector_shocks={
            "Financials": -0.70,
            "Real Estate": -0.65,
            "Consumer Discretionary": -0.55,
            "Industrials": -0.50,
            "Technology": -0.45,
            "Energy": -0.50,
            "Materials": -0.48,
            "Consumer Staples": -0.25,
            "Healthcare": -0.30,
            "Utilities": -0.20,
            "Communication Services": -0.40,
        },
        vol_shock=3.5,
        correlation_shock=1.5,
        description="S&P 500 -52%, Financials -70%, VIX > 80"
    ),
    
    "2020 COVID Crash": StressScenario(
        name="2020 COVID Crash",
        market_shock=-0.34,
        sector_shocks={
            "Energy": -0.55,
            "Financials": -0.40,
            "Industrials": -0.35,
            "Consumer Discretionary": -0.30,
            "Real Estate": -0.35,
            "Materials": -0.30,
            "Communication Services": -0.20,
            "Technology": -0.15,
            "Consumer Staples": -0.15,
            "Healthcare": -0.12,
            "Utilities": -0.10,
        },
        vol_shock=4.2,
        correlation_shock=1.3,
        description="Fastest 30% drop in history, VIX > 82"
    ),
    
    "2022 Rate Hike Cycle": StressScenario(
        name="2022 Rate Hike Cycle",
        market_shock=-0.25,
        sector_shocks={
            "Technology": -0.35,
            "Communication Services": -0.40,
            "Consumer Discretionary": -0.30,
            "Real Estate": -0.30,
            "Financials": -0.10,
            "Energy": +0.20,
            "Utilities": -0.10,
            "Consumer Staples": -0.05,
            "Healthcare": -0.05,
            "Industrials": -0.15,
            "Materials": -0.10,
        },
        vol_shock=1.8,
        correlation_shock=1.1,
        description="Fed hikes 4.25%, growth stocks hit hardest"
    ),
    
    "1987 Black Monday": StressScenario(
        name="1987 Black Monday",
        market_shock=-0.22,
        sector_shocks={
            "Financials": -0.25,
            "Industrials": -0.22,
            "Technology": -0.20,
            "Consumer Discretionary": -0.20,
            "Materials": -0.18,
            "Energy": -0.15,
            "Consumer Staples": -0.10,
            "Utilities": -0.08,
            "Healthcare": -0.10,
        },
        vol_shock=2.5,
        correlation_shock=1.4,
        description="Single day -22.6%, program trading crash"
    ),
    
    "2000 Dotcom Bubble": StressScenario(
        name="2000 Dotcom Bubble Burst",
        market_shock=-0.49,
        sector_shocks={
            "Technology": -0.78,
            "Communication Services": -0.55,
            "Consumer Discretionary": -0.35,
            "Industrials": -0.30,
            "Financials": -0.20,
            "Healthcare": -0.15,
            "Consumer Staples": -0.10,
            "Utilities": -0.05,
            "Energy": -0.10,
            "Materials": -0.15,
            "Real Estate": -0.20,
        },
        vol_shock=2.0,
        correlation_shock=1.2,
        description="NASDAQ -78%, 2.5 year bear market"
    ),
    
    "2011 Euro Debt Crisis": StressScenario(
        name="2011 Euro Debt Crisis",
        market_shock=-0.19,
        sector_shocks={
            "Financials": -0.35,
            "Industrials": -0.20,
            "Materials": -0.22,
            "Technology": -0.15,
            "Consumer Discretionary": -0.18,
            "Energy": -0.12,
            "Healthcare": -0.08,
            "Consumer Staples": -0.05,
            "Utilities": -0.03,
        },
        vol_shock=1.6,
        correlation_shock=1.2,
        description="European sovereign debt fears"
    ),
    
    "Flash Crash 2010": StressScenario(
        name="2010 Flash Crash",
        market_shock=-0.09,
        sector_shocks={},
        vol_shock=5.0,
        correlation_shock=2.0,
        description="Intraday -9% in minutes, HFT liquidity vacuum"
    ),
}


def stress_test(
    positions: pd.DataFrame,
    scenario: Union[StressScenario, Dict],
    returns: Optional[pd.DataFrame] = None
) -> Dict:
    """
    Apply stress scenario to portfolio positions.
    
    Args:
        positions: DataFrame with columns ['ticker', 'market_value', 'beta', 'sector']
        scenario: StressScenario object or dict with scenario parameters
        returns: Optional returns DataFrame for idiosyncratic risk estimation
    
    Returns:
        Dict with portfolio and position-level stress results
    """
    # Convert dict to StressScenario if needed
    if isinstance(scenario, dict):
        scenario = StressScenario(**scenario)
    
    # Validate required columns
    required = ['ticker', 'market_value']
    for col in required:
        if col not in positions.columns:
            raise ValueError(f"Positions missing required column: {col}")
    
    # Add defaults for optional columns
    if 'beta' not in positions.columns:
        positions = positions.copy()
        positions['beta'] = 1.0
    if 'sector' not in positions.columns:
        positions = positions.copy()
        positions['sector'] = 'Unknown'
    
    total_value = positions['market_value'].sum()
    weights = positions['market_value'] / total_value
    
    results = {
        'scenario_name': scenario.name,
        'portfolio_value': total_value,
        'market_shock': scenario.market_shock,
        'positions': [],
    }
    
    portfolio_pnl = 0.0
    
    for _, pos in positions.iterrows():
        ticker = pos['ticker']
        mkt_val = pos['market_value']
        beta = pos['beta']
        sector = pos['sector']
        weight = mkt_val / total_value
        
        # Base market shock adjusted for beta
        position_shock = scenario.market_shock * beta
        
        # Add sector shock if applicable
        if sector in scenario.sector_shocks:
            # Sector shock is additional to market shock
            # Blend: 70% beta*market, 30% sector-specific
            position_shock = 0.7 * position_shock + 0.3 * scenario.sector_shocks[sector]
        
        # Apply vol shock (increases magnitude of negative shocks)
        if position_shock < 0 and scenario.vol_shock > 1.0:
            position_shock *= scenario.vol_shock
        
        pnl = mkt_val * position_shock
        pnl_pct = position_shock
        
        portfolio_pnl += pnl
        
        results['positions'].append({
            'ticker': ticker,
            'market_value': mkt_val,
            'weight': weight,
            'beta': beta,
            'sector': sector,
            'shock': position_shock,
            'pnl': pnl,
            'pnl_pct': pnl_pct,
        })
    
    results['portfolio_pnl'] = portfolio_pnl
    results['portfolio_pnl_pct'] = portfolio_pnl / total_value if total_value > 0 else 0
    
    # Sector aggregation
    sector_pnl = {}
    for p in results['positions']:
        sec = p['sector']
        if sec not in sector_pnl:
            sector_pnl[sec] = {'value': 0, 'pnl': 0}
        sector_pnl[sec]['value'] += p['market_value']
        sector_pnl[sec]['pnl'] += p['pnl']
    
    results['sector_impact'] = {
        sec: {
            'value': d['value'],
            'pnl': d['pnl'],
            'pnl_pct': d['pnl'] / d['value'] if d['value'] > 0 else 0
        }
        for sec, d in sector_pnl.items()
    }
    
    return results


def run_multiple_scenarios(
    positions: pd.DataFrame,
    scenarios: Optional[Dict[str, StressScenario]] = None
) -> Dict[str, Dict]:
    """Run stress test across multiple scenarios."""
    if scenarios is None:
        scenarios = STRESS_SCENARIOS
    
    return {
        name: stress_test(positions, scenario)
        for name, scenario in scenarios.items()
    }


def create_custom_scenario(
    market_shock: float,
    sector_shocks: Optional[Dict[str, float]] = None,
    vol_shock: float = 1.0,
    name: str = "Custom Scenario"
) -> StressScenario:
    """Helper to create custom stress scenario."""
    return StressScenario(
        name=name,
        market_shock=market_shock,
        sector_shocks=sector_shocks or {},
        vol_shock=vol_shock
    )


def scenario_to_dict(scenario: StressScenario) -> Dict:
    """Serialize scenario for storage/UI."""
    return {
        'name': scenario.name,
        'market_shock': scenario.market_shock,
        'sector_shocks': scenario.sector_shocks,
        'factor_shocks': scenario.factor_shocks,
        'vol_shock': scenario.vol_shock,
        'correlation_shock': scenario.correlation_shock,
        'description': scenario.description,
    }


def dict_to_scenario(d: Dict) -> StressScenario:
    """Deserialize scenario from dict."""
    return StressScenario(**d)
