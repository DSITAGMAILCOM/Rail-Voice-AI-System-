# RailVoice AI — Regional Voice Train Booking System

Voice-first, regional-language Indian Railways ticket booking platform built with **FastAPI**, **Neon PostgreSQL**, **Groq API (Whisper + Llama 3.3)**, **Microsoft Edge TTS**, **Razorpay/UPI Intent**, and a **React + Vite + Tailwind CSS Offline-First PWA**.

## Architecture

- **Backend (`/backend`)**:
  - FastAPI REST API under `/api/v1` with `bcrypt` + JWT auth.
  - Neon PostgreSQL via SQLAlchemy 2.0 + `psycopg3` across 6 tables (`users`, `passengers`, `stations`, `voice_sessions`, `bookings`, `payments`) with cascading deletes, B-Tree indexes, and GIN-indexed JSONB `stations.aliases`.
  - Haversine GPS nearest-station detection (`POST /api/v1/location/nearest-station`) + OpenStreetMap Nominatim reverse geocoding.
  - Voice State Machine (`POST /api/v1/voice/session/start`, `POST /api/v1/voice/turn`): Groq `whisper-large-v3-turbo` STT → Groq `llama-3.3-70b-versatile` structured JSON intent extraction + fuzzy alias matching → `edge-tts` regional audio synthesis (`hi`, `pa`, `mr`, `ta`, `bn`, `en`).
  - Train Search & Availability (`GET /api/v1/trains/search`, `GET /api/v1/trains/availability`): 5 time-slot filters (`EARLY_MORNING`, `MORNING`, `AFTERNOON`, `EVENING`, `NIGHT`), RapidAPI live integration with curated Indian Railways JSON fallback, and explicit `WL`/`RAC` warnings.
  - Compliant UPI Intent Handoff (`POST /api/v1/bookings/initiate`, `POST /api/v1/payments/verify`, `GET /api/v1/bookings/my-tickets`): Zero UPI PIN capture, `upi://pay?...` deep linking, HMAC-SHA256 signature verification, PNR/berth generation, and QR e-ticket payload.

- **Frontend (`/frontend`)**:
  - High-contrast, large-button React PWA with WebRTC noise suppression & Web Audio Voice Activity Detection (VAD).
  - IndexedDB offline ticket wallet + cached static opening prompt audio + Service Worker (`/sw.js`) for offline ticket viewing, QR display, and one-tap **"Read My Ticket"** voice readback.

## Quick Start

### 1. Environment Variables (`.env` at project root)
See `.env.example` for all supported keys (`DATABASE_URL`, `GROQ_API_KEY`, `JWT_SECRET_KEY`, optional `RAPIDAPI_IRCTC_KEY`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `BHASHINI_API_KEY`).

### 2. Run Backend
```bash
cd backend
.venv/bin/python -m app.init_db
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### 3. Run Frontend
```bash
cd frontend
npm run dev
```

### 4. Run Backend Tests
```bash
cd backend
.venv/bin/pytest -v
```
