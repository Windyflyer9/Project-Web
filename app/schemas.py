"""Pydantic request and response models."""

from datetime import UTC, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Email = Annotated[EmailStr, Field(max_length=254, examples=["ana@example.com"])]
# repr=False keeps the password out of reprs, so it cannot leak through logs or tracebacks.
Password = Annotated[
    str, Field(min_length=8, max_length=128, repr=False, examples=["correct horse battery"])
]


class RegisterRequest(BaseModel):
    email: Email
    password: Password


class LoginRequest(BaseModel):
    # Deliberately loose: any wrong credential gets the same 401, never a 422 hint.
    email: Annotated[str, Field(max_length=254, examples=["ana@example.com"])]
    # The upper bound stops very long inputs from being hashed.
    password: Annotated[str, Field(max_length=128, repr=False, examples=["correct horse battery"])]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def _assume_utc(cls, value: datetime) -> datetime:
        # SQLite drops the timezone; the database stores UTC, so say so explicitly.
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value
