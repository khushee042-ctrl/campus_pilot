"""Editorial Paper & Ink CSS design system for CampusPilot."""

from __future__ import annotations

import streamlit as st


EDITORIAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,500;0,6..72,600;1,6..72,400&family=Plus+Jakarta+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

:root {
    --bg-canvas: #F7F4EE;
    --bg-surface: #FFFEFA;
    --bg-inset: #EFECE4;
    --border-hairline: #E2DDD3;
    --border-strong: #CEC7B9;
    --ink-primary: #1B1A17;
    --ink-secondary: #635F57;
    --ink-muted: #938D82;
    --accent-sage: #2D5A43;
    --accent-sage-soft: #E8F0EB;
    --accent-terracotta: #A8442E;
    --accent-terracotta-soft: #F8EAE6;
    --accent-amber: #96631B;
    --accent-amber-soft: #FBF3E4;
    --accent-slate: #315270;
    --accent-slate-soft: #E9EFF5;
}

html, body, .stApp {
    background-color: var(--bg-canvas);
    color: var(--ink-primary);
    font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}

/* Remove default Streamlit prototype clutter */
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"] {
    visibility: hidden;
    height: 0;
}

.block-container {
    padding-top: 2rem;
    padding-bottom: 3.5rem;
    max-width: 1120px;
}

/* Sidebar styling */
[data-testid="stSidebar"] {
    background-color: var(--bg-inset);
    border-right: 1px solid var(--border-hairline);
}

[data-testid="stSidebar"] .block-container {
    padding-top: 1.6rem;
}

/* Editorial typography */
h1, h2, h3, .editorial-title {
    font-family: 'Newsreader', Georgia, serif !important;
    color: var(--ink-primary) !important;
    letter-spacing: -0.02em;
    font-weight: 500 !important;
}

.cp-masthead {
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    border-bottom: 1px solid var(--border-hairline);
    padding-bottom: 0.9rem;
    margin-bottom: 1.35rem;
    gap: 1rem;
    flex-wrap: wrap;
}

.cp-kicker {
    font-family: 'JetBrains Mono', ui-monospace, monospace;
    font-size: 0.72rem;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--ink-muted);
    margin-bottom: 0.25rem;
}

.cp-h1 {
    font-family: 'Newsreader', Georgia, serif;
    font-size: 2.15rem;
    line-height: 1.12;
    font-weight: 500;
    color: var(--ink-primary);
    margin: 0;
}

.cp-subtitle {
    font-size: 0.92rem;
    color: var(--ink-secondary);
    margin-top: 0.28rem;
}

.cp-engine-pill {
    font-family: 'JetBrains Mono', ui-monospace, monospace;
    font-size: 0.72rem;
    padding: 0.32rem 0.65rem;
    border-radius: 999px;
    background: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    color: var(--ink-secondary);
    white-space: nowrap;
}

/* Metric cards */
.cp-kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.8rem;
    margin-bottom: 1.4rem;
}

@media (max-width: 820px) {
    .cp-kpi-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
}

.cp-kpi {
    background: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    border-radius: 10px;
    padding: 0.9rem 1.05rem;
}

.cp-kpi-label {
    font-size: 0.75rem;
    color: var(--ink-muted);
    text-transform: uppercase;
    letter-spacing: 0.06em;
    font-weight: 600;
}

.cp-kpi-value {
    font-family: 'Newsreader', Georgia, serif;
    font-size: 1.65rem;
    font-weight: 500;
    color: var(--ink-primary);
    line-height: 1.2;
    margin-top: 0.22rem;
    font-variant-numeric: tabular-nums;
}

.cp-kpi-note {
    font-size: 0.78rem;
    color: var(--ink-secondary);
    margin-top: 0.2rem;
}

/* Section headers */
.cp-section-head {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin: 0.25rem 0 0.75rem 0;
}

.cp-section-title {
    font-family: 'Newsreader', Georgia, serif;
    font-size: 1.28rem;
    font-weight: 500;
    color: var(--ink-primary);
}

.cp-section-meta {
    font-family: 'JetBrains Mono', ui-monospace, monospace;
    font-size: 0.74rem;
    color: var(--ink-muted);
}

/* Timeline blocks */
.cp-block-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    border-left: 3px solid var(--accent-sage);
    border-radius: 9px;
    padding: 0.78rem 0.95rem;
    margin-bottom: 0.45rem;
    transition: border-color 0.15s ease;
}

.cp-block-card.is-class {
    background: #F2EFE8;
    border-left-color: #938D82;
    border-style: dashed;
    border-left-style: solid;
}

.cp-block-card.is-done {
    opacity: 0.62;
    background: #F4F2EC;
}

.cp-block-card.is-skipped {
    opacity: 0.48;
}

.cp-block-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.6rem;
    flex-wrap: wrap;
}

.cp-time {
    font-family: 'JetBrains Mono', ui-monospace, monospace;
    font-size: 0.78rem;
    color: var(--ink-secondary);
    font-variant-numeric: tabular-nums;
}

.cp-block-title {
    font-size: 0.95rem;
    font-weight: 600;
    color: var(--ink-primary);
    margin-top: 0.24rem;
    line-height: 1.35;
}

.cp-block-title.done-text {
    text-decoration: line-through;
    color: var(--ink-secondary);
}

.cp-block-reason {
    font-size: 0.79rem;
    color: var(--ink-secondary);
    margin-top: 0.2rem;
}

/* Pills */
.cp-pill {
    display: inline-block;
    font-family: 'JetBrains Mono', ui-monospace, monospace;
    font-size: 0.69rem;
    font-weight: 500;
    padding: 0.14rem 0.5rem;
    border-radius: 5px;
    letter-spacing: 0.02em;
}

/* Task row cards */
.cp-task-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    border-radius: 10px;
    padding: 0.85rem 1rem;
    margin-bottom: 0.45rem;
}

.cp-task-card.is-done {
    opacity: 0.58;
    background: #F3F0E9;
}

.cp-task-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 0.75rem;
    flex-wrap: wrap;
}

.cp-task-title {
    font-size: 0.97rem;
    font-weight: 600;
    color: var(--ink-primary);
    line-height: 1.35;
}

.cp-task-notes {
    font-size: 0.82rem;
    color: var(--ink-secondary);
    margin-top: 0.3rem;
}

.cp-task-meta {
    display: flex;
    gap: 0.45rem;
    flex-wrap: wrap;
    align-items: center;
    margin-top: 0.45rem;
    font-size: 0.76rem;
    color: var(--ink-secondary);
}

/* Copilot panel & tool ledger */
.cp-panel {
    background: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    border-radius: 11px;
    padding: 1rem 1.1rem;
    margin-bottom: 1rem;
}

.cp-ledger-item {
    background: var(--bg-canvas);
    border: 1px solid var(--border-hairline);
    border-radius: 7px;
    padding: 0.55rem 0.75rem;
    margin-top: 0.45rem;
    font-size: 0.8rem;
}

.cp-ledger-tool {
    font-family: 'JetBrains Mono', ui-monospace, monospace;
    font-size: 0.74rem;
    font-weight: 500;
    color: var(--accent-sage);
}

.cp-ledger-result {
    color: var(--ink-secondary);
    margin-top: 0.18rem;
    font-size: 0.78rem;
}

/* Course progress bar */
.cp-bar-track {
    width: 100%;
    height: 7px;
    background: var(--bg-inset);
    border-radius: 999px;
    overflow: hidden;
    margin-top: 0.3rem;
}

.cp-bar-fill {
    height: 100%;
    border-radius: 999px;
}

/* Streamlit button refinement */
.stButton > button {
    border-radius: 8px;
    border: 1px solid var(--border-strong);
    background-color: var(--bg-surface);
    color: var(--ink-primary);
    font-weight: 500;
    font-size: 0.84rem;
    padding: 0.38rem 0.78rem;
    transition: all 0.12s ease;
}

.stButton > button:hover {
    border-color: var(--ink-primary);
    background-color: #F2EFE7;
    color: var(--ink-primary);
}

.stButton > button[kind="primary"] {
    background-color: var(--accent-sage);
    border-color: var(--accent-sage);
    color: #FFFEFA;
}

.stButton > button[kind="primary"]:hover {
    background-color: #244936;
    border-color: #244936;
    color: #FFFEFA;
}

/* Sidebar nav buttons */
[data-testid="stSidebar"] .stButton > button {
    width: 100%;
    justify-content: flex-start;
    text-align: left;
    border: 1px solid transparent;
    background: transparent;
    padding: 0.48rem 0.75rem;
    font-size: 0.88rem;
}

[data-testid="stSidebar"] .stButton > button:hover {
    background: rgba(27, 26, 23, 0.05);
    border-color: transparent;
}

[data-testid="stSidebar"] .stButton > button[kind="primary"] {
    background: var(--bg-surface);
    color: var(--ink-primary);
    border: 1px solid var(--border-hairline);
    box-shadow: 0 1px 2px rgba(27, 26, 23, 0.04);
    font-weight: 600;
}

/* Inputs */
div[data-baseweb="input"] > div,
div[data-baseweb="textarea"] > div,
div[data-baseweb="select"] > div {
    background-color: var(--bg-surface) !important;
    border-color: var(--border-hairline) !important;
    border-radius: 8px !important;
}

.cp-sidebar-brand {
    padding-bottom: 0.85rem;
    border-bottom: 1px solid var(--border-hairline);
    margin-bottom: 0.9rem;
}

.cp-brand-title {
    font-family: 'Newsreader', Georgia, serif;
    font-size: 1.42rem;
    font-weight: 600;
    color: var(--ink-primary);
    line-height: 1.1;
}

.cp-brand-sub {
    font-family: 'JetBrains Mono', ui-monospace, monospace;
    font-size: 0.72rem;
    color: var(--ink-muted);
    margin-top: 0.25rem;
}

.cp-divider {
    border: 0;
    border-top: 1px solid var(--border-hairline);
    margin: 0.85rem 0;
}
</style>
"""


def inject_editorial_styles() -> None:
    """Inject the Paper & Ink design system into the Streamlit page."""
    st.markdown(EDITORIAL_CSS, unsafe_allow_html=True)
