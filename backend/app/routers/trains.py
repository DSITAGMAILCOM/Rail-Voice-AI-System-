import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import User
from app.schemas import AvailabilityResponse, CoachClassCode, TimeSlotCode, TrainSearchResponse
from app.services.train_service import check_seat_availability, search_trains


router = APIRouter(prefix="/trains", tags=["Trains & Availability"])


@router.get("/search", response_model=TrainSearchResponse)
async def trains_search(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    from_code: str = Query(..., alias="from", min_length=2, max_length=10),
    to_code: str = Query(..., alias="to", min_length=2, max_length=10),
    travel_date: dt.date = Query(..., alias="date"),
    time_slot: TimeSlotCode | None = Query(default=None),
) -> TrainSearchResponse:
    trains, source = await search_trains(
        db=db,
        from_code=from_code,
        to_code=to_code,
        travel_date=travel_date,
        time_slot=time_slot,
    )
    return TrainSearchResponse(
        from_code=from_code.upper(),
        to_code=to_code.upper(),
        travel_date=travel_date,
        time_slot=time_slot,
        trains=trains,
        source=source,
    )


@router.get("/availability", response_model=AvailabilityResponse)
async def train_availability(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    train_no: str = Query(..., min_length=4, max_length=10),
    from_code: str = Query(..., alias="from", min_length=2, max_length=10),
    to_code: str = Query(..., alias="to", min_length=2, max_length=10),
    travel_date: dt.date = Query(..., alias="date"),
    coach: CoachClassCode = Query(...),
) -> AvailabilityResponse:
    avail = await check_seat_availability(
        db=db,
        train_number=train_no,
        from_code=from_code,
        to_code=to_code,
        travel_date=travel_date,
        coach_class=coach,
    )
    return AvailabilityResponse(**avail)
