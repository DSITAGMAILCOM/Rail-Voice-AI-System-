import math
import re
from typing import Any

import httpx
from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Station


EARTH_RADIUS_KM = 6371.0

SPOKEN_CONFIRMATION_TEMPLATES: dict[str, str] = {
    "hi": "आप {station_name} ({code}) के पास हैं, दूरी {distance} किलोमीटर। आप कहाँ जाना चाहते हैं?",
    "pa": "ਤੁਸੀਂ {station_name} ({code}) ਦੇ ਨੇੜੇ ਹੋ, ਦੂਰੀ {distance} ਕਿਲੋਮੀਟਰ। ਤੁਸੀਂ ਕਿੱਥੇ ਜਾਣਾ ਚਾਹੁੰਦੇ ਹੋ?",
    "mr": "तुम्ही {station_name} ({code}) जवळ आहात, अंतर {distance} किलोमीटर. तुम्हाला कुठे जायचे आहे?",
    "ta": "நீங்கள் {station_name} ({code}) அருகில் உள்ளீர்கள், தூரம் {distance} கிலோமீட்டர். நீங்கள் எங்கே செல்ல விரும்புகிறீர்கள்?",
    "bn": "আপনি {station_name} ({code}) এর কাছে আছেন, দূরত্ব {distance} কিলোমিটার। আপনি কোথায় যেতে চান?",
    "en": "You are near {station_name} ({code}), {distance} kilometers away. Where do you want to go?",
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in kilometers between two GPS coordinates."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(EARTH_RADIUS_KM * c, 2)


def find_nearest_stations(
    db: Session, lat: float, lng: float, limit: int = 5
) -> list[tuple[Station, float]]:
    stations = db.scalars(select(Station)).all()
    scored = [(st, haversine_km(lat, lng, st.latitude, st.longitude)) for st in stations]
    scored.sort(key=lambda item: item[1])
    return scored[:limit]


async def reverse_geocode_area(lat: float, lng: float) -> str | None:
    """Optional zero-cost OpenStreetMap Nominatim area name resolution."""
    url = "https://nominatim.openstreetmap.org/reverse"
    params = {"lat": lat, "lon": lng, "format": "jsonv2", "zoom": 14}
    headers = {"User-Agent": "RailVoiceAI/1.0 (contact@railvoice.local)"}
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code == 200:
                data: dict[str, Any] = resp.json()
                addr = data.get("address", {})
                return (
                    addr.get("city")
                    or addr.get("town")
                    or addr.get("village")
                    or addr.get("state_district")
                    or data.get("name")
                )
    except Exception:
        return None
    return None


def resolve_station_by_text(db: Session, query: str) -> Station | None:
    """Resolve spoken city names, station codes, or regional aliases via exact + fuzzy match."""
    if not query or not query.strip():
        return None

    cleaned = re.sub(r"[^\w\s\u0900-\u0D7F]", " ", query.strip()).strip().lower()
    if not cleaned:
        return None

    stations = db.scalars(select(Station)).all()

    # 1. Exact station code match (e.g., BSB, NDLS, CSMT)
    for st in stations:
        if st.code.lower() == cleaned or f" {st.code.lower()} " in f" {cleaned} ":
            return st

    # 2. Exact alias or station name match (case-insensitive)
    for st in stations:
        candidates = [st.name, *(st.aliases or [])]
        for alias in candidates:
            alias_norm = alias.strip().lower()
            if alias_norm == cleaned or (len(alias_norm) >= 4 and alias_norm in cleaned):
                return st

    # 3. Fuzzy match against station names and regional aliases
    best_station: Station | None = None
    best_score = 0.0
    for st in stations:
        candidates = [st.code, st.name, *(st.aliases or [])]
        for alias in candidates:
            score = fuzz.WRatio(cleaned, alias.strip().lower())
            if score > best_score:
                best_score = score
                best_station = st

    if best_score >= 72.0:
        return best_station
    return None


def build_nearest_confirmation(station: Station, distance_km: float, language: str) -> str:
    template = SPOKEN_CONFIRMATION_TEMPLATES.get(
        language, SPOKEN_CONFIRMATION_TEMPLATES["hi"]
    )
    return template.format(
        station_name=station.name,
        code=station.code,
        distance=distance_km,
    )
