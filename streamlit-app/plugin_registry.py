"""
Plugin Registry — Centralized module discovery and loading.

Replaces repetitive try-except import blocks in the main dashboard with a
single registry that all modules register into. The main dashboard iterates
over the registry instead of explicitly importing each module.
"""

from pathlib import Path
from typing import Callable, Dict, List, Optional, Any
import importlib.util
import streamlit as st


class ModuleEntry:
    """Represents a registered dashboard module."""

    def __init__(
        self,
        name: str,
        label: str,
        group: str,
        import_path: str,
        loader: Callable[[], Any],
        icon: str = "",
        order: int = 0,
    ):
        self.name = name            # Internal module name
        self.label = label          # Human-readable UI label
        self.group = group          # Navigation group
        self.import_path = import_path  # Filesystem path to module .py
        self.loader = loader        # Callable that returns the render function
        self.icon = icon            # Nav icon
        self.order = order          # Sort order within group
        self.available = False      # Whether module loaded successfully
        self.error: Optional[str] = None  # Error message if load failed
        self.render_fn: Optional[Callable] = None  # Resolved render function


class PluginRegistry:
    """Central registry for all dashboard modules/plugins."""

    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self._modules: Dict[str, ModuleEntry] = {}
        self._groups: Dict[str, List[str]] = {}  # group name -> list of module names

    def register(
        self,
        name: str,
        label: str,
        group: str,
        import_path: str,
        loader: Callable[[], Any],
        icon: str = "",
        order: int = 0,
    ) -> None:
        """Register a module without loading it immediately."""
        entry = ModuleEntry(
            name=name,
            label=label,
            group=group,
            import_path=import_path,
            loader=loader,
            icon=icon,
            order=order,
        )
        self._modules[name] = entry
        self._groups.setdefault(group, []).append(name)

    def load_all(self) -> None:
        """Attempt to load all registered modules."""
        for entry in self._modules.values():
            self._load_module(entry)

    def _load_module(self, entry: ModuleEntry) -> None:
        """Load a single module via importlib."""
        try:
            path = Path(entry.import_path)
            if not path.exists():
                raise FileNotFoundError(f"Module file not found: {path}")

            spec = importlib.util.spec_from_file_location(entry.name, path)
            if spec is None or spec.loader is None:
                raise ImportError(f"Cannot create spec for {entry.import_path}")

            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            # Call the loader callable to get the render function
            entry.render_fn = entry.loader(module)
            entry.available = True
        except Exception as exc:
            entry.available = False
            entry.error = str(exc)
            entry.render_fn = None
            # Log but don't crash — other modules should still load
            print(f"[PluginRegistry] Failed to load {entry.name}: {exc}")

    def get_available(self) -> List[ModuleEntry]:
        """Return all successfully loaded modules."""
        return [e for e in self._modules.values() if e.available]

    def get_by_group(self, group: str) -> List[ModuleEntry]:
        """Return modules in a group, sorted by order."""
        names = self._groups.get(group, [])
        entries = [self._modules[n] for n in names]
        return sorted(entries, key=lambda e: e.order)

    def get_all_groups(self) -> List[str]:
        """Return all group names."""
        return list(self._groups.keys())

    def get_module(self, name: str) -> Optional[ModuleEntry]:
        """Get a module entry by name."""
        return self._modules.get(name)

    def is_available(self, name: str) -> bool:
        """Check if a module is available."""
        entry = self._modules.get(name)
        return entry.available if entry else False

    def render_module(self, name: str, *args, **kwargs) -> None:
        """Render a module by name if available."""
        entry = self._modules.get(name)
        if entry and entry.available and entry.render_fn:
            entry.render_fn(*args, **kwargs)
        else:
            st.error(f"Module '{name}' is not available: {entry.error if entry else 'not found'}")


# ---------------------------------------------------------------------------
# Global registry instance (created in main dashboard)
# ---------------------------------------------------------------------------
registry: Optional[PluginRegistry] = None


def get_registry() -> PluginRegistry:
    """Get the global plugin registry."""
    global registry
    if registry is None:
        raise RuntimeError("PluginRegistry not initialized. Call init_registry() first.")
    return registry


def init_registry(base_dir: Path) -> PluginRegistry:
    """Initialize the global registry."""
    global registry
    registry = PluginRegistry(base_dir)
    return registry
