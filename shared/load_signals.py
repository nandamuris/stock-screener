import json
import asyncio
from datetime import datetime
import yfinance as yf
from core.database import get_db_context
from models.sql import Stock, Signal, PriceHistory
from sqlalchemy import select, delete

async def main():
    with open('/app/shared/data/daily_scans/scan_2026-12-04.json', 'r') as f:
        data = json.load(f)
    
    buys = data.get('buys', [])
    sells = data.get('sells', [])
    print(f"Found {len(buys)} buys and {len(sells)} sells")
    
    # Clear existing signals first
    async with get_db_context() as db:
        await db.execute(delete(Signal))
        await db.commit()
        print("Cleared existing signals")
    
    async with get_db_context() as db:
        for sig in buys:
            ticker = sig.get('ticker')
            # Fetch current price from Yahoo Finance
            try:
                stock_obj = yf.Ticker(ticker)
                hist = stock_obj.history(period='5d')
                current_price = float(hist['Close'].iloc[-1]) if not hist.empty else 0
            except:
                current_price = 0
            
            result = await db.execute(select(Stock).where(Stock.ticker == ticker))
            stock = result.scalar_one_or_none()
            if not stock:
                stock = Stock(ticker=ticker, name=ticker)
                db.add(stock)
                await db.flush()
            
            stop_loss = sig.get('stop_loss', 0)
            target = sig.get('target', 0)
            
            signal = Signal(
                stock_id=stock.id,
                signal_date=datetime.now().date(),
                signal_time=datetime.now(),
                signal_type='buy',
                score=sig.get('score', 0),
                entry_price=current_price if current_price > 0 else stop_loss,
                stop_loss=stop_loss,
                target_price=target,
                phase=sig.get('phase', 2),
                status='open'
            )
            db.add(signal)
            print(f"  Buy: {ticker} entry={current_price:.2f} stop={stop_loss:.2f} target={target:.2f}")
        
        for sig in sells:
            ticker = sig.get('ticker')
            try:
                stock_obj = yf.Ticker(ticker)
                hist = stock_obj.history(period='5d')
                current_price = float(hist['Close'].iloc[-1]) if not hist.empty else 0
            except:
                current_price = 0
            
            result = await db.execute(select(Stock).where(Stock.ticker == ticker))
            stock = result.scalar_one_or_none()
            if not stock:
                stock = Stock(ticker=ticker, name=ticker)
                db.add(stock)
                await db.flush()
            
            signal = Signal(
                stock_id=stock.id,
                signal_date=datetime.now().date(),
                signal_time=datetime.now(),
                signal_type='sell',
                score=sig.get('score', 0),
                entry_price=current_price,
                stop_loss=0,
                target_price=sig.get('breakdown_level', 0),
                phase=sig.get('phase', 4),
                status='open'
            )
            db.add(signal)
            print(f"  Sell: {ticker} entry={current_price:.2f}")
        
        await db.commit()
        print(f"Done! Loaded {len(buys)} buys and {len(sells)} sells.")

if __name__ == "__main__":
    asyncio.run(main())
