"""
StateManager — Centralized session state management.

Replaces direct st.session_state access throughout the dashboard with a
typed, validated state store. Makes debugging state changes easier and
prevents key collisions between modules.
"""

from typing import Any, Optional, TypeVar, Generic, Dict, List
from datetime import datetime
import streamlit as st


T = TypeVar("T")


class StateManager:
    """
    Centralized wrapper around st.session_state.

    Provides typed get/set/delete with defaults, validation, and change
    tracking. All modules should use this instead of accessing
    st.session_state directly.
    """

    _instance: Optional["StateManager"] = None

    def __new__(cls) -> "StateManager":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        self._schema: Dict[str, Any] = {}
        self._changed_keys: List[str] = []

    # ------------------------------------------------------------------
    # Schema registration
    # ------------------------------------------------------------------

    def register(self, key: str, default: Any, validator: Optional[callable] = None) -> None:
        """Register a state key with a default value and optional validator."""
        self._schema[key] = {"default": default, "validator": validator}
        # Initialize if not present
        if key not in st.session_state:
            st.session_state[key] = default

    def register_many(self, entries: Dict[str, Any]) -> None:
        """Register multiple keys at once. Values are defaults."""
        for key, default in entries.items():
            self.register(key, default)

    # ------------------------------------------------------------------
    # Get / Set / Delete
    # ------------------------------------------------------------------

    def get(self, key: str, default: Any = None) -> Any:
        """Get a state value, returning default if missing."""
        if key not in st.session_state:
            if key in self._schema:
                return self._schema[key]["default"]
            return default
        return st.session_state[key]

    def set(self, key: str, value: Any, validate: bool = True) -> None:
        """Set a state value with optional validation."""
        if validate and key in self._schema:
            validator = self._schema[key].get("validator")
            if validator is not None:
                try:
                    validator(value)
                except (ValueError, TypeError) as exc:
                    raise ValueError(f"Validation failed for state key '{key}': {exc}") from exc
        st.session_state[key] = value
        self._changed_keys.append(key)

    def delete(self, key: str) -> None:
        """Delete a state key if it exists."""
        if key in st.session_state:
            del st.session_state[key]

    def has(self, key: str) -> bool:
        """Check if a key exists in state."""
        return key in st.session_state

    def keys(self) -> List[str]:
        """Return all state keys."""
        return list(st.session_state.keys())

    def clear(self, exclude: Optional[List[str]] = None) -> None:
        """Clear all state, optionally excluding certain keys."""
        exclude = exclude or []
        for key in list(st.session_state.keys()):
            if key not in exclude:
                del st.session_state[key]

    def get_changed(self) -> List[str]:
        """Return keys that have been changed since last call to get_changed."""
        changed = list(self._changed_keys)
        self._changed_keys = []
        return changed

    # ------------------------------------------------------------------
    # Convenience typed accessors
    # ------------------------------------------------------------------

    def get_str(self, key: str, default: str = "") -> str:
        return str(self.get(key, default))

    def get_int(self, key: str, default: int = 0) -> int:
        return int(self.get(key, default))

    def get_float(self, key: str, default: float = 0.0) -> float:
        return float(self.get(key, default))

    def get_bool(self, key: str, default: bool = False) -> bool:
        return bool(self.get(key, default))

    def get_list(self, key: str, default: Optional[List[Any]] = None) -> List[Any]:
        return list(self.get(key, default or []))

    def get_dict(self, key: str, default: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return dict(self.get(key, default or {}))


# Global instance
state: StateManager = StateManager()