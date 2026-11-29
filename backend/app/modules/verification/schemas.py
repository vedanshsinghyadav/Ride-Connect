from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class StudentVerificationSubmit(BaseModel):
    # Private MinIO/S3 object key (never a public URL)
    id_doc_object_key: str = Field(min_length=8, max_length=512, pattern=r"^[a-zA-Z0-9/_\-.]+$")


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
