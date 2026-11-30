import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import User, VoiceSession
from app.schemas import (
    VoiceSessionStartRequest,
    VoiceSessionStartResponse,
    VoiceTurnResponse,
)
from app.services.voice_service import (
    BOOKING_START_PROMPTS,
    INTENT_GREETINGS,
    STATIC_OPENING_PROMPTS,
    VIEW_REDIRECT_PROMPTS,
    process_voice_turn,
    start_voice_session,
    synthesize_tts_base64,
    transcribe_audio,
)


router = APIRouter(prefix="/voice", tags=["Voice Assistant"])


@router.get("/static-prompts")
async def get_static_opening_prompt(
    lang: str = Query(default="hi"),
    kind: str = Query(default="intent_gate"),
) -> dict:
    """Returns cached static prompt text + MP3 base64 in the requested language for 0ms playback."""
    code = lang if lang in INTENT_GREETINGS else "hi"
    if kind == "intent_gate":
        text = INTENT_GREETINGS[code]
    elif kind == "booking_questions":
        text = BOOKING_START_PROMPTS[code].format(
            name="there", origin_name="your nearest station"
        )
    elif kind == "view_redirect":
        text = VIEW_REDIRECT_PROMPTS[code]
    else:
        text = STATIC_OPENING_PROMPTS.get(code, STATIC_OPENING_PROMPTS["hi"])
    audio_b64 = await synthesize_tts_base64(text, code)
    return {
        "language": code,
        "kind": kind,
        "text": text,
        "audio_base64": audio_b64,
        "audio_mime": "audio/mpeg",
    }


@router.post("/session/start", response_model=VoiceSessionStartResponse)
async def start_session(
    payload: VoiceSessionStartRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> VoiceSessionStartResponse:
    result = await start_voice_session(
        db=db,
        user=current_user,
        origin_code=payload.origin_code,
        language=payload.language,
        travel_date=payload.travel_date,
    )
    return VoiceSessionStartResponse(**result)


@router.post("/turn", response_model=VoiceTurnResponse)
async def voice_turn(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    session_id: str = Form(...),
    audio: UploadFile | None = File(default=None),
    text_override: str | None = Form(default=None),
    language: str | None = Form(default=None),
) -> VoiceTurnResponse:
    try:
        sid = uuid.UUID(session_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid session_id UUID"
        ) from exc

    session = db.get(VoiceSession, sid)
    if not session or session.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Voice session not found"
        )

    transcript = (text_override or "").strip()
    if not transcript:
        if not audio:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Either audio file or text_override must be provided",
            )
        audio_bytes = await audio.read()
        if not audio_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded audio file is empty",
            )
        try:
            transcript = await transcribe_audio(
                audio_bytes=audio_bytes,
                filename=audio.filename or "voice.webm",
                language=session.language or current_user.preferred_language or "hi",
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Speech transcription failed: {exc}",
            ) from exc

    if not transcript:
        transcript = ""

    result = await process_voice_turn(
        db=db,
        user=current_user,
        session=session,
        transcript=transcript,
        language_override=language,
    )
    return VoiceTurnResponse(**result)
