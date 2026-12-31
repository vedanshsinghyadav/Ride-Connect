from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from jwt import PyJWTError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import client_ip, rate_limiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    encrypt_sensitive,
    hash_password,
    keyed_hash,
    sha256_hex,
    verify_password,
)
from app.models.auth import (
    AuditLog,
    LoginHistory,
    OTPVerification,
    StudentProfile,
    User,
    UserRole,
    UserSession,
)
from app.modules.auth.codes import issue_code, send_code, use_code
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.schemas import (
    ForgotPasswordRequest,
    LoginHistoryOut,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    SessionOut,
    TokenResponse,
    UserOut,
    VerifyOTPRequest,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _send_or_discard(db: Session, user: User, row: OTPVerification, code: str) -> bool:
    """Send a confirmation code. If that fails, forget it, so the student can ask again without waiting."""
    if send_code(user.email, "CONFIRM_EMAIL", code):
        return True
    db.delete(row)
    db.commit()
    return False


def _flush_new_account(db: Session) -> None:
    """Save, or refuse if the same email or SAP ID was registered since it was checked."""
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email or SAP ID already registered") from exc


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
def register_student(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)) -> RegisterResponse:
    # Generous, because a whole campus can share one address.
    rate_limiter.check(f"register:{client_ip(request)}", max_requests=100, window_seconds=3600)
    existing_email = db.scalar(select(User).where(User.email == payload.email))
    if existing_email:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    sap_hash = keyed_hash(payload.sap_id.strip())
    existing_sap = db.scalar(select(StudentProfile).where(StudentProfile.sap_id_hash == sap_hash))
    if existing_sap:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="SAP ID already registered")

    user = User(
        email=payload.email,
        phone_encrypted=encrypt_sensitive(payload.phone.strip()),
        password_hash=hash_password(payload.password),
        is_email_verified=False,
        is_phone_verified=False,
        is_verified_student=False,
    )
    db.add(user)
    _flush_new_account(db)

    # A student account can act as both Passenger and Ride Owner (never a commercial fleet role)
    db.add_all(
        [
            UserRole(user_id=user.id, role="PASSENGER"),
            UserRole(user_id=user.id, role="RIDE_OWNER"),
            StudentProfile(
                user_id=user.id,
                full_name=payload.full_name.strip(),
                sap_id_hash=sap_hash,
                department=payload.department.strip(),
                campus=payload.campus,
                gender=payload.gender,
                graduation_year=payload.graduation_year,
            ),
        ]
    )

    _flush_new_account(db)
    code_row, code = issue_code(db, user, "CONFIRM_EMAIL")
    db.add(
        AuditLog(
            actor_id=user.id,
            action="STUDENT_REGISTERED",
            entity_type="USER",
            entity_id=user.id,
            details=f'{{"campus":"{payload.campus}"}}',
        )
    )
    db.commit()
    otp_sent = _send_or_discard(db, user, code_row, code)

    return RegisterResponse(
        user_id=user.id,
        email=user.email,
        is_email_verified=user.is_email_verified,
        is_verified_student=user.is_verified_student,
        otp_sent=otp_sent,
        message=(
            "Registration successful. Please verify your UPES email OTP."
            if otp_sent
            else "Registration successful, but the email could not be sent. Log in and ask for a new code."
        ),
    )


@router.post("/verify-otp", status_code=status.HTTP_200_OK)
def verify_otp(payload: VerifyOTPRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, str | bool]:
    email = str(payload.email).strip().lower()
    ip_addr = client_ip(request)
    rate_limiter.check(f"otp:{ip_addr}", max_requests=100, window_seconds=600)
    rate_limiter.check(f"otp:{ip_addr}:{email}", max_requests=5, window_seconds=600)
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    use_code(db, user, "CONFIRM_EMAIL", payload.otp_code, payload.channel)
    if payload.channel == "EMAIL":
        user.is_email_verified = True
    else:
        user.is_phone_verified = True
    db.commit()

    return {"verified": True, "channel": payload.channel}


@router.post("/resend-otp")
def resend_otp(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, bool]:
    if current_user.is_email_verified:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email address is already confirmed")
    issued = issue_code(db, current_user, "CONFIRM_EMAIL")
    if not issued:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Please wait a minute between codes. At most five are sent each hour.",
        )
    db.commit()
    if not _send_or_discard(db, current_user, *issued):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="The email could not be sent. Please try again."
        )
    return {"otp_sent": True}


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(
    payload: ForgotPasswordRequest, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)
) -> dict[str, str]:
    """Email a reset code. The answer is the same whether or not the address has an account."""
    ip_addr = client_ip(request)
    rate_limiter.check(f"forgot:{ip_addr}", max_requests=20, window_seconds=3600)
    user = db.scalar(select(User).where(User.email == str(payload.email).strip().lower()))
    if user and user.deleted_at is None and user.account_status == "ACTIVE":
        issued = issue_code(db, user, "RESET_PASSWORD")
        db.commit()
        if issued:
            # Sent after answering, so the time taken does not reveal that the account exists.
            background.add_task(send_code, user.email, "RESET_PASSWORD", issued[1])
    return {"message": "If that address has an account, a code to choose a new password is on its way."}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, bool]:
    email = str(payload.email).strip().lower()
    ip_addr = client_ip(request)
    rate_limiter.check(f"reset:{ip_addr}", max_requests=100, window_seconds=600)
    rate_limiter.check(f"reset:{ip_addr}:{email}", max_requests=5, window_seconds=600)
    refused = HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="That code is wrong or has expired")
    user = db.scalar(select(User).where(User.email == email))
    if not user or user.deleted_at is not None or user.account_status != "ACTIVE":
        raise refused
    try:
        use_code(db, user, "RESET_PASSWORD", payload.otp_code)
    except HTTPException as exc:
        raise refused from exc

    user.password_hash = hash_password(payload.new_password)
    # Reading the code proves the address is theirs.
    user.is_email_verified = True
    db.execute(update(UserSession).where(UserSession.user_id == user.id).values(is_revoked=True))
    db.add(AuditLog(actor_id=user.id, action="PASSWORD_RESET", entity_type="USER", entity_id=user.id))
    db.commit()
    return {"password_changed": True}


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    email = str(payload.email).strip().lower()
    ip_addr = client_ip(request)
    rate_limiter.check(f"login:{ip_addr}:{email}", max_requests=10, window_seconds=900)
    # Stops one password being tried on many accounts. Only failures count, as a campus can share one address.
    failures = {"key": f"login-failed:{ip_addr}", "max_requests": 100, "window_seconds": 900}
    rate_limiter.check(**failures, count=False)
    user = db.scalar(select(User).where(User.email == email))
    user_agent = request.headers.get("user-agent")

    recent_failures = db.scalars(
        select(LoginHistory).where(
            LoginHistory.email_attempted == email,
            LoginHistory.succeeded.is_(False),
            LoginHistory.created_at >= _utcnow() - timedelta(minutes=15),
        )
    ).all()
    suspicious = len(recent_failures) >= 3

    if not user or not verify_password(payload.password, user.password_hash):
        rate_limiter.allow(**failures)
        db.add(
            LoginHistory(
                user_id=user.id if user else None,
                email_attempted=email,
                ip_address=ip_addr,
                user_agent=user_agent,
                succeeded=False,
                suspicious_flag=suspicious,
            )
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if user.deleted_at is not None or user.account_status != "ACTIVE":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is suspended or deleted")

    roles = [r.role for r in user.roles]
    access_token = create_access_token(user.id, roles, user.is_verified_student)
    refresh_token, _, refresh_exp = create_refresh_token(user.id)

    db.add(
        UserSession(
            user_id=user.id,
            refresh_token_hash=sha256_hex(refresh_token),
            device_info=payload.device_info,
            ip_address=ip_addr,
            expires_at=refresh_exp,
        )
    )
    db.add(
        LoginHistory(
            user_id=user.id,
            email_attempted=email,
            ip_address=ip_addr,
            user_agent=user_agent,
            succeeded=True,
            suspicious_flag=suspicious,
        )
    )
    db.commit()

    settings = get_settings()
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_seconds=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(payload: RefreshRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    try:
        decoded = decode_token(payload.refresh_token)
    except PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token") from exc

    if decoded.get("type") != "refresh" or not decoded.get("sub"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token type")

    token_hash = sha256_hex(payload.refresh_token)
    session = db.scalar(select(UserSession).where(UserSession.refresh_token_hash == token_hash))
    if not session:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session not found")

    # Refresh token reuse detection: revoke all active sessions for the user
    if session.is_revoked:
        active_sessions = db.scalars(
            select(UserSession).where(UserSession.user_id == session.user_id, UserSession.is_revoked.is_(False))
        ).all()
        for active in active_sessions:
            active.is_revoked = True
        db.add(
            AuditLog(
                actor_id=session.user_id,
                action="REFRESH_TOKEN_REUSE_DETECTED",
                entity_type="USER_SESSION",
                entity_id=session.id,
                details='{"revoked_all_sessions":true}',
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token reuse detected; sessions revoked"
        )

    if _ensure_aware(session.expires_at) < _utcnow():
        session.is_revoked = True
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")

    user = db.get(User, session.user_id)
    if not user or user.account_status != "ACTIVE":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account inactive")

    session.is_revoked = True
    roles = [r.role for r in user.roles]
    new_access = create_access_token(user.id, roles, user.is_verified_student)
    new_refresh, _, new_exp = create_refresh_token(user.id)

    db.add(
        UserSession(
            user_id=user.id,
            refresh_token_hash=sha256_hex(new_refresh),
            device_info=session.device_info,
            ip_address=request.client.host if request.client else session.ip_address,
            expires_at=new_exp,
        )
    )
    db.commit()

    settings = get_settings()
    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        expires_in_seconds=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/logout", status_code=status.HTTP_200_OK)
def logout(
    payload: RefreshRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, bool]:
    token_hash = sha256_hex(payload.refresh_token)
    session = db.scalar(
        select(UserSession).where(UserSession.refresh_token_hash == token_hash, UserSession.user_id == current_user.id)
    )
    if session:
        session.is_revoked = True
        db.commit()
    return {"logged_out": True}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.profile.full_name if current_user.profile else None,
        campus=current_user.profile.campus if current_user.profile else None,
        roles=[r.role for r in current_user.roles],
        is_email_verified=current_user.is_email_verified,
        is_phone_verified=current_user.is_phone_verified,
        is_verified_student=current_user.is_verified_student,
        account_status=current_user.account_status,
    )


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[SessionOut]:
    rows = db.scalars(
        select(UserSession).where(UserSession.user_id == current_user.id).order_by(UserSession.created_at.desc())
    ).all()
    return [
        SessionOut(
            id=r.id,
            device_info=r.device_info,
            ip_address=r.ip_address,
            is_revoked=r.is_revoked,
            expires_at=r.expires_at,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/login-history", response_model=list[LoginHistoryOut])
def list_login_history(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[LoginHistoryOut]:
    rows = db.scalars(
        select(LoginHistory)
        .where(LoginHistory.user_id == current_user.id)
        .order_by(LoginHistory.created_at.desc())
        .limit(20)
    ).all()
    return [
        LoginHistoryOut(
            id=r.id,
            email_attempted=r.email_attempted,
            ip_address=r.ip_address,
            succeeded=r.succeeded,
            suspicious_flag=r.suspicious_flag,
            created_at=r.created_at,
        )
        for r in rows
    ]
