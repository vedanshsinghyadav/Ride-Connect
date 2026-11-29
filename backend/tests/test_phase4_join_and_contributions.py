from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.core.rate_limit import rate_limiter
from app.main import create_app
from app.models.auth import User


@pytest.fixture()
def client(tmp_path):
    rate_limiter.reset()
    db_file = tmp_path / "phase4_test.db"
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
    rate_limiter.reset()


def _verified_student(tc: TestClient, SessionLocal, email: str, sap_id: str) -> dict[str, str]:
    tc.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "phone": "+919876543220",
            "password": "StrongPassword!123",
            "full_name": f"Student {sap_id}",
            "sap_id": sap_id,
            "department": "SOCS",
            "campus": "BIDHOLI",
            "gender": "MALE",
            "graduation_year": 2027,
        },
    )
    with SessionLocal() as db:
        u = db.query(User).filter(User.email == email).one()
        u.is_email_verified = True
        u.is_verified_student = True
        db.commit()
    tok = tc.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword!123"}).json()
    return {"Authorization": f"Bearer {tok['access_token']}"}


def _create_cab_ride(tc: TestClient, owner_headers: dict[str, str], seats: int = 1) -> str:
    dep = (datetime.now(UTC) + timedelta(hours=4)).isoformat()
    res = tc.post(
        "/api/v1/rides",
        headers=owner_headers,
        json={
            "ride_type": "EXISTING_CAB",
            "publish_immediately": True,
            "pickup_label": "UPES Bidholi",
            "pickup_lat": 30.4159,
            "pickup_lng": 77.9668,
            "destination_label": "Dehradun Railway Station",
            "destination_lat": 30.3145,
            "destination_lng": 78.0339,
            "departure_at": dep,
            "total_seats": seats,
            "total_cost": 600.0,
            "suggested_contribution": 300.0,
            "external_cab": {"cab_provider": "UBER", "extra_passengers_permitted": True},
        },
    )
    assert res.status_code == 201
    return res.json()["data"]["id"]


def test_join_request_overbooking_prevention_and_participant_acl(client):
    tc, SessionLocal = client
    owner = _verified_student(tc, SessionLocal, "p4owner@stu.upes.ac.in", "500400001")
    p1 = _verified_student(tc, SessionLocal, "p4pass1@stu.upes.ac.in", "500400002")
    p2 = _verified_student(tc, SessionLocal, "p4pass2@stu.upes.ac.in", "500400003")

    ride_id = _create_cab_ride(tc, owner, seats=1)

    # Owner cannot request own ride
    assert (
        tc.post(f"/api/v1/rides/{ride_id}/join-requests", headers=owner, json={"seats_requested": 1}).status_code == 400
    )

    # P1 sends request; duplicate blocked
    r1 = tc.post(f"/api/v1/rides/{ride_id}/join-requests", headers=p1, json={"seats_requested": 1})
    assert r1.status_code == 201
    req1_id = r1.json()["data"]["id"]
    assert tc.post(f"/api/v1/rides/{ride_id}/join-requests", headers=p1, json={"seats_requested": 1}).status_code == 409

    # P2 sends request while ride still has 1 seat
    r2 = tc.post(f"/api/v1/rides/{ride_id}/join-requests", headers=p2, json={"seats_requested": 1})
    assert r2.status_code == 201
    req2_id = r2.json()["data"]["id"]

    # Non-owner cannot view incoming requests or accept
    assert tc.get(f"/api/v1/rides/{ride_id}/join-requests", headers=p1).status_code == 403
    assert tc.post(f"/api/v1/join-requests/{req1_id}/accept", headers=p1).status_code == 403

    # Owner accepts P1 -> available_seats=0, ride_status=FULL
    acc1 = tc.post(f"/api/v1/join-requests/{req1_id}/accept", headers=owner)
    assert acc1.status_code == 200
    assert acc1.json()["data"]["ride_status"] == "FULL"
    assert acc1.json()["data"]["available_seats"] == 0
    assert acc1.json()["data"]["participation_code"].startswith("RC-")

    # Accepting P2 fails -> overbooking prevented
    acc2 = tc.post(f"/api/v1/join-requests/{req2_id}/accept", headers=owner)
    assert acc2.status_code == 409

    # Participant ACL: P1 & owner can view participants; P2 cannot
    assert tc.get(f"/api/v1/rides/{ride_id}/participants", headers=p1).status_code == 200
    assert tc.get(f"/api/v1/rides/{ride_id}/participants", headers=p2).status_code == 403

    # P1 leaves -> seat restored and ride returns to PUBLISHED
    leave = tc.post(f"/api/v1/rides/{ride_id}/participants/leave", headers=p1)
    assert leave.status_code == 200
    assert leave.json()["data"]["available_seats"] == 1
    assert leave.json()["data"]["ride_status"] == "PUBLISHED"


def test_fare_contribution_agreement_and_cash_ledger(client):
    tc, SessionLocal = client
    owner = _verified_student(tc, SessionLocal, "cowner@stu.upes.ac.in", "500500001")
    passenger = _verified_student(tc, SessionLocal, "cpass@stu.upes.ac.in", "500500002")
    outsider = _verified_student(tc, SessionLocal, "cout@stu.upes.ac.in", "500500003")

    ride_id = _create_cab_ride(tc, owner, seats=2)
    req_id = tc.post(
        f"/api/v1/rides/{ride_id}/join-requests",
        headers=passenger,
        json={"seats_requested": 1, "proposed_contribution": 250.0},
    ).json()["data"]["id"]
    contrib_id = tc.post(f"/api/v1/join-requests/{req_id}/accept", headers=owner).json()["data"]["contribution_id"]

    # Outsider cannot propose/agree/record cash
    assert tc.post(f"/api/v1/contributions/{contrib_id}/agree", headers=outsider).status_code == 403

    # Cash payment blocked until BOTH owner & passenger agree
    assert (
        tc.post(
            f"/api/v1/contributions/{contrib_id}/payments/cash", headers=passenger, json={"amount": 250.0}
        ).status_code
        == 409
    )

    # Passenger agrees -> locks AGREED
    agree = tc.post(f"/api/v1/contributions/{contrib_id}/agree", headers=passenger)
    assert agree.status_code == 200
    assert agree.json()["data"]["status"] == "AGREED"

    # Cash payment succeeds -> SETTLED
    pay = tc.post(f"/api/v1/contributions/{contrib_id}/payments/cash", headers=passenger, json={"amount": 250.0})
    assert pay.status_code == 201
    assert pay.json()["data"]["status"] == "RECORDED"
