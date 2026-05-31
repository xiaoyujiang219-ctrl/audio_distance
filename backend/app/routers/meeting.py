import httpx
from fastapi import APIRouter, File, HTTPException, UploadFile

from app.config import settings
from app.logging_setup import get_logger
from app.schemas.meeting import GeocodeResult, MeetingVoiceResponse
from app.services.amap_mcp import resolve_addresses_via_mcp
from app.services.audio_storage import save_audio_file
from app.services.bailian_asr import (
    extract_transcript,
    save_asr_result,
    transcribe_audio_file,
)
from app.services.bailian_tts import synthesize_speech
from app.services.deepseek_compose import compose_reply_from_mcp
from app.services.deepseek_extract import extract_addresses_from_transcript
from app.utils.storage import file_stem

router = APIRouter(prefix="/api/meeting", tags=["meeting"])
logger = get_logger(__name__)


def _to_geocode_result(data: dict) -> GeocodeResult:
    return GeocodeResult(
        lng=data.get("lng"),
        lat=data.get("lat"),
        formatted_address=data.get("formatted_address"),
        via_mcp=data.get("via_mcp"),
    )


@router.post("/voice", response_model=MeetingVoiceResponse)
async def upload_meeting_voice(
    audio: UploadFile = File(..., description="用户录制的音频文件"),
) -> MeetingVoiceResponse:
    if not audio.filename and not audio.content_type:
        raise HTTPException(status_code=400, detail="未收到有效的音频文件")

    logger.info("【请求】收到语音上传 filename=%s", audio.filename)

    try:
        saved = await save_audio_file(audio)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        await audio.close()

    logger.info("【存储】音频已保存 → %s", saved["filename"])
    stem = file_stem(saved["filename"])
    audio_path = settings.storage_path / saved["filename"]
    content_type = saved["content_type"]

    try:
        asr_response = await transcribe_audio_file(audio_path, content_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"百炼 ASR 网络错误: {exc}") from exc

    asr_filename = save_asr_result(saved["filename"], asr_response)
    transcript = extract_transcript(asr_response)

    if not transcript.strip():
        raise HTTPException(status_code=400, detail="未识别到有效语音内容")

    try:
        addresses, _, deepseek_filename = await extract_addresses_from_transcript(
            transcript, stem
        )
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"DeepSeek 网络错误: {exc}") from exc

    try:
        geocode_a, geocode_b, distance_result, mcp_filenames = await resolve_addresses_via_mcp(
            addresses, stem
        )
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    try:
        reply_text, _, compose_filename = await compose_reply_from_mcp(
            transcript,
            addresses,
            geocode_a,
            geocode_b,
            distance_result,
            stem,
        )
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"DeepSeek 整合网络错误: {exc}") from exc

    try:
        tts_result = await synthesize_speech(reply_text, stem)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"百炼 TTS 网络错误: {exc}") from exc

    logger.info("【完成】全流程处理完毕 request_stem=%s", stem)

    return MeetingVoiceResponse(
        transcript=transcript,
        reply_text=reply_text,
        address_a=addresses.address_a,
        address_b=addresses.address_b,
        geocode_a=_to_geocode_result(geocode_a),
        geocode_b=_to_geocode_result(geocode_b),
        audio_base64=tts_result.audio_base64,
        audio_url=tts_result.audio_url,
        audio_mime_type=tts_result.audio_mime_type,
        saved_file=saved["filename"],
        saved_asr_file=asr_filename,
        saved_deepseek_file=deepseek_filename,
        saved_deepseek_compose_file=compose_filename,
        saved_mcp_files=mcp_filenames,
        saved_tts_file=tts_result.json_filename,
        saved_tts_audio_file=tts_result.audio_filename,
    )
