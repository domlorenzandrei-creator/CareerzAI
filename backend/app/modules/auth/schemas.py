from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, SecretStr, field_validator

from app.modules.users.schemas import UserRead

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128  # bounds the hashing cost per request


class RegisterRequest(BaseModel):
    email: EmailStr = Field(max_length=320)
    # SecretStr: shows as '**********' in repr/logs/tracebacks instead of the real value.
    # Length is checked in the validator (clearer messages than SecretStr's built-in ones);
    # json_schema_extra keeps the limits visible in the OpenAPI docs.
    password: SecretStr = Field(
        json_schema_extra={"minLength": PASSWORD_MIN_LENGTH, "maxLength": PASSWORD_MAX_LENGTH}
    )

    @field_validator("password")
    @classmethod
    def check_password(cls, value: SecretStr) -> SecretStr:
        password = value.get_secret_value()
        if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
            raise ValueError(
                f"Password must be {PASSWORD_MIN_LENGTH}-{PASSWORD_MAX_LENGTH} characters long"
            )
        if not password.strip():
            raise ValueError("Password must not be blank")
        return value


class LoginRequest(BaseModel):
    email: EmailStr = Field(max_length=320)
    password: SecretStr = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime


class GuestSessionResponse(TokenResponse):
    user: UserRead
