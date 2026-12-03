# Execution Engine - Mechanical Trading System

## Overview

The Execution Engine transforms the stock screener from a "watchlist generator" into a complete **State-Machine Execution Engine** that knows exact entry triggers, position sizes, and sell triggers for fully automated, emotion-free execution.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    EXECUTION ENGINE PIPELINE                    │
├─────────────────────────────────────────────────────────────────┤
│  1. RAW SIGNALS (score ≥ 70)                                   │
│         │                                                       │
│         ▼                                                       │
│  2. BUILD BUY TRIGGER                                           │
│     ├── Pivot Breakout Price (VCP high + $0.05)                │
│     ├── Intraday Volume Pace Filter (≥1.4x 50-day avg)        │
│     ├── Max Chase Limit (pivot × 1.03)                         │
│     ├── Market Kill-Switch (SPY/QQQ < 50 SMA)                  │
│     ├── Earnings Kill-Switch (earnings within 7 days)          │
│     └── Position Sizing (0.75% equity risk per trade)          │
│         │                                                       │
│         ▼                                                       │
│  3. PORTFOLIO EXPOSURE CHECK                                    │
│     ├── Max Positions (8)                                      │
│     └── Total Portfolio Heat (4.5% of equity)                  │
│         │                                                       │
│         ▼                                                       │
│  4. INTRADAY TRIGGER MONITORING                                 │
│     ├── Price ≥ Pivot + $0.05                                   │
│     ├── Volume Pace ≥ 1.4x (projected)                         │
│     └── Price ≤ Max Chase                                       │
│         │                                                       │
│         ▼                                                       │
│  5. EXECUTE BUY → CREATE POSITION                               │
│         │                                                       │
│         ▼                                                       │
│  6. SELL ENGINE (5 Automated Rules)                            │
│     ├── Stop Loss (VCP low or entry×0.93)                      │
│     ├── Partial Profit (+2.5R or +20%, sell 50%, breakeven)   │
│     ├── Trailing Stop (10-day EMA fast / 21-day EMA standard) │
│     ├── Climax Top (+25% in 10 days on 3x vol, or dist. day)  │
│     └── Time Stop (15-20 days, < +5% gain)                     │
│         │                                                       │
│         ▼                                                       │
│  7. PORTFOLIO HEAT MANAGEMENT                                   │
│     └── Raise stops to breakeven if heat > 80% of max          │
└─────────────────────────────────────────────────────────────────┘
```

## Components

### 1. ExecutionEngine (`src/execution/execution_engine.py`)
Main orchestrator that:
- Processes signals through the complete pipeline
- Builds actionable buy triggers
- Checks portfolio exposure limits
- Manages open positions
- Publishes execution alerts

### 2. SellEngine (`src/execution/sell_engine.py`)
Independent sell signal engine with 5 automated exit rules:
- **Stop Loss**: Hard stop at max(VCP low, entry × 0.93)
- **Partial Profit**: Sell 50% at +2.5R or +20%, move stop to breakeven
- **Trailing Stop**: 10-day EMA (fast >25% gain) or 21-day EMA (standard >10% gain)
- **Climax Top**: +25% in 10 days on 3x volume, or wide-range down day on 1.5x volume
- **Time Stop**: 15-20 days held with < +5% gain

### 3. SignalTracker (`src/execution/signal_tracker.py`)
Post-trade analysis and feedback loop:
- Tracks all trade outcomes (win/loss, R-multiples, MAE/MFE)
- Identifies false positives and missed opportunities
- Generates postmortem reports with edge weight recommendations
- Feeds weights back to edge-signal-aggregator

### 4. ExecutionService (`src/execution/main.py`)
Standalone service that:
- Runs execution cycles on configurable interval (default 60s)
- Checks kill switches (SPY/QQQ < 50 SMA, earnings)
- Processes signals through engine
- Publishes portfolio snapshots to Redis
- Sends alerts via ntfy/WebSocket

## Configuration

### Environment Variables
```bash
# Account & Risk
ACCOUNT_EQUITY=100000
MAX_POSITIONS=8
PORTFOLIO_HEAT_CAP=0.045        # 4.5%
RISK_PER_TRADE=0.0075           # 0.75%
MAX_POSITION_SIZE=0.25          # 25%
MAX_CHASE_PCT=0.03              # 3%
VOLUME_PACE_THRESHOLD=1.4       # 1.4x

# Kill Switches
KILL_SWITCH_SPY_50SMA=true
KILL_SWITCH_QQQ_50SMA=true
KILL_SWITCH_EARNINGS_DAYS=7

# Sell Engine
PARTIAL_PROFIT_R_MULTIPLE=2.5
PARTIAL_PROFIT_PCT=0.20
PARTIAL_PROFIT_SELL_PCT=0.50
TRAILING_GAIN_THRESHOLD=0.10
TRAILING_FAST_GAIN_THRESHOLD=0.25
TRAILING_FAST_EMA_SPAN=10
TRAILING_STANDARD_EMA_SPAN=21
CLIMAX_SURGE_PCT=0.25
CLIMAX_MAX_DAYS=10
CLIMAX_VOLUME_THRESHOLD=3.0
DISTRIBUTION_RANGE_PCT=0.03
DISTRIBUTION_CLOSE_POSITION=0.2
DISTRIBUTION_VOLUME_RATIO=1.5
TIME_STOP_MIN_DAYS=15
TIME_STOP_MAX_DAYS=20
TIME_STOP_MIN_GAIN_PCT=0.05
```

## Docker Compose Services

```yaml
# New services added:
execution-engine:   # Real-time mechanical trading engine
signal-tracker:     # Post-trade analysis & feedback loop
```

## Integration Points

### Dashboard Tab
Access via "⚡ Execution Engine" tab in the sidebar. Features:
- Portfolio health & exposure monitoring
- Open positions with sell analysis
- Signal processing & execution
- Buy/Sell/Watch signal display with formatted alerts

### Alert Format (ntfy/Alpaca)

**BUY Alert:**
```
🟢 NVDA BUY EXECUTED
Price: $142.50
Shares: 85
Stop Loss: $134.00 (-5.9%)
Risk/Share: $8.50
Max Risk: $750.00 (0.75% equity)
Partial Target (+2.5R): $163.75
Position Size: 12.1% of equity
Pivot: $141.20 | Max Chase: $145.44
Signal Score: 82.3 | Phase: 2
```

**SELL Alert:**
```
🚨 NVDA SELL STOP_LOSS
Price: $133.50
Shares: 85
P&L: 🔴 -6.3% (-$765.00)
Days Held: 8
Max Gain: +12.1%
Reason: Hard stop loss hit at $134.00 (initial: $134.00)
```

## Running the Engine

### As Docker Service
```bash
docker-compose up -d execution-engine signal-tracker
```

### As Standalone Python
```bash
# Execution engine
python -m src.execution.main

# Signal tracker
python -m src.execution.signal_tracker
```

### From Dashboard
1. Navigate to "⚡ Execution Engine" tab
2. Configure parameters in sidebar
3. Click "⚡ Execute Signal Processing"
4. View BUY_NOW, SELL_NOW, WATCH signals

## Feedback Loop

The SignalTracker runs daily analysis and produces:
1. **Postmortem Report**: Win rate, R-multiples, MAE/MFE, profit factor
2. **Edge Weights**: Updated weights for signal aggregator by:
   - Exit reason reliability
   - Signal phase performance
   - VCP quality buckets
   - Market regime (SPY phase)
   - Portfolio heat at entry

These weights feed back into the signal generation pipeline to continuously improve signal quality.

## Key Principles

1. **Zero Discretion at Execution**: All rules are mechanical, no human judgment needed at trigger time
2. **Risk-First**: Every position has defined risk before entry
3. **Portfolio-Level Risk**: Heat cap prevents over-concentration
4. **State Tracking**: Every position tracked with highest/lowest prices for MAE/MFE
5. **Continuous Improvement**: Postmortem feeds back into signal weights
6. **Kill Switches**: Market regime and earnings protect from adverse conditions