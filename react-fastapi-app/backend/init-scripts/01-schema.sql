-- ============================================================================
-- STOCK SCREENER DATABASE SCHEMA
-- ============================================================================
-- This script initializes all tables and indexes for the stock screener.
-- Run on fresh PostgreSQL instance.
-- ============================================================================

-- Enable extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";
CREATE EXTENSION IF NOT EXISTS "btree_gin";
CREATE EXTENSION IF NOT EXISTS "timescaledb" CASCADE;
CREATE EXTENSION IF NOT EXISTS "vector";

-- ============================================================================
-- STOCKS MASTER
-- ============================================================================
CREATE TABLE stocks (
    id          SERIAL PRIMARY KEY,
    ticker      VARCHAR(10) UNIQUE NOT NULL,
    name        VARCHAR(200),
    sector      VARCHAR(100),
    industry    VARCHAR(100),
    exchange    VARCHAR(20),
    is_active   BOOLEAN DEFAULT true,
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    updated_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_stocks_ticker ON stocks(ticker);
CREATE INDEX idx_stocks_sector ON stocks(sector);

-- ============================================================================
-- DAILY PRICE HISTORY (partitioned by month for performance)
-- ============================================================================
CREATE TABLE price_history (
    id              BIGSERIAL,
    stock_id        INT NOT NULL REFERENCES stocks(id),
    date            DATE NOT NULL,
    open            NUMERIC(12, 4),
    high            NUMERIC(12, 4),
    low             NUMERIC(12, 4),
    close           NUMERIC(12, 4),
    volume          BIGINT,
    vwap            NUMERIC(12, 4),
    adjusted_close  NUMERIC(12, 4),
    PRIMARY KEY (id, date)
) PARTITION BY RANGE (date);

-- Create monthly partitions for current year + next 2 years
DO $$
DECLARE
    start_year INT := EXTRACT(YEAR FROM CURRENT_DATE)::INT;
    end_year INT := start_year + 2;
    y INT;
    m INT;
    partition_name TEXT;
    start_date DATE;
    end_date DATE;
BEGIN
    FOR y IN start_year..end_year LOOP
        FOR m IN 1..12 LOOP
            start_date := MAKE_DATE(y, m, 1);
            end_date := start_date + INTERVAL '1 month';
            partition_name := 'price_history_y' || y || 'm' || LPAD(m::TEXT, 2, '0');
            EXECUTE format(
                'CREATE TABLE IF NOT EXISTS %I PARTITION OF price_history FOR VALUES FROM (%L) TO (%L)',
                partition_name, start_date, end_date
            );
        END LOOP;
    END LOOP;
END $$;

CREATE INDEX idx_price_history_stock_date ON price_history (stock_id, date DESC);

-- ============================================================================
-- INTRADAY PRICES
-- ============================================================================
CREATE TABLE price_intraday (
    id          BIGSERIAL PRIMARY KEY,
    stock_id    INT REFERENCES stocks(id),
    timestamp   TIMESTAMPTZ NOT NULL,
    timeframe   VARCHAR(10) NOT NULL,
    open        NUMERIC(12, 4),
    high        NUMERIC(12, 4),
    low         NUMERIC(12, 4),
    close       NUMERIC(12, 4),
    volume      BIGINT,
    UNIQUE(stock_id, timestamp, timeframe)
);

CREATE INDEX idx_price_intraday_stock_ts ON price_intraday (stock_id, timestamp DESC, timeframe);

-- ============================================================================
-- FUNDAMENTALS (QUARTERLY)
-- ============================================================================
CREATE TABLE fundamentals (
    id                      SERIAL PRIMARY KEY,
    stock_id                INT REFERENCES stocks(id),
    fiscal_date             DATE NOT NULL,
    period_type             VARCHAR(10),
    revenue                 BIGINT,
    net_income              BIGINT,
    eps_diluted             NUMERIC(10, 4),
    eps_basic               NUMERIC(10, 4),
    shares_outstanding      BIGINT,
    free_cash_flow          BIGINT,
    operating_cash_flow     BIGINT,
    total_debt              BIGINT,
    total_equity            BIGINT,
    current_assets          BIGINT,
    current_liabilities     BIGINT,
    inventory               BIGINT,
    gross_profit            BIGINT,
    operating_income        BIGINT,
    market_cap              BIGINT,
    pe_ratio                NUMERIC(10, 2),
    pb_ratio                NUMERIC(10, 2),
    ps_ratio                NUMERIC(10, 2),
    debt_to_equity          NUMERIC(10, 2),
    current_ratio           NUMERIC(10, 2),
    quick_ratio             NUMERIC(10, 2),
    roe                     NUMERIC(10, 2),
    roa                     NUMERIC(10, 2),
    roic                    NUMERIC(10, 2),
    gross_margin            NUMERIC(10, 2),
    operating_margin        NUMERIC(10, 2),
    net_margin              NUMERIC(10, 2),
    fcf_margin              NUMERIC(10, 2),
    revenue_yoy             NUMERIC(10, 2),
    revenue_qoq             NUMERIC(10, 2),
    eps_yoy                 NUMERIC(10, 2),
    eps_qoq                 NUMERIC(10, 2),
    UNIQUE(stock_id, fiscal_date, period_type)
);

CREATE INDEX idx_fundamentals_stock_date ON fundamentals (stock_id, fiscal_date DESC);

-- ============================================================================
-- SIGNALS (BUY/SELL) WITH FULL CONTEXT
-- ============================================================================
CREATE TABLE signals (
    id                      BIGSERIAL PRIMARY KEY,
    stock_id                INT REFERENCES stocks(id),
    signal_date             DATE NOT NULL,
    signal_time             TIMESTAMPTZ NOT NULL,
    signal_type             VARCHAR(10) NOT NULL,
    phase                   SMALLINT,
    score                   SMALLINT,
    entry_price             NUMERIC(12, 4),
    stop_loss               NUMERIC(12, 4),
    target_price            NUMERIC(12, 4),
    risk_reward             NUMERIC(6, 2),
    -- Technical context
    sma_20                  NUMERIC(12, 4),
    sma_50                  NUMERIC(12, 4),
    sma_200                 NUMERIC(12, 4),
    rsi                     NUMERIC(6, 2),
    macd                    NUMERIC(12, 4),
    macd_signal             NUMERIC(12, 4),
    volume_ratio            NUMERIC(6, 2),
    rs_slope                NUMERIC(10, 6),
    distance_50sma          NUMERIC(8, 2),
    distance_200sma         NUMERIC(8, 2),
    -- Fundamental context
    revenue_yoy             NUMERIC(10, 2),
    eps_yoy                 NUMERIC(10, 2),
    inventory_qoq           NUMERIC(10, 2),
    -- Outcome tracking
    max_favorable_pct       NUMERIC(8, 4),
    max_adverse_pct         NUMERIC(8, 4),
    exit_price              NUMERIC(12, 4),
    exit_date               DATE,
    exit_reason             VARCHAR(30),
    return_pct              NUMERIC(8, 4),
    status                  VARCHAR(20) DEFAULT 'open',
    acknowledged            BOOLEAN DEFAULT FALSE,
    acknowledged_at         TIMESTAMPTZ,
    created_at              TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_signals_date_type ON signals (signal_date DESC, signal_type);
CREATE INDEX idx_signals_stock_date ON signals (stock_id, signal_date DESC);
CREATE INDEX idx_signals_status ON signals (status);
CREATE INDEX idx_signals_score ON signals (score DESC);

-- ============================================================================
-- SIGNAL DAILY OUTCOMES (MFE/MAE tracking)
-- ============================================================================
CREATE TABLE signal_daily_outcomes (
    id                  BIGSERIAL PRIMARY KEY,
    signal_id           BIGINT REFERENCES signals(id),
    trade_date          DATE NOT NULL,
    high_price          NUMERIC(12, 4),
    low_price           NUMERIC(12, 4),
    close_price         NUMERIC(12, 4),
    volume              BIGINT,
    mfe_pct             NUMERIC(8, 4),
    mae_pct             NUMERIC(8, 4),
    UNIQUE(signal_id, trade_date)
);

-- ============================================================================
-- WATCHLISTS
-- ============================================================================
CREATE TABLE watchlists (
    id          SERIAL PRIMARY KEY,
    user_id     INT,
    name        VARCHAR(100) NOT NULL,
    description TEXT,
    is_default  BOOLEAN DEFAULT FALSE,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE watchlist_items (
    id              SERIAL PRIMARY KEY,
    watchlist_id    INT REFERENCES watchlists(id) ON DELETE CASCADE,
    stock_id        INT REFERENCES stocks(id),
    added_at        TIMESTAMPTZ DEFAULT NOW(),
    notes           TEXT,
    alert_price     NUMERIC(12, 4),
    alert_type      VARCHAR(20),
    UNIQUE(watchlist_id, stock_id)
);

-- ============================================================================
-- POSITIONS (PORTFOLIO)
-- ============================================================================
CREATE TABLE positions (
    id                  SERIAL PRIMARY KEY,
    user_id             INT,
    stock_id            INT REFERENCES stocks(id),
    quantity            NUMERIC(16, 4) NOT NULL,
    avg_entry_price     NUMERIC(12, 4) NOT NULL,
    entry_date          DATE NOT NULL,
    entry_date_exact    TIMESTAMPTZ,
    stop_loss           NUMERIC(12, 4),
    target_price        NUMERIC(12, 4),
    position_type       VARCHAR(20) DEFAULT 'long',
    strategy_tag        VARCHAR(50),
    notes               TEXT,
    is_open             BOOLEAN DEFAULT TRUE,
    closed_at           TIMESTAMPTZ,
    closed_price        NUMERIC(12, 4),
    realized_pnl        NUMERIC(16, 4),
    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- MARKET BREADTH
-- ============================================================================
CREATE TABLE market_breadth (
    id                      SERIAL PRIMARY KEY,
    date                    DATE UNIQUE NOT NULL,
    spy_close               NUMERIC(12, 4),
    spy_change_pct          NUMERIC(8, 4),
    advancers               INT,
    decliners               INT,
    unchanged               INT,
    new_highs_52w           INT,
    new_lows_52w            INT,
    volume_total            BIGINT,
    volume_up               BIGINT,
    volume_down             BIGINT,
    stocks_above_sma20      INT,
    stocks_above_sma50      INT,
    stocks_above_sma200     INT,
    phase2_pct              NUMERIC(6, 2),
    phase3_pct              NUMERIC(6, 2),
    uptrend_ratio           NUMERIC(6, 2),
    vix_close               NUMERIC(8, 4),
    put_call_ratio          NUMERIC(8, 4),
    created_at              TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_breadth_date ON market_breadth (date DESC);

-- ============================================================================
-- SECTOR PERFORMANCE
-- ============================================================================
CREATE TABLE sector_performance (
    id              SERIAL PRIMARY KEY,
    date            DATE NOT NULL,
    sector          VARCHAR(100) NOT NULL,
    change_pct      NUMERIC(8, 4),
    breadth_pct     NUMERIC(6, 2),
    leader_ticker   VARCHAR(10),
    laggard_ticker  VARCHAR(10),
    UNIQUE(date, sector)
);

CREATE INDEX idx_sector_perf_date ON sector_performance (date DESC);

-- ============================================================================
-- BACKTEST RUNS
-- ============================================================================
CREATE TABLE backtest_runs (
    id                  SERIAL PRIMARY KEY,
    user_id             INT,
    name                VARCHAR(200),
    strategy_name       VARCHAR(100),
    params              JSONB,
    start_date          DATE,
    end_date            DATE,
    universe            VARCHAR(50),
    initial_capital     NUMERIC(16, 2),
    total_trades        INT,
    win_rate            NUMERIC(6, 4),
    profit_factor       NUMERIC(8, 4),
    max_drawdown_pct    NUMERIC(8, 4),
    sharpe_ratio        NUMERIC(8, 4),
    sortino_ratio       NUMERIC(8, 4),
    avg_win_pct         NUMERIC(8, 4),
    avg_loss_pct        NUMERIC(8, 4),
    avg_hold_days       NUMERIC(8, 2),
    results_json        JSONB,
    created_at          TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- USERS
-- ============================================================================
CREATE TABLE users (
    id              SERIAL PRIMARY KEY,
    username        VARCHAR(50) UNIQUE NOT NULL,
    email           VARCHAR(200) UNIQUE NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    is_active       BOOLEAN DEFAULT TRUE,
    is_admin        BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- DEFAULT DATA
-- ============================================================================
-- Insert default watchlist
INSERT INTO watchlists (id, user_id, name, description, is_default)
VALUES (1, NULL, 'My Watchlist', 'Default watchlist', TRUE)
ON CONFLICT DO NOTHING;

-- Insert a few sample stocks
INSERT INTO stocks (ticker, name, sector, exchange, is_active) VALUES
    ('AAPL', 'Apple Inc.', 'Technology', 'NASDAQ', TRUE),
    ('MSFT', 'Microsoft Corporation', 'Technology', 'NASDAQ', TRUE),
    ('NVDA', 'NVIDIA Corporation', 'Technology', 'NASDAQ', TRUE),
    ('GOOGL', 'Alphabet Inc.', 'Technology', 'NASDAQ', TRUE),
    ('AMZN', 'Amazon.com Inc.', 'Consumer Cyclical', 'NASDAQ', TRUE),
    ('META', 'Meta Platforms Inc.', 'Technology', 'NASDAQ', TRUE),
    ('TSLA', 'Tesla Inc.', 'Consumer Cyclical', 'NASDAQ', TRUE),
    ('JPM', 'JPMorgan Chase & Co.', 'Financial Services', 'NYSE', TRUE),
    ('V', 'Visa Inc.', 'Financial Services', 'NYSE', TRUE),
    ('UNH', 'UnitedHealth Group Inc.', 'Healthcare', 'NYSE', TRUE)
ON CONFLICT (ticker) DO NOTHING;

-- ============================================================================
-- GRANT PERMISSIONS
-- ============================================================================
-- GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO screener;
-- GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO screener;
-- ============================================================================
-- SCAN METADATA (Delta Scanner history)
-- ============================================================================
CREATE TABLE scan_metadata (
    id                      BIGSERIAL PRIMARY KEY,
    run_ts                  TIMESTAMPTZ DEFAULT NOW() NOT NULL,
    universe                VARCHAR(50),
    tickers_requested       INTEGER,
    tickers_scanned         INTEGER,
    tickers_with_new_data   INTEGER,
    new_bars_inserted       INTEGER,
    signals_generated       INTEGER,
    buy_signals             INTEGER,
    sell_signals            INTEGER,
    duration_ms             INTEGER,
    status                  VARCHAR(20),
    error_message           TEXT,
    config_json             TEXT
);

CREATE INDEX idx_scan_metadata_run_ts ON scan_metadata (run_ts DESC);

-- ============================================================================
-- SCAN SIGNALS (Individual signals from each scan)
-- ============================================================================
CREATE TABLE scan_signals (
    id                      BIGSERIAL PRIMARY KEY,
    scan_id                 BIGINT NOT NULL REFERENCES scan_metadata(id) ON DELETE CASCADE,
    ticker                  VARCHAR(20) NOT NULL,
    signal_ts               TIMESTAMPTZ NOT NULL,
    signal_type             VARCHAR(10) NOT NULL,
    phase                   SMALLINT,
    score                   SMALLINT,
    entry_price             NUMERIC(12, 4),
    stop_loss               NUMERIC(12, 4),
    target_price            NUMERIC(12, 4),
    risk_reward             NUMERIC(6, 2),
    sma_20                  NUMERIC(12, 4),
    sma_50                  NUMERIC(12, 4),
    sma_200                 NUMERIC(12, 4),
    rsi                     NUMERIC(6, 2),
    macd                    NUMERIC(12, 4),
    macd_signal             NUMERIC(12, 4),
    volume_ratio            NUMERIC(6, 2),
    rs_slope                NUMERIC(10, 6),
    distance_50sma          NUMERIC(8, 2),
    distance_200sma         NUMERIC(8, 2),
    revenue_yoy             NUMERIC(10, 2),
    eps_yoy                 NUMERIC(10, 2),
    inventory_qoq           NUMERIC(10, 2),
    max_favorable_pct       NUMERIC(8, 4),
    max_adverse_pct         NUMERIC(8, 4),
    exit_price              NUMERIC(12, 4),
    exit_date               DATE,
    exit_reason             VARCHAR(30),
    return_pct              NUMERIC(8, 4),
    status                  VARCHAR(20) DEFAULT 'open',
    acknowledged            BOOLEAN DEFAULT FALSE,
    acknowledged_at         TIMESTAMPTZ,
    created_at              TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_scan_signals_scan_id ON scan_signals (scan_id);
CREATE INDEX idx_scan_signals_ticker_ts ON scan_signals (ticker, signal_ts DESC);

