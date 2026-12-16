#!/bin/bash
set -e

echo "=== Step 1: Create directories ==="
mkdir -p ~/stock-screener/data/daily_scans

echo "=== Step 2: Copy scan file ==="
cp /sessions/epic-admiring-voltae5e15a/mnt/stock-screener/data/daily_scans/scan_2026-12-04.json ~/stock-screener/data/daily_scans/
ls -la ~/stock-screener/data/daily_scans/

echo "=== Step 3: Copy to container ==="
docker exec stock-screener-api mkdir -p /app/data/daily_scans
docker cp ~/stock-screener/data/daily_scans/scan_2026-12-04.json stock-screener-api:/app/data/daily_scans/scan_2026-12-04.json
docker cp /sessions/epic-admiring-voltae5e15a/mnt/stock-screener/shared/load_signals.py stock-screener-api:/app/load_signals.py

echo "=== Step 4: Run load script ==="
docker exec -it stock-screener-api python /app/load_signals.py

echo "=== Step 5: Verify ==="
curl http://localhost:8001/api/v1/screener/signals | jq '. | length'

echo "=== Step 6: Open frontend ==="
open http://localhost:3001
