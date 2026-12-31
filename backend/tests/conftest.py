import os
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

# Before the app is imported, because it refuses to load without it.
os.environ.setdefault("APP_ENV", "test")

from app.core.database import Base, get_db
from app.core.rate_limit import rate_limiter
from app.main import create_app
from app.models.auth import User

BIDHOLI = {"pickup_label": "UPES Bidholi", "pickup_lat": 30.4159, "pickup_lng": 77.9668}
ISBT = {"destination_label": "ISBT Dehradun", "destination_lat": 30.2879, "destination_lng": 77.998}


@dataclass
class Student:
    id: str
    token: str

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


@dataclass
class Api:
    client: TestClient
    session: Callable[[], Session]
    # Every email the app sent, as (recipient, subject, body).
    outbox: list[tuple[str, str, str]] = field(default_factory=list)
    _count: int = field(default=0)

    def call(self, method: str, path: str, who: Student, expect: int | None = None, **kwargs) -> Any:
        """Send a request; with `expect`, check the status and return the response's data."""
        response = self.client.request(method, f"/api/v1{path}", headers=who.headers, **kwargs)
        if expect is None:
            return response
        assert response.status_code == expect, response.text
        return response.json().get("data")

    def code_sent_to(self, email: str) -> str:
        """The code in the newest email to this address."""
        body = next(body for to, _, body in reversed(self.outbox) if to == email)
        return re.search(r"\b\d{6}\b", body).group()

    def student(self, name: str, *, gender: str = "MALE", verified: bool = True, confirmed: bool = True) -> Student:
        """An account; `confirmed` means the email is confirmed, `verified` that an admin approved the student ID."""
        rate_limiter.reset()
        self._count += 1
        email = f"{name.lower().replace(' ', '.')}@stu.upes.ac.in"
        body = {
            "email": email,
            "phone": "+919876543210",
            "password": "StrongPassword!123",
            "full_name": name,
            "sap_id": f"5009{self._count:05d}",
            "department": "SOCS",
            "campus": "BIDHOLI",
            "gender": gender,
            "graduation_year": 2027,
        }
        user_id = self.client.post("/api/v1/auth/register", json=body).json()["user_id"]
        with self.session() as db:
            user = db.get(User, user_id)
            user.is_email_verified = confirmed
            user.is_verified_student = verified
            db.commit()
        login = self.client.post("/api/v1/auth/login", json={"email": email, "password": body["password"]})
        return Student(user_id, login.json()["access_token"])

    def ride(self, who: Student, expect: int = 201, **overrides) -> Any:
        body = {
            "ride_type": "EXISTING_CAB",
            **BIDHOLI,
            **ISBT,
            "departure_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
            "total_seats": 2,
            "total_cost": 900,
            "suggested_contribution": 300,
            "external_cab": {"cab_provider": "UBER"},
            **overrides,
        }
        return self.call("POST", "/rides", who, expect, json={k: v for k, v in body.items() if v is not None})

    def request(self, who: Student, ride_id: str, **body) -> str:
        return self.call("POST", f"/rides/{ride_id}/join-requests", who, 201, json=body)["id"]

    def join(self, creator: Student, who: Student, ride_id: str, **body) -> dict:
        request_id = self.request(who, ride_id, **body)
        return self.call("POST", f"/join-requests/{request_id}/accept", creator, 200)

    def notifications(self, who: Student) -> list[str]:
        return [n["notif_type"] for n in self.call("GET", "/notifications", who, 200)]


@pytest.fixture()
def engine(tmp_path):
    """A new SQLite file, or with TEST_DATABASE_URL a new PostgreSQL schema that is dropped afterwards."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False})
        yield engine
        engine.dispose()
        return

    schema = f"test_{uuid.uuid4().hex}"
    admin = create_engine(url)
    with admin.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    yield engine
    engine.dispose()
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
    admin.dispose()


@pytest.fixture()
def api(engine, monkeypatch):
    rate_limiter.reset()
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def _override_get_db():
        db = session()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app, raise_server_exceptions=False) as client:
        api = Api(client, session)
        monkeypatch.setattr("app.core.email.send_email", lambda *message: api.outbox.append(message))
        yield api
    rate_limiter.reset()
