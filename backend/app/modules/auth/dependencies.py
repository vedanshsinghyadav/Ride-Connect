from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWTError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import rate_limiter
from app.core.security import decode_token
from app.models.auth import User

_bearer = HTTPBearer(auto_error=True)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    try:
        payload = decode_token(credentials.credentials)
    except PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token") from exc

    if payload.get("type") != "access" or not payload.get("sub"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid access token")

    user = db.get(User, payload["sub"])
    if not user or user.deleted_at is not None or user.account_status != "ACTIVE":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account inactive or unavailable")

    # Far above normal use. Endpoints that send, store or search a lot set lower limits of their own.
    if request.method == "GET":
        rate_limiter.check(f"read:{user.id}", max_requests=300, window_seconds=60)
    else:
        rate_limiter.check(f"write:{user.id}", max_requests=60, window_seconds=60)
    return user


def require_roles(*required_roles: str):
    def _checker(current_user: User = Depends(get_current_user)) -> User:
        user_role_names = {r.role for r in current_user.roles}
        if not user_role_names.intersection(required_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires one of roles: {', '.join(required_roles)}",
            )
        return current_user

    return _checker


def require_confirmed_email(current_user: User = Depends(get_current_user)) -> User:
    """Enough to browse and join. Until then, anyone could be using someone else's UPES address."""
    if not current_user.is_email_verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Confirm your UPES email address first")
    return current_user


def require_verified_student(current_user: User = Depends(require_confirmed_email)) -> User:
    """Needed to offer a ride: an admin has approved the student's ID."""
    if not current_user.is_verified_student:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Verified student status required for this action",
        )
    return current_user
