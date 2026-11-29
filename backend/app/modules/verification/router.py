from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.auth import AuditLog, StudentVerification, User, UserRole
from app.modules.auth.dependencies import get_current_user, require_roles
from app.modules.verification.schemas import (
    StudentVerificationOut,
    StudentVerificationReview,
    StudentVerificationSubmit,
)

router = APIRouter(prefix="/verification", tags=["Student Verification"])


@router.post("/student-id", response_model=StudentVerificationOut, status_code=status.HTTP_201_CREATED)
def submit_student_id(
    payload: StudentVerificationSubmit,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StudentVerificationOut:
    existing_pending = db.scalar(
        select(StudentVerification).where(
            StudentVerification.user_id == current_user.id,
            StudentVerification.status == "PENDING",
        )
    )
    if existing_pending:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A verification request is already pending")

    record = StudentVerification(
        user_id=current_user.id,
        id_doc_object_key=payload.id_doc_object_key,
        status="PENDING",
    )
    db.add(record)
    db.flush()
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="STUDENT_ID_SUBMITTED",
            entity_type="STUDENT_VERIFICATION",
            entity_id=record.id,
        )
    )
    db.commit()
    db.refresh(record)

    return StudentVerificationOut(
        id=record.id,
        user_id=record.user_id,
        status=record.status,
        rejection_reason=record.rejection_reason,
        reviewed_by=record.reviewed_by,
        reviewed_at=record.reviewed_at,
        created_at=record.created_at,
    )


@router.get("/status", response_model=list[StudentVerificationOut])
def get_my_verification_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[StudentVerificationOut]:
    rows = db.scalars(
        select(StudentVerification)
        .where(StudentVerification.user_id == current_user.id)
        .order_by(StudentVerification.created_at.desc())
    ).all()
    return [
        StudentVerificationOut(
            id=r.id,
            user_id=r.user_id,
            status=r.status,
            rejection_reason=r.rejection_reason,
            reviewed_by=r.reviewed_by,
            reviewed_at=r.reviewed_at,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/admin/pending", response_model=list[StudentVerificationOut])
def list_pending_verifications(
    _admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> list[StudentVerificationOut]:
    rows = db.scalars(
        select(StudentVerification)
        .where(StudentVerification.status == "PENDING")
        .order_by(StudentVerification.created_at.asc())
    ).all()
    return [
        StudentVerificationOut(
            id=r.id,
            user_id=r.user_id,
            status=r.status,
            rejection_reason=r.rejection_reason,
            reviewed_by=r.reviewed_by,
            reviewed_at=r.reviewed_at,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/admin/{verification_id}/review", response_model=StudentVerificationOut)
def review_student_verification(
    verification_id: str,
    payload: StudentVerificationReview,
    admin_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> StudentVerificationOut:
    record = db.get(StudentVerification, verification_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification record not found")
    if record.status != "PENDING":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Verification already reviewed")
    if payload.decision == "REJECTED" and not payload.rejection_reason:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rejection reason is required")

    record.status = payload.decision
    record.rejection_reason = payload.rejection_reason
    record.reviewed_by = admin_user.id
    record.reviewed_at = datetime.now(UTC)

    student = db.get(User, record.user_id)
    if student and payload.decision == "APPROVED":
        student.is_verified_student = True
        has_badge = any(r.role == "VERIFIED_STUDENT" for r in student.roles)
        if not has_badge:
            db.add(UserRole(user_id=student.id, role="VERIFIED_STUDENT"))

    db.add(
        AuditLog(
            actor_id=admin_user.id,
            action=f"STUDENT_VERIFICATION_{payload.decision}",
            entity_type="STUDENT_VERIFICATION",
            entity_id=record.id,
            details=f'{{"target_user_id":"{record.user_id}"}}',
        )
    )
    db.commit()
    db.refresh(record)

    return StudentVerificationOut(
        id=record.id,
        user_id=record.user_id,
        status=record.status,
        rejection_reason=record.rejection_reason,
        reviewed_by=record.reviewed_by,
        reviewed_at=record.reviewed_at,
        created_at=record.created_at,
    )
