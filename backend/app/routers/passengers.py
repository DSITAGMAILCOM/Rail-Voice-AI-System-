from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import Passenger, User
from app.schemas import PassengerCreate, PassengerOut


router = APIRouter(prefix="/passengers", tags=["Passengers"])


@router.get("", response_model=list[PassengerOut])
def list_passengers(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[PassengerOut]:
    rows = db.scalars(
        select(Passenger)
        .where(Passenger.user_id == current_user.id)
        .order_by(desc(Passenger.is_self), Passenger.id)
    ).all()
    return [
        PassengerOut(
            id=p.id,
            user_id=p.user_id,
            full_name=p.full_name,
            age=p.age,
            gender=p.gender,
            is_self=p.is_self,
        )
        for p in rows
    ]


@router.post("", response_model=PassengerOut, status_code=status.HTTP_201_CREATED)
def add_passenger(
    payload: PassengerCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> PassengerOut:
    passenger = Passenger(
        user_id=current_user.id,
        full_name=payload.full_name.strip(),
        age=payload.age,
        gender=payload.gender,
        is_self=payload.is_self,
    )
    db.add(passenger)
    db.commit()
    db.refresh(passenger)
    return PassengerOut(
        id=passenger.id,
        user_id=passenger.user_id,
        full_name=passenger.full_name,
        age=passenger.age,
        gender=passenger.gender,
        is_self=passenger.is_self,
    )


@router.delete("/{passenger_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_passenger(
    passenger_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    passenger = db.get(Passenger, passenger_id)
    if not passenger or passenger.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Passenger not found")
    db.delete(passenger)
    db.commit()
