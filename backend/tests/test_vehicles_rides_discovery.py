from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import create_app
from app.models.auth import User


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "phase3_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def _override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as tc:
        yield tc, TestingSession


def _create_verified_student(
    tc: TestClient, SessionLocal, email: str, sap_id: str, gender: str = "MALE"
) -> dict[str, str]:
    tc.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "phone": "+919876543211",
            "password": "StrongPassword!123",
            "full_name": f"Student {sap_id}",
            "sap_id": sap_id,
            "department": "SOCS",
            "campus": "BIDHOLI",
            "gender": gender,
            "graduation_year": 2027,
        },
    )
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).one()
        user.is_email_verified = True
        user.is_verified_student = True
        db.commit()

    tokens = tc.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword!123"}).json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_existing_cab_ride_masks_private_ref_in_discovery(client):
    tc, SessionLocal = client
    owner_headers = _create_verified_student(tc, SessionLocal, "owner1@stu.upes.ac.in", "500100001")
    seeker_headers = _create_verified_student(tc, SessionLocal, "seeker1@stu.upes.ac.in", "500100002")

    dep = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    create_resp = tc.post(
        "/api/v1/rides",
        headers=owner_headers,
        json={
            "ride_type": "EXISTING_CAB",
            "publish_immediately": True,
            "pickup_label": "UPES Bidholi Gate",
            "pickup_lat": 30.4159,
            "pickup_lng": 77.9668,
            "destination_label": "ISBT Dehradun",
            "destination_lat": 30.2896,
            "destination_lng": 77.9985,
            "departure_at": dep,
            "total_seats": 3,
            "total_cost": 900.0,
            "suggested_contribution": 225.0,
            "external_cab": {
                "cab_provider": "UBER",
                "booking_ref": "SECRET-PNR-999",
                "extra_passengers_permitted": True,
            },
        },
    )
    assert create_resp.status_code == 201
    assert create_resp.json()["data"]["external_cab"]["has_private_booking_ref"] is True

    # Discovery returns match_score + explanation, and NEVER exposes booking_ref
    search_resp = tc.get(
        "/api/v1/discovery/search",
        headers=seeker_headers,
        params={"pickup_lat": 30.4160, "pickup_lng": 77.9670, "dest_lat": 30.2900, "dest_lng": 77.9980},
    )
    assert search_resp.status_code == 200
    body = search_resp.json()
    assert body["success"] is True
    assert len(body["data"]) == 1
    ride_hit = body["data"][0]
    assert ride_hit["match_score"] > 0.7
    assert "has_private_booking_ref" not in ride_hit["external_cab"]
    assert "booking_ref" not in str(ride_hit)


def test_personal_vehicle_requires_verified_vehicle_and_female_only_gate(client):
    tc, SessionLocal = client
    female_owner = _create_verified_student(tc, SessionLocal, "diya@stu.upes.ac.in", "500200001", gender="FEMALE")
    male_seeker = _create_verified_student(tc, SessionLocal, "rohan@stu.upes.ac.in", "500200002", gender="MALE")
    female_seeker = _create_verified_student(tc, SessionLocal, "ananya@stu.upes.ac.in", "500200003", gender="FEMALE")

    # Register personal vehicle
    veh = tc.post(
        "/api/v1/vehicles",
        headers=female_owner,
        json={
            "vehicle_kind": "FOUR_WHEELER",
            "reg_number": "UK07AB1234",
            "make_model": "Hyundai i20",
            "color": "White",
            "max_passenger_seats": 3,
        },
    )
    assert veh.status_code == 201
    veh_id = veh.json()["data"]["id"]

    dep = (datetime.now(UTC) + timedelta(hours=5)).isoformat()
    # Unverified vehicle cannot be used to post a ride
    blocked = tc.post(
        "/api/v1/rides",
        headers=female_owner,
        json={
            "ride_type": "PERSONAL_VEHICLE",
            "vehicle_id": veh_id,
            "pickup_label": "UPES Kandoli",
            "pickup_lat": 30.3910,
            "pickup_lng": 77.9970,
            "destination_label": "Clock Tower",
            "destination_lat": 30.3244,
            "destination_lng": 78.0418,
            "departure_at": dep,
            "total_seats": 2,
            "total_cost": 300.0,
            "suggested_contribution": 100.0,
            "preferences": {"female_only": True},
        },
    )
    assert blocked.status_code == 403

    # Mark vehicle verified directly in test DB
    with SessionLocal() as db:
        from app.models.ride import Vehicle

        v = db.get(Vehicle, veh_id)
        v.is_verified = True
        db.commit()

    ok = tc.post(
        "/api/v1/rides",
        headers=female_owner,
        json={
            "ride_type": "PERSONAL_VEHICLE",
            "vehicle_id": veh_id,
            "pickup_label": "UPES Kandoli",
            "pickup_lat": 30.3910,
            "pickup_lng": 77.9970,
            "destination_label": "Clock Tower",
            "destination_lat": 30.3244,
            "destination_lng": 78.0418,
            "departure_at": dep,
            "total_seats": 2,
            "total_cost": 300.0,
            "suggested_contribution": 100.0,
            "preferences": {"female_only": True},
        },
    )
    assert ok.status_code == 201

    # Male seeker must NOT see female_only ride; female seeker MUST see it
    male_res = tc.get(
        "/api/v1/discovery/search",
        headers=male_seeker,
        params={"pickup_lat": 30.3910, "pickup_lng": 77.9970, "dest_lat": 30.3244, "dest_lng": 78.0418},
    ).json()
    assert len(male_res["data"]) == 0

    female_res = tc.get(
        "/api/v1/discovery/search",
        headers=female_seeker,
        params={"pickup_lat": 30.3910, "pickup_lng": 77.9970, "dest_lat": 30.3244, "dest_lng": 78.0418},
    ).json()
    assert len(female_res["data"]) == 1
