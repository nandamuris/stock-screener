-- TimescaleDB Initial Schema Migration
-- Run with: psql -h localhost -U screener -d stock_screener -f 001_initial_schema.sql

-- Enable TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;

-- ============================================================================
-- CORE TABLES
-- ============================================================================

-- Price bars hypertable
CREATE TABLE IF NOT EXISTS price_bars (
    ticker      TEXT NOT NULL,
    ts          TIMESTAMPTZ NOT NULL,
    open        DOUBLE PRECISION,
    high        DOUBLE PRECISION,
    low         DOUBLE PRECISION,
    close       DOUBLE PRECISION,
    volume      BIGINT,
    vwap        DOUBLE PRECISION,
    trade_count INTEGER,
    source      TEXT DEFAULT 'yfinance',
    PRIMARY KEY (ticker, ts)
);

-- Convert to hypertable
SELECT create_hypertable('price_bars', 'ts',
    chunk_time_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);

-- Index for ticker + time queries
CREATE INDEX IF NOT EXISTS ix_price_bars_ticker_ts ON price_bars (ticker, ts DESC);

-- Enable compression
ALTER TABLE price_bars SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ticker'
);

-- Add compression policy (compress chunks older than 7 days)
SELECT add_compression_policy('price_bars', INTERVAL '7 days', if_not_exists => TRUE);


-- ============================================================================
-- SCAN METADATA & SIGNALS
-- ============================================================================

CREATE TABLE IF NOT EXISTS scan_metadata (
    id                      BIGSERIAL PRIMARY KEY,
    run_ts                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    universe                TEXT,
    tickers_requested       INTEGER,
    tickers_scanned         INTEGER,
    tickers_with_new_data   INTEGER,
    new_bars_inserted       INTEGER,
    signals_generated       INTEGER,
    buy_signals             INTEGER,
    sell_signals            INTEGER,
    duration_ms             INTEGER,
    status                  TEXT DEFAULT 'running',  -- 'running', 'success', 'partial', 'failed'
    error_message           TEXT,
    config_json             TEXT
);

CREATE INDEX IF NOT EXISTS ix_scan_metadata_run_ts ON scan_metadata (run_ts DESC);
CREATE INDEX IF NOT EXISTS ix_scan_metadata_status ON scan_metadata (status);

CREATE TABLE IF NOT EXISTS scan_signals (
    id                      BIGSERIAL PRIMARY KEY,
    scan_id                 BIGINT NOT NULL REFERENCES scan_metadata(id) ON DELETE CASCADE,
    ticker                  TEXT NOT NULL,
    signal_ts               TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    signal                  TEXT,           -- 'BUY', 'SELL', 'HOLD'
    score                   INTEGER,
    phase                   INTEGER,
    entry_price             DOUBLE PRECISION,
    stop_loss               DOUBLE PRECISION,
    target_price            DOUBLE PRECISION,
    shares                  BIGINT,
    risk_dollars            DOUBLE PRECISION,
    risk_pct                DOUBLE PRECISION,
    setup_name              TEXT,
    phase_name              TEXT,
    sector                  TEXT,
    industry                TEXT,
    market_cap              DOUBLE PRECISION,
    verdict                 TEXT,
    grade                   TEXT,
    grade_points            DOUBLE PRECISION,
    valuation               TEXT,
    sector_rank             TEXT,
    revisions               TEXT,
    max_corr                DOUBLE PRECISION,
    avg_corr                DOUBLE PRECISION,
    earn_days               INTEGER,
    ext_pct                 DOUBLE PRECISION,
    adv_m                   DOUBLE PRECISION,
    port_vol_delta          DOUBLE PRECISION,
    port_var_delta          DOUBLE PRECISION,
    target_1r               DOUBLE PRECISION,
    target_2r               DOUBLE PRECISION,
    target_3r               DOUBLE PRECISION,
    fund_grade              TEXT,
    fund_score              DOUBLE PRECISION,
    fund_reasons            TEXT,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_scan_signals_scan_id ON scan_signals (scan_id);
CREATE INDEX idx_scan_signals_ticker_ts ON scan_signals (ticker, signal_ts DESC);
CREATE INDEX idx_scan_signals_signal ON scan_signals (signal);


-- ============================================================================
-- TICKER METADATA
-- ============================================================================

CREATE TABLE IF NOT EXISTS ticker_metadata (
    ticker                  TEXT PRIMARY KEY,
    name                    TEXT,
    sector                  TEXT,
    industry                TEXT,
    market_cap              DOUBLE PRECISION,
    shares_outstanding      BIGINT,
    float_shares            BIGINT,
    short_pct_float         DOUBLE PRECISION,
    short_ratio             DOUBLE PRECISION,
    beta                    DOUBLE PRECISION,
    pe_ratio                DOUBLE PRECISION,
    forward_pe              DOUBLE PRECISION,
    pb_ratio                DOUBLE PRECISION,
    dividend_yield          DOUBLE PRECISION,
    dividend_rate           DOUBLE PRECISION,
    earnings_date           TIMESTAMPTZ,
    description             TEXT,
    website                 TEXT,
    ceo                     TEXT,
    employees               INTEGER,
    exchange                TEXT,
    currency                TEXT DEFAULT 'USD',
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- ============================================================================
-- CONTINUOUS AGGREGATES (Pre-computed Indicators)
-- ============================================================================

-- SMA 20
CREATE MATERIALIZED VIEW IF NOT EXISTS sma_20
WITH (timescaledb.continuous) AS
SELECT ticker, time_bucket('1 day', ts) AS bucket,
       AVG(close) AS sma_20
FROM price_bars
GROUP BY ticker, bucket
WITH NO DATA;

-- SMA 50
CREATE MATERIALIZED VIEW IF NOT EXISTS sma_50
WITH (timescaledb.continuous) AS
SELECT ticker, time_bucket('1 day', ts) AS bucket,
       AVG(close) AS sma_50
FROM price_bars
GROUP BY ticker, bucket
WITH NO DATA;

-- SMA 200
CREATE MATERIALIZED VIEW IF NOT EXISTS sma_200
WITH (timescaledb.continuous) AS
SELECT ticker, time_bucket('1 day', ts) AS bucket,
       AVG(close) AS sma_200
FROM price_bars
GROUP BY ticker, bucket
WITH NO DATA;

-- RSI 14 (using simplified calculation - in production use proper RSI aggregate)
CREATE MATERIALIZED VIEW IF NOT EXISTS rsi_14
WITH (timescaledb.continuous) AS
SELECT ticker, time_bucket('1 day', ts) AS bucket,
       50.0 AS rsi_14  -- Placeholder - implement custom aggregate for true RSI
FROM price_bars
GROUP BY ticker, bucket
WITH NO DATA;

-- ATR 14 (placeholder - ATR requires window functions not supported in continuous aggregates)
-- Compute ATR in application layer or use custom TimescaleDB function
CREATE MATERIALIZED VIEW IF NOT EXISTS atr_14
WITH (timescaledb.continuous) AS
SELECT ticker, time_bucket('1 day', ts) AS bucket,
       0.0 AS atr_14  -- Placeholder - compute in application layer
FROM price_bars
GROUP BY ticker, bucket
WITH NO DATA;

-- Volume SMA 20
CREATE MATERIALIZED VIEW IF NOT EXISTS vol_sma_20
WITH (timescaledb.continuous) AS
SELECT ticker, time_bucket('1 day', ts) AS bucket,
       AVG(volume) AS vol_sma_20
FROM price_bars
GROUP BY ticker, bucket
WITH NO DATA;

-- Daily Returns
CREATE MATERIALIZED VIEW IF NOT EXISTS daily_returns
WITH (timescaledb.continuous) AS
SELECT ticker, time_bucket('1 day', ts) AS bucket,
       (LAST(close, ts) - FIRST(close, ts)) / FIRST(close, ts) AS ret_1d
FROM price_bars
GROUP BY ticker, bucket
WITH NO DATA;

-- Add indexes to continuous aggregates
CREATE INDEX IF NOT EXISTS ix_sma_20_ticker_bucket ON sma_20 (ticker, bucket DESC);
CREATE INDEX IF NOT EXISTS ix_sma_50_ticker_bucket ON sma_50 (ticker, bucket DESC);
CREATE INDEX IF NOT EXISTS ix_sma_200_ticker_bucket ON sma_200 (ticker, bucket DESC);
CREATE INDEX IF NOT EXISTS ix_daily_returns_ticker_bucket ON daily_returns (ticker, bucket DESC);

-- Refresh policies (run every 5 minutes for intraday freshness)
SELECT add_continuous_aggregate_policy('sma_20',
    start_offset => INTERVAL '3 days',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '5 minutes');

SELECT add_continuous_aggregate_policy('sma_50',
    start_offset => INTERVAL '3 days',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '5 minutes');

SELECT add_continuous_aggregate_policy('sma_200',
    start_offset => INTERVAL '3 days',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '5 minutes');

SELECT add_continuous_aggregate_policy('atr_14',
    start_offset => INTERVAL '3 days',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '5 minutes');

SELECT add_continuous_aggregate_policy('vol_sma_20',
    start_offset => INTERVAL '3 days',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '5 minutes');

SELECT add_continuous_aggregate_policy('daily_returns',
    start_offset => INTERVAL '3 days',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '5 minutes');


-- ============================================================================
-- COMPRESSION POLICY
-- ============================================================================

ALTER TABLE price_bars SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ticker'
);

SELECT add_compression_policy('price_bars', INTERVAL '7 days', if_not_exists => TRUE);


-- ============================================================================
-- RETENTION POLICY (Optional - keep 5 years of raw data)
-- ============================================================================

-- SELECT add_retention_policy('price_bars', INTERVAL '5 years');


-- ============================================================================
-- HELPER FUNCTIONS
-- ============================================================================

-- Get latest price for a ticker
CREATE OR REPLACE FUNCTION get_latest_price(p_ticker TEXT)
RETURNS TABLE (ts TIMESTAMPTZ, close DOUBLE PRECISION) AS $$
BEGIN
    RETURN QUERY
    SELECT ts, close FROM price_bars
    WHERE ticker = $1
    ORDER BY ts DESC
    LIMIT 1;
END;
$$ LANGUAGE sql STABLE;

-- Get latest scan
CREATE OR REPLACE FUNCTION get_latest_scan()
RETURNS SETOF scan_metadata AS $$
    SELECT * FROM scan_metadata
    WHERE status = 'success'
    ORDER BY run_ts DESC
    LIMIT 1;
$$ LANGUAGE sql STABLE;

-- Get signals for latest scan
CREATE OR REPLACE FUNCTION get_latest_signals(p_signal TEXT DEFAULT 'BUY')
RETURNS TABLE (
    ticker TEXT, signal TEXT, score INTEGER, entry_price DOUBLE PRECISION,
    stop_loss DOUBLE PRECISION, target_price DOUBLE PRECISION,
    shares BIGINT, risk_dollars DOUBLE PRECISION, verdict TEXT
) AS $$
    SELECT s.ticker, s.signal, s.score, s.entry_price, s.stop_loss,
           s.target_price, s.shares, s.risk_dollars, s.verdict
    FROM scan_signals s
    JOIN scan_metadata m ON s.scan_id = m.id
    WHERE m.status = 'success'
      AND s.signal = $1
      AND m.run_ts = (SELECT MAX(run_ts) FROM scan_metadata WHERE status = 'success')
    ORDER BY s.score DESC;
END;
$$ LANGUAGE sql STABLE;

-- Get ticker with latest signal
CREATE OR REPLACE FUNCTION get_ticker_latest_signal(p_ticker TEXT)
RETURNS TABLE (
    scan_id BIGINT, signal_ts TIMESTAMPTZ, signal TEXT, score INTEGER,
    entry_price DOUBLE PRECISION, stop_loss DOUBLE PRECISION,
    target_price DOUBLE PRECISION, verdict TEXT
) AS $$
    SELECT s.scan_id, s.signal_ts, s.signal, s.score,
           s.entry_price, s.stop_loss, s.target_price, s.verdict
    FROM scan_signals s
    JOIN scan_metadata m ON s.scan_id = m.id
    WHERE s.ticker = $1
      AND m.status = 'success'
    ORDER BY s.signal_ts DESC
    LIMIT 10;
END;
$$ LANGUAGE sql STABLE;


-- ============================================================================
-- GRANTS (Adjust for your roles)
-- ============================================================================

-- GRANT SELECT ON ALL TABLES IN SCHEMA public TO screener_readonly;
-- GRANT INSERT, UPDATE ON scan_metadata, scan_signals TO screener_writer;
-- GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO screener_writer;