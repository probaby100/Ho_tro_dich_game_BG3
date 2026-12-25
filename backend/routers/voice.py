"""FastAPI endpoints for real-time read-only BG3 NPC & Party Banter voice audio streaming."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from backend.core.voice_streamer import GLOBAL_VOICE_STREAMER

router = APIRouter(prefix="/api/voice", tags=["voice"])


@router.get("/status")
def get_voice_status():
    return GLOBAL_VOICE_STREAMER.get_status()


@router.get("/line/{handle}")
def stream_voice_line(
    handle: str,
    speaker_uuid: str = Query(""),
    gender_slot: int = Query(-1),
):
    res = GLOBAL_VOICE_STREAMER.get_audio_for_handle(
        handle=handle,
        speaker_uuid=speaker_uuid,
        gender_slot=gender_slot,
    )
    if not res:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy tệp âm thanh cho handle {handle}")
    media_type, audio_bytes = res
    return Response(
        content=audio_bytes,
        media_type=media_type,
        headers={
            "Cache-Control": "public, max-age=3600",
            "Accept-Ranges": "bytes",
            "Content-Length": str(len(audio_bytes)),
        },
    )
