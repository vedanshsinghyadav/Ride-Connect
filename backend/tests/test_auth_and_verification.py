import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

# Configure isolated test DB before importing app modules
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"

from app.core.database import Base, get_db  # noqa: E402
from app.core.security import hash_password, keyed_hash  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.auth import AuditLog, OTPVerification, User, UserRole  # noqa: E402


@pytest.fixture()
def client():
    engine = create_engine(f"sqlite:///{_tmp_db.name}", connect_args={"check_same_thread": False})
    Base.metadata.drop_all(bind=engine)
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


def _register_payload(email: str = "aarav.test@stu.upes.ac.in", sap_id: str = "500123456"):
    return {
        "email": email,
        "phone": "+919876543210",
        "password": "StrongPassword!123",
        "full_name": "Aarav Test",
        "sap_id": sap_id,
        "department": "School of Computer Science",
        "campus": "BIDHOLI",
        "gender": "MALE",
        "graduation_year": 2027,
    }


def test_health_check(client):
    tc, _ = client
    resp = tc.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_rejects_non_upes_email_domain(client):
    tc, _ = client
    resp = tc.post("/api/v1/auth/register", json=_register_payload(email="student@gmail.com"))
    assert resp.status_code == 422


def test_register_duplicate_and_otp_verification(client):
    tc, SessionLocal = client
    resp = tc.post("/api/v1/auth/register", json=_register_payload())
    assert resp.status_code == 201
    data = resp.json()
    assert data["is_email_verified"] is False
    assert data["is_verified_student"] is False

    # Duplicate email blocked
    dup = tc.post("/api/v1/auth/register", json=_register_payload(sap_id="500999999"))
    assert dup.status_code == 409

    # Set known OTP hash for deterministic test verification
    with SessionLocal() as db:
        otp_row = db.scalar(select(OTPVerification))
        assert otp_row is not None
        otp_row.otp_hash = keyed_hash("123456")
        db.commit()

    bad_otp = tc.post("/api/v1/auth/verify-otp", json={"email": "aarav.test@stu.upes.ac.in", "otp_code": "000000"})
    assert bad_otp.status_code == 400

    good_otp = tc.post("/api/v1/auth/verify-otp", json={"email": "aarav.test@stu.upes.ac.in", "otp_code": "123456"})
    assert good_otp.status_code == 200
    assert good_otp.json()["verified"] is True


def test_login_refresh_rotation_and_reuse_detection(client):
    tc, _ = client
    tc.post("/api/v1/auth/register", json=_register_payload())

    login_resp = tc.post(
        "/api/v1/auth/login",
        json={"email": "aarav.test@stu.upes.ac.in", "password": "StrongPassword!123", "device_info": "pytest"},
    )
    assert login_resp.status_code == 200
    tokens = login_resp.json()
    assert "access_token" in tokens
    assert "refresh_token" in tokens

    # /me returns roles PASSENGER and RIDE_OWNER (never a commercial fleet role)
    me_resp = tc.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me_resp.status_code == 200
    assert set(me_resp.json()["roles"]) == {"PASSENGER", "RIDE_OWNER"}

    # Rotate refresh token
    refresh_resp = tc.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refresh_resp.status_code == 200
    new_tokens = refresh_resp.json()
    assert new_tokens["refresh_token"] != tokens["refresh_token"]

    # Reuse old refresh token -> must trigger reuse detection & revoke all sessions
    reuse_resp = tc.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reuse_resp.status_code == 401

    # Even the newly issued refresh token is now revoked
    blocked_new = tc.post("/api/v1/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]})
    assert blocked_new.status_code == 401


def test_student_verification_rbac_and_audit_log(client):
    tc, SessionLocal = client
    reg = tc.post("/api/v1/auth/register", json=_register_payload())
    student_id = reg.json()["user_id"]

    student_login = tc.post(
        "/api/v1/auth/login",
        json={"email": "aarav.test@stu.upes.ac.in", "password": "StrongPassword!123"},
    ).json()
    student_headers = {"Authorization": f"Bearer {student_login['access_token']}"}

    # Student confirms their email, then uploads a photo of their ID
    with SessionLocal() as db:
        db.get(User, student_id).is_email_verified = True
        db.commit()
    sub_resp = tc.post(
        "/api/v1/verification/student-id",
        files={"file": ("aarav-id-card.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 32, "image/png")},
        headers=student_headers,
    )
    assert sub_resp.status_code == 201
    verif_id = sub_resp.json()["id"]

    # Non-admin student cannot review
    forbidden = tc.post(
        f"/api/v1/verification/admin/{verif_id}/review",
        json={"decision": "APPROVED"},
        headers=student_headers,
    )
    assert forbidden.status_code == 403

    # Seed an ADMIN user directly in test DB
    with SessionLocal() as db:
        admin = User(
            email="admin@upes.ac.in",
            phone_encrypted=b"enc",
            password_hash=hash_password("AdminPass!123"),
            is_email_verified=True,
            is_verified_student=True,
        )
        db.add(admin)
        db.flush()
        db.add(UserRole(user_id=admin.id, role="ADMIN"))
        db.commit()

    admin_login = tc.post(
        "/api/v1/auth/login",
        json={"email": "admin@upes.ac.in", "password": "AdminPass!123"},
    ).json()
    admin_headers = {"Authorization": f"Bearer {admin_login['access_token']}"}

    approve_resp = tc.post(
        f"/api/v1/verification/admin/{verif_id}/review",
        json={"decision": "APPROVED"},
        headers=admin_headers,
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "APPROVED"

    # Student now has VERIFIED_STUDENT badge & role, plus AuditLog entry exists
    me_after = tc.get("/api/v1/auth/me", headers=student_headers).json()
    assert me_after["is_verified_student"] is True
    assert "VERIFIED_STUDENT" in me_after["roles"]

    with SessionLocal() as db:
        logs = db.scalars(select(AuditLog).where(AuditLog.entity_id == verif_id)).all()
        assert len(logs) >= 2
        assert any(log.action == "STUDENT_VERIFICATION_APPROVED" for log in logs)
        assert db.get(User, student_id).is_verified_student is True
