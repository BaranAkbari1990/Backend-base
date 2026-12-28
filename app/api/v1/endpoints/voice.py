from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Query, UploadFile

from app.api.deps import CurrentUser, GroqDep
from app.core.config import settings
from app.core.exceptions import PayloadTooLargeError, UnprocessableError
from app.schemas.common import ErrorDetail
from app.schemas.voice import TranscriptionRead

router = APIRouter(prefix="/voice", tags=["voice"])

# The audio formats Whisper accepts
AUDIO_EXTENSIONS = {".flac", ".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".ogg", ".opus", ".wav", ".webm"}


async def read_audio(file: UploadFile) -> bytes:
    """Checks the upload and returns its bytes: a known audio type, not empty, not too big."""
    if Path(file.filename or "").suffix.lower() not in AUDIO_EXTENSIONS:
        raise UnprocessableError(
            "This is not a supported audio file",
            details=[ErrorDetail(field="file", issue=f"use one of: {', '.join(sorted(AUDIO_EXTENSIONS))}")],
        )
    limit = settings.VOICE_MAX_UPLOAD_MB * 1024 * 1024
    audio = await file.read(limit + 1)  # read one byte more than allowed, to notice a file that is too big
    if len(audio) > limit:
        raise PayloadTooLargeError(f"The audio file is bigger than {settings.VOICE_MAX_UPLOAD_MB} MB")
    if not audio:
        raise UnprocessableError("The audio file is empty", details=[ErrorDetail(field="file", issue="empty file")])
    return audio


@router.post("/transcribe", response_model=TranscriptionRead, summary="Speech to text")
async def transcribe(
    file: UploadFile,
    groq: GroqDep,
    current_user: CurrentUser,  # login required: every call uses our (free, limited) Groq quota
    language: Annotated[str | None, Query(pattern=r"^[a-z]{2}$", description='e.g. "fa" or "en"; optional')] = None,
) -> TranscriptionRead:
    """Upload an audio file (mp3, m4a, wav, webm, ...) and get back what was said, as text."""
    audio = await read_audio(file)
    return TranscriptionRead(text=await groq.transcribe(audio, file.filename or "audio", language))
