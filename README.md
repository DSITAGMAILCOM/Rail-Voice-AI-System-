<div align="center">

# 🚆 RailVoice AI — Regional Voice Train Booking System

**Hands-Free, Multilingual Indian Railways Voice Assistant & Offline-First PWA**

*From `"क्या आप टिकट बुक करना चाहते हैं?"` to a confirmed, offline-accessible QR e-ticket — one question at a time, in your own language.*

[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-v4-38B2AC?style=for-the-badge&logo=tailwind-css&logoColor=white)](https://tailwindcss.com/)
[![PostgreSQL](https://img.shields.io/badge/Neon_PostgreSQL-Serverless-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://neon.tech/)
[![Groq](https://img.shields.io/badge/Groq-Whisper_v3_%2B_LLM-F55036?style=for-the-badge)](https://groq.com/)
[![Sarvam AI](https://img.shields.io/badge/Sarvam_AI-Bulbul_%2B_Saaras-F59E0B?style=for-the-badge)](https://www.sarvam.ai/)
[![Pytest](https://img.shields.io/badge/Tests-7%2F7_Passing-22C55E?style=for-the-badge&logo=pytest&logoColor=white)](#verification--testing)

</div>

---

## ✨ Overview

Millions of Indian railway passengers struggle with English-only booking interfaces, cryptic station codes, and tedious multi-step passenger forms. **RailVoice AI** replaces typing and forms with a **1-on-1, full-duplex regional voice conversation**:

1. **Detects Nearest Junction via GPS**: Uses Haversine distance against a GIN-indexed **Neon PostgreSQL** `stations` database (`50` major Indian Railways junctions with multilingual colloquial aliases like *Banaras → BSB*, *Bombay → CSMT*, *Dilli → NDLS*, *फगवाड़ा → PGW*).
2. **One-Question-at-a-Time Hands-Free Dialogue**: Automatically greets the user post-login in their chosen language (`हिन्दी`, `ਪੰਜਾਬੀ`, `मराठी`, `தமிழ்`, `বাংলা`, or `English`), remembers their saved passenger profile (never asking for their name again), and guides them smoothly through destination, time slot, train, coach, and confirmation.
3. **Patient Full-Duplex Audio + Barge-In**: Web Audio API Voice Activity Detection (VAD) waits patiently until you speak and lets you naturally interrupt the AI mid-sentence—no repeated *"Tap to Speak"* button clicking.
4. **Live Train Schedules & WL/RAC Warnings**: Integrates **RapidAPI IRCTC** (`v3/trainBetweenStations`) with a 5-minute TTL cache and curated fallback schedules across **5 time slots** (`EARLY_MORNING`, `MORNING`, `AFTERNOON`, `EVENING`, `NIGHT`), announcing Waitlist (`WL`) / `RAC` warnings before payment.
5. **RBI & NPCI Compliant UPI Intent Handoff**: Launches `upi://pay?...` deep links and Razorpay Test Mode Checkout with HMAC-SHA256 signature verification—**zero capture or listening of real UPI PINs**.
6. **Offline-First Ticket Wallet**: Persists confirmed 10-digit PNR tickets and scannable QR codes in **IndexedDB** with a PWA Service Worker and one-tap **"Read My Ticket"** voice readback for zero-network railway stations.

---

## 🏗️ System Architecture

```mermaid
flowchart LR
    U["🎙️ Passenger Browser / PWA<br/>(React 19 + Tailwind v4 + IndexedDB)"] -->|WebM Audio / HTTPS JSON + JWT| API["⚡ FastAPI Backend (/api/v1)"]

    subgraph Voice["🗣️ Voice & NLU Engine"]
        STT["Groq Whisper v3 / Sarvam Saaras v4"]
        LLM["Groq LLM (gpt-oss-20b / 120b / qwen3.8)<br/>& Sarvam 105B"]
        TTS["Edge Expressive Neural TTS / Sarvam Bulbul"]
    end

    subgraph Data["🗄️ Data & External APIs"]
        DB[("Neon PostgreSQL<br/>6 Relational Tables + GIN")]
        IRCTC["RapidAPI IRCTC<br/>+ Curated Schedule Fallback"]
        UPI["Razorpay Test Mode<br/>& upi://pay Intent Handoff"]
    end

    API --> STT --> LLM --> TTS
    API --> DB
    API --> IRCTC
    API --> UPI
```

---

## 🛠️ Tech Stack

| Layer | Technology | Role |
| :--- | :--- | :--- |
| **Frontend** | React 19, Vite 6, Tailwind CSS v4, `idb`, `qrcode.react`, `lucide-react` | Full-duplex voice stage, 20-bar audio visualizer, offline wallet & QR tickets |
| **Backend** | Python 3.14+, FastAPI, Uvicorn, SQLAlchemy 2.0, `psycopg3` | REST APIs, state machine, Haversine lookup, payment signature verification |
| **Database** | Neon Serverless PostgreSQL | `users`, `passengers`, `stations` (GIN `aliases`), `voice_sessions`, `bookings`, `payments` |
| **Speech-to-Text** | Groq `whisper-large-v3` / `whisper-large-v3-turbo` & Sarvam `saaras:v4` | Multilingual & code-mixed Indian accent transcription |
| **LLM Brain** | Groq (`openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`) & Sarvam `sarvam-105b-conversations` | Structured booking extraction & truthful multilingual Q&A |
| **Text-to-Speech** | Microsoft `edge-tts` (`en-IN-NeerjaExpressiveNeural`, `hi-IN-SwaraNeural`, etc.) & Sarvam `bulbul:v4-flash` | Fluent Indian regional speech synthesis with in-memory + IndexedDB caching |
| **Train Data** | RapidAPI IRCTC (`irctc1.p.rapidapi.com`) + Local JSON Fallback | Live schedules, 5 time-slot filters, dynamic distance fares, `AVAILABLE`/`RAC`/`WL` |
| **Payments** | Razorpay Test Mode + Signed `upi://pay` Deep Links | Compliant UPI Intent handoff & HMAC-SHA256 verification |

---

## 🗄️ Database Schema (Neon PostgreSQL)

All 6 tables use `ON DELETE CASCADE` referential integrity, B-Tree indexes on hot lookups, and a GIN index on `stations.aliases`:

| Table | Purpose | Key Columns |
| :--- | :--- | :--- |
| `users` | Passenger accounts & auth | `id`, `name`, `phone` (E.164 unique), `password_hash` (bcrypt), `preferred_language` |
| `passengers` | One-time saved passenger profiles | `id`, `user_id`, `full_name`, `age`, `gender`, `is_self` |
| `stations` | Indian Railways coordinates & aliases | `code` (PK), `name`, `aliases` (JSONB + GIN), `latitude`, `longitude` |
| `voice_sessions` | Persistent conversation state | `id` (UUID), `user_id`, `current_step`, `state_data` (JSONB), `language` |
| `bookings` | Ticket reservations & PNRs | `id`, `user_id`, `pnr` (10-digit unique), `train_number`, `origin_code`, `destination_code`, `coach_class`, `seat_details`, `booking_status` |
| `payments` | Gateway orders & UTR tracking | `id`, `booking_id` (1:1), `gateway_order_id`, `upi_transaction_ref`, `amount`, `status` |

---

## 🔌 API Endpoints (`/api/v1`)

| Category | Method & Endpoint | Description |
| :--- | :--- | :--- |
| **Auth** | `POST /api/v1/auth/signup` | Register user (`bcrypt` + JWT) and auto-create `is_self` passenger |
| | `POST /api/v1/auth/login` | Authenticate with phone & password; returns Bearer JWT |
| | `GET /api/v1/auth/me` | Fetch authenticated user profile |
| **Passengers** | `GET / POST /api/v1/passengers` | List or add saved passenger profiles |
| | `DELETE /api/v1/passengers/{id}` | Remove a family passenger profile |
| **Location** | `POST /api/v1/location/nearest-station` | Haversine nearest railway station + Nominatim area name |
| | `GET /api/v1/stations?q=...` | Search stations by code, name, or regional script alias |
| **Voice** | `GET /api/v1/voice/static-prompts` | Pre-warmed localized prompt text + MP3 audio for 0 ms playback |
| | `POST /api/v1/voice/session/start` | Initialize voice session at `INTENT_GATE` in chosen language |
| | `POST /api/v1/voice/turn` | Process audio (`multipart/form-data`) or text through STT → LLM → TTS |
| **Trains** | `GET /api/v1/trains/search` | Search trains (`from`, `to`, `date`, `time_slot`) via RapidAPI + fallback |
| | `GET /api/v1/trains/availability` | Live `AVAILABLE` / `RAC` / `WL` status, warnings, and fare |
| **Bookings** | `POST /api/v1/bookings/initiate` | Re-verify seat, create `PENDING_PAYMENT`, generate Razorpay/UPI Intent link |
| | `POST /api/v1/payments/verify` | Verify HMAC-SHA256 signature, confirm booking, allocate PNR & berth |
| | `GET /api/v1/bookings/my-tickets` | Fetch confirmed tickets with QR payload & 6-language readback text |
| | `POST /api/v1/bookings/{pnr}/cancel` | Cancel a confirmed ticket |
| **Assistant** | `POST /api/v1/assistant/chat` | Conversational Sarvam/Groq assistant + simulated-only UPI flow |
| | `POST /api/v1/assistant/voice` | Voice STT → Assistant Chat → TTS round-trip |
| | `POST /api/v1/assistant/tts` & `/stt` | Standalone Text-to-Speech and Speech-to-Text endpoints |

---

## 📁 Project Structure

```text
.
├── .env.example                    # Environment configuration template
├── .gitignore                      # Excludes .env, .venv, node_modules, dist, caches
├── docker-compose.yml              # One-command backend + frontend orchestration
├── netlify.toml                    # Netlify SPA build & redirect configuration
├── backend/
│   ├── Dockerfile                  # FastAPI container image
│   ├── requirements.txt            # Python dependencies
│   ├── pytest.ini                  # Pytest configuration
│   ├── app/
│   │   ├── main.py                 # FastAPI entrypoint, CORS, lifespan & TTS pre-warm
│   │   ├── config.py               # Pydantic settings loader
│   │   ├── database.py             # SQLAlchemy 2.0 + psycopg3 engine
│   │   ├── models.py               # 6 PostgreSQL tables + B-Tree & GIN indexes
│   │   ├── schemas.py              # Pydantic v2 schemas
│   │   ├── auth.py                 # Bcrypt + JWT authentication
│   │   ├── init_db.py              # Schema creation & idempotent station seeder
│   │   ├── seed_stations.py        # 50 Indian Railways stations + multilingual aliases
│   │   ├── data/train_schedules.py # Curated train schedules across corridors
│   │   ├── routers/                # auth, passengers, location, voice, trains, bookings, assistant
│   │   └── services/               # station, train, booking, voice, sarvam_assistant services
│   └── tests/test_api.py           # 7-test comprehensive automated integration suite
└── frontend/
    ├── Dockerfile                  # Multi-stage Vite + Nginx container image
    ├── nginx.conf                  # Reverse proxy (/api -> backend:8000) & SPA fallback
    ├── package.json                # React 19, Vite 6, Tailwind v4, idb, qrcode.react
    ├── public/sw.js                # Network-first offline PWA Service Worker
    └── src/
        ├── App.jsx                 # App shell, offline toggle, language switcher, IndexedDB sync
        ├── lib/
        │   ├── api.js              # /api/v1 HTTP client
        │   ├── audioRecorder.js    # Full-duplex VAD, rolling buffer, BargeInWatcher
        │   ├── i18n.js             # 6-language UI copy, time slots, coach classes
        │   └── offlineDb.js        # IndexedDB wallet & audio cache
        └── components/
            ├── AuthScreen.jsx          # Sign-up/Sign-in + mic pre-warming
            ├── VoiceBookingStudio.jsx  # 1-on-1 live voice stage + synchronized cards
            ├── SarvamAssistantPanel.jsx# Conversational AI + simulated UPI demo
            ├── UpiIntentModal.jsx      # Compliant UPI Intent + Razorpay Test Checkout
            ├── OfflineWallet.jsx       # Offline QR e-tickets + voice readback
            ├── PassengersModal.jsx     # Saved passenger profiles CRUD
            └── StationExplorer.jsx     # Multilingual station & alias directory
```

---

## 🚀 Quick Start

### Option 1: One-Command Docker Compose
Ensure `.env` exists in the repository root (`cp .env.example .env`), then run:
```bash
docker compose up --build
```
- **Frontend (Nginx + React PWA)**: `http://localhost:5173`
- **Backend API & Docs**: `http://localhost:8000/docs`

### Option 2: Local Development

#### 1. Configure Environment
Copy `.env.example` to `.env` in the repository root and fill in your credentials:
```bash
cp .env.example .env
```

### 2. Start the Backend (`FastAPI`)
```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m app.init_db
.venv/bin/uvicorn app.main:app --reload --port 8000
```
- API Docs: `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/health`

### 3. Start the Frontend (`React + Vite PWA`)
```bash
cd frontend
npm install
npm run dev -- --port 5173
```
- Open `http://127.0.0.1:5173/`

---

## ✅ Verification & Testing

Run the full automated backend integration suite and frontend production build:
```bash
# Backend integration tests (7/7 passing)
cd backend
.venv/bin/pytest -v

# Frontend production bundle
cd ../frontend
npm run build
```

---

## 🔒 Security & Compliance
- **Zero UPI PIN Storage or Voice Capture**: Real bookings strictly use **UPI Intent Handoff** (`upi://pay?...`) and Razorpay Checkout so the user enters their UPI PIN privately on the encrypted NPCI PIN pad, in compliance with **RBI & NPCI guidelines**.
- **No Real Money on Simulations**: The **Sarvam Assistant** tab and Test Mode verification sheet are explicitly sandboxed/simulated for demos only.
- **Server-Side Secrets**: All API keys (`DATABASE_URL`, `GROQ_API_KEY`, `SARVAM_API_KEY`, `RAPIDAPI_IRCTC_KEY`, `RAZORPAY_KEY_SECRET`, `JWT_SECRET_KEY`) remain strictly server-side in `.env` (git-ignored).
