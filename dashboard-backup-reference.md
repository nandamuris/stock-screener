# Stock Screener - Working Dashboard Backup Reference

## Backup Created
- Date: 2026-12-28
- Git tag: `working-dashboard-2026-12-28` (points to commit `75360590`)
- Local backup file: `streamlit-app/screener_dashboard_final.py.working-backup`
- Commit: `75360590` ("feat: add all remaining pro features (bracket orders, alerts, dashboard, charts, tables)")

## Revert Commands

### Option 1 — Using git tag (local)
```bash
git checkout working-dashboard-2026-12-28 -- streamlit-app/screener_dashboard_final.py
docker cp streamlit-app/screener_dashboard_final.py stock-screener-streamlit:/app/screener_dashboard_final.py
docker restart stock-screener-streamlit
```

### Option 2 — Using local backup file
```bash
cp streamlit-app/screener_dashboard_final.py.working-backup streamlit-app/screener_dashboard_final.py
docker cp streamlit-app/screener_dashboard_final.py stock-screener-streamlit:/app/screener_dashboard_final.py
docker restart stock-screener-streamlit
```

### Option 3 — Using commit hash
```bash
git checkout 75360590 -- streamlit-app/screener_dashboard_final.py
docker cp streamlit-app/screener_dashboard_final.py stock-screener-streamlit:/app/screener_dashboard_final.py
docker restart stock-screener-streamlit
```

## Context
- Dashboard was reverted from newer versions to `75360590` because newer versions caused issues
- The stale-signal warning fix was reverted as part of this
- All dashboard tabs are showing properly at this commit
- Scan data: `latest.json` has `scan_date: 2026-12-12` (35 buys, 76 sells)
- Newer scan `scan_2026-12-28.json` is empty (0 buys, 0 sells) — market regime gate suppressed signals

## GitHub Push Note
- Git tag push to GitHub failed due to proxy (403) — tag is local only
- To push when network allows: `git push origin working-dashboard-2026-12-28`
