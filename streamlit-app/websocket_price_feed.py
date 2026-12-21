"""
WebSocket Price Feed — Real-time price updates for the stock screener.

Provides a WebSocket client framework for receiving live price updates
without polling. Includes reconnection logic, message buffering, and
integration callbacks for updating the dashboard dataframe.
"""

import json
import threading
import time
from typing import Callable, Optional, Dict, Any, List
from datetime import datetime
from collections import deque
import streamlit as st


class WebSocketPriceFeed:
    """
    WebSocket client for real-time stock price updates.

    Runs in a background thread with automatic reconnection.
    Messages are buffered and can be consumed by the main thread via
    `get_messages()` or a callback.

    Usage:
        feed = WebSocketPriceFeed(
            url="wss://stream.example.com/prices",
            on_price_update=my_callback,
            symbols=["AAPL", "MSFT", "GOOGL"],
        )
        feed.start()
        # Later:
        feed.stop()
    """

    def __init__(
        self,
        url: str,
        symbols: Optional[List[str]] = None,
        on_price_update: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_connect: Optional[Callable[[], None]] = None,
        on_disconnect: Optional[Callable[[], None]] = None,
        reconnect_interval: float = 5.0,
        max_reconnects: int = 10,
        message_buffer_size: int = 1000,
        ping_interval: float = 30.0,
    ):
        self.url = url
        self.symbols = symbols or []
        self.on_price_update = on_price_update
        self.on_connect = on_connect
        self.on_disconnect = on_disconnect
        self.reconnect_interval = reconnect_interval
        self.max_reconnects = max_reconnects
        self.message_buffer_size = message_buffer_size
        self.ping_interval = ping_interval

        self._ws = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._reconnect_count = 0
        self._connected = False
        self._message_buffer: deque = deque(maxlen=message_buffer_size)
        self._lock = threading.Lock()
        self._last_message_time: Optional[datetime] = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Start the WebSocket connection in a background thread."""
        if self._thread and self._thread.is_alive():
            return

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the WebSocket connection and wait for the thread to exit."""
        self._stop_event.set()
        if self._ws:
            try:
                self._ws.close()
            except Exception:
                pass
        if self._thread:
            self._thread.join(timeout=5.0)
        self._connected = False

    def is_connected(self) -> bool:
        """Return whether the WebSocket is currently connected."""
        return self._connected

    # ------------------------------------------------------------------
    # Message handling
    # ------------------------------------------------------------------

    def get_messages(self, clear: bool = True) -> List[Dict[str, Any]]:
        """
        Retrieve buffered messages from the main thread.

        Args:
            clear: Whether to clear the buffer after reading.

        Returns:
            List of parsed message dicts.
        """
        with self._lock:
            messages = list(self._message_buffer)
            if clear:
                self._message_buffer.clear()
        return messages

    def _add_message(self, message: Dict[str, Any]) -> None:
        """Add a message to the buffer (called from WS thread)."""
        with self._lock:
            self._message_buffer.append(message)
        self._last_message_time = datetime.now()

    # ------------------------------------------------------------------
    # Internal WebSocket loop
    # ------------------------------------------------------------------

    def _run_loop(self) -> None:
        """Main run loop with reconnection logic."""
        while not self._stop_event.is_set():
            try:
                self._connect_and_run()
            except Exception as exc:
                print(f"[WebSocketPriceFeed] Error: {exc}")

            if self._stop_event.is_set():
                break

            self._reconnect_count += 1
            if self._reconnect_count >= self.max_reconnects:
                print("[WebSocketPriceFeed] Max reconnects reached, stopping.")
                break

            time.sleep(self.reconnect_interval)

        self._connected = False
        if self.on_disconnect:
            try:
                self.on_disconnect()
            except Exception:
                pass

    def _connect_and_run(self) -> None:
        """Connect and run the WebSocket until disconnected."""
        try:
            import websocket  # websocket-client
        except ImportError:
            print("[WebSocketPriceFeed] 'websocket-client' not installed. "
                  "Install with: pip install websocket-client")
            return

        self._ws = websocket.WebSocketApp(
            self.url,
            on_open=self._on_open,
            on_message=self._on_message,
            on_error=self._on_error,
            on_close=self._on_close,
        )

        # Run forever with ping
        self._ws.run_forever(
            ping_interval=self.ping_interval,
            ping_timeout=10,
        )

    # ------------------------------------------------------------------
    # WebSocketApp callbacks
    # ------------------------------------------------------------------

    def _on_open(self, ws) -> None:
        """Called when the WebSocket opens."""
        self._connected = True
        self._reconnect_count = 0

        # Subscribe to symbols
        if self.symbols:
            subscribe_msg = {
                "action": "subscribe",
                "symbols": self.symbols,
                "types": ["trade", "quote"],
            }
            try:
                ws.send(json.dumps(subscribe_msg))
            except Exception as exc:
                print(f"[WebSocketPriceFeed] Subscribe error: {exc}")

        if self.on_connect:
            try:
                self.on_connect()
            except Exception:
                pass

    def _on_message(self, ws, message: str) -> None:
        """Called when a message arrives."""
        try:
            data = json.loads(message)
        except json.JSONDecodeError:
            return

        self._add_message(data)

        # Dispatch to callback if it looks like a price update
        if self.on_price_update and self._is_price_update(data):
            try:
                self.on_price_update(data)
            except Exception as exc:
                print(f"[WebSocketPriceFeed] Callback error: {exc}")

    def _on_error(self, ws, error) -> None:
        """Called on WebSocket error."""
        print(f"[WebSocketPriceFeed] WebSocket error: {error}")
        self._connected = False

    def _on_close(self, ws, close_status_code, close_msg) -> None:
        """Called when the WebSocket closes."""
        self._connected = False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _is_price_update(self, data: Dict[str, Any]) -> bool:
        """Heuristic: does this message look like a price update?"""
        keys = set(data.keys())
        price_keys = {"price", "last", "close", "trade", "quote", "symbol", "ticker"}
        return bool(keys & price_keys)

    @property
    def last_message_time(self) -> Optional[datetime]:
        """Timestamp of the last received message."""
        return self._last_message_time


# ---------------------------------------------------------------------------
# Streamlit integration helpers
# ---------------------------------------------------------------------------

_feed_instance: Optional[WebSocketPriceFeed] = None


def get_price_feed() -> Optional[WebSocketPriceFeed]:
    """Get the global WebSocket price feed instance."""
    return _feed_instance


def init_price_feed(
    url: str,
    symbols: Optional[List[str]] = None,
    **kwargs,
) -> WebSocketPriceFeed:
    """
    Initialize and start the global price feed.

    Stored in st.session_state so it persists across reruns.
    """
    global _feed_instance
    if _feed_instance is not None:
        _feed_instance.stop()

    _feed_instance = WebSocketPriceFeed(
        url=url,
        symbols=symbols,
        **kwargs,
    )
    _feed_instance.start()
    return _feed_instance


def stop_price_feed() -> None:
    """Stop the global price feed."""
    global _feed_instance
    if _feed_instance is not None:
        _feed_instance.stop()
        _feed_instance = None


def render_feed_status() -> None:
    """Render a small connection status indicator in the sidebar."""
    feed = get_price_feed()
    if feed is None:
        st.caption("🔌 Price feed: not configured")
        return

    if feed.is_connected():
        st.caption("🟢 Price feed: connected")
    else:
        st.caption("🔴 Price feed: disconnected")

    if feed.last_message_time:
        age = (datetime.now() - feed.last_message_time).total_seconds()
        st.caption(f"Last update: {age:.0f}s ago")