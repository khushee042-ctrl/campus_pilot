"""Email/password accounts + opaque server-side sessions for CampusPilot.

Passwords are hashed with PBKDF2-HMAC-SHA256 and a per-user random salt;
plaintext is never stored or logged. Session tokens are random opaque
strings; only their SHA-256 hash is stored server-side, so a database leak
does not hand out usable sessions. Guest mode is unchanged: the anonymous
per-browser UUID keeps working exactly as before.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

PBKDF2_ITERATIONS = 240_000
SESSION_DAYS = 30
MIN_PASSWORD_LEN = 8
MAX_PASSWORD_LEN = 200

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthError(ValueError):
    """User-facing auth failure (message is safe to show)."""


def normalize_email(raw: str) -> str:
    email = str(raw or "").strip().lower()
    if len(email) > 254 or not _EMAIL_RE.match(email):
        raise AuthError("Enter a valid email address.")
    return email


def validate_password(raw: str) -> str:
    password = str(raw or "")
    if len(password) < MIN_PASSWORD_LEN:
        raise AuthError(f"Password must be at least {MIN_PASSWORD_LEN} characters.")
    if len(password) > MAX_PASSWORD_LEN:
        raise AuthError("Password is too long.")
    return password


def hash_password(password: str) -> str:
    """Return 'pbkdf2_sha256$iterations$salt_hex$hash_hex'."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt_hex, hash_hex = stored.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            str(password or "").encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations),
        )
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(digest.hex(), hash_hex)


# A valid-format hash so login timing does not reveal whether an email exists.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(24))


def verify_password_or_dummy(password: str, stored: str | None) -> bool:
    """Verify against the real hash, or burn the same time on a dummy one."""
    if stored:
        return verify_password(password, stored)
    verify_password(password, _DUMMY_HASH)
    return False


def new_account_user_id() -> str:
    """Data-scoping id for an account; distinct from guest UUIDs."""
    return "acct-" + uuid.uuid4().hex


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def session_expiry() -> str:
    return (datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)).isoformat(
        timespec="seconds"
    )


def session_expired(expires_at: str) -> bool:
    try:
        expiry = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
    except ValueError:
        return True
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) >= expiry
