"""FMP Caching Strategy — respects 250 calls/day free tier limit.

Uses Redis for cache storage and usage tracking.
Compatible with existing FMP fetcher modules.

Install: pip install redis (already available in your Docker environment)
"""
import hashlib
import json
import time
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple

# Redis connection — configure to match your Docker setup
# Fall back to in-memory cache if redis not available
try:
    import redis
    REDIS_URL = "redis://redis:6379/0"
    _CACHE = redis.from_url(REDIS_URL, decode_responses=True)
except ImportError:
    # Fallback to simple in-memory cache
    _CACHE = {}
    REDIS_URL = None

# --- Cache Key Patterns ---

def _make_key(endpoint: str, ticker: str, suffix: str = "") -> str:
    """Deterministic cache key for FMP endpoints."""
    raw = f"fmp:{endpoint}:{ticker}:{suffix}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]

# --- TTL Configuration (days) ---

# How long cache data is considered fresh
CACHE_TTL = {
    "analyst_estimate": 24,    # 24h — analyst estimates don't change daily
    "live_quote": 1,          # 1h — prices change frequently
    "historical_price": 1,    # 1h — OHLCV changes with market
    "earnings_calendar": 12,  # 12h — earnings dates change less frequently
    "key_metrics": 24,        # 24h — metrics change quarterly
}

# --- Usage Tracking ---

# Redis key for daily call counter
CALLS_COUNTER_KEY = "fmp:daily_calls"
CALLS_RESET_KEY = "fmp:daily_calls_reset"
_IN_MEMORY_COUNTER = 0

def _get_daily_reset_time() -> datetime:
    """Next midnight UTC."""
    now = datetime.utcnow()
    return datetime(now.year, now.month, now.day, 23, 59, 59) + timedelta(days=1)

def _is_new_day() -> bool:
    """Check if we need to reset the daily counter."""
    last_reset = _get_cached_reset_time()
    return datetime.utcnow() > last_reset

def _get_cached_reset_time() -> datetime:
    """Get the cached reset time, or compute it."""
    reset_str = _CACHE.get(CALLS_RESET_KEY)
    if reset_str:
        return datetime.strptime(reset_str, "%Y-%m-%d %H:%M:%S")
    reset_time = _get_daily_reset_time()
    _cache_set_simple(CALLS_RESET_KEY, reset_time.strftime("%Y-%m-%d %H:%M:%S"), 86400)
    return reset_time

def _reset_counter() -> None:
    """Reset the daily call counter."""
    global _IN_MEMORY_COUNTER
    _IN_MEMORY_COUNTER = 0
    _cache_set_simple(CALLS_COUNTER_KEY, 0, 86400)
    _cache_set_simple(CALLS_RESET_KEY, _get_daily_reset_time().strftime("%Y-%m-%d %H:%M:%S"), 86400)

def _cache_set_simple(key: str, value: str, ttl: int) -> None:
    """Set value with TTL, works for both Redis and in-memory."""
    if REDIS_URL is None:
        _CACHE[key] = {"value": value, "expires": time.time() + ttl}
    else:
        _CACHE.setex(key, ttl, value)

def _cache_get(key: str) -> Optional[str]:
    """Get value, checking TTL for in-memory cache."""
    if REDIS_URL is None:
        entry = _CACHE.get(key)
        if entry and isinstance(entry, dict):
            if time.time() > entry.get("expires", float("inf")):
                _CACHE.pop(key, None)
                return None
            return entry.get("value")
        return None
    return _CACHE.get(key)

def _cache_delete(*keys) -> None:
    """Delete keys, works for both Redis and in-memory."""
    if REDIS_URL is None:
        for key in keys:
            _CACHE.pop(key, None)
    else:
        _CACHE.delete(*keys)

def _increment_counter() -> int:
    """Increment the daily call counter. Returns current count."""
    global _IN_MEMORY_COUNTER
    if _is_new_day():
        _reset_counter()
    _IN_MEMORY_COUNTER += 1
    if REDIS_URL is not None:
        return int(_CACHE.incr(CALLS_COUNTER_KEY))
    return _IN_MEMORY_COUNTER

def _get_counter() -> int:
    """Get current daily call count."""
    if _is_new_day():
        _reset_counter()
    if REDIS_URL is None:
        return _IN_MEMORY_COUNTER
    return int(_CACHE.get(CALLS_COUNTER_KEY) or 0)

# --- Cache Operations ---

def cache_get(endpoint: str, ticker: str) -> Optional[dict]:
    """Get cached FMP data if available and not expired."""
    key = _make_key(endpoint, ticker)
    raw = _cache_get(key)
    if raw:
        try:
            data = json.loads(raw)
            ttl_key = f"fmp:ttl:{endpoint}:{ticker}"
            ttl_raw = _cache_get(ttl_key)
            if ttl_raw:
                ttl_expires = float(ttl_raw)
                if datetime.utcnow().timestamp() > ttl_expires:
                    _cache_delete(key, ttl_key)
                    return None
            return data
        except (json.JSONDecodeError, ValueError):
            _cache_delete(key)
    return None

def cache_set(endpoint: str, ticker: str, data: dict, ttl_hours: int = 24) -> None:
    """Cache FMP data with TTL."""
    key = _make_key(endpoint, ticker)
    ttl_key = f"fmp:ttl:{endpoint}:{ticker}"
    ttl_seconds = ttl_hours * 3600
    serialized = json.dumps(data)
    _cache_set_simple(key, serialized, ttl_seconds)
    _cache_set_simple(ttl_key, str(time.time() + ttl_seconds), ttl_seconds)

# --- Usage Tracking ---

def can_make_call(endpoint_type: str) -> Tuple[bool, int]:
    """Check if we can make another FMP call without exceeding limits.
    
    Returns (can_call, current_count)
    """
    daily_limit = 250
    current_count = _get_counter()
    type_ttl = CACHE_TTL.get(endpoint_type, 24)
    # We allow calls as long as we're under limit
    # But also consider that cached data may expire soon
    return (current_count < daily_limit, current_count)

# --- FMP Fetcher Integration ---

class FHMCacheWrapper:
    """Wrapper that adds caching to FMP fetcher operations."""
    
    def __init__(self, fetcher_func, endpoint_type: str = "analyst_estimate"):
        self.fetcher_func = fetcher_func
        self.endpoint_type = endpoint_type
    
    def __call__(self, ticker: str) -> dict:
        # 1. Try cache first
        cached = cache_get(self.endpoint_type, ticker)
        if cached:
            return cached
        
        # 2. Check if we can make the call
        can_call, current_count = can_make_call(self.endpoint_type)
        if not can_call:
            raise RuntimeError(
                f"FMP daily call limit (250) exceeded. "
                f"Current calls: {current_count}. "
                f"Resets at: {_get_daily_reset_time().strftime('%Y-%m-%d %H:%M:%S UTC')}"
            )
        
        # 3. Make the call
        result = self.fetcher_func(ticker)
        
        # 4. Cache the result
        cache_set(self.endpoint_type, ticker, result, ttl_hours=CACHE_TTL.get(self.endpoint_type, 24))
        
        # 5. Increment counter
        _increment_counter()
        
        return result
