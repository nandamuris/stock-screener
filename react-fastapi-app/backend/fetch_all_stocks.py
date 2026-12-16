"""Fetch price history for all stocks in the DB using Polygon/FMP fallback."""
import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import select, text
from core.database import Base
import models.sql
from nandamuri_shared.data.fetcher import YahooFinanceFetcher

DATABASE_URL = os.environ.get('DATABASE_URL', 'postgresql+asyncpg://screener:stock_screener_dev_password_2026@postgres:5432/stock_screener')

async def main():
    engine = create_async_engine(DATABASE_URL)
    fetcher = YahooFinanceFetcher()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

        # Import models inside the async context
        from models.sql import Stock, PriceHistory

        # Get all active stocks - fetch id and ticker explicitly
        result = await conn.execute(select(Stock.id, Stock.ticker).where(Stock.is_active == True))
        stocks = result.all()  # List of (id, ticker) tuples
        print(f"Found {len(stocks)} stocks in DB")

        fetched = 0
        skipped = 0
        failed = 0

        for stock_id, ticker in stocks:
            # Check if price data already exists
            existing = await conn.execute(
                select(PriceHistory.id).where(PriceHistory.stock_id == stock_id).limit(1)
            )
            if existing.scalar_one_or_none():
                skipped += 1
                continue

            print(f"Fetching {ticker}...", end=' ', flush=True)
            prices = fetcher.fetch_price_history(ticker, period='2y', interval='1d')
            if prices.empty:
                print("FAILED")
                failed += 1
                continue

            # Insert price records
            records = []
            for idx, row in prices.iterrows():
                price_date = idx.date() if hasattr(idx, 'date') else idx
                records.append({
                    "stock_id": stock_id,
                    "date": price_date,
                    "open": float(row['Open']) if row['Open'] is not None else None,
                    "high": float(row['High']) if row['High'] is not None else None,
                    "low": float(row['Low']) if row['Low'] is not None else None,
                    "close": float(row['Close']) if row['Close'] is not None else None,
                    "volume": int(row['Volume']) if row['Volume'] is not None else None,
                })

            if records:
                try:
                    await conn.execute(
                        text("""
                            INSERT INTO price_history (stock_id, date, open, high, low, close, volume)
                            VALUES (:stock_id, :date, :open, :high, :low, :close, :volume)
                            ON CONFLICT (stock_id, date) DO NOTHING
                        """),
                        records
                    )
                    fetched += 1
                    print(f"OK ({len(records)} records)")
                except Exception as e:
                    print(f"DB ERROR: {e}")
                    failed += 1
            else:
                failed += 1

        print(f"\nDone: {fetched} fetched, {skipped} skipped, {failed} failed")

        # Count total price records
        result = await conn.execute(select(PriceHistory))
        total = len(result.scalars().all())
        print(f"Total price records in DB: {total}")

    await engine.dispose()

asyncio.run(main())
