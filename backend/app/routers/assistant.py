from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from app.auth import get_current_user
from app.models import User
from app.services.sarvam_assistant_service import (
    handle_assistant_turn,
    sarvam_stt_transcribe,
    sarvam_tts_base64,
)


router = APIRouter(prefix="/assistant", tags=["Sarvam AI Assistant"])


class AssistantChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str | None = None
    language: str = "en"
    include_tts: bool = True


class AssistantTTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    language: str = "en"


class AssistantResponse(BaseModel):
    session_id: str
    transcript: str | None = None
    reply_text: str
    tts_generated: bool
    audio_base64: str | None = None
    audio_mime: str = "audio/mpeg"
    payment_simulation: dict[str, Any] | None = None


@router.post("/chat", response_model=AssistantResponse)
async def assistant_chat(
    payload: AssistantChatRequest,
    current_user: Annotated[User, Depends(get_current_user)],
) -> AssistantResponse:
    res = await handle_assistant_turn(
        user_id=current_user.id,
        message=payload.message,
        session_id=payload.session_id,
        language=payload.language,
        include_tts=payload.include_tts,
    )
    return AssistantResponse(**res)


@router.post("/voice", response_model=AssistantResponse)
async def assistant_voice_turn(
    current_user: Annotated[User, Depends(get_current_user)],
    audio: UploadFile = File(...),
    session_id: str | None = Form(default=None),
    language: str = Form(default="en"),
) -> AssistantResponse:
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded audio is empty"
        )
    try:
        transcript = await sarvam_stt_transcribe(
            audio_bytes=audio_bytes,
            filename=audio.filename or "voice.webm",
            language=language,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Sarvam STT failed: {exc}",
        ) from exc

    res = await handle_assistant_turn(
        user_id=current_user.id,
        message=transcript,
        session_id=session_id,
        language=language,
        include_tts=True,
    )
    return AssistantResponse(transcript=transcript, **res)


@router.post("/tts")
async def assistant_tts(
    payload: AssistantTTSRequest,
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    audio_b64 = await sarvam_tts_base64(payload.text, payload.language)
    return {
        "text": payload.text,
        "language": payload.language,
        "audio_base64": audio_b64,
        "audio_mime": "audio/mpeg",
    }


@router.post("/stt")
async def assistant_stt(
    current_user: Annotated[User, Depends(get_current_user)],
    audio: UploadFile = File(...),
    language: str = Form(default="en"),
) -> dict:
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded audio is empty"
        )
    transcript = await sarvam_stt_transcribe(
        audio_bytes=audio_bytes,
        filename=audio.filename or "voice.webm",
        language=language,
    )
    return {"transcript": transcript, "language": language}
