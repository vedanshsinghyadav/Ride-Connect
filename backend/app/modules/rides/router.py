from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import ok_response
from app.core.security import encrypt_sensitive
from app.models.auth import User
from app.models.ride import ExternalBookingRef, Ride, RidePreference, RideStop, Vehicle
from app.modules.auth.dependencies import get_current_user, require_verified_student
from app.modules.rides.schemas import RideCreateRequest, RideUpdateRequest

router = APIRouter(prefix="/rides", tags=["Rides"])


def _serialize_ride(ride: Ride, include_private_cab_ref: bool = False) -> dict:
    payload = {
        "id": ride.id,
        "owner_id": ride.owner_id,
        "ride_type": ride.ride_type,
        "ride_status": ride.ride_status,
        "pickup_label": ride.pickup_label,
        "pickup_lat": ride.pickup_lat,
        "pickup_lng": ride.pickup_lng,
        "destination_label": ride.destination_label,
        "destination_lat": ride.destination_lat,
        "destination_lng": ride.destination_lng,
        "departure_at": ride.departure_at.isoformat(),
        "total_seats": ride.total_seats,
        "available_seats": ride.available_seats,
        "total_cost": float(ride.total_cost),
        "suggested_contribution": float(ride.suggested_contribution),
        "stops": [
            {
                "stop_order": s.stop_order,
                "stop_label": s.stop_label,
                "stop_lat": s.stop_lat,
                "stop_lng": s.stop_lng,
            }
            for s in ride.stops
        ],
        "preferences": {
            "female_only": ride.preferences.female_only if ride.preferences else False,
            "verified_students_only": ride.preferences.verified_students_only if ride.preferences else True,
            "max_detour_meters": ride.preferences.max_detour_meters if ride.preferences else 1500,
            "instructions": ride.preferences.instructions if ride.preferences else None,
        },
    }
    if ride.ride_type == "EXISTING_CAB" and ride.external_booking:
        cab_data: dict = {
            "cab_provider": ride.external_booking.cab_provider,
            "extra_passengers_permitted": ride.external_booking.extra_passengers_permitted,
        }
        if include_private_cab_ref:
            cab_data["has_private_booking_ref"] = ride.external_booking.booking_ref_encrypted is not None
        payload["external_cab"] = cab_data
    return payload


@router.post("", status_code=status.HTTP_201_CREATED)
def create_ride(
    payload: RideCreateRequest,
    current_user: User = Depends(require_verified_student),
    db: Session = Depends(get_db),
):
    dep_aware = payload.departure_at if payload.departure_at.tzinfo else payload.departure_at.replace(tzinfo=UTC)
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
        estimated_arrival_at=payload.estimated_arrival_at,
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
    return ok_response("Ride created successfully", data=_serialize_ride(ride, include_private_cab_ref=True))


@router.post("/{ride_id}/publish")
def publish_ride(
    ride_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = db.get(Ride, ride_id)
    if not ride or ride.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
    if ride.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only ride owner can publish")
    if ride.ride_status != "DRAFT":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only DRAFT rides can be published")
    ride.ride_status = "PUBLISHED"
    db.commit()
    db.refresh(ride)
    return ok_response("Ride published", data=_serialize_ride(ride, include_private_cab_ref=True))


@router.patch("/{ride_id}")
def update_ride(
    ride_id: str,
    payload: RideUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = db.get(Ride, ride_id)
    if not ride or ride.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
    if ride.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only ride owner can edit")
    if ride.ride_status not in ("DRAFT", "PUBLISHED"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot edit ride in current status")

    if payload.departure_at is not None:
        dep_aware = payload.departure_at if payload.departure_at.tzinfo else payload.departure_at.replace(tzinfo=UTC)
        if dep_aware <= datetime.now(UTC):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="departure_at must be in the future"
            )
        ride.departure_at = dep_aware
    if payload.total_cost is not None:
        ride.total_cost = payload.total_cost
    if payload.suggested_contribution is not None:
        ride.suggested_contribution = payload.suggested_contribution
    if float(ride.total_cost) > 0 and float(ride.suggested_contribution) > float(ride.total_cost):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="suggested_contribution cannot exceed total_cost",
        )
    if payload.instructions is not None and ride.preferences:
        ride.preferences.instructions = payload.instructions

    db.commit()
    db.refresh(ride)
    return ok_response("Ride updated", data=_serialize_ride(ride, include_private_cab_ref=True))


@router.post("/{ride_id}/cancel")
def cancel_ride(
    ride_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = db.get(Ride, ride_id)
    if not ride or ride.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
    if ride.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only ride owner can cancel")
    if ride.ride_status in ("COMPLETED", "CANCELLED", "EXPIRED"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ride already finalized")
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
    return ok_response("My rides retrieved", data=[_serialize_ride(r, include_private_cab_ref=True) for r in rows])


@router.get("/{ride_id}")
def get_ride_details(
    ride_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = db.get(Ride, ride_id)
    if not ride or ride.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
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
    return ok_response("Ride retrieved", data=_serialize_ride(ride, include_private_cab_ref=is_owner))
