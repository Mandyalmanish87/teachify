"""SQLite persistence layer for users and hashed opaque sessions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sqlite3

from app.core.exceptions import AccountExistsError
from app.db.database import get_connection
from app.models.auth import UserProfile


@dataclass(frozen=True)
class StoredUser:
    id: str
    email: str
    display_name: str
    password_hash: str
    is_active: bool
    created_at: str
    updated_at: str

    def to_profile(self) -> UserProfile:
        return UserProfile(
            id=self.id,
            email=self.email,
            display_name=self.display_name,
            is_active=self.is_active,
            created_at=self.created_at,
        )


class AuthRepository:
    """Data access for user accounts and hashed session records."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def create_user(
        self,
        *,
        user_id: str,
        email: str,
        display_name: str,
        password_hash: str,
        now: str,
    ) -> StoredUser:
        normalized_email = email.strip().lower()
        effective_name = display_name.strip() or normalized_email.split("@", 1)[0]
        try:
            with get_connection(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO users (id, email, display_name, password_hash, is_active, created_at, updated_at)
                    VALUES (?, ?, ?, ?, 1, ?, ?)
                    """,
                    (user_id, normalized_email, effective_name, password_hash, now, now),
                )
        except sqlite3.IntegrityError as exc:
            raise AccountExistsError(normalized_email) from exc
        return StoredUser(
            id=user_id,
            email=normalized_email,
            display_name=effective_name,
            password_hash=password_hash,
            is_active=True,
            created_at=now,
            updated_at=now,
        )

    def get_user_by_email(self, email: str) -> StoredUser | None:
        normalized_email = email.strip().lower()
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT id, email, display_name, password_hash, is_active, created_at, updated_at
                FROM users
                WHERE email = ?
                """,
                (normalized_email,),
            ).fetchone()
        return self._row_to_user(row) if row else None

    def get_user_by_id(self, user_id: str) -> StoredUser | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT id, email, display_name, password_hash, is_active, created_at, updated_at
                FROM users
                WHERE id = ?
                """,
                (user_id,),
            ).fetchone()
        return self._row_to_user(row) if row else None

    def create_session(
        self,
        *,
        token_hash: str,
        user_id: str,
        created_at: str,
        expires_at: str,
        user_agent: str = "",
    ) -> None:
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO user_sessions (token_hash, user_id, created_at, expires_at, revoked_at, user_agent)
                VALUES (?, ?, ?, ?, NULL, ?)
                """,
                (token_hash, user_id, created_at, expires_at, user_agent[:240]),
            )

    def get_active_session_user(self, token_hash: str, now_iso: str) -> UserProfile | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT
                    u.id,
                    u.email,
                    u.display_name,
                    u.is_active,
                    u.created_at,
                    s.expires_at,
                    s.revoked_at
                FROM user_sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
        if row is None:
            return None
        if row["revoked_at"] is not None:
            return None
        if int(row["is_active"]) != 1:
            return None
        if str(row["expires_at"]) <= now_iso:
            return None
        return UserProfile(
            id=row["id"],
            email=row["email"],
            display_name=row["display_name"],
            is_active=True,
            created_at=row["created_at"],
        )

    def revoke_session(self, token_hash: str, now_iso: str) -> None:
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE user_sessions
                SET revoked_at = ?
                WHERE token_hash = ? AND revoked_at IS NULL
                """,
                (now_iso, token_hash),
            )

    @staticmethod
    def _row_to_user(row: sqlite3.Row) -> StoredUser:
        return StoredUser(
            id=row["id"],
            email=row["email"],
            display_name=row["display_name"],
            password_hash=row["password_hash"],
            is_active=bool(row["is_active"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
