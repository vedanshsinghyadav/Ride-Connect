"""Search by place name, travel date and direction."""

from datetime import datetime, time, timedelta, timezone

import pytest

IST = timezone(timedelta(hours=5, minutes=30))
SEARCH = "/discovery/search"


@pytest.fixture()
def pair(api):
    return api.student("Asha Creator"), api.student("Ravi Rider")


def _find(api, who, **params):
    return [r["id"] for r in api.call("GET", SEARCH, who, 200, params=params)]


def test_search_by_place_name(api, pair):
    creator, rider = pair
    ride = api.ride(creator)["id"]
    assert _find(api, rider, pickup="Bidholi", destination="isbt") == [ride]
    assert _find(api, rider, destination="ISBT Dehradun") == [ride]
    assert _find(api, rider, destination="Jolly Grant Airport") == []


def test_search_by_travel_date_uses_the_indian_day(api, pair):
    creator, rider = pair
    day = (datetime.now(IST) + timedelta(days=3)).date()
    early = datetime.combine(day, time(0, 30), IST)
    late = datetime.combine(day, time(23, 30), IST)
    expected = {api.ride(creator, departure_at=t.isoformat())["id"] for t in (early, late)}
    assert set(_find(api, rider, travel_date=day.isoformat())) == expected
    assert _find(api, rider, travel_date=(day + timedelta(days=1)).isoformat()) == []
    assert _find(api, rider, travel_date=(day - timedelta(days=1)).isoformat()) == []


def test_ride_to_a_known_place_needs_no_coordinates(api, pair):
    creator, _ = pair
    ride = api.ride(creator, destination_label="Jolly Grant Airport", destination_lat=None, destination_lng=None)
    assert ride["destination_lat"] == pytest.approx(30.19, abs=0.05)


def test_hometown_that_is_not_on_the_list_is_found_by_name(api, pair):
    creator, rider = pair
    ride = api.ride(creator, destination_label="Kanpur Central", destination_lat=None, destination_lng=None)
    assert ride["destination_lat"] is None
    assert _find(api, rider, destination="kanpur") == [ride["id"]]
    assert _find(api, rider, destination="ISBT") == []


def test_half_a_coordinate_pair_is_refused(api, pair):
    creator, rider = pair
    api.ride(creator, expect=422, destination_lng=None)
    assert api.call("GET", SEARCH, rider, params={"pickup_lat": 30.4}).status_code == 422


def test_search_respects_the_direction_of_travel(api, pair):
    creator, rider = pair
    stops = [
        {"stop_order": 1, "stop_label": "Prem Nagar", "stop_lat": 30.334, "stop_lng": 77.96},
        {"stop_order": 2, "stop_label": "Clock Tower", "stop_lat": 30.3243, "stop_lng": 78.0419},
    ]
    ride = api.ride(creator, stops=stops)["id"]
    near = {"radius_m": 1000}
    prem_nagar = {"lat": 30.334, "lng": 77.96}
    clock_tower = {"lat": 30.3243, "lng": 78.0419}

    def between(a, b):
        return {"pickup_lat": a["lat"], "pickup_lng": a["lng"], "dest_lat": b["lat"], "dest_lng": b["lng"], **near}

    assert _find(api, rider, **between(prem_nagar, clock_tower)) == [ride]
    assert _find(api, rider, **between(clock_tower, prem_nagar)) == []


def test_places_are_listed_for_the_ride_form(api, pair):
    names = [p["name"] for p in api.call("GET", "/places", pair[1], 200)]
    assert {"UPES Bidholi", "UPES Kandoli", "ISBT Dehradun"} <= set(names)
