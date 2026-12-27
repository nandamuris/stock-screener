"""
NaN Guard — safe numeric coercion helpers for scan results and dashboard data.
"""
from typing import Any, Optional
import math
import pandas as pd


def safe_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    try:
        if isinstance(value, float) and math.isnan(value):
            return default
        out = float(value)
        if math.isnan(out) or math.isinf(out):
            return default
        return out
    except (TypeError, ValueError):
        return default


def safe_int(value: Any, default: int = 0) -> int:
    return int(safe_float(value, float(default)))


def safe_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, float) and math.isnan(value):
        return default
    s = str(value).strip()
    return s if s and s.lower() != "nan" else default


def clean_series(series: pd.Series, fill: Any = 0) -> pd.Series:
    s = pd.to_numeric(series, errors="coerce")
    return s.replace([float("inf"), float("-inf")], pd.NA).fillna(fill)


def clean_df(df: pd.DataFrame, numeric_cols: Optional[list] = None) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    out = df.copy()
    cols = numeric_cols or [c for c in out.columns if pd.api.types.is_numeric_dtype(out[c])]
    for c in cols:
        out[c] = clean_series(out[c])
    return out


def notna(value: Any) -> bool:
    if value is None:
        return False
    try:
        return bool(pd.notna(value)) and not (isinstance(value, float) and math.isnan(value))
    except Exception:
        return False


__all__ = ["safe_float", "safe_int", "safe_str", "clean_series", "clean_df", "notna"]
