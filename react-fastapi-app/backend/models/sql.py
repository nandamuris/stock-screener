"""SQLAlchemy ORM models for Stock Screener.

Defines all database tables:
- stocks, price_history, fundamentals
- signals, signal_daily_outcomes
- watchlists, watchlist_items
- positions
- market_breadth, sector_performance
- backtest_runs
- users
"""

from datetime import datetime
from typing import Optional, List
from decimal import Decimal

from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Date, Numeric, BigInteger,
    ForeignKey, UniqueConstraint, Index, Boolean, SmallInteger, JSON
)
from sqlalchemy.orm import relationship, Mapped, mapped_column

from core.database import Base


class Stock(Base):
    """Stock master table."""
    __tablename__ = 'stocks'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(10), unique=True, nullable=False, index=True)
    name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    sector: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    industry: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    exchange: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    fundamentals = relationship('Fundamental', back_populates='stock', cascade='all, delete-orphan')
    price_history = relationship('PriceHistory', back_populates='stock', cascade='all, delete-orphan')
    signals = relationship('Signal', back_populates='stock', cascade='all, delete-orphan')
    positions = relationship('Position', back_populates='stock', cascade='all, delete-orphan')
    watchlist_items = relationship('WatchlistItem', back_populates='stock', cascade='all, delete-orphan')

    def __repr__(self) -> str:
        return f"<Stock(ticker='{self.ticker}')>"


class PriceHistory(Base):
    """Daily OHLCV price data."""
    __tablename__ = 'price_history'

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    stock_id: Mapped[int] = mapped_column(Integer, ForeignKey('stocks.id'), nullable=False)
    date: Mapped[datetime] = mapped_column(Date, nullable=False, index=True)
    open: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    high: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    low: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    close: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    volume: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    vwap: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    adjusted_close: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)

    stock = relationship('Stock', back_populates='price_history')

    __table_args__ = (
        UniqueConstraint('stock_id', 'date', name='uix_stock_date'),
        Index('ix_price_history_stock_date', 'stock_id', 'date'),
    )

    def __repr__(self) -> str:
        return f"<PriceHistory(stock_id={self.stock_id}, date={self.date})>"


class PriceIntraday(Base):
    """Intraday price data (1min, 5min, 15min, 1h)."""
    __tablename__ = 'price_intraday'

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    stock_id: Mapped[int] = mapped_column(Integer, ForeignKey('stocks.id'), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)  # '1m', '5m', '15m', '1h'
    open: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    high: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    low: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    close: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    volume: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)

    __table_args__ = (
        UniqueConstraint('stock_id', 'timestamp', 'timeframe', name='uix_stock_ts_tf'),
        Index('ix_price_intraday_stock_ts', 'stock_id', 'timestamp', 'timeframe'),
    )


class Fundamental(Base):
    """Quarterly fundamental data."""
    __tablename__ = 'fundamentals'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    stock_id: Mapped[int] = mapped_column(Integer, ForeignKey('stocks.id'), nullable=False)
    fiscal_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    period_type: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # Q1, Q2, Q3, Q4, FY
    revenue: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    net_income: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    eps_diluted: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 4), nullable=True)
    eps_basic: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 4), nullable=True)
    shares_outstanding: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    free_cash_flow: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    operating_cash_flow: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    total_debt: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    total_equity: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    current_assets: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    current_liabilities: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    inventory: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    gross_profit: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    operating_income: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    market_cap: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    pe_ratio: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    pb_ratio: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    ps_ratio: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    debt_to_equity: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    current_ratio: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    quick_ratio: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    roe: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    roa: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    roic: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    gross_margin: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    operating_margin: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    net_margin: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    fcf_margin: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    revenue_yoy: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    revenue_qoq: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    eps_yoy: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    eps_qoq: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)

    stock = relationship('Stock', back_populates='fundamentals')

    __table_args__ = (
        UniqueConstraint('stock_id', 'fiscal_date', 'period_type', name='uix_stock_fiscal_period'),
        Index('ix_fundamentals_stock_date', 'stock_id', 'fiscal_date'),
    )


class Signal(Base):
    """Buy/sell signals with full context and outcome tracking."""
    __tablename__ = 'signals'

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    stock_id: Mapped[int] = mapped_column(Integer, ForeignKey('stocks.id'), nullable=False)
    signal_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    signal_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    signal_type: Mapped[str] = mapped_column(String(10), nullable=False)  # 'buy', 'sell'
    phase: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    score: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    entry_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    stop_loss: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    target_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    risk_reward: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)

    # Technical context
    sma_20: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    sma_50: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    sma_200: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    rsi: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)
    macd: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    macd_signal: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    volume_ratio: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)
    rs_slope: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 6), nullable=True)
    distance_50sma: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2), nullable=True)
    distance_200sma: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2), nullable=True)

    # Fundamental context
    revenue_yoy: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    eps_yoy: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    inventory_qoq: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)

    # Outcome tracking
    max_favorable_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)
    max_adverse_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)
    exit_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    exit_date: Mapped[Optional[datetime]] = mapped_column(Date, nullable=True)
    exit_reason: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)  # 'target', 'stop', 'time', 'manual'
    return_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default='open', index=True)  # 'open', 'closed', 'cancelled'
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    stock = relationship('Stock', back_populates='signals')
    daily_outcomes = relationship('SignalDailyOutcome', back_populates='signal', cascade='all, delete-orphan')

    __table_args__ = (
        UniqueConstraint('stock_id', 'signal_date', 'signal_type', name='uix_signal_stock_date_type'),
        Index('ix_signals_date_type', 'signal_date', 'signal_type'),
        Index('ix_signals_stock_date', 'stock_id', 'signal_date'),
        Index('ix_signals_status', 'status'),
    )

    def __repr__(self) -> str:
        return f"<Signal(ticker_id={self.stock_id}, type={self.signal_type}, score={self.score})>"


class SignalDailyOutcome(Base):
    """Daily outcome tracking for each signal (MFE/MAE)."""
    __tablename__ = 'signal_daily_outcomes'

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    signal_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('signals.id'), nullable=False)
    trade_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    high_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    low_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    close_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    volume: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    mfe_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)
    mae_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)

    signal = relationship('Signal', back_populates='daily_outcomes')

    __table_args__ = (
        UniqueConstraint('signal_id', 'trade_date', name='uix_signal_trade_date'),
    )


class Watchlist(Base):
    """User watchlists."""
    __tablename__ = 'watchlists'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    items = relationship('WatchlistItem', back_populates='watchlist', cascade='all, delete-orphan')


class WatchlistItem(Base):
    """Items in a watchlist."""
    __tablename__ = 'watchlist_items'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    watchlist_id: Mapped[int] = mapped_column(Integer, ForeignKey('watchlists.id', ondelete='CASCADE'), nullable=False)
    stock_id: Mapped[int] = mapped_column(Integer, ForeignKey('stocks.id'), nullable=False)
    added_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    alert_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    alert_type: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # 'above', 'below', etc.

    watchlist = relationship('Watchlist', back_populates='items')
    stock = relationship('Stock', back_populates='watchlist_items')

    __table_args__ = (
        UniqueConstraint('watchlist_id', 'stock_id', name='uix_watchlist_stock'),
    )


class Position(Base):
    """User portfolio positions."""
    __tablename__ = 'positions'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey('users.id'), nullable=True, index=True)
    stock_id: Mapped[int] = mapped_column(Integer, ForeignKey('stocks.id'), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False)
    avg_entry_price: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    entry_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    entry_date_exact: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    stop_loss: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    target_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    position_type: Mapped[str] = mapped_column(String(20), default='long')  # 'long', 'short'
    strategy_tag: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    realized_pnl: Mapped[Optional[Decimal]] = mapped_column(Numeric(16, 4), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    stock = relationship('Stock', back_populates='positions')
    user = relationship('User', back_populates='positions')


class MarketBreadth(Base):
    """Daily market breadth snapshots."""
    __tablename__ = 'market_breadth'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    date: Mapped[datetime] = mapped_column(Date, unique=True, nullable=False)
    spy_close: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4), nullable=True)
    spy_change_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)
    advancers: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    decliners: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    unchanged: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    new_highs_52w: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    new_lows_52w: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    volume_total: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    volume_up: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    volume_down: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    stocks_above_sma20: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    stocks_above_sma50: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    stocks_above_sma200: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    phase2_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)
    phase3_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)
    uptrend_ratio: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)
    vix_close: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)
    put_call_ratio: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index('ix_breadth_date', 'date'),
    )


class SectorPerformance(Base):
    """Daily sector performance snapshots."""
    __tablename__ = 'sector_performance'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    date: Mapped[datetime] = mapped_column(Date, nullable=False)
    sector: Mapped[str] = mapped_column(String(100), nullable=False)
    change_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)
    breadth_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)
    leader_ticker: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    laggard_ticker: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)

    __table_args__ = (
        UniqueConstraint('date', 'sector', name='uix_date_sector'),
        Index('ix_sector_perf_date', 'date'),
    )


class BacktestRun(Base):
    """Backtest run results."""
    __tablename__ = 'backtest_runs'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    strategy_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    params: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    start_date: Mapped[Optional[datetime]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[datetime]] = mapped_column(Date, nullable=True)
    universe: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    initial_capital: Mapped[Optional[Decimal]] = mapped_column(Numeric(16, 2), nullable=True)
    total_trades: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    win_rate: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 4), nullable=True)
    profit_factor: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)
    max_drawdown_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)
    sharpe_ratio: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)
    sortino_ratio: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)
    avg_win_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)
    avg_loss_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4), nullable=True)
    avg_hold_days: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2), nullable=True)
    results_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class User(Base):
    """User accounts."""
    __tablename__ = 'users'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    positions = relationship('Position', back_populates='user', cascade='all, delete-orphan')