"""Deterministic priority scoring and constraint-aware study scheduler."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Iterable

from core.models import FixedCommitment, ScheduleBlock, StudentProfile, Task


PRIORITY_WEIGHTS = {
    "Urgent": 32.0,
    "High": 20.0,
    "Normal": 8.0,
    "Low": 0.0,
}

WINDOW_RANGES = {
    "Morning": (8 * 60, 12 * 60),
    "Afternoon": (12 * 60, 17 * 60 + 30),
    "Evening": (17 * 60 + 30, 22 * 60),
}


def time_to_minutes(hhmm: str) -> int:
    """Convert 'HH:MM' 24-hour string into minutes since midnight."""
    parts = hhmm.strip().split(":")
    hours = int(parts[0])
    minutes = int(parts[1])
    return hours * 60 + minutes


def minutes_to_time(total_minutes: int) -> str:
    """Convert minutes since midnight into zero-padded 'HH:MM'."""
    clamped = max(0, min(23 * 60 + 59, int(total_minutes)))
    hours, minutes = divmod(clamped, 60)
    return f"{hours:02d}:{minutes:02d}"


def subtract_busy_intervals(
    window: tuple[int, int], busy: Iterable[tuple[int, int]]
) -> list[tuple[int, int]]:
    """Return sorted free intervals inside `window` after removing `busy` spans."""
    free = [window]
    for b_start, b_end in sorted(busy):
        if b_end <= b_start:
            continue
        next_free: list[tuple[int, int]] = []
        for f_start, f_end in free:
            if b_end <= f_start or b_start >= f_end:
                next_free.append((f_start, f_end))
            else:
                if b_start > f_start:
                    next_free.append((f_start, b_start))
                if b_end < f_end:
                    next_free.append((b_end, f_end))
        free = next_free
    return [(s, e) for s, e in free if e - s >= 20]


def compute_priority_score(
    task: Task,
    reference_date: date,
    energy_mode: str = "Normal",
    focus_course: str | None = None,
    apply_low_energy_shift: bool = False,
) -> tuple[float, str]:
    """Score a task for scheduling urgency and return `(score, human_reason)`."""
    try:
        due = date.fromisoformat(task.due_date)
    except ValueError:
        due = reference_date + timedelta(days=7)

    days_left = (due - reference_date).days
    reasons: list[str] = []

    if days_left < 0:
        urgency = 125.0 + min(45.0, abs(days_left) * 15.0)
        reasons.append(f"Overdue {abs(days_left)}d")
    elif days_left == 0:
        urgency = 98.0
        reasons.append("Due today")
    elif days_left == 1:
        urgency = 78.0
        reasons.append("Due tomorrow")
    elif days_left <= 3:
        urgency = 58.0 - (days_left - 1) * 7.0
        reasons.append(f"Due in {days_left}d")
    else:
        urgency = max(12.0, 42.0 - days_left * 3.0)
        reasons.append(f"Due {due.strftime('%b %d')}")

    score = urgency + PRIORITY_WEIGHTS.get(task.priority, 8.0)
    if task.priority in ("Urgent", "High"):
        reasons.append(f"{task.priority} priority")

    if task.status == "In Progress":
        score += 12.0
        reasons.append("Resume in-progress")

    if focus_course and task.course.strip().lower() == focus_course.strip().lower():
        score += 28.0
        reasons.append(f"Focus: {task.course}")

    if apply_low_energy_shift and energy_mode == "Low":
        if task.energy == "Light":
            score += 22.0
            reasons.append("Low-energy fit")
        elif task.energy == "Medium":
            score += 8.0
        elif task.energy == "Deep" and days_left > 0:
            score -= 22.0
            reasons.append("Heavy work deferred")

    return round(score, 1), " · ".join(reasons[:3])


def _interval_matches_window(start_m: int, end_m: int, preferred_window: str) -> bool:
    """Return True if the midpoint of `[start_m, end_m]` lies in the student's peak window."""
    if preferred_window not in WINDOW_RANGES:
        return True
    w_start, w_end = WINDOW_RANGES[preferred_window]
    mid = (start_m + end_m) // 2
    return w_start <= mid <= w_end


def _pick_task_for_slot(
    candidates: list[tuple[Task, float, str]],
    remaining_map: dict[int, int],
    slot_start: int,
    slot_end: int,
    preferred_window: str,
    last_task_id: int | None,
    consecutive_same: int,
) -> tuple[Task, float, str] | None:
    """Pick the best task for a slot, factoring energy alignment and variety."""
    best_choice: tuple[float, tuple[Task, float, str]] | None = None
    in_peak = _interval_matches_window(slot_start, slot_end, preferred_window)

    for item in candidates:
        task, base_score, _ = item
        if task.id is None or remaining_map.get(task.id, 0) <= 0:
            continue

        adjusted = base_score
        if in_peak and task.energy == "Deep":
            adjusted += 9.0
        elif not in_peak and task.energy == "Light":
            adjusted += 4.0

        # Encourage healthy switching after 2 consecutive blocks of the same task
        # when there is another viable task available.
        if task.id == last_task_id and consecutive_same >= 2:
            adjusted -= 26.0

        if best_choice is None or adjusted > best_choice[0]:
            best_choice = (adjusted, item)

    return best_choice[1] if best_choice else None


def generate_schedule(
    tasks: list[Task],
    profile: StudentProfile,
    start_date: date | None = None,
    days: int = 5,
    disrupted_until: str | None = None,
    energy_mode: str = "Normal",
    daily_cap_override: int | None = None,
    focus_course: str | None = None,
) -> tuple[list[ScheduleBlock], list[str]]:
    """Build a multi-day time-blocked study schedule around fixed commitments.

    Returns `(blocks, warnings)` where `blocks` includes both fixed `Class` blocks
    and newly allocated `Study` blocks sorted chronologically per day.
    """
    anchor = start_date or date.today()
    days = max(1, min(14, int(days)))
    day_start_m = time_to_minutes(profile.day_start)
    day_end_m = time_to_minutes(profile.day_end)
    session_len = max(25, min(90, int(profile.session_length_minutes)))
    break_len = max(5, min(30, int(profile.break_minutes)))
    daily_cap = max(
        60,
        int(daily_cap_override if daily_cap_override is not None else profile.daily_study_cap_minutes),
    )

    disrupted_m: int | None = None
    if disrupted_until:
        try:
            disrupted_m = time_to_minutes(disrupted_until)
        except ValueError:
            disrupted_m = None

    active_tasks = [t for t in tasks if t.status != "Done" and t.remaining_minutes > 0 and t.id is not None]
    remaining_map: dict[int, int] = {t.id: int(t.remaining_minutes) for t in active_tasks if t.id is not None}
    total_parts_map: dict[int, int] = {
        t.id: max(1, (int(t.remaining_minutes) + session_len - 1) // session_len)
        for t in active_tasks
        if t.id is not None
    }
    used_parts_map: dict[int, int] = {t.id: 0 for t in active_tasks if t.id is not None}

    generated_blocks: list[ScheduleBlock] = []

    for offset in range(days):
        current_date = anchor + timedelta(days=offset)
        date_iso = current_date.isoformat()
        weekday = current_date.weekday()

        busy_intervals: list[tuple[int, int]] = []
        day_commitments: list[FixedCommitment] = [
            c for c in profile.fixed_commitments if c.day_of_week == weekday
        ]
        for comm in day_commitments:
            c_start = time_to_minutes(comm.start_time)
            c_end = time_to_minutes(comm.end_time)
            busy_intervals.append((c_start, c_end))
            generated_blocks.append(
                ScheduleBlock(
                    id=None,
                    block_date=date_iso,
                    start_time=comm.start_time,
                    end_time=comm.end_time,
                    title=comm.title,
                    course=comm.course,
                    block_type="Class",
                    task_id=None,
                    energy="Fixed",
                    status="Planned",
                    rationale="Recurring class commitment",
                )
            )

        effective_start = day_start_m
        if offset == 0 and disrupted_m is not None:
            effective_start = max(effective_start, disrupted_m)

        if effective_start >= day_end_m:
            continue

        free_intervals = subtract_busy_intervals((effective_start, day_end_m), busy_intervals)

        # In Low energy mode on the first day, slightly lighten the cap and favor lighter tasks
        day_cap = daily_cap
        if offset == 0 and energy_mode == "Low":
            day_cap = max(90, int(daily_cap * 0.7))

        scored_tasks = [
            (
                t,
                *compute_priority_score(
                    t,
                    reference_date=current_date,
                    energy_mode=energy_mode,
                    focus_course=focus_course,
                    apply_low_energy_shift=(offset == 0),
                ),
            )
            for t in active_tasks
            if t.id is not None and remaining_map.get(t.id, 0) > 0
        ]
        scored_tasks.sort(key=lambda item: item[1], reverse=True)

        study_used = 0
        last_task_id: int | None = None
        consecutive_same = 0

        for f_start, f_end in free_intervals:
            cursor = f_start
            while cursor + 25 <= f_end and study_used + 25 <= day_cap:
                slot_max = min(session_len, f_end - cursor, day_cap - study_used)
                chosen = _pick_task_for_slot(
                    scored_tasks,
                    remaining_map,
                    cursor,
                    cursor + slot_max,
                    profile.preferred_window,
                    last_task_id,
                    consecutive_same,
                )
                if chosen is None:
                    break

                task, _, reason = chosen
                assert task.id is not None
                rem = remaining_map[task.id]
                duration = min(slot_max, rem)
                if duration < 20:
                    duration = min(slot_max, 25)

                used_parts_map[task.id] += 1
                total_parts = total_parts_map[task.id]
                part_suffix = f" ({used_parts_map[task.id]}/{total_parts})" if total_parts > 1 else ""

                generated_blocks.append(
                    ScheduleBlock(
                        id=None,
                        block_date=date_iso,
                        start_time=minutes_to_time(cursor),
                        end_time=minutes_to_time(cursor + duration),
                        title=f"{task.title}{part_suffix}",
                        course=task.course,
                        block_type="Study",
                        task_id=task.id,
                        energy=task.energy,
                        status="Planned",
                        rationale=reason,
                    )
                )

                remaining_map[task.id] = max(0, rem - duration)
                study_used += duration
                if last_task_id == task.id:
                    consecutive_same += 1
                else:
                    last_task_id = task.id
                    consecutive_same = 1

                cursor += duration + break_len

    generated_blocks.sort(key=lambda b: (b.block_date, b.start_time, b.block_type))

    horizon_end = anchor + timedelta(days=days - 1)
    warnings: list[str] = []
    for task in active_tasks:
        if task.id is None:
            continue
        leftover = remaining_map.get(task.id, 0)
        if leftover > 0:
            try:
                due = date.fromisoformat(task.due_date)
            except ValueError:
                continue
            if due <= horizon_end:
                warnings.append(
                    f"{leftover}m of '{task.title}' ({task.course}) couldn't fit before its {due.strftime('%b %d')} deadline under the {daily_cap}m/day cap."
                )

    return generated_blocks, warnings
