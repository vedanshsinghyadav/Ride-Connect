from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.core.database import Base, get_db
from app.core.rate_limit import rate_limiter
from app.main import create_app
from app.models.auth import User


@pytest.fixture()
def client(tmp_path):
    rate_limiter.reset()
    db_file = tmp_path / "sec_remediation.db"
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


def _create_verified_user(
    tc: TestClient, SessionLocal, email: str, sap_id: str, gender: str = "MALE"
) -> dict[str, str]:
    tc.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "phone": "+919876543219",
            "password": "StrongPassword!123",
            "full_name": f"Sec {sap_id}",
            "sap_id": sap_id,
            "department": "SOCS",
            "campus": "BIDHOLI",
            "gender": gender,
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


def test_vuln01_rejects_dev_secrets_in_production():
    with pytest.raises(ValidationError):
        Settings(APP_ENV="production")


def test_vuln02_login_rate_limiter_blocks_burst(client):
    tc, _ = client
    for _ in range(10):
        resp = tc.post("/api/v1/auth/login", json={"email": "burst@stu.upes.ac.in", "password": "wrong"})
        assert resp.status_code == 401
    blocked = tc.post("/api/v1/auth/login", json={"email": "burst@stu.upes.ac.in", "password": "wrong"})
    assert blocked.status_code == 429


def test_vuln03_and_vuln04_ride_draft_female_only_and_patch_invariants(client):
    tc, SessionLocal = client
    female_owner = _create_verified_user(tc, SessionLocal, "fowner@stu.upes.ac.in", "500300001", gender="FEMALE")
    male_other = _create_verified_user(tc, SessionLocal, "mother@stu.upes.ac.in", "500300002", gender="MALE")

    dep = (datetime.now(UTC) + timedelta(hours=6)).isoformat()
    draft = tc.post(
        "/api/v1/rides",
        headers=female_owner,
        json={
            "ride_type": "EXISTING_CAB",
            "publish_immediately": False,
            "pickup_label": "Bidholi",
            "pickup_lat": 30.4159,
            "pickup_lng": 77.9668,
            "destination_label": "ISBT",
            "destination_lat": 30.2896,
            "destination_lng": 77.9985,
            "departure_at": dep,
            "total_seats": 2,
            "total_cost": 600.0,
            "suggested_contribution": 200.0,
            "external_cab": {"cab_provider": "OLA", "extra_passengers_permitted": True},
            "preferences": {"female_only": True},
        },
    ).json()["data"]
    ride_id = draft["id"]

    # Non-owner cannot view DRAFT ride
    assert tc.get(f"/api/v1/rides/{ride_id}", headers=male_other).status_code == 404

    # Publish -> male still blocked by female_only gate
    assert tc.post(f"/api/v1/rides/{ride_id}/publish", headers=female_owner).status_code == 200
    assert tc.get(f"/api/v1/rides/{ride_id}", headers=male_other).status_code == 403

    # PATCH invariants: cannot set suggested_contribution > total_cost or past departure_at
    assert (
        tc.patch(f"/api/v1/rides/{ride_id}", headers=female_owner, json={"suggested_contribution": 999.0}).status_code
        == 422
    )
    past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    assert tc.patch(f"/api/v1/rides/{ride_id}", headers=female_owner, json={"departure_at": past}).status_code == 422


def test_vuln05_security_headers_present(client):
    tc, _ = client
    resp = tc.get("/api/v1/health")
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
