import base64
import datetime as dt

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.seed_stations import seed_stations
from app.services.voice_service import INTENT_GREETINGS, synthesize_tts_base64


SQLALCHEMY_TEST_URL = "sqlite://"
test_engine = create_engine(
    SQLALCHEMY_TEST_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="module")
def client():
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    seed_stations(db)
    db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)


def _auth_headers(client: TestClient) -> dict[str, str]:
    login = client.post(
        "/api/v1/auth/login",
        json={"phone": "+919876543210", "password": "secretpassword"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_signup_login_auth_guards_and_passengers(client: TestClient):
    # Unauthenticated request must return 401
    assert client.get("/api/v1/passengers").status_code == 401

    resp = client.post(
        "/api/v1/auth/signup",
        json={
            "name": "Aditya Goyat",
            "phone": "9876543210",
            "password": "secretpassword",
            "preferred_language": "hi",
            "age": 24,
            "gender": "MALE",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["user"]["phone"] == "+919876543210"
    headers = {"Authorization": f"Bearer {data['access_token']}"}

    # Duplicate phone rejected with 409
    dup = client.post(
        "/api/v1/auth/signup",
        json={"name": "Dup", "phone": "+919876543210", "password": "secretpassword"},
    )
    assert dup.status_code == 409

    # Wrong password rejected with 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"phone": "+919876543210", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    # /auth/me check
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["preferred_language"] == "hi"

    # Self passenger was automatically onboarded
    p_list = client.get("/api/v1/passengers", headers=headers).json()
    assert len(p_list) == 1
    assert p_list[0]["is_self"] is True
    assert p_list[0]["full_name"] == "Aditya Goyat"

    # Add and delete family passenger
    add_resp = client.post(
        "/api/v1/passengers",
        headers=headers,
        json={"full_name": "Sunita Devi", "age": 52, "gender": "FEMALE", "is_self": False},
    )
    assert add_resp.status_code == 201
    added_id = add_resp.json()["id"]
    assert len(client.get("/api/v1/passengers", headers=headers).json()) == 2

    del_resp = client.delete(f"/api/v1/passengers/{added_id}", headers=headers)
    assert del_resp.status_code == 204
    assert len(client.get("/api/v1/passengers", headers=headers).json()) == 1


def test_gps_nearest_station_and_regional_aliases(client: TestClient):
    headers = _auth_headers(client)

    for lat, lng, expected_code in [
        (31.2536, 75.7037, "PGW"),
        (28.6429, 77.2191, "NDLS"),
        (18.9398, 72.8355, "CSMT"),
    ]:
        resp = client.post(
            "/api/v1/location/nearest-station",
            headers=headers,
            json={"lat": lat, "lng": lng, "language": "hi"},
        )
        assert resp.status_code == 200
        assert resp.json()["code"] == expected_code

    # Regional & colloquial alias resolution across multiple Indian scripts
    for query, expected_code in [
        ("Banaras", "BSB"),
        ("Bombay", "CSMT"),
        ("दिल्ली", "NDLS"),
        ("फगवाड़ा", "PGW"),
        ("কলকাতা", "HWH"),
        ("சென்னை", "MAS"),
    ]:
        res = client.get("/api/v1/stations", params={"q": query})
        assert res.status_code == 200
        codes = [s["code"] for s in res.json()]
        assert expected_code in codes, f"Expected {expected_code} for query {query}, got {codes}"


def test_multilingual_voice_greetings_and_mid_session_language_switch(client: TestClient):
    headers = _auth_headers(client)

    # Every supported language must greet & synthesize MP3 in that chosen language (never stuck in English!)
    for lang_code, expected_greeting in INTENT_GREETINGS.items():
        static_res = client.get(
            "/api/v1/voice/static-prompts", params={"lang": lang_code, "kind": "intent_gate"}
        )
        assert static_res.status_code == 200
        s_body = static_res.json()
        assert s_body["language"] == lang_code
        assert s_body["text"] == expected_greeting
        assert s_body["audio_base64"], f"Missing TTS audio for static prompt {lang_code}"

        sess_res = client.post(
            "/api/v1/voice/session/start",
            headers=headers,
            json={"origin_code": "PGW", "language": lang_code},
        )
        assert sess_res.status_code == 200
        sess_body = sess_res.json()
        assert sess_body["language"] == lang_code
        assert sess_body["reply_text"] == expected_greeting
        assert sess_body["audio_base64"], f"Missing session start audio for {lang_code}"

    # Verify Hindi "Book" intent replies in Hindi with saved name & no name re-asking
    hi_start = client.post(
        "/api/v1/voice/session/start",
        headers=headers,
        json={"origin_code": "PGW", "language": "hi"},
    ).json()
    hi_book = client.post(
        "/api/v1/voice/turn",
        headers=headers,
        data={
            "session_id": hi_start["session_id"],
            "text_override": "मुझे टिकट बुक करना है",
            "language": "hi",
        },
    )
    assert hi_book.status_code == 200
    hi_reply = hi_book.json()["reply_text"]
    assert "Aditya Goyat" in hi_reply
    assert "Phagwara Junction" in hi_reply
    assert "कहाँ जाना चाहते हैं" in hi_reply
    assert hi_book.json()["audio_base64"]

    # Mid-session language switch to Punjabi ("pa") must immediately answer in Punjabi
    pa_turn = client.post(
        "/api/v1/voice/turn",
        headers=headers,
        data={
            "session_id": hi_start["session_id"],
            "text_override": "Banaras",
            "language": "pa",
        },
    )
    assert pa_turn.status_code == 200
    assert pa_turn.json()["state_data"]["preferred_language"] == "pa"
    assert pa_turn.json()["state_data"]["dest_code"] == "BSB"
    assert "ਸਮੇਂ" in pa_turn.json()["reply_text"]
    assert pa_turn.json()["audio_base64"]


@pytest.mark.anyio
async def test_full_automated_voice_booking_flow_with_audio_stt_and_edge_cases(client: TestClient):
    headers = _auth_headers(client)

    # 1a. View redirect in English
    view_start = client.post(
        "/api/v1/voice/session/start",
        headers=headers,
        json={"origin_code": "PGW", "language": "en"},
    ).json()
    assert view_start["reply_text"] == INTENT_GREETINGS["en"]

    view_turn = client.post(
        "/api/v1/voice/turn",
        headers=headers,
        data={"session_id": view_start["session_id"], "text_override": "View the ticket."},
    )
    assert view_turn.status_code == 200
    assert view_turn.json()["action_required"] == "REDIRECT_TO_TICKETS"
    assert view_turn.json()["current_step"] == "VIEW_TICKETS"

    # 1b. Real audio STT turn + multi-slot booking + edge cases
    start_resp = client.post(
        "/api/v1/voice/session/start",
        headers=headers,
        json={"origin_code": "PGW", "language": "hi"},
    )
    sid = start_resp.json()["session_id"]

    # Synthesize real spoken audio for "I want to book the ticket" and send as multipart audio
    spoken_b64 = await synthesize_tts_base64("I want to book the ticket", "en")
    assert spoken_b64
    audio_resp = client.post(
        "/api/v1/voice/turn",
        headers=headers,
        data={"session_id": sid, "language": "hi"},
        files={"audio": ("speech.mp3", base64.b64decode(spoken_b64), "audio/mpeg")},
    )
    assert audio_resp.status_code == 200
    assert "book" in audio_resp.json()["transcript"].lower()
    assert audio_resp.json()["current_step"] == "DESTINATION"
    assert "Aditya Goyat" in audio_resp.json()["reply_text"]

    # Single-utterance multi-slot: "Kal shaam Banaras jaana hai" -> BSB + EVENING -> TRAIN
    t1 = client.post(
        "/api/v1/voice/turn",
        headers=headers,
        data={"session_id": sid, "text_override": "Kal shaam Banaras jaana hai", "language": "hi"},
    )
    assert t1.status_code == 200
    assert t1.json()["state_data"]["dest_code"] == "BSB"
    assert t1.json()["state_data"]["time_slot"] == "EVENING"
    assert t1.json()["current_step"] == "TRAIN"
    assert len(t1.json()["trains"]) >= 1

    # Select first train -> COACH
    t2 = client.post(
        "/api/v1/voice/turn",
        headers=headers,
        data={"session_id": sid, "text_override": "Pehli train", "language": "hi"},
    )
    assert t2.status_code == 200
    assert t2.json()["current_step"] == "COACH"

    # Unreserved General ticket must be politely rejected in Hindi
    t_gen = client.post(
        "/api/v1/voice/turn",
        headers=headers,
        data={"session_id": sid, "text_override": "General ticket chahiye", "language": "hi"},
    )
    assert t_gen.status_code == 200
    assert t_gen.json()["action_required"] == "GENERAL_TICKET_UNSUPPORTED"
    assert t_gen.json()["current_step"] == "COACH"

    # Choose Sleeper -> PAYMENT summary
    t3 = client.post(
        "/api/v1/voice/turn",
        headers=headers,
        data={"session_id": sid, "text_override": "Sleeper", "language": "hi"},
    )
    assert t3.status_code == 200
    assert t3.json()["current_step"] == "PAYMENT"
    assert t3.json()["booking_summary"]["coach_class"] == "SL"

    # Cancel at PAYMENT ("Nahi") -> returns cleanly to COACH
    t_cancel = client.post(
        "/api/v1/voice/turn",
        headers=headers,
        data={"session_id": sid, "text_override": "Nahi", "language": "hi"},
    )
    assert t_cancel.status_code == 200
    assert t_cancel.json()["current_step"] == "COACH"

    # Choose 3A -> PAYMENT summary -> Confirm ("Haan book karo") -> INITIATE_UPI_PAYMENT
    t4 = client.post(
        "/api/v1/voice/turn",
        headers=headers,
        data={"session_id": sid, "text_override": "3A", "language": "hi"},
    )
    assert t4.status_code == 200
    assert t4.json()["current_step"] == "PAYMENT"
    assert t4.json()["booking_summary"]["coach_class"] == "3A"

    t5 = client.post(
        "/api/v1/voice/turn",
        headers=headers,
        data={"session_id": sid, "text_override": "Haan book karo", "language": "hi"},
    )
    assert t5.status_code == 200
    assert t5.json()["action_required"] == "INITIATE_UPI_PAYMENT"


def test_train_search_all_time_slots_and_availability_statuses(client: TestClient):
    headers = _auth_headers(client)
    tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()

    for slot in ["EARLY_MORNING", "MORNING", "AFTERNOON", "EVENING", "NIGHT"]:
        resp = client.get(
            "/api/v1/trains/search",
            headers=headers,
            params={"from": "PGW", "to": "NDLS", "date": tomorrow, "time_slot": slot},
        )
        assert resp.status_code == 200
        trains = resp.json()["trains"]
        assert len(trains) >= 1, f"No trains returned for slot {slot}"
        assert all(t["time_slot"] == slot for t in trains)

    # Check WL warning (12498 SL) & RAC warning (12904 SL) & AVAILABLE (12014 CC)
    avail_wl = client.get(
        "/api/v1/trains/availability",
        headers=headers,
        params={"train_no": "12498", "from": "PGW", "to": "NDLS", "date": tomorrow, "coach": "SL"},
    )
    assert avail_wl.status_code == 200
    assert avail_wl.json()["status"] == "WL"
    assert "Waitlist" in avail_wl.json()["warning_message"]

    avail_rac = client.get(
        "/api/v1/trains/availability",
        headers=headers,
        params={"train_no": "12904", "from": "PGW", "to": "NDLS", "date": tomorrow, "coach": "SL"},
    )
    assert avail_rac.status_code == 200
    assert avail_rac.json()["status"] == "RAC"
    assert "RAC" in avail_rac.json()["warning_message"]


def test_upi_booking_signature_tamper_confirm_and_cancel(client: TestClient):
    headers = _auth_headers(client)
    tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()

    # 1. Tampered payment signature must fail 400
    bad_init = client.post(
        "/api/v1/bookings/initiate",
        headers=headers,
        json={
            "train_number": "12014",
            "origin_code": "PGW",
            "destination_code": "NDLS",
            "travel_date": tomorrow,
            "coach_class": "CC",
        },
    ).json()
    tamper = client.post(
        "/api/v1/payments/verify",
        headers=headers,
        json={
            "booking_id": bad_init["booking_id"],
            "gateway_order_id": bad_init["gateway_order_id"],
            "razorpay_payment_id": f"pay_sim_{bad_init['booking_id']}",
            "razorpay_signature": "tampered_invalid_signature",
        },
    )
    assert tamper.status_code == 400

    # 2. Valid booking initiation (including stale passenger_id fallback) + signature verification
    stale_init = client.post(
        "/api/v1/bookings/initiate",
        headers=headers,
        json={
            "train_number": "12014",
            "origin_code": "PGW",
            "destination_code": "NDLS",
            "travel_date": tomorrow,
            "coach_class": "CC",
            "passenger_id": 999999,
        },
    )
    assert stale_init.status_code == 200
    assert stale_init.json()["passenger_name"]

    init_resp = client.post(
        "/api/v1/bookings/initiate",
        headers=headers,
        json={
            "train_number": "12014",
            "origin_code": "PGW",
            "destination_code": "NDLS",
            "travel_date": tomorrow,
            "coach_class": "CC",
        },
    )
    assert init_resp.status_code == 200
    init_data = init_resp.json()
    assert init_data["booking_status"] == "PENDING_PAYMENT"
    assert init_data["upi_intent_link"].startswith("upi://pay?")

    verify_resp = client.post(
        "/api/v1/payments/verify",
        headers=headers,
        json={
            "booking_id": init_data["booking_id"],
            "gateway_order_id": init_data["gateway_order_id"],
            "razorpay_payment_id": f"pay_sim_{init_data['booking_id']}",
            "razorpay_signature": init_data["sandbox_signature_token"],
        },
    )
    assert verify_resp.status_code == 200
    ticket = verify_resp.json()
    assert ticket["booking_status"] == "CONFIRMED"
    assert len(ticket["pnr"]) == 10
    for lang in ["hi", "pa", "mr", "ta", "bn", "en"]:
        assert ticket["readback_text"][lang]

    # Fetch offline sync tickets
    my_tickets = client.get("/api/v1/bookings/my-tickets", headers=headers)
    assert my_tickets.status_code == 200
    assert any(t["pnr"] == ticket["pnr"] for t in my_tickets.json())

    # Cancel confirmed ticket
    cancel_resp = client.post(f"/api/v1/bookings/{ticket['pnr']}/cancel", headers=headers)
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["booking_status"] == "CANCELLED"


def test_sarvam_assistant_chat_tts_stt_and_simulated_upi(client: TestClient):
    headers = _auth_headers(client)

    # 1. Missing amount -> asks for amount, UPI ID, and PIN
    r0 = client.post(
        "/api/v1/assistant/chat",
        headers=headers,
        json={"message": "I want to send money via UPI", "language": "en", "include_tts": False},
    )
    assert r0.status_code == 200
    assert "amount" in r0.json()["reply_text"].lower()

    # Cancel pending simulation
    r_cancel = client.post(
        "/api/v1/assistant/chat",
        headers=headers,
        json={
            "session_id": r0.json()["session_id"],
            "message": "cancel",
            "language": "en",
            "include_tts": False,
        },
    )
    assert r_cancel.status_code == 200
    assert r_cancel.json()["payment_simulation"]["status"] == "CANCELLED"

    # 2. Request payment with amount -> asks for UPI ID & 4-digit PIN
    r1 = client.post(
        "/api/v1/assistant/chat",
        headers=headers,
        json={"message": "I want to pay 200 rupees to my friend.", "language": "en", "include_tts": False},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["payment_simulation"]["status"] == "AWAITING_DETAILS"
    assert "UPI ID" in d1["reply_text"] and "4-digit PIN" in d1["reply_text"]

    # 3. Provide UPI ID & 4-digit PIN -> simulated confirmation + Hindi/English TTS output
    r2 = client.post(
        "/api/v1/assistant/chat",
        headers=headers,
        json={
            "session_id": d1["session_id"],
            "message": "friend@upi, 1111.",
            "language": "en",
            "include_tts": True,
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["reply_text"] == "Payment of ₹200 to friend@upi successful. [TTS output]"
    assert d2["payment_simulation"]["status"] == "SIMULATED_SUCCESS"
    assert d2["tts_generated"] is True
    assert d2["audio_base64"]

    # 4. General Sarvam Chat Q&A
    r3 = client.post(
        "/api/v1/assistant/chat",
        headers=headers,
        json={
            "session_id": d1["session_id"],
            "message": "What is a PNR number on Indian Railways in one short sentence?",
            "language": "en",
            "include_tts": False,
        },
    )
    assert r3.status_code == 200
    assert len(r3.json()["reply_text"]) > 10

    # 5. Round-trip Sarvam STT on generated TTS audio
    mp3_bytes = base64.b64decode(d2["audio_base64"])
    r4 = client.post(
        "/api/v1/assistant/stt",
        headers=headers,
        data={"language": "en"},
        files={"audio": ("reply.mp3", mp3_bytes, "audio/mpeg")},
    )
    assert r4.status_code == 200
    assert len(r4.json()["transcript"]) > 5
