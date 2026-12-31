from typing import Literal

from pydantic import BaseModel, Field


class VehicleRejectRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class VehicleCreateRequest(BaseModel):
    vehicle_kind: Literal["TWO_WHEELER", "FOUR_WHEELER"]
    reg_number: str = Field(min_length=5, max_length=20)
    make_model: str = Field(min_length=2, max_length=100)
    color: str = Field(min_length=2, max_length=40)
    max_passenger_seats: int = Field(ge=1, le=6)
