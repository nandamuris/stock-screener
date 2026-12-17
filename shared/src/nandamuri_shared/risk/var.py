"""
Value at Risk (VaR) Calculations
=================================
Historical, Parametric (Delta-Normal), and Component VaR.
Conditional VaR (Expected Shortfall) also included.
"""

import numpy as np
import pandas as pd
from scipy import stats
from typing import Union, Optional
import warnings

warnings.filterwarnings("ignore", category=RuntimeWarning)


def historical_var(
    returns: pd.Series,
    confidence: float = 0.95,
    portfolio_value: float = 1_000_000,
    window: Optional[int] = None
) -> float:
    """
    Historical VaR - non-parametric from empirical return distribution.
    
    Args:
        returns: Series of portfolio returns (daily)
        confidence: Confidence level (0.95, 0.99, 0.999)
        portfolio_value: Current portfolio value in dollars
        window: Lookback window (None = all data)
    
    Returns:
        VaR in dollars (negative = loss)
    """
    if len(returns) == 0:
        raise ValueError("Returns series cannot be empty")
    
    if not 0 < confidence < 1:
        raise ValueError(f"Confidence must be between 0 and 1, got {confidence}")
    
    if window is not None:
        returns = returns.tail(window)
    
    clean_returns = returns.dropna()
    if len(clean_returns) < 2:
        raise ValueError("Insufficient valid returns for VaR calculation")
    
    # Percentile of loss distribution
    percentile = (1 - confidence) * 100
    var_pct = np.percentile(clean_returns, percentile)
    
    return var_pct * portfolio_value


def cvar_historical(
    returns: pd.Series,
    confidence: float = 0.95,
    portfolio_value: float = 1_000_000,
    window: Optional[int] = None
) -> float:
    """
    Conditional VaR (Expected Shortfall) - average loss beyond VaR threshold.
    
    More conservative than VaR; captures tail risk.
    """
    if len(returns) == 0:
        raise ValueError("Returns series cannot be empty")
    
    if not 0 < confidence < 1:
        raise ValueError(f"Confidence must be between 0 and 1, got {confidence}")
    
    if window is not None:
        returns = returns.tail(window)
    
    clean_returns = returns.dropna()
    if len(clean_returns) < 2:
        raise ValueError("Insufficient valid returns for CVaR calculation")
    
    var_threshold = np.percentile(clean_returns, (1 - confidence) * 100)
    tail_returns = clean_returns[clean_returns <= var_threshold]
    
    if len(tail_returns) == 0:
        return var_threshold * portfolio_value
    
    cvar_pct = tail_returns.mean()
    return cvar_pct * portfolio_value


def parametric_var(
    weights: np.ndarray,
    cov_matrix: np.ndarray,
    confidence: float = 0.95,
    portfolio_value: float = 1_000_000
) -> float:
    """
    Parametric VaR (Delta-Normal method).
    
    Assumes returns are normally distributed.
    Portfolio variance = w' * Σ * w
    
    Args:
        weights: Portfolio weights (sum = 1)
        cov_matrix: Covariance matrix of returns
        confidence: Confidence level
        portfolio_value: Portfolio value in dollars
    
    Returns:
        VaR in dollars (negative = loss)
    """
    weights = np.asarray(weights).flatten()
    cov_matrix = np.asarray(cov_matrix)
    
    if weights.shape[0] != cov_matrix.shape[0]:
        raise ValueError(
            f"Weights length ({weights.shape[0]}) must match "
            f"covariance matrix dimension ({cov_matrix.shape[0]})"
        )
    
    if not np.isclose(weights.sum(), 1.0):
        warnings.warn(f"Weights sum to {weights.sum():.4f}, not 1.0")
    
    if not 0 < confidence < 1:
        raise ValueError(f"Confidence must be between 0 and 1, got {confidence}")
    
    # Portfolio variance: w' Σ w
    port_variance = weights.T @ cov_matrix @ weights
    
    if port_variance <= 0:
        return 0.0
    
    port_vol = np.sqrt(port_variance)
    z_score = stats.norm.ppf(confidence)
    
    # VaR = -z * σ_p * portfolio_value
    var = -z_score * port_vol * portfolio_value
    
    return var


def component_var(
    weights: np.ndarray,
    cov_matrix: np.ndarray,
    confidence: float = 0.95,
    portfolio_value: float = 1_000_000
) -> pd.Series:
    """
    Component VaR - marginal contribution of each position to portfolio VaR.
    
    Component VaR_i = Weight_i * Marginal VaR_i
    Marginal VaR_i = z * (Σw)_i / sqrt(w'Σw) * portfolio_value
    
    Sum of Component VaRs = Portfolio VaR (Euler decomposition)
    
    Args:
        weights: Portfolio weights
        cov_matrix: Covariance matrix
        confidence: Confidence level
        portfolio_value: Portfolio value
    
    Returns:
        Series of component VaRs per asset (index = asset names if provided)
    """
    weights = np.asarray(weights).flatten()
    cov_matrix = np.asarray(cov_matrix)
    
    if weights.shape[0] != cov_matrix.shape[0]:
        raise ValueError("Weights and covariance matrix dimension mismatch")
    
    if not 0 < confidence < 1:
        raise ValueError(f"Confidence must be between 0 and 1, got {confidence}")
    
    port_variance = weights.T @ cov_matrix @ weights
    if port_variance <= 0:
        return pd.Series(np.zeros_like(weights))
    
    port_vol = np.sqrt(port_variance)
    z_score = stats.norm.ppf(confidence)
    
    # Marginal VaR = z * (Σw)_i / σ_p * portfolio_value
    marginal_var = z_score * (cov_matrix @ weights) / port_vol * portfolio_value
    
    # Component VaR = Weight * Marginal VaR
    component = weights * marginal_var
    
    return pd.Series(component)


def portfolio_var_decomposition(
    weights: np.ndarray,
    cov_matrix: np.ndarray,
    confidence: float = 0.95,
    portfolio_value: float = 1_000_000,
    asset_names: Optional[list] = None
) -> dict:
    """
    Complete VaR decomposition: Portfolio, Component, Marginal, % Contribution.
    """
    port_var = parametric_var(weights, cov_matrix, confidence, portfolio_value)
    component = component_var(weights, cov_matrix, confidence, portfolio_value)
    marginal = component / weights if np.all(weights != 0) else pd.Series(np.nan, index=component.index)
    pct_contrib = component / port_var if port_var != 0 else pd.Series(np.zeros_like(component))
    
    if asset_names is not None:
        component.index = asset_names
        marginal.index = asset_names
        pct_contrib.index = asset_names
    
    return {
        'portfolio_var': port_var,
        'component_var': component,
        'marginal_var': marginal,
        'pct_contribution': pct_contrib,
        'sum_check': component.sum(),  # Should equal port_var
    }


# Convenience function for position-based input
def var_from_positions(
    positions: pd.DataFrame,
    returns: pd.DataFrame,
    confidence: float = 0.95,
    method: str = "historical"
) -> float:
    """
    Calculate portfolio VaR from positions DataFrame.
    
    Args:
        positions: DataFrame with 'ticker' and 'market_value' columns
        returns: DataFrame of returns with ticker columns
        confidence: Confidence level
        method: 'historical' or 'parametric'
    
    Returns:
        Portfolio VaR in dollars
    """
    # Align positions with returns
    common_tickers = [t for t in positions['ticker'] if t in returns.columns]
    if len(common_tickers) == 0:
        raise ValueError("No common tickers between positions and returns")
    
    pos = positions[positions['ticker'].isin(common_tickers)].copy()
    pos = pos.set_index('ticker').loc[common_tickers]
    
    weights = (pos['market_value'] / pos['market_value'].sum()).values
    portfolio_value = pos['market_value'].sum()
    
    if method == "historical":
        # Portfolio returns = weighted average of position returns
        port_returns = (returns[common_tickers] @ weights).dropna()
        return historical_var(port_returns, confidence, portfolio_value)
    
    elif method == "parametric":
        cov_matrix = returns[common_tickers].cov().values
        return parametric_var(weights, cov_matrix, confidence, portfolio_value)
    
    else:
        raise ValueError(f"Unknown method: {method}")
