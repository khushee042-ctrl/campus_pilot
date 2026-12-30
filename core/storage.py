"""SQLite persistence and realistic student semester seeding for CampusPilot."""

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
from core.scheduler import generate_schedule


DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "campuspilot.db"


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
                id INTEGER PRIMARY KEY CHECK (id = 1),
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
                timestamp TEXT NOT NULL,
                engine TEXT NOT NULL,
                user_prompt TEXT NOT NULL,
                summary TEXT NOT NULL,
                tool_calls_json TEXT NOT NULL
            );
            """
        )

        if seed_if_empty:
            task_count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
            profile_count = conn.execute("SELECT COUNT(*) FROM profile").fetchone()[0]
            if task_count == 0 and profile_count == 0:
                seed_demo_semester(db_path=target)

    return target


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
    db_path: Path | str | None = None, reference_date: date | None = None
) -> None:
    """Reset the database to a clean, easy-to-demo student workspace."""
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

    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM schedule_blocks")
        conn.execute("DELETE FROM tasks")
        conn.execute("DELETE FROM profile")
        conn.execute("DELETE FROM agent_logs")

        save_profile_with_conn(conn, profile)
        for task in sample_tasks:
            insert_task_with_conn(conn, task)

    tasks = list_tasks(db_path=db_path)
    blocks, _ = generate_schedule(tasks, profile, start_date=today, days=5)
    replace_schedule_blocks(blocks, db_path=db_path)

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
    )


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


def insert_task_with_conn(conn: sqlite3.Connection, task: Task) -> int:
    created = task.created_at or datetime.now().isoformat(timespec="seconds")
    cursor = conn.execute(
        """
        INSERT INTO tasks (
            title, course, due_date, estimated_minutes, remaining_minutes,
            energy, priority, status, notes, created_at, completed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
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


def add_task(task: Task, db_path: Path | str | None = None) -> int:
    """Insert a new task and return its database ID."""
    with get_connection(db_path) as conn:
        return insert_task_with_conn(conn, task)


def list_tasks(
    status_filter: str | None = None,
    course_filter: str | None = None,
    db_path: Path | str | None = None,
) -> list[Task]:
    """Fetch tasks ordered by status (active first) and due date."""
    query = "SELECT * FROM tasks WHERE 1=1"
    params: list[Any] = []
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
    task_id: int, status: str, db_path: Path | str | None = None
) -> bool:
    """Update a task's status (`Todo`, `In Progress`, `Done`) and adjust remaining minutes."""
    completed_at = datetime.now().isoformat(timespec="seconds") if status == "Done" else ""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            return False
        remaining = 0 if status == "Done" else max(25, row["remaining_minutes"] or row["estimated_minutes"])
        conn.execute(
            "UPDATE tasks SET status = ?, remaining_minutes = ?, completed_at = ? WHERE id = ?",
            (status, remaining, completed_at, task_id),
        )
        if status == "Done":
            conn.execute(
                "UPDATE schedule_blocks SET status = 'Completed' WHERE task_id = ? AND block_type = 'Study'",
                (task_id,),
            )
    return True


def defer_task(
    task_id: int, extra_days: int = 1, db_path: Path | str | None = None
) -> str | None:
    """Push a task's due date forward by `extra_days` and return the new ISO date."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT due_date FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            return None
        current_due = date.fromisoformat(row["due_date"])
        new_due = (current_due + timedelta(days=extra_days)).isoformat()
        conn.execute("UPDATE tasks SET due_date = ? WHERE id = ?", (new_due, task_id))
    return new_due


def delete_task(task_id: int, db_path: Path | str | None = None) -> None:
    """Delete a task and any uncompleted schedule blocks tied to it."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM schedule_blocks WHERE task_id = ?", (task_id,))
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))


def save_profile_with_conn(conn: sqlite3.Connection, profile: StudentProfile) -> None:
    commitments_json = json.dumps([c.to_dict() for c in profile.fixed_commitments])
    conn.execute(
        """
        INSERT INTO profile (
            id, student_name, term_name, daily_study_cap_minutes,
            session_length_minutes, break_minutes, preferred_window,
            day_start, day_end, fixed_commitments_json
        ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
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


def get_profile(db_path: Path | str | None = None) -> StudentProfile:
    """Load the saved StudentProfile, falling back to default_profile()."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM profile WHERE id = 1").fetchone()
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


def save_profile(profile: StudentProfile, db_path: Path | str | None = None) -> None:
    """Persist StudentProfile changes."""
    with get_connection(db_path) as conn:
        save_profile_with_conn(conn, profile)


def replace_schedule_blocks(
    blocks: list[ScheduleBlock], db_path: Path | str | None = None
) -> None:
    """Replace the generated schedule blocks cleanly."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM schedule_blocks")
        conn.executemany(
            """
            INSERT INTO schedule_blocks (
                block_date, start_time, end_time, title, course,
                block_type, task_id, energy, status, rationale
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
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
    block_date: str | None = None, db_path: Path | str | None = None
) -> list[ScheduleBlock]:
    """Retrieve schedule blocks ordered chronologically."""
    query = "SELECT * FROM schedule_blocks"
    params: list[Any] = []
    if block_date:
        query += " WHERE block_date = ?"
        params.append(block_date)
    query += " ORDER BY block_date ASC, start_time ASC, id ASC"
    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_block(r) for r in rows]


def update_block_status(
    block_id: int, status: str, db_path: Path | str | None = None
) -> None:
    """Mark a schedule block as Completed, Skipped, or Planned, updating task progress."""
    with get_connection(db_path) as conn:
        block = conn.execute("SELECT * FROM schedule_blocks WHERE id = ?", (block_id,)).fetchone()
        if not block:
            return
        prev_status = block["status"]
        conn.execute("UPDATE schedule_blocks SET status = ? WHERE id = ?", (status, block_id))

        if block["task_id"] and block["block_type"] == "Study":
            # Compute block duration in minutes
            s_h, s_m = map(int, block["start_time"].split(":"))
            e_h, e_m = map(int, block["end_time"].split(":"))
            dur = max(0, (e_h * 60 + e_m) - (s_h * 60 + s_m))

            task = conn.execute(
                "SELECT remaining_minutes, estimated_minutes, status FROM tasks WHERE id = ?",
                (block["task_id"],),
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
                    "UPDATE tasks SET remaining_minutes = ?, status = ?, completed_at = ? WHERE id = ?",
                    (rem, new_task_status, completed_at, block["task_id"]),
                )


def log_agent_action(
    engine: str,
    user_prompt: str,
    summary: str,
    tool_calls: list[dict[str, Any]],
    db_path: Path | str | None = None,
) -> None:
    """Record an AI agent or heuristic replanning action."""
    ts = datetime.now().isoformat(timespec="seconds")
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO agent_logs (timestamp, engine, user_prompt, summary, tool_calls_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (ts, engine, user_prompt, summary, json.dumps(tool_calls)),
        )


def list_agent_logs(limit: int = 8, db_path: Path | str | None = None) -> list[AgentActionLog]:
    """Return recent agent actions newest-first."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM agent_logs ORDER BY id DESC LIMIT ?", (limit,)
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
