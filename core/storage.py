"""Persistence for CampusPilot: Supabase (Postgres) when configured, else SQLite.

Every row is scoped by ``user_id`` — an anonymous per-browser UUID sent by the
frontend as the ``X-CampusPilot-User`` header — so one student's plan never
shows up for another student. When SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY
are set (and no explicit db_path is passed), reads/writes go to Supabase via
core.supabase_backend; otherwise local SQLite is used, so the demo, local dev
and tests keep working with zero setup. If Supabase is unreachable the call
falls back to SQLite (still user-scoped) instead of breaking the demo.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

from core.models import (
    AgentActionLog,
    FixedCommitment,
    ScheduleBlock,
    StudentProfile,
    Task,
)
from core import supabase_backend
from core.scheduler import generate_schedule


DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "campuspilot.db"
DEFAULT_USER_ID = "local"


def _use_supabase(db_path: Path | str | None) -> bool:
    """Supabase only for the live app (no explicit db_path); tests stay on SQLite."""
    return db_path is None and supabase_backend.is_configured()


@contextmanager
def get_connection(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection with transaction handling and guaranteed close."""
    target = Path(db_path) if db_path else DEFAULT_DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str | None = None, seed_if_empty: bool = True) -> Path:
    """Create database tables and optionally populate realistic initial semester data."""
    target = Path(db_path) if db_path else DEFAULT_DB_PATH
    with get_connection(target) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL DEFAULT 'local',
                title TEXT NOT NULL,
                course TEXT NOT NULL,
                due_date TEXT NOT NULL,
                estimated_minutes INTEGER NOT NULL,
                remaining_minutes INTEGER NOT NULL,
                energy TEXT NOT NULL DEFAULT 'Medium',
                priority TEXT NOT NULL DEFAULT 'Normal',
                status TEXT NOT NULL DEFAULT 'Todo',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                completed_at TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS schedule_blocks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL DEFAULT 'local',
                block_date TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                title TEXT NOT NULL,
                course TEXT NOT NULL,
                block_type TEXT NOT NULL,
                task_id INTEGER,
                energy TEXT NOT NULL DEFAULT 'Medium',
                status TEXT NOT NULL DEFAULT 'Planned',
                rationale TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS profile (
                user_id TEXT PRIMARY KEY,
                student_name TEXT NOT NULL,
                term_name TEXT NOT NULL,
                daily_study_cap_minutes INTEGER NOT NULL,
                session_length_minutes INTEGER NOT NULL,
                break_minutes INTEGER NOT NULL,
                preferred_window TEXT NOT NULL,
                day_start TEXT NOT NULL,
                day_end TEXT NOT NULL,
                fixed_commitments_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS agent_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL DEFAULT 'local',
                timestamp TEXT NOT NULL,
                engine TEXT NOT NULL,
                user_prompt TEXT NOT NULL,
                summary TEXT NOT NULL,
                tool_calls_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

        _migrate_user_columns(conn)

        if seed_if_empty:
            task_count = conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE user_id = ?", (DEFAULT_USER_ID,)
            ).fetchone()[0]
            profile_count = conn.execute(
                "SELECT COUNT(*) FROM profile WHERE user_id = ?", (DEFAULT_USER_ID,)
            ).fetchone()[0]
            if task_count == 0 and profile_count == 0:
                seed_demo_semester(db_path=target)

    return target


def _migrate_user_columns(conn: sqlite3.Connection) -> None:
    """Upgrade pre-user_id databases in place; old rows belong to 'local'."""
    for table in ("tasks", "schedule_blocks", "agent_logs"):
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
        if cols and "user_id" not in cols:
            conn.execute(
                f"ALTER TABLE {table} ADD COLUMN user_id TEXT NOT NULL DEFAULT 'local'"
            )
    cols = [r[1] for r in conn.execute("PRAGMA table_info(profile)")]
    if cols and "user_id" not in cols:
        conn.executescript(
            """
            CREATE TABLE profile_new (
                user_id TEXT PRIMARY KEY,
                student_name TEXT NOT NULL,
                term_name TEXT NOT NULL,
                daily_study_cap_minutes INTEGER NOT NULL,
                session_length_minutes INTEGER NOT NULL,
                break_minutes INTEGER NOT NULL,
                preferred_window TEXT NOT NULL,
                day_start TEXT NOT NULL,
                day_end TEXT NOT NULL,
                fixed_commitments_json TEXT NOT NULL
            );
            INSERT INTO profile_new SELECT 'local', student_name, term_name,
                daily_study_cap_minutes, session_length_minutes, break_minutes,
                preferred_window, day_start, day_end, fixed_commitments_json
            FROM profile;
            DROP TABLE profile;
            ALTER TABLE profile_new RENAME TO profile;
            """
        )


def default_profile() -> StudentProfile:
    """Return a clean undergraduate student profile with one core class per weekday."""
    return StudentProfile(
        student_name="Maya Lin",
        term_name="Week 9 · Fall Term",
        daily_study_cap_minutes=180,
        session_length_minutes=50,
        break_minutes=20,
        preferred_window="Afternoon",
        day_start="09:00",
        day_end="19:30",
        fixed_commitments=[
            FixedCommitment(0, "10:00", "11:15", "CS 301 Lecture", "CS 301"),
            FixedCommitment(1, "10:30", "11:45", "MATH 240 Lecture", "MATH 240"),
            FixedCommitment(2, "13:30", "14:45", "COGS 210 Seminar", "COGS 210"),
            FixedCommitment(3, "14:00", "15:15", "CS 301 Lab", "CS 301"),
            FixedCommitment(4, "11:00", "12:00", "ENG 195 Workshop", "ENG 195"),
        ],
    )


def seed_demo_semester(
    db_path: Path | str | None = None,
    reference_date: date | None = None,
    user_id: str = DEFAULT_USER_ID,
) -> None:
    """Reset one user's workspace to a clean, easy-to-demo student semester."""
    today = reference_date or date.today()
    now_iso = datetime.now().isoformat(timespec="seconds")
    profile = default_profile()

    sample_tasks = [
        Task(
            id=None,
            title="Read Chapter 4 Summary",
            course="COGS 210",
            due_date=today.isoformat(),
            estimated_minutes=45,
            remaining_minutes=45,
            energy="Medium",
            priority="Urgent",
            status="Todo",
            notes="Quick 1-page reading before seminar.",
            created_at=now_iso,
        ),
        Task(
            id=None,
            title="Graph Shortest-Path Lab",
            course="CS 301",
            due_date=(today + timedelta(days=1)).isoformat(),
            estimated_minutes=90,
            remaining_minutes=50,
            energy="Deep",
            priority="High",
            status="In Progress",
            notes="Finish Dijkstra test case.",
            created_at=now_iso,
        ),
        Task(
            id=None,
            title="Linear Algebra Sheet 6",
            course="MATH 240",
            due_date=(today + timedelta(days=2)).isoformat(),
            estimated_minutes=60,
            remaining_minutes=60,
            energy="Deep",
            priority="High",
            status="Todo",
            notes="Solve problems 1 to 4.",
            created_at=now_iso,
        ),
        Task(
            id=None,
            title="API Spec Peer Review",
            course="ENG 195",
            due_date=(today + timedelta(days=3)).isoformat(),
            estimated_minutes=40,
            remaining_minutes=40,
            energy="Light",
            priority="Normal",
            status="Todo",
            notes="Leave comments on partner's draft.",
            created_at=now_iso,
        ),
        Task(
            id=None,
            title="Matrix Worksheet",
            course="MATH 240",
            due_date=(today - timedelta(days=1)).isoformat(),
            estimated_minutes=45,
            remaining_minutes=0,
            energy="Medium",
            priority="Normal",
            status="Done",
            notes="Submitted on Canvas.",
            created_at=now_iso,
            completed_at=now_iso,
        ),
    ]

    if _use_supabase(db_path):
        try:
            supabase_backend.clear_user_data(user_id)
            supabase_backend.save_profile(profile, user_id)
            for task in sample_tasks:
                supabase_backend.add_task(task, user_id)
            tasks = supabase_backend.list_tasks(user_id)
            blocks, _ = generate_schedule(tasks, profile, start_date=today, days=5)
            supabase_backend.replace_schedule_blocks(blocks, user_id)
            supabase_backend.log_agent_action(
                engine="Local Heuristic (Initial Build)",
                user_prompt="Build initial 5-day study plan around Fall Week 9 classes.",
                summary=(
                    "Scheduled urgent COGS 210 memo today and split CS 301 benchmark & MATH 240 "
                    "problem set into 50-minute focus blocks around your lectures."
                ),
                tool_calls=[
                    {
                        "tool": "replan_schedule",
                        "args": {"days": 5, "energy_mode": "Normal"},
                        "result": f"Created {len([b for b in blocks if b.block_type == 'Study'])} study blocks.",
                    }
                ],
                user_id=user_id,
            )
            return
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase seed failed, using SQLite: {exc}")

    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM schedule_blocks WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM tasks WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM profile WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM agent_logs WHERE user_id = ?", (user_id,))

        save_profile_with_conn(conn, profile, user_id)
        for task in sample_tasks:
            insert_task_with_conn(conn, task, user_id)

    tasks = list_tasks(db_path=db_path, user_id=user_id)
    blocks, _ = generate_schedule(tasks, profile, start_date=today, days=5)
    replace_schedule_blocks(blocks, db_path=db_path, user_id=user_id)

    log_agent_action(
        engine="Local Heuristic (Initial Build)",
        user_prompt="Build initial 5-day study plan around Fall Week 9 classes.",
        summary=(
            "Scheduled urgent COGS 210 memo today and split CS 301 benchmark & MATH 240 "
            "problem set into 50-minute focus blocks around your lectures."
        ),
        tool_calls=[
            {
                "tool": "replan_schedule",
                "args": {"days": 5, "energy_mode": "Normal"},
                "result": f"Created {len([b for b in blocks if b.block_type == 'Study'])} study blocks.",
            }
        ],
        db_path=db_path,
        user_id=user_id,
    )


def ensure_user_seeded(
    user_id: str = DEFAULT_USER_ID, db_path: Path | str | None = None
) -> None:
    """First visit from a browser: give that user their own demo semester."""
    if _use_supabase(db_path):
        try:
            if supabase_backend.has_user_data(user_id):
                return
            seed_demo_semester(db_path=db_path, user_id=user_id)
            return
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase check failed, using SQLite: {exc}")
    init_db(db_path=db_path, seed_if_empty=False)
    with get_connection(db_path) as conn:
        exists = conn.execute(
            "SELECT COUNT(*) FROM profile WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
    if not exists:
        seed_demo_semester(db_path=db_path, user_id=user_id)


def _row_to_task(row: sqlite3.Row) -> Task:
    return Task(
        id=row["id"],
        title=row["title"],
        course=row["course"],
        due_date=row["due_date"],
        estimated_minutes=row["estimated_minutes"],
        remaining_minutes=row["remaining_minutes"],
        energy=row["energy"],
        priority=row["priority"],
        status=row["status"],
        notes=row["notes"],
        created_at=row["created_at"],
        completed_at=row["completed_at"],
    )


def _row_to_block(row: sqlite3.Row) -> ScheduleBlock:
    return ScheduleBlock(
        id=row["id"],
        block_date=row["block_date"],
        start_time=row["start_time"],
        end_time=row["end_time"],
        title=row["title"],
        course=row["course"],
        block_type=row["block_type"],
        task_id=row["task_id"],
        energy=row["energy"],
        status=row["status"],
        rationale=row["rationale"],
    )


def insert_task_with_conn(conn: sqlite3.Connection, task: Task, user_id: str = DEFAULT_USER_ID) -> int:
    created = task.created_at or datetime.now().isoformat(timespec="seconds")
    cursor = conn.execute(
        """
        INSERT INTO tasks (
            user_id, title, course, due_date, estimated_minutes, remaining_minutes,
            energy, priority, status, notes, created_at, completed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            task.title.strip(),
            task.course.strip().upper(),
            task.due_date,
            int(task.estimated_minutes),
            int(task.remaining_minutes),
            task.energy,
            task.priority,
            task.status,
            task.notes.strip(),
            created,
            task.completed_at,
        ),
    )
    return int(cursor.lastrowid)


def add_task(
    task: Task, db_path: Path | str | None = None, user_id: str = DEFAULT_USER_ID
) -> int:
    """Insert a new task for this user and return its database ID."""
    if _use_supabase(db_path):
        try:
            return supabase_backend.add_task(task, user_id)
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase add_task failed, using SQLite: {exc}")
    with get_connection(db_path) as conn:
        return insert_task_with_conn(conn, task, user_id)


def list_tasks(
    status_filter: str | None = None,
    course_filter: str | None = None,
    db_path: Path | str | None = None,
    user_id: str = DEFAULT_USER_ID,
) -> list[Task]:
    """Fetch this user's tasks ordered by status (active first) and due date."""
    if _use_supabase(db_path):
        try:
            return supabase_backend.list_tasks(user_id, status_filter, course_filter)
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase list_tasks failed, using SQLite: {exc}")
    query = "SELECT * FROM tasks WHERE user_id = ?"
    params: list[Any] = [user_id]
    if status_filter and status_filter != "All":
        if status_filter == "Active":
            query += " AND status != 'Done'"
        else:
            query += " AND status = ?"
            params.append(status_filter)
    if course_filter and course_filter != "All":
        query += " AND course = ?"
        params.append(course_filter)

    query += " ORDER BY CASE status WHEN 'Done' THEN 1 ELSE 0 END, due_date ASC, id ASC"
    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_task(r) for r in rows]


def update_task_status(
    task_id: int,
    status: str,
    db_path: Path | str | None = None,
    user_id: str = DEFAULT_USER_ID,
) -> bool:
    """Update a task's status (`Todo`, `In Progress`, `Done`) and adjust remaining minutes."""
    if _use_supabase(db_path):
        try:
            return supabase_backend.update_task_status(task_id, status, user_id)
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase update_task_status failed, using SQLite: {exc}")
    completed_at = datetime.now().isoformat(timespec="seconds") if status == "Done" else ""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id)
        ).fetchone()
        if not row:
            return False
        remaining = 0 if status == "Done" else max(25, row["remaining_minutes"] or row["estimated_minutes"])
        conn.execute(
            "UPDATE tasks SET status = ?, remaining_minutes = ?, completed_at = ? WHERE id = ? AND user_id = ?",
            (status, remaining, completed_at, task_id, user_id),
        )
        if status == "Done":
            conn.execute(
                "UPDATE schedule_blocks SET status = 'Completed' WHERE task_id = ? AND block_type = 'Study' AND user_id = ?",
                (task_id, user_id),
            )
    return True


def defer_task(
    task_id: int,
    extra_days: int = 1,
    db_path: Path | str | None = None,
    user_id: str = DEFAULT_USER_ID,
) -> str | None:
    """Push a task's due date forward by `extra_days` and return the new ISO date."""
    if _use_supabase(db_path):
        try:
            return supabase_backend.defer_task(task_id, user_id, extra_days)
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase defer_task failed, using SQLite: {exc}")
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT due_date FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id)
        ).fetchone()
        if not row:
            return None
        current_due = date.fromisoformat(row["due_date"])
        new_due = (current_due + timedelta(days=extra_days)).isoformat()
        conn.execute("UPDATE tasks SET due_date = ? WHERE id = ? AND user_id = ?", (new_due, task_id, user_id))
    return new_due


def delete_task(
    task_id: int, db_path: Path | str | None = None, user_id: str = DEFAULT_USER_ID
) -> None:
    """Delete a task and any uncompleted schedule blocks tied to it."""
    if _use_supabase(db_path):
        try:
            supabase_backend.delete_task(task_id, user_id)
            return
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase delete_task failed, using SQLite: {exc}")
    with get_connection(db_path) as conn:
        conn.execute(
            "DELETE FROM schedule_blocks WHERE task_id = ? AND user_id = ?", (task_id, user_id)
        )
        conn.execute("DELETE FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id))


def save_profile_with_conn(conn: sqlite3.Connection, profile: StudentProfile, user_id: str = DEFAULT_USER_ID) -> None:
    commitments_json = json.dumps([c.to_dict() for c in profile.fixed_commitments])
    conn.execute(
        """
        INSERT INTO profile (
            user_id, student_name, term_name, daily_study_cap_minutes,
            session_length_minutes, break_minutes, preferred_window,
            day_start, day_end, fixed_commitments_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            student_name = excluded.student_name,
            term_name = excluded.term_name,
            daily_study_cap_minutes = excluded.daily_study_cap_minutes,
            session_length_minutes = excluded.session_length_minutes,
            break_minutes = excluded.break_minutes,
            preferred_window = excluded.preferred_window,
            day_start = excluded.day_start,
            day_end = excluded.day_end,
            fixed_commitments_json = excluded.fixed_commitments_json
        """,
        (
            user_id,
            profile.student_name,
            profile.term_name,
            int(profile.daily_study_cap_minutes),
            int(profile.session_length_minutes),
            int(profile.break_minutes),
            profile.preferred_window,
            profile.day_start,
            profile.day_end,
            commitments_json,
        ),
    )


def get_profile(
    db_path: Path | str | None = None, user_id: str = DEFAULT_USER_ID
) -> StudentProfile:
    """Load this user's StudentProfile, falling back to default_profile()."""
    if _use_supabase(db_path):
        try:
            profile = supabase_backend.get_profile(user_id)
            return profile if profile is not None else default_profile()
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase get_profile failed, using SQLite: {exc}")
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM profile WHERE user_id = ?", (user_id,)).fetchone()
    if not row:
        return default_profile()
    raw_comm = json.loads(row["fixed_commitments_json"] or "[]")
    return StudentProfile(
        student_name=row["student_name"],
        term_name=row["term_name"],
        daily_study_cap_minutes=row["daily_study_cap_minutes"],
        session_length_minutes=row["session_length_minutes"],
        break_minutes=row["break_minutes"],
        preferred_window=row["preferred_window"],
        day_start=row["day_start"],
        day_end=row["day_end"],
        fixed_commitments=[FixedCommitment.from_dict(item) for item in raw_comm],
    )


def save_profile(
    profile: StudentProfile,
    db_path: Path | str | None = None,
    user_id: str = DEFAULT_USER_ID,
) -> None:
    """Persist this user's StudentProfile changes."""
    if _use_supabase(db_path):
        try:
            supabase_backend.save_profile(profile, user_id)
            return
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase save_profile failed, using SQLite: {exc}")
    with get_connection(db_path) as conn:
        save_profile_with_conn(conn, profile, user_id)


def replace_schedule_blocks(
    blocks: list[ScheduleBlock],
    db_path: Path | str | None = None,
    user_id: str = DEFAULT_USER_ID,
) -> None:
    """Replace this user's generated schedule blocks cleanly."""
    if _use_supabase(db_path):
        try:
            supabase_backend.replace_schedule_blocks(blocks, user_id)
            return
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase replace_schedule_blocks failed, using SQLite: {exc}")
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM schedule_blocks WHERE user_id = ?", (user_id,))
        conn.executemany(
            """
            INSERT INTO schedule_blocks (
                user_id, block_date, start_time, end_time, title, course,
                block_type, task_id, energy, status, rationale
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    user_id,
                    b.block_date,
                    b.start_time,
                    b.end_time,
                    b.title,
                    b.course,
                    b.block_type,
                    b.task_id,
                    b.energy,
                    b.status,
                    b.rationale,
                )
                for b in blocks
            ],
        )


def list_schedule_blocks(
    block_date: str | None = None,
    db_path: Path | str | None = None,
    user_id: str = DEFAULT_USER_ID,
) -> list[ScheduleBlock]:
    """Retrieve this user's schedule blocks ordered chronologically."""
    if _use_supabase(db_path):
        try:
            return supabase_backend.list_schedule_blocks(user_id, block_date)
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase list_schedule_blocks failed, using SQLite: {exc}")
    query = "SELECT * FROM schedule_blocks WHERE user_id = ?"
    params: list[Any] = [user_id]
    if block_date:
        query += " AND block_date = ?"
        params.append(block_date)
    query += " ORDER BY block_date ASC, start_time ASC, id ASC"
    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_block(r) for r in rows]


def update_block_status(
    block_id: int,
    status: str,
    db_path: Path | str | None = None,
    user_id: str = DEFAULT_USER_ID,
) -> None:
    """Mark a schedule block as Completed, Skipped, or Planned, updating task progress."""
    if _use_supabase(db_path):
        try:
            supabase_backend.update_block_status(block_id, status, user_id)
            return
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase update_block_status failed, using SQLite: {exc}")
    with get_connection(db_path) as conn:
        block = conn.execute(
            "SELECT * FROM schedule_blocks WHERE id = ? AND user_id = ?", (block_id, user_id)
        ).fetchone()
        if not block:
            return
        prev_status = block["status"]
        conn.execute(
            "UPDATE schedule_blocks SET status = ? WHERE id = ? AND user_id = ?",
            (status, block_id, user_id),
        )

        if block["task_id"] and block["block_type"] == "Study":
            # Compute block duration in minutes
            s_h, s_m = map(int, block["start_time"].split(":"))
            e_h, e_m = map(int, block["end_time"].split(":"))
            dur = max(0, (e_h * 60 + e_m) - (s_h * 60 + s_m))

            task = conn.execute(
                "SELECT remaining_minutes, estimated_minutes, status FROM tasks WHERE id = ? AND user_id = ?",
                (block["task_id"], user_id),
            ).fetchone()
            if task:
                rem = int(task["remaining_minutes"])
                if status == "Completed" and prev_status != "Completed":
                    rem = max(0, rem - dur)
                elif prev_status == "Completed" and status != "Completed":
                    rem = min(int(task["estimated_minutes"]), rem + dur)

                new_task_status = "Done" if rem == 0 else ("In Progress" if rem < task["estimated_minutes"] else task["status"])
                completed_at = datetime.now().isoformat(timespec="seconds") if new_task_status == "Done" else ""
                conn.execute(
                    "UPDATE tasks SET remaining_minutes = ?, status = ?, completed_at = ? WHERE id = ? AND user_id = ?",
                    (rem, new_task_status, completed_at, block["task_id"], user_id),
                )


def log_agent_action(
    engine: str,
    user_prompt: str,
    summary: str,
    tool_calls: list[dict[str, Any]],
    db_path: Path | str | None = None,
    user_id: str = DEFAULT_USER_ID,
) -> None:
    """Record an AI agent or heuristic replanning action for this user."""
    if _use_supabase(db_path):
        try:
            supabase_backend.log_agent_action(engine, user_prompt, summary, tool_calls, user_id)
            return
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase log_agent_action failed, using SQLite: {exc}")
    ts = datetime.now().isoformat(timespec="seconds")
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO agent_logs (user_id, timestamp, engine, user_prompt, summary, tool_calls_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, ts, engine, user_prompt, summary, json.dumps(tool_calls)),
        )


def list_agent_logs(
    limit: int = 8,
    db_path: Path | str | None = None,
    user_id: str = DEFAULT_USER_ID,
) -> list[AgentActionLog]:
    """Return this user's recent agent actions newest-first."""
    if _use_supabase(db_path):
        try:
            return supabase_backend.list_agent_logs(user_id, limit)
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase list_agent_logs failed, using SQLite: {exc}")
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM agent_logs WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [
        AgentActionLog(
            id=r["id"],
            timestamp=r["timestamp"],
            engine=r["engine"],
            user_prompt=r["user_prompt"],
            summary=r["summary"],
            tool_calls=json.loads(r["tool_calls_json"] or "[]"),
        )
        for r in rows
    ]


# --------------------------------------------------------------------------
# Accounts + sessions (login feature; guest UUID flow above is unchanged)
# --------------------------------------------------------------------------

def create_user(
    user_id: str, email: str, password_hash: str,
    db_path: Path | str | None = None,
) -> bool:
    """Insert an account; False if the email is already registered."""
    if _use_supabase(db_path):
        try:
            return supabase_backend.create_user(user_id, email, password_hash)
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase create_user failed, using SQLite: {exc}")
    init_db(db_path=db_path, seed_if_empty=False)
    try:
        with get_connection(db_path) as conn:
            conn.execute(
                "INSERT INTO users (user_id, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (user_id, email, password_hash, datetime.now().isoformat(timespec="seconds")),
            )
    except sqlite3.IntegrityError:
        return False
    return True


def get_user_by_email(
    email: str, db_path: Path | str | None = None
) -> dict[str, Any] | None:
    if _use_supabase(db_path):
        try:
            return supabase_backend.get_user_by_email(email)
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase get_user_by_email failed, using SQLite: {exc}")
    init_db(db_path=db_path, seed_if_empty=False)
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    return dict(row) if row else None


def get_user_by_id(
    user_id: str, db_path: Path | str | None = None
) -> dict[str, Any] | None:
    if _use_supabase(db_path):
        try:
            return supabase_backend.get_user_by_id(user_id)
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase get_user_by_id failed, using SQLite: {exc}")
    init_db(db_path=db_path, seed_if_empty=False)
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def create_session(
    token_hash: str, user_id: str, expires_at: str,
    db_path: Path | str | None = None,
) -> None:
    if _use_supabase(db_path):
        try:
            supabase_backend.create_session(token_hash, user_id, expires_at)
            return
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase create_session failed, using SQLite: {exc}")
    init_db(db_path=db_path, seed_if_empty=False)
    with get_connection(db_path) as conn:
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
            (token_hash, user_id, expires_at, datetime.now().isoformat(timespec="seconds")),
        )


def get_session(
    token_hash: str, db_path: Path | str | None = None
) -> dict[str, Any] | None:
    if _use_supabase(db_path):
        try:
            return supabase_backend.get_session(token_hash)
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase get_session failed, using SQLite: {exc}")
    init_db(db_path=db_path, seed_if_empty=False)
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM sessions WHERE token_hash = ?", (token_hash,)
        ).fetchone()
    return dict(row) if row else None


def delete_session(token_hash: str, db_path: Path | str | None = None) -> None:
    if _use_supabase(db_path):
        try:
            supabase_backend.delete_session(token_hash)
            return
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase delete_session failed, using SQLite: {exc}")
    init_db(db_path=db_path, seed_if_empty=False)
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))


def reassign_user_data(
    from_user_id: str, to_user_id: str, db_path: Path | str | None = None
) -> bool:
    """Move a guest's rows to a fresh account (signup merge). True if moved."""
    if from_user_id == to_user_id or from_user_id == DEFAULT_USER_ID:
        return False
    if _use_supabase(db_path):
        try:
            if not supabase_backend.has_user_data(from_user_id):
                return False
            supabase_backend.reassign_user_data(from_user_id, to_user_id)
            return True
        except supabase_backend.SupabaseError as exc:
            print(f"[CampusPilot] Supabase reassign failed, using SQLite: {exc}")
    init_db(db_path=db_path, seed_if_empty=False)
    with get_connection(db_path) as conn:
        exists = conn.execute(
            "SELECT COUNT(*) FROM profile WHERE user_id = ?", (from_user_id,)
        ).fetchone()[0]
        if not exists:
            return False
        for table in ("tasks", "schedule_blocks", "agent_logs", "profile"):
            conn.execute(
                f"UPDATE {table} SET user_id = ? WHERE user_id = ?",
                (to_user_id, from_user_id),
            )
    return True
