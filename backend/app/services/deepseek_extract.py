import json
import logging
from dataclasses import dataclass

import httpx

from app.config import settings
from app.utils.proxy import clear_proxy_env
from app.utils.storage import save_storage_json

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是地址提取助手。从用户语音转写文本中提取两个见面地点地址。

规则：
1. address_a 是说话者（「我」）所在位置
2. address_b 是对方（「朋友」「他/她」等）所在位置
3. city 是推断出的城市名（如北京、上海），不确定时留空字符串
4. 只输出 JSON，不要输出其他文字

输出格式：
{"address_a": "...", "address_b": "...", "city": "..."}"""


@dataclass
class ExtractedAddresses:
    address_a: str
    address_b: str
    city: str


def _parse_addresses(content: str) -> ExtractedAddresses:
    data = json.loads(content)
    address_a = str(data.get("address_a", "")).strip()
    address_b = str(data.get("address_b", "")).strip()
    city = str(data.get("city", "")).strip() or settings.deepseek_default_city
    if not address_a or not address_b:
        raise ValueError(f"DeepSeek 未能提取到两个有效地址: {content}")
    return ExtractedAddresses(address_a=address_a, address_b=address_b, city=city)


async def extract_addresses_from_transcript(
    transcript: str,
    file_stem: str,
) -> tuple[ExtractedAddresses, dict, str]:
    if not settings.deepseek_api_key:
        raise ValueError("未配置 DEEPSEEK_API_KEY，请在 backend/.env 中设置")

    clear_proxy_env()

    payload = {
        "model": settings.deepseek_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": transcript},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.1,
        "stream": False,
        "thinking": {"type": "disabled"},
    }
    headers = {
        "Authorization": f"Bearer {settings.deepseek_api_key}",
        "Content-Type": "application/json",
    }

    logger.info("【DeepSeek】开始提取地址，文本=%s", transcript[:80])

    async with httpx.AsyncClient(timeout=60.0, trust_env=False) as client:
        response = await client.post(
            settings.deepseek_chat_completions_url,
            headers=headers,
            json=payload,
        )

    response_data = response.json() if response.content else {}
    archive = {
        "request": {
            "url": settings.deepseek_chat_completions_url,
            "model": settings.deepseek_model,
            "transcript": transcript,
            "payload_preview": {**payload, "messages": "[redacted structure]"},
        },
        "response_status": response.status_code,
        "response": response_data,
    }

    if response.status_code != 200:
        filename = save_storage_json(file_stem, "deepseek", archive)
        raise ValueError(
            f"DeepSeek 请求失败 ({response.status_code}): {response.text}"
        )

    content = ""
    choices = response_data.get("choices") or []
    if choices:
        message = choices[0].get("message") or {}
        content = message.get("content") or ""

    try:
        addresses = _parse_addresses(content)
    except (json.JSONDecodeError, ValueError) as exc:
        archive["parse_error"] = str(exc)
        archive["raw_content"] = content
        filename = save_storage_json(file_stem, "deepseek", archive)
        raise ValueError(f"DeepSeek 地址解析失败: {exc}") from exc

    archive["parsed"] = {
        "address_a": addresses.address_a,
        "address_b": addresses.address_b,
        "city": addresses.city,
    }
    filename = save_storage_json(file_stem, "deepseek", archive)

    logger.info(
        "【DeepSeek】提取完成 → A=%s | B=%s | 城市=%s",
        addresses.address_a,
        addresses.address_b,
        addresses.city,
    )
    return addresses, response_data, filename
