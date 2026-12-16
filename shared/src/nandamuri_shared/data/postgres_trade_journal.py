"""PostgreSQL-based trade journal - replaces SQLite version.

This module provides the same interface (init_journal, add_trade, get_trades)
but uses psycopg2 (sync) instead of asyncpg for PostgreSQL connectivity.

Install: pip install psycopg2-binary
"""
import logging
import os
import traceback
from typing import Dict, List, Optional

import psycopg2
from psycopg2.extras import RealDictCursor

logger = logging.getLogger(__name__)


class PostgreSQLTradeJournal:
    """Trade journal using PostgreSQL instead of SQLite."""

    def __init__(self, database_url: str):
        self.database_url = database_url

    def _get_conn(self):
        """Get a new database connection."""
        try:
            conn = psycopg2.connect(self.database_url, cursor_factory=RealDictCursor)
            return conn
        except Exception as e:
            logger.error(f"PostgreSQL connection error: {e}")
            traceback.print_exc()
            return None

    def init_journal(self) -> None:
        """Initialize the trades table if it doesn't exist."""
        conn = self._get_conn()
        if conn is None:
            return
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS trades (
                        id SERIAL PRIMARY KEY,
                        ticker TEXT NOT NULL,
                        entry_date TEXT,
                        exit_date TEXT,
                        entry_price REAL,
                        exit_price REAL,
                        shares INTEGER,
                        direction TEXT,  -- LONG/SHORT
                        strategy TEXT,
                        pnl REAL,
                        pnl_pct REAL,
                        mae REAL,  -- Max Adverse Excursion
                        mfe REAL,  -- Max Favorable Excursion
                        notes TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                conn.commit()
            logger.info("Trade journal table initialized in PostgreSQL")
        finally:
            conn.close()

    def add_trade(
        self,
        ticker: str,
        entry_date: Optional[str],
        exit_date: Optional[str],
        entry_price: float,
        exit_price: float,
        shares: int,
        direction: str,  # LONG/SHORT
        strategy: str,
        notes: str = "",
    ) -> Optional[int]:
        """Add a trade to the journal. Returns the generated trade ID."""
        conn = self._get_conn()
        if conn is None:
            return None
        try:
            pnl = (exit_price - entry_price) * shares if direction == 'LONG' else (entry_price - exit_price) * shares
            pnl_pct = (pnl / (entry_price * shares)) * 100 if entry_price * shares > 0 else 0

            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO trades (
                        ticker, entry_date, exit_date, entry_price, exit_price,
                        shares, direction, strategy, pnl, pnl_pct, notes
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                """, (ticker, entry_date, exit_date, entry_price, exit_price,
                      shares, direction, strategy, pnl, pnl_pct, notes))
                trade_id = cur.fetchone()[0]
                conn.commit()
            logger.info(f"Trade added: ID={trade_id}, ticker={ticker}, pnl={pnl:.2f}")
            return trade_id
        except Exception as e:
            logger.error(f"Error adding trade: {e}")
            conn.rollback()
            return None
        finally:
            conn.close()

    def get_trades(self) -> List[Dict]:
        """Get all trades, ordered by entry_date descending."""
        conn = self._get_conn()
        if conn is None:
            return []
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM trades ORDER BY entry_date DESC")
                rows = cur.fetchall()
            trades = []
            for row in rows:
                trades.append({
                    'id': row['id'],
                    'ticker': row['ticker'],
                    'entry_date': str(row['entry_date']) if row['entry_date'] else None,
                    'exit_date': str(row['exit_date']) if row['exit_date'] else None,
                    'entry_price': float(row['entry_price']) if row['entry_price'] else None,
                    'exit_price': float(row['exit_price']) if row['exit_price'] else None,
                    'shares': row['shares'],
                    'direction': row['direction'],
                    'strategy': row['strategy'],
                    'pnl': float(row['pnl']) if row['pnl'] else None,
                    'pnl_pct': float(row['pnl_pct']) if row['pnl_pct'] else None,
                    'mae': float(row['mae']) if row['mae'] else None,
                    'mfe': float(row['mfe']) if row['mfe'] else None,
                    'notes': row['notes'],
                    'created_at': str(row['created_at']) if row['created_at'] else None,
                })
            return trades
        except Exception as e:
            logger.error(f"Error getting trades: {e}")
            return []
        finally:
            conn.close()

    async def close(self) -> None:
        """Close is a no-op for sync psycopg2; kept for interface compatibility."""
        pass
