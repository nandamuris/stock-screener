"""
Tab Resize CSS/JS for Streamlit tabs
Inject via: from tab_resize import inject_tab_resize; inject_tab_resize()
"""

TAB_RESIZE_CSS = """
<style>
/* ============================================================
   RESIZABLE ST.TABS
   ============================================================ */

[data-baseweb="tab-list"] {
    display: flex !important;
    gap: 4px !important;
    min-width: 100%;
    overflow-x: auto;
    padding: 4px 0;
}

[data-baseweb="tab"] {
    flex: 0 0 auto !important;
    min-width: 120px !important;
    max-width: 300px !important;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    transition: width 0.15s ease, min-width 0.15s ease;
    position: relative;
}

[data-baseweb="tab"]:hover { z-index: 10; }

[data-baseweb="tab"][aria-selected="true"] { min-width: 140px !important; }

[data-baseweb="tab"]::after {
    content: '';
    position: absolute;
    right: 0; top: 0; bottom: 0;
    width: 6px;
    cursor: col-resize;
    background: transparent;
    opacity: 0;
    transition: opacity 0.15s ease, background 0.15s ease;
}

[data-baseweb="tab"]:hover::after {
    opacity: 1;
    background: linear-gradient(90deg, transparent 0%, var(--t-blue, #3b82f6) 100%);
}

[data-baseweb="tab"]::after:hover { background: var(--t-blue, #3b82f6); }

[data-baseweb="tab"].resizing::after,
[data-baseweb="tab"]:active::after {
    opacity: 1;
    background: var(--t-blue, #3b82f6);
}

[data-baseweb="tab-panel"] {
    animation: fadeIn 0.15s ease;
}

@keyframes fadeIn {
    from { opacity: 0; transform: translateY(4px); }
    to { opacity: 1; transform: translateY(0); }
}

[data-baseweb="tab-list"].wide-tabs [data-baseweb="tab"] {
    min-width: 200px !important; max-width: 400px !important;
}

[data-baseweb="tab-list"].compact-tabs [data-baseweb="tab"] {
    min-width: 80px !important; max-width: 150px !important;
    padding: 6px 8px !important; font-size: 11px !important;
}

[data-baseweb="tab-list"]::-webkit-scrollbar { height: 6px; }
[data-baseweb="tab-list"]::-webkit-scrollbar-track {
    background: var(--t-border, #333); border-radius: 3px;
}
[data-baseweb="tab-list"]::-webkit-scrollbar-thumb {
    background: var(--t-header, #444); border-radius: 3px;
}
[data-baseweb="tab-list"]::-webkit-scrollbar-thumb:hover {
    background: var(--t-blue, #3b82f6);
}
</style>

<script>
(function() {
    let isResizing = false, startX = 0, startWidth = 0, currentTab = null;
    
    function initTabResize() {
        const tabList = document.querySelector('[data-baseweb="tab-list"]');
        if (!tabList) { setTimeout(initTabResize, 100); return; }
        
        const tabs = tabList.querySelectorAll('[data-baseweb="tab"]');
        tabs.forEach(tab => {
            if (!tab.querySelector('.tab-resize-handle')) {
                const handle = document.createElement('div');
                handle.className = 'tab-resize-handle';
                handle.style.cssText = `position:absolute;right:0;top:0;bottom:0;width:6px;cursor:col-resize;opacity:0;transition:opacity 0.15s;background:transparent;`;
                tab.style.position = 'relative';
                tab.appendChild(handle);
                handle.addEventListener('mousedown', startResize);
                tab.addEventListener('mouseenter', () => handle.style.opacity = '0.5');
                tab.addEventListener('mouseleave', () => handle.style.opacity = '0');
            }
        });
    }
    
    function startResize(e) {
        e.preventDefault(); e.stopPropagation();
        isResizing = true;
        currentTab = e.target.closest('[data-baseweb="tab"]');
        startX = e.clientX;
        startWidth = currentTab.offsetWidth;
        currentTab.classList.add('resizing');
        document.body.style.cursor = 'col-resize';
        document.body.style.userSelect = 'none';
        document.addEventListener('mousemove', doResize);
        document.addEventListener('mouseup', stopResize);
    }
    
    function doResize(e) {
        if (!isResizing || !currentTab) return;
        const deltaX = e.clientX - startX;
        const newWidth = Math.max(80, Math.min(400, startWidth + deltaX));
        currentTab.style.minWidth = newWidth + 'px';
        currentTab.style.maxWidth = newWidth + 'px';
        currentTab.style.width = newWidth + 'px';
        currentTab.style.flex = '0 0 ' + newWidth + 'px';
    }
    
    function stopResize() {
        if (!isResizing) return;
        isResizing = false;
        if (currentTab) currentTab.classList.remove('resizing');
        currentTab = null;
        document.body.style.cursor = '';
        document.body.style.userSelect = '';
        document.removeEventListener('mousemove', doResize);
        document.removeEventListener('mouseup', stopResize);
    }
    
    window.setTabWidthMode = function(mode) {
        const tabList = document.querySelector('[data-baseweb="tab-list"]');
        if (!tabList) return;
        tabList.classList.remove('wide-tabs', 'compact-tabs');
        if (mode === 'wide') tabList.classList.add('wide-tabs');
        if (mode === 'compact') tabList.classList.add('compact-tabs');
        if (mode === 'default') tabList.classList.remove('wide-tabs', 'compact-tabs');
    };
    
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initTabResize);
    } else { initTabResize(); }
    
    const observer = new MutationObserver((mutations) => {
        for (const m of mutations) {
            if (m.type === 'childList') {
                for (const node of m.addedNodes) {
                    if (node.nodeType === 1 && node.querySelector('[data-baseweb="tab-list"]')) {
                        setTimeout(initTabResize, 50); break;
                    }
                }
            }
        }
    });
    observer.observe(document.body, { childList: true, subtree: true });
    window.initTabResize = initTabResize;
})();
</script>
"""

def inject_tab_resize():
    """Inject tab resize CSS/JS into Streamlit app"""
    import streamlit as st
    st.markdown(TAB_RESIZE_CSS, unsafe_allow_html=True)
