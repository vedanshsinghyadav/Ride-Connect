from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import ok_response
from app.models.auth import User
from app.models.participation import ContributionAgreement, FareContribution, Payment, RideParticipant
from app.models.ride import Ride
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/contributions", tags=["Fare Contributions"])


class ProposeContributionRequest(BaseModel):
    proposed_amount: float = Field(ge=0)


class CashPaymentRequest(BaseModel):
    amount: float = Field(gt=0)


def _authorize_contribution_party(
    db: Session, contrib: FareContribution, user_id: str
) -> tuple[Ride, RideParticipant, bool, bool]:
    ride = db.get(Ride, contrib.ride_id)
    participant = db.get(RideParticipant, contrib.participant_id)
    if not ride or not participant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contribution context not found")
    is_owner = ride.owner_id == user_id
    is_passenger = participant.user_id == user_id
    if not is_owner and not is_passenger:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this contribution")
    return ride, participant, is_owner, is_passenger


@router.post("/{contribution_id}/propose")
def propose_contribution(
    contribution_id: str,
    payload: ProposeContributionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    contrib = db.get(FareContribution, contribution_id)
    if not contrib:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contribution not found")
    _, _, is_owner, is_passenger = _authorize_contribution_party(db, contrib, current_user.id)
    if contrib.status in ("AGREED", "SETTLED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Agreed contribution cannot be silently modified"
        )

    agreement = ContributionAgreement(
        contribution_id=contrib.id,
        proposed_by=current_user.id,
        proposed_amount=payload.proposed_amount,
        accepted_by_owner=is_owner,
        accepted_by_passenger=is_passenger,
    )
    db.add(agreement)
    db.commit()
    db.refresh(agreement)
    return ok_response(
        "Contribution proposal recorded",
        data={
            "agreement_id": agreement.id,
            "proposed_amount": float(agreement.proposed_amount),
            "accepted_by_owner": agreement.accepted_by_owner,
            "accepted_by_passenger": agreement.accepted_by_passenger,
        },
    )


@router.post("/{contribution_id}/agree")
def agree_contribution(
    contribution_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    contrib = db.get(FareContribution, contribution_id)
    if not contrib:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contribution not found")
    _, _, is_owner, is_passenger = _authorize_contribution_party(db, contrib, current_user.id)

    latest = db.scalar(
        select(ContributionAgreement)
        .where(ContributionAgreement.contribution_id == contrib.id)
        .order_by(ContributionAgreement.created_at.desc())
    )
    if not latest:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No proposal to agree on")

    if is_owner:
        latest.accepted_by_owner = True
    if is_passenger:
        latest.accepted_by_passenger = True

    if latest.accepted_by_owner and latest.accepted_by_passenger:
        contrib.agreed_amount = latest.proposed_amount
        contrib.status = "AGREED"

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


@router.post("/{contribution_id}/payments/cash", status_code=status.HTTP_201_CREATED)
def record_cash_payment(
    contribution_id: str,
    payload: CashPaymentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    contrib = db.get(FareContribution, contribution_id)
    if not contrib:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contribution not found")
    _, participant, _, _ = _authorize_contribution_party(db, contrib, current_user.id)
    if contrib.status != "AGREED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Contribution must be AGREED before payment")

    payment = Payment(
        contribution_id=contrib.id,
        payer_id=participant.user_id,
        method="CASH",
        amount=payload.amount,
        status="RECORDED",
    )
    contrib.status = "SETTLED"
    db.add(payment)
    db.commit()
    db.refresh(payment)
    return ok_response(
        "Cash contribution recorded",
        data={
            "payment_id": payment.id,
            "method": payment.method,
            "amount": float(payment.amount),
            "status": payment.status,
        },
    )
