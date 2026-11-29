from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.auth import new_uuid, utcnow


class JoinRequest(Base):
    __tablename__ = "join_requests"
    __table_args__ = (CheckConstraint("seats_requested >= 1 AND seats_requested <= 4", name="chk_seats_req"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    ride_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rides.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    requester_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    seats_requested: Mapped[int] = mapped_column(SmallInteger, default=1, nullable=False)
    proposed_contribution: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    pickup_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class RideParticipant(Base):
    __tablename__ = "ride_participants"
    __table_args__ = (UniqueConstraint("ride_id", "user_id", name="uq_ride_participant"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    participation_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    ride_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rides.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    join_request_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("join_requests.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    seats_allocated: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="CONFIRMED", nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class FareContribution(Base):
    __tablename__ = "fare_contributions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    ride_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rides.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    participant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ride_participants.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    split_rule: Mapped[str] = mapped_column(String(16), default="EQUAL", nullable=False)
    agreed_amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="PROPOSED", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class ContributionAgreement(Base):
    __tablename__ = "contribution_agreements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    contribution_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("fare_contributions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    proposed_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    proposed_amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    accepted_by_owner: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    accepted_by_passenger: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    contribution_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("fare_contributions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    payer_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    method: Mapped[str] = mapped_column(String(20), nullable=False)  # CASH | SANDBOX_UPI
    amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="RECORDED", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
