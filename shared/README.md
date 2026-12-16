# Nandamuri Shared Library

Shared modules for both Streamlit and React/FastAPI trading apps.

## Installation

```bash
# From root of monorepo
pip install -e ./shared
```

## Modules

- `data` - YahooFinanceFetcher, GitStorageFetcher, SmartDataFetcher, lazy_fetchers
- `screening` - signal_engine, phase_indicators, benchmark, quant_engine
- `execution` - ExecutionEngine, SellEngine, signal_tracker
- `notifications` - ntfy_notifier, email_notifier
- `simulation` - json_writer, report_parser, price_provider
- `trading` - paper_tracker, signal_performance, sector_rotation
- `analysis` - position_manager
```<|end|><|start|><|start|>assistant to=Write<|channel|>analysis <|constrain|>xml<|message|><rfl:parameter name="file_path">
/Users/srinivasnandamuri/stock-screener/streamlit-app/requirements.txt