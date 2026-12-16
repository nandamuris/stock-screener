"""Alpaca Broker integration for Execution Engine."""

import logging
import os
from typing import Optional, Dict

from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce

logger = logging.getLogger(__name__)


def _clean_env(name: str, default: str = "") -> str:
    """Read an env var, stripping surrounding whitespace and quotes.

    Keys are often pasted into .env with a stray quote or space, which
    makes Alpaca return a bare 401 'unauthorized' with no other clue.
    """
    raw = os.getenv(name, default)
    if raw is None:
        return default
    v = raw.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
        v = v[1:-1].strip()
    return v


def _parse_paper(raw: str) -> bool:
    """Accept true/false plus common variants (1/yes/on, 0/no/off)."""
    return raw.strip().lower() in ("true", "1", "yes", "on")


def _fingerprint(key: Optional[str]) -> str:
    """Masked key fingerprint for logs/UI: first 4 chars + length only."""
    if not key:
        return "<empty>"
    return f"{key[:4]}... len={len(key)}"


class AlpacaBroker:
    def __init__(self):
        self.api_key = _clean_env('ALPACA_API_KEY') or None
        self.secret_key = _clean_env('ALPACA_SECRET_KEY') or None
        self.base_url = _clean_env('ALPACA_BASE_URL', 'https://paper-api.alpaca.markets')
        self.paper = _parse_paper(os.getenv('ALPACA_PAPER', 'true'))

        # Human-readable identity used in logs and surfaced in UI errors.
        self.fingerprint = (
            f"key={_fingerprint(self.api_key)} "
            f"secret_len={len(self.secret_key) if self.secret_key else 0} "
            f"paper={self.paper} "
            f"url={'paper-api' if self.paper else 'api'}"
        )

        if not self.api_key or not self.secret_key:
            logger.warning(
                "Alpaca credentials missing. Broker disabled. (%s)", self.fingerprint
            )
            self.client = None
        else:
            self.client = TradingClient(self.api_key, self.secret_key, paper=self.paper)
            logger.info(f"AlpacaBroker initialized ({self.fingerprint})")

    def get_account(self):
        """Return the Alpaca account, or raise with fingerprint context.

        The SDK raises a bare ``{"message": "unauthorized."}`` on bad
        credentials; wrapping it lets the UI show *which* key/paper
        combination was rejected (never the secret itself).
        """
        if not self.client:
            raise RuntimeError(f"Alpaca client not configured ({self.fingerprint})")
        try:
            return self.client.get_account()
        except Exception as e:
            raise RuntimeError(f"{e} | broker: {self.fingerprint}") from e

    def place_order(self, ticker: str, shares: int, side: str):
        """Place a market order."""
        if not self.client:
            logger.error("Alpaca client not initialized (%s)", self.fingerprint)
            return None

        side_enum = OrderSide.BUY if side.upper() == 'BUY' else OrderSide.SELL
        order = MarketOrderRequest(
            symbol=ticker,
            qty=shares,
            side=side_enum,
            time_in_force=TimeInForce.DAY
        )
        return self.client.submit_order(order)
