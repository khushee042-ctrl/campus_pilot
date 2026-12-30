"""Domain dataclasses shared across CampusPilot backend and UI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


PRIORITY_LEVELS = ("Urgent", "High", "Normal", "Low")
ENERGY_LEVELS = ("Deep", "Medium", "Light")
TASK_STATUSES = ("Todo", "In Progress", "Done")
PREFERRED_WINDOWS = ("Morning", "Afternoon", "Evening", "Balanced")


@dataclass
class Task:
    """Represents an academic task, assignment, reading, or exam prep item."""

    id: int | None
    title: str
    course: str
    due_date: str  # ISO YYYY-MM-DD
    estimated_minutes: int
    remaining_minutes: int
    energy: str = "Medium"
    priority: str = "Normal"
    status: str = "Todo"
    notes: str = ""
    created_at: str = ""
    completed_at: str = ""


@dataclass
class ScheduleBlock:
    """A single time-blocked item on the student's daily or weekly timeline."""

    id: int | None
    block_date: str  # ISO YYYY-MM-DD
    start_time: str  # HH:MM (24-hour)
    end_time: str    # HH:MM (24-hour)
    title: str
    course: str
    block_type: str  # Study | Class | Break
    task_id: int | None = None
    energy: str = "Medium"
    status: str = "Planned"  # Planned | Completed | Skipped
    rationale: str = ""


@dataclass
class FixedCommitment:
    """Recurring weekly class, lab, or fixed commitment."""

    day_of_week: int  # 0=Monday .. 6=Sunday
    start_time: str
    end_time: str
    title: str
    course: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "day_of_week": self.day_of_week,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "title": self.title,
            "course": self.course,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FixedCommitment:
        return cls(
            day_of_week=int(data["day_of_week"]),
            start_time=str(data["start_time"]),
            end_time=str(data["end_time"]),
            title=str(data["title"]),
            course=str(data.get("course", "CAMPUS")),
        )


@dataclass
class StudentProfile:
    """Scheduling preferences and weekly class timetable for the student."""

    student_name: str = "Maya Lin"
    term_name: str = "Week 9 · Fall Term"
    daily_study_cap_minutes: int = 240
    session_length_minutes: int = 50
    break_minutes: int = 15
    preferred_window: str = "Afternoon"
    day_start: str = "08:30"
    day_end: str = "21:30"
    fixed_commitments: list[FixedCommitment] = field(default_factory=list)


@dataclass
class AgentActionLog:
    """Recorded agent execution with tool calls and summary."""

    id: int | None
    timestamp: str
    engine: str
    user_prompt: str
    summary: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
