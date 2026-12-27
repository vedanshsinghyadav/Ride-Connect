from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.participation import FareContribution
from app.models.ride import Ride


def fits_trip_cost(db: Session, ride: Ride, amount: Decimal, excluding: str | None = None) -> bool:
    """Whether `amount`, with every other passenger's contribution, stays within the trip's cost."""
    others = select(func.coalesce(func.sum(FareContribution.agreed_amount), 0)).where(
        FareContribution.ride_id == ride.id, FareContribution.status != "CANCELLED"
    )
    if excluding:
        others = others.where(FareContribution.id != excluding)
    return Decimal(str(db.scalar(others))) + amount <= ride.total_cost
