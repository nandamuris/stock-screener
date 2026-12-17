"""
Workspace Manager — Layout Persistence & Named Layouts
=======================================================
Save/load named layouts (Morning Flow, Earnings Day, Risk Review, etc.)
with component positions, linked tickers, and panel states.
Supports localStorage persistence for cross-session layout retention.
"""

import streamlit as st
import json
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any, Callable
import sys

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

from ticker_link import get_ticker_link


# ============================================================
# LOCALSTORAGE INTEGRATION
# ============================================================

def inject_localstorage_hooks() -> None:
    """Inject JavaScript for localStorage persistence."""
    st.markdown("""
    <script>
    // localStorage key for workspace layouts
    const WS_STORAGE_KEY = 'stock_screener_workspaces';
    const WS_CURRENT_KEY = 'stock_screener_current_workspace';

    // Save to localStorage
    window.saveWorkspacesToLocalStorage = function(layoutsJson, currentLayout) {
        try {
            localStorage.setItem(WS_STORAGE_KEY, layoutsJson);
            if (currentLayout) {
                localStorage.setItem(WS_CURRENT_KEY, currentLayout);
            }
            return true;
        } catch (e) {
            console.warn('Failed to save workspaces to localStorage:', e);
            return false;
        }
    };

    // Load from localStorage
    window.loadWorkspacesFromLocalStorage = function() {
        try {
            const layouts = localStorage.getItem(WS_STORAGE_KEY);
            const current = localStorage.getItem(WS_CURRENT_KEY);
            return { layouts: layouts ? JSON.parse(layouts) : null, current: current };
        } catch (e) {
            console.warn('Failed to load workspaces from localStorage:', e);
            return { layouts: null, current: null };
        }
    };

    // Auto-load on page load
    (function() {
        const data = window.loadWorkspacesFromLocalStorage();
        if (data.layouts) {
            // Send to Streamlit via session state
            window.parent.postMessage({
                type: 'streamlit:setComponentValue',
                key: 'workspace_localstorage_data',
                value: data
            }, '*');
        }
    })();
    </script>
    """, unsafe_allow_html=True)


def load_from_localstorage() -> Dict:
    """Load workspace data from localStorage via Streamlit component."""
    # This will be populated by the JavaScript on page load
    return st.session_state.get('workspace_localstorage_data', {})


@dataclass
class PanelState:
    """State of a single panel."""
    component: str  # 'chart', 'dom', 'tape', 'alerts', 'order', 'position', 'risk'
    ticker: str
    config: Dict = field(default_factory=dict)
    position: Dict = field(default_factory=dict)  # x, y, width, height
    visible: bool = True


@dataclass
class WorkspaceLayout:
    """Complete workspace layout."""
    name: str
    description: str = ""
    panels: List[Dict] = field(default_factory=list)  # List of PanelState dicts
    linked_ticker: str = "AAPL"
    watchlist: List[str] = field(default_factory=list)
    theme: str = "dark"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> Dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict) -> 'WorkspaceLayout':
        return cls(**data)


class WorkspaceManager:
    """Manage named workspace layouts with persistence."""

    PRESETS = {
        "Morning Flow": WorkspaceLayout(
            name="Morning Flow",
            description="Pre-market scan → signals → execution flow",
            panels=[
                {"component": "cockpit", "ticker": "SPY", "config": {}, "position": {"x": 0, "y": 0, "w": 12, "h": 6}, "visible": True},
                {"component": "chart", "ticker": "AAPL", "config": {"multi_timeframe": True}, "position": {"x": 0, "y": 6, "w": 8, "h": 6}, "visible": True},
                {"component": "order", "ticker": "AAPL", "config": {}, "position": {"x": 8, "y": 6, "w": 4, "h": 6}, "visible": True},
                {"component": "tape", "ticker": "AAPL", "config": {}, "position": {"x": 0, "y": 12, "w": 12, "h": 4}, "visible": True},
            ],
            linked_ticker="SPY",
            watchlist=["SPY", "QQQ", "IWM", "AAPL", "NVDA", "TSLA"],
        ),
        "Earnings Day": WorkspaceLayout(
            name="Earnings Day",
            description="Earnings-focused layout with estimates and reactions",
            panels=[
                {"component": "cockpit", "ticker": "SPY", "config": {}, "position": {"x": 0, "y": 0, "w": 12, "h": 4}, "visible": True},
                {"component": "chart", "ticker": "AAPL", "config": {"show_volume_profile": True}, "position": {"x": 0, "y": 4, "w": 8, "h": 8}, "visible": True},
                {"component": "dom", "ticker": "AAPL", "config": {}, "position": {"x": 8, "y": 4, "w": 4, "h": 4}, "visible": True},
                {"component": "alerts", "ticker": "AAPL", "config": {}, "position": {"x": 8, "y": 8, "w": 4, "h": 4}, "visible": True},
            ],
            linked_ticker="AAPL",
            watchlist=["AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA"],
        ),
        "Risk Review": WorkspaceLayout(
            name="Risk Review",
            description="Portfolio risk, positions, and risk budget",
            panels=[
                {"component": "risk_dashboard", "ticker": "PORTFOLIO", "config": {}, "position": {"x": 0, "y": 0, "w": 8, "h": 6}, "visible": True},
                {"component": "position", "ticker": "PORTFOLIO", "config": {}, "position": {"x": 8, "y": 0, "w": 4, "h": 6}, "visible": True},
                {"component": "chart", "ticker": "SPY", "config": {"show_volume_profile": True}, "position": {"x": 0, "y": 6, "w": 12, "h": 6}, "visible": True},
            ],
            linked_ticker="SPY",
            watchlist=["SPY", "QQQ", "IWM", "TLT", "GLD"],
        ),
        "Chart Deep Dive": WorkspaceLayout(
            name="Chart Deep Dive",
            description="Full-screen multi-timeframe charting",
            panels=[
                {"component": "chart", "ticker": "AAPL", "config": {"multi_timeframe": True, "show_volume_profile": True}, "position": {"x": 0, "y": 0, "w": 12, "h": 10}, "visible": True},
                {"component": "tape", "ticker": "AAPL", "config": {}, "position": {"x": 0, "y": 10, "w": 12, "h": 4}, "visible": True},
            ],
            linked_ticker="AAPL",
            watchlist=["AAPL", "NVDA", "TSLA", "GOOGL", "AMZN"],
        ),
        "Alerts & Scanning": WorkspaceLayout(
            name="Alerts & Scanning",
            description="Real-time alerts and scanning dashboard",
            panels=[
                {"component": "alerts", "ticker": "SPY", "config": {}, "position": {"x": 0, "y": 0, "w": 12, "h": 6}, "visible": True},
                {"component": "cockpit", "ticker": "SPY", "config": {}, "position": {"x": 0, "y": 6, "w": 8, "h": 6}, "visible": True},
                {"component": "chart", "ticker": "AAPL", "config": {}, "position": {"x": 8, "y": 6, "w": 4, "h": 6}, "visible": True},
            ],
            linked_ticker="SPY",
            watchlist=["SPY", "QQQ", "AAPL", "NVDA", "TSLA"],
        ),
    }

    def __init__(self, storage_key: str = "workspace_layouts"):
        self.storage_key = storage_key
        self.layouts: Dict[str, WorkspaceLayout] = {}
        self.current_layout: Optional[str] = None
        self._load()

    def _load(self) -> None:
        """Load layouts from session state and localStorage."""
        # First try to load from session state
        if self.storage_key in st.session_state:
            data = st.session_state[self.storage_key]
            self.layouts = {k: WorkspaceLayout.from_dict(v) for k, v in data.items()}
        else:
            # Try localStorage via injected JavaScript
            ls_data = load_from_localstorage()
            if ls_data.get('layouts'):
                self.layouts = {k: WorkspaceLayout.from_dict(v) for k, v in ls_data['layouts'].items()}
                # Also restore current layout
                if ls_data.get('current'):
                    self.current_layout = ls_data['current']
            else:
                # Load presets as fallback
                self.layouts = self.PRESETS.copy()
                self._save()

        # Load last used layout from session state (takes precedence)
        if 'current_workspace' in st.session_state:
            self.current_layout = st.session_state['current_workspace']

    def _save(self) -> None:
        """Save layouts to session state and localStorage."""
        # Save to session state
        layouts_dict = {k: v.to_dict() for k, v in self.layouts.items()}
        st.session_state[self.storage_key] = layouts_dict
        if self.current_layout:
            st.session_state['current_workspace'] = self.current_layout

        # Also save to localStorage via JavaScript
        layouts_json = json.dumps(layouts_dict)
        escaped_json = layouts_json.replace('`', '\\`')
        current_layout = self.current_layout or ''
        st.markdown(f"""
        <script>
            if (window.saveWorkspacesToLocalStorage) {{
                window.saveWorkspacesToLocalStorage(`{escaped_json}`, `{current_layout}`);
            }}
        </script>
        """, unsafe_allow_html=True)

    def get_layout(self, name: str) -> Optional[WorkspaceLayout]:
        """Get layout by name."""
        return self.layouts.get(name)

    def list_layouts(self) -> List[WorkspaceLayout]:
        """List all layouts."""
        return list(self.layouts.values())

    def save_layout(self, name: str, description: str = "") -> WorkspaceLayout:
        """Save current workspace state as a named layout."""
        # This would capture current panel states from session state
        layout = WorkspaceLayout(
            name=name,
            description=description,
            panels=self._capture_current_panels(),
            linked_ticker=get_ticker_link().ticker,
            watchlist=get_ticker_link().watchlist,
        )
        self.layouts[name] = layout
        self._save()
        return layout

    def _capture_current_panels(self) -> List[Dict]:
        """Capture current panel states from session state."""
        # This would be implemented based on actual panel components
        return []

    def load_layout(self, name: str) -> bool:
        """Load a named layout."""
        if name not in self.layouts:
            return False

        layout = self.layouts[name]
        self.current_layout = name

        # Apply layout
        link = get_ticker_link()
        link.set_ticker(layout.linked_ticker)
        link.set_watchlist(layout.watchlist)

        # Apply panel states (would need component cooperation)
        # This is a framework - actual components need to read from session_state

        st.session_state['loaded_workspace'] = layout.name
        self._save()
        return True

    def delete_layout(self, name: str) -> bool:
        """Delete a layout (except presets)."""
        if name in self.PRESETS:
            return False
        if name in self.layouts:
            del self.layouts[name]
            if self.current_layout == name:
                self.current_layout = None
            self._save()
            return True
        return False

    def export_layout(self, name: str) -> str:
        """Export layout as JSON string."""
        if name not in self.layouts:
            return ""
        return json.dumps(self.layouts[name].to_dict(), indent=2)

    def import_layout(self, json_str: str, name: str = None) -> bool:
        """Import layout from JSON string."""
        try:
            data = json.loads(json_str)
            layout = WorkspaceLayout.from_dict(data)
            if name:
                layout.name = name
            self.layouts[layout.name] = layout
            self._save()
            return True
        except Exception:
            return False


# Inject localStorage hooks on module load
inject_localstorage_hooks()

# Global instance
_workspace_manager: Optional['WorkspaceManager'] = None


def get_workspace_manager() -> 'WorkspaceManager':
    """Get or create global WorkspaceManager instance."""
    global _workspace_manager
    if _workspace_manager is None:
        _workspace_manager = WorkspaceManager()
    return _workspace_manager


def render_workspace_selector(key: str = "workspace_selector") -> None:
    """Render workspace selector in sidebar/header."""
    wm = get_workspace_manager()

    # Current layout indicator
    current = wm.current_layout or "Custom"

    col1, col2, col3 = st.columns([3, 1, 1])
    with col1:
        layout_names = list(wm.layouts.keys())
        selected = st.selectbox(
            "Workspace",
            layout_names,
            index=layout_names.index(current) if current in layout_names else 0,
            key=f"{key}_select",
            label_visibility="collapsed",
        )
        if selected != current:
            wm.load_layout(selected)
            st.rerun()

    with col2:
        if st.button("💾 Save", key=f"{key}_save", use_container_width=True):
            st.session_state[f"{key}_show_save"] = True

    with col3:
        if st.button("🗑️", key=f"{key}_delete", help="Delete current layout"):
            if wm.current_layout and wm.current_layout not in get_workspace_manager().PRESETS:
                get_workspace_manager().delete_layout(wm.current_layout)
                st.rerun()

    # Save dialog
    if st.session_state.get(f"{key}_show_save", False):
        with st.form(f"{key}_save_form"):
            name = st.text_input("Layout Name", value=f"Layout {len(get_workspace_manager().layouts)+1}")
            desc = st.text_area("Description", placeholder="Optional description")
            c1, c2 = st.columns(2)
            with c1:
                if st.form_submit_button("Save", type="primary"):
                    wm = get_workspace_manager()
                    wm.save_layout(name, desc)
                    st.session_state[f"{key}_show_save"] = False
                    st.rerun()
            with c2:
                if st.form_submit_button("Cancel"):
                    st.session_state[f"{key}_show_save"] = False
                    st.rerun()


def render_workspace_bar() -> None:
    """Render compact workspace bar in header."""
    wm = get_workspace_manager()
    current = wm.current_layout or "Custom"

    st.markdown(f"""
    <div style="display:flex;align-items:center;gap:8px;padding:6px 12px;
                background:var(--t-header);border:0.5px solid var(--t-border);border-radius:8px;">
        <span style="font-size:11px;color:var(--t-text);opacity:0.7;">WORKSPACE</span>
        <span style="font-family:var(--font-mono);font-weight:600;font-size:12px;color:var(--t-accent);">
            {current}
        </span>
    </div>
    """, unsafe_allow_html=True)


def render_workspace_header_selector(key: str = "ws_header") -> None:
    """
    Render workspace selector in header next to command palette.
    Compact dropdown with quick-switch buttons.
    """
    wm = get_workspace_manager()
    current = wm.current_layout or "Custom"
    layout_names = list(wm.layouts.keys())

    # Main dropdown
    selected = st.selectbox(
        "Workspace",
        layout_names,
        index=layout_names.index(current) if current in layout_names else 0,
        key=f"{key}_select",
        label_visibility="collapsed",
    )
    if selected != current:
        wm.load_layout(selected)
        st.rerun()


def render_workspace_quick_switch() -> None:
    """Render quick-switch buttons for presets (horizontal)."""
    wm = get_workspace_manager()
    presets = ["Morning Flow", "Earnings Day", "Risk Review", "Chart Deep Dive", "Alerts & Scanning"]

    cols = st.columns(len(presets))
    for i, name in enumerate(presets):
        with cols[i]:
            is_current = wm.current_layout == name
            if st.button(
                name,
                key=f"ws_quick_{name}",
                use_container_width=True,
                type="primary" if is_current else "secondary",
            ):
                wm.load_layout(name)
                st.rerun()


# Keep the old function for backwards compatibility
def render_workspace_bar_legacy() -> None:
    """Render compact workspace bar with quick switch buttons (legacy)."""
    render_workspace_bar()
    render_workspace_quick_switch()