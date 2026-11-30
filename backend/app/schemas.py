import datetime as dt
import uuid
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field


LanguageCode = Literal["hi", "pa", "mr", "ta", "bn", "en"]
GenderCode = Literal["MALE", "FEMALE", "OTHER"]
TimeSlotCode = Literal["EARLY_MORNING", "MORNING", "AFTERNOON", "EVENING", "NIGHT"]
CoachClassCode = Literal["SL", "3E", "3A", "2A", "1A", "CC"]


# --- Auth & Users ---
class SignupRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    phone: str = Field(min_length=10, max_length=20)
    password: str = Field(min_length=6, max_length=128)
    preferred_language: LanguageCode = "hi"
    age: int | None = Field(default=28, ge=1, le=120)
    gender: GenderCode = "MALE"


class LoginRequest(BaseModel):
    phone: str = Field(min_length=10, max_length=20)
    password: str = Field(min_length=1, max_length=128)


class UserProfile(BaseModel):
    id: int
    name: str
    phone: str
    preferred_language: str
    created_at: dt.datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfile


# --- Passengers ---
class PassengerCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    age: int = Field(ge=1, le=120)
    gender: GenderCode
    is_self: bool = False


class PassengerOut(BaseModel):
    id: int
    user_id: int
    full_name: str
    age: int
    gender: str
    is_self: bool


# --- Location & Stations ---
class NearestStationRequest(BaseModel):
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    language: LanguageCode | None = None


class StationOut(BaseModel):
    code: str
    name: str
    aliases: list[str]
    latitude: float
    longitude: float
    distance_km: float | None = None


class NearestStationResponse(BaseModel):
    code: str
    name: str
    distance_km: float
    area_name: str | None = None
    nearby_stations: list[StationOut] = []
    spoken_confirmation: str


# --- Voice Conversation ---
class VoiceSessionStartRequest(BaseModel):
    origin_code: str = Field(min_length=2, max_length=10)
    language: LanguageCode | None = None
    travel_date: dt.date | None = None


class VoiceSessionStartResponse(BaseModel):
    session_id: uuid.UUID
    current_step: str
    language: str
    state_data: dict[str, Any]
    reply_text: str
    audio_base64: str | None = None
    audio_mime: str = "audio/mpeg"


class VoiceTurnResponse(BaseModel):
    session_id: uuid.UUID
    transcript: str
    reply_text: str
    audio_base64: str | None = None
    audio_mime: str = "audio/mpeg"
    current_step: str
    state_data: dict[str, Any]
    trains: list[dict[str, Any]] = []
    availability: dict[str, Any] | None = None
    booking_summary: dict[str, Any] | None = None
    action_required: str | None = None


# --- Trains & Availability ---
class TrainOption(BaseModel):
    train_number: str
    train_name: str
    origin_code: str
    origin_name: str
    destination_code: str
    destination_name: str
    departure_time: str
    arrival_time: str
    duration: str
    time_slot: TimeSlotCode
    classes: list[CoachClassCode]
    fares: dict[str, int]
    days_of_run: list[str]
    source: str = "local_fallback"


class TrainSearchResponse(BaseModel):
    from_code: str
    to_code: str
    travel_date: dt.date
    time_slot: str | None = None
    trains: list[TrainOption]
    source: str


class AvailabilityResponse(BaseModel):
    train_number: str
    train_name: str
    from_code: str
    to_code: str
    travel_date: dt.date
    coach_class: CoachClassCode
    status: Literal["AVAILABLE", "RAC", "WL"]
    status_label: str
    available_count: int
    fare_amount: Decimal
    warning_message: str | None = None
    source: str


# --- Bookings & Payments ---
class BookingInitiateRequest(BaseModel):
    train_number: str
    train_name: str | None = None
    origin_code: str
    destination_code: str
    travel_date: dt.date
    coach_class: CoachClassCode
    passenger_id: int | None = None
    session_id: uuid.UUID | None = None


class BookingInitiateResponse(BaseModel):
    booking_id: int
    booking_status: str
    gateway_order_id: str
    payment_mode: Literal["razorpay_test", "sandbox_upi"]
    amount: Decimal
    currency: str = "INR"
    upi_intent_link: str
    razorpay_key_id: str | None = None
    sandbox_signature_token: str | None = None
    availability: AvailabilityResponse
    passenger_name: str


class PaymentVerifyRequest(BaseModel):
    booking_id: int
    gateway_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    upi_transaction_ref: str | None = None


class TicketOut(BaseModel):
    booking_id: int
    pnr: str
    booking_status: str
    train_number: str
    train_name: str
    origin_code: str
    origin_name: str
    destination_code: str
    destination_name: str
    travel_date: dt.date
    departure_time: str
    arrival_time: str
    coach_class: str
    seat_details: str
    fare_amount: Decimal
    passenger_name: str
    upi_transaction_ref: str | None = None
    paid_at: dt.datetime | None = None
    created_at: dt.datetime
    qr_payload: str
    readback_text: dict[str, str]
