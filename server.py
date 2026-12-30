"""Zero-dependency Python stdlib HTTP server for the CampusPilot 3D Web Studio.

Per-user isolation: guests send an anonymous per-browser UUID in the
``X-CampusPilot-User`` header (``?u=`` query param for the .ics download link);
logged-in users send a server-issued session token as
``Authorization: Bearer <token>`` (``?s=`` for the .ics download only) and
their data is scoped to the account id. All data lives in Supabase (when
configured) or SQLite.
"""

from __future__ import annotations

import argparse
import gzip
import json
import mimetypes
import os
import re
import socket
import threading
import time
from dataclasses import asdict
from datetime import date, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from core import auth, storage
from core.agent import CampusPilotAgent
from core.exporter import schedule_to_ics
from core.models import FixedCommitment, Task
from core.scheduler import compute_priority_score, generate_schedule


WEB_DIR = Path(__file__).resolve().parent / "web"


def build_state_payload(
    db_path: Path | str | None = None,
    warnings: list[str] | None = None,
    reference_date: date | None = None,
    user_id: str = storage.DEFAULT_USER_ID,
) -> dict[str, Any]:
    """Assemble one user's CampusPilot workspace state for the 3D web frontend."""
    today = reference_date or date.today()
    profile = storage.get_profile(db_path=db_path, user_id=user_id)
    tasks = storage.list_tasks(db_path=db_path, user_id=user_id)
    blocks = storage.list_schedule_blocks(db_path=db_path, user_id=user_id)
    logs = storage.list_agent_logs(limit=6, db_path=db_path, user_id=user_id)

    enriched_tasks = []
    for t in tasks:
        item = asdict(t)
        if t.status != "Done":
            score, reason = compute_priority_score(t, reference_date=today)
        else:
            score, reason = 0.0, "Completed"
        item["priority_score"] = score
        item["priority_reason"] = reason
        enriched_tasks.append(item)

    enriched_tasks.sort(key=lambda x: (1 if x["status"] == "Done" else 0, -x["priority_score"], x["due_date"]))

    return {
        "today": today.isoformat(),
        "horizon_days": [(today + timedelta(days=i)).isoformat() for i in range(5)],
        "profile": {
            "student_name": profile.student_name,
            "term_name": profile.term_name,
            "daily_study_cap_minutes": profile.daily_study_cap_minutes,
            "session_length_minutes": profile.session_length_minutes,
            "break_minutes": profile.break_minutes,
            "preferred_window": profile.preferred_window,
            "day_start": profile.day_start,
            "day_end": profile.day_end,
            "fixed_commitments": [c.to_dict() for c in profile.fixed_commitments],
        },
        "tasks": enriched_tasks,
        "blocks": [asdict(b) for b in blocks],
        "agent_logs": [asdict(log) for log in logs],
        "warnings": warnings or [],
        "gemini_env_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "database": "supabase" if storage.supabase_backend.is_configured() else "sqlite",
    }


# Simple in-memory login throttle: max failed attempts per (ip, email).
_LOGIN_FAILURES: dict[str, list[float]] = {}
_LOGIN_LOCK = threading.Lock()
_LOGIN_MAX_FAILURES = 10
_LOGIN_WINDOW_SECONDS = 600


def _login_throttled(key: str) -> bool:
    now = time.time()
    with _LOGIN_LOCK:
        attempts = [t for t in _LOGIN_FAILURES.get(key, []) if now - t < _LOGIN_WINDOW_SECONDS]
        _LOGIN_FAILURES[key] = attempts
        return len(attempts) >= _LOGIN_MAX_FAILURES


def _record_login_failure(key: str) -> None:
    with _LOGIN_LOCK:
        _LOGIN_FAILURES.setdefault(key, []).append(time.time())


def _clear_login_failures(key: str) -> None:
    with _LOGIN_LOCK:
        _LOGIN_FAILURES.pop(key, None)


class CampusPilotHandler(BaseHTTPRequestHandler):
    """Serves static 3D web assets and JSON API endpoints backed by SQLite."""

    db_path: Path | str | None = None

    def _session_token(self) -> str:
        header = self.headers.get("Authorization", "").strip()
        if header.lower().startswith("bearer "):
            return header[7:].strip()
        token = self.headers.get("X-CampusPilot-Session", "").strip()
        if token:
            return token
        # ?s= only so the .ics download link can carry the session.
        return parse_qs(urlparse(self.path).query).get("s", [""])[0].strip()

    def _account(self) -> dict[str, Any] | None:
        """Logged-in account for the session token, else None (guest)."""
        token = self._session_token()
        if not token:
            return None
        session = storage.get_session(auth.hash_session_token(token), db_path=self.db_path)
        if not session or auth.session_expired(str(session.get("expires_at", ""))):
            return None
        return storage.get_user_by_id(str(session["user_id"]), db_path=self.db_path)

    def _guest_id(self) -> str:
        """Anonymous per-browser user id from header (or ?u= for download links)."""
        raw = self.headers.get("X-CampusPilot-User", "").strip()
        if not raw:
            raw = parse_qs(urlparse(self.path).query).get("u", [""])[0].strip()
        if re.fullmatch(r"[A-Za-z0-9-]{8,64}", raw) and not raw.startswith("acct-"):
            return raw
        return storage.DEFAULT_USER_ID

    def _user_id(self) -> str:
        account = self._account()
        if account:
            return str(account["user_id"])
        return self._guest_id()

    def _session_rejected(self) -> bool:
        """True when a token was sent but is invalid/expired (not a guest)."""
        return bool(self._session_token()) and self._account() is None

    def log_message(self, format: str, *args: Any) -> None:
        return  # Keep console clean during demos

    def _send_bytes(
        self,
        data: bytes,
        content_type: str,
        cache_header: str,
        status: int = HTTPStatus.OK,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        accept_enc = self.headers.get("Accept-Encoding", "")
        use_gzip = "gzip" in accept_enc.lower() and len(data) > 512
        body = gzip.compress(data, compresslevel=6) if use_gzip else data

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", cache_header)
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        self._send_bytes(body, "application/json; charset=utf-8", "no-store", status=status)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw.strip() else {}

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/auth/me":
            account = self._account()
            if account:
                self._send_json({
                    "authenticated": True,
                    "email": account["email"],
                    "user_id": account["user_id"],
                })
            elif self._session_token():
                self._send_json({"authenticated": False, "guest": True},
                                status=HTTPStatus.UNAUTHORIZED)
            else:
                self._send_json({"authenticated": False, "guest": True})
            return

        if path.startswith("/api/") and self._session_rejected():
            self._send_json({"error": "Session expired. Please log in again."},
                            status=HTTPStatus.UNAUTHORIZED)
            return

        if path == "/api/state":
            user_id = self._user_id()
            storage.ensure_user_seeded(user_id=user_id, db_path=self.db_path)
            self._send_json(build_state_payload(db_path=self.db_path, user_id=user_id))
            return

        if path == "/api/export.ics":
            user_id = self._user_id()
            storage.ensure_user_seeded(user_id=user_id, db_path=self.db_path)
            profile = storage.get_profile(db_path=self.db_path, user_id=user_id)
            blocks = storage.list_schedule_blocks(db_path=self.db_path, user_id=user_id)
            ics = schedule_to_ics(blocks, calendar_name=f"CampusPilot ({profile.student_name})")
            raw = ics.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/calendar; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="campuspilot-study-plan.ics"')
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        # Serve static files from web/
        if path in ("/", "", "/landing"):
            rel = "landing.html"
        elif path in ("/studio", "/app"):
            rel = "index.html"
        elif path in ("/login", "/signin"):
            rel = "login.html"
        else:
            rel = path.lstrip("/")
        target = (WEB_DIR / rel).resolve()
        if not str(target).startswith(str(WEB_DIR.resolve())) or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return

        mime, _ = mimetypes.guess_type(str(target))
        ext = target.suffix.lower()
        explicit_mimes = {
            ".js": "application/javascript",
            ".mjs": "application/javascript",
            ".css": "text/css",
            ".html": "text/html",
            ".json": "application/json",
        }
        content_type = explicit_mimes.get(ext, mime or "application/octet-stream")
        cache_header = "public, max-age=86400" if "/vendor/" in path else "no-cache"
        data = target.read_bytes()
        self._send_bytes(data, f"{content_type}; charset=utf-8", cache_header)

    def _issue_session(self, account: dict[str, Any], status: int = HTTPStatus.OK) -> None:
        token = auth.new_session_token()
        storage.create_session(
            auth.hash_session_token(token),
            str(account["user_id"]),
            auth.session_expiry(),
            db_path=self.db_path,
        )
        self._send_json(
            {
                "authenticated": True,
                "token": token,
                "email": account["email"],
                "user_id": account["user_id"],
            },
            status=status,
        )

    def _handle_auth(self, path: str, body: dict[str, Any]) -> None:
        if path == "/api/auth/logout":
            token = self._session_token()
            if token:
                storage.delete_session(auth.hash_session_token(token), db_path=self.db_path)
            self._send_json({"ok": True, "authenticated": False, "guest": True})
            return

        try:
            email = auth.normalize_email(str(body.get("email", "")))
            password = auth.validate_password(str(body.get("password", "")))
        except auth.AuthError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/auth/signup":
            account_id = auth.new_account_user_id()
            created = storage.create_user(
                account_id, email, auth.hash_password(password), db_path=self.db_path
            )
            if not created:
                self._send_json(
                    {"error": "An account with this email already exists. Try logging in."},
                    status=HTTPStatus.CONFLICT,
                )
                return
            # Bring the guest plan along: move guest rows into the new account.
            guest_id = str(body.get("guest_user_id", "")).strip()
            merged = False
            if re.fullmatch(r"[A-Za-z0-9-]{8,64}", guest_id) and not guest_id.startswith("acct-"):
                merged = storage.reassign_user_data(guest_id, account_id, db_path=self.db_path)
            if not merged:
                storage.ensure_user_seeded(user_id=account_id, db_path=self.db_path)
            self._issue_session(
                {"user_id": account_id, "email": email}, status=HTTPStatus.CREATED
            )
            return

        # Login: generic error + throttle; never reveal whether email exists.
        throttle_key = f"{self.client_address[0]}|{email}"
        if _login_throttled(throttle_key):
            self._send_json(
                {"error": "Too many failed attempts. Wait a few minutes and try again."},
                status=HTTPStatus.TOO_MANY_REQUESTS,
            )
            return
        account = storage.get_user_by_email(email, db_path=self.db_path)
        stored_hash = str(account["password_hash"]) if account else None
        if not auth.verify_password_or_dummy(password, stored_hash):
            _record_login_failure(throttle_key)
            self._send_json(
                {"error": "Email or password is incorrect."},
                status=HTTPStatus.UNAUTHORIZED,
            )
            return
        _clear_login_failures(throttle_key)
        storage.ensure_user_seeded(user_id=str(account["user_id"]), db_path=self.db_path)
        self._issue_session(account)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json_body()
        except json.JSONDecodeError:
            self._send_json({"error": "Invalid JSON body"}, status=HTTPStatus.BAD_REQUEST)
            return

        today = date.today()

        if path in ("/api/auth/signup", "/api/auth/login", "/api/auth/logout"):
            self._handle_auth(path, body)
            return

        if path.startswith("/api/") and self._session_rejected():
            self._send_json({"error": "Session expired. Please log in again."},
                            status=HTTPStatus.UNAUTHORIZED)
            return

        user_id = self._user_id()
        storage.ensure_user_seeded(user_id=user_id, db_path=self.db_path)

        if path == "/api/tasks":
            title = str(body.get("title", "")).strip()
            if not title:
                self._send_json({"error": "Task title is required"}, status=HTTPStatus.BAD_REQUEST)
                return
            est = max(15, min(480, int(body.get("estimated_minutes", 60))))
            due = str(body.get("due_date") or (today + timedelta(days=2)).isoformat())
            storage.add_task(
                Task(
                    id=None,
                    title=title,
                    course=str(body.get("course") or "GENERAL").strip().upper(),
                    due_date=due,
                    estimated_minutes=est,
                    remaining_minutes=est,
                    energy=str(body.get("energy") or "Medium"),
                    priority=str(body.get("priority") or "Normal"),
                    status="Todo",
                    notes=str(body.get("notes") or "").strip(),
                ),
                db_path=self.db_path, user_id=user_id,
            )
            warnings: list[str] = []
            if body.get("auto_replan", True):
                profile = storage.get_profile(db_path=self.db_path, user_id=user_id)
                blocks, warnings = generate_schedule(storage.list_tasks(db_path=self.db_path, user_id=user_id), profile, start_date=today, days=5)
                storage.replace_schedule_blocks(blocks, db_path=self.db_path, user_id=user_id)
            self._send_json(build_state_payload(db_path=self.db_path, user_id=user_id, warnings=warnings))
            return

        if path == "/api/tasks/status":
            task_id = int(body["task_id"])
            status = str(body["status"])
            storage.update_task_status(task_id, status, db_path=self.db_path, user_id=user_id)
            self._send_json(build_state_payload(db_path=self.db_path, user_id=user_id))
            return

        if path == "/api/tasks/defer":
            task_id = int(body["task_id"])
            extra = int(body.get("extra_days", 1))
            storage.defer_task(task_id, extra_days=extra, db_path=self.db_path, user_id=user_id)
            profile = storage.get_profile(db_path=self.db_path, user_id=user_id)
            blocks, warnings = generate_schedule(storage.list_tasks(db_path=self.db_path, user_id=user_id), profile, start_date=today, days=5)
            storage.replace_schedule_blocks(blocks, db_path=self.db_path, user_id=user_id)
            self._send_json(build_state_payload(db_path=self.db_path, user_id=user_id, warnings=warnings))
            return

        if path == "/api/tasks/delete":
            task_id = int(body["task_id"])
            storage.delete_task(task_id, db_path=self.db_path, user_id=user_id)
            self._send_json(build_state_payload(db_path=self.db_path, user_id=user_id))
            return

        if path == "/api/blocks/status":
            block_id = int(body["block_id"])
            status = str(body["status"])
            storage.update_block_status(block_id, status, db_path=self.db_path, user_id=user_id)
            self._send_json(build_state_payload(db_path=self.db_path, user_id=user_id))
            return

        if path == "/api/replan":
            profile = storage.get_profile(db_path=self.db_path, user_id=user_id)
            tasks = storage.list_tasks(db_path=self.db_path, user_id=user_id)
            blocks, warnings = generate_schedule(tasks, profile, start_date=today, days=5)
            storage.replace_schedule_blocks(blocks, db_path=self.db_path, user_id=user_id)
            self._send_json(build_state_payload(db_path=self.db_path, user_id=user_id, warnings=warnings))
            return

        if path == "/api/agent":
            prompt = str(body.get("prompt", "")).strip()
            if not prompt:
                self._send_json({"error": "Prompt is required"}, status=HTTPStatus.BAD_REQUEST)
                return
            api_key = str(body.get("api_key") or "").strip() or None
            agent = CampusPilotAgent(db_path=self.db_path, user_id=user_id, api_key=api_key)
            resp = agent.run(prompt, reference_date=today)
            payload = build_state_payload(db_path=self.db_path, user_id=user_id, warnings=resp.warnings)
            payload["last_agent_response"] = asdict(resp)
            self._send_json(payload)
            return

        if path == "/api/profile":
            profile = storage.get_profile(db_path=self.db_path, user_id=user_id)
            profile.student_name = str(body.get("student_name") or profile.student_name).strip()
            profile.term_name = str(body.get("term_name") or profile.term_name).strip()
            profile.daily_study_cap_minutes = int(body.get("daily_study_cap_minutes", profile.daily_study_cap_minutes))
            profile.session_length_minutes = int(body.get("session_length_minutes", profile.session_length_minutes))
            profile.break_minutes = int(body.get("break_minutes", profile.break_minutes))
            profile.preferred_window = str(body.get("preferred_window") or profile.preferred_window)
            profile.day_start = str(body.get("day_start") or profile.day_start)
            profile.day_end = str(body.get("day_end") or profile.day_end)
            if "fixed_commitments" in body:
                profile.fixed_commitments = [
                    FixedCommitment.from_dict(item) for item in body["fixed_commitments"]
                ]
            storage.save_profile(profile, db_path=self.db_path, user_id=user_id)
            blocks, warnings = generate_schedule(
                storage.list_tasks(db_path=self.db_path, user_id=user_id), profile, start_date=today, days=5
            )
            storage.replace_schedule_blocks(blocks, db_path=self.db_path, user_id=user_id)
            self._send_json(build_state_payload(db_path=self.db_path, user_id=user_id, warnings=warnings))
            return

        if path == "/api/reset":
            storage.seed_demo_semester(db_path=self.db_path, user_id=user_id, reference_date=today)
            self._send_json(build_state_payload(db_path=self.db_path, user_id=user_id))
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Unknown API endpoint")


def _detect_lan_ips() -> list[str]:
    ips: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                ips.append(ip)
    except OSError:
        pass
    return ips


def run_server(host: str = "0.0.0.0", port: int = 8080, db_path: Path | str | None = None) -> None:
    storage.init_db(db_path=db_path, seed_if_empty=True)
    CampusPilotHandler.db_path = db_path
    server = ThreadingHTTPServer((host, port), CampusPilotHandler)
    print(f"CampusPilot 3D Studio listening on {host}:{port}")
    print(f"  Local:       http://127.0.0.1:{port}")
    if host == "0.0.0.0":
        for ip in _detect_lan_ips():
            print(f"  Other phones (same Wi-Fi/hotspot): http://{ip}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down CampusPilot.")
    finally:
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run CampusPilot 3D Web Studio")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8080")))
    args = parser.parse_args()
    run_server(host=args.host, port=args.port)
