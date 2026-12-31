from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.clock import as_utc, iso
from app.core.places import public_position
from app.models.auth import User
from app.models.ride import Ride
from app.modules.auth.profiles import public_profile

# Statuses that keep a passenger's place in the ride's records and chat. Only leaving removes it.
ACTIVE_PARTICIPANT = ("CONFIRMED", "BOARDED", "COMPLETED")
CHAT_PARTICIPANT = (*ACTIVE_PARTICIPANT, "RIDE_CANCELLED")


def get_ride(db: Session, ride_id: str, *, lock: bool = False) -> Ride:
    """Load a ride or answer 404.

    Anything that changes a ride's seats, requests or contributions locks the ride first, so two such
    changes never overlap and never wait on each other in opposite orders.
    """
    ride = db.get(Ride, ride_id, with_for_update=True, populate_existing=True) if lock else db.get(Ride, ride_id)
    if not ride or ride.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
    return ride


def require_owner(ride: Ride, user: User, action: str) -> None:
    if ride.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Only ride owner can {action}")


def require_not_departed(ride: Ride) -> None:
    if as_utc(ride.departure_at) <= datetime.now(UTC):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ride has already departed")


def barred_reason(ride: Ride, user: User) -> str | None:
    """Why a student may not see or join a ride, or None if they may."""
    prefs = ride.preferences
    if not prefs:
        return None
    if prefs.female_only and (not user.profile or user.profile.gender != "FEMALE"):
        return "Ride restricted by female-only preference"
    # Gender is self-declared at registration, so a female-only ride also needs an ID an admin has approved.
    if (prefs.female_only or prefs.verified_students_only) and not user.is_verified_student:
        return "Verified student status required"
    return None


def require_allowed(ride: Ride, user: User) -> None:
    reason = barred_reason(ride, user)
    if reason:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=reason)


def covers_every_seat(total_cost: Decimal, per_seat: Decimal, seats: int) -> bool:
    """Contributions split a cost; filling every seat must not collect more than the trip costs."""
    return per_seat * seats <= total_cost


def serialize_ride(ride: Ride, viewer: User, *, same_ride: bool = False) -> dict:
    """What `viewer` may see. Exact positions are for the creator and, with `same_ride`, accepted passengers."""
    prefs = ride.preferences
    exact = same_ride or viewer.id == ride.owner_id

    def position(lat: float | None, lng: float | None) -> tuple[float | None, float | None]:
        return (lat, lng) if exact or lat is None or lng is None else public_position(lat, lng)[:2]

    pickup = position(ride.pickup_lat, ride.pickup_lng)
    destination = position(ride.destination_lat, ride.destination_lng)
    stops = [(s, *position(s.stop_lat, s.stop_lng)) for s in ride.stops]
    payload = {
        "id": ride.id,
        "owner_id": ride.owner_id,
        "creator": public_profile(ride.owner, viewer, same_ride=same_ride),
        "ride_type": ride.ride_type,
        "ride_status": ride.ride_status,
        "pickup_label": ride.pickup_label,
        "pickup_lat": pickup[0],
        "pickup_lng": pickup[1],
        "destination_label": ride.destination_label,
        "destination_lat": destination[0],
        "destination_lng": destination[1],
        "exact_positions": exact,
        "departure_at": iso(ride.departure_at),
        "total_seats": ride.total_seats,
        "available_seats": ride.available_seats,
        "total_cost": float(ride.total_cost),
        "suggested_contribution": float(ride.suggested_contribution),
        "stops": [
            {
                "stop_order": s.stop_order,
                "stop_label": s.stop_label,
                "stop_lat": lat,
                "stop_lng": lng,
            }
            for s, lat, lng in stops
        ],
        "preferences": {
            "female_only": prefs.female_only if prefs else False,
            "verified_students_only": prefs.verified_students_only if prefs else False,
            "max_detour_meters": prefs.max_detour_meters if prefs else 1500,
            "instructions": prefs.instructions if prefs else None,
        },
    }
    if ride.ride_type == "EXISTING_CAB" and ride.external_booking:
        payload["external_cab"] = {
            "cab_provider": ride.external_booking.cab_provider,
            "extra_passengers_permitted": ride.external_booking.extra_passengers_permitted,
        }
        if viewer.id == ride.owner_id:
            payload["external_cab"]["has_private_booking_ref"] = ride.external_booking.booking_ref_encrypted is not None
    return payload
