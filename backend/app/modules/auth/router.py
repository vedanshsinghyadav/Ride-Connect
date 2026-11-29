from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from jwt import PyJWTError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import rate_limiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    encrypt_sensitive,
    generate_otp_code,
    hash_password,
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
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.schemas import (
    LoginHistoryOut,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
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


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
def register_student(payload: RegisterRequest, db: Session = Depends(get_db)) -> RegisterResponse:
    existing_email = db.scalar(select(User).where(User.email == payload.email))
    if existing_email:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    sap_hash = sha256_hex(payload.sap_id.strip())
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
    db.flush()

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

    otp_code = generate_otp_code()
    settings = get_settings()
    db.add(
        OTPVerification(
            user_id=user.id,
            channel="EMAIL",
            otp_hash=sha256_hex(otp_code),
            expires_at=_utcnow() + timedelta(minutes=settings.OTP_EXPIRE_MINUTES),
        )
    )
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

    return RegisterResponse(
        user_id=user.id,
        email=user.email,
        is_email_verified=user.is_email_verified,
        is_verified_student=user.is_verified_student,
        otp_sent=True,
        message="Registration successful. Please verify your UPES email OTP.",
    )


@router.post("/verify-otp", status_code=status.HTTP_200_OK)
def verify_otp(payload: VerifyOTPRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, str | bool]:
    email = str(payload.email).strip().lower()
    ip_addr = request.client.host if request.client else "unknown"
    rate_limiter.check(f"otp:{ip_addr}:{email}", max_requests=5, window_seconds=600)
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    otp_row = db.scalar(
        select(OTPVerification)
        .where(
            OTPVerification.user_id == user.id,
            OTPVerification.channel == payload.channel,
            OTPVerification.consumed_at.is_(None),
        )
        .order_by(OTPVerification.created_at.desc())
    )
    if not otp_row:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No active OTP found")

    settings = get_settings()
    if _ensure_aware(otp_row.expires_at) < _utcnow():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP expired")

    if otp_row.attempts >= settings.OTP_MAX_ATTEMPTS:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Maximum OTP attempts exceeded")

    if sha256_hex(payload.otp_code) != otp_row.otp_hash:
        otp_row.attempts += 1
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP code")

    otp_row.consumed_at = _utcnow()
    if payload.channel == "EMAIL":
        user.is_email_verified = True
    else:
        user.is_phone_verified = True
    db.commit()

    return {"verified": True, "channel": payload.channel}


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    email = str(payload.email).strip().lower()
    ip_addr = request.client.host if request.client else "unknown"
    rate_limiter.check(f"login:{ip_addr}:{email}", max_requests=10, window_seconds=900)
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
