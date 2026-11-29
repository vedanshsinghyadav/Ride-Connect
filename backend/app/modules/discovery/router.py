import math
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import ok_response
from app.models.auth import User
from app.models.ride import Ride
from app.modules.auth.dependencies import get_current_user
from app.modules.rides.router import _serialize_ride

router = APIRouter(prefix="/discovery", tags=["Discovery & Matching"])


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _score_ride(
    ride: Ride,
    pickup_lat: float,
    pickup_lng: float,
    dest_lat: float,
    dest_lng: float,
    radius_m: int,
    target_time: datetime | None,
    max_contribution: float | None,
) -> tuple[float, dict[str, float], list[str], float, float]:
    pickup_dist = haversine_meters(pickup_lat, pickup_lng, ride.pickup_lat, ride.pickup_lng)
    # Also check intermediate stops for closer pickup/drop overlap
    for stop in ride.stops:
        pickup_dist = min(pickup_dist, haversine_meters(pickup_lat, pickup_lng, stop.stop_lat, stop.stop_lng))

    dest_dist = haversine_meters(dest_lat, dest_lng, ride.destination_lat, ride.destination_lng)
    for stop in ride.stops:
        dest_dist = min(dest_dist, haversine_meters(dest_lat, dest_lng, stop.stop_lat, stop.stop_lng))

    pickup_score = max(0.0, 1.0 - (pickup_dist / max(radius_m, 1)))
    dest_score = max(0.0, 1.0 - (dest_dist / max(radius_m, 1)))

    if target_time is not None:
        dep = ride.departure_at if ride.departure_at.tzinfo else ride.departure_at.replace(tzinfo=UTC)
        tgt = target_time if target_time.tzinfo else target_time.replace(tzinfo=UTC)
        delta_min = abs((dep - tgt).total_seconds()) / 60.0
        time_score = max(0.0, 1.0 - (delta_min / 120.0))
    else:
        time_score = 0.8

    contrib_score = 1.0
    if max_contribution and max_contribution > 0:
        contrib_score = max(
            0.0, 1.0 - max(0.0, float(ride.suggested_contribution) - max_contribution) / max_contribution
        )

    weighted = round(0.35 * pickup_score + 0.35 * dest_score + 0.20 * time_score + 0.10 * contrib_score, 4)

    explanations = [
        f"Pickup within {int(round(pickup_dist))}m",
        f"Destination within {int(round(dest_dist))}m",
        f"{ride.available_seats} seat(s) available",
    ]
    if ride.stops:
        explanations.append(f"Matches route with {len(ride.stops)} intermediate stop(s)")

    breakdown = {
        "pickup_proximity": round(pickup_score, 3),
        "destination_proximity": round(dest_score, 3),
        "time_compatibility": round(time_score, 3),
        "contribution_fit": round(contrib_score, 3),
    }
    return weighted, breakdown, explanations, round(pickup_dist, 1), round(dest_dist, 1)


@router.get("/search")
def search_rides(
    pickup_lat: float = Query(..., ge=-90, le=90),
    pickup_lng: float = Query(..., ge=-180, le=180),
    dest_lat: float = Query(..., ge=-90, le=90),
    dest_lng: float = Query(..., ge=-180, le=180),
    radius_m: int = Query(default=5000, ge=200, le=50000),
    min_seats: int = Query(default=1, ge=1, le=6),
    ride_type: str | None = Query(default=None),
    female_only: bool | None = Query(default=None),
    max_contribution: float | None = Query(default=None, ge=0),
    target_departure: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Ride).where(
        Ride.deleted_at.is_(None),
        Ride.ride_status == "PUBLISHED",
        Ride.available_seats >= min_seats,
    )
    if ride_type in ("EXISTING_CAB", "PERSONAL_VEHICLE"):
        stmt = stmt.where(Ride.ride_type == ride_type)
    if max_contribution is not None:
        stmt = stmt.where(Ride.suggested_contribution <= max_contribution)

    candidates = db.scalars(stmt).all()
    user_gender = current_user.profile.gender if current_user.profile else None

    results = []
    for ride in candidates:
        prefs = ride.preferences
        # Hard safety & verification gates (AI/score never overrides these)
        if prefs:
            if prefs.female_only and user_gender != "FEMALE":
                continue
            if female_only is True and not prefs.female_only:
                continue
            if prefs.verified_students_only and not current_user.is_verified_student:
                continue

        score, breakdown, explanations, p_dist, d_dist = _score_ride(
            ride, pickup_lat, pickup_lng, dest_lat, dest_lng, radius_m, target_departure, max_contribution
        )
        if p_dist > radius_m or d_dist > radius_m:
            continue

        item = _serialize_ride(ride, include_private_cab_ref=False)
        item["match_score"] = score
        item["score_breakdown"] = breakdown
        item["explanation"] = explanations
        item["pickup_distance_m"] = p_dist
        item["destination_distance_m"] = d_dist
        results.append(item)

    results.sort(key=lambda x: x["match_score"], reverse=True)
    total = len(results)
    start = (page - 1) * page_size
    paged = results[start : start + page_size]

    return ok_response(
        "Matching rides retrieved",
        data=paged,
        meta={"page": page, "page_size": page_size, "total": total},
    )
