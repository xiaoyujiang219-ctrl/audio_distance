import base64
import logging
from pathlib import Path

import httpx

from app.config import settings
from app.utils.proxy import clear_proxy_env
from app.utils.secrets import mask_secret, validate_dashscope_key
from app.utils.storage import save_storage_json

logger = logging.getLogger(__name__)


def _build_data_uri(audio_bytes: bytes, content_type: str) -> str:
    mime = content_type.split(";")[0].strip() or "application/octet-stream"
    encoded = base64.b64encode(audio_bytes).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def extract_transcript(response_data: dict) -> str:
    choices = response_data.get("choices") or []
    if not choices:
        return ""

    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, str):
        return content
    return ""


async def transcribe_audio_file(audio_path: Path, content_type: str) -> dict:
    validate_dashscope_key(settings.dashscope_api_key)

    clear_proxy_env()

    audio_bytes = audio_path.read_bytes()
    data_uri = _build_data_uri(audio_bytes, content_type)

    asr_options: dict[str, object] = {
        "enable_itn": settings.dashscope_asr_enable_itn,
    }
    if settings.dashscope_asr_language.strip():
        asr_options["language"] = settings.dashscope_asr_language.strip()

    payload = {
        "model": settings.dashscope_asr_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_audio",
                        "input_audio": {"data": data_uri},
                    }
                ],
            }
        ],
        "stream": False,
        "asr_options": asr_options,
    }

    headers = {
        "Authorization": f"Bearer {settings.dashscope_api_key}",
        "Content-Type": "application/json",
    }

    logger.info(
        "【ASR】开始识别，文件=%s，大小=%d 字节，Key=%s",
        audio_path.name,
        len(audio_bytes),
        mask_secret(settings.dashscope_api_key),
    )

    async with httpx.AsyncClient(timeout=120.0, trust_env=False) as client:
        response = await client.post(
            settings.dashscope_chat_completions_url,
            headers=headers,
            json=payload,
        )

    if response.status_code != 200:
        if response.status_code == 401:
            raise ValueError(
                "百炼 API Key 鉴权失败 (401)：请确认 backend/.env 中 DASHSCOPE_API_KEY "
                "是百炼控制台（中国内地）的有效 Key，且已开通 Qwen-ASR 服务。"
                f"当前 Key 摘要：{mask_secret(settings.dashscope_api_key)}"
            )
        raise ValueError(
            f"百炼 ASR 请求失败 ({response.status_code}): {response.text}"
        )

    result = response.json()
    transcript = extract_transcript(result)
    logger.info("【ASR】识别完成 → %s", transcript[:80] if transcript else "(空)")
    return result


def save_asr_result(audio_filename: str, asr_response: dict) -> str:
    stem = Path(audio_filename).stem
    return save_storage_json(stem, "asr", asr_response)
