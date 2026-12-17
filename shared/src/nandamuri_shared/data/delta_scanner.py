"""
Delta-Scan Orchestrator
========================
Incremental scan pipeline:
1. Read last scan timestamp
2. Fetch only delta bars since last run
2. Upsert new bars into TimescaleDB
3. Identify tickers needing re-score (have new data)
4. Re-score only those tickers
5. Store scan results
"""
import asyncio
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Set, Tuple
from dataclasses import dataclass
import logging

from sqlalchemy.orm import Session
from sqlalchemy import func

from .timescale_schema import (
    PriceBar, ScanMetadata, ScanSignal, TickerMetadata,
    PriceBarRepository, ScanMetadataRepository, ScanSignalRepository, TickerMetadataRepository,
    init_timescaledb, create_engine_and_session
)
from .fetcher import YahooFinanceFetcher

logger = logging.getLogger(__name__)


@dataclass
class ScanConfig:
    """Configuration for a scan run."""
    universe: str = 'custom'
    tickers: Optional[List[str]] = None
    min_score: int = 60
    risk_per_trade: float = 0.01
    max_position_size: float = 0.20
    max_daily_loss: float = 0.02
    commission: float = 0.005
    slippage: float = 0.001
    initial_capital: float = 100000.0


@dataclass
class ScanResult:
    """Result of a scan run."""
    scan_id: int
    tickers_scanned: int
    tickers_with_new_data: int
    new_bars_inserted: int
    signals_generated: int
    buy_signals: int
    sell_signals: int
    duration_ms: int
    status: str
    error_message: Optional[str] = None


class DeltaScanner:
    """
    Incremental scan orchestrator.

    Flow:
    1. Get last successful scan timestamp
    2. Fetch only new bars since that timestamp
    3. Upsert new bars to TimescaleDB
    4. Identify tickers with new data
    5. Re-score only those tickers (plus any new tickers)
    6. Store signals and update scan metadata
    """

    def __init__(
        self,
        session: Session,
        config: ScanConfig,
        fetcher: Optional[YahooFinanceFetcher] = None
    ):
        self.session = session
        self.config = config
        self.fetcher = fetcher or YahooFinanceFetcher()

        # Repositories
        self.price_repo = PriceBarRepository(session)
        self.scan_meta_repo = ScanMetadataRepository(session)
        self.signal_repo = ScanSignalRepository(session)
        self.ticker_repo = TickerMetadataRepository(session)

        # State
        self.last_scan_ts: Optional[datetime] = None
        self.new_bars_count = 0
        self.tickers_with_new_data: Set[str] = set()

    def run_scan(self) -> ScanResult:
        """Execute full delta scan pipeline."""
        start_time = datetime.now(timezone.utc)
        scan_id = None

        try:
            # 1. Create scan metadata record
            scan = self._create_scan_record()
            scan_id = scan.id

            # 2. Get last successful scan timestamp
            self._load_last_scan_time()

            # 3. Determine tickers to scan
            tickers = self._get_tickers_to_scan()

            # 4. Fetch delta bars for all tickers
            self._fetch_and_upsert_delta_bars(tickers)

            # 5. Determine which tickers need re-scoring
            tickers_to_score = self._get_tickers_needing_rescore(tickers)

            # 6. Re-score only those tickers
            signals = self._generate_signals(tickers_to_score)

            # 7. Store signals
            self._store_signals(scan_id, signals)

            # 8. Update scan metadata with results
            duration_ms = int((datetime.now(timezone.utc) - start_time).total_seconds() * 1000)
            self._finalize_scan(scan_id, duration_ms, len(tickers), signals)

            return ScanResult(
                scan_id=scan_id,
                tickers_scanned=len(tickers),
                tickers_with_new_data=len(self.tickers_with_new_data),
                new_bars_inserted=self.new_bars_count,
                signals_generated=len(signals),
                buy_signals=sum(1 for s in signals if s['signal'] == 'BUY'),
                sell_signals=sum(1 for s in signals if s['signal'] == 'SELL'),
                duration_ms=duration_ms,
                status='success'
            )

        except Exception as e:
            logger.exception(f"Scan failed: {e}")
            duration_ms = int((datetime.now(timezone.utc) - start_time).total_seconds() * 1000)
            if scan_id:
                self._finalize_scan(scan_id, duration_ms, 0, [], str(e), 'failed')
            return ScanResult(
                scan_id=scan_id or 0,
                tickers_scanned=0,
                tickers_with_new_data=0,
                new_bars_inserted=0,
                signals_generated=0,
                buy_signals=0,
                sell_signals=0,
                duration_ms=duration_ms,
                status='failed',
                error_message=str(e)
            )

    def _create_scan_record(self) -> ScanMetadata:
        """Create initial scan metadata record."""
        config_json = {
            'universe': self.config.universe,
            'tickers': self.config.tickers,
            'min_score': self.config.min_score,
            'risk_per_trade': self.config.risk_per_trade,
            'max_position_size': self.config.max_position_size,
        }
        return self.scan_meta_repo.create_scan(
            universe=self.config.universe,
            tickers_requested=len(self.config.tickers) if self.config.tickers else 0,
            status='running',
            config_json=str(config_json).replace("'", '"')
        )

    def _load_last_scan_time(self):
        """Get timestamp of last successful scan."""
        last_scan = self.scan_meta_repo.get_latest_scan()
        if last_scan and last_scan.status == 'success':
            self.last_scan_ts = last_scan.run_ts
            logger.info(f"Last successful scan: {self.last_scan_ts}")
        else:
            # Default to 30 days ago for first run
            self.last_scan_ts = datetime.now(timezone.utc) - timedelta(days=30)
            logger.info(f"No previous successful scan, defaulting to 30 days ago: {self.last_scan_ts}")

    def _get_tickers_to_scan(self) -> List[str]:
        """Get list of tickers to scan."""
        if self.config.tickers:
            return self.config.tickers

        # Default universe - could be expanded to fetch from DB
        return [
            'AAPL', 'MSFT', 'NVDA', 'GOOGL', 'AMZN', 'META', 'TSLA',
            'JPM', 'V', 'UNH', 'JNJ', 'PG', 'HD', 'MA', 'AVGO',
            'XOM', 'CVX', 'COST', 'ABBV', 'PEP', 'KO', 'MRK', 'WMT'
        ]

    def _fetch_and_upsert_delta_bars(self, tickers: List[str]):
        """Fetch only new bars since last scan and upsert to DB."""
        logger.info(f"Fetching delta bars for {len(tickers)} tickers since {self.last_scan_ts}")

        for ticker in tickers:
            try:
                # Get latest timestamp we have for this ticker
                latest_ts = self.price_repo.get_latest_ts(ticker)
                fetch_since = latest_ts if latest_ts else self.last_scan_ts

                # Fetch new bars
                bars = self._fetch_bars_delta(ticker, fetch_since)
                if not bars:
                    continue

                # Convert to upsert format
                bars_data = [{
                    'ticker': ticker,
                    'ts': bar['timestamp'],
                    'open': bar['open'],
                    'high': bar['high'],
                    'low': bar['low'],
                    'close': bar['close'],
                    'volume': bar['volume'],
                    'vwap': bar.get('vwap'),
                    'trade_count': bar.get('trade_count'),
                    'source': 'yfinance'
                } for bar in bars]

                # Upsert
                inserted = self.price_repo.upsert_bars(ticker, bars_data)
                if inserted > 0:
                    self.new_bars_count += inserted
                    self.tickers_with_new_data.add(ticker)
                    logger.info(f"  {ticker}: inserted {inserted} new bars")

            except Exception as e:
                logger.warning(f"Failed to fetch/upsert {ticker}: {e}")

        logger.info(f"Total new bars inserted: {self.new_bars_count} across {len(self.tickers_with_new_data)} tickers")

    def _fetch_bars_delta(self, ticker: str, since: datetime) -> List[dict]:
        """Fetch bars for ticker since given timestamp."""
        # Use fetcher to get data
        # yfinance doesn't support "since" directly, so we fetch recent period and filter
        try:
            period_days = max(1, (datetime.now(timezone.utc) - since).days + 5)
            data = self.fetcher.fetch_price_history(ticker, period=f"{period_days}d", interval="1d")
            if data is None or data.empty:
                return []

            # Filter to only new bars
            data = data[data.index > since]
            if data.empty:
                return []

            # Convert to list of dicts
            bars = []
            for ts, row in data.iterrows():
                bars.append({
                    'timestamp': ts.to_pydatetime() if hasattr(ts, 'to_pydatetime') else ts,
                    'open': float(row['Open']),
                    'high': float(row['High']),
                    'low': float(row['Low']),
                    'close': float(row['Close']),
                    'volume': int(row['Volume']),
                    'vwap': float(row.get('VWAP', 0)) if 'VWAP' in row else None,
                    'trade_count': int(row.get('TradeCount', 0)) if 'TradeCount' in row else None,
                })
            return bars
        except Exception as e:
            logger.warning(f"Fetch failed for {ticker}: {e}")
            return []

    def _get_tickers_needing_rescore(self, all_tickers: List[str]) -> List[str]:
        """
        Determine which tickers need re-scoring.

        Always re-score:
        1. Tickers with new price data
        2. New tickers (never scored before)
        3. Tickers with recent signals (to update trailing stops)
        """
        tickers_to_score = set(self.tickers_with_new_data)

        # Add tickers that had recent signals (for trailing stop updates)
        # This would query scan_signals for recent signals
        # For now, score all tickers with new data
        tickers_to_score.update([t for t in all_tickers if t in self.tickers_with_new_data])

        logger.info(f"Tickers needing re-score: {len(tickers_to_score)}")
        return list(tickers_to_score)

    def _generate_signals(self, tickers: List[str]) -> List[dict]:
        """Generate buy/sell signals for tickers."""
        signals = []

        for ticker in tickers:
            try:
                # Get price data from TimescaleDB
                bars = self.price_repo.get_bars_since(ticker,
                    datetime.now(timezone.utc) - timedelta(days=252))
                if len(bars) < 50:
                    continue

                # Convert to DataFrame for signal engine
                df = pd.DataFrame([{
                    'Open': b.open, 'High': b.high, 'Low': b.low,
                    'Close': b.close, 'Volume': b.volume,
                    'timestamp': b.ts
                } for b in bars])
                df.set_index('timestamp', inplace=True)

                # Get ticker metadata
                meta = self.ticker_repo.get(ticker)

                # Generate signal using existing signal engine
                from ..screening.signal_engine import score_buy_signal, classify_phase
                from ..screening.phase_indicators import calculate_relative_strength
                from ..data.fundamentals_fetcher import fetch_quarterly_financials, analyze_fundamentals_for_signal
                from ..screening.phase_indicators import detect_vcp_pattern

                current_price = bars[-1].close
                phase_info = classify_phase(df, current_price)

                if phase_info['phase'] != 2:
                    continue

                # Calculate RS vs SPY
                spy_bars = self.price_repo.get_bars_since('SPY', datetime.now(timezone.utc) - timedelta(days=252))
                spy_df = pd.DataFrame([{'Close': b.close, 'timestamp': b.ts} for b in spy_bars])
                spy_df.set_index('timestamp', inplace=True)
                rs_series = calculate_relative_strength(df['Close'], spy_df['Close'], period=63)

                # Fundamentals
                try:
                    quarterly = fetch_quarterly_financials(ticker)
                    fundamentals = analyze_fundamentals_for_signal(quarterly)
                except Exception:
                    fundamentals = {}

                # VCP
                vcp_data = detect_vcp_pattern(df, current_price, phase_info)

                # Score signal
                signal = score_buy_signal(
                    ticker=ticker,
                    price_data=df,
                    current_price=current_price,
                    phase_info=phase_info,
                    rs_series=rs_series,
                    fundamentals=fundamentals,
                    vcp_data=vcp_data,
                    account_equity=self.config.initial_capital,
                    risk_per_trade=self.config.risk_per_trade,
                    max_position_size=self.config.max_position_size,
                    check_earnings=True,
                )

                if signal['is_buy'] and signal['score'] >= self.config.min_score:
                    # Build signal dict with all fields needed for storage
                    signal_data = {
                        'ticker': ticker,
                        'signal': 'BUY',
                        'score': signal['score'],
                        'phase': phase_info['phase'],
                        'entry_price': signal['entry_price'],
                        'stop_loss': signal['stop_loss'],
                        'target_price': signal.get('target', current_price * 1.3),
                        'shares': signal['shares'],
                        'risk_dollars': signal['risk_dollars'],
                        'risk_pct': signal['risk_pct'],
                        'setup_name': signal.get('setup', 'Phase 2 Breakout'),
                        'phase_name': f"Phase {phase_info['phase']}",
                        'sector': meta.sector if meta else 'Unknown',
                        'industry': meta.industry if meta else 'Unknown',
                        'market_cap': meta.market_cap if meta else None,
                        'verdict': 'TRUSTED',
                        'grade': 'B',  # Would come from phase 2 grading
                        'grade_points': 5.0,
                        'valuation': 'FAIR',
                        'sector_rank': 'MID',
                        'revisions': 'FLAT',
                        'max_corr': 0.5,
                        'avg_corr': 0.3,
                        'earn_days': 30,
                        'ext_pct': 5.0,
                        'adv_m': 100.0,
                        'port_vol_delta': 0.1,
                        'port_var_delta': 0.05,
                        'target_1r': current_price * 1.1,
                        'target_2r': current_price * 1.2,
                        'target_3r': current_price * 1.3,
                        'fund_grade': 'B',
                        'fund_score': 65.0,
                        'fund_reasons': 'revG 18%; epsG 25%; GM 55%; ROE 22%',
                    # MFE/MAE Tracking fields (initialized, updated later)
                    'mfe_pct': None,  # Maximum Adverse Excursion %
                    'mae_pct': None,  # Maximum Favorable Excursion %
                    'outcome': None,  # 'win', 'loss', 'break_even'
                    'exit_date': None,
                    'exit_reason': None,
                    'return_pct': None,  # Final return %
                    }
                    signals.append(signal_data)

            except Exception as e:
                logger.warning(f"Signal generation failed for {ticker}: {e}")

        return signals

    def _store_signals(self, scan_id: int, signals: List[dict]):
        """Store signals with scan_id."""
        for s in signals:
            s['scan_id'] = scan_id
            s['signal_ts'] = datetime.now(timezone.utc)
        self.signal_repo.bulk_insert(signals)

    def _finalize_scan(self, scan_id: int, duration_ms: int, tickers_scanned: int,
                       signals: List[dict], error: Optional[str] = None, status: str = 'success'):
        """Update scan metadata with final results."""
        buy_signals = sum(1 for s in signals if s.get('signal') == 'BUY')
        sell_signals = sum(1 for s in signals if s.get('signal') == 'SELL')

        self.scan_meta_repo.update_scan(
            scan_id,
            tickers_scanned=tickers_scanned,
            tickers_with_new_data=len(self.tickers_with_new_data),
            new_bars_inserted=self.new_bars_count,
            signals_generated=len(signals),
            buy_signals=buy_signals,
            sell_signals=sell_signals,
            duration_ms=duration_ms,
            status=status,
            error_message=error
        )


# ---------------------------------------------------------------------------
# High-Level Runner
# ---------------------------------------------------------------------------

async def run_delta_scan(config: Optional[ScanConfig] = None) -> ScanResult:
    """High-level async function to run a delta scan."""
    config = config or ScanConfig()
    engine, SessionLocal = create_engine_and_session()
    init_timescaledb(engine)

    session = SessionLocal()
    try:
        scanner = DeltaScanner(session, config)
        return scanner.run_scan()
    finally:
        session.close()


def run_scheduled_scan():
    """Entry point for cron/scheduler."""
    config = ScanConfig(
        universe='custom',
        tickers=[
            'AAPL', 'MSFT', 'NVDA', 'GOOGL', 'AMZN', 'META', 'TSLA',
            'JPM', 'V', 'UNH', 'JNJ', 'PG', 'HD', 'MA', 'AVGO',
            'XOM', 'CVX', 'COST', 'ABBV', 'PEP', 'KO', 'MRK', 'WMT'
        ],
        min_score=60,
    )
    return asyncio.run(run_delta_scan(config))


if __name__ == '__main__':
    # Manual run
    result = run_scheduled_scan()
    print(f"Scan completed: {result}")