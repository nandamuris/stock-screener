"""
Hierarchical Risk Parity (HRP) Portfolio Optimizer
====================================================
Lopez de Prado (2016) HRP: weights assets by their diversification benefit
instead of optimising a (singular) covariance matrix.

Pipeline:
  1. Correlation matrix from returns
  2. Distance = sqrt(0.5 * (1 - corr))
  3. Hierarchical clustering (single linkage)
  4. Quasi-diagonalisation
  5. Recursive bisection -> portfolio weights

Used to size the Trusted Signals basket: replace equal-weight with HRP weights.
"""
from typing import Dict, List, Optional

import numpy as np
import pandas as pd


def _corr_to_dist(corr: pd.DataFrame) -> pd.DataFrame:
    return np.sqrt(0.5 * (1.0 - corr))


def _linkage(dist: pd.DataFrame) -> np.ndarray:
    """Single-linkage hierarchical clustering. Returns scipy linkage matrix."""
    from scipy.cluster.hierarchy import linkage
    from scipy.spatial.distance import squareform
    condensed = squareform(dist.values, checks=False)
    return linkage(condensed, method="single")


def _quasi_diag(link: np.ndarray, T: int) -> List[int]:
    """Order assets along the dendrogram leaves."""
    link = link.astype(int)
    sort_ix = pd.Series([link[-1, 0], link[-1, 1]], dtype=int)
    num_items = link[-1, 3]

    while sort_ix.max() >= num_items:
        sort_ix.index = range(0, sort_ix.shape[0] * 2, 2)
        d = pd.Series(sort_ix.copy(), dtype=int)
        d.index = d.index // 2
        b = d[~d.index.duplicated(keep="last")]
        d = d.drop(b.index)
        sort_ix = sort_ix[~sort_ix.index.duplicated(keep="last")]
        for i in d.index:
            loc = b.index.get_loc(i)
            m = link[loc, :2].astype(int)
            out = pd.Series(m, index=[loc * 2, loc * 2 + 1])
            sort_ix = pd.concat([sort_ix, out], axis=0)
        sort_ix = sort_ix.sort_index()
        sort_ix.index = range(sort_ix.shape[0])

    return sort_ix.tolist()


def _get_ivp(cov: pd.DataFrame) -> pd.Series:
    """Inverse-variance portfolio weights."""
    ivp = 1.0 / np.diag(cov.values)
    ivp /= ivp.sum()
    return pd.Series(ivp, index=cov.index)


def _cluster_var(cov: pd.DataFrame, items) -> float:
    weights = _get_ivp(cov.loc[items, items])
    return float(weights @ cov.loc[items, items] @ weights)


def _hrp(cov: pd.DataFrame, corr: pd.DataFrame) -> pd.Series:
    dist = _corr_to_dist(corr)
    items = list(cov.index)
    link = _linkage(dist)
    sort_ix = _quasi_diag(link, len(items))
    sort_items = [items[i] for i in sort_ix]

    weights = pd.Series(1.0, index=sort_items)
    clusters = [sort_items]
    while len(clusters) > 0:
        new_clusters = []
        for cluster in clusters:
            if len(cluster) <= 1:
                continue
            half = len(cluster) // 2
            left, right = cluster[:half], cluster[half:]
            var_l = _cluster_var(cov, left)
            var_r = _cluster_var(cov, right)
            if var_l <= 0 or var_r <= 0:
                alpha = 0.5
            else:
                alpha = var_r / (var_l + var_r) if (var_l + var_r) > 0 else 0.5
            weights[left] *= alpha
            weights[right] *= 1.0 - alpha
            new_clusters.extend([left, right])
        clusters = new_clusters
    return weights


def hrp_weights(returns: pd.DataFrame, tickers: Optional[List[str]] = None) -> Optional[pd.Series]:
    """
    Compute HRP weights from a returns DataFrame (columns = tickers).
    Returns weights summing to 1.0, or None if not enough data.
    """
    if returns is None or returns.empty:
        return None
    cols = [c for c in returns.columns if c in (tickers or returns.columns)]
    if len(cols) < 2:
        return None
    rets = returns[cols].dropna()
    if len(rets) < 30:
        return None
    corr = rets.corr().clip(-1, 1)
    cov = rets.cov()
    try:
        w = _hrp(cov, corr)
    except Exception:
        # Fallback: inverse-variance
        w = _get_ivp(cov)
    w = w / w.sum()
    return w


def hrp_sizes(returns: pd.DataFrame, equity: float, prices: Dict[str, float],
              tickers: Optional[List[str]] = None) -> pd.DataFrame:
    """HRP weights → share counts for a given equity."""
    w = hrp_weights(returns, tickers)
    if w is None:
        return pd.DataFrame(columns=["ticker", "weight", "price", "shares", "value"])
    rows = []
    for t in w.index:
        price = float(prices.get(t, 0) or 0)
        value = float(w[t] * equity)
        shares = int(value / price) if price > 0 else 0
        rows.append({
            "ticker": t, "weight": float(w[t]), "price": price,
            "shares": shares, "value": shares * price,
        })
    return pd.DataFrame(rows)


def equal_weight_sizes(tickers: List[float], equity: float,
                       prices: Dict[str, float]) -> pd.DataFrame:
    rows = []
    w = 1.0 / max(len(tickers), 1)
    for t in tickers:
        price = float(prices.get(t, 0) or 0)
        value = w * equity
        shares = int(value / price) if price > 0 else 0
        rows.append({"ticker": t, "weight": w, "price": price,
                     "shares": shares, "value": shares * price})
    return pd.DataFrame(rows)


def compare_weights(returns: pd.DataFrame, tickers: List[str]) -> pd.DataFrame:
    """Equal-weight vs HRP side by side (for the Position Sizer chart)."""
    ew = pd.Series(1.0 / len(tickers), index=tickers)
    hrp = hrp_weights(returns, tickers)
    out = pd.DataFrame({"Equal Weight": ew})
    if hrp is not None:
        out["HRP Weight"] = hrp.reindex(tickers).fillna(0)
    return out
