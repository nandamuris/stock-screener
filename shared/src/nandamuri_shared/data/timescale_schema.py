"""
TimescaleDB Schema for Delta-Scan Pipeline
===========================================
Hypertables for price data, continuous aggregates for indicators,
scan metadata, and signal history.
"""
from datetime import datetime
from typing import Optional
from sqlalchemy import (
    create_engine, Column, String, BigInteger, DateTime, Float, Integer,
    Index, Text, UniqueConstraint, func, select, text
)
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
import os

Base = declarative_base()


# ---------------------------------------------------------------------------
# Core Tables
# ---------------------------------------------------------------------------

class PriceBar(Base):
    """Raw OHLCV bars - hypertable partitioned by time."""
    __tablename__ = 'price_bars'
    __table_args__ = (
        Index('ix_price_bars_ticker_ts', 'ticker', 'ts'),
        UniqueConstraint('ticker', 'ts', name='uq_price_bars_ticker_ts'),
        {'timescaledb_hypertable': {'time_column': 'ts', 'chunk_time_interval': '1 day'}}
    )

    ticker = Column(String(20), primary_key=True, nullable=False)
    ts = Column(DateTime(timezone=True), primary_key=True, nullable=False)
    open = Column(Float)
    high = Column(Float)
    low = Column(Float)
    close = Column(Float)
    volume = Column(BigInteger)
    vwap = Column(Float)
    trade_count = Column(Integer)
    source = Column(String(20))  # 'alpaca', 'polygon', 'yfinance'

    def __repr__(self):
        return f"<PriceBar {self.ticker} @ {self.ts} O={self.open} H={self.high} L={self.low} C={self.close} V={self.volume}>"


class ScanMetadata(Base):
    """Scan run metadata - one row per scan execution."""
    __tablename__ = 'scan_metadata'

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    run_ts = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    universe = Column(String(50))  # 'sp500', 'nasdaq100', 'russell2000', 'custom'
    tickers_requested = Column(Integer)
    tickers_scanned = Column(Integer)
    tickers_with_new_data = Column(Integer)
    new_bars_inserted = Column(Integer)
    signals_generated = Column(Integer)
    buy_signals = Column(Integer)
    sell_signals = Column(Integer)
    duration_ms = Column(Integer)
    status = Column(String(20))  # 'success', 'partial', 'failed', 'running'
    error_message = Column(Text)
    config_json = Column(Text)  # JSON of scan parameters


class ScanSignal(Base):
    """Individual signal from a scan run - append-only history."""
    __tablename__ = 'scan_signals'
    __table_args__ = (
        Index('ix_scan_signals_scan_id', 'scan_id'),
        Index('ix_scan_signals_ticker_ts', 'ticker', 'signal_ts'),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    scan_id = Column(BigInteger, nullable=False)  # FK to scan_metadata.id
    ticker = Column(String(20), nullable=False)
    signal_ts = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    signal = Column(String(10))  # 'BUY', 'SELL', 'HOLD'
    score = Column(Integer)
    phase = Column(Integer)
    entry_price = Column(Float)
    stop_loss = Column(Float)
    target_price = Column(Float)
    shares = Column(BigInteger)
    risk_dollars = Column(Float)
    risk_pct = Column(Float)
    setup_name = Column(String(50))
    phase_name = Column(String(50))
    sector = Column(String(50))
    industry = Column(String(50))
    market_cap = Column(Float)
    verdict = Column(String(50))  # 'TRUSTED', 'VETOED: reason'
    grade = Column(String(2))
    grade_points = Column(Float)
    valuation = Column(String(20))
    sector_rank = Column(String(20))
    revisions = Column(String(20))
    max_corr = Column(Float)
    avg_corr = Column(Float)
    earn_days = Column(Integer)
    ext_pct = Column(Float)
    adv_m = Column(Float)
    port_vol_delta = Column(Float)
    port_var_delta = Column(Float)
    target_1r = Column(Float)
    target_2r = Column(Float)
    target_3r = Column(Float)
    fund_grade = Column(String(2))
    fund_score = Column(Float)
    fund_reasons = Column(Text)
    created_at = Column(DateTime(timezone=True), default=func.now())


class TickerMetadata(Base):
    """Static ticker metadata - updated periodically."""
    __tablename__ = 'ticker_metadata'
    __table_args__ = (
        UniqueConstraint('ticker', name='uq_ticker_metadata_ticker'),
    )

    ticker = Column(String(20), primary_key=True)
    name = Column(String(200))
    sector = Column(String(50))
    industry = Column(String(100))
    market_cap = Column(Float)
    shares_outstanding = Column(BigInteger)
    float_shares = Column(BigInteger)
    short_pct_float = Column(Float)
    short_ratio = Column(Float)
    beta = Column(Float)
    pe_ratio = Column(Float)
    forward_pe = Column(Float)
    pb_ratio = Column(Float)
    dividend_yield = Column(Float)
    dividend_rate = Column(Float)
    earnings_date = Column(DateTime(timezone=True))
    description = Column(Text)
    website = Column(String(500))
    ceo = Column(String(100))
    employees = Column(Integer)
    exchange = Column(String(20))
    currency = Column(String(10))
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())


# ---------------------------------------------------------------------------
# Continuous Aggregates (Pre-computed Indicators)
# ---------------------------------------------------------------------------

# These would be created as TimescaleDB continuous aggregates via SQL
# Including here as reference for the migration script

CONTINUOUS_AGGREGATES_SQL = """
-- SMA 20/50/200
CREATE MATERIALIZED VIEW sma_20
WITH (timescaledb.continuous) AS
SELECT ticker, time_bucket('1 day', ts) AS bucket,
       AVG(close) AS sma_20
FROM price_bars
GROUP BY ticker, bucket
WITH NO DATA;

CREATE MATERIALIZED VIEW sma_50
WITH (timescaledb.continuous) AS
SELECT ticker, time_bucket('1 day', ts) AS bucket,
       AVG(close) AS sma_50
FROM price_bars
GROUP BY ticker, bucket
WITH NO DATA;

CREATE MATERIALIZED VIEW sma_200
WITH (timescaledb.continuous) AS
SELECT ticker, time_bucket('1 day', ts) AS bucket,
       AVG(close) AS sma_200
FROM price_bars
GROUP BY ticker, bucket
WITH NO DATA;

-- RSI 14
CREATE MATERIALIZED VIEW rsi_14
WITH (timescaledb.continuous) AS
SELECT ticker, time_bucket('1 day', ts) AS bucket,
       -- Simplified RSI calculation (would use custom aggregate in production)
       50.0 AS rsi_14
FROM price_bars
GROUP BY ticker, bucket
WITH NO DATA;

-- ATR 14 (placeholder - ATR requires window functions not supported in continuous aggregates)
-- Compute ATR in application layer or use custom TimescaleDB function
CREATE MATERIALIZED VIEW atr_14
WITH (timescaledb.continuous) AS
SELECT ticker, time_bucket('1 day', ts) AS bucket,
       0.0 AS atr_14  -- Placeholder - compute in application layer
FROM price_bars
GROUP BY ticker, bucket
WITH NO DATA;

-- Volume SMA 20
CREATE MATERIALIZED VIEW vol_sma_20
WITH (timescaledb.continuous) AS
SELECT ticker, time_bucket('1 day', ts) AS bucket,
       AVG(volume) AS vol_sma_20
FROM price_bars
GROUP BY ticker, bucket
WITH NO DATA;

-- Daily Returns
CREATE MATERIALIZED VIEW daily_returns
WITH (timescaledb.continuous) AS
SELECT ticker, time_bucket('1 day', ts) AS bucket,
       (LAST(close, ts) - FIRST(close, ts)) / FIRST(close, ts) AS ret_1d
FROM price_bars
GROUP BY ticker, bucket
WITH NO DATA;

-- Add compression policies
ALTER TABLE price_bars SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ticker'
);
SELECT add_compression_policy('price_bars', INTERVAL '7 days');

-- Refresh policies (run every 5 minutes for intraday, hourly for daily)
SELECT add_continuous_aggregate_policy('sma_20', start_offset => INTERVAL '3 days', end_offset => INTERVAL '1 hour');
SELECT add_continuous_aggregate_policy('sma_50', start_offset => INTERVAL '3 days', end_offset => INTERVAL '1 hour');
SELECT add_continuous_aggregate_policy('sma_200', start_offset => INTERVAL '3 days', end_offset => INTERVAL '1 hour');
SELECT add_continuous_aggregate_policy('rsi_14', start_offset => INTERVAL '3 days', end_offset => INTERVAL '1 hour');
SELECT add_continuous_aggregate_policy('atr_14', start_offset => INTERVAL '3 days', end_offset => INTERVAL '1 hour');
SELECT add_continuous_aggregate_policy('vol_sma_20', start_offset => INTERVAL '3 days', end_offset => INTERVAL '1 hour');
SELECT add_continuous_aggregate_policy('daily_returns', start_offset => INTERVAL '3 days', end_offset => INTERVAL '1 hour');
"""

# ---------------------------------------------------------------------------
# Database Setup
# ---------------------------------------------------------------------------

def get_database_url() -> str:
    """Build database URL from environment."""
    # First check for full DATABASE_URL
    database_url = os.getenv('DATABASE_URL')
    if database_url:
        # Convert asyncpg to psycopg2 if needed
        if database_url.startswith('postgresql+asyncpg://'):
            return database_url.replace('postgresql+asyncpg://', 'postgresql+psycopg2://', 1)
        return database_url

    # Fallback to individual env vars
    host = os.getenv('DB_HOST', 'localhost')
    port = os.getenv('DB_PORT', '5432')
    db = os.getenv('DB_NAME', 'stock_screener')
    user = os.getenv('DB_USER', 'screener')
    pwd = os.getenv('DB_PASSWORD', '')
    return f"postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{db}"


def get_async_database_url() -> str:
    # First check for full DATABASE_URL
    database_url = os.getenv('DATABASE_URL')
    if database_url:
        # Convert psycopg2 to asyncpg if needed
        if database_url.startswith('postgresql+psycopg2://'):
            return database_url.replace('postgresql+psycopg2://', 'postgresql+asyncpg://', 1)
        if database_url.startswith('postgresql://'):
            return database_url.replace('postgresql://', 'postgresql+asyncpg://', 1)
        return database_url

    # Fallback to individual env vars
    host = os.getenv('DB_HOST', 'localhost')
    port = os.getenv('DB_PORT', '5432')
    db = os.getenv('DB_NAME', 'stock_screener')
    user = os.getenv('DB_USER', 'screener')
    pwd = os.getenv('DB_PASSWORD', '')
    return f"postgresql+asyncpg://{user}:{pwd}@{host}:{port}/{db}"


def create_engine_and_session():
    """Create sync engine and session factory."""
    engine = create_engine(get_database_url(), pool_pre_ping=True)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    return engine, SessionLocal


async def create_async_engine_and_session():
    """Create async engine and session factory."""
    engine = create_async_engine(get_async_database_url(), pool_pre_ping=True)
    AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, AsyncSessionLocal


def init_timescaledb(engine) -> None:
    """Initialize TimescaleDB extension and create tables."""
    with engine.connect() as conn:
        # Enable TimescaleDB
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;"))
        conn.commit()

    # Create tables
    Base.metadata.create_all(engine)

    # Convert price_bars to hypertable
    with engine.connect() as conn:
        try:
            conn.execute(text(
                "SELECT create_hypertable('price_bars', 'ts', "
                "chunk_time_interval => INTERVAL '1 day', "
                "if_not_exists => TRUE);"
            ))
            conn.commit()
        except Exception as e:
            print(f"Hypertable creation (may already exist): {e}")

    # Create continuous aggregates
    with engine.connect() as conn:
        for stmt in CONTINUOUS_AGGREGATES_SQL.strip().split(';'):
            stmt = stmt.strip()
            if stmt:
                try:
                    conn.execute(text(stmt))
                    conn.commit()
                except Exception as e:
                    print(f"Continuous aggregate (may exist): {e}")


# ---------------------------------------------------------------------------
# Repository Classes
# ---------------------------------------------------------------------------

class PriceBarRepository:
    """Repository for price bar operations."""

    def __init__(self, session):
        self.session = session

    def upsert_bars(self, ticker: str, bars: list[dict]) -> int:
        """Bulk upsert bars using ON CONFLICT DO NOTHING.
        Returns number of newly inserted rows."""
        if not bars:
            return 0

        from sqlalchemy.dialects.postgresql import insert
        stmt = insert(PriceBar).values(bars)
        stmt = stmt.on_conflict_do_nothing(
            index_elements=['ticker', 'ts']
        )
        result = self.session.execute(stmt)
        self.session.commit()
        return result.rowcount

    def get_latest_ts(self, ticker: str) -> Optional[datetime]:
        """Get most recent timestamp for a ticker."""
        stmt = select(func.max(PriceBar.ts)).where(PriceBar.ticker == ticker)
        result = self.session.execute(stmt).scalar()
        return result

    def get_bars_since(self, ticker: str, since: datetime, limit: int = 10000) -> list[PriceBar]:
        stmt = select(PriceBar).where(
            PriceBar.ticker == ticker,
            PriceBar.ts > since
        ).order_by(PriceBar.ts).limit(limit)
        return list(self.session.execute(stmt).scalars().all())

    def get_bars_range(self, ticker: str, start: datetime, end: datetime) -> list[PriceBar]:
        stmt = select(PriceBar).where(
            PriceBar.ticker == ticker,
            PriceBar.ts >= start,
            PriceBar.ts <= end
        ).order_by(PriceBar.ts)
        return list(self.session.execute(stmt).scalars().all())


class ScanMetadataRepository:
    """Repository for scan metadata."""

    def __init__(self, session):
        self.session = session

    def create_scan(self, **kwargs) -> ScanMetadata:
        scan = ScanMetadata(**kwargs)
        self.session.add(scan)
        self.session.commit()
        self.session.refresh(scan)
        return scan

    def update_scan(self, scan_id: int, **kwargs) -> ScanMetadata:
        scan = self.session.get(ScanMetadata, scan_id)
        if scan:
            for k, v in kwargs.items():
                setattr(scan, k, v)
            self.session.commit()
            self.session.refresh(scan)
        return scan

    def get_latest_scan(self) -> Optional[ScanMetadata]:
        stmt = select(ScanMetadata).order_by(ScanMetadata.run_ts.desc()).limit(1)
        return self.session.execute(stmt).scalars().first()

    def get_scan(self, scan_id: int) -> Optional[ScanMetadata]:
        return self.session.get(ScanMetadata, scan_id)


class ScanSignalRepository:
    """Repository for scan signals."""

    def __init__(self, session):
        self.session = session

    def bulk_insert(self, signals: list[dict]) -> int:
        if not signals:
            return 0
        from sqlalchemy.dialects.postgresql import insert
        stmt = insert(ScanSignal).values(signals)
        self.session.execute(stmt)
        self.session.commit()
        return len(signals)

    def get_signals_for_scan(self, scan_id: int) -> list[ScanSignal]:
        stmt = select(ScanSignal).where(ScanSignal.scan_id == scan_id).order_by(ScanSignal.ticker)
        return list(self.session.execute(stmt).scalars().all())

    def get_latest_signals(self, ticker: str, limit: int = 10) -> list[ScanSignal]:
        stmt = select(ScanSignal).where(
            ScanSignal.ticker == ticker
        ).order_by(ScanSignal.signal_ts.desc()).limit(limit)
        return list(self.session.execute(stmt).scalars().all())


class TickerMetadataRepository:
    """Repository for ticker metadata."""

    def __init__(self, session):
        self.session = session

    def upsert(self, ticker: str, data: dict) -> TickerMetadata:
        from sqlalchemy.dialects.postgresql import insert
        data['ticker'] = ticker
        data['updated_at'] = datetime.now()
        stmt = insert(TickerMetadata).values(data)
        stmt = stmt.on_conflict_do_update(
            index_elements=['ticker'],
            set_={k: v for k, v in data.items() if k != 'ticker'}
        )
        self.session.execute(stmt)
        self.session.commit()
        return self.session.get(TickerMetadata, ticker)

    def get(self, ticker: str) -> Optional[TickerMetadata]:
        return self.session.get(TickerMetadata, ticker)

    def get_all(self) -> list[TickerMetadata]:
        stmt = select(TickerMetadata)
        return list(self.session.execute(stmt).scalars().all())