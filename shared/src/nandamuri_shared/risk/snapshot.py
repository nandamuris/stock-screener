"""
Risk Snapshot Module
====================
Persistence layer for risk metrics snapshots.
"""

import sqlite3
import json
import pandas as pd
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from pathlib import Path
import threading


@dataclass
class RiskSnapshot:
    """Single point-in-time risk snapshot"""
    timestamp: datetime
    portfolio_value: float
    cash: float
    leverage: float
    
    # VaR metrics
    var_95: float
    var_99: float
    cvar_95: float
    cvar_99: float
    
    # Drawdown
    current_drawdown: float
    max_drawdown: float
    drawdown_duration_days: int
    
    # Concentration
    single_name_max: float
    sector_max: float
    portfolio_beta: float
    avg_correlation: float
    
    # Stress tests
    stress_2008_pnl: float = 0.0
    stress_2020_pnl: float = 0.0
    stress_2022_pnl: float = 0.0
    
    # Risk budget
    total_var_budget: float = 0.0
    total_actual_var: float = 0.0
    regime: str = "Neutral"
    
    # Metadata
    positions_count: int = 0
    snapshot_id: Optional[int] = None
    
    def to_dict(self) -> Dict:
        d = asdict(self)
        d['timestamp'] = self.timestamp.isoformat()
        return d
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'RiskSnapshot':
        data = data.copy()
        data['timestamp'] = datetime.fromisoformat(data['timestamp'])
        return cls(**data)


class RiskSnapshotStore:
    """
    SQLite-based storage for risk snapshots.
    Thread-safe with connection pooling.
    """
    
    def __init__(self, db_path: str = "data/risk_snapshots.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._init_db()
    
    def _get_conn(self) -> sqlite3.Connection:
        """Get thread-local connection."""
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False,
                timeout=30.0
            )
            self._local.conn.row_factory = sqlite3.Row
        return self._local.conn
    
    def _init_db(self):
        """Initialize database schema."""
        conn = self._get_conn()
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS risk_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                portfolio_value REAL,
                cash REAL,
                leverage REAL,
                var_95 REAL,
                var_99 REAL,
                cvar_95 REAL,
                cvar_99 REAL,
                current_drawdown REAL,
                max_drawdown REAL,
                drawdown_duration_days INTEGER,
                single_name_max REAL,
                sector_max REAL,
                portfolio_beta REAL,
                avg_correlation REAL,
                stress_2008_pnl REAL,
                stress_2020_pnl REAL,
                stress_2022_pnl REAL,
                total_var_budget REAL,
                total_actual_var REAL,
                regime TEXT,
                positions_count INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            
            CREATE INDEX IF NOT EXISTS idx_snapshot_timestamp 
            ON risk_snapshots(timestamp);
            
            CREATE INDEX IF NOT EXISTS idx_snapshot_regime 
            ON risk_snapshots(regime);
        """)
        conn.commit()
    
    def save(self, snapshot: RiskSnapshot) -> int:
        """Save snapshot, return ID."""
        conn = self._get_conn()
        cursor = conn.execute("""
            INSERT INTO risk_snapshots (
                timestamp, portfolio_value, cash, leverage,
                var_95, var_99, cvar_95, cvar_99,
                current_drawdown, max_drawdown, drawdown_duration_days,
                single_name_max, sector_max, portfolio_beta, avg_correlation,
                stress_2008_pnl, stress_2020_pnl, stress_2022_pnl,
                total_var_budget, total_actual_var, regime, positions_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            snapshot.timestamp.isoformat(),
            snapshot.portfolio_value, snapshot.cash, snapshot.leverage,
            snapshot.var_95, snapshot.var_99, snapshot.cvar_95, snapshot.cvar_99,
            snapshot.current_drawdown, snapshot.max_drawdown, snapshot.drawdown_duration_days,
            snapshot.single_name_max, snapshot.sector_max, snapshot.portfolio_beta, snapshot.avg_correlation,
            snapshot.stress_2008_pnl, snapshot.stress_2020_pnl, snapshot.stress_2022_pnl,
            snapshot.total_var_budget, snapshot.total_actual_var, snapshot.regime, snapshot.positions_count
        ))
        conn.commit()
        return cursor.lastrowid
    
    def get_latest(self, limit: int = 1) -> List[RiskSnapshot]:
        """Get most recent snapshots."""
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT * FROM risk_snapshots ORDER BY timestamp DESC LIMIT ?", (limit,)
        ).fetchall()
        return [self._row_to_snapshot(row) for row in rows]
    
    def get_range(
        self,
        start: datetime,
        end: datetime,
        limit: int = 1000
    ) -> List[RiskSnapshot]:
        """Get snapshots in date range."""
        conn = self._get_conn()
        rows = conn.execute(
            """SELECT * FROM risk_snapshots 
               WHERE timestamp BETWEEN ? AND ?
               ORDER BY timestamp ASC LIMIT ?""",
            (start.isoformat(), end.isoformat(), limit)
        ).fetchall()
        return [self._row_to_snapshot(row) for row in rows]
    
    def get_by_regime(self, regime: str, limit: int = 100) -> List[RiskSnapshot]:
        """Get snapshots filtered by regime."""
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT * FROM risk_snapshots WHERE regime = ? ORDER BY timestamp DESC LIMIT ?",
            (regime, limit)
        ).fetchall()
        return [self._row_to_snapshot(row) for row in rows]
    
    def get_var_history(self, days: int = 30) -> pd.DataFrame:
        """Get VaR time series for charting."""
        conn = self._get_conn()
        start = (datetime.now() - timedelta(days=days)).isoformat()
        
        df = pd.read_sql_query("""
            SELECT timestamp, var_95, var_99, cvar_95, cvar_99,
                   portfolio_value, current_drawdown, regime
            FROM risk_snapshots
            WHERE timestamp >= ?
            ORDER BY timestamp ASC
        """, conn, params=(start,))
        
        if not df.empty:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df.set_index('timestamp', inplace=True)
        
        return df
    
    def get_concentration_history(self, days: int = 30) -> pd.DataFrame:
        """Get concentration metrics time series."""
        conn = self._get_conn()
        start = (datetime.now() - timedelta(days=days)).isoformat()
        
        df = pd.read_sql_query("""
            SELECT timestamp, single_name_max, sector_max, 
                   portfolio_beta, avg_correlation
            FROM risk_snapshots
            WHERE timestamp >= ?
            ORDER BY timestamp ASC
        """, conn, params=(start,))
        
        if not df.empty:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df.set_index('timestamp', inplace=True)
        
        return df
    
    def get_stress_history(self, days: int = 90) -> pd.DataFrame:
        """Get stress test results history."""
        conn = self._get_conn()
        start = (datetime.now() - timedelta(days=days)).isoformat()
        
        df = pd.read_sql_query("""
            SELECT timestamp, stress_2008_pnl, stress_2020_pnl, stress_2022_pnl,
                   portfolio_value
            FROM risk_snapshots
            WHERE timestamp >= ?
            ORDER BY timestamp ASC
        """, conn, params=(start,))
        
        if not df.empty:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df.set_index('timestamp', inplace=True)
                # Convert to percentages
            df['stress_2008_pct'] = df['stress_2008_pnl'] / df['portfolio_value'] * 100
            df['stress_2020_pct'] = df['stress_2020_pnl'] / df['portfolio_value'] * 100
            df['stress_2022_pct'] = df['stress_2022_pnl'] / df['portfolio_value'] * 100
        
        return df
    
    def get_regime_performance(self) -> pd.DataFrame:
        """Get average metrics by regime."""
        conn = self._get_conn()
        df = pd.read_sql_query("""
            SELECT 
                regime,
                COUNT(*) as count,
                AVG(var_95/portfolio_value*100) as avg_var_95_pct,
                AVG(current_drawdown*100) as avg_drawdown_pct,
                AVG(portfolio_beta) as avg_beta,
                AVG(avg_correlation) as avg_corr
            FROM risk_snapshots
            GROUP BY regime
        """, conn)
        return df
    
    def cleanup_old(self, keep_days: int = 365):
        """Remove snapshots older than keep_days."""
        conn = self._get_conn()
        cutoff = (datetime.now() - timedelta(days=keep_days)).isoformat()
        conn.execute("DELETE FROM risk_snapshots WHERE timestamp < ?", (cutoff,))
        conn.commit()
    
    def _row_to_snapshot(self, row: sqlite3.Row) -> RiskSnapshot:
        """Convert database row to RiskSnapshot."""
        return RiskSnapshot(
            snapshot_id=row['id'],
            timestamp=datetime.fromisoformat(row['timestamp']),
            portfolio_value=row['portfolio_value'],
            cash=row['cash'],
            leverage=row['leverage'],
            var_95=row['var_95'],
            var_99=row['var_99'],
            cvar_95=row['cvar_95'],
            cvar_99=row['cvar_99'],
            current_drawdown=row['current_drawdown'],
            max_drawdown=row['max_drawdown'],
            drawdown_duration_days=row['drawdown_duration_days'],
            single_name_max=row['single_name_max'],
            sector_max=row['sector_max'],
            portfolio_beta=row['portfolio_beta'],
            avg_correlation=row['avg_correlation'],
            stress_2008_pnl=row['stress_2008_pnl'],
            stress_2020_pnl=row['stress_2020_pnl'],
            stress_2022_pnl=row['stress_2022_pnl'],
            total_var_budget=row['total_var_budget'],
            total_actual_var=row['total_actual_var'],
            regime=row['regime'],
            positions_count=row['positions_count'],
        )
    
    def close(self):
        """Close database connection."""
        if hasattr(self._local, 'conn') and self._local.conn:
            self._local.conn.close()
            self._local.conn = None


# Global store instance (lazy initialization)
_store: Optional[RiskSnapshotStore] = None

def get_snapshot_store(db_path: str = "data/risk_snapshots.db") -> RiskSnapshotStore:
    """Get global snapshot store instance."""
    global _store
    if _store is None:
        _store = RiskSnapshotStore(db_path)
    return _store
