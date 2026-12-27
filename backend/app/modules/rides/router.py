from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.clock import as_utc, in_words
from app.core.database import get_db
from app.core.responses import ok_response
from app.core.security import encrypt_sensitive
from app.models.auth import User
from app.models.participation import FareContribution, JoinRequest, RideParticipant
from app.models.ride import ExternalBookingRef, Ride, RidePreference, RideStop, Vehicle
from app.modules.auth.dependencies import get_current_user, require_verified_student
from app.modules.contributions.service import fits_trip_cost
from app.modules.notifications.service import notify, route
from app.modules.rides.schemas import RideCreateRequest, RideUpdateRequest
from app.modules.rides.service import (
    ACTIVE_PARTICIPANT,
    covers_every_seat,
    get_ride,
    require_not_departed,
    require_owner,
    serialize_ride,
)

router = APIRouter(prefix="/rides", tags=["Rides"])


def _passenger_ids(db: Session, ride: Ride) -> list[str]:
    return list(
        db.scalars(
            select(RideParticipant.user_id).where(
                RideParticipant.ride_id == ride.id, RideParticipant.status.in_(ACTIVE_PARTICIPANT)
            )
        )
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_ride(
    payload: RideCreateRequest,
    current_user: User = Depends(require_verified_student),
    db: Session = Depends(get_db),
):
    dep_aware = as_utc(payload.departure_at)
    if dep_aware <= datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="departure_at must be in the future"
        )

    if payload.ride_type == "PERSONAL_VEHICLE":
        vehicle = db.get(Vehicle, payload.vehicle_id)
        if not vehicle or vehicle.deleted_at is not None or vehicle.owner_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Owned vehicle not found")
        if not vehicle.is_verified:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Personal vehicle must be verified first")
        if payload.total_seats > vehicle.max_passenger_seats:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="total_seats exceeds vehicle max_passenger_seats",
            )

    ride = Ride(
        owner_id=current_user.id,
        vehicle_id=payload.vehicle_id if payload.ride_type == "PERSONAL_VEHICLE" else None,
        ride_type=payload.ride_type,
        pickup_label=payload.pickup_label.strip(),
        pickup_lat=payload.pickup_lat,
        pickup_lng=payload.pickup_lng,
        destination_label=payload.destination_label.strip(),
        destination_lat=payload.destination_lat,
        destination_lng=payload.destination_lng,
        departure_at=dep_aware,
        estimated_arrival_at=as_utc(payload.estimated_arrival_at) if payload.estimated_arrival_at else None,
        total_seats=payload.total_seats,
        available_seats=payload.total_seats,
        total_cost=payload.total_cost,
        suggested_contribution=payload.suggested_contribution,
        ride_status="PUBLISHED" if payload.publish_immediately else "DRAFT",
    )
    db.add(ride)
    db.flush()

    if payload.ride_type == "EXISTING_CAB" and payload.external_cab:
        db.add(
            ExternalBookingRef(
                ride_id=ride.id,
                cab_provider=payload.external_cab.cab_provider,
                booking_ref_encrypted=(
                    encrypt_sensitive(payload.external_cab.booking_ref) if payload.external_cab.booking_ref else None
                ),
                driver_vehicle_note_encrypted=(
                    encrypt_sensitive(payload.external_cab.driver_vehicle_note)
                    if payload.external_cab.driver_vehicle_note
                    else None
                ),
                extra_passengers_permitted=payload.external_cab.extra_passengers_permitted,
            )
        )

    for stop in payload.stops:
        db.add(
            RideStop(
                ride_id=ride.id,
                stop_order=stop.stop_order,
                stop_label=stop.stop_label.strip(),
                stop_lat=stop.stop_lat,
                stop_lng=stop.stop_lng,
            )
        )

    db.add(
        RidePreference(
            ride_id=ride.id,
            female_only=payload.preferences.female_only,
            verified_students_only=payload.preferences.verified_students_only,
            max_detour_meters=payload.preferences.max_detour_meters,
            instructions=payload.preferences.instructions,
        )
    )
    db.commit()
    db.refresh(ride)
    return ok_response("Ride created successfully", data=serialize_ride(ride, current_user))


@router.post("/{ride_id}/publish")
def publish_ride(
    ride_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = get_ride(db, ride_id, lock=True)
    require_owner(ride, current_user, "publish")
    if ride.ride_status != "DRAFT":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only DRAFT rides can be published")
    require_not_departed(ride)
    ride.ride_status = "PUBLISHED"
    db.commit()
    db.refresh(ride)
    return ok_response("Ride published", data=serialize_ride(ride, current_user))


@router.patch("/{ride_id}")
def update_ride(
    ride_id: str,
    payload: RideUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = get_ride(db, ride_id, lock=True)
    require_owner(ride, current_user, "edit")
    if ride.ride_status not in ("DRAFT", "PUBLISHED"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot edit ride in current status")

    if payload.departure_at is not None:
        dep_aware = as_utc(payload.departure_at)
        if dep_aware <= datetime.now(UTC):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="departure_at must be in the future"
            )
        if dep_aware != as_utc(ride.departure_at):
            for user_id in _passenger_ids(db, ride):
                notify(
                    db,
                    user_id,
                    "RIDE_TIME_CHANGED",
                    "Departure time changed",
                    f"{route(ride)} now leaves on {in_words(dep_aware)}.",
                    ride,
                )
        ride.departure_at = dep_aware
    if payload.total_cost is not None:
        ride.total_cost = payload.total_cost
    if payload.suggested_contribution is not None:
        ride.suggested_contribution = payload.suggested_contribution
    if not covers_every_seat(ride.total_cost, ride.suggested_contribution, ride.total_seats):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="suggested_contribution for every seat cannot exceed total_cost",
        )
    if not fits_trip_cost(db, ride, Decimal(0)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="total_cost cannot be lower than the contributions passengers already have",
        )
    if payload.instructions is not None and ride.preferences:
        ride.preferences.instructions = payload.instructions

    db.commit()
    db.refresh(ride)
    return ok_response("Ride updated", data=serialize_ride(ride, current_user))


@router.post("/{ride_id}/cancel")
def cancel_ride(
    ride_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = get_ride(db, ride_id, lock=True)
    require_owner(ride, current_user, "cancel")
    if ride.ride_status in ("COMPLETED", "CANCELLED", "EXPIRED"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ride already finalized")

    open_requests = db.scalars(
        select(JoinRequest).where(JoinRequest.ride_id == ride.id, JoinRequest.status.in_(["PENDING", "ACCEPTED"]))
    ).all()
    for req in open_requests:
        req.status = "CANCELLED"
        notify(
            db,
            req.requester_id,
            "RIDE_CANCELLED",
            "Ride cancelled",
            f"{route(ride)} on {in_words(ride.departure_at)} was cancelled by its creator.",
            ride,
        )
    db.execute(
        update(RideParticipant)
        .where(RideParticipant.ride_id == ride.id, RideParticipant.status.in_(ACTIVE_PARTICIPANT))
        .values(status="RIDE_CANCELLED")
    )
    db.execute(
        update(FareContribution)
        .where(FareContribution.ride_id == ride.id, FareContribution.status != "SETTLED")
        .values(status="CANCELLED")
    )
    ride.ride_status = "CANCELLED"
    db.commit()
    return ok_response("Ride cancelled", data={"id": ride.id, "ride_status": ride.ride_status})


@router.get("/mine")
def list_my_rides(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Ride)
        .where(Ride.owner_id == current_user.id, Ride.deleted_at.is_(None))
        .order_by(Ride.departure_at.desc())
    ).all()
    return ok_response("My rides retrieved", data=[serialize_ride(r, current_user) for r in rows])


@router.get("/{ride_id}")
def get_ride_details(
    ride_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = get_ride(db, ride_id)
    is_owner = ride.owner_id == current_user.id
    if ride.ride_status == "DRAFT" and not is_owner:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
    if not is_owner and ride.preferences:
        user_gender = current_user.profile.gender if current_user.profile else None
        if ride.preferences.female_only and user_gender != "FEMALE":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Ride restricted by female-only preference"
            )
        if ride.preferences.verified_students_only and not current_user.is_verified_student:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verified student status required")
    return ok_response("Ride retrieved", data=serialize_ride(ride, current_user))
