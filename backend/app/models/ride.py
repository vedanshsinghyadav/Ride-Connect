from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.auth import new_uuid, utcnow

if TYPE_CHECKING:
    from app.models.auth import User


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    vehicle_kind: Mapped[str] = mapped_column(String(20), nullable=False)  # TWO_WHEELER | FOUR_WHEELER
    reg_number_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    reg_number_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    make_model: Mapped[str] = mapped_column(String(100), nullable=False)
    color: Mapped[str] = mapped_column(String(40), nullable=False)
    max_passenger_seats: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    owner: Mapped["User"] = relationship()


class Ride(Base):
    __tablename__ = "rides"
    __table_args__ = (
        CheckConstraint("total_seats > 0 AND total_seats <= 6", name="chk_total_seats"),
        CheckConstraint("available_seats >= 0 AND available_seats <= total_seats", name="chk_available_seats"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    vehicle_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=True
    )
    ride_type: Mapped[str] = mapped_column(String(20), nullable=False)  # EXISTING_CAB | PERSONAL_VEHICLE | PLANNED_TRIP
    pickup_label: Mapped[str] = mapped_column(String(200), nullable=False)
    destination_label: Mapped[str] = mapped_column(String(200), nullable=False)
    # Empty for a place that is known only by its name, such as a hometown.
    pickup_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    pickup_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    destination_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    destination_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    departure_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    estimated_arrival_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_seats: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    available_seats: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    total_cost: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    suggested_contribution: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    ride_status: Mapped[str] = mapped_column(String(20), default="DRAFT", nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    owner: Mapped["User"] = relationship()
    external_booking: Mapped["ExternalBookingRef | None"] = relationship(
        back_populates="ride", uselist=False, cascade="all, delete-orphan"
    )
    stops: Mapped[list["RideStop"]] = relationship(
        back_populates="ride", cascade="all, delete-orphan", order_by="RideStop.stop_order"
    )
    preferences: Mapped["RidePreference | None"] = relationship(
        back_populates="ride", uselist=False, cascade="all, delete-orphan"
    )


class ExternalBookingRef(Base):
    __tablename__ = "external_booking_refs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    ride_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rides.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    cab_provider: Mapped[str] = mapped_column(String(40), nullable=False)
    booking_ref_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    driver_vehicle_note_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    extra_passengers_permitted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    ride: Mapped["Ride"] = relationship(back_populates="external_booking")


class RideStop(Base):
    __tablename__ = "ride_stops"
    __table_args__ = (UniqueConstraint("ride_id", "stop_order", name="uq_ride_stop_order"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    ride_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rides.id", ondelete="CASCADE"), nullable=False, index=True
    )
    stop_order: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    stop_label: Mapped[str] = mapped_column(String(200), nullable=False)
    stop_lat: Mapped[float] = mapped_column(Float, nullable=False)
    stop_lng: Mapped[float] = mapped_column(Float, nullable=False)

    ride: Mapped["Ride"] = relationship(back_populates="stops")


class RidePreference(Base):
    __tablename__ = "ride_preferences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    ride_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rides.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    female_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verified_students_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    max_detour_meters: Mapped[int] = mapped_column(default=1500, nullable=False)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)

    ride: Mapped["Ride"] = relationship(back_populates="preferences")
