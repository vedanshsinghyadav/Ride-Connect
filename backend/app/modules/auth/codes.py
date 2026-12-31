"""Six-digit codes sent by email, to confirm an address or to reset a password."""

import logging
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import email
from app.core.clock import as_utc
from app.core.config import get_settings
from app.core.security import generate_otp_code, sha256_hex
from app.models.auth import OTPVerification, User

logger = logging.getLogger(__name__)

Purpose = Literal["CONFIRM_EMAIL", "RESET_PASSWORD"]

RESEND_AFTER = timedelta(seconds=60)
MAX_PER_HOUR = 5

_MESSAGES = {
    "CONFIRM_EMAIL": ("Confirm your RideConnect email", "Your code to confirm this email address is"),
    "RESET_PASSWORD": ("Reset your RideConnect password", "Your code to choose a new password is"),
}


def issue_code(db: Session, user: User, purpose: Purpose) -> tuple[OTPVerification, str] | None:
    """Add a new code, replacing any earlier one, or return None if too many were asked for."""
    now = datetime.now(UTC)
    # Locked so that several requests at once cannot each get a code.
    db.get(User, user.id, with_for_update=True)
    sent = db.scalars(
        select(OTPVerification.created_at)
        .where(
            OTPVerification.user_id == user.id,
            OTPVerification.purpose == purpose,
            OTPVerification.created_at > now - timedelta(hours=1),
        )
        .order_by(OTPVerification.created_at.desc())
    ).all()
    if len(sent) >= MAX_PER_HOUR or (sent and as_utc(sent[0]) > now - RESEND_AFTER):
        return None

    code = generate_otp_code()
    row = OTPVerification(
        user_id=user.id,
        channel="EMAIL",
        purpose=purpose,
        otp_hash=sha256_hex(code),
        expires_at=now + timedelta(minutes=get_settings().OTP_EXPIRE_MINUTES),
    )
    db.add(row)
    return row, code


def send_code(to: str, purpose: Purpose, code: str) -> bool:
    """Email a code and say whether it was sent."""
    subject, intro = _MESSAGES[purpose]
    minutes = get_settings().OTP_EXPIRE_MINUTES
    body = (
        f"{intro}: {code}\n\n"
        f"It works for {minutes} minutes. RideConnect will never ask you for it by phone or message.\n"
        "If you did not ask for this, you can ignore this email.\n"
    )
    try:
        email.send_email(to, subject, body)
    except OSError:
        logger.exception("Could not send a %s email", purpose)
        return False
    return True


def use_code(db: Session, user: User, purpose: Purpose, code: str, channel: str = "EMAIL") -> None:
    """Check the newest code and mark it used, or refuse. Earlier codes never work. The caller commits."""
    row = db.scalar(
        select(OTPVerification)
        .where(
            OTPVerification.user_id == user.id,
            OTPVerification.channel == channel,
            OTPVerification.purpose == purpose,
        )
        .order_by(OTPVerification.created_at.desc())
        .limit(1)
        # Locked so that guesses sent at the same time are each counted.
        .with_for_update()
    )
    if not row or row.consumed_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No active OTP found")
    if as_utc(row.expires_at) < datetime.now(UTC):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP expired")
    if row.attempts >= get_settings().OTP_MAX_ATTEMPTS:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Maximum OTP attempts exceeded")
    if sha256_hex(code) != row.otp_hash:
        row.attempts += 1
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP code")
    row.consumed_at = datetime.now(UTC)
