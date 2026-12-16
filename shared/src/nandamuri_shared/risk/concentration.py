"""
Concentration Limits Module
===========================
Portfolio concentration checks: single name, sector, industry, correlation, factor.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from enum import Enum


class LimitStatus(Enum):
    OK = "OK"
    WARN = "WARN"
    BREACH = "BREACH"


# Default concentration limits (can be customized per portfolio)
CONCENTRATION_LIMITS = {
    "single_name": 0.10,      # Max 10% in single position
    "single_name_warn": 0.08, # Warn at 8%
    "sector": 0.25,           # Max 25% in single sector
    "sector_warn": 0.20,      # Warn at 20%
    "industry": 0.15,         # Max 15% in single industry
    "industry_warn": 0.12,    # Warn at 12%
    "factor_market_beta": 1.5, # Portfolio beta <= 1.5
    "factor_style_tilt": 0.30, # Style tilt <= 30%
    "correlation": 0.70,       # Avg pairwise correlation <= 0.7
    "correlation_warn": 0.60,  # Warn at 0.6
}


@dataclass
class LimitCheck:
    """Result of a single limit check"""
    name: str
    current: float
    limit: float
    warn_limit: Optional[float] = None
    status: LimitStatus = LimitStatus.OK
    message: str = ""
    
    def to_dict(self) -> Dict:
        return {
            'name': self.name,
            'current': self.current,
            'limit': self.limit,
            'warn_limit': self.warn_limit,
            'status': self.status.value,
            'message': self.message,
        }


@dataclass
class ConcentrationResult:
    """Complete concentration check result"""
    single_name: Dict[str, LimitCheck] = field(default_factory=dict)
    sector: Dict[str, LimitCheck] = field(default_factory=dict)
    industry: Dict[str, LimitCheck] = field(default_factory=dict)
    factor_market_beta: Optional[LimitCheck] = None
    factor_style_tilt: Optional[LimitCheck] = None
    correlation: Optional[LimitCheck] = None
    overall_status: LimitStatus = LimitStatus.OK
    
    def to_dict(self) -> Dict:
        return {
            'single_name': {k: v.to_dict() for k, v in self.single_name.items()},
            'sector': {k: v.to_dict() for k, v in self.sector.items()},
            'industry': {k: v.to_dict() for k, v in self.industry.items()},
            'factor_market_beta': self.factor_market_beta.to_dict() if self.factor_market_beta else None,
            'factor_style_tilt': self.factor_style_tilt.to_dict() if self.factor_style_tilt else None,
            'correlation': self.correlation.to_dict() if self.correlation else None,
            'overall_status': self.overall_status.value,
        }
    
    @property
    def has_breach(self) -> bool:
        return self.overall_status == LimitStatus.BREACH
    
    @property
    def has_warning(self) -> bool:
        return self.overall_status in (LimitStatus.WARN, LimitStatus.BREACH)


def check_single_name_concentration(
    positions: pd.DataFrame,
    total_value: float,
    limit: float = 0.10,
    warn_limit: float = 0.08
) -> Dict[str, LimitCheck]:
    """Check single name concentration limits."""
    results = {}
    
    for _, pos in positions.iterrows():
        weight = pos['market_value'] / total_value if total_value > 0 else 0
        ticker = pos['ticker']
        
        if weight >= limit:
            status = LimitStatus.BREACH
            msg = f"{ticker} at {weight:.1%} exceeds {limit:.0%} limit"
        elif weight >= warn_limit:
            status = LimitStatus.WARN
            msg = f"{ticker} at {weight:.1%} approaching {limit:.0%} limit"
        else:
            status = LimitStatus.OK
            msg = ""
        
        results[ticker] = LimitCheck(
            name=ticker,
            current=weight,
            limit=limit,
            warn_limit=warn_limit,
            status=status,
            message=msg
        )
    
    return results


def check_sector_concentration(
    positions: pd.DataFrame,
    total_value: float,
    limit: float = 0.25,
    warn_limit: float = 0.20
) -> Dict[str, LimitCheck]:
    """Check sector concentration limits."""
    results = {}
    
    if 'sector' not in positions.columns:
        return results
    
    sector_values = positions.groupby('sector')['market_value'].sum()
    
    for sector, value in sector_values.items():
        weight = value / total_value if total_value > 0 else 0
        
        if weight >= limit:
            status = LimitStatus.BREACH
            msg = f"{sector} at {weight:.1%} exceeds {limit:.0%} limit"
        elif weight >= warn_limit:
            status = LimitStatus.WARN
            msg = f"{sector} at {weight:.1%} approaching {limit:.0%} limit"
        else:
            status = LimitStatus.OK
            msg = ""
        
        results[sector] = LimitCheck(
            name=sector,
            current=weight,
            limit=limit,
            warn_limit=warn_limit,
            status=status,
            message=msg
        )
    
    return results


def check_industry_concentration(
    positions: pd.DataFrame,
    total_value: float,
    limit: float = 0.15,
    warn_limit: float = 0.12
) -> Dict[str, LimitCheck]:
    """Check industry concentration limits."""
    results = {}
    
    if 'industry' not in positions.columns:
        return results
    
    industry_values = positions.groupby('industry')['market_value'].sum()
    
    for industry, value in industry_values.items():
        weight = value / total_value if total_value > 0 else 0
        
        if weight >= limit:
            status = LimitStatus.BREACH
            msg = f"{industry} at {weight:.1%} exceeds {limit:.0%} limit"
        elif weight >= warn_limit:
            status = LimitStatus.WARN
            msg = f"{industry} at {weight:.1%} approaching {limit:.0%} limit"
        else:
            status = LimitStatus.OK
            msg = ""
        
        results[industry] = LimitCheck(
            name=industry,
            current=weight,
            limit=limit,
            warn_limit=warn_limit,
            status=status,
            message=msg
        )
    
    return results


def check_factor_concentration(
    positions: pd.DataFrame,
    total_value: float,
    returns: Optional[pd.DataFrame] = None,
    limits: Optional[Dict] = None
) -> Dict[str, Optional[LimitCheck]]:
    """Check factor concentration: market beta, style tilt."""
    results = {}
    
    if limits is None:
        limits = CONCENTRATION_LIMITS
    
    # Portfolio beta
    if 'beta' in positions.columns:
        weights = positions['market_value'] / total_value
        port_beta = (weights * positions['beta']).sum()
        
        beta_limit = limits.get('factor_market_beta', 1.5)
        beta_warn = beta_limit * 0.8  # Warn at 80% of limit
        
        if port_beta >= beta_limit:
            status = LimitStatus.BREACH
            msg = f"Portfolio beta {port_beta:.2f} exceeds {beta_limit:.1f}"
        elif port_beta >= beta_warn:
            status = LimitStatus.WARN
            msg = f"Portfolio beta {port_beta:.2f} approaching {beta_limit:.1f}"
        else:
            status = LimitStatus.OK
            msg = ""
        
        results['market_beta'] = LimitCheck(
            name='Market Beta',
            current=port_beta,
            limit=beta_limit,
            warn_limit=beta_warn,
            status=status,
            message=msg
        )
    else:
        results['market_beta'] = None
    
    # Style tilt (if returns available)
    # Could calculate value/growth/momentum tilts here
    results['style_tilt'] = None
    
    return results


def check_correlation_concentration(
    positions: pd.DataFrame,
    returns: pd.DataFrame,
    limit: float = 0.70,
    warn_limit: float = 0.60
) -> Optional[LimitCheck]:
    """Check average pairwise correlation."""
    if returns is None or returns.empty:
        return None
    
    # Align returns with positions
    tickers = [t for t in positions['ticker'] if t in returns.columns]
    if len(tickers) < 2:
        return None
    
    pos_returns = returns[tickers].dropna()
    if len(pos_returns) < 20:
        return None
    
    corr_matrix = pos_returns.corr()
    
    # Average pairwise correlation (excluding diagonal)
    mask = np.triu(np.ones(corr_matrix.shape), k=1).astype(bool)
    avg_corr = corr_matrix.where(mask).stack().mean()
    
    if avg_corr >= limit:
        status = LimitStatus.BREACH
        msg = f"Avg correlation {avg_corr:.2f} exceeds {limit:.2f}"
    elif avg_corr >= warn_limit:
        status = LimitStatus.WARN
        msg = f"Avg correlation {avg_corr:.2f} approaching {limit:.2f}"
    else:
        status = LimitStatus.OK
        msg = ""
    
    return LimitCheck(
        name='Avg Pairwise Correlation',
        current=float(avg_corr),
        limit=limit,
        warn_limit=warn_limit,
        status=status,
        message=msg
    )


def check_concentration(
    positions: pd.DataFrame,
    total_value: float,
    limits: Optional[Dict] = None,
    returns: Optional[pd.DataFrame] = None
) -> ConcentrationResult:
    """
    Comprehensive concentration check.
    
    Args:
        positions: DataFrame with columns ['ticker', 'market_value', 'sector', 'industry', 'beta']
        total_value: Total portfolio value
        limits: Custom limits dict (uses CONCENTRATION_LIMITS if None)
        returns: Optional returns DataFrame for correlation/factor checks
    
    Returns:
        ConcentrationResult with all checks
    """
    if limits is None:
        limits = CONCENTRATION_LIMITS
    
    result = ConcentrationResult()
    
    # Single name
    result.single_name = check_single_name_concentration(
        positions, total_value,
        limits.get('single_name', 0.10),
        limits.get('single_name_warn', 0.08)
    )
    
    # Sector
    result.sector = check_sector_concentration(
        positions, total_value,
        limits.get('sector', 0.25),
        limits.get('sector_warn', 0.20)
    )
    
    # Industry
    result.industry = check_industry_concentration(
        positions, total_value,
        limits.get('industry', 0.15),
        limits.get('industry_warn', 0.12)
    )
    
    # Factors
    factor_checks = check_factor_concentration(positions, total_value, returns, limits)
    result.factor_market_beta = factor_checks.get('market_beta')
    result.factor_style_tilt = factor_checks.get('style_tilt')
    
    # Correlation
    result.correlation = check_correlation_concentration(
        positions, returns,
        limits.get('correlation', 0.70),
        limits.get('correlation_warn', 0.60)
    ) if returns is not None else None
    
    # Determine overall status
    statuses = []
    for check_dict in [result.single_name, result.sector, result.industry]:
        statuses.extend([c.status for c in check_dict.values()])
    
    for check in [result.factor_market_beta, result.factor_style_tilt, result.correlation]:
        if check:
            statuses.append(check.status)
    
    if any(s == LimitStatus.BREACH for s in statuses):
        result.overall_status = LimitStatus.BREACH
    elif any(s == LimitStatus.WARN for s in statuses):
        result.overall_status = LimitStatus.WARN
    else:
        result.overall_status = LimitStatus.OK
    
    return result


def get_concentration_summary(result: ConcentrationResult) -> pd.DataFrame:
    """Format concentration results as summary DataFrame."""
    rows = []
    
    for name, check in result.single_name.items():
        if check.status != LimitStatus.OK:
            rows.append({
                'Type': 'Single Name',
                'Name': name,
                'Current': f"{check.current:.1%}",
                'Limit': f"{check.limit:.0%}",
                'Status': check.status.value,
                'Message': check.message
            })
    
    for name, check in result.sector.items():
        if check.status != LimitStatus.OK:
            rows.append({
                'Type': 'Sector',
                'Name': name,
                'Current': f"{check.current:.1%}",
                'Limit': f"{check.limit:.0%}",
                'Status': check.status.value,
                'Message': check.message
            })
    
    for check in [result.factor_market_beta, result.correlation]:
        if check and check.status != LimitStatus.OK:
            rows.append({
                'Type': 'Factor',
                'Name': check.name,
                'Current': f"{check.current:.2f}",
                'Limit': f"{check.limit:.2f}",
                'Status': check.status.value,
                'Message': check.message
            })
    
    return pd.DataFrame(rows) if rows else pd.DataFrame(
        columns=['Type', 'Name', 'Current', 'Limit', 'Status', 'Message']
    )
