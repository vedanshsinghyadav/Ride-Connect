"""Student ID and vehicle approval, and what each level of trust allows."""

import pytest
from sqlalchemy import select

from app.manage import make_admin
from app.models.auth import StudentIdDocument

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture()
def admin(api):
    admin = api.student("Adi Admin")
    with api.session() as db:
        make_admin(db, "adi.admin@stu.upes.ac.in")
    return admin


def _upload(api, who, expect, content=PNG, name="id.png"):
    response = api.call("POST", "/verification/student-id", who, files={"file": (name, content, "image/png")})
    assert response.status_code == expect, response.text
    return response.json()


def _review(api, admin, verification_id, expect, **body):
    response = api.call("POST", f"/verification/admin/{verification_id}/review", admin, json=body)
    assert response.status_code == expect, response.text


def test_admin_sees_the_card_and_who_sent_it_then_it_is_deleted(api, admin):
    student = api.student("Nina New", gender="FEMALE", verified=False)
    sent = _upload(api, student, 201)
    _upload(api, student, 409)
    with api.session() as db:
        assert PNG not in db.scalar(select(StudentIdDocument)).data_encrypted

    [waiting] = api.call("GET", "/verification/admin/pending", admin).json()
    assert waiting["student"]["full_name"] == "Nina New"
    assert waiting["student"]["gender"] == "FEMALE"
    assert waiting["student"]["is_email_verified"] is True

    document = f"/verification/admin/{sent['id']}/document"
    assert api.call("GET", document, student).status_code == 403
    shown = api.call("GET", document, admin)
    assert (shown.content, shown.headers["content-type"]) == (PNG, "image/png")
    assert "no-store" in shown.headers["cache-control"]

    _review(api, admin, sent["id"], 200, decision="APPROVED")
    assert api.notifications(student) == ["STUDENT_ID_APPROVED"]
    assert api.call("GET", document, admin).status_code == 404
    with api.session() as db:
        assert db.scalar(select(StudentIdDocument)) is None
    _upload(api, student, 409)


def test_rejected_student_is_told_why_and_can_try_again(api, admin):
    student = api.student("Nina New", verified=False)
    sent = _upload(api, student, 201)
    _review(api, admin, sent["id"], 200, decision="REJECTED", rejection_reason="Photo is blurred")
    [told] = api.call("GET", "/notifications", student, 200)
    assert "Photo is blurred" in told["body"]
    _upload(api, student, 201)


@pytest.mark.parametrize(
    ("content", "expect"),
    [(b"%PDF-1.7 not a photo", 415), (b"<html>", 415), (b"", 415), (PNG + b"\x00" * 5 * 1024 * 1024, 413)],
)
def test_only_small_photos_are_accepted(api, content, expect):
    _upload(api, api.student("Nina New", verified=False), expect, content)


def test_email_must_be_confirmed_first(api, admin):
    creator = api.student("Asha Creator")
    ride = api.ride(creator)["id"]
    newcomer = api.student("Nina New", verified=False, confirmed=False)
    assert api.call("GET", "/discovery/search", newcomer).status_code == 403
    assert api.call("GET", f"/rides/{ride}", newcomer).status_code == 403
    assert api.call("POST", f"/rides/{ride}/join-requests", newcomer, json={}).status_code == 403
    _upload(api, newcomer, 403)


def test_confirmed_email_can_join_but_not_offer(api):
    creator, rider = api.student("Asha Creator"), api.student("Ravi Rider", verified=False)
    ride = api.ride(creator)["id"]
    [found] = api.call("GET", "/discovery/search", rider, 200)
    assert found["creator"]["name"] == "Asha"
    request = api.request(rider, ride)
    [incoming] = api.call("GET", f"/rides/{ride}/join-requests", creator, 200)
    assert incoming["requester"]["is_verified_student"] is False

    # Once they share the ride, they can recognise each other.
    api.call("POST", f"/join-requests/{request}/accept", creator, 200)
    [mine] = api.call("GET", "/join-requests/mine", rider, 200)
    assert mine["ride"]["creator"]["name"] == "Asha Creator"
    assert api.call("GET", f"/rides/{ride}", rider, 200)["creator"]["name"] == "Asha Creator"
    api.ride(rider, expect=403)


def test_creator_can_still_ask_for_id_approved_students_only(api):
    creator, rider = api.student("Asha Creator"), api.student("Ravi Rider", verified=False)
    ride = api.ride(creator, preferences={"verified_students_only": True})["id"]
    assert api.call("GET", "/discovery/search", rider, 200) == []
    assert api.call("GET", f"/rides/{ride}", rider).status_code == 403
    assert api.call("POST", f"/rides/{ride}/join-requests", rider, json={}).status_code == 403


def test_female_only_rides_need_an_approved_id(api):
    """Gender is self-declared at registration, so on its own it must not open a female-only ride."""
    creator = api.student("Asha Creator", gender="FEMALE")
    claims, approved = api.student("Someone Else", gender="FEMALE", verified=False), api.student("Mia", gender="FEMALE")
    ride = api.ride(creator, preferences={"female_only": True})["id"]
    assert api.call("GET", "/discovery/search", claims, 200) == []
    assert api.call("GET", f"/rides/{ride}", claims).status_code == 403
    assert api.call("POST", f"/rides/{ride}/join-requests", claims, json={}).status_code == 403
    api.request(approved, ride)


def test_admin_works_through_waiting_vehicles(api, admin):
    owner = api.student("Dev Driver")
    vehicle = {"vehicle_kind": "FOUR_WHEELER", "make_model": "Swift", "color": "Red", "max_passenger_seats": 3}
    good = api.call("POST", "/vehicles", owner, 201, json={**vehicle, "reg_number": "UK07 AB 1234"})["id"]
    bad = api.call("POST", "/vehicles", owner, 201, json={**vehicle, "reg_number": "UK07 ZZ 9999"})["id"]

    assert api.call("GET", "/vehicles/admin/pending", owner).status_code == 403
    waiting = api.call("GET", "/vehicles/admin/pending", admin, 200)
    assert [(v["id"], v["reg_number"], v["owner"]["full_name"]) for v in waiting] == [
        (good, "UK07AB1234", "Dev Driver"),
        (bad, "UK07ZZ9999", "Dev Driver"),
    ]
    api.call("POST", f"/vehicles/admin/{good}/approve", admin, 200)
    api.call("POST", f"/vehicles/admin/{bad}/reject", admin, 200, json={"reason": "Number does not match"})
    assert api.call("POST", f"/vehicles/admin/{good}/reject", admin, json={"reason": "Too late"}).status_code == 409
    assert api.call("GET", "/vehicles/admin/pending", admin, 200) == []
    assert api.notifications(owner) == ["VEHICLE_REJECTED", "VEHICLE_APPROVED"]
    # A rejected number is free again for its real owner.
    api.call("POST", "/vehicles", api.student("Real Owner"), 201, json={**vehicle, "reg_number": "UK07ZZ9999"})


def test_new_student_reaches_their_first_ride_without_database_edits(api, admin):
    email = "nina.new@stu.upes.ac.in"
    student = api.student("Nina New", verified=False, confirmed=False)
    code = {"email": email, "otp_code": api.code_sent_to(email)}
    assert api.client.post("/api/v1/auth/verify-otp", json=code).status_code == 200
    sent = _upload(api, student, 201)
    _review(api, admin, sent["id"], 200, decision="APPROVED")
    assert api.ride(student, ride_type="PLANNED_TRIP", external_cab=None)["ride_status"] == "PUBLISHED"
