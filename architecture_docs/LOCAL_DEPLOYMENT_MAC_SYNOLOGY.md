# Local Deployment: Mac Studio + Synology NAS

## Hardware Overview

| Device | Role | Specs |
|--------|------|-------|
| **Mac Studio** | Compute (Frontend + Backend + Workers) | M1/M2/M3 Max/Ultra, 32-192GB RAM, Neural Engine |
| **Synology NAS** | Data Layer (PostgreSQL + Redis + Storage) | DSM 7+, Docker, 10GbE optional |

---

## Architecture (Local-First)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        LOCAL NETWORK (10GbE / 1GbE)                          │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌──────────────────────┐         ┌──────────────────────┐                 │
│  │      MAC STUDIO      │         │    SYNOLOGY NAS      │                 │
│  │  (Compute Node)      │  ─────  │  (Data Node)         │                 │
│  │                      │         │                      │                 │
│  │  • React Frontend    │         │  • PostgreSQL 16     │                 │
│  │  • FastAPI Backend   │         │  • Redis 7           │                 │
│  │  • Workers (x4-8)    │         │  • TimescaleDB ext   │                 │
│  │  • Scheduler         │         │  • pgvector ext      │                 │
│  │  • ML/Backtest       │         │  • File Storage      │                 │
│  │                      │         │  • Backup (Hyper Bk) │                 │
│  │  Port: 3000, 8000    │         │  Port: 5432, 6379    │                 │
│  └──────────────────────┘         └──────────────────────┘                 │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Synology NAS Setup (Data Layer)

### 1. Enable Docker on Synology
```
Package Center → Docker → Install
Control Panel → Terminal & SNMP → Enable SSH
```

### 2. Create Data Volumes
```bash
# SSH into Synology
ssh admin@<NAS_IP>

# Create directories for persistence
sudo mkdir -p /volume1/docker/postgres/data
sudo mkdir -p /volume1/docker/redis/data
sudo mkdir -p /volume1/docker/backups
sudo chown -R 1000:1000 /volume1/docker/postgres
sudo chown -R 1000:1000 /volume1/docker/redis
```

### 3. Docker Compose on Synology (via Portainer or SSH)

Create `/volume1/docker/stock-screener-data.yml`:
```yaml
version: '3.8'

services:
  postgres:
    image: pgvector/pgvector:pg16
    container_name: stock-screener-db
    environment:
      POSTGRES_DB: stock_screener
      POSTGRES_USER: screener
      POSTGRES_PASSWORD: ${DB_PASSWORD}  # Set in .env
      POSTGRES_INITDB_ARGS: "--auth-host=scram-sha-256"
    volumes:
      - /volume1/docker/postgres/data:/var/lib/postgresql/data
      - ./init-scripts:/docker-entrypoint-initdb.d
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U screener -d stock_screener"]
      interval: 10s
      timeout: 5s
      retries: 5
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 4G
        reservations:
          memory: 2G

  redis:
    image: redis:7-alpine
    container_name: stock-screener-redis
    command: redis-server --appendonly yes --maxmemory 2gb --maxmemory-policy allkeys-lru
    volumes:
      - /volume1/docker/redis/data:/data
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 3s
      retries: 5
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 3G

  # Optional: Admin interfaces
  pgadmin:
    image: dpage/pgadmin4:latest
    container_name: stock-screener-pgadmin
    environment:
      PGADMIN_DEFAULT_EMAIL: admin@local
      PGADMIN_DEFAULT_PASSWORD: ${PGADMIN_PASSWORD}
      PGADMIN_CONFIG_SERVER_MODE: 'False'
    volumes:
      - /volume1/docker/pgadmin:/var/lib/pgadmin
    ports:
      - "5050:80"
    depends_on: [postgres]
    restart: unless-stopped

  redis-commander:
    image: ghcr.io/joeferner/redis-commander:latest
    container_name: stock-screener-redis-cmd
    environment:
      REDIS_HOSTS: local:redis:6379
      HTTP_USER: admin
      HTTP_PASSWORD: ${REDIS_CMD_PASSWORD}
    ports:
      - "8081:8081"
    depends_on: [redis]
    restart: unless-stopped

networks:
  default:
    name: stock-screener-net
    external: true
```

### 4. Initialize Database Schema
```bash
# Create init script
mkdir -p /volume1/docker/init-scripts
cat > /volume1/docker/init-scripts/01-schema.sql << 'EOF'
-- Enable extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";
CREATE EXTENSION IF NOT EXISTS "btree_gin";
CREATE EXTENSION IF NOT EXISTS "timescaledb" CASCADE;
CREATE EXTENSION IF NOT EXISTS "vector";

-- Create schema (from TRADINGVIEW_LIKE_DASHBOARD.md)
-- ... paste the full SQL schema here ...
EOF
```

### 5. Start Services
```bash
# On Synology SSH
cd /volume1/docker
docker network create stock-screener-net
docker compose -f stock-screener-data.yml up -d

# Verify
docker compose -f stock-screener-data.yml ps
docker logs stock-screener-db
```

---

## Mac Studio Setup (Compute Layer)

### 1. System Requirements
```bash
# Check specs
system_profiler SPHardwareDataType
# Should show: Apple M1/M2/M3 Max/Ultra, 32GB+ RAM

# Install tools
brew install docker docker-compose colima  # Or Docker Desktop
brew install node@20 pnpm python@3.11 uv
brew install postgresql@16 redis  # Client tools only
```

### 2. Docker on Mac Studio (Colima - lightweight)
```bash
# Start Colima (VM-based Docker, faster than Desktop)
colima start --cpu 8 --memory 16 --disk 100 --arch aarch64 --vm-type=vz --rosetta

# Verify
docker version
docker run --rm hello-world
```

### 3. Project Structure on Mac Studio
```
/Users/srinivasnandamuri/
├── stock-screener/              # Your existing repo
│   ├── backend/                 # NEW: FastAPI backend
│   ├── frontend/                # NEW: React frontend
│   ├── workers/                 # NEW: Background workers
│   ├── scheduler/               # NEW: APScheduler jobs
│   ├── src/                     # Existing Python modules
│   ├── scripts/                 # Existing scripts
│   └── docker-compose.compute.yml
└── stock-screener-data/         # Synology mount (optional)
```

### 4. Mac Studio Docker Compose (`docker-compose.compute.yml`)
```yaml
version: '3.8'

services:
  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile
    container_name: stock-screener-api
    environment:
      - DATABASE_URL=postgresql://screener:${DB_PASSWORD}@<NAS_IP>:5432/stock_screener
      - REDIS_URL=redis://:<REDIS_PASSWORD>@<NAS_IP>:6379/0
      - JWT_SECRET=${JWT_SECRET}
      - YAHOO_FINANCE_API_KEY=${YF_KEY}
      - FMP_API_KEY=${FMP_KEY}
      - POLYGON_API_KEY=${POLYGON_KEY}
      - NTFY_TOPIC=${NTFY_TOPIC}
      - NTFY_SERVER=${NTFY_SERVER}
      - PYTHONPATH=/app
    ports:
      - "8000:8000"
    volumes:
      - ./backend:/app
      - ./src:/app/src
      - ./scripts:/app/scripts
    depends_on:
      - redis
    deploy:
      resources:
        limits:
          memory: 4G
        reservations:
          memory: 2G
    restart: unless-stopped
    command: uvicorn main:app --host 0.0.0.0 --port 8000 --reload

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile
    container_name: stock-screener-web
    environment:
      - VITE_API_URL=http://localhost:8000
      - VITE_WS_URL=ws://localhost:8000
    ports:
      - "3000:3000"
    volumes:
      - ./frontend:/app
      - /app/node_modules
    restart: unless-stopped
    command: pnpm dev --host 0.0.0.0

  worker:
    build:
      context: ./backend
      dockerfile: Dockerfile.worker
    container_name: stock-screener-worker
    environment:
      - DATABASE_URL=postgresql://screener:${DB_PASSWORD}@<NAS_IP>:5432/stock_screener
      - REDIS_URL=redis://:<REDIS_PASSWORD>@<NAS_IP>:6379/0
      - PYTHONPATH=/app
    volumes:
      - ./backend:/app
      - ./src:/app/src
      - ./scripts:/app/scripts
    deploy:
      replicas: 4  # Adjust based on CPU cores
      resources:
        limits:
          memory: 2G
    restart: unless-stopped
    command: python -m workers.main

  scheduler:
    build:
      context: ./backend
      dockerfile: Dockerfile
    container_name: stock-screener-scheduler
    environment:
      - DATABASE_URL=postgresql://screener:${DB_PASSWORD}@<NAS_IP>:5432/stock_screener
      - REDIS_URL=redis://:<REDIS_PASSWORD>@<NAS_IP>:6379/0
      - PYTHONPATH=/app
    volumes:
      - ./backend:/app
      - ./src:/app/src
      - ./scripts:/app/scripts
    restart: unless-stopped
    command: python -m scheduler.main

  # Optional: Local ML/backtest GPU acceleration
  ml-runner:
    build:
      context: ./backend
      dockerfile: Dockerfile.ml
    container_name: stock-screener-ml
    environment:
      - DATABASE_URL=postgresql://screener:${DB_PASSWORD}@<NAS_IP>:5432/stock_screener
    volumes:
      - ./backend:/app
      - ./src:/app/src
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
    profiles: ["ml"]
    command: python -m ml.main

networks:
  default:
    external:
      name: stock-screener-net  # Same network name as Synology
```

### 5. Connect Mac Studio to Synology Network
```bash
# On Mac Studio - create external network that matches Synology
docker network create stock-screener-net --driver=bridge --subnet=172.20.0.0/16

# Or use host networking (simpler for local)
# Add to docker-compose.compute.yml:
# network_mode: "host"
# Then remove ports mapping and use localhost:5432, localhost:6379
```

---

## Network Configuration

### Option A: Host Networking (Simplest)
```yaml
# In docker-compose.compute.yml
services:
  backend:
    network_mode: "host"
    # No ports needed - uses localhost:8000 directly
    environment:
      - DATABASE_URL=postgresql://screener:${DB_PASSWORD}@localhost:5432/stock_screener
      - REDIS_URL=redis://:<REDIS_PASSWORD>@localhost:6379/0
```

**Requires:** SSH tunnel from Mac to Synology:
```bash
# On Mac Studio - keep this running (add to ~/.ssh/config)
ssh -L 5432:<NAS_IP>:5432 -L 6379:<NAS_IP>:6379 -L 5050:<NAS_IP>:5050 admin@<NAS_IP> -N

# ~/.ssh/config
Host nas-tunnel
  HostName <NAS_IP>
  User admin
  LocalForward 5432 localhost:5432
  LocalForward 6379 localhost:6379
  LocalForward 5050 localhost:5050
  LocalForward 8081 localhost:8081
  ExitOnForwardFailure yes
  ServerAliveInterval 30
  ServerAliveCountMax 3
```

Then: `ssh nas-tunnel` (run in background with `autossh`)

### Option B: Direct LAN (Cleaner)
```bash
# If both on same subnet with 10GbE
# Use NAS_IP directly in DATABASE_URL
DATABASE_URL=postgresql://screener:pass@10.0.1.50:5432/stock_screener
```

---

## Environment Files

### Synology (`.env.data`)
```bash
# /volume1/docker/.env
DB_PASSWORD=your_strong_postgres_password
PGADMIN_PASSWORD=your_pgadmin_password
REDIS_CMD_PASSWORD=your_redis_commander_password
```

### Mac Studio (`.env.compute`)
```bash
# /Users/srinivasnandamuri/stock-screener/.env
DB_PASSWORD=your_strong_postgres_password
JWT_SECRET=your_jwt_secret_64_chars
YF_KEY=your_yahoo_finance_key
FMP_KEY=your_fmp_key
POLYGON_KEY=your_polygon_key
NTFY_TOPIC=stock-screener
NTFY_SERVER=https://ntfy.sh
```

---

## Backup Strategy (Synology Native)

### 1. Hyper Backup (Built-in)
```
Control Panel → Hyper Backup
  → Backup destination: Local folder /volume1/backups/stock-screener
  → Source: 
    - /volume1/docker/postgres/data
    - /volume1/docker/redis/data
  → Schedule: Daily 2:00 AM
  → Retention: 30 daily, 12 monthly, 3 yearly
  → Integrity check: Enabled
```

### 2. PostgreSQL Logical Backup (Daily)
```bash
# Add to Synology Task Scheduler
# Task: User-defined script
# Schedule: Daily 3:00 AM
docker exec stock-screener-db pg_dump -U screener -d stock_screener --no-owner --no-privileges | gzip > /volume1/docker/backups/db_$(date +\%Y\%m\%d).sql.gz

# Keep last 90 days
find /volume1/docker/backups -name "db_*.sql.gz" -mtime +90 -delete
```

### 3. Sync to Cloud (Optional)
```bash
# Synology Cloud Sync → Backblaze B2 / Wasabi / S3
# Bucket: stock-screener-backups
# Encrypt: Yes (AES-256)
# Schedule: After Hyper Backup completes
```

---

## Development Workflow

### 1. Start Everything
```bash
# On Synology (once)
cd /volume1/docker
docker compose -f stock-screener-data.yml up -d

# On Mac Studio (daily)
cd ~/stock-screener
ssh nas-tunnel &  # If using SSH tunnel
colima start
docker compose -f docker-compose.compute.yml up -d
```

### 2. Access Points
| Service | URL |
|---------|-----|
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| API Docs | http://localhost:8000/docs |
| WebSocket | ws://localhost:8000/ws |
| pgAdmin | http://<NAS_IP>:5050 |
| Redis Commander | http://<NAS_IP>:8081 |

### 3. Hot Reload Development
```bash
# Backend changes → auto-reload (uvicorn --reload)
# Frontend changes → Vite HMR (instant)
# Python src/ changes → Mounted volumes, restart worker if needed
```

---

## Performance Tuning (Mac Studio)

### PostgreSQL (on Synology - adjust for RAM)
```sql
-- In postgresql.conf (via pgAdmin or Docker)
-- For Synology with 8GB+ RAM allocated to container:

shared_buffers = 2GB
effective_cache_size = 6GB
work_mem = 64MB
maintenance_work_mem = 512MB
max_connections = 100
random_page_cost = 1.1  # SSD
effective_io_concurrency = 200
max_worker_processes = 8
max_parallel_workers_per_gather = 4
max_parallel_workers = 8
parallel_setup_cost = 100
parallel_tuple_cost = 0.1
```

### Redis (on Synology)
```conf
# redis.conf
maxmemory 2gb
maxmemory-policy allkeys-lru
save 900 1
save 300 10
save 60 10000
appendonly yes
appendfsync everysec
```

### Mac Studio Workers
```python
# workers/config.py
WORKER_COUNT = 8  # M1 Max = 10 cores, leave 2 for system
BATCH_SIZE = 50
RATE_LIMIT_TPS = 10  # 10 TPS with 8 workers = ~1.25 each
CACHE_TTL = 300  # 5 min Redis cache
```

---

## Monitoring (Local)

### 1. Prometheus + Grafana on Synology
```yaml
# Add to stock-screener-data.yml
  prometheus:
    image: prom/prometheus:latest
    volumes:
      - /volume1/docker/prometheus:/prometheus
      - ./prometheus.yml:/etc/prometheus/prometheus.yml
    ports: ["9090:9090"]
    restart: unless-stopped

  grafana:
    image: grafana/grafana:latest
    volumes:
      - /volume1/docker/grafana:/var/lib/grafana
    ports: ["3001:3000"]
    environment:
      GF_SECURITY_ADMIN_USER: admin
      GF_SECURITY_ADMIN_PASSWORD: ${GRAFANA_PASSWORD}
    restart: unless-stopped
```

### 2. Key Dashboards
- **System:** Node Exporter (CPU, RAM, Disk, Network)
- **PostgreSQL:** pg_exporter (connections, queries, cache hit ratio)
- **Redis:** redis_exporter (memory, hit rate, latency)
- **App:** Custom metrics (signals generated, win rate, API latency)

---

## Cost Comparison

| Component | Cloud (Monthly) | Local (One-time) |
|-----------|-----------------|------------------|
| Compute | $24-40/mo | Mac Studio (owned) |
| Database | $15-50/mo | Synology (owned) |
| Redis | $10-20/mo | Synology (owned) |
| Storage | $5-20/mo | Synology (owned) |
| Backup | $5-10/mo | Hyper Backup (free) |
| **Total/Year** | **$700-1,700** | **$0** (after hardware) |

---

## Security Checklist

- [ ] Strong passwords in `.env` files (use `openssl rand -base64 32`)
- [ ] Synology: Firewall allow only Mac Studio IP for 5432, 6379
- [ ] Synology: Disable SSH after tunnel setup, or use key-only auth
- [ ] Mac Studio: `colima` with `--vm-type=vz` (hardened runtime)
- [ ] Network: VLAN separation if possible (IoT vs Compute vs Data)
- [ ] HTTPS: Self-signed certs for local, or Tailscale Funnel for remote access
- [ ] Tailscale: Install on both for secure remote access without port forwarding

---

## Remote Access (Optional)

```bash
# Install Tailscale on both devices
# Mac Studio: brew install tailscale; sudo tailscale up
# Synology: Package Center → Tailscale → Install

# Then access from anywhere:
# Frontend: http://<mac-studio-tailscale-ip>:3000
# API: http://<mac-studio-tailscale-ip>:8000
# pgAdmin: http://<nas-tailscale-ip>:5050
```

---

## Migration from Current System

```bash
# 1. Backup current
cp -r stock-screener stock-screener.backup.$(date +%Y%m%d)

# 2. Set up Synology data layer (run once)
# Follow steps above

# 3. Set up Mac Studio compute layer
cd ~/stock-screener
# Create backend/, frontend/, workers/, scheduler/ structure
# Copy existing src/ to new structure

# 4. Run both in parallel for 1 week
# Old: cron at 6:30 AM
# New: scheduler at 6:30 AM (different mechanism)

# 5. Validate signal parity
# Compare old vs new signals daily

# 6. Switch ntfy notifier to new system
# Update .env with new signal format

# 7. Decommission old cron
crontab -e  # Remove old line
```

---

## Next Steps

1. **Confirm Synology model** (RAM, CPU, volume layout)
2. **Confirm Mac Studio specs** (M1/M2/M3, RAM, storage)
3. **Decide network approach** (SSH tunnel vs direct LAN vs Tailscale)
4. **Pick v1 features** (Charts + Screener + Signals = core)
5. **I'll generate the starter repo structure** with all Docker files

Want me to create the starter project structure now?