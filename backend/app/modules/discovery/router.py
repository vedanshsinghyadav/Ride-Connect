from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.clock import as_utc, indian_day
from app.core.database import get_db
from app.core.responses import ok_response
from app.models.auth import User
from app.models.ride import Ride
from app.modules.auth.dependencies import get_current_user
from app.modules.discovery.matching import Wanted, match_route, wanted
from app.modules.rides.schemas import RideType
from app.modules.rides.service import serialize_ride

router = APIRouter(prefix="/discovery", tags=["Discovery & Matching"])


def _proximity(end: Wanted | None, distance: float) -> float:
    return max(0.0, 1.0 - distance / end.radius_m) if end else 1.0


def _score_ride(
    ride: Ride,
    pickup: Wanted | None,
    destination: Wanted | None,
    pickup_dist: float,
    dest_dist: float,
    target_time: datetime | None,
    max_contribution: float | None,
) -> tuple[float, dict[str, float], list[str]]:
    pickup_score = _proximity(pickup, pickup_dist)
    dest_score = _proximity(destination, dest_dist)

    if target_time is not None:
        delta_min = abs((as_utc(ride.departure_at) - as_utc(target_time)).total_seconds()) / 60.0
        time_score = max(0.0, 1.0 - (delta_min / 120.0))
    else:
        time_score = 0.8

    contrib_score = 1.0
    if max_contribution and max_contribution > 0:
        contrib_score = max(
            0.0, 1.0 - max(0.0, float(ride.suggested_contribution) - max_contribution) / max_contribution
        )

    weighted = round(0.35 * pickup_score + 0.35 * dest_score + 0.20 * time_score + 0.10 * contrib_score, 4)

    explanations = [f"{ride.available_seats} seat(s) available"]
    if destination:
        explanations.insert(0, f"Destination within {round(dest_dist)}m")
    if pickup:
        explanations.insert(0, f"Pickup within {round(pickup_dist)}m")
    if ride.stops:
        explanations.append(f"Matches route with {len(ride.stops)} intermediate stop(s)")

    breakdown = {
        "pickup_proximity": round(pickup_score, 3),
        "destination_proximity": round(dest_score, 3),
        "time_compatibility": round(time_score, 3),
        "contribution_fit": round(contrib_score, 3),
    }
    return weighted, breakdown, explanations


def _require_pair(name: str, lat: float | None, lng: float | None) -> None:
    if (lat is None) != (lng is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Give both {name}_lat and {name}_lng, or neither"
        )


@router.get("/search")
def search_rides(
    pickup: str | None = Query(default=None, max_length=255, description="Place name, such as 'UPES Bidholi'"),
    destination: str | None = Query(default=None, max_length=255, description="Place name, such as 'Delhi'"),
    travel_date: date | None = Query(default=None, description="Day of departure in India"),
    pickup_lat: float | None = Query(default=None, ge=-90, le=90),
    pickup_lng: float | None = Query(default=None, ge=-180, le=180),
    dest_lat: float | None = Query(default=None, ge=-90, le=90),
    dest_lng: float | None = Query(default=None, ge=-180, le=180),
    radius_m: int | None = Query(default=None, ge=200, le=50000),
    min_seats: int = Query(default=1, ge=1, le=6),
    ride_type: RideType | None = Query(default=None),
    female_only: bool | None = Query(default=None),
    max_contribution: float | None = Query(default=None, ge=0),
    target_departure: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_pair("pickup", pickup_lat, pickup_lng)
    _require_pair("dest", dest_lat, dest_lng)
    start_point = wanted(pickup, pickup_lat, pickup_lng, radius_m)
    end_point = wanted(destination, dest_lat, dest_lng, radius_m)

    stmt = (
        select(Ride)
        .where(
            Ride.deleted_at.is_(None),
            Ride.ride_status == "PUBLISHED",
            Ride.available_seats >= min_seats,
            Ride.departure_at > datetime.now(UTC),
        )
        .options(
            joinedload(Ride.owner).joinedload(User.profile),
            joinedload(Ride.preferences),
            joinedload(Ride.external_booking),
            selectinload(Ride.stops),
        )
    )
    if travel_date:
        day_start, day_end = indian_day(travel_date)
        stmt = stmt.where(Ride.departure_at >= day_start, Ride.departure_at < day_end)
    if ride_type:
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

        distances = match_route(ride, start_point, end_point)
        if distances is None:
            continue
        p_dist, d_dist = distances
        score, breakdown, explanations = _score_ride(
            ride, start_point, end_point, p_dist, d_dist, target_departure, max_contribution
        )

        item = serialize_ride(ride, current_user)
        item["match_score"] = score
        item["score_breakdown"] = breakdown
        item["explanation"] = explanations
        item["pickup_distance_m"] = round(p_dist, 1)
        item["destination_distance_m"] = round(d_dist, 1)
        results.append(item)

    # Best match first; between equal matches, the one leaving soonest.
    results.sort(key=lambda x: (-x["match_score"], x["departure_at"]))
    total = len(results)
    start = (page - 1) * page_size
    paged = results[start : start + page_size]

    return ok_response(
        "Matching rides retrieved",
        data=paged,
        meta={"page": page, "page_size": page_size, "total": total},
    )
