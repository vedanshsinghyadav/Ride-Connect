from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import iso
from app.core.database import get_db
from app.core.responses import ok_response
from app.models.auth import User
from app.models.communication import Notification
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("")
def list_notifications(
    unread_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Notification).where(Notification.user_id == current_user.id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    rows = db.scalars(stmt.order_by(Notification.created_at.desc()).limit(50)).all()
    data = [
        {
            "id": n.id,
            "ride_id": n.ride_id,
            "notif_type": n.notif_type,
            "title": n.title,
            "body": n.body,
            "is_read": n.is_read,
            "created_at": iso(n.created_at),
        }
        for n in rows
    ]
    return ok_response("Notifications retrieved", data=data)


@router.patch("/{notif_id}/read")
def mark_notification_read(
    notif_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif = db.get(Notification, notif_id)
    if not notif or notif.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    notif.is_read = True
    db.commit()
    return ok_response("Notification marked read", data={"id": notif.id, "is_read": True})
