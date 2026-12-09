import json
import asyncio
from datetime import datetime
from core.database import get_db_context
from models.sql import Stock, Signal
from sqlalchemy import select

async def main():
    with open('/app/data/daily_scans/scan_2026-12-04.json', 'r') as f:
        data = json.load(f)
    
    buys = data.get('buys', [])
    sells = data.get('sells', [])
    print(f"Found {len(buys)} buys and {len(sells)} sells")
    
    async with get_db_context() as db:
        for sig in buys:
            ticker = sig.get('ticker')
            result = await db.execute(select(Stock).where(Stock.ticker == ticker))
            stock = result.scalar_one_or_none()
            if not stock:
                stock = Stock(ticker=ticker, name=ticker)
                db.add(stock)
                await db.flush()
            
            signal = Signal(
                stock_id=stock.id,
                signal_date=datetime.now().date(),
                signal_type='buy',
                score=sig.get('score', 0),
                entry_price=sig.get('stop_loss', 0) * 1.0,
                stop_loss=sig.get('stop_loss', 0),
                target_price=sig.get('target', 0),
                phase=sig.get('phase', 2),
                status='open'
            )
            db.add(signal)
        
        for sig in sells:
            ticker = sig.get('ticker')
            result = await db.execute(select(Stock).where(Stock.ticker == ticker))
            stock = result.scalar_one_or_none()
            if not stock:
                stock = Stock(ticker=ticker, name=ticker)
                db.add(stock)
                await db.flush()
            
            signal = Signal(
                stock_id=stock.id,
                signal_date=datetime.now().date(),
                signal_type='sell',
                score=sig.get('score', 0),
                entry_price=0,
                stop_loss=0,
                target_price=sig.get('breakdown_level', 0),
                phase=sig.get('phase', 4),
                status='open'
            )
            db.add(signal)
        
        await db.commit()
        print(f"Done! Loaded {len(buys)} buys and {len(sells)} sells.")

if __name__ == "__main__":
    asyncio.run(main())
