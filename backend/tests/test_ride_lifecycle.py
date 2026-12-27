"""Rides and join requests: departures, leaving, cancelling, and what each side can see."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.models.auth import User
from app.models.ride import Ride

IST = timezone(timedelta(hours=5, minutes=30))


def _depart(api, ride_id: str, hours_ago: int = 1) -> None:
    with api.session() as db:
        db.get(Ride, ride_id).departure_at = datetime.now(UTC) - timedelta(hours=hours_ago)
        db.commit()


@pytest.fixture()
def people(api):
    return api.student("Asha Creator"), api.student("Ravi Rider"), api.student("Meera Other")


def test_departed_ride_is_closed(api, people):
    creator, rider, other = people
    ride = api.ride(creator)["id"]
    waiting = api.request(rider, ride)
    api.join(creator, other, ride)
    _depart(api, ride)

    assert api.call("GET", "/discovery/search", rider, 200) == []
    assert api.call("POST", f"/rides/{ride}/join-requests", api.student("Late Comer"), json={}).status_code == 409
    assert api.call("POST", f"/join-requests/{waiting}/accept", creator).status_code == 409
    # Leaving afterwards would otherwise wipe out an agreed contribution.
    assert api.call("POST", f"/rides/{ride}/participants/leave", other).status_code == 409


def test_draft_with_a_past_departure_cannot_be_published(api, people):
    creator, _, _ = people
    ride = api.ride(creator, publish_immediately=False)["id"]
    _depart(api, ride)
    assert api.call("POST", f"/rides/{ride}/publish", creator).status_code == 409


def test_departure_time_keeps_its_time_zone(api, people):
    creator, _, _ = people
    leaving = (datetime.now(IST) + timedelta(days=2)).replace(microsecond=0)
    ride = api.ride(creator, departure_at=leaving.isoformat())["id"]
    shown = datetime.fromisoformat(api.call("GET", f"/rides/{ride}", creator, 200)["departure_at"])
    assert shown == leaving


def test_cancelling_a_ride_reaches_everyone(api, people):
    creator, rider, waiting = people
    ride = api.ride(creator)["id"]
    contribution = api.join(creator, rider, ride)["contribution_id"]
    api.request(waiting, ride)

    api.call("POST", f"/rides/{ride}/cancel", creator, 200)

    for student in (rider, waiting):
        mine = api.call("GET", "/join-requests/mine", student, 200)
        assert [r["status"] for r in mine] == ["CANCELLED"]
        assert "RIDE_CANCELLED" in api.notifications(student)
    assert api.call("POST", f"/contributions/{contribution}/agree", rider).status_code == 409


def test_passenger_can_leave_and_be_accepted_again(api, people):
    creator, rider, _ = people
    ride = api.ride(creator, total_seats=1)["id"]
    first = api.join(creator, rider, ride)
    api.call("POST", f"/rides/{ride}/participants/leave", rider, 200)
    second = api.join(creator, rider, ride)

    assert second["ride_status"] == "FULL"
    assert second["contribution_id"] != first["contribution_id"]
    participants = api.call("GET", f"/rides/{ride}/participants", creator, 200)
    assert [p["user_id"] for p in participants] == [rider.id]


def test_creator_sees_who_is_asking(api, people):
    creator, rider, _ = people
    ride = api.ride(creator)["id"]
    api.request(rider, ride, pickup_note="Near gate 2")
    [incoming] = api.call("GET", f"/rides/{ride}/join-requests", creator, 200)
    assert incoming["requester"]["name"] == "Ravi Rider"
    assert incoming["requester"]["is_verified_student"] is True
    assert incoming["pickup_note"] == "Near gate 2"


def test_rider_sees_who_is_offering_and_what_they_asked_for(api, people):
    creator, rider, _ = people
    ride = api.ride(creator)["id"]
    assert api.call("GET", f"/rides/{ride}", rider, 200)["creator"]["name"] == "Asha Creator"
    accepted = api.join(creator, rider, ride)

    [mine] = api.call("GET", "/join-requests/mine", rider, 200)
    assert mine["ride"]["destination_label"] == "ISBT Dehradun"
    assert mine["ride"]["creator"]["name"] == "Asha Creator"
    assert mine["contribution_id"] == accepted["contribution_id"]
    assert mine["participation_code"] == accepted["participation_code"]


def test_unverified_viewer_does_not_get_full_names(api, people):
    creator, _, _ = people
    ride = api.ride(creator, preferences={"verified_students_only": False})["id"]
    stranger = api.student("New Person", verified=False)
    assert api.call("GET", f"/rides/{ride}", stranger, 200)["creator"]["name"] == "Asha"


def test_blank_name_does_not_break_the_page_for_others(api, people):
    creator, _, _ = people
    ride = api.ride(creator, preferences={"verified_students_only": False})["id"]
    with api.session() as db:
        db.get(User, creator.id).profile.full_name = ""
        db.commit()
    stranger = api.student("New Person", verified=False)
    assert api.call("GET", f"/rides/{ride}", stranger, 200)["creator"]["name"] == "Student"


def test_each_step_notifies_the_other_side(api, people):
    creator, rider, other = people
    ride = api.ride(creator)["id"]

    request = api.request(rider, ride)
    assert api.notifications(creator) == ["JOIN_REQUESTED"]
    api.call("POST", f"/join-requests/{request}/withdraw", rider, 200)
    assert api.notifications(creator)[0] == "JOIN_WITHDRAWN"

    api.join(creator, rider, ride)
    assert api.notifications(rider) == ["JOIN_ACCEPTED"]
    refused = api.request(other, ride)
    api.call("POST", f"/join-requests/{refused}/reject", creator, 200)
    assert api.notifications(other) == ["JOIN_REJECTED"]

    later = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    api.call("PATCH", f"/rides/{ride}", creator, 200, json={"departure_at": later})
    assert api.notifications(rider)[0] == "RIDE_TIME_CHANGED"

    api.call("POST", f"/rides/{ride}/participants/leave", rider, 200)
    assert api.notifications(creator)[0] == "PASSENGER_LEFT"
    assert api.call("GET", "/notifications", creator, 200)[0]["ride_id"] == ride


def test_planned_trip_needs_no_cab_or_vehicle(api, people):
    creator, rider, _ = people
    ride = api.ride(creator, ride_type="PLANNED_TRIP", external_cab=None)
    assert ride["ride_type"] == "PLANNED_TRIP"
    found = api.call("GET", "/discovery/search", rider, 200, params={"ride_type": "PLANNED_TRIP"})
    assert [r["id"] for r in found] == [ride["id"]]
    # Claiming a booking makes it a different kind of ride.
    api.ride(creator, expect=422, ride_type="PLANNED_TRIP")
