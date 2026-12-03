# backend/create_tables.py
import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from sqlalchemy.ext.asyncio import create_async_engine
from models import Base

DATABASE_URL = "postgresql+asyncpg://screener:${DB_PASSWORD}@postgres:5432/stock_screener"

async def main():
    engine = create_async_engine(DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("Tables created successfully")
    await engine.dispose()

asyncio.run(main())
