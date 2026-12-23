"""Password hashing and session helpers. Plain-text passwords are never stored or logged."""

from functools import cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Request

# argon2-cffi defaults follow the RFC 9106 low-memory recommendation (Argon2id).
_hasher = PasswordHasher()

SESSION_USER_KEY = "user_id"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


@cache
def _dummy_hash() -> str:
    return hash_password("dummy password used only to spend the same time")


def burn_verify_time(password: str) -> None:
    """Run one Argon2 verification for an unknown email, so login takes the same time
    whether or not the account exists (no account enumeration by timing)."""
    verify_password(_dummy_hash(), password)


def start_session(request: Request, user_id: int) -> None:
    request.session.clear()
    request.session[SESSION_USER_KEY] = user_id


def end_session(request: Request) -> None:
    request.session.clear()
