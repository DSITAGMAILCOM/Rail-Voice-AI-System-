import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON, Uuid

from app.database import Base


# Cross-dialect JSONB/UUID helpers so PostgreSQL (Neon) gets native JSONB + GIN & UUID
# while unit tests using SQLite in-memory also work seamlessly.
JSONBType = JSON().with_variant(JSONB(), "postgresql")
UUIDType = Uuid(as_uuid=True).with_variant(PG_UUID(as_uuid=True), "postgresql")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(20), nullable=False, default="hi")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, server_default=func.current_timestamp()
    )

    passengers: Mapped[list["Passenger"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    voice_sessions: Mapped[list["VoiceSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    bookings: Mapped[list["Booking"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class Passenger(Base):
    __tablename__ = "passengers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    gender: Mapped[str] = mapped_column(String(10), nullable=False)
    is_self: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    user: Mapped["User"] = relationship(back_populates="passengers")

    __table_args__ = (Index("ix_passengers_user_id", "user_id"),)


class Station(Base):
    __tablename__ = "stations"

    code: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    aliases: Mapped[list[str]] = mapped_column(JSONBType, nullable=False, default=list)
    latitude: Mapped[float] = mapped_column(Double, nullable=False)
    longitude: Mapped[float] = mapped_column(Double, nullable=False)

    __table_args__ = (
        Index("ix_stations_aliases_gin", "aliases", postgresql_using="gin"),
    )


class VoiceSession(Base):
    __tablename__ = "voice_sessions"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    current_step: Mapped[str] = mapped_column(String(30), nullable=False, default="DESTINATION")
    state_data: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False, default=dict)
    language: Mapped[str] = mapped_column(String(20), nullable=False, default="hi")
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=False),
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )

    user: Mapped["User"] = relationship(back_populates="voice_sessions")

    __table_args__ = (Index("ix_voice_sessions_user_id", "user_id"),)


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    pnr: Mapped[str] = mapped_column(String(15), nullable=False, unique=True)
    train_number: Mapped[str] = mapped_column(String(10), nullable=False)
    train_name: Mapped[str] = mapped_column(String(150), nullable=False)
    origin_code: Mapped[str] = mapped_column(
        String(10), ForeignKey("stations.code"), nullable=False
    )
    destination_code: Mapped[str] = mapped_column(
        String(10), ForeignKey("stations.code"), nullable=False
    )
    travel_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    coach_class: Mapped[str] = mapped_column(String(10), nullable=False)
    seat_details: Mapped[str] = mapped_column(String(50), nullable=False)
    fare_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    booking_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="PENDING_PAYMENT"
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, server_default=func.current_timestamp()
    )

    user: Mapped["User"] = relationship(back_populates="bookings")
    payment: Mapped["Payment | None"] = relationship(
        back_populates="booking",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    origin_station: Mapped["Station"] = relationship(foreign_keys=[origin_code])
    destination_station: Mapped["Station"] = relationship(foreign_keys=[destination_code])

    __table_args__ = (
        Index("ix_bookings_user_created", "user_id", "created_at"),
        Index("ix_bookings_pnr", "pnr"),
    )


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    gateway_order_id: Mapped[str] = mapped_column(String(100), nullable=False)
    upi_transaction_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="INITIATED")
    paid_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)

    booking: Mapped["Booking"] = relationship(back_populates="payment")
