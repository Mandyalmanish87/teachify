"""Authentication, password verification, and session lifecycle orchestration."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
from uuid import uuid4

from app.core.config import Settings
from app.core.exceptions import InvalidCredentialsError
from app.core.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.db.auth_repository import AuthRepository
from app.models.auth import (
    AuthSessionResponse,
    AuthStatusResponse,
    LoginRequest,
    RegisterRequest,
    UserProfile,
)

_logger = logging.getLogger("ai_learning_studio.auth")


class AuthService:
    """Manages user registration, login, session verification, and logout."""

    def __init__(self, settings: Settings, repository: AuthRepository) -> None:
        self.settings = settings
        self.repository = repository

    def register(
        self,
        payload: RegisterRequest,
        *,
        user_agent: str = "",
    ) -> tuple[AuthSessionResponse, str]:
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        user_id = f"usr_{uuid4().hex[:16]}"
        pw_hash = hash_password(payload.password)

        user = self.repository.create_user(
            user_id=user_id,
            email=payload.email,
            display_name=payload.display_name,
            password_hash=pw_hash,
            now=now_iso,
        )
        raw_token = generate_session_token()
        expires_iso = (now_dt + timedelta(hours=self.settings.session_ttl_hours)).isoformat()
        self.repository.create_session(
            token_hash=hash_session_token(raw_token),
            user_id=user.id,
            created_at=now_iso,
            expires_at=expires_iso,
            user_agent=user_agent,
        )
        _logger.info("Registered new account %s", user.id, extra={"event": "auth_register"})
        return (
            AuthSessionResponse(
                authenticated=True,
                auth_required=self.settings.auth_required,
                user=user.to_profile(),
                expires_at=expires_iso,
            ),
            raw_token,
        )

    def login(
        self,
        payload: LoginRequest,
        *,
        user_agent: str = "",
    ) -> tuple[AuthSessionResponse, str]:
        user = self.repository.get_user_by_email(payload.email)
        if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
            _logger.warning("Failed sign-in attempt", extra={"event": "auth_login_failed"})
            raise InvalidCredentialsError()

        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        raw_token = generate_session_token()
        expires_iso = (now_dt + timedelta(hours=self.settings.session_ttl_hours)).isoformat()
        self.repository.create_session(
            token_hash=hash_session_token(raw_token),
            user_id=user.id,
            created_at=now_iso,
            expires_at=expires_iso,
            user_agent=user_agent,
        )
        _logger.info("User signed in %s", user.id, extra={"event": "auth_login_success"})
        return (
            AuthSessionResponse(
                authenticated=True,
                auth_required=self.settings.auth_required,
                user=user.to_profile(),
                expires_at=expires_iso,
            ),
            raw_token,
        )

    def authenticate_token(self, raw_token: str | None) -> UserProfile | None:
        if not raw_token or not raw_token.strip():
            return None
        now_iso = datetime.now(timezone.utc).isoformat()
        return self.repository.get_active_session_user(
            hash_session_token(raw_token.strip()),
            now_iso,
        )

    def logout(self, raw_token: str | None) -> None:
        if raw_token and raw_token.strip():
            now_iso = datetime.now(timezone.utc).isoformat()
            self.repository.revoke_session(hash_session_token(raw_token.strip()), now_iso)
            _logger.info("Session revoked on sign-out", extra={"event": "auth_logout"})

    def get_status(self, raw_token: str | None) -> AuthStatusResponse:
        user = self.authenticate_token(raw_token)
        return AuthStatusResponse(
            auth_required=self.settings.auth_required,
            authenticated=user is not None,
            environment=self.settings.environment,
            user=user,
        )
