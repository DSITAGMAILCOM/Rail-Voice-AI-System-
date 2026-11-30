from app.database import Base, SessionLocal, engine
from app.models import Booking, Passenger, Payment, Station, User, VoiceSession  # noqa: F401
from app.seed_stations import seed_stations


def init_database() -> int:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        added = seed_stations(db)
        return added
    finally:
        db.close()


if __name__ == "__main__":
    added_count = init_database()
    print(f"Database schema verified and stations seeded (newly added: {added_count}).")
