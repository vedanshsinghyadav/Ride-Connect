from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import ok_response
from app.core.security import encrypt_sensitive, sha256_hex
from app.models.auth import AuditLog, User
from app.models.ride import Vehicle
from app.modules.auth.dependencies import get_current_user, require_roles
from app.modules.vehicles.schemas import VehicleCreateRequest

router = APIRouter(prefix="/vehicles", tags=["Vehicles"])


@router.post("", status_code=status.HTTP_201_CREATED)
def register_vehicle(
    payload: VehicleCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    normalized_reg = payload.reg_number.strip().upper().replace(" ", "")
    reg_hash = sha256_hex(normalized_reg)
    if db.scalar(select(Vehicle).where(Vehicle.reg_number_hash == reg_hash)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Vehicle already registered")

    vehicle = Vehicle(
        owner_id=current_user.id,
        vehicle_kind=payload.vehicle_kind,
        reg_number_encrypted=encrypt_sensitive(normalized_reg),
        reg_number_hash=reg_hash,
        make_model=payload.make_model.strip(),
        color=payload.color.strip(),
        max_passenger_seats=payload.max_passenger_seats,
        is_verified=False,
    )
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    return ok_response(
        "Vehicle registered; pending verification",
        data={
            "id": vehicle.id,
            "vehicle_kind": vehicle.vehicle_kind,
            "make_model": vehicle.make_model,
            "color": vehicle.color,
            "max_passenger_seats": vehicle.max_passenger_seats,
            "is_verified": vehicle.is_verified,
        },
    )


@router.get("/mine")
def list_my_vehicles(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Vehicle).where(Vehicle.owner_id == current_user.id, Vehicle.deleted_at.is_(None))).all()
    data = [
        {
            "id": v.id,
            "vehicle_kind": v.vehicle_kind,
            "make_model": v.make_model,
            "color": v.color,
            "max_passenger_seats": v.max_passenger_seats,
            "is_verified": v.is_verified,
        }
        for v in rows
    ]
    return ok_response("Vehicles retrieved", data=data)


@router.post("/admin/{vehicle_id}/approve")
def admin_approve_vehicle(
    vehicle_id: str,
    admin_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    vehicle = db.get(Vehicle, vehicle_id)
    if not vehicle or vehicle.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")

    vehicle.is_verified = True
    db.add(
        AuditLog(
            actor_id=admin_user.id,
            action="VEHICLE_APPROVED",
            entity_type="VEHICLE",
            entity_id=vehicle.id,
        )
    )
    db.commit()
    return ok_response("Vehicle approved", data={"id": vehicle.id, "is_verified": True})
