import json
import asyncio
import yfinance as yf
from core.database import get_db_context
from models.sql import Stock, PriceHistory, Signal
from sqlalchemy import select, delete
from datetime import datetime

async def main():
    # Load scan data
    with open('/app/shared/data/daily_scans/scan_2026-12-04.json', 'r') as f:
        data = json.load(f)
    
    tickers = set()
    for sig in data.get('buys', []):
        tickers.add(sig['ticker'])
    for sig in data.get('sells', []):
        tickers.add(sig['ticker'])
    
    print(f"Found {len(tickers)} unique tickers")
    
    async with get_db_context() as db:
        # Clear existing signals
        await db.execute(delete(Signal))
        await db.commit()
        print("Cleared existing signals")
        
        for ticker in tickers:
            try:
                stock_obj = yf.Ticker(ticker)
                hist = stock_obj.history(period='2y')
                
                if hist.empty:
                    print(f"  {ticker}: No data")
                    continue
                
                result = await db.execute(select(Stock).where(Stock.ticker == ticker))
                stock = result.scalar_one_or_none()
                if not stock:
                    stock = Stock(ticker=ticker, name=ticker)
                    db.add(stock)
                    await db.flush()
                
                # Save price history
                records = []
                for idx, row in hist.iterrows():
                    records.append({
                        'stock_id': stock.id,
                        'date': idx.date(),
                        'open': float(row['Open']),
                        'high': float(row['High']),
                        'low': float(row['Low']),
                        'close': float(row['Close']),
                        'volume': int(row['Volume']),
                    })
                
                from sqlalchemy.dialects.postgresql import insert as pg_insert
                stmt = pg_insert(PriceHistory).values(records)
                stmt = stmt.on_conflict_do_nothing(index_elements=['stock_id', 'date'])
                await db.execute(stmt)
                await db.commit()
                print(f"  {ticker}: {len(records)} candles saved")
            except Exception as e:
                print(f"  {ticker}: Error - {e}")
    
    print("Done!")

if __name__ == "__main__":
    asyncio.run(main())
