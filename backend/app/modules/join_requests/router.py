import secrets
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.clock import iso
from app.core.database import get_db
from app.core.responses import ok_response
from app.models.auth import User
from app.models.participation import ContributionAgreement, FareContribution, JoinRequest, RideParticipant
from app.models.ride import Ride
from app.modules.auth.dependencies import get_current_user, require_verified_student
from app.modules.auth.profiles import public_profile
from app.modules.contributions.service import fits_trip_cost
from app.modules.notifications.service import notify, route
from app.modules.rides.schemas import Money
from app.modules.rides.service import ACTIVE_PARTICIPANT, get_ride, require_not_departed, require_owner

router = APIRouter(tags=["Join Requests & Participants"])


class JoinRequestCreate(BaseModel):
    seats_requested: int = Field(default=1, ge=1, le=4)
    proposed_contribution: Money | None = None
    pickup_note: str | None = Field(default=None, max_length=255)


def _generate_participation_code() -> str:
    return f"RC-{secrets.token_hex(4).upper()}"


def _lock_request(db: Session, request_id: str) -> tuple[JoinRequest, Ride]:
    """Lock a request and its ride, ride first (see get_ride)."""
    req = db.get(JoinRequest, request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Join request not found")
    ride = get_ride(db, req.ride_id, lock=True)
    db.refresh(req, with_for_update=True)
    return req, ride


def _require_pending(req: JoinRequest) -> None:
    if req.status != "PENDING":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Join request is not pending")


def _name(user: User) -> str:
    return user.profile.full_name if user.profile else "A student"


@router.post("/rides/{ride_id}/join-requests", status_code=status.HTTP_201_CREATED)
def send_join_request(
    ride_id: str,
    payload: JoinRequestCreate,
    current_user: User = Depends(require_verified_student),
    db: Session = Depends(get_db),
):
    ride = get_ride(db, ride_id, lock=True)
    if ride.ride_status != "PUBLISHED":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Published ride not found")
    if ride.owner_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ride owner cannot request own ride")

    if ride.preferences and ride.preferences.female_only:
        gender = current_user.profile.gender if current_user.profile else None
        if gender != "FEMALE":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Ride restricted by female-only preference"
            )

    require_not_departed(ride)
    if ride.available_seats < payload.seats_requested:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="SEATS_UNAVAILABLE")
    if payload.proposed_contribution is not None and payload.proposed_contribution > ride.total_cost:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="proposed_contribution cannot exceed the ride's total cost",
        )

    req = JoinRequest(
        ride_id=ride_id,
        requester_id=current_user.id,
        seats_requested=payload.seats_requested,
        proposed_contribution=payload.proposed_contribution,
        pickup_note=payload.pickup_note,
        status="PENDING",
    )
    db.add(req)
    try:
        db.flush()
    except IntegrityError as exc:
        # The uq_join_request_active index allows one open request per student and ride.
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Active join request already exists") from exc
    seats = f"{req.seats_requested} seat" + ("s" if req.seats_requested > 1 else "")
    notify(
        db,
        ride.owner_id,
        "JOIN_REQUESTED",
        "New join request",
        f"{_name(current_user)} asked for {seats} on {route(ride)}.",
        ride,
    )
    db.commit()
    return ok_response(
        "Join request sent",
        data={
            "id": req.id,
            "ride_id": req.ride_id,
            "seats_requested": req.seats_requested,
            "status": req.status,
        },
    )


@router.get("/join-requests/mine")
def list_my_join_requests(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(JoinRequest, RideParticipant.participation_code, FareContribution.id)
        .outerjoin(RideParticipant, RideParticipant.join_request_id == JoinRequest.id)
        .outerjoin(FareContribution, FareContribution.participant_id == RideParticipant.id)
        .where(JoinRequest.requester_id == current_user.id)
        .options(joinedload(JoinRequest.ride).joinedload(Ride.owner).joinedload(User.profile))
        .order_by(JoinRequest.created_at.desc())
    ).all()
    data = [
        {
            "id": req.id,
            "ride_id": req.ride_id,
            "seats_requested": req.seats_requested,
            "status": req.status,
            "participation_code": code,
            "contribution_id": contribution_id,
            "ride": {
                "ride_status": req.ride.ride_status,
                "pickup_label": req.ride.pickup_label,
                "destination_label": req.ride.destination_label,
                "departure_at": iso(req.ride.departure_at),
                "creator": public_profile(req.ride.owner, current_user),
            },
        }
        for req, code, contribution_id in rows
    ]
    return ok_response("Join requests retrieved", data=data)


@router.get("/rides/{ride_id}/join-requests")
def list_ride_join_requests(
    ride_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = get_ride(db, ride_id)
    require_owner(ride, current_user, "view incoming requests")
    rows = db.scalars(
        select(JoinRequest)
        .where(JoinRequest.ride_id == ride_id)
        .options(selectinload(JoinRequest.requester).joinedload(User.profile))
        .order_by(JoinRequest.created_at.asc())
    ).all()
    data = [
        {
            "id": r.id,
            "requester_id": r.requester_id,
            "requester": public_profile(r.requester, current_user),
            "seats_requested": r.seats_requested,
            "proposed_contribution": float(r.proposed_contribution) if r.proposed_contribution is not None else None,
            "pickup_note": r.pickup_note,
            "status": r.status,
            "created_at": iso(r.created_at),
        }
        for r in rows
    ]
    return ok_response("Incoming join requests retrieved", data=data)


@router.post("/join-requests/{request_id}/accept")
def accept_join_request(
    request_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req, ride = _lock_request(db, request_id)
    require_owner(ride, current_user, "accept requests")
    if ride.ride_status != "PUBLISHED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ride is not open for acceptance")
    _require_pending(req)
    require_not_departed(ride)
    if ride.available_seats < req.seats_requested:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="SEATS_UNAVAILABLE")

    initial_amount: Decimal = (
        req.proposed_contribution
        if req.proposed_contribution is not None
        else ride.suggested_contribution * req.seats_requested
    )
    if not fits_trip_cost(db, ride, initial_amount):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Contributions would exceed the ride's total cost"
        )

    ride.available_seats -= req.seats_requested
    if ride.available_seats == 0:
        ride.ride_status = "FULL"
    req.status = "ACCEPTED"
    req.responded_at = datetime.now(UTC)

    participant = RideParticipant(
        participation_code=_generate_participation_code(),
        ride_id=ride.id,
        join_request_id=req.id,
        user_id=req.requester_id,
        seats_allocated=req.seats_requested,
        status="CONFIRMED",
    )
    db.add(participant)
    db.flush()

    contrib = FareContribution(
        ride_id=ride.id,
        participant_id=participant.id,
        split_rule="EQUAL",
        agreed_amount=initial_amount,
        status="PROPOSED",
    )
    db.add(contrib)
    db.flush()
    db.add(
        ContributionAgreement(
            contribution_id=contrib.id,
            proposed_by=ride.owner_id,
            proposed_amount=initial_amount,
            accepted_by_owner=True,
            accepted_by_passenger=False,
        )
    )
    notify(
        db,
        req.requester_id,
        "JOIN_ACCEPTED",
        "Request accepted",
        f"You have a place on {route(ride)}. Please confirm your contribution.",
        ride,
    )
    db.commit()
    return ok_response(
        "Join request accepted",
        data={
            "join_request_id": req.id,
            "participant_id": participant.id,
            "participation_code": participant.participation_code,
            "contribution_id": contrib.id,
            "available_seats": ride.available_seats,
            "ride_status": ride.ride_status,
        },
    )


@router.post("/join-requests/{request_id}/reject")
def reject_join_request(
    request_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req, ride = _lock_request(db, request_id)
    require_owner(ride, current_user, "reject requests")
    _require_pending(req)
    req.status = "REJECTED"
    req.responded_at = datetime.now(UTC)
    notify(
        db,
        req.requester_id,
        "JOIN_REJECTED",
        "Request declined",
        f"Your request for {route(ride)} was declined.",
        ride,
    )
    db.commit()
    return ok_response("Join request rejected", data={"id": req.id, "status": req.status})


@router.post("/join-requests/{request_id}/withdraw")
def withdraw_join_request(
    request_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req, ride = _lock_request(db, request_id)
    if req.requester_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only requester can withdraw")
    _require_pending(req)
    req.status = "WITHDRAWN"
    notify(
        db,
        ride.owner_id,
        "JOIN_WITHDRAWN",
        "Request withdrawn",
        f"{_name(current_user)} withdrew their request for {route(ride)}.",
        ride,
    )
    db.commit()
    return ok_response("Join request withdrawn", data={"id": req.id, "status": req.status})


@router.post("/rides/{ride_id}/participants/leave")
def leave_ride(
    ride_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = get_ride(db, ride_id, lock=True)
    participant = db.scalar(
        select(RideParticipant).where(
            RideParticipant.ride_id == ride_id,
            RideParticipant.user_id == current_user.id,
            RideParticipant.status == "CONFIRMED",
        )
    )
    if not participant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Confirmed participation not found")
    require_not_departed(ride)

    participant.status = "CANCELLED"
    req = db.get(JoinRequest, participant.join_request_id)
    if req:
        req.status = "CANCELLED"
    contrib = db.scalar(select(FareContribution).where(FareContribution.participant_id == participant.id))
    if contrib and contrib.status != "SETTLED":
        contrib.status = "CANCELLED"
    ride.available_seats += participant.seats_allocated
    if ride.ride_status == "FULL" and ride.available_seats > 0:
        ride.ride_status = "PUBLISHED"
    notify(
        db,
        ride.owner_id,
        "PASSENGER_LEFT",
        "A passenger left",
        f"{_name(current_user)} left {route(ride)}. Their place is open again.",
        ride,
    )
    db.commit()
    return ok_response(
        "Left ride and released seat(s)",
        data={"ride_id": ride.id, "available_seats": ride.available_seats, "ride_status": ride.ride_status},
    )


@router.get("/rides/{ride_id}/participants")
def list_ride_participants(
    ride_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = get_ride(db, ride_id)
    rows = db.scalars(
        select(RideParticipant)
        .where(RideParticipant.ride_id == ride_id, RideParticipant.status.in_(ACTIVE_PARTICIPANT))
        .options(selectinload(RideParticipant.user).joinedload(User.profile))
    ).all()
    if ride.owner_id != current_user.id and all(p.user_id != current_user.id for p in rows):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Authorized ride participants only")

    data = [
        {
            "id": p.id,
            "participation_code": p.participation_code,
            "user_id": p.user_id,
            "user": public_profile(p.user, current_user),
            "seats_allocated": p.seats_allocated,
            "status": p.status,
        }
        for p in rows
    ]
    return ok_response("Approved participants retrieved", data=data)
