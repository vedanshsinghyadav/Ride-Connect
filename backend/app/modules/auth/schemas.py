from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.config import get_settings


class RegisterRequest(BaseModel):
    email: EmailStr
    phone: str = Field(min_length=10, max_length=16)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    sap_id: str = Field(min_length=5, max_length=32)
    department: str = Field(min_length=2, max_length=100)
    campus: Literal["BIDHOLI", "KANDOLI"]
    gender: Literal["MALE", "FEMALE", "OTHER", "PREFER_NOT_TO_SAY"]
    graduation_year: int = Field(ge=2020, le=2035)

    @field_validator("email")
    @classmethod
    def validate_university_domain(cls, v: EmailStr) -> str:
        email_str = str(v).strip().lower()
        domain = email_str.split("@")[-1]
        allowed = get_settings().allowed_domains_list
        if domain not in allowed:
            raise ValueError(f"Email domain '{domain}' is not an allowed UPES domain ({', '.join(allowed)})")
        return email_str


class RegisterResponse(BaseModel):
    user_id: str
    email: str
    is_email_verified: bool
    is_verified_student: bool
    otp_sent: bool
    message: str


class VerifyOTPRequest(BaseModel):
    email: EmailStr
    channel: Literal["EMAIL", "SMS"] = "EMAIL"
    otp_code: str = Field(min_length=6, max_length=6)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    otp_code: str = Field(min_length=6, max_length=6)
    new_password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    device_info: str | None = Field(default=None, max_length=255)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str | None = None
    campus: str | None = None
    roles: list[str]
    is_email_verified: bool
    is_phone_verified: bool
    is_verified_student: bool
    account_status: str


class SessionOut(BaseModel):
    id: str
    device_info: str | None
    ip_address: str | None
    is_revoked: bool
    expires_at: datetime
    created_at: datetime


class LoginHistoryOut(BaseModel):
    id: str
    email_attempted: str
    ip_address: str | None
    succeeded: bool
    suspicious_flag: bool
    created_at: datetime
