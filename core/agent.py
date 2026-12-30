"""AI planning agent with Gemini tool-calling (SDK or stdlib REST) and local fallback."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from core import storage
from core.models import Task
from core.scheduler import generate_schedule, minutes_to_time, time_to_minutes


try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


@dataclass
class AgentResponse:
    """Structured result returned to the UI after an agent run."""

    engine: str
    summary: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


GEMINI_FUNCTION_DECLARATIONS = [
    {
        "name": "get_tasks_summary",
        "description": "List current academic tasks for the student.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "status_filter": {
                    "type": "STRING",
                    "description": "One of Active, Todo, In Progress, Done, or All.",
                }
            },
        },
    },
    {
        "name": "create_task",
        "description": "Add a new academic task, assignment, quiz, or exam prep item.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Short task title."},
                "course": {"type": "STRING", "description": "Course code like CS 301."},
                "due_date": {"type": "STRING", "description": "ISO date YYYY-MM-DD."},
                "estimated_minutes": {"type": "INTEGER", "description": "Duration in minutes."},
                "priority": {
                    "type": "STRING",
                    "description": "Urgent, High, Normal, or Low.",
                },
                "energy": {
                    "type": "STRING",
                    "description": "Deep, Medium, or Light.",
                },
                "notes": {"type": "STRING", "description": "Optional notes."},
            },
            "required": ["title", "course", "due_date"],
        },
    },
    {
        "name": "mark_task_done",
        "description": "Mark an active task as Done by numeric ID or partial title.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "task_query": {"type": "STRING", "description": "Task ID or title keyword."}
            },
            "required": ["task_query"],
        },
    },
    {
        "name": "defer_task_deadline",
        "description": "Push an active task due date forward by extra_days.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "task_query": {"type": "STRING", "description": "Task ID or title keyword."},
                "extra_days": {"type": "INTEGER", "description": "Days to postpone (1-14)."},
            },
            "required": ["task_query"],
        },
    },
    {
        "name": "replan_schedule",
        "description": "Rebuild the multi-day study schedule around fixed classes and constraints.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "reason": {"type": "STRING", "description": "Why the schedule is being rebuilt."},
                "days": {"type": "INTEGER", "description": "Days to plan (1 to 7)."},
                "available_from_today": {
                    "type": "STRING",
                    "description": "Optional HH:MM earliest study time today.",
                },
                "energy_mode": {
                    "type": "STRING",
                    "description": "Normal or Low (favors lighter tasks today when tired).",
                },
                "focus_course": {
                    "type": "STRING",
                    "description": "Optional course code to prioritize.",
                },
            },
            "required": ["reason"],
        },
    },
]


class CampusPilotAgent:
    """Orchestrates task updates and dynamic schedule replanning via tool calls."""

    def __init__(
        self,
        db_path: Path | str | None = None,
        user_id: str = "local",
        api_key: str | None = None,
        model: str | None = None,
    ) -> None:
        self.db_path = db_path
        self.user_id = user_id
        self.api_key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()
        self.model = (model or os.getenv("GEMINI_MODEL") or "gemini-2.5-flash").strip()

    def run(
        self, prompt: str, reference_date: date | None = None
    ) -> AgentResponse:
        """Process a student request using Gemini tool-calling or local fallback."""
        today = reference_date or date.today()
        trace: list[dict[str, Any]] = []
        warnings: list[str] = []

        tools = self._build_tools(today=today, trace=trace, warnings=warnings)

        if self.api_key:
            gemini_resp = self._try_gemini(prompt, today, tools, trace, warnings)
            if gemini_resp is not None:
                storage.log_agent_action(
                    engine=gemini_resp.engine,
                    user_prompt=prompt,
                    summary=gemini_resp.summary,
                    tool_calls=gemini_resp.tool_calls,
                    db_path=self.db_path, user_id=self.user_id,
                )
                return gemini_resp

        fallback_resp = self._run_heuristic(prompt, today, tools, trace, warnings)
        storage.log_agent_action(
            engine=fallback_resp.engine,
            user_prompt=prompt,
            summary=fallback_resp.summary,
            tool_calls=fallback_resp.tool_calls,
            db_path=self.db_path, user_id=self.user_id,
        )
        return fallback_resp

    def _build_tools(
        self,
        today: date,
        trace: list[dict[str, Any]],
        warnings: list[str],
    ) -> dict[str, Any]:
        """Create tool callables bound to the current DB path and execution trace."""

        def get_tasks_summary(status_filter: str = "Active") -> str:
            """List current tasks for the student."""
            tasks = storage.list_tasks(status_filter=status_filter, db_path=self.db_path, user_id=self.user_id)
            lines = [
                f"[#{t.id}] {t.course} | {t.title} | due {t.due_date} | {t.remaining_minutes}m left | {t.priority} | {t.energy} | {t.status}"
                for t in tasks
            ]
            result = "\n".join(lines) if lines else "No matching tasks found."
            trace.append(
                {
                    "tool": "get_tasks_summary",
                    "args": {"status_filter": status_filter},
                    "result": f"Returned {len(tasks)} task(s).",
                }
            )
            return result

        def create_task(
            title: str,
            course: str,
            due_date: str,
            estimated_minutes: int = 60,
            priority: str = "Normal",
            energy: str = "Medium",
            notes: str = "",
        ) -> str:
            """Add a new academic task or exam prep item."""
            clean_priority = priority if priority in ("Urgent", "High", "Normal", "Low") else "Normal"
            clean_energy = energy if energy in ("Deep", "Medium", "Light") else "Medium"
            est = max(15, min(600, int(estimated_minutes)))
            try:
                date.fromisoformat(due_date)
                clean_due = due_date
            except ValueError:
                clean_due = (today + timedelta(days=2)).isoformat()

            task_id = storage.add_task(
                Task(
                    id=None,
                    title=title,
                    course=course or "GENERAL",
                    due_date=clean_due,
                    estimated_minutes=est,
                    remaining_minutes=est,
                    energy=clean_energy,
                    priority=clean_priority,
                    status="Todo",
                    notes=notes,
                ),
                db_path=self.db_path, user_id=self.user_id,
            )
            result = f"Added task #{task_id}: '{title}' ({course.upper()}) due {clean_due}, {est}m."
            trace.append(
                {
                    "tool": "create_task",
                    "args": {
                        "title": title,
                        "course": course.upper(),
                        "due_date": clean_due,
                        "estimated_minutes": est,
                        "priority": clean_priority,
                    },
                    "result": result,
                }
            )
            return result

        def mark_task_done(task_query: str) -> str:
            """Mark a task as Done by numeric ID or partial title match."""
            task = _find_matching_task(
                storage.list_tasks(status_filter="Active", db_path=self.db_path, user_id=self.user_id),
                task_query,
            )
            if not task or task.id is None:
                result = f"No active task matched '{task_query}'."
                trace.append({"tool": "mark_task_done", "args": {"task_query": task_query}, "result": result})
                return result

            storage.update_task_status(task.id, "Done", db_path=self.db_path, user_id=self.user_id)
            result = f"Marked '{task.title}' ({task.course}) as Done."
            trace.append({"tool": "mark_task_done", "args": {"task_id": task.id}, "result": result})
            return result

        def defer_task_deadline(task_query: str, extra_days: int = 1) -> str:
            """Push an active task's due date forward by a number of days."""
            task = _find_matching_task(
                storage.list_tasks(status_filter="Active", db_path=self.db_path, user_id=self.user_id),
                task_query,
            )
            if not task or task.id is None:
                result = f"No active task matched '{task_query}'."
                trace.append({"tool": "defer_task_deadline", "args": {"task_query": task_query}, "result": result})
                return result

            days_delta = max(1, min(14, int(extra_days)))
            new_due = storage.defer_task(task.id, extra_days=days_delta, db_path=self.db_path, user_id=self.user_id)
            result = f"Moved '{task.title}' deadline to {new_due}."
            trace.append(
                {
                    "tool": "defer_task_deadline",
                    "args": {"task_id": task.id, "extra_days": days_delta},
                    "result": result,
                }
            )
            return result

        def replan_schedule(
            reason: str,
            days: int = 5,
            available_from_today: str = "",
            energy_mode: str = "Normal",
            focus_course: str = "",
        ) -> str:
            """Rebuild the multi-day study schedule around classes and constraints."""
            profile = storage.get_profile(db_path=self.db_path, user_id=self.user_id)
            tasks = storage.list_tasks(db_path=self.db_path, user_id=self.user_id)
            clean_energy = "Low" if energy_mode.strip().lower() == "low" else "Normal"
            blocks, sched_warnings = generate_schedule(
                tasks=tasks,
                profile=profile,
                start_date=today,
                days=days,
                disrupted_until=available_from_today or None,
                energy_mode=clean_energy,
                focus_course=focus_course or None,
            )
            storage.replace_schedule_blocks(blocks, db_path=self.db_path, user_id=self.user_id)
            warnings.extend(sched_warnings)

            study_count = len([b for b in blocks if b.block_type == "Study"])
            today_study = len(
                [b for b in blocks if b.block_type == "Study" and b.block_date == today.isoformat()]
            )
            result = (
                f"Rebuilt {days}-day plan ({study_count} study blocks total, "
                f"{today_study} today; energy={clean_energy})."
            )
            trace.append(
                {
                    "tool": "replan_schedule",
                    "args": {
                        "reason": reason,
                        "days": days,
                        "available_from_today": available_from_today or profile.day_start,
                        "energy_mode": clean_energy,
                        "focus_course": focus_course or "-",
                    },
                    "result": result,
                }
            )
            return result

        return {
            "get_tasks_summary": get_tasks_summary,
            "create_task": create_task,
            "mark_task_done": mark_task_done,
            "defer_task_deadline": defer_task_deadline,
            "replan_schedule": replan_schedule,
        }

    def _try_gemini(
        self,
        prompt: str,
        today: date,
        tools: dict[str, Any],
        trace: list[dict[str, Any]],
        warnings: list[str],
    ) -> AgentResponse | None:
        """Attempt tool-calling with Gemini via SDK or stdlib REST API."""
        profile = storage.get_profile(db_path=self.db_path, user_id=self.user_id)
        system_instruction = (
            "You are CampusPilot, a calm, pragmatic academic planning assistant for a university student.\n"
            f"Today's date is {today.isoformat()} ({today.strftime('%A')}).\n"
            f"Student: {profile.student_name} ({profile.term_name}).\n"
            "Always inspect or update state using the provided tools instead of inventing schedules.\n"
            "When the student reports falling behind, tiredness, or new work, adjust tasks if needed "
            "and call `replan_schedule` so the calendar stays realistic.\n"
            "Respond concisely in 2-3 clear sentences explaining what you changed."
        )

        # Prefer official SDK if installed
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=self.api_key)
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    tools=list(tools.values()),
                    temperature=0.2,
                ),
            )
            text = (response.text or "").strip()
            if trace or text:
                return AgentResponse(
                    engine=f"Gemini ({self.model})",
                    summary=text or "Updated your plan using CampusPilot tools.",
                    tool_calls=trace,
                    warnings=warnings,
                )
        except ImportError:
            pass
        except Exception:
            return None

        # Zero-dependency REST API fallback for Gemini tool-calling
        return self._try_gemini_rest(prompt, system_instruction, tools, trace, warnings)

    def _try_gemini_rest(
        self,
        prompt: str,
        system_instruction: str,
        tools: dict[str, Any],
        trace: list[dict[str, Any]],
        warnings: list[str],
    ) -> AgentResponse | None:
        endpoint = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
            f"?key={self.api_key}"
        )
        contents: list[dict[str, Any]] = [{"role": "user", "parts": [{"text": prompt}]}]

        for _ in range(6):
            payload = {
                "system_instruction": {"parts": [{"text": system_instruction}]},
                "contents": contents,
                "tools": [{"function_declarations": GEMINI_FUNCTION_DECLARATIONS}],
                "generationConfig": {"temperature": 0.2},
            }
            req = urllib.request.Request(
                endpoint,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
                return None

            candidates = data.get("candidates") or []
            if not candidates:
                return None
            model_content = candidates[0].get("content") or {}
            parts = model_content.get("parts") or []
            contents.append(model_content)

            fn_calls = [p["functionCall"] for p in parts if "functionCall" in p]
            if not fn_calls:
                text_parts = [p.get("text", "") for p in parts if "text" in p]
                summary = " ".join(text_parts).strip()
                if not trace and not summary:
                    return None
                return AgentResponse(
                    engine=f"Gemini ({self.model})",
                    summary=summary or "Updated your plan using CampusPilot tools.",
                    tool_calls=trace,
                    warnings=warnings,
                )

            response_parts = []
            for call in fn_calls:
                name = call.get("name", "")
                args = call.get("args") or {}
                fn = tools.get(name)
                if fn is None:
                    fn_out = f"Unknown tool: {name}"
                else:
                    try:
                        fn_out = fn(**args)
                    except TypeError:
                        fn_out = fn()
                response_parts.append(
                    {
                        "functionResponse": {
                            "name": name,
                            "response": {"result": fn_out},
                        }
                    }
                )
            contents.append({"role": "user", "parts": response_parts})

        return None

    def _run_heuristic(
        self,
        prompt: str,
        today: date,
        tools: dict[str, Any],
        trace: list[dict[str, Any]],
        warnings: list[str],
    ) -> AgentResponse:
        """Deterministic natural-language router so the agent works offline/without an API key."""
        text = prompt.strip()
        lower = text.lower()
        profile = storage.get_profile(db_path=self.db_path, user_id=self.user_id)
        active_tasks = storage.list_tasks(status_filter="Active", db_path=self.db_path, user_id=self.user_id)

        tools["get_tasks_summary"]("Active")

        actions_taken: list[str] = []
        energy_mode = "Normal"
        available_from = ""
        focus_course = ""

        if any(
            kw in lower
            for kw in ("low energy", "tired", "exhausted", "migraine", "burned out", "light day", "sick")
        ):
            energy_mode = "Low"
            actions_taken.append("switched today's priority weighting to lighter tasks")

        parsed_time = _extract_time_hhmm(lower)
        if parsed_time:
            available_from = parsed_time
            actions_taken.append(f"shifted today's start window to {parsed_time}")
        elif any(kw in lower for kw in ("fell behind", "missed", "overslept", "lost", "behind")):
            now_m = datetime.now().hour * 60 + datetime.now().minute
            base_m = max(time_to_minutes(profile.day_start), now_m)
            shifted_m = min(
                time_to_minutes(profile.day_end) - 60,
                max(base_m + 15, time_to_minutes(profile.day_start) + 120),
            )
            available_from = minutes_to_time(shifted_m)
            actions_taken.append(f"replanned today starting from {available_from}")

        known_courses = sorted({t.course for t in active_tasks} | {c.course for c in profile.fixed_commitments})
        for course in known_courses:
            if course.lower() in lower or course.replace(" ", "").lower() in lower.replace(" ", ""):
                if any(kw in lower for kw in ("focus", "priorit", "exam", "midterm", "boost")):
                    focus_course = course
                    actions_taken.append(f"boosted {course} blocks")
                    break

        done_match = re.search(r"(?:finished|completed|done with|mark done)\s+(.+?)(?:[.;]|$)", lower)
        if done_match:
            target = done_match.group(1).strip()
            msg = tools["mark_task_done"](target)
            actions_taken.append(msg.rstrip("."))

        defer_match = re.search(
            r"(?:defer|push|postpone|move)\s+(.+?)(?:\s+by\s+(\d+)\s+day|\s+to\s+tomorrow|\.|$)",
            lower,
        )
        if defer_match and not done_match:
            target = defer_match.group(1).strip()
            extra = int(defer_match.group(2)) if defer_match.group(2) else 1
            msg = tools["defer_task_deadline"](target, extra)
            actions_taken.append(msg.rstrip("."))

        add_match = re.search(
            r"(?:add task|create task|new task|add assignment|unexpected quiz|add)\s+(.+)",
            text,
            flags=re.IGNORECASE,
        )
        if add_match and not any(kw in lower for kw in ("fell behind", "low energy", "replan", "rebuild")):
            raw_desc = add_match.group(1).strip()
            course_code = _extract_course_code(raw_desc) or (known_courses[0] if known_courses else "GENERAL")
            mins = _extract_minutes(raw_desc) or 60
            due_iso = (today + timedelta(days=1 if "tomorrow" in lower else (0 if "today" in lower else 2))).isoformat()
            prio = "Urgent" if any(w in lower for w in ("urgent", "quiz", "tomorrow", "today")) else "High"
            msg = tools["create_task"](
                title=raw_desc[:80],
                course=course_code,
                due_date=due_iso,
                estimated_minutes=mins,
                priority=prio,
                energy="Medium",
                notes="Added via CampusPilot agent",
            )
            actions_taken.append(msg.rstrip("."))

        replan_msg = tools["replan_schedule"](
            reason=text[:120],
            days=5,
            available_from_today=available_from,
            energy_mode=energy_mode,
            focus_course=focus_course,
        )

        if actions_taken:
            summary = f"Applied adjustments: {'; '.join(actions_taken)}. {replan_msg}"
        else:
            summary = f"Reviewed active deadlines and {replan_msg[0].lower()}{replan_msg[1:]}"

        return AgentResponse(
            engine="Local Heuristic (Offline Mode)",
            summary=summary,
            tool_calls=trace,
            warnings=warnings,
        )


def _find_matching_task(tasks: list[Task], query: str) -> Task | None:
    q = query.strip().lower().lstrip("#")
    if not q:
        return None
    if q.isdigit():
        tid = int(q)
        for t in tasks:
            if t.id == tid:
                return t
    best: tuple[int, Task] | None = None
    q_tokens = [tok for tok in re.split(r"\W+", q) if len(tok) > 1]
    for t in tasks:
        haystack = f"{t.course} {t.title}".lower()
        if q in haystack:
            return t
        overlap = sum(1 for tok in q_tokens if tok in haystack)
        if overlap > 0 and (best is None or overlap > best[0]):
            best = (overlap, t)
    return best[1] if best else None


def _extract_time_hhmm(lower_text: str) -> str | None:
    m24 = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", lower_text)
    if m24:
        return f"{int(m24.group(1)):02d}:{int(m24.group(2)):02d}"
    m12 = re.search(r"\b(1[0-2]|[1-9])(?::([0-5]\d))?\s*(am|pm)\b", lower_text)
    if m12:
        hour = int(m12.group(1))
        minute = int(m12.group(2) or 0)
        meridiem = m12.group(3)
        if meridiem == "pm" and hour != 12:
            hour += 12
        elif meridiem == "am" and hour == 12:
            hour = 0
        return f"{hour:02d}:{minute:02d}"
    return None


def _extract_course_code(text: str) -> str | None:
    match = re.search(r"\b([A-Za-z]{2,5}\s?\d{3})\b", text)
    if not match:
        return None
    raw = match.group(1).upper()
    m_split = re.match(r"([A-Z]+)\s*(\d+)", raw)
    return f"{m_split.group(1)} {m_split.group(2)}" if m_split else raw


def _extract_minutes(text: str) -> int | None:
    m_hr = re.search(r"(\d+(?:\.\d+)?)\s*(?:h|hr|hrs|hour|hours)\b", text.lower())
    if m_hr:
        return int(float(m_hr.group(1)) * 60)
    m_min = re.search(r"(\d+)\s*(?:m|min|mins|minute|minutes)\b", text.lower())
    if m_min:
        return int(m_min.group(1))
    return None
