# TradingView/Fidelity-Style Interactive Dashboard Architecture

## Vision
Build a **full-featured, interactive web dashboard** that rivals TradingView/Fidelity for:
- Real-time charts with technical indicators
- Advanced screening with natural language queries
- Portfolio management with P&L tracking
- Signal history with performance analytics
- Market breadth & regime monitoring
- All backed by persistent PostgreSQL database

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         TRADINGVIEW-LIKE DASHBOARD                          │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │
│  │   FRONTEND   │  │   BACKEND    │  │   DATABASE   │  │  DATA PIPE   │  │
│  │  (React/TS)  │◄─►│  (FastAPI)   │◄─►│ (PostgreSQL) │◄─►│  (Yahoo +    │  │
│  │              │  │              │  │  + Redis     │  │   FMP + etc) │  │
│  └──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘  │
│        │                  │                  │                  │         │
│        ▼                  ▼                  ▼                  ▼         │
│  ┌────────────────────────────────────────────────────────────────────┐   │
│  │                    WEBSOCKET REAL-TIME LAYER                        │   │
│  │  Price ticks │ Signal alerts │ Portfolio updates │ News/Events     │   │
│  └────────────────────────────────────────────────────────────────────┘   │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Frontend Stack (React + TypeScript)

### Core Technologies
| Component | Technology | Rationale |
|-----------|------------|-----------|
| **Framework** | React 18 + TypeScript | Type safety, ecosystem |
| **Build Tool** | Vite | Fast HMR, optimized builds |
| **Charts** | **Lightweight Charts** (TradingView's own library) | Native TradingView feel, 60fps, GPU accelerated |
| **State** | Zustand + TanStack Query | Simple global state + server state management |
| **UI** | Radix UI + Tailwind CSS | Accessible, customizable, no design system lock-in |
| **Real-time** | Socket.io client | WebSocket for live updates |
| **Tables** | TanStack Table (React Table v8) | Headless, feature-complete data grids |

### Page Structure
```
/dashboard                    # Main landing - market overview
/dashboard/screener           # Advanced screener (FinViz-style)
/dashboard/charts/:ticker     # TradingView-style chart page
/dashboard/watchlist          # Custom watchlists with inline charts
/dashboard/portfolio          # Position management + P&L
/dashboard/signals            # Signal history + performance
/dashboard/market-breadth     # Market regime analyzer
/dashboard/backtest           # Strategy backtesting UI
/dashboard/settings           # User preferences, API keys
```

---

## Backend Stack (FastAPI + Python)

### API Structure
```
/api/v1/
├── /market
│   ├── GET /overview              # SPY, VIX, breadth, sectors
│   ├── GET /breadth               # Advance/decline, new highs/lows
│   └── GET /regime                # Current market regime
├── /screener
│   ├── POST /screen               # Run screen with criteria
│   ├── GET /presets               # Saved screen presets
│   ├── POST /presets              # Save new preset
│   └── GET /results/:id           # Paginated results
├── /charts
│   ├── GET /:ticker/candles       # OHLCV data (timeframe, range)
│   ├── GET /:ticker/indicators    # SMA, EMA, RSI, MACD, VWAP, etc.
│   ├── GET /:ticker/volume-profile# Volume profile data
│   └── GET /:ticker/levels        # Support/resistance, pivots
├── /fundamentals
│   ├── GET /:ticker/quarterly     # Quarterly financials
│   ├── GET /:ticker/ratios        # Key ratios (PE, PB, ROE, etc.)
│   └── GET /:ticker/growth        # Revenue/EPS trends
├── /signals
│   ├── GET /today                 # Today's signals
│   ├── GET /history               # Historical signals (paginated)
│   ├── GET /performance           # Win rate, MFE/MAE by score bucket
│   ├── GET /:ticker               # All signals for a ticker
│   └── POST /acknowledge          # Mark signal as seen/acted
├── /portfolio
│   ├── GET /positions             # Current positions with P&L
│   ├── GET /performance           # Portfolio metrics
│   ├── POST /positions            # Add/update position
│   ├── DELETE /positions/:id      # Remove position
│   └── GET /alerts                # Stop loss / target alerts
├── /watchlist
│   ├── GET /                      # All watchlists
│   ├── POST /                     # Create watchlist
│   ├── GET /:id                   # Watchlist with inline quotes
│   ├── POST /:id/tickers          # Add ticker
│   └── DELETE /:id/tickers/:sym   # Remove ticker
├── /backtest
│   ├── POST /run                  # Run backtest
│   ├── GET /results/:id           # Backtest results
│   └── GET /strategies            # Available strategies
└── /auth
    ├── POST /login                # JWT token
    ├── POST /refresh              # Refresh token
    └── GET /me                    # Current user
```

### Real-time WebSocket Events
```python
# Server pushes these events
class WSMessage:
    price_update:     {ticker, price, change, volume, timestamp}
    signal_alert:     {ticker, type, score, price, stop, target}
    portfolio_update: {ticker, pnl, pnl_pct, current_price}
    breadth_update:   {advancers, decliners, new_highs, new_lows}
    regime_change:    {regime, confidence, spy_trend}
    news_alert:       {ticker, headline, sentiment, url}
```

---

## Database Schema (PostgreSQL)

### Core Tables
```sql
-- Stocks master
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

-- Daily OHLCV (partitioned by month for performance)
CREATE TABLE price_history (
    id          BIGSERIAL PRIMARY KEY,
    stock_id    INT REFERENCES stocks(id),
    date        DATE NOT NULL,
    open        NUMERIC(12,4),
    high        NUMERIC(12,4),
    low         NUMERIC(12,4),
    close       NUMERIC(12,4),
    volume      BIGINT,
    vwap        NUMERIC(12,4),
    adjusted_close NUMERIC(12,4),
    UNIQUE(stock_id, date)
) PARTITION BY RANGE (date);

-- Intraday prices (1min, 5min) - separate table for performance
CREATE TABLE price_intraday (
    id          BIGSERIAL PRIMARY KEY,
    stock_id    INT REFERENCES stocks(id),
    timestamp   TIMESTAMPTZ NOT NULL,
    timeframe   VARCHAR(10) NOT NULL,  -- '1m', '5m', '15m', '1h'
    open        NUMERIC(12,4),
    high        NUMERIC(12,4),
    low         NUMERIC(12,4),
    close       NUMERIC(12,4),
    volume      BIGINT,
    UNIQUE(stock_id, timestamp, timeframe)
);

-- Fundamentals (quarterly)
CREATE TABLE fundamentals (
    id                    SERIAL PRIMARY KEY,
    stock_id              INT REFERENCES stocks(id),
    fiscal_date           DATE NOT NULL,
    period_type           VARCHAR(10),  -- 'Q1', 'Q2', 'Q3', 'Q4', 'FY'
    revenue               BIGINT,
    net_income            BIGINT,
    eps_diluted           NUMERIC(10,4),
    eps_basic             NUMERIC(10,4),
    shares_outstanding    BIGINT,
    free_cash_flow        BIGINT,
    operating_cash_flow   BIGINT,
    total_debt            BIGINT,
    total_equity          BIGINT,
    current_assets        BIGINT,
    current_liabilities   BIGINT,
    inventory             BIGINT,
    gross_profit          BIGINT,
    operating_income      BIGINT,
    market_cap            BIGINT,
    pe_ratio              NUMERIC(10,2),
    pb_ratio              NUMERIC(10,2),
    ps_ratio              NUMERIC(10,2),
    debt_to_equity        NUMERIC(10,2),
    current_ratio         NUMERIC(10,2),
    quick_ratio           NUMERIC(10,2),
    roe                   NUMERIC(10,2),
    roa                   NUMERIC(10,2),
    roic                  NUMERIC(10,2),
    gross_margin          NUMERIC(10,2),
    operating_margin      NUMERIC(10,2),
    net_margin            NUMERIC(10,2),
    fcf_margin            NUMERIC(10,2),
    revenue_yoy           NUMERIC(10,2),
    revenue_qoq           NUMERIC(10,2),
    eps_yoy               NUMERIC(10,2),
    eps_qoq               NUMERIC(10,2),
    UNIQUE(stock_id, fiscal_date, period_type)
);

-- Signals (buy/sell) with full context
CREATE TABLE signals (
    id                    BIGSERIAL PRIMARY KEY,
    stock_id              INT REFERENCES stocks(id),
    signal_date           DATE NOT NULL,
    signal_time           TIMESTAMPTZ NOT NULL,
    signal_type           VARCHAR(10) NOT NULL,  -- 'buy', 'sell'
    phase                 SMALLINT,              -- 1, 2, 3, 4
    score                 SMALLINT,              -- 0-100
    entry_price           NUMERIC(12,4),
    stop_loss             NUMERIC(12,4),
    target_price          NUMERIC(12,4),
    risk_reward           NUMERIC(6,2),
    -- Technical context
    sma_20                NUMERIC(12,4),
    sma_50                NUMERIC(12,4),
    sma_200               NUMERIC(12,4),
    rsi                   NUMERIC(6,2),
    macd                  NUMERIC(12,4),
    macd_signal           NUMERIC(12,4),
    volume_ratio          NUMERIC(6,2),
    rs_slope              NUMERIC(10,6),
    distance_50sma        NUMERIC(8,2),
    distance_200sma       NUMERIC(8,2),
    -- Fundamental context
    revenue_yoy           NUMERIC(10,2),
    eps_yoy               NUMERIC(10,2),
    inventory_qoq         NUMERIC(10,2),
    -- Outcome tracking (filled later)
    max_favorable_pct     NUMERIC(8,4),  -- MFE
    max_adverse_pct       NUMERIC(8,4),  -- MAE
    exit_price            NUMERIC(12,4),
    exit_date             DATE,
    exit_reason           VARCHAR(30),   -- 'target', 'stop', 'time', 'manual'
    return_pct            NUMERIC(8,4),
    status                VARCHAR(20) DEFAULT 'open',  -- 'open', 'closed', 'cancelled'
    acknowledged          BOOLEAN DEFAULT false,
    acknowledged_at       TIMESTAMPTZ,
    created_at            TIMESTAMPTZ DEFAULT NOW()
);

-- Signal daily outcomes (for performance tracking)
CREATE TABLE signal_daily_outcomes (
    id                  BIGSERIAL PRIMARY KEY,
    signal_id           BIGINT REFERENCES signals(id),
    trade_date          DATE NOT NULL,
    high_price          NUMERIC(12,4),
    low_price           NUMERIC(12,4),
    close_price         NUMERIC(12,4),
    volume              BIGINT,
    mfe_pct             NUMERIC(8,4),
    mae_pct             NUMERIC(8,4),
    UNIQUE(signal_id, trade_date)
);

-- User watchlists
CREATE TABLE watchlists (
    id          SERIAL PRIMARY KEY,
    user_id     INT REFERENCES users(id),
    name        VARCHAR(100) NOT NULL,
    description TEXT,
    is_default  BOOLEAN DEFAULT false,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE watchlist_items (
    id          SERIAL PRIMARY KEY,
    watchlist_id INT REFERENCES watchlists(id) ON DELETE CASCADE,
    stock_id    INT REFERENCES stocks(id),
    added_at    TIMESTAMPTZ DEFAULT NOW(),
    notes       TEXT,
    alert_price NUMERIC(12,4),
    alert_type  VARCHAR(20),  -- 'above', 'below', 'crosses_above', 'crosses_below'
    UNIQUE(watchlist_id, stock_id)
);

-- Portfolio positions
CREATE TABLE positions (
    id                  SERIAL PRIMARY KEY,
    user_id             INT REFERENCES users(id),
    stock_id            INT REFERENCES stocks(id),
    quantity            NUMERIC(16,4) NOT NULL,
    avg_entry_price     NUMERIC(12,4) NOT NULL,
    entry_date          DATE NOT NULL,
    entry_date_exact    TIMESTAMPTZ,
    stop_loss           NUMERIC(12,4),
    target_price        NUMERIC(12,4),
    position_type       VARCHAR(20) DEFAULT 'long',  -- 'long', 'short'
    strategy_tag        VARCHAR(50),
    notes               TEXT,
    is_open             BOOLEAN DEFAULT true,
    closed_at           TIMESTAMPTZ,
    closed_price        NUMERIC(12,4),
    realized_pnl        NUMERIC(16,4),
    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

-- Market breadth daily snapshots
CREATE TABLE market_breadth (
    id                      SERIAL PRIMARY KEY,
    date                    DATE UNIQUE NOT NULL,
    spy_close               NUMERIC(12,4),
    spy_change_pct          NUMERIC(8,4),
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
    phase2_pct              NUMERIC(6,2),
    phase3_pct              NUMERIC(6,2),
    uptrend_ratio           NUMERIC(6,2),
    vix_close               NUMERIC(8,4),
    put_call_ratio          NUMERIC(8,4),
    created_at              TIMESTAMPTZ DEFAULT NOW()
);

-- Sector performance
CREATE TABLE sector_performance (
    id              SERIAL PRIMARY KEY,
    date            DATE NOT NULL,
    sector          VARCHAR(100) NOT NULL,
    change_pct      NUMERIC(8,4),
    breadth_pct     NUMERIC(6,2),
    leader_ticker   VARCHAR(10),
    laggard_ticker  VARCHAR(10),
    UNIQUE(date, sector)
);

-- Backtest runs
CREATE TABLE backtest_runs (
    id                  SERIAL PRIMARY KEY,
    user_id             INT REFERENCES users(id),
    name                VARCHAR(200),
    strategy_name       VARCHAR(100),
    params              JSONB,
    start_date          DATE,
    end_date            DATE,
    universe            VARCHAR(50),  -- 'sp500', 'all', 'custom'
    initial_capital     NUMERIC(16,2),
    total_trades        INT,
    win_rate            NUMERIC(6,4),
    profit_factor       NUMERIC(8,4),
    max_drawdown_pct    NUMERIC(8,4),
    sharpe_ratio        NUMERIC(8,4),
    sortino_ratio       NUMERIC(8,4),
    avg_win_pct         NUMERIC(8,4),
    avg_loss_pct        NUMERIC(8,4),
    avg_hold_days       NUMERIC(8,2),
    results_json        JSONB,  -- Detailed per-trade results
    created_at          TIMESTAMPTZ DEFAULT NOW()
);

-- Indexes for performance
CREATE INDEX idx_price_history_stock_date ON price_history (stock_id, date DESC);
CREATE INDEX idx_price_intraday_stock_ts ON price_intraday (stock_id, timestamp DESC, timeframe);
CREATE INDEX idx_signals_date_type ON signals (signal_date DESC, signal_type);
CREATE INDEX idx_signals_stock_date ON signals (stock_id, signal_date DESC);
CREATE INDEX idx_signals_status ON signals (status);
CREATE INDEX idx_fundamentals_stock_date ON fundamentals (stock_id, fiscal_date DESC);
CREATE INDEX idx_breadth_date ON market_breadth (date DESC);
CREATE INDEX idx_sector_perf_date ON sector_performance (date DESC);
```

---

## Data Pipeline Architecture

### Current → Target Migration
```
CURRENT (Daily)                    TARGET (Real-time + Historical)
─────────────────                  ──────────────────────────────
YahooFinanceFetcher (pickle)  ──►  PostgreSQL (partitioned tables)
    │                                  │
    ├── fetch_price_history()     ──►  INSERT INTO price_history (UPSERT)
    ├── fetch_fundamentals()      ──►  INSERT INTO fundamentals
    └── cache 24hr                ──►  Redis cache (5min TTL) + DB (permanent)

BatchStockProcessor (1 TPS)   ──►  Parallel workers (5-10 TPS) + async
    │                                  │
    ├── Sequential tickers        ──►  ThreadPoolExecutor / asyncio
    ├── Progress pickle           ──►  DB job tracking table
    └── Results JSON              ──►  DB signals + daily outcomes

Manual cron (6:30 AM)         ──►  Scheduled jobs (APScheduler) + manual trigger
    │                                  │
    └── Single monolithic run     ──►  Modular pipeline steps:
                                        1. Fetch SPY + breadth
                                        2. Fetch universe prices (parallel)
                                        3. Calculate phases + RS
                                        4. Fetch fundamentals (parallel)
                                        5. Score signals
                                        6. Persist signals + outcomes
                                        7. Push real-time alerts
                                        8. Update dashboard cache
```

### Data Sources Priority
| Priority | Source | Data | Frequency |
|----------|--------|------|-----------|
| 1 | **Yahoo Finance** | OHLCV, basic fundamentals | Real-time (15min delay) / Daily |
| 2 | **FMP (Financial Modeling Prep)** | Detailed quarterly, ratios, transcripts | Daily |
| 3 | **Alpha Vantage** | Alternative fundamentals, forex, crypto | Daily |
| 4 | **Polygon.io** | Institutional-grade OHLCV, trades | Real-time (paid) |
| 5 | **IEX Cloud** | Clean fundamentals, insider trades | Daily |
| 6 | **SEC EDGAR** | 10-K, 10-Q, 8-K filings | As filed |

---

## Interactive Features (TradingView Parity)

### 1. Chart Page (`/charts/AAPL`)
```typescript
// Features matching TradingView
interface ChartFeatures {
  // Timeframes
  timeframes: ['1m', '5m', '15m', '30m', '1h', '4h', '1D', '1W', '1M'];
  
  // Chart types
  chartTypes: ['candlestick', 'bar', 'line', 'area', 'heikin-ashi', 'renko', 'kagi'];
  
  // Drawing tools (Lightweight Charts supports)
  drawings: ['trend-line', 'horizontal-line', 'vertical-line', 'fib-retracement', 
             'fib-extension', 'pitchfork', 'gann-fan', 'rectangle', 'ellipse'];
  
  // Indicators (100+ built-in + custom)
  indicators: {
    trend: ['SMA', 'EMA', 'VWAP', 'Ichimoku', 'Parabolic SAR', 'SuperTrend'];
    momentum: ['RSI', 'MACD', 'Stochastic', 'CCI', 'Williams %R', 'MFI'];
    volume: ['OBV', 'VWAP', 'Volume Profile', 'VPVR', 'Accumulation/Distribution'];
    volatility: ['Bollinger Bands', 'Keltner Channels', 'Donchian', 'ATR'];
    custom: 'Pine Script compatible via WASM';
  };
  
  // Multi-chart layouts
  layouts: ['1x1', '2x1', '1x2', '2x2', '3x1', '4x1'];
  
  // Sync across charts
  sync: 'crosshair + timeframe + symbol';
  
  // Hotkeys
  hotkeys: 'TradingView compatible (/, ., ,, =, -, 1-9, etc.)';
}
```

### 2. Advanced Screener (`/screener`)
```typescript
// FinViz-style + natural language
interface ScreenerFeatures {
  // Visual filter builder
  filterBuilder: {
    groups: ['Technical', 'Fundamental', 'Descriptive', 'Signal'];
    operators: ['>', '<', '>=', '<=', '=', '!=', 'between', 'crosses_above', 'crosses_below'];
    presets: ['Minervini Stage 2', 'O\'Neil CANSLIM', 'Value', 'Growth', 'Momentum', 
              'Dividend', 'Turnaround', 'Breakout', 'Oversold', 'Unusual Volume'];
  };
  
  // Natural language query
  nlQuery: 'stocks with revenue growth > 20% and RS > 80 and phase = 2';
  
  // Results table
  results: {
    columns: 'customizable, sortable, groupable, pinnable';
    export: ['CSV', 'Excel', 'JSON', 'watchlist'];
    inlineCharts: 'sparkline + mini-chart on hover';
    quickActions: ['add to watchlist', 'open chart', 'view signal', 'analyze'];
  };
}
```

### 3. Signal History & Performance (`/signals`)
```typescript
interface SignalAnalytics {
  // Performance dashboard
  metrics: {
    overallWinRate: number;
    winRateByScore: Map<ScoreBucket, WinRate>;  // 70-75, 75-80, 80-85, 85+
    winRateByPhase: Map<Phase, WinRate>;
    winRateBySector: Map<Sector, WinRate>;
    avgMFE: number;     // Max Favorable Excursion
    avgMAE: number;     // Max Adverse Excursion
    profitFactor: number;
    expectancy: number;
  };
  
  // Visualizations
  charts: [
    'Equity curve (cumulative P&L)',
    'Win rate by score bucket (bar)',
    'MFE/MAE scatter plot',
    'Hold time distribution',
    'Monthly returns heatmap',
    'Sector attribution',
    'Drawdown chart'
  ];
  
  // Drill-down
  drillDown: 'Click any signal → full trade analysis with chart replay';
}
```

---

## Implementation Phases

### Phase 1: Foundation (Week 1-2)
- [ ] Set up PostgreSQL + Redis
- [ ] Migrate `StockDatabase` to production schema
- [ ] Build data pipeline: fetch → transform → load (DB)
- [ ] Create FastAPI project structure
- [ ] Implement core REST endpoints (`/market`, `/charts`, `/signals`)
- [ ] Set up WebSocket server (Socket.io)

### Phase 2: Frontend Core (Week 2-3)
- [ ] Initialize React + Vite + TypeScript
- [ ] Integrate Lightweight Charts
- [ ] Build layout: sidebar + header + main area
- [ ] Implement chart page with timeframes, indicators
- [ ] Build screener page with filter builder
- [ ] Connect to backend APIs + WebSocket

### Phase 3: Advanced Features (Week 3-4)
- [ ] Portfolio management (positions, P&L, alerts)
- [ ] Watchlists with inline quotes + sparklines
- [ ] Signal history with performance analytics
- [ ] Market breadth dashboard
- [ ] Backtesting UI

### Phase 4: Polish & Deploy (Week 4-5)
- [ ] Authentication (JWT + refresh tokens)
- [ ] User preferences, saved layouts
- [ ] Mobile responsive
- [ ] Dark/light theme (TradingView style)
- [ ] Deploy: Docker + Docker Compose → VPS/EC2
- [ ] CI/CD pipeline
- [ ] Monitoring (Prometheus + Grafana)

---

## Deployment Architecture

```yaml
# docker-compose.yml
services:
  postgres:
    image: pgvector/pgvector:pg16  # With vector extension for embeddings
    environment:
      POSTGRES_DB: stock_screener
      POSTGRES_USER: screener
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports: ["5432:5432"]
    
  redis:
    image: redis:7-alpine
    volumes: [redis_data:/data]
    ports: ["6379:6379"]
    
  backend:
    build: ./backend
    environment:
      DATABASE_URL: postgresql://screener:${DB_PASSWORD}@postgres:5432/stock_screener
      REDIS_URL: redis://redis:6379
      JWT_SECRET: ${JWT_SECRET}
      YAHOO_FINANCE_API_KEY: ${YF_KEY}
      FMP_API_KEY: ${FMP_KEY}
    depends_on: [postgres, redis]
    ports: ["8000:8000"]
    volumes: [./backend:/app]  # Dev hot reload
    
  frontend:
    build: ./frontend
    ports: ["3000:3000"]
    environment:
      VITE_API_URL: http://localhost:8000
      VITE_WS_URL: ws://localhost:8000
    volumes: [./frontend:/app]
    depends_on: [backend]
    
  worker:
    build: ./backend
    command: python -m workers.main
    environment:
      DATABASE_URL: postgresql://screener:${DB_PASSWORD}@postgres:5432/stock_screener
      REDIS_URL: redis://redis:6379
    depends_on: [postgres, redis]
    deploy:
      replicas: 3  # Scale workers
    
  scheduler:
    build: ./backend
    command: python -m scheduler.main
    environment:
      DATABASE_URL: postgresql://screener:${DB_PASSWORD}@postgres:5432/stock_screener
    depends_on: [postgres]

volumes:
  postgres_data:
  redis_data:
```

---

## Cost Estimate (Monthly)

| Component | Cost | Notes |
|-----------|------|-------|
| VPS (4 vCPU, 16GB RAM, 200GB SSD) | $24-40 | DigitalOcean/Hetzner/Linode |
| PostgreSQL (managed) | $0-15 | Self-hosted on VPS or managed |
| Redis (managed) | $0-10 | Self-hosted |
| FMP API | $0-50 | Free tier: 250/day; Paid: $20-50/mo |
| Polygon.io (if needed) | $29-199 | Real-time institutional data |
| Domain + SSL | $1-2 | Cloudflare (free) |
| **Total** | **$25-300** | Scales with data needs |

---

## Migration Checklist (Zero Downtime)

```bash
# 1. Backup current system
cp -r stock-screener stock-screener.backup.$(date +%Y%m%d)
pg_dump stock_screener > backup_$(date +%Y%m%d).sql

# 2. Run both systems in parallel
# Old: cron at 6:30 AM
# New: scheduler at 6:30 AM (different port)

# 3. Validate data parity
# Compare signals from old vs new for 1 week

# 4. Switch traffic
# Update cron to call new API
# Update ntfy notifier to use new signal format

# 5. Decommission old
# Remove pickle caches, old scripts
```

---

## Next Steps

1. **Confirm stack choices** - Any preference for frontend/backend alternatives?
2. **Prioritize features** - Which 3 pages are must-have for v1?
3. **Data sources** - FMP API key available? Polygon.io budget?
4. **Hosting** - VPS preference? Docker experience?
5. **Team** - Solo or collaborators? (Affects auth complexity)

Once confirmed, I'll:
1. Create the full repo structure
2. Implement database migrations
3. Build the FastAPI backend with core endpoints
4. Build the React frontend with charts + screener
5. Set up the data pipeline workers
6. Configure Docker + deployment

Ready to start when you are!