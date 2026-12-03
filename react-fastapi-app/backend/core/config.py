"""Application configuration using pydantic-settings.

Reads from environment variables and .env file.
"""

from pydantic_settings import BaseSettings
from typing import List, Optional
from pathlib import Path


class Settings(BaseSettings):
    """Application settings."""

    # Application
    APP_NAME: str = "Stock Screener"
    APP_VERSION: str = "1.0.0"
    LOG_LEVEL: str = "INFO"
    PYTHONPATH: str = "/app"

    # Database
    DATABASE_URL: str = "postgresql://screener:password@localhost:5432/stock_screener"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    CACHE_TTL_SECONDS: int = 300

    # Security
    JWT_SECRET: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Data Sources
    YAHOO_FINANCE_API_KEY: Optional[str] = None
    FMP_API_KEY: Optional[str] = None
    POLYGON_API_KEY: Optional[str] = None

    # ntfy Notifications
    NTFY_TOPIC: str = "stock-screener"
    NTFY_SERVER: str = "https://ntfy.sh"
    NTFY_PRIORITY: int = 3
    NTFY_TAGS: str = "chart_with_upwards_trend,moneybag"

    # Screening
    SCREENING_TICKERS: str = "AAPL,MSFT,NVDA,GOOGL,AMZN,META"
    SCREENING_TOP_N: int = 50
    SCREENING_MIN_SIGNAL: int = 70
    SCAN_INTERVAL_MINUTES: int = 390

    # Workers
    WORKER_COUNT: int = 6
    MAX_CONCURRENT_FETCHES: int = 8

    # External drive path (for bind mounts)
    EXTERNAL_DRIVE_PATH: str = "/Volumes/External"

    # Frontend
    VITE_API_URL: str = "http://localhost:8000"
    VITE_WS_URL: str = "ws://localhost:8000/ws"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


settings = Settings()


def get_screening_tickers() -> List[str]:
    """Parse screening tickers from settings."""
    return [t.strip().upper() for t in settings.SCREENING_TICKERS.split(",") if t.strip()]