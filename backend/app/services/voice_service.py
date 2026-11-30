import base64
import datetime as dt
import io
import json
import re
import uuid
from typing import Any

import edge_tts
import httpx
from groq import AsyncGroq
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Passenger, Station, User, VoiceSession
from app.services.station_service import resolve_station_by_text
from app.services.train_service import check_seat_availability, search_trains


EDGE_TTS_VOICES: dict[str, str] = {
    "hi": "hi-IN-SwaraNeural",
    # edge-tts does not ship a pa-IN voice; transliterate Gurmukhi -> Devanagari for hi-IN-SwaraNeural
    "pa": "hi-IN-SwaraNeural",
    "mr": "mr-IN-AarohiNeural",
    "ta": "ta-IN-PallaviNeural",
    "bn": "bn-IN-TanishaaNeural",
    "en": "en-IN-NeerjaExpressiveNeural",
}

# Unicode-aligned Gurmukhi (\u0a00-\u0a7f) -> Devanagari (\u0900-\u097f) mapping for Edge-TTS Punjabi speech
_GURMUKHI_TO_DEVANAGARI_SPECIAL: dict[str, str] = {
    "\u0a70": "\u0902",  # Tippi -> Anusvara
    "\u0a71": "",        # Addak (gemination marker; omit or handled smoothly)
    "\u0a72": "इ",
    "\u0a73": "उ",
    "\u0a74": "ॐ",
    "\u0a5c": "ड़",
    "\u0a59": "ख़",
    "\u0a5a": "ग़",
    "\u0a5b": "ज़",
    "\u0a5e": "फ़",
    "\u0a33": "ळ",
    "\u0a36": "श",
    "।": "।",
}


def _gurmukhi_to_devanagari(text: str) -> str:
    out: list[str] = []
    for ch in text:
        if ch in _GURMUKHI_TO_DEVANAGARI_SPECIAL:
            out.append(_GURMUKHI_TO_DEVANAGARI_SPECIAL[ch])
            continue
        cp = ord(ch)
        if 0x0A01 <= cp <= 0x0A4D:
            out.append(chr(cp - 0x0100))
        elif 0x0A66 <= cp <= 0x0A6F:
            out.append(chr(cp - 0x0100))
        else:
            out.append(ch)
    return "".join(out)

STATIC_OPENING_PROMPTS: dict[str, str] = {
    "hi": "आप कहाँ जाना चाहते हैं?",
    "pa": "ਤੁਸੀਂ ਕਿੱਥੇ ਜਾਣਾ ਚਾਹੁੰਦੇ ਹੋ?",
    "mr": "तुम्हाला कुठे जायचे आहे?",
    "ta": "நீங்கள் எங்கே செல்ல விரும்புகிறீர்கள்?",
    "bn": "আপনি কোথায় যেতে চান?",
    "en": "Where do you want to go?",
}

# Localized post-login greetings, personalized booking prompts, and view redirects
INTENT_GREETINGS: dict[str, str] = {
    "en": "Do you want to book a ticket, or do you want to see your ticket?",
    "hi": "क्या आप टिकट बुक करना चाहते हैं, या अपना टिकट देखना चाहते हैं?",
    "pa": "ਕੀ ਤੁਸੀਂ ਟਿਕਟ ਬੁੱਕ ਕਰਨਾ ਚਾਹੁੰਦੇ ਹੋ, ਜਾਂ ਆਪਣੀ ਟਿਕਟ ਦੇਖਣਾ ਚਾਹੁੰਦੇ ਹੋ?",
    "mr": "तुम्हाला तिकीट बुक करायचे आहे का, की तुमचे तिकीट पहायचे आहे?",
    "ta": "நீங்கள் டிக்கெட் முன்பதிவு செய்ய விரும்புகிறீர்களா, அல்லது உங்கள் டிக்கெட்டை பார்க்க விரும்புகிறீர்களா?",
    "bn": "আপনি কি টিকিট বুক করতে চান, নাকি আপনার টিকিট দেখতে চান?",
}

BOOKING_START_PROMPTS: dict[str, str] = {
    "en": "Sure {name}, you're near {origin_name}. Where would you like to go?",
    "hi": "ठीक है {name}, आप {origin_name} के पास हैं। आप कहाँ जाना चाहते हैं?",
    "pa": "ਠੀਕ ਹੈ {name}, ਤੁਸੀਂ {origin_name} ਦੇ ਨੇੜੇ ਹੋ। ਤੁਸੀਂ ਕਿੱਥੇ ਜਾਣਾ ਚਾਹੁੰਦੇ ਹੋ?",
    "mr": "ठीक आहे {name}, तुम्ही {origin_name} जवळ आहात. तुम्हाला कुठे जायचे आहे?",
    "ta": "சரி {name}, நீங்கள் {origin_name} அருகில் உள்ளீர்கள். எங்கே செல்ல விரும்புகிறீர்கள்?",
    "bn": "ঠিক আছে {name}, আপনি {origin_name} এর কাছে আছেন। আপনি কোথায় যেতে চান?",
}

VIEW_REDIRECT_PROMPTS: dict[str, str] = {
    "en": "Redirecting to your tickets page.",
    "hi": "आपके टिकट पेज पर ले जाया जा रहा है।",
    "pa": "ਤੁਹਾਡੇ ਟਿਕਟ ਪੇਜ 'ਤੇ ਲਿਜਾਇਆ जा ਰਿਹਾ ਹੈ।",
    "mr": "तुमच्या तिकीट पानावर नेले जात आहे.",
    "ta": "உங்கள் டிக்கெட் பக்கத்திற்கு அழைத்துச் செல்கிறேன்.",
    "bn": "আপনার টিকিট পৃষ্ঠায় নিয়ে যাওয়া হচ্ছে।",
}

INTENT_GREETING_EXACT = INTENT_GREETINGS["en"]
BOOKING_QUESTIONNAIRE_EXACT = BOOKING_START_PROMPTS["en"]
VIEW_REDIRECT_TEXT = VIEW_REDIRECT_PROMPTS["en"]

# In-memory MP3 cache for zero-latency playback of static voice prompts
_TTS_CACHE: dict[tuple[str, str], str] = {}

PROMPT_TEMPLATES: dict[str, dict[str, str]] = {
    "hi": {
        "ask_destination": "आप {origin_name} के पास हैं। आप कहाँ जाना चाहते हैं?",
        "ask_time_slot": "{dest_name} के लिए किस समय चलना है — सुबह, दोपहर, शाम, या रात?",
        "no_trains": "माफ़ कीजिए, {origin_name} से {dest_name} के लिए कोई ट्रेन नहीं मिली। कृपया दूसरा समय बताएं।",
        "list_trains": "{dest_name} के लिए ये ट्रेनें हैं: {trains_spoken}। कौन-सी ट्रेन बुक करूं?",
        "ask_coach": "{train_name} में कौन-सा कोच चाहिए — स्लीपर, थर्ड एसी, सेकंड एसी, या चेयर कार?",
        "confirm_summary": "{passenger_name} के लिए {train_name}, कोच {coach} ({status_label}), किराया {fare} रुपये। {warning} क्या मैं UPI पेमेंट शुरू करूं?",
        "general_rejected": "अभी केवल आरक्षित कोच जैसे स्लीपर, थर्ड एसी, सेकंड एसी या चेयर कार बुक होते हैं। आप कौन-सा कोच पसंद करेंगे?",
        "ready_payment": "बहुत बढ़िया! {fare} रुपये का सुरक्षित UPI पेमेंट खोल रहा हूँ।",
        "did_not_understand": "मुझे ठीक से समझ नहीं आया। {hint}",
    },
    "pa": {
        "ask_destination": "ਤੁਸੀਂ {origin_name} ਦੇ ਨੇੜੇ ਹੋ। ਤੁਸੀਂ ਕਿੱਥੇ ਜਾਣਾ ਚਾਹੁੰਦੇ ਹੋ?",
        "ask_time_slot": "{dest_name} ਲਈ ਕਿਸ ਸਮੇਂ ਜਾਣਾ ਹੈ — ਸਵੇਰੇ, ਦੁਪਹਿਰ, ਸ਼ਾਮ, ਜਾਂ ਰਾਤ?",
        "no_trains": "ਮਾਫ਼ ਕਰਨਾ, {origin_name} ਤੋਂ {dest_name} ਲਈ ਕੋਈ ਟ੍ਰੇਨ ਨਹੀਂ ਮਿਲੀ।",
        "list_trains": "{dest_name} ਲਈ ਇਹ ਟ੍ਰੇਨਾਂ ਹਨ: {trains_spoken}। ਕਿਹੜੀ ਟ੍ਰੇਨ ਬੁੱਕ ਕਰਾਂ?",
        "ask_coach": "{train_name} ਵਿੱਚ ਕਿਹੜਾ ਕੋਚ ਚਾਹੀਦਾ ਹੈ — ਸਲੀਪਰ, ਥਰਡ ਏਸੀ, ਸੈਕਿੰਡ ਏਸੀ, ਜਾਂ ਚੇਅਰ ਕਾਰ?",
        "confirm_summary": "{passenger_name} ਲਈ {train_name}, ਕੋਚ {coach} ({status_label}), ਕਿਰਾਇਆ {fare} ਰੁਪਏ। {warning} ਕੀ ਮੈਂ UPI ਭੁਗਤਾਨ ਸ਼ੁਰੂ ਕਰਾਂ?",
        "general_rejected": "ਇਸ ਵੇਲੇ ਸਿਰਫ਼ ਰਿਜ਼ਰਵਡ ਕੋਚ ਜਿਵੇਂ ਸਲੀਪਰ, ਥਰਡ ਏਸੀ ਜਾਂ ਚੇਅਰ ਕਾਰ ਬੁੱਕ ਹੁੰਦੇ ਹਨ। ਤੁਸੀਂ ਕਿਹੜਾ ਕੋਚ ਚੁਣੋਗੇ?",
        "ready_payment": "ਬਹੁਤ ਵਧੀਆ! {fare} ਰੁਪਏ ਦਾ UPI ਭੁਗਤਾਨ ਖੋਲ੍ਹ ਰਿਹਾ ਹਾਂ।",
        "did_not_understand": "ਮੈਨੂੰ ਸਪੱਸ਼ਟ ਸਮਝ ਨਹੀਂ ਆਇਆ। {hint}",
    },
    "mr": {
        "ask_destination": "तुम्ही {origin_name} जवळ आहात. तुम्हाला कुठे जायचे आहे?",
        "ask_time_slot": "{dest_name} साठी कोणत्या वेळेत निघायचे — सकाळी, दुपारी, संध्याकाळी, की रात्री?",
        "no_trains": "क्षमस्व, {origin_name} ते {dest_name} साठी गाडी सापडली नाही.",
        "list_trains": "{dest_name} साठी या गाड्या आहेत: {trains_spoken}. कोणती गाडी बुक करू?",
        "ask_coach": "{train_name} मध्ये कोणता कोच हवा आहे — स्लीपर, थर्ड एसी, सेकंड एसी, की चेअर कार?",
        "confirm_summary": "{passenger_name} साठी {train_name}, कोच {coach} ({status_label}), भाडे {fare} रुपये. {warning} UPI पेमेंट सुरू करू का?",
        "general_rejected": "सध्या फक्त आरक्षित कोच जसे की स्लीपर, थर्ड एसी किंवा चेअर कार बुक होतात. कोणता कोच हवा आहे?",
        "ready_payment": "छान! {fare} रुपयांचे सुरक्षित UPI पेमेंट उघडत आहे.",
        "did_not_understand": "मला नीट समजले नाही. {hint}",
    },
    "ta": {
        "ask_destination": "நீங்கள் {origin_name} அருகில் உள்ளீர்கள். எங்கே செல்ல விரும்புகிறீர்கள்?",
        "ask_time_slot": "{dest_name} செல்ல எந்த நேரம் வசதியாக இருக்கும் — காலை, மதியம், மாலை, அல்லது இரவு?",
        "no_trains": "மன்னிக்கவும், {origin_name} முதல் {dest_name} வரை ரயில் இல்லை.",
        "list_trains": "{dest_name} செல்ல இந்த ரயில்கள் உள்ளன: {trains_spoken}. எதை பதிவு செய்யலாம்?",
        "ask_coach": "{train_name} ரயிலில் எந்த பெட்டி வேண்டும் — ஸ்லீப்பர், 3AC, 2AC, அல்லது சேர் கார்?",
        "confirm_summary": "{passenger_name} க்கு {train_name}, பெட்டி {coach} ({status_label}), கட்டணம் {fare} ரூபாய். {warning} UPI கட்டணத்தை தொடங்கலாமா?",
        "general_rejected": "தற்போது முன்பதிவு செய்யப்பட்ட ஸ்லீப்பர், 3AC, 2AC அல்லது சேர் கார் மட்டுமே கிடைக்கும். எது வேண்டும்?",
        "ready_payment": "நன்று! {fare} ரூபாய் UPI கட்டணத்தைத் திறக்கிறேன்.",
        "did_not_understand": "தெளிவாக புரியவில்லை. {hint}",
    },
    "bn": {
        "ask_destination": "আপনি {origin_name} এর কাছে আছেন। আপনি কোথায় যেতে চান?",
        "ask_time_slot": "{dest_name} যাওয়ার জন্য কখন সুবিধা হবে — সকাল, দুপুর, সন্ধ্যা, নাকি রাত?",
        "no_trains": "দুঃখিত, {origin_name} থেকে {dest_name} পর্যন্ত কোনো ট্রেন পাওয়া যায়নি।",
        "list_trains": "{dest_name} এর জন্য এই ট্রেনগুলো আছে: {trains_spoken}। কোনটি বুক করব?",
        "ask_coach": "{train_name} ট্রেনে কোন কোচ নেবেন — স্লিপার, থার্ড এসি, সেকেন্ড এসি, নাকি চেয়ার কার?",
        "confirm_summary": "{passenger_name} এর জন্য {train_name}, কোচ {coach} ({status_label}), ভাড়া {fare} টাকা। {warning} UPI পেমেন্ট শুরু করব কি?",
        "general_rejected": "বর্তমানে শুধুমাত্র সংরক্ষিত কোচ যেমন স্লিপার, থার্ড এসি বা চেয়ার কার বুক করা যায়। কোনটি নেবেন?",
        "ready_payment": "দারুণ! {fare} টাকার নিরাপদ UPI পেমেন্ট খুলছি।",
        "did_not_understand": "ঠিক বুঝতে পারিনি। {hint}",
    },
    "en": {
        "ask_destination": "You're near {origin_name}. Where would you like to go?",
        "ask_time_slot": "Got it, {dest_name}. What time works best — morning, afternoon, evening, or night?",
        "no_trains": "Sorry, I couldn't find trains from {origin_name} to {dest_name}. Would you like to try another time?",
        "list_trains": "Here are the top trains to {dest_name}: {trains_spoken}. Which one would you like?",
        "ask_coach": "For {train_name}, which class would you like — Sleeper, 3AC, 2AC, or Chair Car?",
        "confirm_summary": "Your {coach} seat on {train_name} for {passenger_name} is {status_label}, at {fare} rupees. {warning} Should I start the UPI payment now?",
        "general_rejected": "Only reserved coaches like Sleeper, 3AC, 2AC, or Chair Car are supported right now. Which class would you prefer?",
        "ready_payment": "Great! Opening your UPI payment of {fare} rupees now.",
        "did_not_understand": "Sorry, I missed that. {hint}",
    },
}


async def synthesize_tts_base64(text: str, language: str = "hi") -> str | None:
    """Synthesize natural Indian speech via Sarvam bulbul:v4-flash (primary) or Edge TTS fallback."""
    cleaned = text.strip()
    if not cleaned:
        return None
    cache_key = (language, cleaned)
    if cache_key in _TTS_CACHE:
        return _TTS_CACHE[cache_key]

    settings = get_settings()
    if settings.SARVAM_API_KEY:
        try:
            from app.services.sarvam_assistant_service import sarvam_tts_base64

            b64 = await sarvam_tts_base64(cleaned, language)
            if b64:
                if len(_TTS_CACHE) < 256:
                    _TTS_CACHE[cache_key] = b64
                return b64
        except Exception:
            pass

    spoken_text = _gurmukhi_to_devanagari(cleaned) if language == "pa" else cleaned
    voice = EDGE_TTS_VOICES.get(language, EDGE_TTS_VOICES["hi"])
    for candidate_voice in [voice, "hi-IN-SwaraNeural", "en-IN-NeerjaExpressiveNeural"]:
        try:
            communicate = edge_tts.Communicate(spoken_text, candidate_voice, rate="+3%")
            buf = io.BytesIO()
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    buf.write(chunk["data"])
            audio_bytes = buf.getvalue()
            if audio_bytes:
                b64 = base64.b64encode(audio_bytes).decode("ascii")
                if len(_TTS_CACHE) < 256:
                    _TTS_CACHE[cache_key] = b64
                return b64
        except Exception:
            continue
    return None


async def prewarm_static_tts() -> None:
    """Pre-warm TTS audio for primary post-login intent gate greetings."""
    for lang_code in ["hi", "en"]:
        await synthesize_tts_base64(INTENT_GREETINGS[lang_code], lang_code)
        await synthesize_tts_base64(VIEW_REDIRECT_PROMPTS[lang_code], lang_code)


async def classify_book_or_view_intent(transcript: str) -> str:
    """Ultra-low-latency classification of 'book' vs 'view' intent without misclassifying."""
    low = transcript.strip().lower()
    if not low:
        return "unknown"

    view_markers = [
        "view", "see my ticket", "see the ticket", "see ticket", "show ticket",
        "show my ticket", "my tickets", "my ticket", "check ticket", "wallet",
        "देखना", "दिखाओ", "मेरा टिकट", "टिकट देख", "ਵੇਖ", "ਦੇਖ", "पाहा", "பார்க்க", "দেখতে",
    ]
    book_markers = [
        "book", "buy", "reserve", "reservation", "new ticket", "want to book",
        "बुक", "खरीद", "चाहिए", "ਬੁੱਕ", "बुक कराय", "பதிவு", "বুক",
    ]

    has_view = any(m in low for m in view_markers)
    has_book = any(m in low for m in book_markers)

    if has_view and not has_book:
        return "view"
    if has_book and not has_view:
        return "book"

    # Ambiguous or complex utterance: use fast Groq Llama 3.1 8B instant classifier
    settings = get_settings()
    if not settings.GROQ_API_KEY:
        return "unknown"
    try:
        client = AsyncGroq(api_key=settings.GROQ_API_KEY)
        completion = await client.chat.completions.create(
            model="openai/gpt-oss-20b",
            messages=[
                {
                    "role": "system",
                    "content": (
                        'Classify the user intent strictly as JSON: {"intent": "book" | "view" | "unknown"}. '
                        '"book" = user wants to book/buy/reserve a train ticket. '
                        '"view" = user wants to view/see/check their existing ticket.'
                    ),
                },
                {"role": "user", "content": transcript},
            ],
            temperature=0.0,
            max_tokens=180,
            response_format={"type": "json_object"},
        )
        parsed = json.loads(completion.choices[0].message.content or "{}")
        intent = str(parsed.get("intent", "unknown")).lower()
        return intent if intent in {"book", "view"} else "unknown"
    except Exception:
        return "unknown"


async def transcribe_audio(
    audio_bytes: bytes, filename: str, language: str = "hi"
) -> str:
    """Transcribe any language via Groq Whisper (primary) with Sarvam saaras:v4 fallback."""
    if not audio_bytes or len(audio_bytes) < 600:
        return ""
    settings = get_settings()
    transcript = ""

    if settings.GROQ_API_KEY:
        client = AsyncGroq(api_key=settings.GROQ_API_KEY)
        for w_model in ["whisper-large-v3", "whisper-large-v3-turbo"]:
            try:
                file_tuple = (filename or "voice.webm", audio_bytes, "audio/webm")
                transcription = await client.audio.transcriptions.create(
                    file=file_tuple,
                    model=w_model,
                    temperature=0.0,
                    response_format="verbose_json",
                    prompt=(
                        "Indian Railways ticket booking in English, Hindi, Punjabi, Marathi, Tamil, Bengali, or Hinglish. "
                        "Stations: Phagwara, New Delhi, Dilli, Banaras, Varanasi, Mumbai, Bombay, Amritsar, Ludhiana, Chennai, Kolkata. "
                        "Trains: Shatabdi, Rajdhani, Vande Bharat, Express. Classes: Sleeper, 3E, 3A, 2A, 1A, Chair Car."
                    ),
                )
                segments = getattr(transcription, "segments", None) or []
                if segments and all(
                    (seg.get("no_speech_prob", 0.0) if isinstance(seg, dict) else getattr(seg, "no_speech_prob", 0.0)) > 0.85
                    for seg in segments
                ):
                    transcript = ""
                    break
                transcript = (getattr(transcription, "text", "") or "").strip()
                if transcript:
                    break
            except Exception:
                continue

    # Fallback / upgrade to Sarvam saaras:v4 auto-language ASR if Groq returned empty or failed
    if not transcript and settings.SARVAM_API_KEY:
        try:
            from app.services.sarvam_assistant_service import sarvam_stt_transcribe

            transcript = await sarvam_stt_transcribe(audio_bytes, filename or "voice.webm", "unknown")
        except Exception:
            pass

    # Filter known Whisper silence hallucinations
    hallucinations = {
        "thank you.",
        "thank you",
        "thanks for watching.",
        "thanks for watching",
        "you",
        "bye.",
        "subtitles by",
    }
    if transcript.lower().strip() in hallucinations:
        return ""
    return transcript


def _heuristic_extract(text: str, current_step: str, candidate_trains: list[dict]) -> dict[str, Any]:
    """Fast deterministic NLU fallback alongside Groq Llama for 100% reliability."""
    low = text.lower()
    extracted: dict[str, Any] = {
        "origin_query": None,
        "destination_query": None,
        "time_slot": None,
        "train_choice": None,
        "coach_class": None,
        "confirm_payment": None,
        "is_general_ticket": False,
        "travel_date_offset_days": None,
    }

    if any(w in low for w in ["general", "unreserved", "uts", "जनरल", "चालू डिब्बा", "साधारण"]):
        extracted["is_general_ticket"] = True

    if any(w in low for w in ["tomorrow", "kal", "कल", "ਭਲਕੇ", "उद्या", "நாளை", "কাল"]):
        extracted["travel_date_offset_days"] = 1
    elif any(w in low for w in ["today", "aaj", "आज", "ਅੱਜ", "आजच"]):
        extracted["travel_date_offset_days"] = 0

    # Origin & Destination pattern: "X se Y" / "from X to Y"
    se_match = re.search(r"([a-zA-Z\u0900-\u0D7F\s]{2,25}?)\s+(?:se|से|ਤੋਂ|पासून|to)\s+([a-zA-Z\u0900-\u0D7F\s]{2,25})", low)
    if se_match and current_step in {"ORIGIN", "DESTINATION"}:
        extracted["origin_query"] = se_match.group(1).strip()
        extracted["destination_query"] = se_match.group(2).strip()

    # Time slots
    if any(w in low for w in ["early morning", "subah jaldi", "tadka", "सुबह जल्दी", "भोर", "पहाटे", "अधिकाल"]):
        extracted["time_slot"] = "EARLY_MORNING"
    elif any(w in low for w in ["morning", "subah", "savere", "सुबह", "सवेरे", "ਸਵੇਰੇ", "सकाळी", "காலை", "সকাল"]):
        extracted["time_slot"] = "MORNING"
    elif any(w in low for w in ["afternoon", "dopahar", "दोपहर", "ਦੁਪਹਿਰ", "दुपारी", "மதியம்", "দুপুর"]):
        extracted["time_slot"] = "AFTERNOON"
    elif any(w in low for w in ["evening", "shaam", "शाम", "ਸ਼ਾਮ", "संध्याकाळी", "மாலை", "সন্ধ্যা"]):
        extracted["time_slot"] = "EVENING"
    elif any(w in low for w in ["night", "raat", "रात", "ਰਾਤ", "रात्री", "இரவு", "রাত"]):
        extracted["time_slot"] = "NIGHT"

    # Coach class
    if any(w in low for w in ["sleeper", "sl ", "स्लीपर", "ਸਲੀਪਰ", "स्लिपर", "ஸ்லீப்பர்", "স্লিপার"]) or re.search(r"\bsl\b", low):
        extracted["coach_class"] = "SL"
    elif any(w in low for w in ["3e", "three e", "economy", "थर्ड ई", "इकोनॉमी"]):
        extracted["coach_class"] = "3E"
    elif any(w in low for w in ["3a", "3ac", "third ac", "3 ac", "थर्ड एसी", "तीसरी एसी"]):
        extracted["coach_class"] = "3A"
    elif any(w in low for w in ["2a", "2ac", "second ac", "2 ac", "सेकंड एसी", "दूसरी एसी"]):
        extracted["coach_class"] = "2A"
    elif any(w in low for w in ["1a", "1ac", "first ac", "1 ac", "फर्स्ट एसी"]):
        extracted["coach_class"] = "1A"
    elif any(w in low for w in ["chair car", "cc", "चेयर कार", "एसी चेयर"]):
        extracted["coach_class"] = "CC"

    # Train number or ordinal choice
    num_match = re.search(r"\b(\d{5})\b", low)
    if num_match:
        extracted["train_choice"] = num_match.group(1)
    elif candidate_trains:
        for t in candidate_trains:
            t_words = [w for w in t["train_name"].lower().split() if len(w) > 3 and w not in {"express", "mail", "superfast"}]
            if any(w in low for w in t_words):
                extracted["train_choice"] = t["train_number"]
                break
        if not extracted["train_choice"]:
            if any(w in low for w in ["first", "pehli", "पहली", "1st", "number 1", "पहिली", "ਪਹਿਲੀ"]):
                extracted["train_choice"] = candidate_trains[0]["train_number"]
            elif len(candidate_trains) > 1 and any(w in low for w in ["second", "doosri", "dusri", "दूसरी", "2nd", "number 2", "ਦੂਜੀ"]):
                extracted["train_choice"] = candidate_trains[1]["train_number"]
            elif len(candidate_trains) > 2 and any(w in low for w in ["third", "teesri", "तीसरी", "3rd", "number 3", "ਤੀਜੀ"]):
                extracted["train_choice"] = candidate_trains[2]["train_number"]

    # Confirmation
    if any(w in low for w in ["yes", "haan", "ha ", "confirm", "book", "pay", "karo", "theek", "ok", "हाँ", "हां", "ठीक", "बुक", "ਹਾਂ", "हो", "ஆமாம்", "হ্যাঁ"]):
        extracted["confirm_payment"] = True
    elif any(w in low for w in ["no", "nahi", "cancel", "mat", "नहीं", "रद्द", "नाही", "नको", "வேண்டாம்", "না"]):
        extracted["confirm_payment"] = False

    return extracted


async def extract_intent_with_groq(
    transcript: str,
    current_step: str,
    state_data: dict[str, Any],
    candidate_trains: list[dict[str, Any]],
) -> dict[str, Any]:
    """Use Groq Llama 3.3 70B (with Llama 3.1 8B fallback) for structured JSON intent extraction."""
    heur = _heuristic_extract(transcript, current_step, candidate_trains)
    settings = get_settings()
    if not settings.GROQ_API_KEY:
        return heur

    trains_ctx = [
        {"train_number": t["train_number"], "train_name": t["train_name"], "departure_time": t["departure_time"]}
        for t in candidate_trains[:3]
    ]
    system_prompt = (
        "You are RailVoice AI, an honest, truthful, warm multilingual Indian Railways voice assistant. "
        "You understand EVERY language (English, Hindi, Hinglish, Punjabi, Marathi, Tamil, Bengali, Gujarati, Telugu, Kannada, Malayalam, etc.). "
        "TRUTHFULNESS RULES: Never invent, guess, or fabricate train numbers, timings, seat availability, fares, or PNR numbers. "
        "Only state facts directly present in known_state or candidate_trains. If information is missing or not verified yet, "
        "say so honestly and guide the user clearly. Never ask for the passenger's name — you already have it. "
        "Extract structured booking fields AND if the user asks ANY question, provide an accurate, truthful, concise 1-2 sentence spoken answer "
        "in the exact language the user spoke. Return ONLY valid JSON with exact keys:\n"
        "{\n"
        '  "origin_query": string or null,\n'
        '  "destination_query": string or null,\n'
        '  "travel_date": string YYYY-MM-DD or null,\n'
        '  "time_slot": "EARLY_MORNING"|"MORNING"|"AFTERNOON"|"EVENING"|"NIGHT"|null,\n'
        '  "train_choice": string train_number from candidate_trains or null,\n'
        '  "coach_class": "SL"|"3E"|"3A"|"2A"|"1A"|"CC"|null,\n'
        '  "confirm_payment": true|false|null,\n'
        '  "is_general_ticket": boolean,\n'
        '  "travel_date_offset_days": integer (0 for today, 1 for tomorrow) or null,\n'
        '  "detected_language": "hi"|"pa"|"mr"|"ta"|"bn"|"en",\n'
        '  "is_question": boolean (true if the user is asking an informational question rather than just giving booking input),\n'
        '  "answer_reply": string or null (truthful concise spoken answer in user\'s language if is_question is true)\n'
        "}\n"
        "Time slot mapping: 04-08=EARLY_MORNING, 08-12=MORNING, 12-16=AFTERNOON, 16-20=EVENING, 20-04=NIGHT."
    )
    user_prompt = json.dumps(
        {
            "target_response_language": state_data.get("preferred_language", "hi"),
            "current_step": current_step,
            "known_state": {
                "origin_code": state_data.get("origin_code"),
                "origin_name": state_data.get("origin_name"),
                "dest_code": state_data.get("dest_code"),
                "dest_name": state_data.get("dest_name"),
                "travel_date": state_data.get("travel_date"),
                "time_slot": state_data.get("time_slot"),
                "train_no": state_data.get("train_no"),
                "coach": state_data.get("coach"),
                "fare": state_data.get("fare"),
            },
            "candidate_trains": trains_ctx,
            "utterance": transcript,
        },
        ensure_ascii=False,
    )

    client = AsyncGroq(api_key=settings.GROQ_API_KEY)
    for model_name in ["openai/gpt-oss-20b", "openai/gpt-oss-120b", "qwen/qwen3.8-27b"]:
        try:
            completion = await client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.0,
                max_tokens=450,
                response_format={"type": "json_object"},
            )
            raw = completion.choices[0].message.content or "{}"
            parsed = json.loads(raw)
            # Merge with heuristic fallback so obvious tokens aren't lost
            for key, val in heur.items():
                if parsed.get(key) is None and val is not None:
                    parsed[key] = val
                elif key == "is_general_ticket" and val:
                    parsed[key] = True
            return parsed
        except Exception:
            continue
    return heur


async def start_voice_session(
    db: Session,
    user: User,
    origin_code: str,
    language: str | None = None,
    travel_date: dt.date | None = None,
) -> dict[str, Any]:
    lang = language or user.preferred_language or "hi"
    origin_upper = origin_code.upper()
    station = db.get(Station, origin_upper)
    origin_name = station.name if station else origin_upper
    j_date = travel_date or (dt.date.today() + dt.timedelta(days=1))

    state_data: dict[str, Any] = {
        "preferred_language": lang,
        "origin_code": origin_upper,
        "origin_name": origin_name,
        "dest_code": None,
        "dest_name": None,
        "travel_date": j_date.isoformat(),
        "time_slot": None,
        "train_no": None,
        "train_name": None,
        "coach": None,
        "fare": None,
        "candidate_trains": [],
    }
    session = VoiceSession(
        id=uuid.uuid4(),
        user_id=user.id,
        current_step="INTENT_GATE",
        state_data=state_data,
        language=lang,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    # Speak the post-login greeting in the user's chosen language!
    reply_text = INTENT_GREETINGS.get(lang, INTENT_GREETINGS["hi"])
    audio_b64 = await synthesize_tts_base64(reply_text, lang)

    return {
        "session_id": session.id,
        "current_step": session.current_step,
        "language": lang,
        "state_data": state_data,
        "reply_text": reply_text,
        "audio_base64": audio_b64,
        "audio_mime": "audio/mpeg",
    }


def _format_trains_spoken(trains: list[dict[str, Any]], lang: str) -> str:
    top = trains[:3]
    parts = []
    for idx, t in enumerate(top, 1):
        if lang == "hi":
            parts.append(f"{idx}. {t['train_name']} ({t['train_number']}) {t['departure_time']} बजे")
        elif lang == "pa":
            parts.append(f"{idx}. {t['train_name']} ({t['train_number']}) {t['departure_time']} ਵਜੇ")
        elif lang == "mr":
            parts.append(f"{idx}. {t['train_name']} ({t['train_number']}) {t['departure_time']} वाजता")
        elif lang == "ta":
            parts.append(f"{idx}. {t['train_name']} ({t['train_number']}) {t['departure_time']} மணிக்கு")
        elif lang == "bn":
            parts.append(f"{idx}. {t['train_name']} ({t['train_number']}) {t['departure_time']} টায়")
        else:
            parts.append(f"{idx}. {t['train_name']} ({t['train_number']}) at {t['departure_time']}")
    return "; ".join(parts)


async def process_voice_turn(
    db: Session,
    user: User,
    session: VoiceSession,
    transcript: str,
    language_override: str | None = None,
) -> dict[str, Any]:
    if language_override in {"hi", "pa", "mr", "ta", "bn", "en"}:
        session.language = language_override
    lang = session.language or user.preferred_language or "hi"
    templates = PROMPT_TEMPLATES.get(lang, PROMPT_TEMPLATES["hi"])
    state = dict(session.state_data or {})
    state["preferred_language"] = lang
    step = session.current_step
    candidate_trains: list[dict[str, Any]] = state.get("candidate_trains") or []

    # Post-login Intent Gate: strictly classify "book" vs "view" and reply in user's chosen language
    if step == "INTENT_GATE":
        gate_intent = await classify_book_or_view_intent(transcript)
        if gate_intent == "view":
            session.current_step = "VIEW_TICKETS"
            session.state_data = state
            session.updated_at = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
            db.commit()
            db.refresh(session)
            reply_text = VIEW_REDIRECT_PROMPTS.get(lang, VIEW_REDIRECT_PROMPTS["en"])
            audio_b64 = await synthesize_tts_base64(reply_text, lang)
            return {
                "session_id": session.id,
                "transcript": transcript,
                "reply_text": reply_text,
                "audio_base64": audio_b64,
                "audio_mime": "audio/mpeg",
                "current_step": "VIEW_TICKETS",
                "state_data": state,
                "trains": [],
                "availability": None,
                "booking_summary": None,
                "action_required": "REDIRECT_TO_TICKETS",
            }
        if gate_intent == "book":
            passenger = (
                db.query(Passenger)
                .filter(Passenger.user_id == user.id)
                .order_by(Passenger.is_self.desc())
                .first()
            )
            p_name = passenger.full_name if passenger else user.name
            origin_name = state.get("origin_name") or "your nearest station"
            reply_text = BOOKING_START_PROMPTS.get(lang, BOOKING_START_PROMPTS["hi"]).format(
                name=p_name, origin_name=origin_name
            )
            session.current_step = "DESTINATION"
            session.state_data = state
            session.updated_at = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
            db.commit()
            db.refresh(session)
            audio_b64 = await synthesize_tts_base64(reply_text, lang)
            return {
                "session_id": session.id,
                "transcript": transcript,
                "reply_text": reply_text,
                "audio_base64": audio_b64,
                "audio_mime": "audio/mpeg",
                "current_step": "DESTINATION",
                "state_data": state,
                "trains": [],
                "availability": None,
                "booking_summary": None,
                "action_required": "ASK_BOOKING_QUESTIONS",
            }
        # If user asks a question right at the greeting, answer via Groq LLM in chosen language
        gate_nlu = await extract_intent_with_groq(transcript, "INTENT_GATE", state, [])
        greeting_text = INTENT_GREETINGS.get(lang, INTENT_GREETINGS["hi"])
        if gate_nlu.get("is_question") and gate_nlu.get("answer_reply"):
            reply_text = f"{gate_nlu['answer_reply']} {greeting_text}"
        else:
            reply_text = greeting_text
        audio_b64 = await synthesize_tts_base64(reply_text, lang)
        return {
            "session_id": session.id,
            "transcript": transcript,
            "reply_text": reply_text,
            "audio_base64": audio_b64,
            "audio_mime": "audio/mpeg",
            "current_step": "INTENT_GATE",
            "state_data": state,
            "trains": [],
            "availability": None,
            "booking_summary": None,
            "action_required": None,
        }

    intent = await extract_intent_with_groq(transcript, step, state, candidate_trains)

    # If the user asked an informational question mid-booking without advancing a slot, answer directly via Groq LLM
    if (
        intent.get("is_question")
        and intent.get("answer_reply")
        and not intent.get("destination_query")
        and not intent.get("time_slot")
        and not intent.get("train_choice")
        and not intent.get("coach_class")
        and intent.get("confirm_payment") is None
    ):
        reply_text = intent["answer_reply"]
        audio_b64 = await synthesize_tts_base64(reply_text, lang)
        session.updated_at = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
        db.commit()
        return {
            "session_id": session.id,
            "transcript": transcript,
            "reply_text": reply_text,
            "audio_base64": audio_b64,
            "audio_mime": "audio/mpeg",
            "current_step": step,
            "state_data": state,
            "trains": candidate_trains[:5],
            "availability": None,
            "booking_summary": None,
            "action_required": None,
        }

    # Reject General / UTS tickets clearly by voice per Spec Section 4.3
    if intent.get("is_general_ticket"):
        reply_text = templates["general_rejected"]
        audio_b64 = await synthesize_tts_base64(reply_text, lang)
        return {
            "session_id": session.id,
            "transcript": transcript,
            "reply_text": reply_text,
            "audio_base64": audio_b64,
            "audio_mime": "audio/mpeg",
            "current_step": step,
            "state_data": state,
            "trains": candidate_trains[:5],
            "availability": None,
            "booking_summary": None,
            "action_required": "GENERAL_TICKET_UNSUPPORTED",
        }

    if intent.get("travel_date"):
        try:
            state["travel_date"] = dt.date.fromisoformat(str(intent["travel_date"])).isoformat()
        except ValueError:
            pass
    elif intent.get("travel_date_offset_days") is not None:
        offset = int(intent["travel_date_offset_days"])
        state["travel_date"] = (dt.date.today() + dt.timedelta(days=max(0, min(offset, 120)))).isoformat()

    if intent.get("passenger_name"):
        state["passenger_name"] = str(intent["passenger_name"]).strip()

    travel_date = dt.date.fromisoformat(state.get("travel_date") or (dt.date.today() + dt.timedelta(days=1)).isoformat())

    # Apply any extracted entities across steps (supports code-mixed multi-slot utterances!)
    if intent.get("origin_query"):
        orig_st = resolve_station_by_text(db, intent["origin_query"])
        if orig_st:
            state["origin_code"] = orig_st.code
            state["origin_name"] = orig_st.name

    if intent.get("destination_query"):
        dest_st = resolve_station_by_text(db, intent["destination_query"])
        if dest_st and dest_st.code != state.get("origin_code"):
            state["dest_code"] = dest_st.code
            state["dest_name"] = dest_st.name
    elif step == "DESTINATION" and not state.get("dest_code"):
        # Direct station name spoken without "to/se"
        dest_st = resolve_station_by_text(db, transcript)
        if dest_st and dest_st.code != state.get("origin_code"):
            state["dest_code"] = dest_st.code
            state["dest_name"] = dest_st.name

    if intent.get("time_slot"):
        state["time_slot"] = intent["time_slot"]

    if intent.get("train_choice"):
        chosen_no = str(intent["train_choice"])
        matched_t = next((t for t in candidate_trains if t["train_number"] == chosen_no), None)
        if matched_t:
            state["train_no"] = matched_t["train_number"]
            state["train_name"] = matched_t["train_name"]
            state["departure_time"] = matched_t["departure_time"]
            state["arrival_time"] = matched_t["arrival_time"]

    if intent.get("coach_class"):
        state["coach"] = str(intent["coach_class"]).upper()

    # Handle explicit cancellation at PAYMENT step
    if step == "PAYMENT" and intent.get("confirm_payment") is False:
        state["coach"] = None
        state["fare"] = None
        session.current_step = "COACH"
        session.state_data = state
        db.commit()
        reply_text = templates["ask_coach"].format(
            train_number=state.get("train_no", ""),
            train_name=state.get("train_name", ""),
        )
        audio_b64 = await synthesize_tts_base64(reply_text, lang)
        return {
            "session_id": session.id,
            "transcript": transcript,
            "reply_text": reply_text,
            "audio_base64": audio_b64,
            "audio_mime": "audio/mpeg",
            "current_step": session.current_step,
            "state_data": state,
            "trains": candidate_trains[:5],
            "availability": None,
            "booking_summary": None,
            "action_required": None,
        }

    # State machine progression
    availability_payload = None
    booking_summary = None
    action_required = None

    if not state.get("dest_code"):
        session.current_step = "DESTINATION"
        reply_text = templates["did_not_understand"].format(
            hint=templates["ask_destination"].format(origin_name=state.get("origin_name", ""))
        )
    elif not state.get("time_slot"):
        session.current_step = "TIME_SLOT"
        reply_text = templates["ask_time_slot"].format(dest_name=state["dest_name"])
    elif not state.get("train_no"):
        trains, _ = await search_trains(
            db,
            from_code=state["origin_code"],
            to_code=state["dest_code"],
            travel_date=travel_date,
            time_slot=state["time_slot"],
        )
        top_trains = trains[:5]
        state["candidate_trains"] = top_trains
        candidate_trains = top_trains
        if not top_trains:
            session.current_step = "TIME_SLOT"
            reply_text = templates["no_trains"].format(
                origin_name=state["origin_name"], dest_name=state["dest_name"]
            )
        else:
            session.current_step = "TRAIN"
            trains_spoken = _format_trains_spoken(top_trains[:3], lang)
            reply_text = templates["list_trains"].format(
                dest_name=state["dest_name"], trains_spoken=trains_spoken
            )
    elif not state.get("coach"):
        session.current_step = "COACH"
        reply_text = templates["ask_coach"].format(
            train_number=state["train_no"], train_name=state["train_name"]
        )
    elif step == "PAYMENT" and intent.get("confirm_payment") is True:
        session.current_step = "PAYMENT"
        action_required = "INITIATE_UPI_PAYMENT"
        reply_text = templates["ready_payment"].format(fare=state.get("fare", ""))
        booking_summary = {
            "train_number": state["train_no"],
            "train_name": state["train_name"],
            "origin_code": state["origin_code"],
            "destination_code": state["dest_code"],
            "travel_date": state["travel_date"],
            "coach_class": state["coach"],
            "fare_amount": state.get("fare"),
        }
    else:
        # Verify seat availability & fare and ask for final voice confirmation
        avail = await check_seat_availability(
            db=db,
            train_number=state["train_no"],
            from_code=state["origin_code"],
            to_code=state["dest_code"],
            travel_date=travel_date,
            coach_class=state["coach"],
        )
        availability_payload = {
            **avail,
            "travel_date": avail["travel_date"].isoformat(),
            "fare_amount": float(avail["fare_amount"]),
        }
        state["fare"] = float(avail["fare_amount"])
        state["availability_status"] = avail["status_label"]

        passenger = db.query(Passenger).filter(Passenger.user_id == user.id).order_by(Passenger.is_self.desc()).first()
        passenger_name = state.get("passenger_name") or (passenger.full_name if passenger else user.name)
        warning_text = avail["warning_message"] or ""

        session.current_step = "PAYMENT"
        booking_summary = {
            "passenger_name": passenger_name,
            "train_number": state["train_no"],
            "train_name": state["train_name"],
            "origin_code": state["origin_code"],
            "origin_name": state["origin_name"],
            "destination_code": state["dest_code"],
            "destination_name": state["dest_name"],
            "travel_date": state["travel_date"],
            "coach_class": state["coach"],
            "status_label": avail["status_label"],
            "fare_amount": float(avail["fare_amount"]),
            "warning_message": avail["warning_message"],
        }
        reply_text = templates["confirm_summary"].format(
            passenger_name=passenger_name,
            train_number=state["train_no"],
            train_name=state["train_name"],
            coach=state["coach"],
            status_label=avail["status_label"],
            fare=int(avail["fare_amount"]),
            warning=warning_text,
        )

    session.state_data = state
    session.updated_at = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(session)

    audio_b64 = await synthesize_tts_base64(reply_text, lang)

    return {
        "session_id": session.id,
        "transcript": transcript,
        "reply_text": reply_text,
        "audio_base64": audio_b64,
        "audio_mime": "audio/mpeg",
        "current_step": session.current_step,
        "state_data": state,
        "trains": candidate_trains[:5],
        "availability": availability_payload,
        "booking_summary": booking_summary,
        "action_required": action_required,
    }
