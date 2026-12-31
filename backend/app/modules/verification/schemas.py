from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class StudentVerificationReview(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    rejection_reason: str | None = Field(default=None, max_length=500)


class StudentVerificationOut(BaseModel):
    id: str
    user_id: str
    status: str
    rejection_reason: str | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    created_at: datetime


class ApplicantOut(BaseModel):
    """What the student said at registration, for an admin to compare with the ID photo."""

    full_name: str
    email: str
    is_email_verified: bool
    gender: str
    department: str
    campus: str
    graduation_year: int


class PendingVerificationOut(StudentVerificationOut):
    student: ApplicantOut
