"""
Risk Budget Module
==================
Risk budget allocation across strategies with regime-aware adjustment.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
from copy import deepcopy


class RegimeType(Enum):
    RISK_ON = "Risk-On"
    NEUTRAL = "Neutral"
    RISK_OFF = "Risk-Off"
    HIGH_RISK = "High Risk"


# Regime adjustment factors (multipliers for risk budgets)
REGIME_ADJUSTMENTS = {
    RegimeType.RISK_ON: {
        'budget_multiplier': 1.2,
        'single_name_limit': 1.1,
        'sector_limit': 1.1,
        'leverage_target': 1.1,
    },
    RegimeType.NEUTRAL: {
        'budget_multiplier': 1.0,
        'single_name_limit': 1.0,
        'sector_limit': 1.0,
        'leverage_target': 1.0,
    },
    RegimeType.RISK_OFF: {
        'budget_multiplier': 0.7,
        'single_name_limit': 0.8,
        'sector_limit': 0.9,
        'leverage_target': 0.8,
    },
    RegimeType.HIGH_RISK: {
        'budget_multiplier': 0.5,
        'single_name_limit': 0.6,
        'sector_limit': 0.7,
        'leverage_target': 0.5,
    },
}


@dataclass
class StrategyBudget:
    """Budget allocation for a single strategy"""
    name: str
    allocation_pct: float      # Target allocation % of portfolio
    var_budget: float          # VaR budget in dollars
    max_leverage: float = 1.0  # Max leverage for this strategy
    
    # Runtime tracking
    actual_var: float = 0.0
    actual_allocation_pct: float = 0.0
    positions: List[str] = field(default_factory=list)
    
    @property
    def used_pct(self) -> float:
        """Actual VaR as % of budget"""
        if self.var_budget <= 0:
            return 0.0
        return (self.actual_var / self.var_budget) * 100
    
    @property
    def is_over(self) -> bool:
        return self.actual_var > self.var_budget
    
    @property
    def status(self) -> str:
        if self.used_pct > 110:
            return "CRITICAL"
        elif self.used_pct > 100:
            return "OVER"
        elif self.used_pct > 80:
            return "WARN"
        return "OK"
    
    def to_dict(self) -> Dict:
        return {
            'name': self.name,
            'allocation_pct': self.allocation_pct,
            'var_budget': self.var_budget,
            'actual_var': self.actual_var,
            'used_pct': self.used_pct,
            'status': self.status,
            'is_over': self.is_over,
            'max_leverage': self.max_leverage,
            'positions': self.positions,
        }


@dataclass
class RiskBudget:
    """
    Total portfolio risk budget with strategy-level allocations.
    
    Manages VaR budgets, tracks usage, and applies regime adjustments.
    """
    total_var_budget: float
    strategies: Dict[str, StrategyBudget] = field(default_factory=dict)
    regime: RegimeType = RegimeType.NEUTRAL
    regime_adjustments: Dict = field(default_factory=lambda: REGIME_ADJUSTMENTS)
    
    # Runtime
    total_actual_var: float = 0.0
    last_updated: Optional[datetime] = None
    
    def add_strategy(
        self,
        name: str,
        allocation_pct: float,
        var_budget: float,
        max_leverage: float = 1.0
    ) -> 'RiskBudget':
        """Add a strategy to the risk budget."""
        if name in self.strategies:
            raise ValueError(f"Strategy '{name}' already exists")
        
        # Apply regime adjustment
        adj = self.regime_adjustments.get(self.regime, REGIME_ADJUSTMENTS[RegimeType.NEUTRAL])
        adjusted_var = var_budget * adj['budget_multiplier']
        
        self.strategies[name] = StrategyBudget(
            name=name,
            allocation_pct=allocation_pct,
            var_budget=adjusted_var,
            max_leverage=max_leverage * adj['leverage_target'],
        )
        return self
    
    def remove_strategy(self, name: str) -> 'RiskBudget':
        """Remove a strategy."""
        if name in self.strategies:
            del self.strategies[name]
        return self
    
    def set_regime(self, regime: RegimeType) -> 'RiskBudget':
        """Change market regime and adjust all budgets."""
        self.regime = regime
        adj = self.regime_adjustments.get(regime, REGIME_ADJUSTMENTS[RegimeType.NEUTRAL])
        
        for strategy in self.strategies.values():
            # Recalculate base budget from original allocation
            base_var = strategy.var_budget / self._get_multiplier(self.regime)
            strategy.var_budget = base_var * adj['budget_multiplier']
            strategy.max_leverage = strategy.max_leverage * adj['leverage_target'] / self._get_leverage_mult(self.regime)
        
        return self
    
    def _get_multiplier(self, regime: RegimeType) -> float:
        return REGIME_ADJUSTMENTS.get(regime, {}).get('budget_multiplier', 1.0)
    
    def _get_leverage_mult(self, regime: RegimeType) -> float:
        return REGIME_ADJUSTMENTS.get(regime, {}).get('leverage_target', 1.0)
    
    def update_actual_var(self, strategy_name: str, actual_var: float) -> 'RiskBudget':
        """Update actual VaR for a strategy."""
        if strategy_name in self.strategies:
            self.strategies[strategy_name].actual_var = actual_var
            self._recalculate_totals()
        return self
    
    def update_actual_allocation(self, strategy_name: str, allocation_pct: float) -> 'RiskBudget':
        """Update actual allocation for a strategy."""
        if strategy_name in self.strategies:
            self.strategies[strategy_name].actual_allocation_pct = allocation_pct
        return self
    
    def update_positions(self, strategy_name: str, positions: List[str]) -> 'RiskBudget':
        """Update position list for a strategy."""
        if strategy_name in self.strategies:
            self.strategies[strategy_name].positions = positions
        return self
    
    def _recalculate_totals(self):
        """Recalculate portfolio-level totals."""
        self.total_actual_var = sum(s.actual_var for s in self.strategies.values())
        self.last_updated = datetime.now()
    
    def get_status(self, strategy_name: str) -> Dict:
        """Get detailed status for a strategy."""
        if strategy_name not in self.strategies:
            return {}
        
        s = self.strategies[strategy_name]
        adj = self.regime_adjustments.get(self.regime, REGIME_ADJUSTMENTS[RegimeType.NEUTRAL])
        
        return {
            'name': s.name,
            'var_budget': s.var_budget,
            'actual_var': s.actual_var,
            'used_pct': s.used_pct,
            'is_over': s.is_over,
            'status': s.status,
            'allocation_pct': s.allocation_pct,
            'actual_allocation_pct': s.actual_allocation_pct,
            'allocation_drift': s.actual_allocation_pct - s.allocation_pct,
            'max_leverage': s.max_leverage,
            'regime': self.regime.value,
            'regime_multiplier': adj['budget_multiplier'],
        }
    
    def get_portfolio_status(self) -> Dict:
        """Get overall portfolio risk status."""
        total_budget = sum(s.var_budget for s in self.strategies.values())
        total_used = sum(s.actual_var for s in self.strategies.values())
        
        over_strategies = [s.name for s in self.strategies.values() if s.is_over]
        warn_strategies = [s.name for s in self.strategies.values() if 80 < s.used_pct <= 100]
        
        return {
            'total_var_budget': total_budget,
            'total_actual_var': self.total_actual_var,
            'total_used_pct': (total_used / total_budget * 100) if total_budget > 0 else 0,
            'regime': self.regime.value,
            'regime_multiplier': self.regime_adjustments.get(self.regime, {}).get('budget_multiplier', 1.0),
            'strategies_over': over_strategies,
            'strategies_warn': warn_strategies,
            'overall_status': 'CRITICAL' if over_strategies else ('WARN' if warn_strategies else 'OK'),
            'last_updated': self.last_updated.isoformat() if self.last_updated else None,
        }
    
    def get_allocation_summary(self) -> pd.DataFrame:
        """Get strategy allocation summary as DataFrame."""
        rows = []
        for s in self.strategies.values():
            rows.append({
                'Strategy': s.name,
                'Target Alloc%': f"{s.allocation_pct:.1%}",
                'Actual Alloc%': f"{s.actual_allocation_pct:.1%}",
                'Drift': f"{s.actual_allocation_pct - s.allocation_pct:+.1%}",
                'VaR Budget': f"${s.var_budget:,.0f}",
                'Actual VaR': f"${s.actual_var:,.0f}",
                'Used%': f"{s.used_pct:.1f}%",
                'Status': s.status,
                'Max Lev': f"{s.max_leverage:.1f}x",
            })
        return pd.DataFrame(rows)
    
    def check_rebalance_needed(self, drift_threshold: float = 0.02) -> List[str]:
        """Check which strategies need rebalancing."""
        rebalance = []
        for s in self.strategies.values():
            drift = abs(s.actual_allocation_pct - s.allocation_pct)
            if drift > drift_threshold:
                rebalance.append(s.name)
        return rebalance
    
    def to_dict(self) -> Dict:
        """Serialize for storage."""
        return {
            'total_var_budget': self.total_var_budget,
            'regime': self.regime.value,
            'strategies': {name: s.to_dict() for name, s in self.strategies.items()},
            'total_actual_var': self.total_actual_var,
            'last_updated': self.last_updated.isoformat() if self.last_updated else None,
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'RiskBudget':
        """Deserialize from dict."""
        rb = cls(total_var_budget=data['total_var_budget'])
        rb.regime = RegimeType(data['regime'])
        rb.total_actual_var = data.get('total_actual_var', 0.0)
        if data.get('last_updated'):
            rb.last_updated = datetime.fromisoformat(data['last_updated'])
        
        for name, s_data in data.get('strategies', {}).items():
            s = StrategyBudget(
                name=s_data['name'],
                allocation_pct=s_data['allocation_pct'],
                var_budget=s_data['var_budget'],
                max_leverage=s_data.get('max_leverage', 1.0),
            )
            s.actual_var = s_data.get('actual_var', 0.0)
            s.actual_allocation_pct = s_data.get('actual_allocation_pct', 0.0)
            s.positions = s_data.get('positions', [])
            rb.strategies[name] = s
        
        rb._recalculate_totals()
        return rb


def create_default_risk_budget(
    portfolio_value: float,
    var_pct: float = 0.03,  # 3% portfolio VaR budget
    regime: RegimeType = RegimeType.NEUTRAL
) -> RiskBudget:
    """Create default risk budget with standard strategy allocations."""
    total_var = portfolio_value * var_pct
    
    rb = RiskBudget(total_var_budget=total_var, regime=regime)
    
    # Standard strategy allocations
    rb.add_strategy('Momentum', 0.40, total_var * 0.40, max_leverage=1.5)
    rb.add_strategy('Mean Reversion', 0.25, total_var * 0.25, max_leverage=1.0)
    rb.add_strategy('Value', 0.20, total_var * 0.20, max_leverage=1.0)
    rb.add_strategy('Hedge/Short', 0.15, total_var * 0.15, max_leverage=1.0)
    
    return rb
