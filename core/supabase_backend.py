"""Supabase (Postgres via PostgREST) backend for CampusPilot.

Zero-dependency: talks to Supabase's REST API with stdlib urllib only.

Configuration (environment variables, set on Render — never in code):
    SUPABASE_URL                 e.g. https://<project-ref>.supabase.co
    SUPABASE_SERVICE_ROLE_KEY    server-side only key (preferred; bypasses RLS)
    SUPABASE_ANON_KEY            accepted as a fallback name

Every row is scoped by ``user_id`` (an anonymous per-browser UUID sent by the
frontend), so one student's plan never shows up for another student.

If the env vars are missing, ``is_configured()`` is False and storage.py uses
the local SQLite fallback instead, so the demo keeps working either way.
"""

from __future__ import annotations

import http.client
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from typing import Any

from core.models import AgentActionLog, FixedCommitment, ScheduleBlock, StudentProfile, Task


class SupabaseError(RuntimeError):
    """Raised when a Supabase REST call fails; storage.py falls back to SQLite."""


def _config() -> tuple[str, str] | None:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = (
        os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        or os.getenv("SUPABASE_ANON_KEY", "").strip()
    )
    if not url or not key:
        return None
    return url, key


def is_configured() -> bool:
    return _config() is not None


def _request(
    method: str,
    table: str,
    query: dict[str, str] | None = None,
    body: Any = None,
    prefer: str | None = None,
) -> Any:
    cfg = _config()
    if cfg is None:
        raise SupabaseError("Supabase env vars are not set")
    base_url, key = cfg
    url = f"{base_url}/rest/v1/{table}"
    if query:
        url += "?" + urllib.parse.urlencode(query)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("apikey", key)
    req.add_header("Authorization", f"Bearer {key}")
    req.add_header("Content-Type", "application/json")
    if prefer:
        req.add_header("Prefer", prefer)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else []
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise SupabaseError(f"Supabase {method} {table} -> HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as exc:
        raise SupabaseError(f"Supabase {method} {table} unreachable: {exc}") from exc


def _eq(user_id: str) -> dict[str, str]:
    return {"user_id": f"eq.{user_id}"}


# --------------------------------------------------------------------------
# Row <-> dataclass mapping
# --------------------------------------------------------------------------

def _row_to_task(row: dict[str, Any]) -> Task:
    return Task(
        id=row["id"],
        title=row["title"],
        course=row["course"],
        due_date=str(row["due_date"]),
        estimated_minutes=int(row["estimated_minutes"]),
        remaining_minutes=int(row["remaining_minutes"]),
        energy=row.get("energy") or "Medium",
        priority=row.get("priority") or "Normal",
        status=row.get("status") or "Todo",
        notes=row.get("notes") or "",
        created_at=row.get("created_at") or "",
        completed_at=row.get("completed_at") or "",
    )


def _task_to_row(task: Task, user_id: str) -> dict[str, Any]:
    return {
        "user_id": user_id,
        "title": task.title.strip(),
        "course": task.course.strip().upper(),
        "due_date": task.due_date,
        "estimated_minutes": int(task.estimated_minutes),
        "remaining_minutes": int(task.remaining_minutes),
        "energy": task.energy,
        "priority": task.priority,
        "status": task.status,
        "notes": task.notes.strip(),
        "created_at": task.created_at or datetime.now().isoformat(timespec="seconds"),
        "completed_at": task.completed_at or "",
    }


def _row_to_block(row: dict[str, Any]) -> ScheduleBlock:
    return ScheduleBlock(
        id=row["id"],
        block_date=str(row["block_date"]),
        start_time=row["start_time"],
        end_time=row["end_time"],
        title=row["title"],
        course=row["course"],
        block_type=row["block_type"],
        task_id=row.get("task_id"),
        energy=row.get("energy") or "Medium",
        status=row.get("status") or "Planned",
        rationale=row.get("rationale") or "",
    )


def _block_to_row(block: ScheduleBlock, user_id: str) -> dict[str, Any]:
    return {
        "user_id": user_id,
        "block_date": block.block_date,
        "start_time": block.start_time,
        "end_time": block.end_time,
        "title": block.title,
        "course": block.course,
        "block_type": block.block_type,
        "task_id": block.task_id,
        "energy": block.energy,
        "status": block.status,
        "rationale": block.rationale,
    }


# --------------------------------------------------------------------------
# Tasks
# --------------------------------------------------------------------------

def add_task(task: Task, user_id: str) -> int:
    rows = _request(
        "POST", "cp_tasks", body=[_task_to_row(task, user_id)],
        prefer="return=representation",
    )
    return int(rows[0]["id"])


def list_tasks(
    user_id: str,
    status_filter: str | None = None,
    course_filter: str | None = None,
) -> list[Task]:
    query = {**_eq(user_id), "select": "*", "order": "due_date.asc,id.asc"}
    if status_filter and status_filter != "All":
        if status_filter == "Active":
            query["status"] = "neq.Done"
        else:
            query["status"] = f"eq.{status_filter}"
    if course_filter and course_filter != "All":
        query["course"] = f"eq.{course_filter}"
    rows = _request("GET", "cp_tasks", query=query)
    tasks = [_row_to_task(r) for r in rows]
    tasks.sort(key=lambda t: (1 if t.status == "Done" else 0, t.due_date, t.id or 0))
    return tasks


def _get_task_row(task_id: int, user_id: str) -> dict[str, Any] | None:
    rows = _request(
        "GET", "cp_tasks",
        query={**_eq(user_id), "id": f"eq.{task_id}", "select": "*"},
    )
    return rows[0] if rows else None


def update_task_status(task_id: int, status: str, user_id: str) -> bool:
    row = _get_task_row(task_id, user_id)
    if not row:
        return False
    completed_at = datetime.now().isoformat(timespec="seconds") if status == "Done" else ""
    remaining = 0 if status == "Done" else max(25, row["remaining_minutes"] or row["estimated_minutes"])
    _request(
        "PATCH", "cp_tasks",
        query={**_eq(user_id), "id": f"eq.{task_id}"},
        body={"status": status, "remaining_minutes": remaining, "completed_at": completed_at},
        prefer="return=minimal",
    )
    if status == "Done":
        _request(
            "PATCH", "cp_schedule_blocks",
            query={**_eq(user_id), "task_id": f"eq.{task_id}", "block_type": "eq.Study"},
            body={"status": "Completed"},
            prefer="return=minimal",
        )
    return True


def defer_task(task_id: int, user_id: str, extra_days: int = 1) -> str | None:
    row = _get_task_row(task_id, user_id)
    if not row:
        return None
    new_due = (date.fromisoformat(str(row["due_date"])) + timedelta(days=extra_days)).isoformat()
    _request(
        "PATCH", "cp_tasks",
        query={**_eq(user_id), "id": f"eq.{task_id}"},
        body={"due_date": new_due},
        prefer="return=minimal",
    )
    return new_due


def delete_task(task_id: int, user_id: str) -> None:
    _request(
        "DELETE", "cp_schedule_blocks",
        query={**_eq(user_id), "task_id": f"eq.{task_id}"},
        prefer="return=minimal",
    )
    _request(
        "DELETE", "cp_tasks",
        query={**_eq(user_id), "id": f"eq.{task_id}"},
        prefer="return=minimal",
    )


# --------------------------------------------------------------------------
# Profile
# --------------------------------------------------------------------------

def get_profile(user_id: str) -> StudentProfile | None:
    rows = _request("GET", "cp_profiles", query={**_eq(user_id), "select": "*"})
    if not rows:
        return None
    row = rows[0]
    raw = row.get("fixed_commitments") or []
    if isinstance(raw, str):
        raw = json.loads(raw or "[]")
    return StudentProfile(
        student_name=row["student_name"],
        term_name=row["term_name"],
        daily_study_cap_minutes=int(row["daily_study_cap_minutes"]),
        session_length_minutes=int(row["session_length_minutes"]),
        break_minutes=int(row["break_minutes"]),
        preferred_window=row["preferred_window"],
        day_start=row["day_start"],
        day_end=row["day_end"],
        fixed_commitments=[FixedCommitment.from_dict(item) for item in raw],
    )


def save_profile(profile: StudentProfile, user_id: str) -> None:
    row = {
        "user_id": user_id,
        "student_name": profile.student_name,
        "term_name": profile.term_name,
        "daily_study_cap_minutes": int(profile.daily_study_cap_minutes),
        "session_length_minutes": int(profile.session_length_minutes),
        "break_minutes": int(profile.break_minutes),
        "preferred_window": profile.preferred_window,
        "day_start": profile.day_start,
        "day_end": profile.day_end,
        "fixed_commitments": [c.to_dict() for c in profile.fixed_commitments],
    }
    _request(
        "POST", "cp_profiles",
        query={"on_conflict": "user_id"},
        body=[row],
        prefer="resolution=merge-duplicates,return=minimal",
    )


# --------------------------------------------------------------------------
# Schedule blocks
# --------------------------------------------------------------------------

def replace_schedule_blocks(blocks: list[ScheduleBlock], user_id: str) -> None:
    _request("DELETE", "cp_schedule_blocks", query=_eq(user_id), prefer="return=minimal")
    if blocks:
        _request(
            "POST", "cp_schedule_blocks",
            body=[_block_to_row(b, user_id) for b in blocks],
            prefer="return=minimal",
        )


def list_schedule_blocks(user_id: str, block_date: str | None = None) -> list[ScheduleBlock]:
    query = {**_eq(user_id), "select": "*", "order": "block_date.asc,start_time.asc,id.asc"}
    if block_date:
        query["block_date"] = f"eq.{block_date}"
    rows = _request("GET", "cp_schedule_blocks", query=query)
    return [_row_to_block(r) for r in rows]


def update_block_status(block_id: int, status: str, user_id: str) -> None:
    rows = _request(
        "GET", "cp_schedule_blocks",
        query={**_eq(user_id), "id": f"eq.{block_id}", "select": "*"},
    )
    if not rows:
        return
    block = rows[0]
    prev_status = block["status"]
    _request(
        "PATCH", "cp_schedule_blocks",
        query={**_eq(user_id), "id": f"eq.{block_id}"},
        body={"status": status},
        prefer="return=minimal",
    )
    if block.get("task_id") and block["block_type"] == "Study":
        s_h, s_m = map(int, block["start_time"].split(":"))
        e_h, e_m = map(int, block["end_time"].split(":"))
        dur = max(0, (e_h * 60 + e_m) - (s_h * 60 + s_m))
        task = _get_task_row(int(block["task_id"]), user_id)
        if task:
            rem = int(task["remaining_minutes"])
            if status == "Completed" and prev_status != "Completed":
                rem = max(0, rem - dur)
            elif prev_status == "Completed" and status != "Completed":
                rem = min(int(task["estimated_minutes"]), rem + dur)
            new_status = (
                "Done" if rem == 0
                else ("In Progress" if rem < task["estimated_minutes"] else task["status"])
            )
            completed_at = datetime.now().isoformat(timespec="seconds") if new_status == "Done" else ""
            _request(
                "PATCH", "cp_tasks",
                query={**_eq(user_id), "id": f"eq.{block['task_id']}"},
                body={"remaining_minutes": rem, "status": new_status, "completed_at": completed_at},
                prefer="return=minimal",
            )


# --------------------------------------------------------------------------
# Agent logs + seeding helpers
# --------------------------------------------------------------------------

def log_agent_action(
    engine: str,
    user_prompt: str,
    summary: str,
    tool_calls: list[dict[str, Any]],
    user_id: str,
) -> None:
    _request(
        "POST", "cp_agent_logs",
        body=[{
            "user_id": user_id,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "engine": engine,
            "user_prompt": user_prompt,
            "summary": summary,
            "tool_calls": tool_calls,
        }],
        prefer="return=minimal",
    )


def list_agent_logs(user_id: str, limit: int = 8) -> list[AgentActionLog]:
    rows = _request(
        "GET", "cp_agent_logs",
        query={**_eq(user_id), "select": "*", "order": "id.desc", "limit": str(limit)},
    )
    logs = []
    for r in rows:
        tool_calls = r.get("tool_calls") or []
        if isinstance(tool_calls, str):
            tool_calls = json.loads(tool_calls or "[]")
        logs.append(AgentActionLog(
            id=r["id"],
            timestamp=r["timestamp"],
            engine=r["engine"],
            user_prompt=r["user_prompt"],
            summary=r["summary"],
            tool_calls=tool_calls,
        ))
    return logs


def has_user_data(user_id: str) -> bool:
    rows = _request(
        "GET", "cp_profiles",
        query={**_eq(user_id), "select": "user_id", "limit": "1"},
    )
    return bool(rows)


def clear_user_data(user_id: str) -> None:
    for table in ("cp_schedule_blocks", "cp_tasks", "cp_agent_logs", "cp_profiles"):
        _request("DELETE", table, query=_eq(user_id), prefer="return=minimal")


# --------------------------------------------------------------------------
# Accounts + sessions (cp_users / cp_sessions)
# --------------------------------------------------------------------------

def create_user(user_id: str, email: str, password_hash: str) -> bool:
    """Insert an account; False if the email is already registered."""
    existing = _request(
        "GET", "cp_users", query={"email": f"eq.{email}", "select": "user_id", "limit": "1"}
    )
    if existing:
        return False
    try:
        _request(
            "POST", "cp_users",
            body=[{
                "user_id": user_id,
                "email": email,
                "password_hash": password_hash,
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }],
            prefer="return=minimal",
        )
    except SupabaseError as exc:
        if "409" in str(exc) or "duplicate" in str(exc).lower():
            return False
        raise
    return True


def get_user_by_email(email: str) -> dict[str, Any] | None:
    rows = _request(
        "GET", "cp_users", query={"email": f"eq.{email}", "select": "*", "limit": "1"}
    )
    return rows[0] if rows else None


def get_user_by_id(user_id: str) -> dict[str, Any] | None:
    rows = _request(
        "GET", "cp_users", query={"user_id": f"eq.{user_id}", "select": "*", "limit": "1"}
    )
    return rows[0] if rows else None


def create_session(token_hash: str, user_id: str, expires_at: str) -> None:
    _request(
        "POST", "cp_sessions",
        body=[{
            "token_hash": token_hash,
            "user_id": user_id,
            "expires_at": expires_at,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }],
        prefer="return=minimal",
    )


def get_session(token_hash: str) -> dict[str, Any] | None:
    rows = _request(
        "GET", "cp_sessions",
        query={"token_hash": f"eq.{token_hash}", "select": "*", "limit": "1"},
    )
    return rows[0] if rows else None


def delete_session(token_hash: str) -> None:
    _request(
        "DELETE", "cp_sessions",
        query={"token_hash": f"eq.{token_hash}"},
        prefer="return=minimal",
    )


def reassign_user_data(from_user_id: str, to_user_id: str) -> None:
    """Move every row from a guest id to an account id (signup merge)."""
    for table in ("cp_tasks", "cp_schedule_blocks", "cp_agent_logs", "cp_profiles"):
        _request(
            "PATCH", table,
            query=_eq(from_user_id),
            body={"user_id": to_user_id},
            prefer="return=minimal",
        )
