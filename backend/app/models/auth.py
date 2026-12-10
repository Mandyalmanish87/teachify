"""Pydantic request and response schemas for authentication and user isolation."""

from pydantic import BaseModel, Field, field_validator


def normalize_email(value: str) -> str:
    cleaned = value.strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
        raise ValueError("Please provide a valid email address.")
    if len(cleaned) > 254:
        raise ValueError("Email address is too long.")
    return cleaned


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)
    display_name: str = Field(default="", max_length=100)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, val: str) -> str:
        return normalize_email(val)

    @field_validator("display_name")
    @classmethod
    def _clean_name(cls, val: str) -> str:
        return val.strip()[:100]


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, val: str) -> str:
        return normalize_email(val)


class UserProfile(BaseModel):
    id: str
    email: str
    display_name: str
    is_active: bool = True
    created_at: str


class AuthStatusResponse(BaseModel):
    auth_required: bool
    authenticated: bool
    environment: str
    user: UserProfile | None = None


class AuthSessionResponse(BaseModel):
    authenticated: bool = True
    auth_required: bool
    user: UserProfile
    expires_at: str
