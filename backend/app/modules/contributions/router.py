from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.responses import ok_response
from app.models.auth import User
from app.models.participation import ContributionAgreement, FareContribution, Payment, RideParticipant
from app.models.ride import Ride
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.profiles import public_profile
from app.modules.contributions.service import fits_trip_cost
from app.modules.notifications.service import notify, route
from app.modules.rides.schemas import Money
from app.modules.rides.service import get_ride

router = APIRouter(tags=["Fare Contributions"])


class ProposeContributionRequest(BaseModel):
    proposed_amount: Money


class CashPaymentRequest(BaseModel):
    amount: Annotated[Money, Field(gt=0)]


def _lock_contribution(
    db: Session, contribution_id: str, user: User
) -> tuple[FareContribution, Ride, RideParticipant, bool]:
    """Lock a contribution and its ride, ride first (see get_ride). The last value is whether `user` is the creator."""
    contrib = db.get(FareContribution, contribution_id)
    if not contrib:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contribution not found")
    ride = get_ride(db, contrib.ride_id, lock=True)
    db.refresh(contrib, with_for_update=True)
    participant = db.get(RideParticipant, contrib.participant_id)
    is_owner = ride.owner_id == user.id
    if not is_owner and participant.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this contribution")
    return contrib, ride, participant, is_owner


def _require_open(contrib: FareContribution) -> None:
    if contrib.status != "PROPOSED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Contribution is {contrib.status} and can no longer be changed",
        )


@router.get("/rides/{ride_id}/contributions")
def list_ride_contributions(
    ride_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The creator sees every passenger's contribution. A passenger sees only their own."""
    ride = get_ride(db, ride_id)
    stmt = (
        select(FareContribution, RideParticipant)
        .join(RideParticipant, RideParticipant.id == FareContribution.participant_id)
        .where(FareContribution.ride_id == ride.id)
        .options(joinedload(RideParticipant.user).joinedload(User.profile))
        .order_by(FareContribution.created_at)
    )
    if ride.owner_id != current_user.id:
        stmt = stmt.where(RideParticipant.user_id == current_user.id)
    rows = db.execute(stmt).all()
    if not rows and ride.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Authorized ride participants only")

    ids = [contrib.id for contrib, _ in rows]
    # Oldest first, so the newest proposal and payment for each contribution are the ones kept.
    proposals = {
        a.contribution_id: a
        for a in db.scalars(
            select(ContributionAgreement)
            .where(ContributionAgreement.contribution_id.in_(ids))
            .order_by(ContributionAgreement.created_at)
        )
    }
    payments = {
        p.contribution_id: p
        for p in db.scalars(select(Payment).where(Payment.contribution_id.in_(ids)).order_by(Payment.created_at))
    }
    data = [
        {
            "id": contrib.id,
            "passenger": public_profile(participant.user, current_user, same_ride=True),
            "seats_allocated": participant.seats_allocated,
            "status": contrib.status,
            "agreed_amount": float(contrib.agreed_amount) if contrib.status in ("AGREED", "SETTLED") else None,
            "proposed_amount": float(proposals[contrib.id].proposed_amount),
            "accepted_by_owner": proposals[contrib.id].accepted_by_owner,
            "accepted_by_passenger": proposals[contrib.id].accepted_by_passenger,
            "payment_status": payments[contrib.id].status if contrib.id in payments else None,
        }
        for contrib, participant in rows
        if contrib.status != "CANCELLED"
    ]
    return ok_response("Contributions retrieved", data=data)


@router.post("/contributions/{contribution_id}/propose")
def propose_contribution(
    contribution_id: str,
    payload: ProposeContributionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    contrib, ride, participant, is_owner = _lock_contribution(db, contribution_id, current_user)
    _require_open(contrib)
    if not fits_trip_cost(db, ride, payload.proposed_amount, excluding=contrib.id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Contributions would exceed the ride's total cost",
        )

    agreement = ContributionAgreement(
        contribution_id=contrib.id,
        proposed_by=current_user.id,
        proposed_amount=payload.proposed_amount,
        accepted_by_owner=is_owner,
        accepted_by_passenger=not is_owner,
    )
    db.add(agreement)
    notify(
        db,
        participant.user_id if is_owner else ride.owner_id,
        "CONTRIBUTION_PROPOSED",
        "New contribution proposed",
        f"₹{payload.proposed_amount} was proposed for {route(ride)}.",
        ride,
    )
    db.commit()
    return ok_response(
        "Contribution proposal recorded",
        data={
            "agreement_id": agreement.id,
            "proposed_amount": float(agreement.proposed_amount),
            "accepted_by_owner": agreement.accepted_by_owner,
            "accepted_by_passenger": agreement.accepted_by_passenger,
        },
    )


@router.post("/contributions/{contribution_id}/agree")
def agree_contribution(
    contribution_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    contrib, ride, _, is_owner = _lock_contribution(db, contribution_id, current_user)
    _require_open(contrib)
    latest = db.scalar(
        select(ContributionAgreement)
        .where(ContributionAgreement.contribution_id == contrib.id)
        .order_by(ContributionAgreement.created_at.desc())
        .limit(1)
    )
    if not latest:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No proposal to agree on")

    if is_owner:
        latest.accepted_by_owner = True
    else:
        latest.accepted_by_passenger = True

    if latest.accepted_by_owner and latest.accepted_by_passenger:
        # Other passengers may have joined or agreed to more since this amount was proposed.
        if not fits_trip_cost(db, ride, latest.proposed_amount, excluding=contrib.id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Contributions would exceed the ride's total cost"
            )
        contrib.agreed_amount = latest.proposed_amount
        contrib.status = "AGREED" if latest.proposed_amount > 0 else "SETTLED"

    db.commit()
    return ok_response(
        "Contribution agreement updated",
        data={
            "contribution_id": contrib.id,
            "agreed_amount": float(contrib.agreed_amount),
            "status": contrib.status,
            "accepted_by_owner": latest.accepted_by_owner,
            "accepted_by_passenger": latest.accepted_by_passenger,
        },
    )


@router.post("/contributions/{contribution_id}/payments/cash", status_code=status.HTTP_201_CREATED)
def record_cash_payment(
    contribution_id: str,
    payload: CashPaymentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The passenger may say they have paid, but only the creator, who receives the cash, settles it."""
    contrib, ride, participant, is_owner = _lock_contribution(db, contribution_id, current_user)
    if contrib.status != "AGREED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Contribution must be AGREED before payment")
    if payload.amount != contrib.agreed_amount:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Payment must be the agreed amount of {contrib.agreed_amount}",
        )

    payment = db.scalar(select(Payment).where(Payment.contribution_id == contrib.id))
    if payment and not is_owner:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Payment already recorded")
    if not payment:
        payment = Payment(
            contribution_id=contrib.id, payer_id=participant.user_id, method="CASH", amount=payload.amount
        )
        db.add(payment)
    if is_owner:
        payment.status = "VERIFIED"
        contrib.status = "SETTLED"
        notify(
            db,
            participant.user_id,
            "PAYMENT_CONFIRMED",
            "Payment confirmed",
            f"Your ₹{payload.amount} for {route(ride)} was received.",
            ride,
        )
    else:
        payment.status = "RECORDED"
        notify(
            db,
            ride.owner_id,
            "PAYMENT_RECORDED",
            "Please confirm a payment",
            f"A passenger says they paid ₹{payload.amount} for {route(ride)}.",
            ride,
        )
    db.commit()
    return ok_response(
        "Cash contribution recorded",
        data={
            "payment_id": payment.id,
            "method": payment.method,
            "amount": float(payment.amount),
            "status": payment.status,
            "contribution_status": contrib.status,
        },
    )
