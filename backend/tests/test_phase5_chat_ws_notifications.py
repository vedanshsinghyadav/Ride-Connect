from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.websockets import WebSocketDisconnect

from app.core.database import Base, get_db
from app.core.rate_limit import rate_limiter
from app.main import create_app
from app.models.auth import User
from app.models.communication import Notification


@pytest.fixture()
def client(tmp_path):
    rate_limiter.reset()
    db_file = tmp_path / "phase5_test.db"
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


def _verified_student(tc: TestClient, SessionLocal, email: str, sap_id: str) -> tuple[str, str]:
    reg = tc.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "phone": "+919876543230",
            "password": "StrongPassword!123",
            "full_name": f"Chat {sap_id}",
            "sap_id": sap_id,
            "department": "SOCS",
            "campus": "BIDHOLI",
            "gender": "MALE",
            "graduation_year": 2027,
        },
    ).json()
    with SessionLocal() as db:
        u = db.query(User).filter(User.email == email).one()
        u.is_email_verified = True
        u.is_verified_student = True
        db.commit()
    tok = tc.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword!123"}).json()["access_token"]
    return reg["user_id"], tok


def test_ride_group_chat_and_websocket_acl(client):
    tc, SessionLocal = client
    _, owner_tok = _verified_student(tc, SessionLocal, "chatowner@stu.upes.ac.in", "500600001")
    _, pass_tok = _verified_student(tc, SessionLocal, "chatpass@stu.upes.ac.in", "500600002")
    _, out_tok = _verified_student(tc, SessionLocal, "chatout@stu.upes.ac.in", "500600003")

    dep = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    ride_id = tc.post(
        "/api/v1/rides",
        headers={"Authorization": f"Bearer {owner_tok}"},
        json={
            "ride_type": "EXISTING_CAB",
            "publish_immediately": True,
            "pickup_label": "UPES Bidholi",
            "pickup_lat": 30.4159,
            "pickup_lng": 77.9668,
            "destination_label": "Clock Tower",
            "destination_lat": 30.3244,
            "destination_lng": 78.0418,
            "departure_at": dep,
            "total_seats": 2,
            "total_cost": 400.0,
            "suggested_contribution": 200.0,
            "external_cab": {"cab_provider": "RAPIDO", "extra_passengers_permitted": True},
        },
    ).json()["data"]["id"]

    req_id = tc.post(
        f"/api/v1/rides/{ride_id}/join-requests",
        headers={"Authorization": f"Bearer {pass_tok}"},
        json={"seats_requested": 1},
    ).json()["data"]["id"]
    tc.post(f"/api/v1/join-requests/{req_id}/accept", headers={"Authorization": f"Bearer {owner_tok}"})

    # Outsider cannot open ride group chat
    assert (
        tc.post(f"/api/v1/conversations/ride/{ride_id}", headers={"Authorization": f"Bearer {out_tok}"}).status_code
        == 403
    )

    conv_resp = tc.post(f"/api/v1/conversations/ride/{ride_id}", headers={"Authorization": f"Bearer {pass_tok}"})
    assert conv_resp.status_code == 200
    conv_id = conv_resp.json()["data"]["id"]

    # WebSocket rejects unauthenticated or outsider
    with pytest.raises(WebSocketDisconnect):
        with tc.websocket_connect(f"/api/v1/ws/conversations/{conv_id}"):
            pass
    with pytest.raises(WebSocketDisconnect):
        with tc.websocket_connect(f"/api/v1/ws/conversations/{conv_id}?token={out_tok}"):
            pass

    # Confirmed participant connects and receives message.new
    with tc.websocket_connect(f"/api/v1/ws/conversations/{conv_id}?token={pass_tok}") as ws:
        auth_ev = ws.receive_json()
        assert auth_ev["event_type"] == "connection.authenticated"

        send_resp = tc.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers={"Authorization": f"Bearer {owner_tok}"},
            json={"message_kind": "QUICK_PICKUP", "body": "At Bidholi main gate now"},
        )
        assert send_resp.status_code == 201
        ws_msg = ws.receive_json()
        assert ws_msg["event_type"] == "message.new"
        assert ws_msg["payload"]["body"] == "At Bidholi main gate now"


def test_notification_ownership_acl(client):
    tc, SessionLocal = client
    u1_id, u1_tok = _verified_student(tc, SessionLocal, "n1@stu.upes.ac.in", "500700001")
    _, u2_tok = _verified_student(tc, SessionLocal, "n2@stu.upes.ac.in", "500700002")

    with SessionLocal() as db:
        n = Notification(user_id=u1_id, notif_type="JOIN_ACCEPTED", title="Approved", body="Seat confirmed")
        db.add(n)
        db.commit()
        db.refresh(n)
        notif_id = n.id

    assert (
        tc.patch(f"/api/v1/notifications/{notif_id}/read", headers={"Authorization": f"Bearer {u2_tok}"}).status_code
        == 404
    )
    ok = tc.patch(f"/api/v1/notifications/{notif_id}/read", headers={"Authorization": f"Bearer {u1_tok}"})
    assert ok.status_code == 200
    assert ok.json()["data"]["is_read"] is True
