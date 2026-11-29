from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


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
    verified_students_only: bool = True
    max_detour_meters: int = Field(default=1500, ge=0, le=15000)
    instructions: str | None = Field(default=None, max_length=500)


class RideCreateRequest(BaseModel):
    ride_type: Literal["EXISTING_CAB", "PERSONAL_VEHICLE"]
    publish_immediately: bool = True
    vehicle_id: str | None = None
    pickup_label: str = Field(min_length=2, max_length=200)
    pickup_lat: float = Field(ge=-90, le=90)
    pickup_lng: float = Field(ge=-180, le=180)
    destination_label: str = Field(min_length=2, max_length=200)
    destination_lat: float = Field(ge=-90, le=90)
    destination_lng: float = Field(ge=-180, le=180)
    departure_at: datetime
    estimated_arrival_at: datetime | None = None
    total_seats: int = Field(ge=1, le=6)
    total_cost: float = Field(ge=0)
    suggested_contribution: float = Field(ge=0)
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
        if self.suggested_contribution > self.total_cost and self.total_cost > 0:
            raise ValueError("suggested_contribution cannot exceed total_cost")
        return self


class RideUpdateRequest(BaseModel):
    departure_at: datetime | None = None
    total_cost: float | None = Field(default=None, ge=0)
    suggested_contribution: float | None = Field(default=None, ge=0)
    instructions: str | None = Field(default=None, max_length=500)
