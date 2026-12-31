"""Whether a ride goes from where a student is to where they want to be, in that order."""

import math
from dataclasses import dataclass

from app.core.places import APPROXIMATE_ERROR_M, find_place, public_position
from app.models.ride import Ride

DEFAULT_RADIUS_M = 5000


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


@dataclass(frozen=True)
class Point:
    label: str
    lat: float | None
    lng: float | None
    approximate: bool = False


def _public_point(label: str, lat: float | None, lng: float | None) -> Point:
    """Searches use only what a searcher may see. Exact distances would give an exact position away."""
    return Point(label, lat, lng) if lat is None or lng is None else Point(label, *public_position(lat, lng))


@dataclass(frozen=True)
class Wanted:
    """One end of a search: a position, a name, or both."""

    text: str | None
    lat: float | None
    lng: float | None
    radius_m: int

    def distance_to(self, point: Point) -> float | None:
        """Metres to a point that matches, or None if it does not. A match by name alone counts as 0."""
        if self.lat is not None and point.lat is not None:
            distance = haversine_meters(self.lat, self.lng, point.lat, point.lng)
            reach = self.radius_m + (APPROXIMATE_ERROR_M if point.approximate else 0)
            return distance if distance <= reach else None
        return 0.0 if self.text and _same_name(self.text, point.label) else None


def _same_name(text: str, label: str) -> bool:
    text, label = " ".join(text.split()).casefold(), label.casefold()
    # "kanpur" finds "Kanpur Central", and "Kanpur railway station" finds a ride to "Kanpur".
    return text in label or set(label.split()) <= set(text.split())


def wanted(text: str | None, lat: float | None, lng: float | None, radius_m: int | None) -> Wanted | None:
    text = text.strip() if text else None
    if lat is None and not text:
        return None
    place = find_place(text) if text and lat is None else None
    if place:
        return Wanted(text, place.lat, place.lng, radius_m or place.radius_m)
    return Wanted(text, lat, lng, radius_m or DEFAULT_RADIUS_M)


def match_route(ride: Ride, pickup: Wanted | None, destination: Wanted | None) -> tuple[float, float] | None:
    """The closest pickup and drop on the ride's route, with the pickup first, or None if there is no such pair."""
    points = [
        _public_point(ride.pickup_label, ride.pickup_lat, ride.pickup_lng),
        *(_public_point(s.stop_label, s.stop_lat, s.stop_lng) for s in sorted(ride.stops, key=lambda s: s.stop_order)),
        _public_point(ride.destination_label, ride.destination_lat, ride.destination_lng),
    ]
    pickups = [pickup.distance_to(p) if pickup else 0.0 for p in points]
    drops = [destination.distance_to(p) if destination else 0.0 for p in points]
    pairs = [
        (get_on, get_off)
        for i, get_on in enumerate(pickups)
        for get_off in drops[i + 1 :]
        if get_on is not None and get_off is not None
    ]
    return min(pairs, key=sum, default=None)
