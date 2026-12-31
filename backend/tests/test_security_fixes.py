"""One group of tests for each High finding of the December 2026 audit, and for its server errors."""

import hashlib
import os
import threading
import time
from pathlib import Path

import jwt
import pytest
from alembic import command
from alembic.config import Config
from pydantic import ValidationError
from sqlalchemy import column, create_engine, insert, inspect, text
from sqlalchemy import table as sql_table
from starlette.websockets import WebSocketDisconnect

from app.core import rate_limit
from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowRateLimiter, rate_limiter
from app.core.security import keyed_hash
from app.models.auth import StudentProfile, User
from app.models.ride import Vehicle

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
HOME = {"pickup_label": "Near Nanda ki Chowki", "pickup_lat": 30.34567, "pickup_lng": 77.95432}
PRODUCTION = {
    "APP_ENV": "production",
    "JWT_SECRET_KEY": "j" * 40,
    "DATA_ENCRYPTION_KEY": "x" * 44,
    "LOOKUP_HASH_KEY": "h" * 40,
    "SMTP_HOST": "mail.example",
    "EMAIL_FROM": "rides@example.com",
}


# Settings


def test_the_kind_of_server_must_be_chosen(monkeypatch):
    monkeypatch.delenv("APP_ENV")
    with pytest.raises(ValidationError, match="APP_ENV"):
        Settings(_env_file=None)
    with pytest.raises(ValidationError, match="APP_ENV"):
        Settings(_env_file=None, APP_ENV="prod")
    assert Settings(_env_file=None, APP_ENV="Development").APP_ENV == "development"


@pytest.mark.parametrize("key", ["JWT_SECRET_KEY", "DATA_ENCRYPTION_KEY", "LOOKUP_HASH_KEY"])
def test_production_needs_its_own_keys(key):
    Settings(_env_file=None, **PRODUCTION)
    with pytest.raises(ValidationError, match=key):
        Settings(_env_file=None, **{k: v for k, v in PRODUCTION.items() if k != key})


# Stored SAP IDs and vehicle numbers


def test_guessing_does_not_reveal_a_stored_number(api):
    student = api.student("Asha Rao")
    api.call("POST", "/vehicles", student, 201, json=_vehicle("UK07 AB 1234"))
    with api.session() as db:
        sap_hash = db.query(StudentProfile).one().sap_id_hash
        reg_hash = db.query(Vehicle).one().reg_number_hash
    assert sap_hash == keyed_hash("500900001") != hashlib.sha256(b"500900001").hexdigest()
    assert reg_hash == keyed_hash("UK07AB1234") != hashlib.sha256(b"UK07AB1234").hexdigest()


def test_the_migration_converts_stored_numbers(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'old.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    engine = create_engine(url)
    try:
        config = Config(str(ALEMBIC_INI))
        config.set_main_option("script_location", str(ALEMBIC_INI.parent / "alembic"))
        command.upgrade(config, "0003")
        with engine.begin() as conn:
            for table, hash_column, number in (
                ("student_profiles", "sap_id_hash", b"500012345"),
                ("vehicles", "reg_number_hash", b"UK07AB1234"),
            ):
                # Any value will do for the other columns.
                row = {c["name"]: 1 for c in inspect(engine).get_columns(table)}
                row[hash_column] = hashlib.sha256(number).hexdigest()
                conn.execute(insert(sql_table(table, *map(column, row))).values(row))
        command.upgrade(config, "head")
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT sap_id_hash FROM student_profiles")) == keyed_hash("500012345")
            assert conn.scalar(text("SELECT reg_number_hash FROM vehicles")) == keyed_hash("UK07AB1234")
        with pytest.raises(RuntimeError, match="backup"):
            command.downgrade(config, "0003")
    finally:
        engine.dispose()
        get_settings.cache_clear()


# Chat


@pytest.fixture()
def chat(api):
    creator, rider = api.student("Asha Creator"), api.student("Ravi Rider")
    ride = api.ride(creator)["id"]
    api.join(creator, rider, ride)
    return creator, rider, api.call("POST", f"/conversations/ride/{ride}", creator, 200)["id"]


def _socket(conversation, token):
    return f"/api/v1/ws/conversations/{conversation}?token={token}"


def _suspend(api, student):
    with api.session() as db:
        db.get(User, student.id).account_status = "SUSPENDED"
        db.commit()


def test_a_suspended_student_cannot_open_a_chat(api, chat):
    _, rider, conversation = chat
    _suspend(api, rider)
    with pytest.raises(WebSocketDisconnect):
        with api.client.websocket_connect(_socket(conversation, rider.token)) as ws:
            ws.receive_json()


def test_suspending_a_student_ends_an_open_chat_before_the_next_message(api, chat):
    creator, rider, conversation = chat
    with api.client.websocket_connect(_socket(conversation, rider.token)) as ws:
        ws.receive_json()
        _suspend(api, rider)
        api.call("POST", f"/conversations/{conversation}/messages", creator, 201, json={"body": "Is he gone?"})
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 4003


def test_a_chat_ends_when_its_token_expires(api, chat):
    _, rider, conversation = chat
    settings = get_settings()
    token = jwt.encode(
        {"sub": rider.id, "type": "access", "exp": time.time() + 2}, settings.JWT_SECRET_KEY, settings.JWT_ALGORITHM
    )
    with api.client.websocket_connect(_socket(conversation, token)) as ws:
        ws.receive_json()
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 4001


def test_nonsense_sent_to_a_chat_closes_it_cleanly(api, chat):
    _, rider, conversation = chat
    with api.client.websocket_connect(_socket(conversation, rider.token)) as ws:
        ws.receive_json()
        ws.send_text("[1, 2]")  # Valid JSON of the wrong shape is ignored.
        ws.send_text("not json")
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 1003


# Pickup points


def test_exact_positions_are_only_for_people_on_the_ride(api):
    creator, rider, stranger = api.student("Asha Creator"), api.student("Ravi Rider"), api.student("Dev Stranger")
    stop = {"stop_order": 1, "stop_label": "My cousin's", "stop_lat": 30.31234, "stop_lng": 77.98765}
    ride = api.ride(creator, **HOME, stops=[stop])
    assert (ride["pickup_lat"], ride["exact_positions"]) == (30.34567, True)
    path = f"/rides/{ride['id']}"

    api.request(rider, ride["id"])
    for viewer in (rider, stranger):  # Asking to join is not enough.
        seen = api.call("GET", path, viewer, 200)
        assert (seen["pickup_lat"], seen["pickup_lng"], seen["exact_positions"]) == (30.35, 77.95, False)
        assert (seen["stops"][0]["stop_lat"], seen["stops"][0]["stop_lng"]) == (30.31, 77.99)
        assert seen["destination_lat"] == 30.2879  # ISBT is a public place.

    request_id = api.call("GET", f"{path}/join-requests", creator, 200)[0]["id"]
    api.call("POST", f"/join-requests/{request_id}/accept", creator, 200)
    assert api.call("GET", path, rider, 200)["pickup_lat"] == 30.34567

    api.call("POST", f"{path}/participants/leave", rider, 200)
    assert api.call("GET", path, rider, 200)["pickup_lat"] == 30.35


def test_searching_cannot_pin_down_an_exact_position(api):
    """Two homes in the same square of the map must look the same from everywhere, at every radius."""
    creator, stranger = api.student("Asha Creator"), api.student("Dev Stranger")
    api.ride(creator, **HOME)
    api.ride(creator, **{**HOME, "pickup_lat": 30.3541, "pickup_lng": 77.9459})
    private = ("id", "departure_at")
    for lat, lng in ((30.3457, 77.9543), (30.3541, 77.9459), (30.36, 77.96)):
        for radius in (200, 500, 1000, 5000):
            params = {"pickup_lat": lat, "pickup_lng": lng, "radius_m": radius}
            found = api.call("GET", "/discovery/search", stranger, 200, params=params)
            assert len(found) in (0, 2)
            assert len({str({k: v for k, v in r.items() if k not in private}) for r in found}) <= 1


def test_rounding_does_not_hide_a_ride_from_a_nearby_search(api):
    creator, stranger = api.student("Asha Creator"), api.student("Dev Stranger")
    api.ride(creator, **HOME)
    params = {"pickup_lat": HOME["pickup_lat"], "pickup_lng": HOME["pickup_lng"], "radius_m": 200}
    assert len(api.call("GET", "/discovery/search", stranger, 200, params=params)) == 1


# Rate limits


def _statuses(send, times):
    return [send(i).status_code for i in range(times)]


def test_chat_messages_are_limited(api, chat):
    creator, rider, conversation = chat
    path = f"/conversations/{conversation}/messages"
    sent = _statuses(lambda i: api.call("POST", path, creator, json={"body": "spam"}), 31)
    assert sent == [201] * 30 + [429]
    api.call("POST", path, rider, 201, json={"body": "I can still talk"})


def test_offering_rides_is_limited(api):
    creator = api.student("Asha Creator")
    for _ in range(20):
        api.ride(creator)
    api.ride(creator, expect=429)


def test_every_change_a_student_makes_is_limited(api):
    student = api.student("Asha Rao")
    sent = _statuses(lambda i: api.call("PATCH", "/notifications/none/read", student), 61)
    assert sent == [404] * 60 + [429]
    api.call("GET", "/notifications", student, 200)


def test_one_password_cannot_be_tried_on_many_accounts(api):
    student = api.student("Asha Rao")

    def try_login(i):
        return api.client.post("/api/v1/auth/login", json={"email": f"s{i}@stu.upes.ac.in", "password": "Password1"})

    assert _statuses(try_login, 101) == [401] * 100 + [429]
    api.call("GET", "/auth/me", student, 200)


def test_successful_logins_do_not_use_up_a_shared_address(api):
    api.student("Asha Rao")
    for _ in range(12):
        rate_limiter.allow("login-failed:testclient", 100, 900)
    body = {"email": "asha.rao@stu.upes.ac.in", "password": "StrongPassword!123"}
    assert _statuses(lambda i: api.client.post("/api/v1/auth/login", json=body), 5) == [200] * 5
    assert len(rate_limiter._hits["login-failed:testclient"][0]) == 12


def test_registrations_from_one_address_are_limited(api):
    for _ in range(100):
        rate_limiter.allow("register:testclient", 100, 3600)
    assert api.client.post("/api/v1/auth/register", json=_registration("new")).status_code == 429


def test_the_limiter_forgets_old_keys(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: now[0])
    limiter = SlidingWindowRateLimiter()
    for i in range(500):
        limiter.allow(f"login:{i}", 5, 60)
    assert limiter.allow("once", 1, 60) and not limiter.allow("once", 1, 60)
    now[0] += 61
    assert limiter.allow("once", 1, 60, count=False)  # Leaves an empty entry behind.
    now[0] += 61
    assert limiter.allow("once", 1, 60)
    assert list(limiter._hits) == ["once"]


# Server errors


def _registration(name):
    return {
        "email": f"{name}@stu.upes.ac.in",
        "phone": "+919876543210",
        "password": "StrongPassword!123",
        "full_name": "Asha Rao",
        "sap_id": "500123456",
        "department": "SOCS",
        "campus": "BIDHOLI",
        "gender": "FEMALE",
        "graduation_year": 2027,
    }


def _vehicle(number):
    return {
        "vehicle_kind": "FOUR_WHEELER",
        "reg_number": number,
        "make_model": "Swift",
        "color": "Red",
        "max_passenger_seats": 3,
    }


def _at_once(send, times):
    results, barrier = [], threading.Barrier(times)

    def run():
        barrier.wait()
        results.append(send().status_code)

    threads = [threading.Thread(target=run) for _ in range(times)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return sorted(results)


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="needs PostgreSQL")
def test_registering_twice_at_once_makes_one_account(api):
    sent = _at_once(lambda: api.client.post("/api/v1/auth/register", json=_registration("asha")), 4)
    assert sent == [201, 409, 409, 409]
    student = api.student("Ravi Rider")
    sent = _at_once(lambda: api.call("POST", "/vehicles", student, json=_vehicle("UK07AB1234")), 4)
    assert sent == [201, 409, 409, 409]


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="SQLite can store a null character")
def test_text_that_cannot_be_stored_is_refused(api, chat):
    creator, _, conversation = chat
    path = f"/conversations/{conversation}/messages"
    assert api.call("POST", path, creator, json={"body": "a\x00b"}).status_code == 422
    assert api.call("GET", "/rides/a%00b", creator).status_code == 422
    api.ride(creator, expect=422, pickup_label="ab\x00cd")
    api.call("POST", path, creator, 201, json={"body": "Works again"})
