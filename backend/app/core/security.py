"""Cryptographic password hashing, session token digests, and rate limiting."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import hashlib
import hmac
import math
import secrets
from threading import Lock
import time

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_KEY_LEN = 32


def hash_password(password: str) -> str:
    """Derive a salted scrypt password hash using a cryptographic random salt."""
    if not isinstance(password, str) or len(password) < 8 or len(password) > 128:
        raise ValueError("Password must be between 8 and 128 characters.")
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_KEY_LEN,
    )
    return f"scrypt${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password in constant time against a stored scrypt hash."""
    if not password or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 3 or parts[0] != "scrypt":
        return False
    try:
        salt = bytes.fromhex(parts[1])
        expected = bytes.fromhex(parts[2])
    except ValueError:
        return False
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=len(expected),
    )
    return hmac.compare_digest(derived, expected)


def generate_session_token() -> str:
    """Generate a high-entropy opaque bearer/cookie session secret."""
    return secrets.token_urlsafe(32)


def hash_session_token(raw_token: str) -> str:
    """Hash session token before SQLite persistence so raw secrets are never stored."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int = 0


class InMemoryRateLimiter:
    """Thread-safe sliding-window rate limiter keyed by client identity and bucket."""

    def __init__(self, window_seconds: int = 60) -> None:
        self._window = float(window_seconds)
        self._buckets: dict[str, deque[float]] = {}
        self._lock = Lock()

    def check_and_consume(self, key: str, limit: int) -> RateLimitDecision:
        if limit <= 0:
            return RateLimitDecision(allowed=True, limit=limit, remaining=0)
        now = time.monotonic()
        cutoff = now - self._window
        with self._lock:
            entries = self._buckets.get(key)
            if entries is None:
                entries = deque()
                self._buckets[key] = entries
            while entries and entries[0] <= cutoff:
                entries.popleft()
            if len(entries) >= limit:
                oldest = entries[0]
                retry_after = max(1, int(math.ceil(self._window - (now - oldest))))
                return RateLimitDecision(
                    allowed=False,
                    limit=limit,
                    remaining=0,
                    retry_after_seconds=retry_after,
                )
            entries.append(now)
            return RateLimitDecision(
                allowed=True,
                limit=limit,
                remaining=max(0, limit - len(entries)),
                retry_after_seconds=0,
            )

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
