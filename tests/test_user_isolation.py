"""Two-user isolation: user A's plan must never be visible to user B."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from core import storage
from core.models import Task


class UserIsolationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "test.db"
        storage.init_db(db_path=self.db, seed_if_empty=False)
        storage.ensure_user_seeded(user_id="user-a", db_path=self.db)
        storage.ensure_user_seeded(user_id="user-b", db_path=self.db)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_tasks_blocks_profile_logs_are_isolated(self) -> None:
        secret_id = storage.add_task(
            Task(
                id=None,
                title="User A Secret Assignment",
                course="CS 301",
                due_date=(date.today() + timedelta(days=1)).isoformat(),
                estimated_minutes=60,
                remaining_minutes=60,
            ),
            db_path=self.db,
            user_id="user-a",
        )

        a_titles = [t.title for t in storage.list_tasks(db_path=self.db, user_id="user-a")]
        b_titles = [t.title for t in storage.list_tasks(db_path=self.db, user_id="user-b")]
        self.assertIn("User A Secret Assignment", a_titles)
        self.assertNotIn("User A Secret Assignment", b_titles)
        # Both users got their own seeded demo semester.
        self.assertTrue(b_titles)

        # B cannot mutate or delete A's task even knowing its id.
        self.assertFalse(
            storage.update_task_status(secret_id, "Done", db_path=self.db, user_id="user-b")
        )
        self.assertIsNone(storage.defer_task(secret_id, db_path=self.db, user_id="user-b"))
        storage.delete_task(secret_id, db_path=self.db, user_id="user-b")
        self.assertIn(
            "User A Secret Assignment",
            [t.title for t in storage.list_tasks(db_path=self.db, user_id="user-a")],
        )

        # Profile + blocks + logs stay separate.
        profile_a = storage.get_profile(db_path=self.db, user_id="user-a")
        profile_a.student_name = "Only A"
        storage.save_profile(profile_a, db_path=self.db, user_id="user-a")
        self.assertEqual(
            storage.get_profile(db_path=self.db, user_id="user-a").student_name, "Only A"
        )
        self.assertNotEqual(
            storage.get_profile(db_path=self.db, user_id="user-b").student_name, "Only A"
        )
        self.assertTrue(storage.list_schedule_blocks(db_path=self.db, user_id="user-a"))
        self.assertTrue(storage.list_schedule_blocks(db_path=self.db, user_id="user-b"))

        storage.log_agent_action(
            engine="test", user_prompt="a-only", summary="s", tool_calls=[],
            db_path=self.db, user_id="user-a",
        )
        self.assertTrue(
            any(l.user_prompt == "a-only"
                for l in storage.list_agent_logs(db_path=self.db, user_id="user-a"))
        )
        self.assertFalse(
            any(l.user_prompt == "a-only"
                for l in storage.list_agent_logs(db_path=self.db, user_id="user-b"))
        )

        # Resetting B does not touch A.
        storage.seed_demo_semester(db_path=self.db, user_id="user-b")
        self.assertIn(
            "User A Secret Assignment",
            [t.title for t in storage.list_tasks(db_path=self.db, user_id="user-a")],
        )


if __name__ == "__main__":
    unittest.main()
