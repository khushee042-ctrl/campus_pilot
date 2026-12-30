"""Reusable editorial HTML/Streamlit components for CampusPilot."""

from __future__ import annotations

import html
from datetime import date

import streamlit as st

from core.models import AgentActionLog, ScheduleBlock, Task


COURSE_PALETTE = [
    ("#2F4F6F", "#E9EFF5"),  # Slate Cobalt
    ("#2D5A43", "#E8F0EB"),  # Forest Sage
    ("#A34832", "#F8EAE6"),  # Warm Terracotta
    ("#94611C", "#FBF3E4"),  # Ochre Amber
    ("#5B4B73", "#EFEBF5"),  # Muted Plum
]


def course_colors(course: str) -> tuple[str, str]:
    """Return deterministic `(fg, bg)` editorial colors for a course code."""
    key = course.strip().upper()
    preset = {
        "CS 301": COURSE_PALETTE[0],
        "MATH 240": COURSE_PALETTE[1],
        "COGS 210": COURSE_PALETTE[2],
        "ENG 195": COURSE_PALETTE[3],
    }
    if key in preset:
        return preset[key]
    idx = sum(ord(ch) for ch in key) % len(COURSE_PALETTE)
    return COURSE_PALETTE[idx]


def format_minutes(minutes: int) -> str:
    """Format duration cleanly like '1h 30m' or '45m'."""
    mins = max(0, int(minutes))
    hours, rem = divmod(mins, 60)
    if hours and rem:
        return f"{hours}h {rem}m"
    if hours:
        return f"{hours}h"
    return f"{rem}m"


def due_badge(due_iso: str, reference_date: date, status: str) -> tuple[str, str, str]:
    """Return `(label, fg_color, bg_color)` for a task deadline."""
    if status == "Done":
        return "Completed", "#2D5A43", "#E8F0EB"
    try:
        due = date.fromisoformat(due_iso)
    except ValueError:
        return due_iso, "#635F57", "#EFECE4"

    delta = (due - reference_date).days
    if delta < 0:
        return f"Overdue {abs(delta)}d", "#A8442E", "#F8EAE6"
    if delta == 0:
        return "Due today", "#A8442E", "#F8EAE6"
    if delta == 1:
        return "Due tomorrow", "#96631B", "#FBF3E4"
    if delta <= 3:
        return f"In {delta} days", "#96631B", "#FBF3E4"
    return due.strftime("%b %d"), "#635F57", "#EFECE4"


def priority_colors(priority: str) -> tuple[str, str]:
    return {
        "Urgent": ("#A8442E", "#F8EAE6"),
        "High": ("#96631B", "#FBF3E4"),
        "Normal": ("#4B473F", "#EFECE4"),
        "Low": ("#7A746A", "#F3F0E9"),
    }.get(priority, ("#4B473F", "#EFECE4"))


def render_masthead(kicker: str, title: str, subtitle: str, engine_label: str) -> None:
    """Render the top editorial page header."""
    markup = (
        '<div class="cp-masthead">'
        '<div>'
        f'<div class="cp-kicker">{html.escape(kicker)}</div>'
        f'<h1 class="cp-h1">{html.escape(title)}</h1>'
        f'<div class="cp-subtitle">{html.escape(subtitle)}</div>'
        '</div>'
        f'<div class="cp-engine-pill">{html.escape(engine_label)}</div>'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_kpi_strip(items: list[tuple[str, str, str]]) -> None:
    """Render 4 editorial KPI cards. Each item is `(label, value, footnote)`."""
    cards = []
    for label, value, note in items:
        cards.append(
            '<div class="cp-kpi">'
            f'<div class="cp-kpi-label">{html.escape(label)}</div>'
            f'<div class="cp-kpi-value">{html.escape(value)}</div>'
            f'<div class="cp-kpi-note">{html.escape(note)}</div>'
            '</div>'
        )
    st.markdown(f'<div class="cp-kpi-grid">{"".join(cards)}</div>', unsafe_allow_html=True)


def render_section_header(title: str, meta: str = "") -> None:
    """Render a section heading with right-aligned monospace metadata."""
    st.markdown(
        '<div class="cp-section-head">'
        f'<div class="cp-section-title">{html.escape(title)}</div>'
        f'<div class="cp-section-meta">{html.escape(meta)}</div>'
        '</div>',
        unsafe_allow_html=True,
    )


def render_schedule_block_card(block: ScheduleBlock) -> None:
    """Render a single time-block card on the daily or weekly timeline."""
    fg, bg = course_colors(block.course)
    is_class = block.block_type == "Class"
    is_done = block.status == "Completed"
    is_skipped = block.status == "Skipped"

    classes = ["cp-block-card"]
    if is_class:
        classes.append("is-class")
    if is_done:
        classes.append("is-done")
    if is_skipped:
        classes.append("is-skipped")

    border_style = "" if is_class else f"border-left-color: {fg};"
    title_cls = "cp-block-title done-text" if is_done else "cp-block-title"

    if is_class:
        right_pill = '<span class="cp-pill" style="color:#635F57;background:#E5E0D5;">Class</span>'
    elif is_done:
        right_pill = '<span class="cp-pill" style="color:#2D5A43;background:#E8F0EB;">Done</span>'
    elif is_skipped:
        right_pill = '<span class="cp-pill" style="color:#938D82;background:#EFECE4;">Skipped</span>'
    else:
        right_pill = f'<span class="cp-pill" style="color:{fg};background:{bg};">{html.escape(block.energy)}</span>'

    reason_html = ""
    if block.rationale and not is_class:
        reason_html = f'<div class="cp-block-reason">{html.escape(block.rationale)}</div>'

    markup = (
        f'<div class="{" ".join(classes)}" style="{border_style}">'
        '<div class="cp-block-top">'
        f'<span class="cp-time">{html.escape(block.start_time)} – {html.escape(block.end_time)} · '
        f'<span style="color:{fg};font-weight:500;">{html.escape(block.course)}</span></span>'
        f'{right_pill}'
        '</div>'
        f'<div class="{title_cls}">{html.escape(block.title)}</div>'
        f'{reason_html}'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_task_card(
    task: Task,
    reference_date: date,
    score_reason: str = "",
) -> None:
    """Render an editorial task card with course, deadline, energy, and priority pills."""
    c_fg, c_bg = course_colors(task.course)
    d_label, d_fg, d_bg = due_badge(task.due_date, reference_date, task.status)
    p_fg, p_bg = priority_colors(task.priority)
    card_cls = "cp-task-card is-done" if task.status == "Done" else "cp-task-card"
    title_style = "text-decoration: line-through; color: #635F57;" if task.status == "Done" else ""

    notes_html = f'<div class="cp-task-notes">{html.escape(task.notes)}</div>' if task.notes else ""
    reason_span = (
        f'<span style="color:#635F57;">· {html.escape(score_reason)}</span>'
        if score_reason and task.status != "Done"
        else ""
    )

    time_text = (
        f"{format_minutes(task.remaining_minutes)} left of {format_minutes(task.estimated_minutes)}"
        if task.status != "Done"
        else f"{format_minutes(task.estimated_minutes)} completed"
    )

    markup = (
        f'<div class="{card_cls}">'
        '<div class="cp-task-header">'
        f'<div class="cp-task-title" style="{title_style}">{html.escape(task.title)}</div>'
        f'<span class="cp-pill" style="color:{d_fg};background:{d_bg};">{html.escape(d_label)}</span>'
        '</div>'
        f'{notes_html}'
        '<div class="cp-task-meta">'
        f'<span class="cp-pill" style="color:{c_fg};background:{c_bg};">{html.escape(task.course)}</span>'
        f'<span class="cp-pill" style="color:{p_fg};background:{p_bg};">{html.escape(task.priority)}</span>'
        f'<span class="cp-pill" style="color:#635F57;background:#EFECE4;">{html.escape(task.energy)}</span>'
        f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:0.74rem;">{html.escape(time_text)}</span>'
        f'{reason_span}'
        '</div>'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_agent_log_card(log: AgentActionLog) -> None:
    """Render the latest agent summary and monospace tool-execution ledger."""
    tools_html = []
    for call in log.tool_calls:
        tool_name = html.escape(str(call.get("tool", "tool")))
        args_str = ", ".join(f"{k}={v!r}" for k, v in (call.get("args") or {}).items())
        result_str = html.escape(str(call.get("result", "")))
        tools_html.append(
            '<div class="cp-ledger-item">'
            f'<div class="cp-ledger-tool">{tool_name}({html.escape(args_str)})</div>'
            f'<div class="cp-ledger-result">{result_str}</div>'
            '</div>'
        )

    ts_short = log.timestamp.replace("T", " ")[:16]
    markup = (
        '<div class="cp-panel">'
        '<div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;flex-wrap:wrap;">'
        f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:0.72rem;color:#938D82;">{html.escape(log.engine)}</span>'
        f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:0.72rem;color:#938D82;">{html.escape(ts_short)}</span>'
        '</div>'
        f'<div style="font-size:0.84rem;color:#635F57;margin-top:0.35rem;font-style:italic;">“{html.escape(log.user_prompt)}”</div>'
        f'<div style="font-size:0.9rem;color:#1B1A17;margin-top:0.45rem;line-height:1.45;">{html.escape(log.summary)}</div>'
        f'{"".join(tools_html)}'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)
