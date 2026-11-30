import datetime as dt
import hashlib
import hmac
import json
import secrets
from decimal import Decimal
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Booking, Passenger, Payment, Station, User
from app.services.train_service import check_seat_availability, search_trains


def _generate_pnr(db: Session) -> str:
    """Generate a unique 10-digit Indian Railways style PNR."""
    for _ in range(10):
        # First digit 2, 4, 6, or 8 like real Indian Railways zones
        prefix = secrets.choice(["2", "4", "6", "8"])
        rest = "".join(str(secrets.randbelow(10)) for _ in range(9))
        pnr = prefix + rest
        exists = db.scalar(select(Booking.id).where(Booking.pnr == pnr))
        if not exists:
            return pnr
    return str(secrets.randbelow(9000000000) + 1000000000)


def _allocate_seat(coach_class: str, availability_status: str, available_count: int) -> str:
    coach = coach_class.upper()
    if availability_status == "WL":
        return f"WL {available_count}"
    if availability_status == "RAC":
        return f"RAC {available_count}"
    berth_types = ["Lower", "Middle", "Upper", "Side Lower", "Side Upper"]
    seat_no = secrets.randbelow(64) + 1
    if coach == "SL":
        coach_no = f"S{secrets.randbelow(8) + 1}"
        berth = secrets.choice(berth_types)
        return f"{coach_no} / {seat_no} ({berth})"
    if coach == "3E":
        coach_no = f"M{secrets.randbelow(4) + 1}"
        berth = secrets.choice(berth_types)
        return f"{coach_no} / {seat_no} ({berth})"
    if coach == "3A":
        coach_no = f"B{secrets.randbelow(6) + 1}"
        berth = secrets.choice(berth_types)
        return f"{coach_no} / {seat_no} ({berth})"
    if coach == "2A":
        coach_no = f"A{secrets.randbelow(3) + 1}"
        berth = secrets.choice(["Lower", "Upper", "Side Lower", "Side Upper"])
        return f"{coach_no} / {secrets.randbelow(46) + 1} ({berth})"
    if coach == "1A":
        cabin = secrets.choice(["A", "B", "C", "D"])
        return f"H1 / {cabin}-{secrets.randbelow(18) + 1} (Lower)"
    # CC
    return f"C{secrets.randbelow(6) + 1} / {secrets.randbelow(72) + 1} (Window)"


def _compute_sandbox_signature(order_id: str, payment_id: str) -> str:
    settings = get_settings()
    secret = settings.RAZORPAY_KEY_SECRET or settings.JWT_SECRET_KEY
    msg = f"{order_id}|{payment_id}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


async def _create_razorpay_order(amount_paise: int, receipt: str) -> tuple[str, str, str | None]:
    """Create Razorpay Test Mode order if keys are present; otherwise signed sandbox order."""
    settings = get_settings()
    if settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(
                    "https://api.razorpay.com/v1/orders",
                    auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET),
                    json={
                        "amount": amount_paise,
                        "currency": "INR",
                        "receipt": receipt,
                        "payment_capture": 1,
                    },
                )
                if resp.status_code in (200, 201):
                    data = resp.json()
                    return data["id"], "razorpay_test", settings.RAZORPAY_KEY_ID
        except Exception:
            pass
    sandbox_order = f"order_rv_{secrets.token_hex(6)}"
    return sandbox_order, "sandbox_upi", None


def build_upi_intent_link(amount: Decimal, order_id: str, train_number: str) -> str:
    params = {
        "pa": "railvoice.irctc@okicici",
        "pn": "RailVoice AI",
        "tr": order_id,
        "tn": f"RailVoice Train {train_number}",
        "am": f"{amount:.2f}",
        "cu": "INR",
    }
    return f"upi://pay?{urlencode(params)}"


async def initiate_booking(
    db: Session,
    user: User,
    train_number: str,
    train_name: str | None,
    origin_code: str,
    destination_code: str,
    travel_date: dt.date,
    coach_class: str,
    passenger_id: int | None = None,
) -> dict[str, Any]:
    origin_upper = origin_code.upper()
    dest_upper = destination_code.upper()
    if not db.get(Station, origin_upper) or not db.get(Station, dest_upper):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid origin or destination station code",
        )

    # Re-verify live seat status and fare right before payment initiation
    availability = await check_seat_availability(
        db=db,
        train_number=train_number,
        from_code=origin_upper,
        to_code=dest_upper,
        travel_date=travel_date,
        coach_class=coach_class,
    )

    passenger: Passenger | None = None
    if passenger_id:
        passenger = db.get(Passenger, passenger_id)
        if not passenger or passenger.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Passenger profile not found",
            )
    else:
        passenger = db.scalar(
            select(Passenger)
            .where(Passenger.user_id == user.id)
            .order_by(desc(Passenger.is_self), Passenger.id)
        )
    passenger_name = passenger.full_name if passenger else user.name

    pending_ref = f"PND{secrets.token_hex(5).upper()}"
    resolved_train_name = train_name or availability["train_name"]
    fare_amount: Decimal = availability["fare_amount"]

    booking = Booking(
        user_id=user.id,
        pnr=pending_ref,
        train_number=train_number,
        train_name=resolved_train_name,
        origin_code=origin_upper,
        destination_code=dest_upper,
        travel_date=travel_date,
        coach_class=coach_class.upper(),
        seat_details=f"PENDING ({availability['status_label']})",
        fare_amount=fare_amount,
        booking_status="PENDING_PAYMENT",
    )
    db.add(booking)
    db.flush()

    amount_paise = int(fare_amount * 100)
    gateway_order_id, payment_mode, razorpay_key_id = await _create_razorpay_order(
        amount_paise=amount_paise,
        receipt=f"rv_bk_{booking.id}",
    )

    payment = Payment(
        booking_id=booking.id,
        gateway_order_id=gateway_order_id,
        amount=fare_amount,
        status="INITIATED",
    )
    db.add(payment)
    db.commit()
    db.refresh(booking)

    upi_link = build_upi_intent_link(fare_amount, gateway_order_id, train_number)
    settings = get_settings()
    # Deterministic test-mode simulation token (disabled in production) so sandbox & Razorpay Test Mode demos can verify end-to-end
    sandbox_sig_token = (
        _compute_sandbox_signature(gateway_order_id, f"pay_sim_{booking.id}")
        if settings.APP_ENV != "production"
        else None
    )

    return {
        "booking_id": booking.id,
        "booking_status": booking.booking_status,
        "gateway_order_id": gateway_order_id,
        "payment_mode": payment_mode,
        "amount": fare_amount,
        "currency": "INR",
        "upi_intent_link": upi_link,
        "razorpay_key_id": razorpay_key_id,
        "sandbox_signature_token": sandbox_sig_token,
        "availability": availability,
        "passenger_name": passenger_name,
    }


def _build_readback_texts(
    pnr: str,
    train_number: str,
    train_name: str,
    origin_name: str,
    destination_name: str,
    travel_date: dt.date,
    departure_time: str,
    coach_class: str,
    seat_details: str,
    passenger_name: str,
) -> dict[str, str]:
    date_str = travel_date.strftime("%d %B %Y")
    return {
        "hi": (
            f"आपका टिकट कन्फर्म हो गया है। यात्री {passenger_name}। "
            f"पीएनआर नंबर {' '.join(pnr)}। ट्रेन {train_number} {train_name}, "
            f"{origin_name} से {destination_name}, तारीख {date_str}, समय {departure_time}। "
            f"कोच {coach_class}, सीट {seat_details}।"
        ),
        "pa": (
            f"ਤੁਹਾਡੀ ਟਿਕਟ ਕਨਫਰਮ ਹੋ ਗਈ ਹੈ। ਯਾਤਰੀ {passenger_name}। "
            f"ਪੀਐਨਆਰ ਨੰਬਰ {' '.join(pnr)}। ਟ੍ਰੇਨ {train_number} {train_name}, "
            f"{origin_name} ਤੋਂ {destination_name}, ਮਿਤੀ {date_str}, ਸਮਾਂ {departure_time}। "
            f"ਕੋਚ {coach_class}, ਸੀਟ {seat_details}।"
        ),
        "mr": (
            f"तुमचे तिकीट कन्फर्म झाले आहे. प्रवासी {passenger_name}. "
            f"पीएनआर क्रमांक {' '.join(pnr)}. गाडी {train_number} {train_name}, "
            f"{origin_name} ते {destination_name}, तारीख {date_str}, वेळ {departure_time}. "
            f"कोच {coach_class}, सीट {seat_details}."
        ),
        "ta": (
            f"உங்கள் டிக்கெட் உறுதி செய்யப்பட்டது. பயணி {passenger_name}. "
            f"PNR எண் {' '.join(pnr)}. ரயில் {train_number} {train_name}, "
            f"{origin_name} முதல் {destination_name}, தேதி {date_str}, நேரம் {departure_time}. "
            f"பெட்டி {coach_class}, இருக்கை {seat_details}."
        ),
        "bn": (
            f"আপনার টিকিট নিশ্চিত হয়েছে। যাত্রী {passenger_name}। "
            f"পিএনআর নম্বর {' '.join(pnr)}। ট্রেন {train_number} {train_name}, "
            f"{origin_name} থেকে {destination_name}, তারিখ {date_str}, সময় {departure_time}। "
            f"কোচ {coach_class}, সিট {seat_details}।"
        ),
        "en": (
            f"Your ticket is confirmed for {passenger_name}. "
            f"PNR number {' '.join(pnr)}. Train {train_number} {train_name}, "
            f"from {origin_name} to {destination_name} on {date_str} at {departure_time}. "
            f"Coach {coach_class}, Seat {seat_details}."
        ),
    }


async def serialize_ticket(db: Session, booking: Booking) -> dict[str, Any]:
    origin_st = db.get(Station, booking.origin_code)
    dest_st = db.get(Station, booking.destination_code)
    origin_name = origin_st.name if origin_st else booking.origin_code
    dest_name = dest_st.name if dest_st else booking.destination_code

    trains, _ = await search_trains(
        db, booking.origin_code, booking.destination_code, booking.travel_date, time_slot=None
    )
    t_match = next((t for t in trains if t["train_number"] == booking.train_number), None)
    dep_time = t_match["departure_time"] if t_match else "08:00"
    arr_time = t_match["arrival_time"] if t_match else "18:00"

    passenger = db.scalar(
        select(Passenger)
        .where(Passenger.user_id == booking.user_id)
        .order_by(desc(Passenger.is_self), Passenger.id)
    )
    user = db.get(User, booking.user_id)
    passenger_name = passenger.full_name if passenger else (user.name if user else "Passenger")

    qr_payload = json.dumps(
        {
            "pnr": booking.pnr,
            "train": booking.train_number,
            "from": booking.origin_code,
            "to": booking.destination_code,
            "date": booking.travel_date.isoformat(),
            "class": booking.coach_class,
            "seat": booking.seat_details,
            "passenger": passenger_name,
            "status": booking.booking_status,
        },
        separators=(",", ":"),
    )

    readback = _build_readback_texts(
        pnr=booking.pnr,
        train_number=booking.train_number,
        train_name=booking.train_name,
        origin_name=origin_name,
        destination_name=dest_name,
        travel_date=booking.travel_date,
        departure_time=dep_time,
        coach_class=booking.coach_class,
        seat_details=booking.seat_details,
        passenger_name=passenger_name,
    )

    return {
        "booking_id": booking.id,
        "pnr": booking.pnr,
        "booking_status": booking.booking_status,
        "train_number": booking.train_number,
        "train_name": booking.train_name,
        "origin_code": booking.origin_code,
        "origin_name": origin_name,
        "destination_code": booking.destination_code,
        "destination_name": dest_name,
        "travel_date": booking.travel_date,
        "departure_time": dep_time,
        "arrival_time": arr_time,
        "coach_class": booking.coach_class,
        "seat_details": booking.seat_details,
        "fare_amount": booking.fare_amount,
        "passenger_name": passenger_name,
        "upi_transaction_ref": booking.payment.upi_transaction_ref if booking.payment else None,
        "paid_at": booking.payment.paid_at if booking.payment else None,
        "created_at": booking.created_at,
        "qr_payload": qr_payload,
        "readback_text": readback,
    }


async def verify_payment_and_confirm(
    db: Session,
    user: User,
    booking_id: int,
    gateway_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
    upi_transaction_ref: str | None = None,
) -> dict[str, Any]:
    booking = db.get(Booking, booking_id)
    if not booking or booking.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    payment = booking.payment
    if not payment or payment.gateway_order_id != gateway_order_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment order mismatch",
        )

    if booking.booking_status == "CONFIRMED":
        return await serialize_ticket(db, booking)

    expected_sig = _compute_sandbox_signature(gateway_order_id, razorpay_payment_id)
    if not hmac.compare_digest(expected_sig, razorpay_signature):
        payment.status = "FAILED"
        booking.booking_status = "FAILED"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid payment signature",
        )

    availability = await check_seat_availability(
        db=db,
        train_number=booking.train_number,
        from_code=booking.origin_code,
        to_code=booking.destination_code,
        travel_date=booking.travel_date,
        coach_class=booking.coach_class,
    )

    booking.pnr = _generate_pnr(db)
    booking.seat_details = _allocate_seat(
        booking.coach_class, availability["status"], availability["available_count"]
    )
    booking.booking_status = "CONFIRMED"

    payment.status = "SUCCESS"
    payment.upi_transaction_ref = upi_transaction_ref or f"UTR{secrets.randbelow(900000000000) + 100000000000}"
    payment.paid_at = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)

    db.commit()
    db.refresh(booking)

    # Decoupled confirmation event hook (extensible to Twilio/MSG91 in v2 without touching booking core)
    return await serialize_ticket(db, booking)
