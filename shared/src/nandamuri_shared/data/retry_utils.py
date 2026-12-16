import time
import random
import logging
import yfinance as yf
import requests

# Set up logging
logger = logging.getLogger(__name__)

def backoff_fetch(func, *args, **kwargs):
    """
    Executes a function with exponential backoff and jitter.

    Args:
        func: The function to call (e.g., stock.history)
        max_retries: Maximum number of retries
        base_delay: Initial delay in seconds
    """
    max_retries = kwargs.pop('max_retries', 5)
    base_delay = kwargs.pop('base_delay', 1.0)

    for attempt in range(max_retries):
        try:
            result = func(*args, **kwargs)

            # requests.get returns a Response (doesn't raise on 429)
            status = getattr(result, "status_code", None)
            if status == 429 or status == 503:
                retry_after = (result.headers.get("Retry-After") or "").strip()
                if retry_after.isdigit():
                    sleep_time = float(retry_after)
                else:
                    sleep_time = (base_delay * (2 ** attempt)) + (random.random() * base_delay)
                logger.warning(
                    f"Rate limited ({status}). Retrying in {sleep_time:.2f}s... "
                    f"(Attempt {attempt+1}/{max_retries})"
                )
                if attempt < max_retries - 1:
                    time.sleep(sleep_time)
                    continue
                return result

            return result
        except Exception as e:
            error_str = str(e).lower()
            if '429' in error_str or 'too many requests' in error_str:
                sleep_time = (base_delay * (2 ** attempt)) + (random.random() * base_delay)
                logger.warning(f"Rate limited (429). Retrying in {sleep_time:.2f}s... (Attempt {attempt+1}/{max_retries})")
                if attempt < max_retries - 1:
                    time.sleep(sleep_time)
            else:
                logger.error(f"Non-rate limit error: {e}")
                if attempt == max_retries - 1:
                    raise
                time.sleep(base_delay)
    return None

# To integrate into YahooFinanceFetcher:
# 1. Replace direct stock.history calls with:
#    hist = backoff_fetch(stock.history, period=period, interval=interval)
# 2. Add similar backoff logic to _polygon_request and _fmp_request inside fetcher.py
