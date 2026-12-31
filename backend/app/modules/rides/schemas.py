from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from app.core.places import find_place
from app.modules.rides.service import covers_every_seat

RideType = Literal["EXISTING_CAB", "PERSONAL_VEHICLE", "PLANNED_TRIP"]
Money = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]


class ExternalCabInfo(BaseModel):
    cab_provider: Literal["UBER", "OLA", "RAPIDO", "LOCAL_CAB", "OTHER"]
    booking_ref: str | None = Field(default=None, max_length=64)
    driver_vehicle_note: str | None = Field(default=None, max_length=255)
    extra_passengers_permitted: bool = True


class RideStopIn(BaseModel):
    stop_order: int = Field(ge=1, le=20)
    stop_label: str = Field(min_length=2, max_length=200)
    stop_lat: float = Field(ge=-90, le=90)
    stop_lng: float = Field(ge=-180, le=180)


class RidePreferencesIn(BaseModel):
    female_only: bool = False
    # A confirmed UPES email is enough to join unless the creator asks for an approved student ID.
    verified_students_only: bool = False
    max_detour_meters: int = Field(default=1500, ge=0, le=15000)
    instructions: str | None = Field(default=None, max_length=500)


class RideCreateRequest(BaseModel):
    ride_type: RideType
    publish_immediately: bool = True
    vehicle_id: str | None = None
    pickup_label: str = Field(min_length=2, max_length=200)
    pickup_lat: float | None = Field(default=None, ge=-90, le=90)
    pickup_lng: float | None = Field(default=None, ge=-180, le=180)
    destination_label: str = Field(min_length=2, max_length=200)
    destination_lat: float | None = Field(default=None, ge=-90, le=90)
    destination_lng: float | None = Field(default=None, ge=-180, le=180)
    departure_at: datetime
    estimated_arrival_at: datetime | None = None
    total_seats: int = Field(ge=1, le=6)
    total_cost: Money
    suggested_contribution: Money
    external_cab: ExternalCabInfo | None = None
    stops: list[RideStopIn] = Field(default_factory=list)
    preferences: RidePreferencesIn = Field(default_factory=RidePreferencesIn)

    @model_validator(mode="after")
    def validate_model_rules(self):
        if self.ride_type == "EXISTING_CAB":
            if not self.external_cab:
                raise ValueError("external_cab details are required for EXISTING_CAB rides")
            if not self.external_cab.extra_passengers_permitted:
                raise ValueError("Additional passengers must be permitted by the cab arrangement")
        if self.ride_type == "PERSONAL_VEHICLE" and not self.vehicle_id:
            raise ValueError("vehicle_id is required for PERSONAL_VEHICLE rides")
        if self.ride_type != "EXISTING_CAB" and self.external_cab:
            raise ValueError("external_cab is only for EXISTING_CAB rides")
        if not covers_every_seat(self.total_cost, self.suggested_contribution, self.total_seats):
            raise ValueError("suggested_contribution for every seat cannot exceed total_cost")
        if len({s.stop_order for s in self.stops}) != len(self.stops):
            raise ValueError("Each stop needs its own stop_order")
        return self

    @model_validator(mode="after")
    def fill_known_places(self):
        """A place on the common list needs no coordinates; any other place may be given by name alone."""
        for end in ("pickup", "destination"):
            lat, lng = getattr(self, f"{end}_lat"), getattr(self, f"{end}_lng")
            if (lat is None) != (lng is None):
                raise ValueError(f"Give both {end}_lat and {end}_lng, or neither")
            place = find_place(getattr(self, f"{end}_label"))
            if lat is None and place:
                setattr(self, f"{end}_lat", place.lat)
                setattr(self, f"{end}_lng", place.lng)
        return self


class RideUpdateRequest(BaseModel):
    departure_at: datetime | None = None
    total_cost: Money | None = None
    suggested_contribution: Money | None = None
    instructions: str | None = Field(default=None, max_length=500)
