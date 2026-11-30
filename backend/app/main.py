from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import check_db_health
from app.init_db import init_database
from app.routers import assistant, auth, bookings, location, passengers, trains, voice
from app.services.voice_service import prewarm_static_tts


settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_database()
    try:
        await prewarm_static_tts()
    except Exception:
        pass
    yield


app = FastAPI(
    title="RailVoice AI API",
    version="1.0.0",
    description="Voice-First Regional-Language Indian Railways Ticket Booking Platform",
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(auth.router)
api_v1.include_router(passengers.router)
api_v1.include_router(location.router)
api_v1.include_router(voice.router)
api_v1.include_router(trains.router)
api_v1.include_router(bookings.router)
api_v1.include_router(assistant.router)

app.include_router(api_v1)


@app.get("/health")
def health_check() -> dict:
    db_ok = check_db_health()
    return {
        "status": "ok" if db_ok else "degraded",
        "service": "RailVoice AI",
        "version": "1.0.0",
        "database": "connected" if db_ok else "error",
    }
