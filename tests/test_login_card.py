"""Login card auto-appears on first open (landing + studio via initAuth).

The card logic lives in web/auth.js; these checks pin the behaviour so a
refactor cannot silently drop it: fresh visitor sees the card, a visitor who
chose guest (flag in localStorage) or is signed in does not.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUTH_JS = (ROOT / "web" / "auth.js").read_text(encoding="utf-8")
LANDING = (ROOT / "web" / "landing.html").read_text(encoding="utf-8")
APP_JS = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
LOGIN = (ROOT / "web" / "login.html").read_text(encoding="utf-8")


class LoginCardTests(unittest.TestCase):
    def test_guest_choice_is_remembered(self):
        self.assertIn('campuspilot-guest-chosen', AUTH_JS)
        self.assertIn("export function markGuestChosen", AUTH_JS)
        self.assertIn("export function guestChosen", AUTH_JS)

    def test_card_auto_shows_only_when_signed_out_and_guest_not_chosen(self):
        self.assertIn('if (!guestChosen()) openAuth("login")', AUTH_JS)
        # initAuth must check the session before auto-showing.
        init = AUTH_JS.split("export function initAuth()")[1]
        self.assertIn("const current = session();", init)
        self.assertIn("if (!current)", init)

    def test_guest_button_and_dismiss_mark_choice(self):
        self.assertIn("Continue as Guest", AUTH_JS)
        guest_handler = AUTH_JS.split('querySelector("#cp-auth-guest")')[1]
        self.assertIn("markGuestChosen()", guest_handler)
        close = AUTH_JS.split("export function closeAuth()")[1]
        self.assertIn("if (!session()) markGuestChosen();", close)

    def test_landing_and_studio_both_init_auth(self):
        self.assertIn("initAuth();", LANDING)
        self.assertIn("initAuth();", APP_JS)

    def test_login_page_guest_marks_choice(self):
        self.assertIn("markGuestChosen", LOGIN)


if __name__ == "__main__":
    unittest.main()
