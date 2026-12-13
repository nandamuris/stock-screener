"""Alpaca Broker integration for Execution Engine."""

import logging
import os
from typing import Optional, Dict

from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce

logger = logging.getLogger(__name__)

class AlpacaBroker:
    def __init__(self):
        self.api_key = os.getenv('ALPACA_API_KEY')
        self.secret_key = os.getenv('ALPACA_SECRET_KEY')
        self.base_url = os.getenv('ALPACA_BASE_URL', 'https://paper-api.alpaca.markets')
        self.paper = os.getenv('ALPACA_PAPER', 'true').lower() == 'true'

        if not self.api_key or not self.secret_key:
            logger.warning("Alpaca credentials missing. Broker disabled.")
            self.client = None
        else:
            self.client = TradingClient(self.api_key, self.secret_key, paper=self.paper)
            logger.info(f"AlpacaBroker initialized (Paper={self.paper})")

    def place_order(self, ticker: str, shares: int, side: str):
        """Place a market order."""
        if not self.client:
            logger.error("Alpaca client not initialized")
            return None

        side_enum = OrderSide.BUY if side.upper() == 'BUY' else OrderSide.SELL
        order = MarketOrderRequest(
            symbol=ticker,
            qty=shares,
            side=side_enum,
            time_in_force=TimeInForce.DAY
        )
        return self.client.submit_order(order)
