from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import Station, User
from app.schemas import NearestStationRequest, NearestStationResponse, StationOut
from app.services.station_service import (
    build_nearest_confirmation,
    find_nearest_stations,
    resolve_station_by_text,
    reverse_geocode_area,
)


router = APIRouter(tags=["Location & Stations"])


@router.post("/location/nearest-station", response_model=NearestStationResponse)
async def get_nearest_station(
    payload: NearestStationRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> NearestStationResponse:
    nearest = find_nearest_stations(db, payload.lat, payload.lng, limit=5)
    if not nearest:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Stations database is empty",
        )
    top_station, top_dist = nearest[0]
    area_name = await reverse_geocode_area(payload.lat, payload.lng)
    lang = payload.language or current_user.preferred_language or "hi"
    spoken = build_nearest_confirmation(top_station, top_dist, lang)

    nearby = [
        StationOut(
            code=st.code,
            name=st.name,
            aliases=st.aliases or [],
            latitude=st.latitude,
            longitude=st.longitude,
            distance_km=dist,
        )
        for st, dist in nearest
    ]
    return NearestStationResponse(
        code=top_station.code,
        name=top_station.name,
        distance_km=top_dist,
        area_name=area_name,
        nearby_stations=nearby,
        spoken_confirmation=spoken,
    )


@router.get("/stations", response_model=list[StationOut])
def list_or_search_stations(
    db: Annotated[Session, Depends(get_db)],
    q: str | None = Query(default=None, description="Search station by code, name, or regional alias"),
) -> list[StationOut]:
    if q and q.strip():
        matched = resolve_station_by_text(db, q)
        stations = db.scalars(select(Station).order_by(Station.name)).all()
        ql = q.strip().lower()
        filtered = [
            st
            for st in stations
            if ql in st.code.lower()
            or ql in st.name.lower()
            or any(ql in str(a).lower() for a in (st.aliases or []))
        ]
        if matched and all(s.code != matched.code for s in filtered):
            filtered.insert(0, matched)
        return [
            StationOut(
                code=s.code,
                name=s.name,
                aliases=s.aliases or [],
                latitude=s.latitude,
                longitude=s.longitude,
            )
            for s in filtered[:15]
        ]

    stations = db.scalars(select(Station).order_by(Station.name)).all()
    return [
        StationOut(
            code=s.code,
            name=s.name,
            aliases=s.aliases or [],
            latitude=s.latitude,
            longitude=s.longitude,
        )
        for s in stations
    ]
