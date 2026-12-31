from dataclasses import dataclass


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lng: float
    # How far from the point still counts as this place. Cities need more than a bus stand.
    radius_m: int = 5000
    aliases: tuple[str, ...] = ()


# Campus positions are the ones the project already used; the rest come from OpenStreetMap.
PLACES = (
    Place("UPES Bidholi", 30.4159, 77.9668, aliases=("bidholi", "upes", "upes bidholi main gate", "bidholi campus")),
    Place("UPES Kandoli", 30.3910, 77.9970, aliases=("kandoli", "upes kandoli campus", "kandoli campus")),
    Place("Prem Nagar", 30.3352, 77.9640, aliases=("premnagar",)),
    Place("Clock Tower", 30.3243, 78.0419, aliases=("ghanta ghar", "clock tower dehradun")),
    Place("ISBT Dehradun", 30.2879, 77.9980, aliases=("isbt", "dehradun isbt")),
    Place("Dehradun Railway Station", 30.3125, 78.0335, aliases=("railway station", "dehradun station")),
    Place("Jolly Grant Airport", 30.1922, 78.1900, aliases=("airport", "dehradun airport", "jolly grant")),
    Place("Mussoorie", 30.4569, 78.0783, 8000),
    Place("Rishikesh", 30.1087, 78.2916, 8000),
    Place("Haridwar", 29.9462, 78.1529, 8000, ("haridwar railway station",)),
    Place("Roorkee", 29.8693, 77.8902, 8000),
    Place("Saharanpur", 29.9615, 77.5412, 8000),
    Place("Meerut", 29.0019, 77.7680, 15000),
    Place("Delhi", 28.6139, 77.2090, 30000, ("new delhi",)),
    Place("Delhi Kashmere Gate ISBT", 28.6687, 77.2304, aliases=("kashmere gate", "delhi isbt")),
    Place("Delhi Airport", 28.5554, 77.0848, aliases=("igi airport", "indira gandhi international airport")),
    Place("Chandigarh", 30.7163, 76.7427, 12000),
)

# Two decimals are squares of about 1 km, so a rounded point is at most this far from the real one.
APPROXIMATE_ERROR_M = 800
_PUBLIC_POSITIONS = {(place.lat, place.lng) for place in PLACES}

_BY_NAME = {name.casefold(): place for place in PLACES for name in (place.name, *place.aliases)}


def public_position(lat: float, lng: float) -> tuple[float, float, bool]:
    """A position that anyone may see, and whether it is only approximate.

    Listed places are public already. Any other point may be someone's home, so it is rounded.
    """
    if (lat, lng) in _PUBLIC_POSITIONS:
        return lat, lng, False
    return round(lat, 2), round(lng, 2), True


def find_place(text: str) -> Place | None:
    """Match a whole name or alias, so that "Delhi Road" is not taken for Delhi."""
    return _BY_NAME.get(" ".join(text.split()).casefold())
