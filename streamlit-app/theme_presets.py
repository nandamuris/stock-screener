"""
Theme Presets — Professional Color Schemes
============================================
One-click theme switching: Bloomberg, Terminal, Dark Pool, etc.
"""

import streamlit as st
from typing import Dict, Optional
from dataclasses import dataclass
from typing import Dict


@dataclass
class ThemePreset:
    """Complete theme definition."""
    name: str
    icon: str
    # Core colors
    bg: str
    card: str
    header: str
    border: str
    text: str
    bright: str
    # Semantic colors
    green: str
    red: str
    blue: str
    yellow: str
    purple: str
    cyan: str
    # Plotly template
    plotly: str
    grid: str
    # Font
    font_sans: str = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
    font_mono: str = "'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace"


# ============================================================
# PRESET DEFINITIONS
# ============================================================

THEME_PRESETS = {
    "terminal_dark": ThemePreset(
        name="Terminal Dark",
        icon="🌙",
        bg="#0B0E14",
        card="#151B26",
        header="#1C2330",
        border="#2A3340",
        text="#E5E7EB",
        bright="#F9FAFB",
        green="#3FB950",
        red="#F85149",
        blue="#539BF5",
        yellow="#DBAB09",
        purple="#A371F7",
        cyan="#39C5CF",
        plotly="plotly_dark",
        grid="#2A3340",
    ),
    "terminal_light": ThemePreset(
        name="Terminal Light",
        icon="☀️",
        bg="#FAFBFC",
        card="#F7F9FC",
        header="#EEF2F6",
        border="#D0D7DE",
        text="#24292F",
        bright="#14171C",
        green="#1A7F37",
        red="#CF222E",
        blue="#0969DA",
        yellow="#9A6700",
        purple="#8250DF",
        cyan="#0694A2",
        plotly="plotly_white",
        grid="#E1E4E8",
    ),
    "bloomberg": ThemePreset(
        name="Bloomberg Amber",
        icon="📊",
        bg="#0B0E11",
        card="#131722",
        header="#1A1F2E",
        border="#2D3748",
        text="#E2E8F0",
        bright="#F6E05E",
        green="#48BB78",
        red="#F56565",
        blue="#4299E1",
        yellow="#F6E05E",
        purple="#9F7AEA",
        cyan="#38B2AC",
        plotly="plotly_dark",
        grid="#2D3748",
    ),
    "fidelity": ThemePreset(
        name="Fidelity Green",
        icon="💚",
        bg="#F0FDF4",
        card="#F7FEF7",
        header="#E6F8ED",
        border="#C6F6D5",
        text="#1A202C",
        bright="#276749",
        green="#276749",
        red="#C53030",
        blue="#2B6CB0",
        yellow="#B7791F",
        purple="#6B46C1",
        cyan="#00B5B5",
        plotly="plotly_white",
        grid="#C6F6D5",
    ),
    "robinhood": ThemePreset(
        name="Robinhood Midnight",
        icon="⚫",
        bg="#000000",
        card="#1A1A1A",
        header="#0D0D0D",
        border="#2D2D2D",
        text="#FFFFFF",
        bright="#00C805",
        green="#00C805",
        red="#FF3B30",
        blue="#007AFF",
        yellow="#FFCC00",
        purple="#AF52DE",
        cyan="#5AC8FA",
        plotly="plotly_dark",
        grid="#2D2D2D",
    ),
    "dark_pool": ThemePreset(
        name="Dark Pool",
        icon="🌊",
        bg="#050510",
        card="#0A0A1A",
        header="#0D0D1F",
        border="#1A1A3A",
        text="#B0B8D8",
        bright="#E0E8FF",
        green="#00E676",
        red="#FF1744",
        blue="#2979FF",
        yellow="#FFD600",
        purple="#AA00FF",
        cyan="#00E5FF",
        plotly="plotly_dark",
        grid="#1A1A3A",
    ),
    "trading_view": ThemePreset(
        name="TradingView Dark",
        icon="📈",
        bg="#131722",
        card="#1E222D",
        header="#23272F",
        border="#2A2E39",
        text="#D1D4DC",
        bright="#FFFFFF",
        green="#0ECB81",
        red="#F23645",
        blue="#2962FF",
        yellow="#FFEB3B",
        purple="#9C27B0",
        cyan="#00BCD4",
        plotly="plotly_dark",
        grid="#2A2E39",
    ),
    "high_contrast": ThemePreset(
        name="High Contrast",
        icon="🔆",
        bg="#000000",
        card="#000000",
        header="#000000",
        border="#FFFFFF",
        text="#FFFFFF",
        bright="#FFFF00",
        green="#00FF00",
        red="#FF0000",
        blue="#00FFFF",
        yellow="#FFFF00",
        purple="#FF00FF",
        cyan="#00FFFF",
        plotly="plotly_dark",
        grid="#FFFFFF",
    ),
}


# ============================================================
# THEME MANAGER
# ============================================================

class ThemeManager:
    """Manage theme presets and current theme state."""

    def __init__(self):
        self.presets = THEME_PRESETS
        self._load_current()

    def _load_current(self):
        """Load current theme from session state."""
        if 'theme_preset' not in st.session_state:
            st.session_state['theme_preset'] = 'terminal_light'
        if 'theme_custom' not in st.session_state:
            st.session_state['theme_custom'] = {}

    @property
    def current_preset(self) -> str:
        return st.session_state.get('theme_preset', 'terminal_light')

    @property
    def current_theme(self) -> ThemePreset:
        return self.presets.get(self.current_preset, THEME_PRESETS['terminal_light'])

    def set_preset(self, name: str) -> bool:
        """Set active theme preset."""
        if name in self.presets:
            st.session_state['theme_preset'] = name
            st.session_state['theme_custom'] = {}
            return True
        return False

    def get_css_vars(self) -> Dict[str, str]:
        """Get CSS variables for current theme."""
        t = self.current_theme
        custom = st.session_state.get('theme_custom', {})

        # Merge custom overrides
        return {
            '--t-bg': custom.get('bg', t.bg),
            '--t-card': custom.get('card', t.card),
            '--t-header': custom.get('header', t.header),
            '--t-border': custom.get('border', t.border),
            '--t-text': custom.get('text', t.text),
            '--t-bright': custom.get('bright', t.bright),
            '--t-green': custom.get('green', t.green),
            '--t-red': custom.get('red', t.red),
            '--t-blue': custom.get('blue', t.blue),
            '--t-yellow': custom.get('yellow', t.yellow),
            '--t-purple': custom.get('purple', t.purple),
            '--t-cyan': custom.get('cyan', t.cyan),
            '--font-sans': custom.get('font_sans', t.font_sans),
            '--font-mono': custom.get('font_mono', t.font_mono),
            '--t-plotly': t.plotly,
            '--t-grid': t.grid,
        }

    def render_theme_selector(self, key: str = "theme_selector") -> None:
        """Render theme selector in sidebar/header."""
        st.markdown("### 🎨 Theme")

        cols = st.columns(len(self.presets))
        for i, (key, preset) in enumerate(self.presets.items()):
            with cols[i]:
                is_active = self.current_preset == key
                if st.button(
                    f"{preset.icon} {preset.name}",
                    key=f"theme_{key}",
                    use_container_width=True,
                    type="primary" if is_active else "secondary",
                ):
                    st.session_state['theme_preset'] = key
                    st.rerun()

    def render_theme_customizer(self, key: str = "theme_custom") -> None:
        """Render theme customizer panel."""
        st.markdown("### 🎨 Customize Theme")

        t = self.current_theme
        custom = st.session_state.get('theme_custom', {})

        cols = st.columns(2)
        with cols[0]:
            custom['bg'] = st.color_picker("Background", value=custom.get('bg', t.bg), key=f"{key}_bg")
            custom['card'] = st.color_picker("Card", value=custom.get('card', t.card), key=f"{key}_card")
            custom['header'] = st.color_picker("Header", value=custom.get('header', t.header), key=f"{key}_header")
            custom['border'] = st.color_picker("Border", value=custom.get('border', t.border), key=f"{key}_border")
        with cols[1]:
            custom['text'] = st.color_picker("Text", value=custom.get('text', t.text), key=f"{key}_text")
            custom['bright'] = st.color_picker("Bright", value=custom.get('bright', t.bright), key=f"{key}_bright")
            custom['green'] = st.color_picker("Green", value=custom.get('green', t.green), key=f"{key}_green")
            custom['red'] = st.color_picker("Red", value=custom.get('red', t.red), key=f"{key}_red")

        cols2 = st.columns(2)
        with cols2[0]:
            custom['blue'] = st.color_picker("Blue", value=custom.get('blue', t.blue), key=f"{key}_blue")
            custom['yellow'] = st.color_picker("Yellow", value=custom.get('yellow', t.yellow), key=f"{key}_yellow")
        with cols2[1]:
            custom['purple'] = st.color_picker("Purple", value=custom.get('purple', t.purple), key=f"{key}_purple")
            custom['cyan'] = st.color_picker("Cyan", value=custom.get('cyan', t.cyan), key=f"{key}_cyan")

        if st.button("Reset to Preset", key=f"{key}_reset"):
            st.session_state['theme_custom'] = {}
            st.rerun()

        st.session_state['theme_custom'] = custom


# Global instance
_theme_manager: Optional['ThemeManager'] = None


def get_theme_manager() -> 'ThemeManager':
    """Get or create global ThemeManager instance."""
    global _theme_manager
    if _theme_manager is None:
        _theme_manager = ThemeManager()
    return _theme_manager


def render_theme_selector(key: str = "theme_selector") -> None:
    """Render theme selector in sidebar/header."""
    tm = get_theme_manager()
    tm.render_theme_selector(key)


def render_theme_customizer(key: str = "theme_custom") -> None:
    """Render theme customizer panel."""
    tm = get_theme_manager()
    tm.render_theme_customizer(key)


def get_current_theme_css() -> str:
    """Get CSS string for current theme."""
    tm = get_theme_manager()
    vars = tm.get_css_vars()

    return f"""
    <style>
    :root {{
        {'; '.join(f'{k}: {v}' for k, v in vars.items())};
    }}
    .stApp {{ background-color: var(--t-bg); color: var(--t-text); font-family: var(--font-sans); font-size: 13px; line-height: 1.5; }}
    p, div, span {{ font-size: 13px; }}

    /* TERMINAL CARDS */
    .terminal-card {{ background: var(--t-card); border: 0.5px solid var(--t-border); border-radius: 12px; margin-bottom: 8px; overflow: hidden; }}
    .terminal-card-header {{ background: var(--t-header); padding: 6px 12px; border-bottom: 0.5px solid var(--t-border); display: flex; justify-content: space-between; align-items: center; }}
    .terminal-card-title {{ font-size: 0.72rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.8px; color: var(--t-bright); }}
    .terminal-card-body {{ padding: 8px 12px; }}

    /* HEALTH BARS */
    .health-bar-container {{ display:flex; flex-direction:column; gap:4px; margin-bottom:8px; }}
    .health-bar-labels {{ display:flex; justify-content:space-between; font-size:0.7rem; font-weight:600; }}
    .health-bar-track {{ height:6px; background:var(--t-border); border-radius:3px; display:flex; overflow:hidden; }}
    .health-bar-fill {{ height:100%; }}

    /* TABLES */
    .term-table {{ width:100%; border-collapse:collapse; font-size:12px; font-family:var(--font-mono); }}
    .term-table th {{ text-align:left; color:var(--t-text); border-bottom:0.5px solid var(--t-border); padding:6px 8px; font-weight:600; font-size:10px; text-transform:uppercase; letter-spacing:0.3px; }}
    .term-table td {{ padding:6px 8px; border-bottom:0.5px solid var(--t-border)33; }}
    .term-table tr:hover td {{ background:var(--t-blue)1a; }}
    .term-ticker {{ color:var(--t-bright); font-weight:700; }}
    .term-up {{ color:var(--t-green); }}
    .term-down {{ color:var(--t-red); }}
    .term-signal {{ color:var(--t-blue); font-size:0.85rem; }}
    .term-reason {{ color:var(--t-text); font-size:11px; }}

    /* SECTION TITLE */
    .section-title {{ font-size:0.85rem; font-weight:600; color:var(--t-bright); margin:0.75rem 0 0.4rem; border-left:3px solid var(--t-blue); padding-left:8px; }}

    /* BADGES */
    .badge {{ display:inline-flex; align-items:center; padding:1px 6px; border-radius:10px; font-size:11px; font-weight:600; text-transform:uppercase; letter-spacing:0.2px; }}
    .badge-buy {{ background:var(--t-green)2e; color:var(--t-green); border:0.5px solid var(--t-green)55; }}
    .badge-sell {{ background:var(--t-red)2e; color:var(--t-red); border:0.5px solid var(--t-red)55; }}
    .badge-hold {{ background:var(--t-yellow)2e; color:var(--t-yellow); border:0.5px solid var(--t-yellow)55; }}

    /* STATUS BAR */
    .status-bar {{ background: var(--t-header); border: 0.5px solid var(--t-border); border-radius: 12px; padding: 8px 16px; display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 12px; }}
    .status-left {{ display:flex; align-items:center; gap:10px; }}
    .status-mark {{ font-weight:600; font-size:14px; letter-spacing:0.2px; }}
    .status-clock {{ font-family:var(--font-mono); font-size:13px; }}
    .status-dots {{ display:flex; gap:10px; align-items:center; }}
    .status-dot {{ display:flex; align-items:center; gap:6px; font-size:11.5px; }}
    .status-led {{ width:8px; height:8px; border-radius:50%; }}
    .status-led.good {{ background: var(--t-green); }}
    .status-led.bad {{ background: var(--t-red); }}
    .status-led.warm {{ background: var(--t-yellow); }}
    .status-muted {{ color: var(--t-text); opacity: 0.65; }}
    .status-sep {{ font-size: 10px; color: var(--t-text); opacity: 0.35; }}

    /* COCKPIT PANELS */
    .cockpit-grid {{ display:grid; grid-template-columns: 2fr 1fr; gap: 12px; margin-bottom: 12px; }}
    .cockpit-card {{ background: var(--t-card); border: 0.5px solid var(--t-border); border-radius: 12px; padding: 0; overflow: hidden; }}
    .cockpit-hdr {{ background: var(--t-header); padding: 8px 12px; border-bottom: 0.5px solid var(--t-border); font-size: 14px; font-weight: 600; color: var(--t-bright); display: flex; align-items: center; gap: 8px; }}
    .cockpit-body {{ padding: 10px 12px; }}
    .cockpit-mono {{ font-family: var(--font-mono); }}
    .cockpit-table {{ width:100%; border-collapse:collapse; font-size:12px; font-family:var(--font-mono); }}
    .cockpit-table th {{ text-align:left; color:var(--t-text); border-bottom:0.5px solid var(--t-border); padding:6px 8px; font-weight:600; font-size:10px; text-transform:uppercase; letter-spacing:0.3px; }}
    .cockpit-table td {{ padding:6px 8px; border-bottom:0.5px solid var(--t-border)33; }}
    .cockpit-table tr:last-child td {{ border-bottom:none; }}
    .cockpit-table tr:hover td {{ background:var(--t-blue)1a; }}
    .cockpit-pill {{ display:inline-flex; align-items:center; gap:6px; font-size:11px; font-weight:600; border-radius:10px; padding:2px 8px; border:0.5px solid; }}
    .cockpit-pill-ok {{ border-color: var(--t-green); color: var(--t-green); background: var(--t-green)1a; }}
    .cockpit-pill-warn {{ border-color: var(--t-yellow); color: var(--t-yellow); background: var(--t-yellow)1a; }}
    .cockpit-pill-err {{ border-color: var(--t-red); color: var(--t-red); background: var(--t-red)1a; }}
    .cockpit-badge {{ display:inline-flex; align-items:center; gap:5px; font-size:11px; font-weight:600; border-radius:10px; padding:2px 8px; border:0.5px solid; }}
    .cockpit-g-a {{ color: var(--t-green); border-color: var(--t-green); background: var(--t-green)1a; }}
    .cockpit-g-b {{ color: var(--t-text); border-color: var(--t-border); background: transparent; }}
    .cockpit-g-c {{ color: var(--t-yellow); border-color: var(--t-yellow); background: var(--t-yellow)1a; }}
    .cockpit-up {{ color: var(--t-green); }}
    .cockpit-down {{ color: var(--t-red); }}
    .cockpit-flat {{ color: var(--t-text); opacity: 0.7; }}
    .cockpit-chip {{ flex: 0 0 auto; min-width: 78px; background: var(--t-card); border: 0.5px solid var(--t-border); border-radius: 10px; padding: 8px 10px; text-align: center; }}
    .cockpit-chip .t {{ font-family: var(--font-mono); font-weight: 600; font-size: 13px; display: block; }}
    .cockpit-chip .d {{ font-size: 11px; margin-top: 2px; }}
    .cockpit-chip .d.up {{ color: var(--t-green); }}
    .cockpit-chip .d.down {{ color: var(--t-red); }}
    .cockpit-chip .d.flat {{ color: var(--t-text); opacity: 0.7; }}
    .cockpit-strip {{ display:flex; gap: 10px; overflow-x: auto; padding-bottom: 6px; }}
    .cockpit-action {{ padding: 8px 12px; border-top: 0.5px solid var(--t-border); display: flex; justify-content: space-between; align-items: center; }}
    .cockpit-chip-list {{ display:flex; flex-direction: column; gap: 6px; }}
    .cockpit-chip-row {{ display: flex; align-items: center; justify-content: space-between; background: var(--t-card); border: 0.5px solid var(--t-border); border-radius: 8px; padding: 6px 10px; }}
    .cockpit-chip-row:hover {{ border-color: var(--t-blue); }}

    .form-input {{ width: 100%; font-family: var(--font-mono); font-size: 13px; padding: 7px 10px; border-radius: 8px; border: 0.5px solid var(--t-border); background: var(--t-card); color: var(--t-text); }}

    .btn {{ font-size: 13px; padding: 6px 14px; border-radius: 8px; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; border: none; font-family: var(--font-sans); }}
    .btn.pri {{ background: var(--t-blue); color: white; }}
    .btn.sec {{ background: transparent; border: 0.5px solid var(--t-border); color: var(--t-text); }}
    .btn:hover {{ filter: brightness(1.1); }}

    /* SIDEBAR NAV REFINEMENT */
    [data-testid="stSidebar"] [data-testid="stVerticalBlock"] {{ gap: 0.1rem !important; }}
    [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {{ margin: 0.25rem 0 0.05rem 0 !important; }}
    [data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {{ margin: 0 !important; line-height: 1.2 !important; }}
    [data-testid="stSidebar"] [data-testid="stButton"] {{ margin: 0 !important; }}
    [data-testid="stSidebar"] [data-testid="stButton"] > button {{
        padding: 0.2rem 0.5rem !important; min-height: 0 !important;
        font-size: 0.8rem !important; line-height: 1.3 !important;
        border-radius: 6px !important; justify-content: flex-start !important;
        text-align: left !important; border: 0.5px solid var(--t-border) !important;
    }}
    [data-testid="stSidebar"] [data-testid="stButton"] > button p {{ margin: 0 !important; text-align: left !important; }}
    [data-testid="stSidebar"] [data-testid="stButton"] > button[kind="primary"] {{
        background: var(--t-blue) !important; color: white !important;
        border-color: var(--t-blue) !important; font-weight: 600 !important;
    }}
    [data-testid="stSidebar"] hr {{ margin: 0.3rem 0 !important; }}

    /* TABS */
    [data-baseweb="tab-list"] {{ gap: 4px; background: var(--t-header); padding: 4px; border-radius: 6px; border: 0.5px solid var(--t-border); }}
    [data-baseweb="tab"] {{ background: var(--t-card) !important; color: var(--t-text) !important; font-weight: 600 !important; font-size: 0.75rem !important; padding: 8px 12px !important; border-radius: 4px !important; border: 0.5px solid var(--t-border) !important; }}
    [data-baseweb="tab"]:hover {{ background: var(--t-border) !important; color: var(--t-bright) !important; }}
    [data-baseweb="tab"][aria-selected="true"] {{ background: var(--t-blue) !important; color: white !important; border-color: var(--t-blue) !important; box-shadow: 0 2px 8px var(--t-blue)40 !important; }}
    [data-baseweb="tab-highlight"] {{ background: var(--t-blue) !important; border-radius: 4px !important; }}

    /* Individual tab colors for visual distinction */
    [data-baseweb="tab"]:nth-child(1) {{ border-left: 3px solid var(--t-cyan) !important; }}
    [data-baseweb="tab"]:nth-child(2) {{ border-left: 3px solid var(--t-blue) !important; }}
    [data-baseweb="tab"]:nth-child(3) {{ border-left: 3px solid var(--t-green) !important; }}
    [data-baseweb="tab"]:nth-child(4) {{ border-left: 3px solid var(--t-yellow) !important; }}
    [data-baseweb="tab"]:nth-child(5) {{ border-left: 3px solid var(--t-purple) !important; }}
    [data-baseweb="tab"]:nth-child(6) {{ border-left: 3px solid var(--t-red) !important; }}
    [data-baseweb="tab"]:nth-child(7) {{ border-left: 3px solid #ff8c00 !important; }}
    [data-baseweb="tab"]:nth-child(8) {{ border-left: 3px solid var(--t-cyan) !important; }}
    [data-baseweb="tab"]:nth-child(9) {{ border-left: 3px solid var(--t-blue) !important; }}
    [data-baseweb="tab"]:nth-child(10) {{ border-left: 3px solid var(--t-green) !important; }}
    [data-baseweb="tab"]:nth-child(11) {{ border-left: 3px solid var(--t-yellow) !important; }}
    [data-baseweb="tab"]:nth-child(12) {{ border-left: 3px solid var(--t-purple) !important; }}
    [data-baseweb="tab"]:nth-child(13) {{ border-left: 3px solid var(--t-red) !important; }}
    [data-baseweb="tab"]:nth-child(14) {{ border-left: 3px solid #ff8c00 !important; }}
    [data-baseweb="tab"]:nth-child(15) {{ border-left: 3px solid var(--t-cyan) !important; }}
    [data-baseweb="tab"]:nth-child(16) {{ border-left: 3px solid var(--t-blue) !important; }}
    [data-baseweb="tab"]:nth-child(17) {{ border-left: 3px solid var(--t-green) !important; }}
    [data-baseweb="tab"]:nth-child(18) {{ border-left: 3px solid var(--t-yellow) !important; }}
    [data-baseweb="tab"]:nth-child(19) {{ border-left: 3px solid var(--t-purple) !important; }}
    [data-baseweb="tab"]:nth-child(20) {{ border-left: 3px solid var(--t-cyan) !important; }}

    /* Light theme: gradient backgrounds for tabs */
    @media (prefers-color-scheme: light) {{
        [data-baseweb="tab"] {{
            background: linear-gradient(135deg, var(--t-card), var(--t-header)) !important;
        }}
        [data-baseweb="tab"][aria-selected="true"] {{
            background: var(--t-blue) !important;
        }}
    }}

    #MainMenu {{visibility:hidden;}}
    footer {{visibility:hidden;}}
    [data-testid="stHeader"] {{background:rgba(0,0,0,0);}}
    ::-webkit-scrollbar {{ width:5px; height:5px; }}
    ::-webkit-scrollbar-track {{ background:var(--t-bg); }}
    ::-webkit-scrollbar-thumb {{ background:var(--t-header); border-radius:3px; }}

    /* TICKER TAPE */
    .ticker-tape {{ overflow:hidden;white-space:nowrap;background:var(--t-header);border:0.5px solid var(--t-border);border-radius:8px;padding:8px 16px; }}
    .ticker-tape div {{ display:inline-block;animation:scroll-left 20s linear infinite; }}
    @keyframes scroll-left {{ 0% {{ transform: translateX(0); }} 100% {{ transform: translateX(-50%); }} }}
    </style>
    """


# Global instance
_theme_manager = None


