import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import ok_response
from app.models.auth import User
from app.models.participation import ContributionAgreement, FareContribution, JoinRequest, RideParticipant
from app.models.ride import Ride
from app.modules.auth.dependencies import get_current_user, require_verified_student

router = APIRouter(tags=["Join Requests & Participants"])


class JoinRequestCreate(BaseModel):
    seats_requested: int = Field(default=1, ge=1, le=4)
    proposed_contribution: float | None = Field(default=None, ge=0)
    pickup_note: str | None = Field(default=None, max_length=255)


def _generate_participation_code() -> str:
    return f"RC-{secrets.token_hex(4).upper()}"


@router.post("/rides/{ride_id}/join-requests", status_code=status.HTTP_201_CREATED)
def send_join_request(
    ride_id: str,
    payload: JoinRequestCreate,
    current_user: User = Depends(require_verified_student),
    db: Session = Depends(get_db),
):
    ride = db.get(Ride, ride_id)
    if not ride or ride.deleted_at is not None or ride.ride_status != "PUBLISHED":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Published ride not found")
    if ride.owner_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ride owner cannot request own ride")

    if ride.preferences and ride.preferences.female_only:
        gender = current_user.profile.gender if current_user.profile else None
        if gender != "FEMALE":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Ride restricted by female-only preference"
            )

    if ride.available_seats < payload.seats_requested:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="SEATS_UNAVAILABLE")

    existing_active = db.scalar(
        select(JoinRequest).where(
            JoinRequest.ride_id == ride_id,
            JoinRequest.requester_id == current_user.id,
            JoinRequest.status.in_(["PENDING", "ACCEPTED"]),
        )
    )
    if existing_active:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Active join request already exists")

    req = JoinRequest(
        ride_id=ride_id,
        requester_id=current_user.id,
        seats_requested=payload.seats_requested,
        proposed_contribution=payload.proposed_contribution,
        pickup_note=payload.pickup_note,
        status="PENDING",
    )
    db.add(req)
    db.commit()
    db.refresh(req)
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
    rows = db.scalars(
        select(JoinRequest).where(JoinRequest.requester_id == current_user.id).order_by(JoinRequest.created_at.desc())
    ).all()
    data = [{"id": r.id, "ride_id": r.ride_id, "seats_requested": r.seats_requested, "status": r.status} for r in rows]
    return ok_response("Join requests retrieved", data=data)


@router.get("/rides/{ride_id}/join-requests")
def list_ride_join_requests(
    ride_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = db.get(Ride, ride_id)
    if not ride or ride.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
    if ride.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only ride owner can view incoming requests")
    rows = db.scalars(
        select(JoinRequest).where(JoinRequest.ride_id == ride_id).order_by(JoinRequest.created_at.asc())
    ).all()
    data = [
        {
            "id": r.id,
            "requester_id": r.requester_id,
            "seats_requested": r.seats_requested,
            "proposed_contribution": float(r.proposed_contribution) if r.proposed_contribution is not None else None,
            "status": r.status,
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
    req = db.execute(select(JoinRequest).where(JoinRequest.id == request_id).with_for_update()).scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Join request not found")

    ride = db.execute(select(Ride).where(Ride.id == req.ride_id).with_for_update()).scalar_one_or_none()
    if not ride or ride.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
    if ride.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only ride owner can accept requests")
    if ride.ride_status != "PUBLISHED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ride is not open for acceptance")
    if req.status != "PENDING":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Join request is not pending")
    if ride.available_seats < req.seats_requested:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="SEATS_UNAVAILABLE")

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

    initial_amount = (
        float(req.proposed_contribution)
        if req.proposed_contribution is not None
        else float(ride.suggested_contribution) * req.seats_requested
    )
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
    req = db.get(JoinRequest, request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Join request not found")
    ride = db.get(Ride, req.ride_id)
    if not ride or ride.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only ride owner can reject requests")
    if req.status != "PENDING":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Join request is not pending")
    req.status = "REJECTED"
    req.responded_at = datetime.now(UTC)
    db.commit()
    return ok_response("Join request rejected", data={"id": req.id, "status": req.status})


@router.post("/join-requests/{request_id}/withdraw")
def withdraw_join_request(
    request_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = db.get(JoinRequest, request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Join request not found")
    if req.requester_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only requester can withdraw")
    if req.status != "PENDING":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only PENDING request can be withdrawn")
    req.status = "WITHDRAWN"
    db.commit()
    return ok_response("Join request withdrawn", data={"id": req.id, "status": req.status})


@router.post("/rides/{ride_id}/participants/leave")
def leave_ride(
    ride_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = db.execute(select(Ride).where(Ride.id == ride_id).with_for_update()).scalar_one_or_none()
    if not ride or ride.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")

    participant = db.scalar(
        select(RideParticipant).where(
            RideParticipant.ride_id == ride_id,
            RideParticipant.user_id == current_user.id,
            RideParticipant.status == "CONFIRMED",
        )
    )
    if not participant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Confirmed participation not found")

    participant.status = "CANCELLED"
    req = db.get(JoinRequest, participant.join_request_id)
    if req:
        req.status = "CANCELLED"
    ride.available_seats += participant.seats_allocated
    if ride.ride_status == "FULL" and ride.available_seats > 0:
        ride.ride_status = "PUBLISHED"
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
    ride = db.get(Ride, ride_id)
    if not ride or ride.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")

    is_confirmed_participant = db.scalar(
        select(RideParticipant).where(
            RideParticipant.ride_id == ride_id,
            RideParticipant.user_id == current_user.id,
            RideParticipant.status.in_(["CONFIRMED", "BOARDED", "COMPLETED"]),
        )
    )
    if ride.owner_id != current_user.id and not is_confirmed_participant:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Authorized ride participants only")

    rows = db.scalars(
        select(RideParticipant).where(
            RideParticipant.ride_id == ride_id,
            RideParticipant.status.in_(["CONFIRMED", "BOARDED", "COMPLETED"]),
        )
    ).all()
    data = [
        {
            "id": p.id,
            "participation_code": p.participation_code,
            "user_id": p.user_id,
            "seats_allocated": p.seats_allocated,
            "status": p.status,
        }
        for p in rows
    ]
    return ok_response("Approved participants retrieved", data=data)
