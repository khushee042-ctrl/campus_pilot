"""RFC 5545 iCalendar (.ics) exporter for CampusPilot study schedules."""

from __future__ import annotations

from datetime import datetime, timezone

from core.models import ScheduleBlock


def _ics_escape(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def schedule_to_ics(
    blocks: list[ScheduleBlock],
    calendar_name: str = "CampusPilot Study Plan",
    include_classes: bool = False,
) -> str:
    """Convert schedule blocks into a valid .ics calendar file string."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//CampusPilot//Academic Planner//EN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_ics_escape(calendar_name)}",
    ]

    for idx, block in enumerate(blocks, start=1):
        if not include_classes and block.block_type == "Class":
            continue
        if block.status == "Skipped":
            continue

        day_compact = block.block_date.replace("-", "")
        start_compact = block.start_time.replace(":", "") + "00"
        end_compact = block.end_time.replace(":", "") + "00"
        summary = f"[{block.course}] {block.title}"
        desc_parts = [f"Type: {block.block_type}", f"Energy: {block.energy}"]
        if block.rationale:
            desc_parts.append(f"Why: {block.rationale}")
        description = " | ".join(desc_parts)

        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:campuspilot-{day_compact}-{start_compact}-{idx}@campuspilot.local",
                f"DTSTAMP:{stamp}",
                f"DTSTART:{day_compact}T{start_compact}",
                f"DTEND:{day_compact}T{end_compact}",
                f"SUMMARY:{_ics_escape(summary)}",
                f"DESCRIPTION:{_ics_escape(description)}",
                "END:VEVENT",
            ]
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
