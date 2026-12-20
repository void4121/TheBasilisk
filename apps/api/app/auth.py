"""Local accounts: scrypt password hashing, cookie sessions, login throttling (ADR 0005).

No third-party crypto: hashlib.scrypt + secrets + hmac from the standard library.
"""
import base64
import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import config
from .models import User, UserSession, as_utc, now

COOKIE = "osint_session"
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1  # ~16 MB, ~50 ms per hash
MIN_PASSWORD = 10
USERNAME_CHARS = set("abcdefghijklmnopqrstuvwxyz0123456789_.-")
MAX_FAILS, FAIL_WINDOW = 10, 15 * 60  # per username+client, seconds


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def hash_password(password: str) -> str:
    """Return 'scrypt$N$r$p$salt$hash' for storage."""
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, dk = stored.split("$")
        if algo != "scrypt":
            return False
        got = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                             dklen=len(base64.b64decode(dk)))
        return hmac.compare_digest(got, base64.b64decode(dk))
    except (ValueError, TypeError):
        return False


def validate_credentials(username: str, password: str) -> str:
    """Normalise and check a new username/password. Returns the username; raises ValueError."""
    username = username.strip().lower()
    if not 1 <= len(username) <= 64 or not set(username) <= USERNAME_CHARS:
        raise ValueError("username: 1-64 characters of a-z, 0-9, _ . -")
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"password must be at least {MIN_PASSWORD} characters")
    return username


def user_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User)) or 0


def create_user(db: Session, username: str, password: str) -> User:
    username = validate_credentials(username, password)
    if db.scalar(select(User).where(User.username == username)):
        raise ValueError("username already exists")
    user = User(username=username, password_hash=hash_password(password))
    db.add(user)
    db.flush()
    return user


def set_password(db: Session, user: User, password: str) -> None:
    """Change a password and log out every session of that user."""
    validate_credentials(user.username, password)
    user.password_hash = hash_password(password)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Session, user: User) -> str:
    """Create a session and return the raw cookie token (only its hash is stored)."""
    token = secrets.token_urlsafe(32)
    db.execute(delete(UserSession).where(UserSession.expires_at < now()))
    db.add(UserSession(token_hash=_token_hash(token), user_id=user.id,
                       expires_at=now() + timedelta(days=config.SESSION_DAYS)))
    return token


def session_user(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    s = db.scalar(select(UserSession).where(UserSession.token_hash == _token_hash(token)))
    if s is None or as_utc(s.expires_at) < now():
        return None
    return db.get(User, s.user_id)


def end_session(db: Session, token: str | None) -> None:
    if token:
        db.execute(delete(UserSession).where(UserSession.token_hash == _token_hash(token)))


class LoginThrottle:
    """In-memory failed-login counter: MAX_FAILS per FAIL_WINDOW per (username, client)."""

    def __init__(self) -> None:
        self._fails: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def _recent(self, key: tuple[str, str]) -> deque[float]:
        q = self._fails[key]
        while q and q[0] < time.monotonic() - FAIL_WINDOW:
            q.popleft()
        return q

    def blocked(self, username: str, client: str) -> bool:
        return len(self._recent((username, client))) >= MAX_FAILS

    def failed(self, username: str, client: str) -> None:
        self._recent((username, client)).append(time.monotonic())

    def reset(self, username: str, client: str) -> None:
        self._fails.pop((username, client), None)


throttle = LoginThrottle()
