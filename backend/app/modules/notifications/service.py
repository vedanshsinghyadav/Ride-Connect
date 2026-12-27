from sqlalchemy.orm import Session

from app.models.communication import Notification
from app.models.ride import Ride


def notify(db: Session, user_id: str, notif_type: str, title: str, body: str, ride: Ride | None = None) -> None:
    """Add a notification to the caller's transaction, so it is saved only if the change it describes is."""
    db.add(
        Notification(user_id=user_id, ride_id=ride.id if ride else None, notif_type=notif_type, title=title, body=body)
    )


def route(ride: Ride) -> str:
    return f"{ride.pickup_label} to {ride.destination_label}"
