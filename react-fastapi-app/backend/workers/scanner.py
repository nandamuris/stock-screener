"""Stock scanner worker - scans tickers and generates signals."""

import asyncio
import logging
from typing import List, Optional
from datetime import datetime

from core.config import settings
from core.database import get_db_context
from workers.notifier import ntfy_notifier

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def scan_ticker_batch(worker_id: int, tickers: List[str]):
    """Scan a batch of tickers and generate signals.

    This is the core scanning logic that:
    1. Fetches price data for each ticker
    2. Classifies phase
    3. Scores buy/sell signals
    4. Persists to database
    5. Sends ntfy notifications for high-conviction signals
    """
    from sqlalchemy import select
    from models.sql import Stock, Signal, PriceHistory, Fundamental
    from nandamuri_shared.screening.signal_engine import score_buy_signal, score_sell_signal
    from nandamuri_shared.data.fetcher import YahooFinanceFetcher
    from nandamuri_shared.data.fundamentals_fetcher import (
        fetch_quarterly_financials,
        analyze_fundamentals_for_signal
    )
    from nandamuri_shared.screening.phase_indicators import (
        classify_phase,
        calculate_relative_strength,
        calculate_sma
    )

    fetcher = YahooFinanceFetcher()

    async with get_db_context() as db:
        for ticker in tickers:
            try:
                logger.info(f"[Worker] Scanning {ticker}...")

                # Fetch price data
                price_data = fetcher.fetch_price_history(ticker, period='2y')
                if price_data.empty or len(price_data) < 200:
                    logger.warning(f"[Worker] {ticker}: Insufficient data")
                    continue

                current_price = float(price_data['Close'].iloc[-1])

                # Get or create stock
                result = await db.execute(
                    select(Stock).where(Stock.ticker == ticker.upper())
                )
                stock = result.scalar_one_or_none()
                if not stock:
                    from models.sql import Stock as StockModel
                    stock = StockModel(ticker=ticker.upper())
                    db.add(stock)
                    await db.flush()

                # Save price history to database
                await _save_price_history(db, stock.id, price_data)

                # Classify phase
                phase_info = classify_phase(price_data, current_price)
                phase = phase_info.get('phase', 1)

                # Calculate relative strength vs SPY (need SPY data)
                # For now, use a simple placeholder - SPY comparison would need SPY data fetched first
                rs_series = calculate_relative_strength(
                    price_data['Close'],
                    price_data['Close'],  # Placeholder - use same series if SPY not available
                    period=63
                )

                # Fetch fundamentals for Phase 1/2 (potential buys)
                fundamentals = None
                if phase in [1, 2]:
                    quarterly_data = fetch_quarterly_financials(ticker)
                    fundamentals = analyze_fundamentals_for_signal(quarterly_data)
                    await _save_fundamentals(db, stock.id, quarterly_data)

                # Score buy signal
                if phase == 2:
                    buy_signal = score_buy_signal(
                        ticker=ticker,
                        price_data=price_data,
                        current_price=current_price,
                        phase_info=phase_info,
                        rs_series=rs_series,
                        fundamentals=fundamentals,
                    )

                    if buy_signal.get('is_buy'):
                        await _persist_signal(
                            db, stock, buy_signal, phase_info, price_data, fundamentals
                        )

                        # Send ntfy for high conviction (score >= 85)
                        score = buy_signal.get('score', 0)
                        if score >= 85:
                            await ntfy_notifier.send_buy_signal(
                                ticker=ticker,
                                price=current_price,
                                stop_loss=buy_signal.get('stop_loss', 0),
                                target=buy_signal.get('details', {}).get('reward_target', current_price * 1.3),
                                score=int(score),
                                reason=buy_signal.get('reasons', ['Technical breakout'])[0] if buy_signal.get('reasons') else 'Technical breakout',
                                phase=phase,
                                extra_details={
                                    'rs_slope': buy_signal.get('details', {}).get('rs_slope'),
                                    'volume_ratio': buy_signal.get('details', {}).get('volume_ratio'),
                                }
                            )

                # Score sell signal
                elif phase in [3, 4]:
                    sell_signal = score_sell_signal(
                        ticker=ticker,
                        price_data=price_data,
                        current_price=current_price,
                        phase_info=phase_info,
                        rs_series=rs_series,
                    )

                    if sell_signal.get('is_sell'):
                        await _persist_signal(
                            db, stock, sell_signal, phase_info, price_data, fundamentals
                        )

                        # Send ntfy for high conviction (score >= 80)
                        score = sell_signal.get('score', 0)
                        severity = sell_signal.get('severity', 'low')
                        if score >= 80 and severity in ['critical', 'high']:
                            await ntfy_notifier.send_sell_signal(
                                ticker=ticker,
                                price=current_price,
                                breakdown_level=sell_signal.get('breakdown_level', 0),
                                score=int(score),
                                severity=severity,
                                reason=sell_signal.get('reasons', ['Breakdown'])[0] if sell_signal.get('reasons') else 'Breakdown',
                                phase=phase,
                                extra_details={
                                    'rs_slope': sell_signal.get('details', {}).get('rs_slope'),
                                    'volume_ratio': sell_signal.get('details', {}).get('volume_ratio'),
                                }
                            )

                await db.commit()

            except Exception as e:
                logger.error(f"[Worker] Error scanning {ticker}: {e}", exc_info=True)
                await db.rollback()


async def _save_price_history(db, stock_id: int, price_data):
    """Save price history to database using upsert to handle duplicates."""
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from models.sql import PriceHistory

    # Build records for upsert
    records = []
    for idx, row in price_data.iterrows():
        price_date = idx.date() if hasattr(idx, 'date') else idx

        records.append({
            'stock_id': stock_id,
            'date': price_date,
            'open': float(row['Open']) if 'Open' in row and row['Open'] is not None else None,
            'high': float(row['High']) if 'High' in row and row['High'] is not None else None,
            'low': float(row['Low']) if 'Low' in row and row['Low'] is not None else None,
            'close': float(row['Close']) if 'Close' in row and row['Close'] is not None else None,
            'volume': int(row['Volume']) if 'Volume' in row and row['Volume'] is not None else None,
        })

    if not records:
        return

    # Use PostgreSQL ON CONFLICT DO NOTHING to skip duplicates
    stmt = pg_insert(PriceHistory).values(records)
    stmt = stmt.on_conflict_do_nothing(
        index_elements=['stock_id', 'date']
    )
    await db.execute(stmt)


async def _save_fundamentals(db, stock_id: int, quarterly_data: dict):
    """Save fundamental data to database."""
    from sqlalchemy import select
    from models.sql import Fundamental
    from datetime import datetime

    if not quarterly_data:
        return

    # Check if we already have recent fundamentals
    result = await db.execute(
        select(Fundamental)
        .where(Fundamental.stock_id == stock_id)
        .order_by(Fundamental.fiscal_date.desc())
        .limit(1)
    )
    existing = result.scalar_one_or_none()

    # Only save if no recent data (within 24 hours)
    if existing and existing.fiscal_date:
        from datetime import timedelta
        if datetime.utcnow().date() - existing.fiscal_date < timedelta(days=1):
            return

    # Save latest fundamental snapshot
    fundamental = Fundamental(
        stock_id=stock_id,
        fiscal_date=datetime.utcnow().date(),
        period_type='Q',
        revenue=quarterly_data.get('quarterly_revenue', {}).get('latest') if isinstance(
            quarterly_data.get('quarterly_revenue'), dict
        ) else None,
        market_cap=quarterly_data.get('market_cap'),
        pe_ratio=quarterly_data.get('pe_ratio'),
        pb_ratio=quarterly_data.get('pb_ratio'),
        revenue_yoy=quarterly_data.get('revenue_yoy_change'),
        revenue_qoq=quarterly_data.get('revenue_qoq_change'),
        eps_yoy=quarterly_data.get('eps_yoy_change'),
        eps_qoq=quarterly_data.get('eps_qoq_change'),
        gross_margin=quarterly_data.get('gross_margin'),
        operating_margin=quarterly_data.get('operating_margin'),
        inventory=quarterly_data.get('quarterly_inventory', {}).get('latest') if isinstance(
            quarterly_data.get('quarterly_inventory'), dict
        ) else None,
        inventory_qoq=quarterly_data.get('inventory_qoq_change'),
    )
    db.add(fundamental)


async def _persist_signal(db, stock, signal_data: dict, phase_info: dict,
                          price_data, fundamentals):
    """Persist a signal to the database using upsert."""
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from models.sql import Signal
    from datetime import datetime

    today = datetime.utcnow().date()
    signal_type = signal_data.get('signal_type', 'buy')
    details = signal_data.get('details', {})

    # Build signal data for upsert
    signal_values = {
        'stock_id': stock.id,
        'signal_date': today,
        'signal_time': datetime.utcnow(),
        'signal_type': signal_type,
        'phase': phase_info.get('phase', 2),
        'score': int(signal_data.get('score', 0)),
        'entry_price': float(signal_data.get('current_price', 0)),
        'stop_loss': float(signal_data.get('stop_loss', 0)) if signal_data.get('stop_loss') else None,
        'target_price': float(details.get('reward_target', 0)) if details.get('reward_target') else None,
        'risk_reward': float(details.get('risk_reward_ratio', 0)) if details.get('risk_reward_ratio') else None,
        'sma_20': float(phase_info.get('sma_20', 0)) if phase_info.get('sma_20') else None,
        'sma_50': float(phase_info.get('sma_50', 0)) if phase_info.get('sma_50') else None,
        'sma_200': float(phase_info.get('sma_200', 0)) if phase_info.get('sma_200') else None,
        'rsi': float(details.get('rsi', 0)) if details.get('rsi') else None,
        'volume_ratio': float(details.get('volume_ratio', 0)) if details.get('volume_ratio') else None,
        'rs_slope': float(details.get('rs_slope', 0)) if details.get('rs_slope') else None,
        'distance_50sma': float(phase_info.get('distance_from_50sma', 0)) if phase_info.get('distance_from_50sma') else None,
        'distance_200sma': float(phase_info.get('distance_from_200sma', 0)) if phase_info.get('distance_from_200sma') else None,
        'revenue_yoy': float(details.get('revenue_yoy', 0)) if details.get('revenue_yoy') else None,
        'eps_yoy': float(details.get('eps_yoy', 0)) if details.get('eps_yoy') else None,
        'inventory_qoq': float(details.get('inventory_qoq', 0)) if details.get('inventory_qoq') else None,
        'status': 'open',
    }

    # Use PostgreSQL ON CONFLICT to upsert on (stock_id, signal_date, signal_type)
    stmt = pg_insert(Signal).values(signal_values)
    stmt = stmt.on_conflict_do_update(
        index_elements=['stock_id', 'signal_date', 'signal_type'],
        set_={
            'score': stmt.excluded.score,
            'entry_price': stmt.excluded.entry_price,
            'stop_loss': stmt.excluded.stop_loss,
            'target_price': stmt.excluded.target_price,
            'risk_reward': stmt.excluded.risk_reward,
            'phase': stmt.excluded.phase,
            'sma_20': stmt.excluded.sma_20,
            'sma_50': stmt.excluded.sma_50,
            'sma_200': stmt.excluded.sma_200,
            'rsi': stmt.excluded.rsi,
            'volume_ratio': stmt.excluded.volume_ratio,
            'rs_slope': stmt.excluded.rs_slope,
            'distance_50sma': stmt.excluded.distance_50sma,
            'distance_200sma': stmt.excluded.distance_200sma,
            'revenue_yoy': stmt.excluded.revenue_yoy,
            'eps_yoy': stmt.excluded.eps_yoy,
            'inventory_qoq': stmt.excluded.inventory_qoq,
            'status': stmt.excluded.status,
            'signal_time': stmt.excluded.signal_time,
        }
    )
    await db.execute(stmt)