"""FastAPI endpoints for Day 14 Lecture Voice Generation & Range-capable Audio Streaming."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.api.dependencies import (
    enforce_request_ownership,
    get_audio_service,
    limit_generation_requests,
)
from app.models.audio import (
    AudioCapabilitiesResponse,
    AudioGenerationJobStatus,
    LectureAudioDeleteResponse,
    LectureAudioGenerateRequest,
    LectureAudioManifestResponse,
    SegmentAudioGenerateRequest,
    SegmentAudioMetadata,
)
from app.providers.tts_base import NarrationStyle
from app.services.audio_service import AudioService

router = APIRouter(tags=["audio"], dependencies=[Depends(enforce_request_ownership)])

_RANGE_HEADER_RE = re.compile(r"^bytes=(\d*)-(\d*)$")


def _iter_file_range(path: Path, start: int, end: int, chunk_size: int = 65536) -> Iterator[bytes]:
    remaining = end - start + 1
    with path.open("rb") as fh:
        fh.seek(start)
        while remaining > 0:
            chunk = fh.read(min(chunk_size, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


@router.get("/audio/capabilities", response_model=AudioCapabilitiesResponse)
async def get_audio_capabilities(
    audio_service: AudioService = Depends(get_audio_service),
) -> AudioCapabilitiesResponse:
    """Return active TTS capabilities, supported formats, and curated voices."""
    return audio_service.get_capabilities()


@router.post(
    "/lectures/{lecture_id}/segments/{segment_id}/audio/generate",
    response_model=SegmentAudioMetadata,
    dependencies=[Depends(limit_generation_requests)],
)
async def generate_segment_audio(
    lecture_id: str,
    segment_id: str,
    payload: SegmentAudioGenerateRequest | None = None,
    audio_service: AudioService = Depends(get_audio_service),
) -> SegmentAudioMetadata:
    """Generate or fetch cached spoken narration audio for a single lecture segment."""
    req = payload or SegmentAudioGenerateRequest()
    return await audio_service.generate_segment_audio(
        lecture_id=lecture_id,
        segment_id=segment_id,
        request=req,
    )


@router.post(
    "/lectures/{lecture_id}/audio/generate",
    response_model=AudioGenerationJobStatus,
    dependencies=[Depends(limit_generation_requests)],
)
async def generate_lecture_audio(
    lecture_id: str,
    payload: LectureAudioGenerateRequest | None = None,
    wait: bool = Query(default=False, description="Await completion synchronously when true."),
    audio_service: AudioService = Depends(get_audio_service),
) -> AudioGenerationJobStatus:
    """Generate spoken audio sequentially across all segments of a lecture."""
    req = payload or LectureAudioGenerateRequest()
    return await audio_service.start_lecture_audio_generation(
        lecture_id=lecture_id,
        request=req,
        wait=wait,
    )


@router.get("/audio/jobs/{job_id}", response_model=AudioGenerationJobStatus)
async def get_audio_job_status(
    job_id: str,
    audio_service: AudioService = Depends(get_audio_service),
) -> AudioGenerationJobStatus:
    """Poll persistent progress of a whole-lecture audio generation job."""
    return audio_service.get_job_status(job_id)


@router.get("/lectures/{lecture_id}/audio", response_model=LectureAudioManifestResponse)
async def get_lecture_audio_manifest(
    lecture_id: str,
    voice: str | None = Query(default=None),
    style: NarrationStyle | None = Query(default=None),
    speaking_rate: float | None = Query(default=None, ge=0.5, le=2.0),
    audio_service: AudioService = Depends(get_audio_service),
) -> LectureAudioManifestResponse:
    """Return cached audio availability manifest and latest batch job for a lecture."""
    return audio_service.get_lecture_audio_manifest(
        lecture_id=lecture_id,
        voice=voice,
        style=style,
        speaking_rate=speaking_rate,
    )


@router.get(
    "/lectures/{lecture_id}/segments/{segment_id}/audio",
    response_model=list[SegmentAudioMetadata],
)
async def get_segment_audio_assets(
    lecture_id: str,
    segment_id: str,
    audio_service: AudioService = Depends(get_audio_service),
) -> list[SegmentAudioMetadata]:
    """List valid cached audio assets associated with one lecture segment."""
    return audio_service.get_segment_audio_list(lecture_id=lecture_id, segment_id=segment_id)


@router.get("/audio/{audio_id}/stream")
async def stream_audio_asset(
    audio_id: str,
    range_header: str | None = Header(default=None, alias="Range"),
    audio_service: AudioService = Depends(get_audio_service),
) -> StreamingResponse:
    """Stream synthesized segment audio with proper MIME headers and HTTP byte-range support."""
    meta, file_path = audio_service.resolve_stream_target(audio_id)
    file_size = file_path.stat().st_size

    base_headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "private, max-age=3600",
        "Content-Disposition": f'inline; filename="{meta.segment_id}_{meta.part}.{meta.audio_format}"',
    }

    if range_header:
        match = _RANGE_HEADER_RE.fullmatch(range_header.strip())
        if match is None:
            raise HTTPException(
                status_code=416,
                detail="Invalid byte range header.",
                headers={"Content-Range": f"bytes */{file_size}"},
            )
        start_raw, end_raw = match.groups()
        if not start_raw and not end_raw:
            raise HTTPException(
                status_code=416,
                detail="Empty byte range header.",
                headers={"Content-Range": f"bytes */{file_size}"},
            )
        if not start_raw:
            suffix_len = int(end_raw)
            start = max(0, file_size - suffix_len)
            end = file_size - 1
        else:
            start = int(start_raw)
            end = int(end_raw) if end_raw else file_size - 1

        if start >= file_size or end < start:
            raise HTTPException(
                status_code=416,
                detail="Requested byte range is outside audio file bounds.",
                headers={"Content-Range": f"bytes */{file_size}"},
            )
        end = min(end, file_size - 1)
        content_length = end - start + 1
        return StreamingResponse(
            _iter_file_range(file_path, start, end),
            status_code=206,
            media_type=meta.mime_type,
            headers={
                **base_headers,
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Content-Length": str(content_length),
            },
        )

    return StreamingResponse(
        _iter_file_range(file_path, 0, file_size - 1),
        status_code=200,
        media_type=meta.mime_type,
        headers={
            **base_headers,
            "Content-Length": str(file_size),
        },
    )


@router.delete("/lectures/{lecture_id}/audio", response_model=LectureAudioDeleteResponse)
async def delete_lecture_audio(
    lecture_id: str,
    audio_service: AudioService = Depends(get_audio_service),
) -> LectureAudioDeleteResponse:
    """Safely delete cached audio records and files for a single lecture."""
    return audio_service.delete_lecture_audio(lecture_id)
