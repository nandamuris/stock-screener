"""
Risk Management Engine
======================
Professional risk management for portfolio analytics:
- VaR (Historical, Parametric, Component)
- Stress Testing (Historical + Custom scenarios)
- Concentration Limits (Single/Sector/Correlation)
- Risk Budgeting with Regime Adjustment
- Risk Snapshots for persistence
"""

from .var import (
    historical_var,
    parametric_var,
    component_var,
    cvar_historical,
    portfolio_var_decomposition,
)

from .stress import (
    stress_test,
    STRESS_SCENARIOS,
    StressScenario,
)

from .concentration import (
    check_concentration,
    CONCENTRATION_LIMITS,
    ConcentrationResult,
    LimitStatus,
)

from .budget import (
    RiskBudget,
    StrategyBudget,
    RegimeType,
    create_default_risk_budget,
)

from .snapshot import (
    RiskSnapshot,
    RiskSnapshotStore,
    get_snapshot_store,
)

__all__ = [
    # VaR
    "historical_var",
    "parametric_var",
    "component_var",
    "cvar_historical",
    # Stress
    "stress_test",
    "STRESS_SCENARIOS",
    "StressScenario",
    # Concentration
    "check_concentration",
    "CONCENTRATION_LIMITS",
    "ConcentrationResult",
    "LimitStatus",
    # Budget
    "RiskBudget",
    "StrategyBudget",
    "RegimeType",
    "create_default_risk_budget",
    # Snapshot
    "RiskSnapshot",
    "RiskSnapshotStore",
    "get_snapshot_store",
]
