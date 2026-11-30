from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    normalize_phone,
    verify_password,
)
from app.database import get_db
from app.models import Passenger, User
from app.schemas import AuthResponse, LoginRequest, SignupRequest, UserProfile


router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Annotated[Session, Depends(get_db)]) -> AuthResponse:
    try:
        phone = normalize_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    existing = db.scalar(select(User).where(User.phone == phone))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this phone number already exists",
        )

    user = User(
        name=payload.name.strip(),
        phone=phone,
        password_hash=hash_password(payload.password),
        preferred_language=payload.preferred_language,
    )
    db.add(user)
    db.flush()

    # One-time saved self passenger profile so users never spell their name during voice booking
    self_passenger = Passenger(
        user_id=user.id,
        full_name=user.name,
        age=payload.age or 28,
        gender=payload.gender,
        is_self=True,
    )
    db.add(self_passenger)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.phone)
    return AuthResponse(
        access_token=token,
        user=UserProfile(
            id=user.id,
            name=user.name,
            phone=user.phone,
            preferred_language=user.preferred_language,
            created_at=user.created_at,
        ),
    )


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Annotated[Session, Depends(get_db)]) -> AuthResponse:
    try:
        phone = normalize_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    user = db.scalar(select(User).where(User.phone == phone))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid phone number or password",
        )

    token = create_access_token(user.id, user.phone)
    return AuthResponse(
        access_token=token,
        user=UserProfile(
            id=user.id,
            name=user.name,
            phone=user.phone,
            preferred_language=user.preferred_language,
            created_at=user.created_at,
        ),
    )


@router.get("/me", response_model=UserProfile)
def get_me(current_user: Annotated[User, Depends(get_current_user)]) -> UserProfile:
    return UserProfile(
        id=current_user.id,
        name=current_user.name,
        phone=current_user.phone,
        preferred_language=current_user.preferred_language,
        created_at=current_user.created_at,
    )
