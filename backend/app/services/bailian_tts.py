import base64
import logging
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import settings
from app.utils.proxy import clear_proxy_env
from app.utils.secrets import validate_dashscope_key
from app.utils.storage import save_storage_bytes, save_storage_json

logger = logging.getLogger(__name__)


@dataclass
class TtsResult:
    audio_base64: str
    audio_mime_type: str
    audio_url: str | None
    json_filename: str
    audio_filename: str


def _guess_mime_from_url(url: str) -> str:
    lower = url.lower()
    if lower.endswith(".mp3"):
        return "audio/mpeg"
    if lower.endswith(".ogg"):
        return "audio/ogg"
    return "audio/wav"


async def synthesize_speech(text: str, file_stem: str) -> TtsResult:
    validate_dashscope_key(settings.dashscope_api_key)
    clear_proxy_env()

    payload = {
        "model": settings.dashscope_tts_model,
        "input": {
            "text": text,
            "voice": settings.dashscope_tts_voice,
            "language_type": settings.dashscope_tts_language_type,
        },
    }
    headers = {
        "Authorization": f"Bearer {settings.dashscope_api_key}",
        "Content-Type": "application/json",
    }

    logger.info("【TTS】开始合成，文本长度=%d，模型=%s", len(text), settings.dashscope_tts_model)

    async with httpx.AsyncClient(timeout=120.0, trust_env=False) as client:
        response = await client.post(
            settings.dashscope_tts_url,
            headers=headers,
            json=payload,
        )

    response_data = response.json() if response.content else {}
    archive: dict[str, Any] = {
        "request": {
            "url": settings.dashscope_tts_url,
            "model": settings.dashscope_tts_model,
            "voice": settings.dashscope_tts_voice,
            "language_type": settings.dashscope_tts_language_type,
            "text": text,
        },
        "response_status": response.status_code,
        "response": response_data,
    }

    if response.status_code != 200:
        json_filename = save_storage_json(file_stem, "tts", archive)
        raise ValueError(
            f"百炼 TTS 请求失败 ({response.status_code}): {response.text}，留档={json_filename}"
        )

    output = response_data.get("output") or {}
    audio_info = output.get("audio") or {}
    audio_url = audio_info.get("url") or ""
    audio_data_b64 = audio_info.get("data") or ""

    audio_bytes: bytes | None = None
    audio_mime = "audio/wav"

    if audio_data_b64:
        audio_bytes = base64.b64decode(audio_data_b64)
        logger.info("【TTS】收到 Base64 音频，大小=%d 字节", len(audio_bytes))
    elif audio_url:
        audio_mime = _guess_mime_from_url(audio_url)
        logger.info("【TTS】下载音频 URL → %s", audio_url[:80])
        async with httpx.AsyncClient(timeout=120.0, trust_env=False) as client:
            audio_response = await client.get(audio_url)
        if audio_response.status_code != 200:
            archive["download_error"] = audio_response.text
            json_filename = save_storage_json(file_stem, "tts", archive)
            raise ValueError(f"TTS 音频下载失败 ({audio_response.status_code})")
        audio_bytes = audio_response.content
        archive["downloaded_bytes"] = len(audio_bytes)
    else:
        json_filename = save_storage_json(file_stem, "tts", archive)
        raise ValueError("百炼 TTS 响应中未包含 audio.url 或 audio.data")

    extension = "mp3" if audio_mime == "audio/mpeg" else "wav"
    json_filename = save_storage_json(file_stem, "tts", archive)
    audio_filename = save_storage_bytes(file_stem, "tts", audio_bytes, extension)

    logger.info("【TTS】合成完成，留档=%s，音频=%s", json_filename, audio_filename)

    return TtsResult(
        audio_base64=base64.b64encode(audio_bytes).decode("ascii"),
        audio_mime_type=audio_mime,
        audio_url=audio_url or None,
        json_filename=json_filename,
        audio_filename=audio_filename,
    )
