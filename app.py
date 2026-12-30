"""CampusPilot — Editorial AI Academic Planner & Adaptive Replanning Agent."""

from __future__ import annotations

import html
import os
from datetime import date, timedelta

import streamlit as st

from core import storage
from core.agent import CampusPilotAgent
from core.exporter import schedule_to_ics
from core.models import FixedCommitment, Task
from core.scheduler import compute_priority_score, generate_schedule
from ui.components import (
    course_colors,
    format_minutes,
    render_agent_log_card,
    render_kpi_strip,
    render_masthead,
    render_schedule_block_card,
    render_section_header,
    render_task_card,
)
from ui.styles import inject_editorial_styles


st.set_page_config(
    page_title="CampusPilot · Academic Planner",
    page_icon="📖",
    layout="wide",
    initial_sidebar_state="expanded",
)


DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
NAV_ITEMS = ["Today", "Tasks & Deadlines", "Week Plan", "Profile & Setup"]


def _init_session() -> None:
    storage.init_db(seed_if_empty=True)
    if "active_page" not in st.session_state:
        st.session_state.active_page = "Today"
    if "gemini_api_key" not in st.session_state:
        st.session_state.gemini_api_key = os.getenv("GEMINI_API_KEY", "")
    if "last_warnings" not in st.session_state:
        st.session_state.last_warnings = []


def _active_engine_label() -> str:
    key = (st.session_state.get("gemini_api_key") or "").strip()
    if key:
        return "Engine · Gemini Tool-Calling"
    return "Engine · Local Heuristic"


def _run_agent_prompt(prompt: str) -> None:
    agent = CampusPilotAgent(api_key=st.session_state.get("gemini_api_key"))
    with st.spinner("Updating tasks and rebuilding schedule..."):
        resp = agent.run(prompt, reference_date=date.today())
    st.session_state.last_warnings = resp.warnings
    st.rerun()


def _render_sidebar(profile, all_tasks: list[Task]) -> None:
    with st.sidebar:
        st.markdown(
            f'<div class="cp-sidebar-brand">'
            f'<div class="cp-brand-title">CampusPilot</div>'
            f'<div class="cp-brand-sub">{html.escape(profile.student_name)} · {html.escape(profile.term_name)}</div>'
            f"</div>",
            unsafe_allow_html=True,
        )

        for nav in NAV_ITEMS:
            btn_type = "primary" if st.session_state.active_page == nav else "secondary"
            if st.button(nav, key=f"nav_{nav}", type=btn_type, use_container_width=True):
                st.session_state.active_page = nav
                st.rerun()

        st.markdown('<hr class="cp-divider">', unsafe_allow_html=True)

        active = [t for t in all_tasks if t.status != "Done"]
        courses = sorted({t.course for t in active})
        st.markdown(
            '<div style="font-size:0.74rem;font-weight:600;letter-spacing:0.06em;'
            'text-transform:uppercase;color:#938D82;margin-bottom:0.45rem;">Active Workload</div>',
            unsafe_allow_html=True,
        )
        if not courses:
            st.caption("All caught up — zero active tasks.")
        else:
            for course in courses:
                c_tasks = [t for t in active if t.course == course]
                mins = sum(t.remaining_minutes for t in c_tasks)
                fg, bg = course_colors(course)
                st.markdown(
                    f'<div style="display:flex;justify-content:space-between;align-items:center;'
                    f'margin-bottom:0.35rem;font-size:0.82rem;">'
                    f'<span class="cp-pill" style="color:{fg};background:{bg};">{html.escape(course)}</span>'
                    f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:0.75rem;color:#635F57;">'
                    f"{len(c_tasks)} · {format_minutes(mins)}</span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

        st.markdown('<hr class="cp-divider">', unsafe_allow_html=True)
        if st.button("Rebuild 5-Day Schedule", use_container_width=True):
            blocks, warnings = generate_schedule(
                tasks=all_tasks, profile=profile, start_date=date.today(), days=5
            )
            storage.replace_schedule_blocks(blocks)
            st.session_state.last_warnings = warnings
            st.rerun()


def _render_today_view(profile, all_tasks: list[Task]) -> None:
    today = date.today()
    today_iso = today.isoformat()
    today_blocks = storage.list_schedule_blocks(block_date=today_iso)

    active_tasks = [t for t in all_tasks if t.status != "Done"]
    done_tasks = [t for t in all_tasks if t.status == "Done"]
    due_today_or_late = [t for t in active_tasks if t.due_date <= today_iso]

    study_blocks_today = [b for b in today_blocks if b.block_type == "Study"]
    completed_blocks_today = [b for b in study_blocks_today if b.status == "Completed"]
    planned_mins_today = sum(
        (int(b.end_time[:2]) * 60 + int(b.end_time[3:]))
        - (int(b.start_time[:2]) * 60 + int(b.start_time[3:]))
        for b in study_blocks_today
        if b.status != "Skipped"
    )

    total_tasks = len(all_tasks) or 1
    completion_pct = int(round(len(done_tasks) / total_tasks * 100))
    remaining_total = sum(t.remaining_minutes for t in active_tasks)

    if active_tasks:
        nearest = sorted(active_tasks, key=lambda t: t.due_date)[0]
        next_due_val = date.fromisoformat(nearest.due_date).strftime("%b %d")
        next_due_note = f"{nearest.course} · {nearest.title[:26]}..." if len(nearest.title) > 26 else f"{nearest.course} · {nearest.title}"
    else:
        next_due_val = "Clear"
        next_due_note = "No pending deadlines"

    render_masthead(
        kicker=f"{profile.term_name} · {today.strftime('%A')}",
        title=f"Today, {today.strftime('%B %d')}",
        subtitle=f"{profile.daily_study_cap_minutes // 60}h daily cap · Peak focus in the {profile.preferred_window.lower()}",
        engine_label=_active_engine_label(),
    )

    render_kpi_strip(
        [
            ("Active Tasks", str(len(active_tasks)), f"{len(due_today_or_late)} due today or overdue"),
            ("Planned Today", format_minutes(planned_mins_today), f"{len(completed_blocks_today)}/{len(study_blocks_today)} study blocks done"),
            ("Completion", f"{completion_pct}%", f"{format_minutes(remaining_total)} remaining backlog"),
            ("Next Deadline", next_due_val, next_due_note),
        ]
    )

    if st.session_state.last_warnings:
        for warn in st.session_state.last_warnings:
            st.warning(warn)

    left_col, right_col = st.columns([1.45, 1.0], gap="large")

    with left_col:
        render_section_header(
            "Today's Agenda",
            f"{len(today_blocks)} blocks · {profile.day_start}–{profile.day_end}",
        )
        if not today_blocks:
            st.info("No blocks scheduled for today yet. Click 'Rebuild 5-Day Schedule' to generate your timeline.")
        else:
            for block in today_blocks:
                if block.block_type == "Class":
                    render_schedule_block_card(block)
                else:
                    b_col, act_col = st.columns([4.6, 1.4], vertical_alignment="center")
                    with b_col:
                        render_schedule_block_card(block)
                    with act_col:
                        if block.status == "Planned":
                            c1, c2 = st.columns(2)
                            with c1:
                                if st.button("Done", key=f"blk_done_{block.id}", use_container_width=True):
                                    storage.update_block_status(block.id, "Completed")
                                    st.rerun()
                            with c2:
                                if st.button("Skip", key=f"blk_skip_{block.id}", use_container_width=True):
                                    storage.update_block_status(block.id, "Skipped")
                                    st.rerun()
                        else:
                            if st.button("Undo", key=f"blk_undo_{block.id}", use_container_width=True):
                                storage.update_block_status(block.id, "Planned")
                                st.rerun()

    with right_col:
        render_section_header("Adaptive Copilot", "Tool-calling replanner")

        focus_target = active_tasks[0].course if active_tasks else "CS 301"
        q1, q2, q3 = st.columns(3)
        with q1:
            if st.button("Fell behind 2h", use_container_width=True):
                _run_agent_prompt("I fell behind and lost 2 hours earlier today. Replan my day realistically.")
        with q2:
            if st.button("Low energy", use_container_width=True):
                _run_agent_prompt("I'm low energy today. Keep lighter tasks today and push heavy work to tomorrow.")
        with q3:
            if st.button(f"Focus {focus_target}", use_container_width=True):
                _run_agent_prompt(f"Prioritize {focus_target} across my upcoming blocks and rebuild the 5-day schedule.")

        with st.form("agent_command_form", clear_on_submit=True):
            user_msg = st.text_area(
                "Tell CampusPilot what changed",
                placeholder="e.g., Free after 16:30 today — finished Baddeley paper, add a 45m MATH 240 quiz due tomorrow.",
                height=82,
                label_visibility="collapsed",
            )
            submitted = st.form_submit_button("Run Agent & Replan", type="primary", use_container_width=True)
            if submitted and user_msg.strip():
                _run_agent_prompt(user_msg.strip())

        logs = storage.list_agent_logs(limit=4)
        if logs:
            render_section_header("Latest Agent Trace", f"{len(logs)} logged")
            render_agent_log_card(logs[0])
            if len(logs) > 1:
                with st.expander("Earlier replanning history"):
                    for past_log in logs[1:]:
                        render_agent_log_card(past_log)


def _render_tasks_view(profile, all_tasks: list[Task]) -> None:
    today = date.today()
    render_masthead(
        kicker="Academic Backlog",
        title="Tasks & Deadlines",
        subtitle="Ranked automatically by deadline proximity, priority, and work-in-progress continuity.",
        engine_label=_active_engine_label(),
    )

    with st.expander("+ Add New Task", expanded=False):
        with st.form("add_task_form", clear_on_submit=True):
            t_title = st.text_input("Task Title", placeholder="e.g., Graph coloring proof write-up")
            c1, c2, c3 = st.columns(3)
            with c1:
                t_course = st.text_input("Course Code", value="CS 301")
                t_due = st.date_input("Due Date", value=today + timedelta(days=2))
            with c2:
                t_mins = st.number_input("Estimated Minutes", min_value=15, max_value=480, value=60, step=15)
                t_prio = st.selectbox("Priority", ["Urgent", "High", "Normal", "Low"], index=2)
            with c3:
                t_energy = st.selectbox("Cognitive Energy", ["Deep", "Medium", "Light"], index=1)
                t_notes = st.text_input("Short Note", placeholder="Optional context or chapter")

            auto_replan = st.checkbox("Automatically rebuild schedule after adding", value=True)
            if st.form_submit_button("Save Task", type="primary"):
                if not t_title.strip():
                    st.error("Please enter a task title.")
                else:
                    storage.add_task(
                        Task(
                            id=None,
                            title=t_title.strip(),
                            course=t_course.strip().upper() or "GENERAL",
                            due_date=t_due.isoformat(),
                            estimated_minutes=int(t_mins),
                            remaining_minutes=int(t_mins),
                            energy=t_energy,
                            priority=t_prio,
                            status="Todo",
                            notes=t_notes.strip(),
                        )
                    )
                    if auto_replan:
                        updated_tasks = storage.list_tasks()
                        blocks, warnings = generate_schedule(updated_tasks, profile, start_date=today, days=5)
                        storage.replace_schedule_blocks(blocks)
                        st.session_state.last_warnings = warnings
                    st.rerun()

    f1, f2, f3 = st.columns([1.1, 1.1, 1.6])
    courses = ["All"] + sorted({t.course for t in all_tasks})
    with f1:
        status_filter = st.selectbox("Status", ["Active", "Todo", "In Progress", "Done", "All"])
    with f2:
        course_filter = st.selectbox("Course", courses)
    with f3:
        search_q = st.text_input("Search", placeholder="Filter by title or note...")

    filtered = storage.list_tasks(status_filter=status_filter, course_filter=course_filter)
    if search_q.strip():
        q = search_q.strip().lower()
        filtered = [t for t in filtered if q in t.title.lower() or q in t.notes.lower() or q in t.course.lower()]

    # Sort active tasks by priority score for transparency
    def _sort_key(task: Task):
        if task.status == "Done":
            return (1, 0.0, "")
        score, reason = compute_priority_score(task, reference_date=today)
        return (0, -score, reason)

    ranked = sorted(filtered, key=_sort_key)
    render_section_header("Task Ledger", f"{len(ranked)} item(s)")

    if not ranked:
        st.info("No tasks match the current filters.")
        return

    for task in ranked:
        _, reason = compute_priority_score(task, reference_date=today)
        card_col, ctrl_col = st.columns([4.1, 1.4], vertical_alignment="center")
        with card_col:
            render_task_card(task, reference_date=today, score_reason=reason)
        with ctrl_col:
            if task.status != "Done":
                b1, b2 = st.columns(2)
                with b1:
                    if st.button("Done", key=f"t_done_{task.id}", use_container_width=True):
                        storage.update_task_status(task.id, "Done")
                        st.rerun()
                with b2:
                    if st.button("+1d", key=f"t_def_{task.id}", use_container_width=True):
                        storage.defer_task(task.id, 1)
                        st.rerun()
                b3, b4 = st.columns(2)
                with b3:
                    next_s = "Todo" if task.status == "In Progress" else "In Progress"
                    lbl = "Pause" if task.status == "In Progress" else "Start"
                    if st.button(lbl, key=f"t_prog_{task.id}", use_container_width=True):
                        storage.update_task_status(task.id, next_s)
                        st.rerun()
                with b4:
                    if st.button("Delete", key=f"t_del_{task.id}", use_container_width=True):
                        storage.delete_task(task.id)
                        st.rerun()
            else:
                b1, b2 = st.columns(2)
                with b1:
                    if st.button("Reopen", key=f"t_reopen_{task.id}", use_container_width=True):
                        storage.update_task_status(task.id, "Todo")
                        st.rerun()
                with b2:
                    if st.button("Delete", key=f"t_del_done_{task.id}", use_container_width=True):
                        storage.delete_task(task.id)
                        st.rerun()


def _render_week_view(profile, all_tasks: list[Task]) -> None:
    today = date.today()
    all_blocks = storage.list_schedule_blocks()

    render_masthead(
        kicker="5-Day Horizon",
        title="Week Plan & Workload",
        subtitle="Time-blocked around fixed lectures with automatic recovery breaks between study sessions.",
        engine_label=_active_engine_label(),
    )

    c_btn1, c_btn2, _ = st.columns([1.2, 1.3, 2.5])
    with c_btn1:
        if st.button("Rebuild 5-Day Plan", type="primary", use_container_width=True):
            blocks, warnings = generate_schedule(all_tasks, profile, start_date=today, days=5)
            storage.replace_schedule_blocks(blocks)
            st.session_state.last_warnings = warnings
            st.rerun()
    with c_btn2:
        ics_payload = schedule_to_ics(all_blocks, calendar_name=f"CampusPilot ({profile.student_name})")
        st.download_button(
            label="Export .ics Calendar",
            data=ics_payload,
            file_name="campuspilot-study-plan.ics",
            mime="text/calendar",
            use_container_width=True,
        )

    if st.session_state.last_warnings:
        for warn in st.session_state.last_warnings:
            st.warning(warn)

    days = [today + timedelta(days=i) for i in range(5)]
    cols = st.columns(5, gap="medium")
    for idx, day_obj in enumerate(days):
        iso = day_obj.isoformat()
        day_blocks = [b for b in all_blocks if b.block_date == iso]
        study_mins = sum(
            (int(b.end_time[:2]) * 60 + int(b.end_time[3:]))
            - (int(b.start_time[:2]) * 60 + int(b.start_time[3:]))
            for b in day_blocks
            if b.block_type == "Study" and b.status != "Skipped"
        )
        with cols[idx]:
            label = "Today" if idx == 0 else day_obj.strftime("%a")
            render_section_header(f"{label} · {day_obj.strftime('%b %d')}", format_minutes(study_mins))
            if not day_blocks:
                st.caption("No blocks planned.")
            else:
                for block in day_blocks:
                    render_schedule_block_card(block)

    st.markdown('<hr class="cp-divider">', unsafe_allow_html=True)
    render_section_header("Workload by Course", "Completed vs remaining estimated minutes")

    courses = sorted({t.course for t in all_tasks})
    if not courses:
        st.caption("No course tasks recorded yet.")
        return

    w_cols = st.columns(min(4, len(courses)), gap="medium")
    for idx, course in enumerate(courses):
        c_tasks = [t for t in all_tasks if t.course == course]
        total_est = sum(t.estimated_minutes for t in c_tasks) or 1
        rem_mins = sum(t.remaining_minutes for t in c_tasks if t.status != "Done")
        done_mins = max(0, total_est - rem_mins)
        pct = int(round(done_mins / total_est * 100))
        fg, bg = course_colors(course)
        with w_cols[idx % len(w_cols)]:
            st.markdown(
                f'<div class="cp-panel">'
                f'<div style="display:flex;justify-content:space-between;align-items:center;">'
                f'<span class="cp-pill" style="color:{fg};background:{bg};">{html.escape(course)}</span>'
                f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:0.75rem;color:#635F57;">{pct}%</span>'
                f"</div>"
                f'<div class="cp-bar-track"><div class="cp-bar-fill" style="width:{pct}%;background:{fg};"></div></div>'
                f'<div style="font-size:0.78rem;color:#635F57;margin-top:0.4rem;">'
                f"{format_minutes(done_mins)} done · {format_minutes(rem_mins)} left"
                f"</div></div>",
                unsafe_allow_html=True,
            )


def _render_profile_view(profile, all_tasks: list[Task]) -> None:
    render_masthead(
        kicker="Workspace Configuration",
        title="Profile & Constraints",
        subtitle="Tune your study capacity, weekly class schedule, and optional Gemini API key.",
        engine_label=_active_engine_label(),
    )

    left_col, right_col = st.columns([1.15, 1.0], gap="large")

    with left_col:
        render_section_header("Study Preferences", "Used by the scheduler & replanner")
        with st.form("profile_form"):
            p_name = st.text_input("Student Name", value=profile.student_name)
            p_term = st.text_input("Term / Week Label", value=profile.term_name)
            c1, c2 = st.columns(2)
            with c1:
                p_cap = st.number_input("Daily Study Cap (minutes)", 60, 600, int(profile.daily_study_cap_minutes), step=30)
                p_sess = st.number_input("Focus Block Length (minutes)", 25, 90, int(profile.session_length_minutes), step=5)
                p_start = st.text_input("Earliest Study Time (HH:MM)", value=profile.day_start)
            with c2:
                windows = ["Morning", "Afternoon", "Evening", "Balanced"]
                p_win = st.selectbox("Peak Focus Window", windows, index=windows.index(profile.preferred_window) if profile.preferred_window in windows else 1)
                p_break = st.number_input("Break Between Blocks (minutes)", 5, 30, int(profile.break_minutes), step=5)
                p_end = st.text_input("Latest Study Time (HH:MM)", value=profile.day_end)

            if st.form_submit_button("Save Preferences & Replan", type="primary"):
                profile.student_name = p_name.strip() or "Student"
                profile.term_name = p_term.strip() or "Current Term"
                profile.daily_study_cap_minutes = int(p_cap)
                profile.session_length_minutes = int(p_sess)
                profile.break_minutes = int(p_break)
                profile.preferred_window = p_win
                profile.day_start = p_start.strip() or "08:30"
                profile.day_end = p_end.strip() or "21:30"
                storage.save_profile(profile)
                blocks, warnings = generate_schedule(all_tasks, profile, start_date=date.today(), days=5)
                storage.replace_schedule_blocks(blocks)
                st.session_state.last_warnings = warnings
                st.success("Preferences saved and 5-day plan updated.")
                st.rerun()

        render_section_header("AI Agent Connection", "Session-only key or .env")
        api_input = st.text_input(
            "Google Gemini API Key (optional)",
            value=st.session_state.get("gemini_api_key", ""),
            type="password",
            help="Leave blank to use CampusPilot's built-in deterministic heuristic engine.",
        )
        if api_input != st.session_state.get("gemini_api_key", ""):
            st.session_state.gemini_api_key = api_input.strip()
            st.rerun()

        st.markdown('<hr class="cp-divider">', unsafe_allow_html=True)
        if st.button("Reset Workspace to Demo Semester", use_container_width=True):
            storage.seed_demo_semester()
            st.session_state.last_warnings = []
            st.success("Demo semester data restored.")
            st.rerun()

    with right_col:
        render_section_header("Recurring Classes", f"{len(profile.fixed_commitments)} weekly slots")
        with st.form("add_class_form", clear_on_submit=True):
            cc1, cc2 = st.columns(2)
            with cc1:
                c_day = st.selectbox("Weekday", list(range(7)), format_func=lambda i: DAY_NAMES[i])
                c_title = st.text_input("Class / Lab Title", placeholder="e.g., CS 301 Lab")
            with cc2:
                c_course = st.text_input("Course", value="CS 301")
                t1, t2 = st.columns(2)
                with t1:
                    c_start = st.text_input("Start", value="11:00")
                with t2:
                    c_end = st.text_input("End", value="12:15")
            if st.form_submit_button("Add Fixed Commitment"):
                if c_title.strip():
                    profile.fixed_commitments.append(
                        FixedCommitment(
                            day_of_week=int(c_day),
                            start_time=c_start.strip(),
                            end_time=c_end.strip(),
                            title=c_title.strip(),
                            course=c_course.strip().upper() or "CAMPUS",
                        )
                    )
                    storage.save_profile(profile)
                    blocks, _ = generate_schedule(all_tasks, profile, start_date=date.today(), days=5)
                    storage.replace_schedule_blocks(blocks)
                    st.rerun()

        for idx, comm in enumerate(sorted(profile.fixed_commitments, key=lambda c: (c.day_of_week, c.start_time))):
            r1, r2 = st.columns([4.2, 1.0], vertical_alignment="center")
            fg, bg = course_colors(comm.course)
            with r1:
                st.markdown(
                    f'<div class="cp-task-card" style="padding:0.6rem 0.85rem;">'
                    f'<span class="cp-time">{DAY_NAMES[comm.day_of_week][:3]} {html.escape(comm.start_time)}–{html.escape(comm.end_time)}</span> · '
                    f'<span class="cp-pill" style="color:{fg};background:{bg};">{html.escape(comm.course)}</span> '
                    f'<span style="font-size:0.86rem;font-weight:500;margin-left:0.35rem;">{html.escape(comm.title)}</span>'
                    f"</div>",
                    unsafe_allow_html=True,
                )
            with r2:
                if st.button("Remove", key=f"rm_comm_{idx}_{comm.day_of_week}_{comm.start_time}", use_container_width=True):
                    profile.fixed_commitments.remove(comm)
                    storage.save_profile(profile)
                    blocks, _ = generate_schedule(all_tasks, profile, start_date=date.today(), days=5)
                    storage.replace_schedule_blocks(blocks)
                    st.rerun()


def main() -> None:
    _init_session()
    inject_editorial_styles()
    profile = storage.get_profile()
    all_tasks = storage.list_tasks()

    _render_sidebar(profile, all_tasks)

    page = st.session_state.active_page
    if page == "Today":
        _render_today_view(profile, all_tasks)
    elif page == "Tasks & Deadlines":
        _render_tasks_view(profile, all_tasks)
    elif page == "Week Plan":
        _render_week_view(profile, all_tasks)
    elif page == "Profile & Setup":
        _render_profile_view(profile, all_tasks)


if __name__ == "__main__":
    main()
