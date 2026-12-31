from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.rate_limit import rate_limiter
from app.core.security import decrypt_bytes, encrypt_bytes
from app.models.auth import AuditLog, StudentIdDocument, StudentVerification, User, UserRole
from app.modules.auth.dependencies import get_current_user, require_confirmed_email, require_roles
from app.modules.notifications.service import notify
from app.modules.verification.schemas import (
    ApplicantOut,
    PendingVerificationOut,
    StudentVerificationOut,
    StudentVerificationReview,
)

router = APIRouter(prefix="/verification", tags=["Student Verification"])

MAX_PHOTO_BYTES = 5 * 1024 * 1024


def _photo_type(data: bytes) -> str | None:
    """The image type judged from the file itself; the name and type sent with an upload can be anything."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _to_out(record: StudentVerification) -> StudentVerificationOut:
    return StudentVerificationOut.model_validate(record, from_attributes=True)


@router.post("/student-id", response_model=StudentVerificationOut, status_code=status.HTTP_201_CREATED)
def submit_student_id(
    file: UploadFile,
    current_user: User = Depends(require_confirmed_email),
    db: Session = Depends(get_db),
) -> StudentVerificationOut:
    """Upload a photo of a student ID. Only admins can see it, and it is deleted once they decide."""
    if current_user.is_verified_student:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Student ID already approved")
    rate_limiter.check(f"student-id:{current_user.id}", max_requests=10, window_seconds=3600)
    data = file.file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=413, detail="Photo must be 5 MB or smaller")
    content_type = _photo_type(data)
    if not content_type:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Photo must be a JPEG, PNG or WebP image"
        )

    record = StudentVerification(user_id=current_user.id, status="PENDING")
    db.add(record)
    try:
        db.flush()
    except IntegrityError as exc:
        # The uq_student_verification_pending index allows one waiting request per student.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="A verification request is already pending"
        ) from exc
    db.add_all(
        [
            StudentIdDocument(verification_id=record.id, content_type=content_type, data_encrypted=encrypt_bytes(data)),
            AuditLog(
                actor_id=current_user.id,
                action="STUDENT_ID_SUBMITTED",
                entity_type="STUDENT_VERIFICATION",
                entity_id=record.id,
            ),
        ]
    )
    db.commit()
    return _to_out(record)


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
    return [_to_out(r) for r in rows]


@router.get("/admin/pending", response_model=list[PendingVerificationOut])
def list_pending_verifications(
    _admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> list[PendingVerificationOut]:
    rows = db.scalars(
        select(StudentVerification)
        .where(StudentVerification.status == "PENDING")
        .options(joinedload(StudentVerification.user).joinedload(User.profile))
        .order_by(StudentVerification.created_at.asc())
    ).all()
    return [
        PendingVerificationOut(
            **_to_out(r).model_dump(),
            student=ApplicantOut(
                full_name=r.user.profile.full_name,
                email=r.user.email,
                is_email_verified=r.user.is_email_verified,
                gender=r.user.profile.gender,
                department=r.user.profile.department,
                campus=r.user.profile.campus,
                graduation_year=r.user.profile.graduation_year,
            ),
        )
        for r in rows
        if r.user.profile
    ]


@router.get("/admin/{verification_id}/document", response_class=Response)
def view_student_id(
    verification_id: str,
    admin_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> Response:
    document = db.get(StudentIdDocument, verification_id)
    if not document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No ID photo is held for this request")
    db.add(
        AuditLog(
            actor_id=admin_user.id,
            action="STUDENT_ID_VIEWED",
            entity_type="STUDENT_VERIFICATION",
            entity_id=verification_id,
        )
    )
    db.commit()
    return Response(
        decrypt_bytes(document.data_encrypted),
        media_type=document.content_type,
        headers={"Cache-Control": "private, no-store"},
    )


@router.post("/admin/{verification_id}/review", response_model=StudentVerificationOut)
def review_student_verification(
    verification_id: str,
    payload: StudentVerificationReview,
    admin_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> StudentVerificationOut:
    record = db.get(StudentVerification, verification_id, with_for_update=True)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification record not found")
    if record.status != "PENDING":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Verification already reviewed")
    if payload.decision == "REJECTED" and not payload.rejection_reason:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rejection reason is required")

    student = db.get(User, record.user_id)
    document = db.get(StudentIdDocument, record.id)
    if payload.decision == "APPROVED":
        # Requests made before photos and confirmed emails were required can only be rejected.
        if not document:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="There is no ID photo to approve")
        if not student.is_email_verified:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Student has not confirmed their email")
        student.is_verified_student = True
        if all(r.role != "VERIFIED_STUDENT" for r in student.roles):
            db.add(UserRole(user_id=student.id, role="VERIFIED_STUDENT"))
        notify(db, student.id, "STUDENT_ID_APPROVED", "Student ID approved", "You can now offer rides.")
    else:
        notify(
            db,
            student.id,
            "STUDENT_ID_REJECTED",
            "Student ID not approved",
            f"{payload.rejection_reason.rstrip(' .')}. You can send a new photo.",
        )

    record.status = payload.decision
    record.rejection_reason = payload.rejection_reason
    record.reviewed_by = admin_user.id
    record.reviewed_at = datetime.now(UTC)
    if document:
        db.delete(document)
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
    return _to_out(record)
