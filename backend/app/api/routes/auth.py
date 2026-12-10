"""HTTP authentication routes: status, register, login, logout, and current user."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.dependencies import (
    extract_raw_token,
    get_app_settings,
    get_auth_service,
    limit_auth_requests,
)
from app.core.config import Settings
from app.core.exceptions import AuthenticationRequiredError
from app.models.auth import (
    AuthSessionResponse,
    AuthStatusResponse,
    LoginRequest,
    RegisterRequest,
    UserProfile,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _is_secure_transport(request: Request, settings: Settings) -> bool:
    if settings.session_cookie_secure:
        return True
    proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return request.url.scheme == "https" or proto == "https"


def _set_session_cookie(
    response: Response,
    request: Request,
    settings: Settings,
    raw_token: str,
) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=_is_secure_transport(request, settings),
        path="/",
    )


def _clear_session_cookie(
    response: Response,
    request: Request,
    settings: Settings,
) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        samesite="lax",
        secure=_is_secure_transport(request, settings),
    )


@router.get("/status", response_model=AuthStatusResponse)
def get_auth_status(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthStatusResponse:
    """Return workspace authentication requirement and active user status cleanly."""
    token = extract_raw_token(request, settings)
    return auth_service.get_status(token)


@router.post(
    "/register",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_auth_requests)],
)
def register_account(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_app_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthSessionResponse:
    """Create a user account, establish a salted scrypt credential, and start an HttpOnly session."""
    session_resp, raw_token = auth_service.register(
        payload,
        user_agent=request.headers.get("user-agent", ""),
    )
    _set_session_cookie(response, request, settings, raw_token)
    return session_resp


@router.post(
    "/login",
    response_model=AuthSessionResponse,
    dependencies=[Depends(limit_auth_requests)],
)
def login_account(
    payload: LoginRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_app_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthSessionResponse:
    """Sign in with email and password and issue a fresh session cookie."""
    session_resp, raw_token = auth_service.login(
        payload,
        user_agent=request.headers.get("user-agent", ""),
    )
    _set_session_cookie(response, request, settings, raw_token)
    return session_resp


@router.post("/logout")
def logout_account(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_app_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> dict:
    """Revoke the current session token and clear the HttpOnly session cookie."""
    token = extract_raw_token(request, settings)
    auth_service.logout(token)
    _clear_session_cookie(response, request, settings)
    return {"logged_out": True}


@router.get("/me", response_model=UserProfile)
def get_current_user(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> UserProfile:
    """Return the authenticated user's profile or raise 401 when unauthenticated."""
    token = extract_raw_token(request, settings)
    user = auth_service.authenticate_token(token)
    if user is None:
        raise AuthenticationRequiredError()
    return user
