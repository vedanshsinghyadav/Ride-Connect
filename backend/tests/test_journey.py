"""The whole product in one story: a creator posts a trip, and a seeker finds, joins, pays for and discusses it."""

from datetime import datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def test_creator_and_seeker_share_a_trip_home(api):
    creator, seeker, other = api.student("Asha Creator"), api.student("Ravi Seeker"), api.student("Meera Other")
    day = (datetime.now(IST) + timedelta(days=5)).date()

    # The creator plans a trip before booking anything.
    ride = api.ride(
        creator,
        ride_type="PLANNED_TRIP",
        external_cab=None,
        destination_label="Delhi",
        destination_lat=None,
        destination_lng=None,
        departure_at=datetime.combine(day, time(6), IST).isoformat(),
        total_seats=1,
        total_cost=4000,
        suggested_contribution=2000,
    )["id"]

    # Two seekers find it by place and date, and ask to join.
    search = {"pickup": "UPES Bidholi", "destination": "delhi", "travel_date": day.isoformat()}
    [found] = api.call("GET", "/discovery/search", seeker, 200, params=search)
    assert (found["id"], found["available_seats"], found["creator"]["name"]) == (ride, 1, "Asha Creator")
    request = api.request(seeker, ride, pickup_note="Hostel gate")
    declined = api.request(other, ride)

    # The creator reviews both, accepts one and declines the other.
    incoming = api.call("GET", f"/rides/{ride}/join-requests", creator, 200)
    assert [(r["requester"]["name"], r["pickup_note"]) for r in incoming] == [
        ("Ravi Seeker", "Hostel gate"),
        ("Meera Other", None),
    ]
    api.call("POST", f"/join-requests/{request}/accept", creator, 200)
    api.call("POST", f"/join-requests/{declined}/reject", creator, 200)
    assert api.call("GET", "/discovery/search", other, 200, params=search) == []
    assert api.notifications(seeker) == ["JOIN_ACCEPTED"]
    assert api.notifications(other) == ["JOIN_REJECTED"]

    # They talk.
    [mine] = api.call("GET", "/join-requests/mine", seeker, 200)
    chat = f"/conversations/{api.call('POST', f'/conversations/ride/{ride}', seeker, 200)['id']}/messages"
    api.call("POST", chat, seeker, 201, json={"body": "Shall we take the 6 AM cab?"})
    api.call("POST", chat, creator, 201, json={"body": "Yes, see you at the gate."})
    assert [m["sender"]["name"] for m in api.call("GET", chat, seeker, 200)] == ["Ravi Seeker", "Asha Creator"]

    # They agree on the cost, the seeker pays, and the creator confirms.
    contribution = f"/contributions/{mine['contribution_id']}"
    assert api.call("POST", f"{contribution}/agree", seeker, 200)["status"] == "AGREED"
    api.call("POST", f"{contribution}/payments/cash", seeker, 201, json={"amount": 2000})
    api.call("POST", f"{contribution}/payments/cash", creator, 201, json={"amount": 2000})
    [settled] = api.call("GET", f"/rides/{ride}/contributions", seeker, 200)
    assert (settled["status"], settled["payment_status"]) == ("SETTLED", "VERIFIED")
