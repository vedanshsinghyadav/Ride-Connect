from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.clock import iso
from app.core.database import get_db
from app.core.rate_limit import rate_limiter
from app.core.responses import ok_response
from app.core.security import decrypt_sensitive, encrypt_sensitive, keyed_hash
from app.models.auth import AuditLog, User
from app.models.ride import Vehicle
from app.modules.auth.dependencies import get_current_user, require_confirmed_email, require_roles
from app.modules.notifications.service import notify
from app.modules.vehicles.schemas import VehicleCreateRequest, VehicleRejectRequest

router = APIRouter(prefix="/vehicles", tags=["Vehicles"])


def _lock_vehicle(db: Session, vehicle_id: str) -> Vehicle:
    vehicle = db.get(Vehicle, vehicle_id, with_for_update=True)
    if not vehicle or vehicle.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")
    return vehicle


@router.post("", status_code=status.HTTP_201_CREATED)
def register_vehicle(
    payload: VehicleCreateRequest,
    current_user: User = Depends(require_confirmed_email),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"vehicle:{current_user.id}", max_requests=10, window_seconds=3600)
    normalized_reg = payload.reg_number.strip().upper().replace(" ", "")
    reg_hash = keyed_hash(normalized_reg)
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
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Vehicle already registered") from exc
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


@router.get("/admin/pending")
def list_pending_vehicles(_admin: User = Depends(require_roles("ADMIN")), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Vehicle)
        .where(Vehicle.is_verified.is_(False), Vehicle.deleted_at.is_(None))
        .options(joinedload(Vehicle.owner).joinedload(User.profile))
        .order_by(Vehicle.created_at)
    ).all()
    data = [
        {
            "id": v.id,
            "vehicle_kind": v.vehicle_kind,
            "reg_number": decrypt_sensitive(v.reg_number_encrypted),
            "make_model": v.make_model,
            "color": v.color,
            "max_passenger_seats": v.max_passenger_seats,
            "owner": {
                "full_name": v.owner.profile.full_name if v.owner.profile else None,
                "email": v.owner.email,
                "is_verified_student": v.owner.is_verified_student,
            },
            "created_at": iso(v.created_at),
        }
        for v in rows
    ]
    return ok_response("Pending vehicles retrieved", data=data)


@router.post("/admin/{vehicle_id}/approve")
def admin_approve_vehicle(
    vehicle_id: str,
    admin_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    vehicle = _lock_vehicle(db, vehicle_id)
    if not vehicle.is_verified:
        notify(
            db,
            vehicle.owner_id,
            "VEHICLE_APPROVED",
            "Vehicle approved",
            f"You can now offer rides in your {vehicle.make_model}.",
        )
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


@router.post("/admin/{vehicle_id}/reject")
def admin_reject_vehicle(
    vehicle_id: str,
    payload: VehicleRejectRequest,
    admin_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """Remove a waiting vehicle, which also frees its number for whoever really owns it."""
    vehicle = _lock_vehicle(db, vehicle_id)
    if vehicle.is_verified:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Vehicle is already approved")
    notify(db, vehicle.owner_id, "VEHICLE_REJECTED", "Vehicle not approved", f"{vehicle.make_model}: {payload.reason}")
    db.add(AuditLog(actor_id=admin_user.id, action="VEHICLE_REJECTED", entity_type="VEHICLE", entity_id=vehicle.id))
    db.delete(vehicle)
    db.commit()
    return ok_response("Vehicle rejected", data={"id": vehicle_id})
