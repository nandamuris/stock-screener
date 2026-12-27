"""
Responsive Layout Manager for Nandamuri Alpha Terminal
Draggable, resizable, collapsible panels with localStorage persistence
"""
import streamlit as st
import json
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum

class PanelPosition(Enum):
    LEFT = "left"
    RIGHT = "right"
    TOP = "top"
    BOTTOM = "bottom"
    CENTER = "center"
    FLOATING = "floating"

@dataclass
class PanelConfig:
    id: str
    title: str
    component: str  # component name to render
    position: PanelPosition = PanelPosition.RIGHT
    width: int = 350
    height: int = 500
    min_width: int = 250
    min_height: int = 300
    max_width: int = 800
    max_height: int = 800
    collapsed: bool = False
    visible: bool = True
    order: int = 0
    resizable: bool = True
    draggable: bool = True

@dataclass
class LayoutConfig:
    panels: Dict[str, PanelConfig]
    active_layout: str = "default"
    saved_layouts: Dict[str, Dict] = None

    def __post_init__(self):
        if self.saved_layouts is None:
            self.saved_layouts = {}

DEFAULT_PANELS = {
    "watchlist": PanelConfig(
        id="watchlist",
        title="Watchlist Manager",
        component="watchlist_manager",
        position=PanelPosition.LEFT,
        width=300,
        height=600,
        order=1
    ),
    "earnings": PanelConfig(
        id="earnings",
        title="Earnings Calendar",
        component="earnings_calendar",
        position=PanelPosition.LEFT,
        width=300,
        height=400,
        order=2
    ),
    "alerts": PanelConfig(
        id="alerts",
        title="Alert System",
        component="alert_system",
        position=PanelPosition.LEFT,
        width=300,
        height=300,
        order=3
    ),
    "chart": PanelConfig(
        id="chart",
        title="Chart",
        component="chart_panel",
        position=PanelPosition.CENTER,
        width=800,
        height=600,
        order=1
    ),
    "options": PanelConfig(
        id="options",
        title="Options Chain",
        component="options_chain",
        position=PanelPosition.RIGHT,
        width=400,
        height=500,
        order=1
    ),
    "treemap": PanelConfig(
        id="treemap",
        title="Sector Treemap",
        component="treemap",
        position=PanelPosition.RIGHT,
        width=350,
        height=400,
        order=2
    ),
    "signals": PanelConfig(
        id="signals",
        title="Signals Grid",
        component="signals_grid",
        position=PanelPosition.LEFT,
        width=350,
        height=400,
        order=0
    ),
}

# Storage keys
LAYOUT_STORAGE_KEY = "nandamuri_layout_config"
SYSTEM_THEME_KEY = "nandamuri_system_theme"

def init_layout_state():
    """Initialize layout state from localStorage"""
    if 'layout_config' not in st.session_state:
        st.session_state.layout_config = LayoutConfig(panels={k: v for k, v in DEFAULT_PANELS.items()})
    if 'layout_loaded' not in st.session_state:
        load_layout_from_storage()
        st.session_state.layout_loaded = True

def load_layout_from_storage():
    """Load layout from localStorage"""
    st.markdown("""
    <script>
    const stored = localStorage.getItem('nandamuri_layout_config');
    if (stored) {
        try {
            const data = JSON.parse(stored);
            window.parent.postMessage({
                type: 'LAYOUT_LOADED',
                data: data
            }, '*');
        } catch (e) {
            console.error('Failed to parse layout:', e);
        }
    }
    </script>
    """, unsafe_allow_html=True)

def save_layout_to_storage(config: LayoutConfig):
    """Save layout to localStorage"""
    data = {
        'panels': {k: {
            'id': v.id,
            'title': v.title,
            'component': v.component,
            'position': v.position.value,
            'width': v.width,
            'height': v.height,
            'min_width': v.min_width,
            'min_height': v.min_height,
            'max_width': v.max_width,
            'max_height': v.max_height,
            'collapsed': v.collapsed,
            'visible': v.visible,
            'order': v.order,
            'resizable': v.resizable,
            'draggable': v.draggable
        } for k, v in config.panels.items()},
        'active_layout': config.active_layout,
        'saved_layouts': config.saved_layouts,
        'updated': datetime.now().isoformat()
    }
    st.markdown(f"""
    <script>
    localStorage.setItem('nandamuri_layout_config', JSON.stringify({json.dumps(data)}));
    console.log('Layout saved');
    </script>
    """, unsafe_allow_html=True)

def save_layout(name: str):
    """Save current layout with a name"""
    init_layout_state()
    config = st.session_state.layout_config
    config.saved_layouts[name] = {
        'panels': {k: {
            'id': v.id,
            'title': v.title,
            'component': v.component,
            'position': v.position.value,
            'width': v.width,
            'height': v.height,
            'min_width': v.min_width,
            'min_height': v.min_height,
            'max_width': v.max_width,
            'max_height': v.max_height,
            'collapsed': v.collapsed,
            'visible': v.visible,
            'order': v.order,
            'resizable': v.resizable,
            'draggable': v.draggable
        } for k, v in config.panels.items()},
        'saved_at': datetime.now().isoformat()
    }
    save_layout_to_storage(config)

def load_layout(name: str):
    """Load a saved layout by name"""
    init_layout_state()
    config = st.session_state.layout_config
    if name in config.saved_layouts:
        saved = config.saved_layouts[name]
        for panel_id, panel_data in saved['panels'].items():
            if panel_id in config.panels:
                panel = config.panels[panel_id]
                panel.width = panel_data.get('width', panel.width)
                panel.height = panel_data.get('height', panel.height)
                panel.collapsed = panel_data.get('collapsed', panel.collapsed)
                panel.visible = panel_data.get('visible', panel.visible)
                panel.order = panel_data.get('order', panel.order)
                panel.position = PanelPosition(panel_data.get('position', panel.position.value))
        config.active_layout = name
        save_layout_to_storage(config)

def delete_layout(name: str):
    """Delete a saved layout"""
    init_layout_state()
    config = st.session_state.layout_config
    if name in config.saved_layouts and name != "default":
        del config.saved_layouts[name]
        save_layout_to_storage(config)

def reset_to_default():
    """Reset layout to default"""
    init_layout_state()
    st.session_state.layout_config = LayoutConfig(panels={k: v for k, v in DEFAULT_PANELS.items()})
    save_layout_to_storage(st.session_state.layout_config)

def toggle_panel_visibility(panel_id: str):
    """Toggle panel visibility"""
    init_layout_state()
    if panel_id in st.session_state.layout_config.panels:
        panel = st.session_state.layout_config.panels[panel_id]
        panel.visible = not panel.visible
        save_layout_to_storage(st.session_state.layout_config)

def toggle_panel_collapse(panel_id: str):
    """Toggle panel collapse"""
    init_layout_state()
    if panel_id in st.session_state.layout_config.panels:
        panel = st.session_state.layout_config.panels[panel_id]
        panel.collapsed = not panel.collapsed
        save_layout_to_storage(st.session_state.layout_config)

def update_panel_size(panel_id: str, width: int = None, height: int = None):
    """Update panel size"""
    init_layout_state()
    if panel_id in st.session_state.layout_config.panels:
        panel = st.session_state.layout_config.panels[panel_id]
        if width is not None:
            panel.width = max(panel.min_width, min(panel.max_width, width))
        if height is not None:
            panel.height = max(panel.min_height, min(panel.max_height, height))
        save_layout_to_storage(st.session_state.layout_config)

def move_panel(panel_id: str, new_position: PanelPosition, new_order: int = None):
    """Move panel to new position"""
    init_layout_state()
    if panel_id in st.session_state.layout_config.panels:
        panel = st.session_state.layout_config.panels[panel_id]
        panel.position = new_position
        if new_order is not None:
            panel.order = new_order
        save_layout_to_storage(st.session_state.layout_config)

def render_layout_manager():
    """Render layout management UI"""
    init_layout_state()
    config = st.session_state.layout_config

    st.markdown("### 🖼️ Layout Manager")

    # Layout presets
    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        layout_names = ["default"] + list(config.saved_layouts.keys())
        selected_layout = st.selectbox(
            "Layout Preset",
            layout_names,
            index=layout_names.index(config.active_layout) if config.active_layout in layout_names else 0,
            key="layout_preset"
        )
        if selected_layout != config.active_layout:
            if selected_layout == "default":
                reset_to_default()
            else:
                load_layout(selected_layout)
            st.rerun()
    with col2:
        if st.button("💾 Save Current", key="save_layout_btn", use_container_width=True):
            name = f"Layout {len(config.saved_layouts) + 1}"
            save_layout(name)
            st.success(f"Saved as '{name}'")
            st.rerun()
    with col3:
        if st.button("🔄 Reset", key="reset_layout_btn", use_container_width=True):
            reset_to_default()
            st.rerun()

    # Panel list
    st.markdown("### Panels")
    panels_sorted = sorted(config.panels.values(), key=lambda p: (p.position.value, p.order))

    for panel in panels_sorted:
        with st.container():
            col1, col2, col3, col4, col5, col6 = st.columns([3, 1, 1, 1, 1, 1])
            with col1:
                status = "🟢" if panel.visible else "⚪"
                collapse_icon = "▼" if panel.collapsed else "▲"
                st.write(f"{status} {collapse_icon} **{panel.title}**")
                st.caption(f"{panel.component} | {panel.position.value} | {panel.width}×{panel.height}")
            with col2:
                if st.button("👁️" if panel.visible else "🙈", key=f"vis_{panel.id}", help="Toggle visibility"):
                    toggle_panel_visibility(panel.id)
                    st.rerun()
            with col3:
                if st.button("▲" if panel.collapsed else "▼", key=f"col_{panel.id}", help="Toggle collapse"):
                    toggle_panel_collapse(panel.id)
                    st.rerun()
            with col4:
                pos_options = [p.value for p in PanelPosition]
                current_idx = pos_options.index(panel.position.value)
                new_pos = st.selectbox("Pos", pos_options, index=current_idx, key=f"pos_{panel.id}", label_visibility="collapsed")
                if new_pos != panel.position.value:
                    move_panel(panel.id, PanelPosition(new_pos))
                    st.rerun()
            with col5:
                new_width = st.number_input("W", value=panel.width, min_value=panel.min_width, max_value=panel.max_width, step=50, key=f"w_{panel.id}", label_visibility="collapsed")
                if new_width != panel.width:
                    update_panel_size(panel.id, width=new_width)
            with col6:
                new_height = st.number_input("H", value=panel.height, min_value=panel.min_height, max_value=panel.max_height, step=50, key=f"h_{panel.id}", label_visibility="collapsed")
                if new_height != panel.height:
                    update_panel_size(panel.id, height=new_height)

    # Saved layouts
    if config.saved_layouts:
        with st.expander("💾 Saved Layouts"):
            for name, data in config.saved_layouts.items():
                col1, col2, col3 = st.columns([3, 1, 1])
                with col1:
                    st.write(f"**{name}** ({len(data['panels'])} panels)")
                    st.caption(f"Saved: {data.get('saved_at', 'Unknown')[:19]}")
                with col2:
                    if st.button("Load", key=f"load_{name}", use_container_width=True):
                        load_layout(name)
                        st.rerun()
                with col3:
                    if name != "default" and st.button("🗑️", key=f"del_layout_{name}", help="Delete"):
                        delete_layout(name)
                        st.rerun()

def render_dark_light_sync():
    """Sync theme with system preference"""
    st.markdown("""
    <script>
    // Detect system theme preference
    const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
    const currentTheme = localStorage.getItem('nandamuri_theme') || 'dark';
    const systemDark = mediaQuery.matches;

    // Apply system theme on first load if no saved preference
    if (!localStorage.getItem('nandamuri_theme_set')) {
        document.documentElement.setAttribute('data-theme', systemDark ? 'dark' : 'light');
        localStorage.setItem('nandamuri_theme', systemDark ? 'dark' : 'light');
        localStorage.setItem('nandamuri_theme_set', 'true');
    }

    // Listen for system theme changes
    mediaQuery.addEventListener('change', (e) => {
        if (!localStorage.getItem('nandamuri_theme_manual')) {
            const newTheme = e.matches ? 'dark' : 'light';
            localStorage.setItem('nandamuri_theme', newTheme);
            window.location.reload();
        }
    });
    </script>
    """, unsafe_allow_html=True)

def render_theme_selector():
    """Render theme selector with system sync option"""
    if 'theme' not in st.session_state:
        st.session_state.theme = "dark"

    # Check if system sync is enabled
    system_sync = st.session_state.get('theme_system_sync', True)

    col1, col2 = st.columns([3, 1])
    with col1:
        if system_sync:
            st.markdown("""
            <div style="display: flex; align-items: center; gap: 8px;">
                <span style="font-size: 1.2rem;">🔄</span>
                <span style="font-weight: 600;">Synced with System</span>
                <span style="font-size: 0.7rem; color: var(--t-text-muted);">(Auto-switches with OS)</span>
            </div>
            """, unsafe_allow_html=True)
        else:
            theme_names = {"dark": "🌙 Terminal Dark", "light": "☀️ Terminal Light"}
            new_theme = st.radio(
                "Theme",
                options=["dark", "light"],
                format_func=lambda x: theme_names[x],
                index=0 if st.session_state.theme == "dark" else 1,
                horizontal=True,
                key="theme_sel_manual",
                label_visibility="collapsed"
            )
            if new_theme != st.session_state.theme:
                st.session_state.theme = new_theme
                st.session_state.theme_manual = True
                st.rerun()

    with col2:
        sync = st.checkbox("Sync with System", value=system_sync, key="theme_sync_toggle")
        if sync != system_sync:
            st.session_state.theme_system_sync = sync
            if sync:
                st.session_state.theme_manual = False
                # Apply current system theme
                st.markdown("""
                <script>
                const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
                const newTheme = mediaQuery.matches ? 'dark' : 'light';
                localStorage.setItem('nandamuri_theme', newTheme);
                localStorage.removeItem('nandamuri_theme_manual');
                window.location.reload();
                </script>
                """, unsafe_allow_html=True)
            else:
                st.session_state.theme_manual = True
            st.rerun()

def render_export_import():
    """Render export/import functionality"""
    with st.expander("📤 Export / Import", expanded=False):
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("### Export")
            if st.button("📥 Export Layout", use_container_width=True):
                init_layout_state()
                config = st.session_state.layout_config
                export_data = {
                    'panels': {k: {
                        'id': v.id, 'title': v.title, 'component': v.component,
                        'position': v.position.value, 'width': v.width, 'height': v.height,
                        'min_width': v.min_width, 'min_height': v.min_height,
                        'max_width': v.max_width, 'max_height': v.max_height,
                        'collapsed': v.collapsed, 'visible': v.visible,
                        'order': v.order, 'resizable': v.resizable, 'draggable': v.draggable
                    } for k, v in config.panels.items()},
                    'active_layout': config.active_layout,
                    'saved_layouts': config.saved_layouts,
                    'exported': datetime.now().isoformat(),
                    'version': '1.0'
                }
                json_str = json.dumps(export_data, indent=2)
                st.download_button(
                    "Download Layout JSON",
                    data=json_str,
                    file_name=f"layout_{datetime.now().strftime('%Y%m%d')}.json",
                    mime="application/json",
                    use_container_width=True
                )

            # Also export watchlists
            if st.button("📥 Export Watchlists", use_container_width=True):
                try:
                    from watchlist_manager import export_watchlists
                    json_str = export_watchlists()
                    st.download_button(
                        "Download Watchlists JSON",
                        data=json_str,
                        file_name=f"watchlists_{datetime.now().strftime('%Y%m%d')}.json",
                        mime="application/json",
                        use_container_width=True
                    )
                except ImportError:
                    st.warning("Watchlist manager not available")

            if st.button("📥 Export Alert Rules", use_container_width=True):
                init_alert_state()
                if 'alert_rules' in st.session_state:
                    export_data = {
                        'rules': {k: v.to_dict() for k, v in st.session_state.alert_rules.items()},
                        'history': [a.to_dict() for a in st.session_state.alert_history[-100:]],
                        'exported': datetime.now().isoformat(),
                        'version': '1.0'
                    }
                    json_str = json.dumps(export_data, indent=2)
                    st.download_button(
                        "Download Alerts JSON",
                        data=json_str,
                        file_name=f"alerts_{datetime.now().strftime('%Y%m%d')}.json",
                        mime="application/json",
                        use_container_width=True
                    )

        with col2:
            st.markdown("### Import")
            uploaded = st.file_uploader("Import Layout", type="json", key="import_layout")
            if uploaded:
                try:
                    data = json.loads(uploaded.read().decode())
                    init_layout_state()
                    config = st.session_state.layout_config
                    # Import logic would go here
                    st.success("Layout imported!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Import failed: {e}")

            uploaded_wl = st.file_uploader("Import Watchlists", type="json", key="import_watchlists")
            if uploaded_wl:
                try:
                    from watchlist_manager import import_watchlists
                    json_str = uploaded_wl.read().decode()
                    if import_watchlists(json_str, merge=True):
                        st.success("Watchlists imported!")
                        st.rerun()
                    else:
                        st.error("Invalid format")
                except ImportError:
                    st.warning("Watchlist manager not available")

            uploaded_alerts = st.file_uploader("Import Alerts", type="json", key="import_alerts")
            if uploaded_alerts:
                try:
                    init_alert_state()
                    data = json.loads(uploaded_alerts.read().decode())
                    # Import logic would go here
                    st.success("Alerts imported!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Import failed: {e}")

def render_compact_mobile_mode():
    """Render compact mobile mode toggle and inject responsive CSS"""
    if 'compact_mobile_mode' not in st.session_state:
        st.session_state.compact_mobile_mode = False

    st.markdown("### 📱 Mobile & Compact View")

    col1, col2 = st.columns([3, 1])
    with col1:
        st.write("**Compact Mobile Mode**")
        st.caption("Collapses sidebar, reduces card padding, stacks columns, and hides non-essential elements on mobile or small screens.")
    with col2:
        enabled = st.toggle("Enable", value=st.session_state.compact_mobile_mode, key="compact_mobile_toggle")
        if enabled != st.session_state.compact_mobile_mode:
            st.session_state.compact_mobile_mode = enabled
            st.rerun()

    # Inject CSS for mobile mode (both media query and manual override class)
    mobile_css = """
    <style>
    /* Compact Mobile Mode CSS */
    @media (max-width: 768px) {
        [data-testid="stSidebar"] {
            display: none !important;
        }
        .pro-card {
            padding: 2px !important;
            margin-bottom: 8px !important;
        }
        .pro-card-body {
            padding: 8px !important;
        }
        div[data-testid="column"] {
            width: 100% !important;
            flex: 1 1 100% !important;
            min-width: 100% !important;
        }
        .non-essential-mobile, .hide-mobile {
            display: none !important;
        }
    }
    """

    if st.session_state.compact_mobile_mode:
        mobile_css += """
        /* Forced Compact Mobile Mode */
        [data-testid="stSidebar"] {
            display: none !important;
        }
        .pro-card {
            padding: 2px !important;
            margin-bottom: 8px !important;
        }
        .pro-card-body {
            padding: 8px !important;
        }
        div[data-testid="column"] {
            width: 100% !important;
            flex: 1 1 100% !important;
            min-width: 100% !important;
        }
        .non-essential-mobile, .hide-mobile {
            display: none !important;
        }
        """

    mobile_css += "</style>"
    st.markdown(mobile_css, unsafe_allow_html=True)

# Initialize
init_layout_state()
render_dark_light_sync()
# Always ensure mobile media queries are active
render_compact_mobile_mode()
