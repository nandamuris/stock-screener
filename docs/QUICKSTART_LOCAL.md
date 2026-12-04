# Quick Start: Local Deployment on Mac Studio

This guide covers running the **new TradingView-like dashboard** locally on your Mac Studio with PostgreSQL, Redis, and the React frontend.

## 🖥️ Hardware Requirements

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| RAM | 16 GB | 24 GB (Mac Studio M5 Pro) |
| CPU | 8 cores | 10+ cores |
| Disk | 50 GB free | 100 GB free |
| External Drive | - | 4 TB for PostgreSQL/Redis data |

## 🚀 One-Command Start

```bash
cd /Users/srinivasnandamuri/stock-screener

# 1. Configure external drive path (your 4TB drive)
mkdir -p /Volumes/External/stock-screener/postgres
mkdir -p /Volumes/External/stock-screener/redis

# 2. Copy and edit environment
cp .env.example .env
# Edit .env: JWT_SECRET, API keys, EXTERNAL_DRIVE_PATH=/Volumes/External

# 3. Start everything
docker compose up -d
```

## ✅ Verify Services

```bash
# Check all containers running
docker compose ps

# Expected output:
# NAME                     STATUS
# stock-screener-db        healthy (PostgreSQL)
# stock-screener-redis     healthy (Redis)
# stock-screener-api       running (FastAPI on :8000)
# stock-screener-worker    running (6 replicas)
# stock-screener-scheduler running
# stock-screener-web       running (React on :3000)

# Test API
curl http://localhost:8000/health
# {"status":"healthy","app":"Stock Screener","version":"1.0.0"}

# Test WebSocket
# Open browser dev tools → Network → WS → ws://localhost:8000/ws
```

## 🌐 Access Points

| Service | URL | Description |
|---------|-----|-------------|
| **Dashboard** | http://localhost:3000 | Main TradingView-like UI |
| **API Docs** | http://localhost:8000/docs | Swagger/OpenAPI |
| **WebSocket** | ws://localhost:8000/ws | Real-time updates |

## 📱 Phone Notifications (ntfy)

1. Install **ntfy** app on iOS/Android
2. Subscribe to topic: `stock-screener`
3. Enable push notifications
4. You'll receive:
   - 🔥 **Strong BUY** (score ≥ 85) - immediate
   - 🔴 **Critical SELL** (score ≥ 80) - immediate
   - 📊 **Daily Summary** - end of day

## 🛠️ Development Commands

```bash
# View logs
docker compose logs -f backend
docker compose logs -f worker
docker compose logs -f frontend
docker compose logs -f postgres

# Restart specific service
docker compose restart backend

# Run backend tests
docker compose exec backend pytest

# Run frontend type check
docker compose exec frontend npx tsc --noEmit

# Shell into backend
docker compose exec backend bash

# Shell into database
docker compose exec postgres psql -U screener -d stock_screener
```

## 🗂️ Data Locations

| Data | Location |
|------|----------|
| PostgreSQL data | `/Volumes/External/stock-screener/postgres` |
| Redis data | `/Volumes/External/stock-screener/redis` |
| Application code | `/Users/srinivasnandamuri/stock-screener` (mounted) |

## ⚙️ Configuration

### .env Key Variables

```bash
# Database
DB_PASSWORD=your_strong_password
EXTERNAL_DRIVE_PATH=/Volumes/External

# Security
JWT_SECRET=your_32_char_secret_key_here

# Notifications
NTFY_TOPIC=stock-screener
NTFY_SERVER=https://ntfy.sh

# Screening
SCREENING_TICKERS=AAPL,MSFT,NVDA,GOOGL,AMZN,META,...
SCREENING_MIN_SIGNAL=70
WORKER_COUNT=6

# External APIs (optional)
FMP_API_KEY=your_key
POLYGON_API_KEY=your_key
```

### Customize Screening Universe

Edit `SCREENING_TICKERS` in `.env`:
```bash
# S&P 500 (default)
SCREENING_TICKERS=AAPL,MSFT,NVDA,GOOGL,AMZN,META,TSLA,JPM,V,UNH,LLY,AVGO,BRK-B,XOM,MA,HD,PG,COST,JNJ,WMT,ABBV,BAC,CVX,MRK,KO,PEP,TMO,ACN,CSCO,ADBE,MCD,CRM,LIN,ABT,AMD,DHR,VZ,NFLX,TXN,NEE,WFC,PM,BMY,RTX,HON,QCOM,UNP,SPGI,LOW,INTU,IBM,GS,CAT,BLK,GE,AXP,PLD,ISRG,MDT,SYK,ADI,AMGN,BKNG,T,VRTX,GILD,ADP,MDLZ,CB,REGN,SO,C,PGR,CI,DUK,ZTS,EQIX,MO,TMUS,CL,SHW,LRCX,MMC,PYPL,SLB,ICE,EL,APD,MU,NOW,FCX,EOG,BSX,AON,ITW,PNC,WM,CME,NOC,ECL,FIS,GD,APH,HUM,MAR,ORCL,AJG,SNPS,ROST,MSI,CDNS,TRV,FTNT,PSX,MPC,NSC,ADSK,CTAS,OXY,MCK,AZO,PCAR,MCO,KLAC,MNST,MCHP,CSX,CARR,PH,PAYX,TT,AEP,DG,KMB,WELL,EXC,AFL,FDX,CHTR,SRE,TDG,ROK,PSA,LULU,KMI,O,MPWR,IDXX,CTSH,DLR,MSCI,CTVA,TEL,HLT,SPG,SYF,BK,GM,DXCM,FISV,CBRE,GIS,HCA,EW,KDP,ANET,RMD,VLO,FAST,ODFL,DHI,IR,ON,WMB,NXPI,WDAY,D,COF,STZ,YUM,MRVL,KHC,PPG,MTD,WTW,LEN,MTB,AME,DVN,K,CPRT,ETN,VICI,TTWO,FANG,MLM,BKR,LHX,EXPE,ALGN,A,IQV,NDAQ,CEG,CPB,PAYC,DOV,KEYS,URI,CMI,XYL,BIIB,WEC,AOS,TSCO,HPE,CAH,VRSK,CF,AVB,TROW,ES,JCI,EFX,SBAC,ARE,GRMN,ENPH,PTC,HOLX,ALLE,MKC,DXC,EPAM,PKG,J,IPG,RCL,UAL,LUV,DAL,AAL,CCL,NCLH,MGM,WYNN,LVS,CZR,BYD,PANW,MELI,CRWD,ABNB,ARM,ANT,AMDL,NBIS,ORCX,AMZU,AVGO,NOK,CRWV,SKHY,AKAM,RIOT,JMIA,SPCX,MDB,MCD,HIMS,TSM,IONQ,PYPL,ORCLS,PLTR,BABA,AMD,CRCL,GGLL,NVDL,CIFR,SMCI,GEHC,PDD,DASH,TEAM,DDOG,ZS,MDB,TTD,CDW,ROP,DLTR,WBD,ILMN,WBA,SIRI,EBAY,LCID,RIVN,ZM,OKTA,DOCU
```

## 📅 Scheduled Jobs

| Job | Schedule | Description |
|-----|----------|-------------|
| Daily Scan | 6:30 AM Mon-Fri | Full universe scan |
| Signal Outcomes | Every hour | MFE/MAE updates |
| Market Breadth | Every 15 min | Breadth metrics |

## 🔍 Troubleshooting

### PostgreSQL Won't Start
```bash
# Check logs
docker compose logs postgres

# Verify external drive
ls -la /Volumes/External/stock-screener/postgres

# Check permissions
sudo chown -R 1000:1000 /Volumes/External/stock-screener
```

### Frontend Not Loading
```bash
# Check frontend logs
docker compose logs frontend

# Verify API proxy
# vite.config.ts should have proxy for /api → http://localhost:8000
```

### Workers Not Processing
```bash
# Check worker logs
docker compose logs worker

# Verify tickers loaded
docker compose exec backend python -c "from core.config import get_screening_tickers; print(get_screening_tickers())"
```

### Reset Everything
```bash
# Stop and remove volumes
docker compose down -v

# Clear external drive data
sudo rm -rf /Volumes/External/stock-screener/postgres/*
sudo rm -rf /Volumes/External/stock-screener/redis/*

# Restart
docker compose up -d
```

## 📊 Useful SQL Queries

```sql
-- Latest signals
SELECT s.*, st.ticker 
FROM signals s 
JOIN stocks st ON s.stock_id = st.id 
ORDER BY s.signal_date DESC, s.score DESC 
LIMIT 20;

-- Signal performance
SELECT 
    COUNT(*) as total,
    COUNT(CASE WHEN status='closed' THEN 1 END) as closed,
    AVG(return_pct) as avg_return,
    SUM(CASE WHEN return_pct > 0 THEN 1 ELSE 0 END)::float / 
        NULLIF(COUNT(CASE WHEN status='closed' THEN 1 END), 0) * 100 as win_rate
FROM signals;

-- Market breadth history
SELECT date, advancers, decliners, phase2_pct, uptrend_ratio
FROM market_breadth
ORDER BY date DESC
LIMIT 30;

-- Open positions
SELECT p.*, st.ticker 
FROM positions p 
JOIN stocks st ON p.stock_id = st.id 
WHERE p.is_open = true;
```

## 🤝 Integration with Existing System

Your existing Python modules in `src/` are **mounted** into the Docker containers:
- `src/data/` - Fetchers, storage, Robinhood
- `src/screening/` - Signal engine, phase indicators
- `src/notifications/` - ntfy, Slack
- `src/analysis/` - Position manager

The new backend **uses your existing signal engine**:
```python
# In workers/scanner.py
from src.screening.signal_engine import score_buy_signal, score_sell_signal
from src.data.fetcher import YahooFinanceFetcher
from src.screening.phase_indicators import classify_phase, calculate_relative_strength
```

## 🎯 Next Steps

1. **Add FMP API key** for detailed quarterly fundamentals
2. **Add Polygon.io key** for real-time institutional data
3. **Create custom screens** in the Screener page
4. **Configure watchlists** in the Dashboard
5. **Set up backtesting** strategies

## 📞 Support

Check logs first:
```bash
docker compose logs -f backend | grep -i error
docker compose logs -f worker | grep -i error
```

For schema issues:
```bash
docker compose exec postgres psql -U screener -d stock_screener -c "\dt"
```

---

**Built for Mac Studio M5 Pro + 24GB RAM + 4TB External Drive**  
Zero cloud costs • Full control • TradingView-level features