"""
Screen Presets — Save and load screener filter configurations.

JSON-based preset system that lets users save screener filter combinations
(name, tickers, parameters, thresholds) and reload them later.
"""

import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime
import streamlit as st


PRESETS_DIR = Path(__file__).parent / "data" / "screen_presets"
PRESETS_DIR.mkdir(parents=True, exist_ok=True)


class ScreenPreset:
    """A single saved screen preset."""

    def __init__(
        self,
        name: str,
        description: str = "",
        tickers: Optional[List[str]] = None,
        parameters: Optional[Dict[str, Any]] = None,
        created_at: Optional[str] = None,
        updated_at: Optional[str] = None,
    ):
        self.name = name
        self.description = description
        self.tickers = tickers or []
        self.parameters = parameters or {}
        self.created_at = created_at or datetime.now().isoformat()
        self.updated_at = updated_at or self.created_at

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "tickers": self.tickers,
            "parameters": self.parameters,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ScreenPreset":
        return cls(
            name=data["name"],
            description=data.get("description", ""),
            tickers=data.get("tickers", []),
            parameters=data.get("parameters", {}),
            created_at=data.get("created_at"),
            updated_at=data.get("updated_at"),
        )

    @property
    def filepath(self) -> Path:
        safe_name = "".join(c if c.isalnum() or c in " -_" else "_" for c in self.name)
        return PRESETS_DIR / f"{safe_name}.json"

    def save(self) -> None:
        self.updated_at = datetime.now().isoformat()
        with open(self.filepath, "w") as f:
            json.dump(self.to_dict(), f, indent=2)

    def delete(self) -> None:
        if self.filepath.exists():
            self.filepath.unlink()


class ScreenPresetManager:
    """Manages saved screen presets."""

    def __init__(self):
        self._cache: Optional[List[ScreenPreset]] = None

    def list_presets(self) -> List[ScreenPreset]:
        """Return all saved presets, sorted by updated_at descending."""
        if self._cache is not None:
            return self._cache

        presets = []
        if PRESETS_DIR.exists():
            for f in PRESETS_DIR.glob("*.json"):
                try:
                    with open(f, "r") as fh:
                        data = json.load(fh)
                    presets.append(ScreenPreset.from_dict(data))
                except (json.JSONDecodeError, KeyError):
                    continue

        presets.sort(key=lambda p: p.updated_at, reverse=True)
        self._cache = presets
        return presets

    def get_preset(self, name: str) -> Optional[ScreenPreset]:
        """Get a preset by name."""
        for p in self.list_presets():
            if p.name == name:
                return p
        return None

    def save_preset(self, preset: ScreenPreset) -> None:
        """Save a preset and refresh cache."""
        preset.save()
        self._cache = None

    def delete_preset(self, name: str) -> bool:
        """Delete a preset by name. Returns True if deleted."""
        preset = self.get_preset(name)
        if preset:
            preset.delete()
            self._cache = None
            return True
        return False

    def clear_cache(self) -> None:
        """Clear the internal cache."""
        self._cache = None


# Global instance
preset_manager = ScreenPresetManager()


# ---------------------------------------------------------------------------
# UI rendering helpers
# ---------------------------------------------------------------------------

def render_presets_manager(key_prefix: str = "presets") -> Optional[ScreenPreset]:
    """
    Render the presets management UI (save, load, delete).

    Returns the selected preset if one was chosen, else None.
    """
    st.markdown("### 💾 Screen Presets")

    presets = preset_manager.list_presets()

    # Save current configuration
    col_save, col_load = st.columns(2)

    with col_save:
        preset_name = st.text_input(
            "Preset name",
            key=f"{key_prefix}_save_name",
            placeholder="e.g., Growth Breakouts",
        )
        preset_desc = st.text_input(
            "Description (optional)",
            key=f"{key_prefix}_save_desc",
            placeholder="What this screen finds",
        )
        if st.button("💾 Save Current Screen", key=f"{key_prefix}_save_btn",
                     use_container_width=True):
            if preset_name:
                preset = ScreenPreset(
                    name=preset_name,
                    description=preset_desc,
                )
                preset_manager.save_preset(preset)
                st.success(f"Saved preset '{preset_name}'")
                st.rerun()
            else:
                st.error("Please enter a preset name")

    with col_load:
        if presets:
            preset_names = [p.name for p in presets]
            selected_name = st.selectbox(
                "Load saved screen",
                options=["Select a preset..."] + preset_names,
                key=f"{key_prefix}_load_select",
            )
            if selected_name != "Select a preset...":
                preset = preset_manager.get_preset(selected_name)
                if preset:
                    st.markdown(f"**Tickers:** {', '.join(preset.tickers) if preset.tickers else 'All'}")
                    st.markdown(f"**Parameters:** {len(preset.parameters)} settings")
                    st.markdown(f"*Updated: {preset.updated_at[:10]}*")

                    col_load_btn, col_del_btn = st.columns(2)
                    with col_load_btn:
                        if st.button("Load", key=f"{key_prefix}_load_btn",
                                     use_container_width=True, type="primary"):
                            return preset
                    with col_del_btn:
                        if st.button("🗑️", key=f"{key_prefix}_del_btn",
                                     help=f"Delete '{selected_name}'"):
                            preset_manager.delete_preset(selected_name)
                            st.rerun()
        else:
            st.info("No saved presets yet")

    return None


def render_presets_sidebar(key_prefix: str = "presets_sidebar") -> Optional[ScreenPreset]:
    """
    Compact presets UI for the sidebar.

    Returns the selected preset if one was chosen, else None.
    """
    presets = preset_manager.list_presets()

    if not presets:
        return None

    preset_names = [p.name for p in presets]
    selected_name = st.selectbox(
        "📋 Saved Screens",
        options=["Select..."] + preset_names,
        key=f"{key_prefix}_select",
    )

    if selected_name != "Select...":
        preset = preset_manager.get_preset(selected_name)
        col_load, col_del = st.columns(2)
        with col_load:
            if st.button("Load", key=f"{key_prefix}_load", use_container_width=True):
                return preset
        with col_del:
            if st.button("🗑️", key=f"{key_prefix}_del",
                         help=f"Delete '{selected_name}'"):
                preset_manager.delete_preset(selected_name)
                st.rerun()

    return None
