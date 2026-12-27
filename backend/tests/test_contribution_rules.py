"""Contributions split a trip's cost. They must never exceed it, and settle once."""

import pytest


@pytest.fixture()
def trip(api):
    creator, rider = api.student("Asha Creator"), api.student("Ravi Rider")
    ride = api.ride(creator)["id"]
    contribution = api.join(creator, rider, ride)["contribution_id"]
    return creator, rider, ride, contribution


def _pay(api, who, contribution, amount):
    return api.call("POST", f"/contributions/{contribution}/payments/cash", who, json={"amount": amount})


def test_passenger_can_find_their_contribution(api, trip):
    creator, rider, ride, contribution = trip
    outsider = api.student("Meera Other")
    for student in (creator, rider):
        [shown] = api.call("GET", f"/rides/{ride}/contributions", student, 200)
        assert shown["id"] == contribution
        assert shown["proposed_amount"] == 300
        assert shown["accepted_by_passenger"] is False
    assert api.call("GET", f"/rides/{ride}/contributions", outsider).status_code == 403


def test_passenger_sees_only_their_own_contribution(api, trip):
    creator, rider, ride, contribution = trip
    api.join(creator, api.student("Meera Other"), ride)
    assert [c["id"] for c in api.call("GET", f"/rides/{ride}/contributions", rider, 200)] == [contribution]
    assert len(api.call("GET", f"/rides/{ride}/contributions", creator, 200)) == 2


def test_payment_must_match_and_the_creator_confirms_it(api, trip):
    creator, rider, _, contribution = trip
    api.call("POST", f"/contributions/{contribution}/agree", rider, 200)

    assert _pay(api, rider, contribution, 1).status_code == 422
    paid = _pay(api, rider, contribution, 300)
    assert paid.status_code == 201
    assert paid.json()["data"]["contribution_status"] == "AGREED"
    assert _pay(api, rider, contribution, 300).status_code == 409

    confirmed = _pay(api, creator, contribution, 300)
    assert confirmed.json()["data"]["contribution_status"] == "SETTLED"
    assert confirmed.json()["data"]["payment_id"] == paid.json()["data"]["payment_id"]


def test_settled_contribution_stays_settled(api, trip):
    creator, rider, _, contribution = trip
    api.call("POST", f"/contributions/{contribution}/agree", rider, 200)
    assert _pay(api, creator, contribution, 300).json()["data"]["contribution_status"] == "SETTLED"
    assert api.call("POST", f"/contributions/{contribution}/agree", rider).status_code == 409
    assert _pay(api, creator, contribution, 300).status_code == 409


def test_a_free_seat_settles_on_agreement(api):
    creator, rider = api.student("Asha Creator"), api.student("Ravi Rider")
    ride = api.ride(creator, suggested_contribution=0)["id"]
    contribution = api.join(creator, rider, ride)["contribution_id"]
    agreed = api.call("POST", f"/contributions/{contribution}/agree", rider, 200)
    assert agreed["status"] == "SETTLED"


@pytest.mark.parametrize(
    "bad",
    [
        {"total_seats": 6, "total_cost": 600, "suggested_contribution": 600},
        {"total_cost": 0, "suggested_contribution": 100},
    ],
)
def test_ride_cannot_ask_for_more_than_it_costs(api, bad):
    api.ride(api.student("Asha Creator"), expect=422, **bad)


def test_cost_cannot_drop_below_what_is_asked(api, trip):
    creator, _, ride, _ = trip
    assert api.call("PATCH", f"/rides/{ride}", creator, json={"total_cost": 500}).status_code == 422


def test_proposals_cannot_push_the_total_over_the_cost(api, trip):
    creator, rider, ride, contribution = trip
    api.join(creator, api.student("Meera Other"), ride)
    propose = f"/contributions/{contribution}/propose"
    assert api.call("POST", propose, creator, json={"proposed_amount": 601}).status_code == 422
    api.call("POST", propose, creator, 200, json={"proposed_amount": 600})
    assert "CONTRIBUTION_PROPOSED" in api.notifications(rider)


def test_an_offer_over_the_cost_is_refused_when_requesting(api):
    creator, rider = api.student("Asha Creator"), api.student("Ravi Rider")
    ride = api.ride(creator)["id"]
    offer = {"proposed_contribution": 901}
    assert api.call("POST", f"/rides/{ride}/join-requests", rider, json=offer).status_code == 422
