from fastapi import APIRouter

from app.core.places import PLACES
from app.core.responses import ok_response

router = APIRouter(prefix="/places", tags=["Places"])


@router.get("")
def list_places():
    data = [{"name": p.name, "lat": p.lat, "lng": p.lng} for p in PLACES]
    return ok_response("Common places retrieved", data=data)
