"""Unit tests for CampusPilot core logic (storage, scheduler, agent fallback, ICS)."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from datetime import date, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path

from core import storage
from core.agent import CampusPilotAgent
from core.exporter import schedule_to_ics
from core.models import FixedCommitment, StudentProfile, Task
from core.scheduler import compute_priority_score, generate_schedule
from server import CampusPilotHandler, build_state_payload


class CampusPilotCoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_campuspilot.db"
        self.today = date(2026, 12, 30)
        storage.init_db(db_path=self.db_path, seed_if_empty=False)
        storage.seed_demo_semester(db_path=self.db_path, reference_date=self.today)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_seed_populates_realistic_tasks_and_blocks(self) -> None:
        tasks = storage.list_tasks(db_path=self.db_path)
        blocks = storage.list_schedule_blocks(db_path=self.db_path)
        self.assertGreaterEqual(len(tasks), 5)
        self.assertTrue(any(t.status == "Done" for t in tasks))
        self.assertTrue(any(b.block_type == "Study" for b in blocks))
        self.assertTrue(any(b.block_type == "Class" for b in blocks))

    def test_priority_score_ranks_overdue_and_urgent_highest(self) -> None:
        urgent_today = Task(
            id=1,
            title="Seminar memo",
            course="COGS 210",
            due_date=self.today.isoformat(),
            estimated_minutes=60,
            remaining_minutes=60,
            priority="Urgent",
        )
        later_normal = Task(
            id=2,
            title="Draft report",
            course="ENG 195",
            due_date=(self.today + timedelta(days=6)).isoformat(),
            estimated_minutes=60,
            remaining_minutes=60,
            priority="Normal",
        )
        s1, _ = compute_priority_score(urgent_today, self.today)
        s2, _ = compute_priority_score(later_normal, self.today)
        self.assertGreater(s1, s2)

    def test_scheduler_respects_disrupted_start_and_classes(self) -> None:
        profile = StudentProfile(
            daily_study_cap_minutes=180,
            session_length_minutes=50,
            break_minutes=10,
            day_start="09:00",
            day_end="20:00",
            fixed_commitments=[
                FixedCommitment(
                    day_of_week=self.today.weekday(),
                    start_time="15:00",
                    end_time="16:30",
                    title="Algorithms Lab",
                    course="CS 301",
                )
            ],
        )
        tasks = [
            Task(
                id=10,
                title="Benchmark Dijkstra",
                course="CS 301",
                due_date=(self.today + timedelta(days=1)).isoformat(),
                estimated_minutes=100,
                remaining_minutes=100,
                priority="High",
            )
        ]
        blocks, warnings = generate_schedule(
            tasks=tasks,
            profile=profile,
            start_date=self.today,
            days=2,
            disrupted_until="14:30",
        )
        self.assertEqual(warnings, [])
        day0_study = [
            b for b in blocks if b.block_date == self.today.isoformat() and b.block_type == "Study"
        ]
        for blk in day0_study:
            self.assertGreaterEqual(blk.start_time, "14:30")
            # Ensure no overlap with the 15:00-16:30 class
            overlaps_class = not (blk.end_time <= "15:00" or blk.start_time >= "16:30")
            self.assertFalse(overlaps_class, f"Study block overlapped class: {blk}")

    def test_heuristic_agent_adds_task_and_replans(self) -> None:
        agent = CampusPilotAgent(db_path=self.db_path, api_key="")
        resp = agent.run(
            "Add task MATH 240 quiz prep 45m due tomorrow",
            reference_date=self.today,
        )
        self.assertIn("Local Heuristic", resp.engine)
        tool_names = [call["tool"] for call in resp.tool_calls]
        self.assertIn("create_task", tool_names)
        self.assertIn("replan_schedule", tool_names)

        tasks = storage.list_tasks(db_path=self.db_path)
        self.assertTrue(any("quiz prep" in t.title.lower() for t in tasks))

    def test_heuristic_agent_handles_low_energy_disruption(self) -> None:
        agent = CampusPilotAgent(db_path=self.db_path, api_key="")
        resp = agent.run(
            "I'm low energy today and free after 16:00.",
            reference_date=self.today,
        )
        replan_calls = [c for c in resp.tool_calls if c["tool"] == "replan_schedule"]
        self.assertEqual(len(replan_calls), 1)
        self.assertEqual(replan_calls[0]["args"]["energy_mode"], "Low")
        self.assertEqual(replan_calls[0]["args"]["available_from_today"], "16:00")

    def test_ics_exporter_outputs_valid_calendar(self) -> None:
        blocks = storage.list_schedule_blocks(db_path=self.db_path)
        ics = schedule_to_ics(blocks)
        self.assertTrue(ics.startswith("BEGIN:VCALENDAR"))
        self.assertIn("BEGIN:VEVENT", ics)
        self.assertTrue(ics.strip().endswith("END:VCALENDAR"))

    def test_completing_study_block_updates_task_remaining_minutes(self) -> None:
        blocks = storage.list_schedule_blocks(db_path=self.db_path)
        study_block = next(b for b in blocks if b.block_type == "Study" and b.task_id is not None)
        tasks_before = {t.id: t for t in storage.list_tasks(db_path=self.db_path)}
        rem_before = tasks_before[study_block.task_id].remaining_minutes

        storage.update_block_status(study_block.id, "Completed", db_path=self.db_path)
        tasks_after = {t.id: t for t in storage.list_tasks(db_path=self.db_path)}
        rem_after = tasks_after[study_block.task_id].remaining_minutes
        self.assertLess(rem_after, rem_before)

    def test_3d_web_server_serves_index_and_api(self) -> None:
        payload = build_state_payload(db_path=self.db_path, reference_date=self.today)
        self.assertEqual(len(payload["horizon_days"]), 5)
        self.assertGreater(len(payload["tasks"]), 0)

        CampusPilotHandler.db_path = self.db_path
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), CampusPilotHandler)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as resp:
                html = resp.read().decode("utf-8")
                self.assertEqual(resp.status, 200)
                self.assertIn("CampusPilot", html)
                self.assertIn("/landing3d.js", html)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/studio") as resp:
                studio_html = resp.read().decode("utf-8")
                self.assertEqual(resp.status, 200)
                self.assertIn("Interactive 3D Study Desk", studio_html)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/landing3d.js") as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("javascript", resp.headers.get("Content-Type", ""))

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/vendor/three.module.min.js") as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("javascript", resp.headers.get("Content-Type", ""))

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/vendor/OrbitControls.js") as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("javascript", resp.headers.get("Content-Type", ""))

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state") as resp:
                state = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(resp.status, 200)
                self.assertIn("blocks", state)

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/agent",
                data=json.dumps({"prompt": "I'm low energy today."}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req) as resp:
                agent_state = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(resp.status, 200)
                self.assertIn("last_agent_response", agent_state)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
