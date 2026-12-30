"""Login/signup + guest mode: hashing, sessions, isolation, guest merge."""

import tempfile
import unittest
from pathlib import Path

from core import auth, storage
from core.models import Task


class AuthUnitTests(unittest.TestCase):
    def test_password_hash_roundtrip_and_no_plaintext(self):
        stored = auth.hash_password("correct horse battery")
        self.assertNotIn("correct horse", stored)
        self.assertTrue(auth.verify_password("correct horse battery", stored))
        self.assertFalse(auth.verify_password("wrong password", stored))
        # Same password, different salt each time.
        self.assertNotEqual(stored, auth.hash_password("correct horse battery"))

    def test_email_and_password_validation(self):
        self.assertEqual(auth.normalize_email("  Maya@College.EDU "), "maya@college.edu")
        with self.assertRaises(auth.AuthError):
            auth.normalize_email("not-an-email")
        with self.assertRaises(auth.AuthError):
            auth.validate_password("short")

    def test_session_token_hash_and_expiry(self):
        token = auth.new_session_token()
        self.assertNotEqual(token, auth.hash_session_token(token))
        self.assertFalse(auth.session_expired(auth.session_expiry()))
        self.assertTrue(auth.session_expired("2000-01-01T00:00:00+00:00"))


class AuthStorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "test.db"
        storage.init_db(db_path=self.db, seed_if_empty=False)

    def tearDown(self):
        self.tmp.cleanup()

    def _signup(self, email, password="password-123"):
        account_id = auth.new_account_user_id()
        created = storage.create_user(
            account_id, email, auth.hash_password(password), db_path=self.db
        )
        return account_id, created

    def test_signup_duplicate_email_rejected(self):
        _, created = self._signup("maya@college.edu")
        self.assertTrue(created)
        _, created_again = self._signup("maya@college.edu")
        self.assertFalse(created_again)

    def test_login_wrong_password_and_unknown_email(self):
        self._signup("maya@college.edu")
        account = storage.get_user_by_email("maya@college.edu", db_path=self.db)
        self.assertTrue(auth.verify_password_or_dummy("password-123", account["password_hash"]))
        self.assertFalse(auth.verify_password_or_dummy("nope-nope", account["password_hash"]))
        self.assertIsNone(storage.get_user_by_email("ghost@college.edu", db_path=self.db))
        self.assertFalse(auth.verify_password_or_dummy("password-123", None))

    def test_session_lifecycle_logout_invalidates(self):
        account_id, _ = self._signup("maya@college.edu")
        token = auth.new_session_token()
        storage.create_session(
            auth.hash_session_token(token), account_id, auth.session_expiry(), db_path=self.db
        )
        session = storage.get_session(auth.hash_session_token(token), db_path=self.db)
        self.assertEqual(session["user_id"], account_id)
        storage.delete_session(auth.hash_session_token(token), db_path=self.db)
        self.assertIsNone(storage.get_session(auth.hash_session_token(token), db_path=self.db))

    def test_account_isolated_from_other_account_and_guest(self):
        acct_a, _ = self._signup("a@college.edu")
        acct_b, _ = self._signup("b@college.edu")
        guest = "guest-uuid-1234"
        for user_id in (acct_a, acct_b, guest):
            storage.ensure_user_seeded(user_id=user_id, db_path=self.db)
        storage.add_task(
            Task(id=None, title="A only task", course="CS 301", due_date="2027-01-10",
                 estimated_minutes=60, remaining_minutes=60),
            db_path=self.db, user_id=acct_a,
        )
        titles_a = [t.title for t in storage.list_tasks(db_path=self.db, user_id=acct_a)]
        titles_b = [t.title for t in storage.list_tasks(db_path=self.db, user_id=acct_b)]
        titles_g = [t.title for t in storage.list_tasks(db_path=self.db, user_id=guest)]
        self.assertIn("A only task", titles_a)
        self.assertNotIn("A only task", titles_b)
        self.assertNotIn("A only task", titles_g)

    def test_signup_merge_moves_guest_plan_to_account(self):
        guest = "guest-uuid-5678"
        storage.ensure_user_seeded(user_id=guest, db_path=self.db)
        storage.add_task(
            Task(id=None, title="Guest-made task", course="MATH 240", due_date="2027-01-10",
                 estimated_minutes=45, remaining_minutes=45),
            db_path=self.db, user_id=guest,
        )
        account_id, _ = self._signup("maya@college.edu")
        moved = storage.reassign_user_data(guest, account_id, db_path=self.db)
        self.assertTrue(moved)
        titles = [t.title for t in storage.list_tasks(db_path=self.db, user_id=account_id)]
        self.assertIn("Guest-made task", titles)
        # Guest scope is now empty (a fresh demo would seed on next visit).
        self.assertEqual(storage.list_tasks(db_path=self.db, user_id=guest), [])


if __name__ == "__main__":
    unittest.main()
