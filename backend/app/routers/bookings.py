from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import Booking, User
from app.schemas import (
    BookingInitiateRequest,
    BookingInitiateResponse,
    PaymentVerifyRequest,
    TicketOut,
)
from app.services.booking_service import (
    initiate_booking,
    serialize_ticket,
    verify_payment_and_confirm,
)


router = APIRouter(tags=["Bookings & Payments"])


@router.post("/bookings/initiate", response_model=BookingInitiateResponse)
async def create_pending_booking(
    payload: BookingInitiateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> BookingInitiateResponse:
    res = await initiate_booking(
        db=db,
        user=current_user,
        train_number=payload.train_number,
        train_name=payload.train_name,
        origin_code=payload.origin_code,
        destination_code=payload.destination_code,
        travel_date=payload.travel_date,
        coach_class=payload.coach_class,
        passenger_id=payload.passenger_id,
    )
    return BookingInitiateResponse(**res)


@router.post("/payments/verify", response_model=TicketOut)
async def verify_payment(
    payload: PaymentVerifyRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> TicketOut:
    ticket = await verify_payment_and_confirm(
        db=db,
        user=current_user,
        booking_id=payload.booking_id,
        gateway_order_id=payload.gateway_order_id,
        razorpay_payment_id=payload.razorpay_payment_id,
        razorpay_signature=payload.razorpay_signature,
        upi_transaction_ref=payload.upi_transaction_ref,
    )
    return TicketOut(**ticket)


@router.get("/bookings/my-tickets", response_model=list[TicketOut])
async def my_tickets(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[TicketOut]:
    rows = db.scalars(
        select(Booking)
        .where(
            Booking.user_id == current_user.id,
            Booking.booking_status == "CONFIRMED",
        )
        .order_by(desc(Booking.created_at))
    ).all()
    tickets = []
    for bk in rows:
        tickets.append(TicketOut(**(await serialize_ticket(db, bk))))
    return tickets


@router.post("/bookings/{pnr}/cancel", response_model=TicketOut)
async def cancel_ticket(
    pnr: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> TicketOut:
    booking = db.scalar(
        select(Booking).where(Booking.pnr == pnr, Booking.user_id == current_user.id)
    )
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    booking.booking_status = "CANCELLED"
    db.commit()
    db.refresh(booking)
    return TicketOut(**(await serialize_ticket(db, booking)))
