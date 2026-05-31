import json
import logging
from typing import Any

import httpx

from app.config import settings
from app.services.deepseek_extract import ExtractedAddresses
from app.utils.proxy import clear_proxy_env
from app.utils.storage import save_storage_json

logger = logging.getLogger(__name__)

COMPOSE_SYSTEM_PROMPT = """你是见面地点推荐助手。根据用户语音、提取的两个地址以及高德地图返回的地理信息，生成一段简洁、自然的中文口语回复。

要求：
1. 先确认双方位置（用标准地址表述）
2. 说明两地直线距离（若有）
3. 给出 1 个具体的见面地点建议（取两地中间区域知名地标或商圈）
4. 语气友好，适合语音播报，控制在 80~150 字
5. 只输出回复正文，不要 JSON、不要 markdown、不要列表符号"""


def _extract_distance_meters(distance_result: dict | None) -> str | None:
    if not distance_result:
        return None
    results = distance_result.get("results")
    if not isinstance(results, list):
        nested = distance_result.get("result") or {}
        results = nested.get("results")
    if isinstance(results, list) and results:
        dist = results[0].get("distance") or results[0].get("distance_value")
        if dist is not None:
            return str(dist)
    return None


def _build_compose_context(
    transcript: str,
    addresses: ExtractedAddresses,
    geocode_a: dict,
    geocode_b: dict,
    distance_result: dict | None,
) -> str:
    context = {
        "transcript": transcript,
        "address_a": addresses.address_a,
        "address_b": addresses.address_b,
        "city": addresses.city,
        "geocode_a": {
            "formatted_address": geocode_a.get("formatted_address"),
            "lng": geocode_a.get("lng"),
            "lat": geocode_a.get("lat"),
        },
        "geocode_b": {
            "formatted_address": geocode_b.get("formatted_address"),
            "lng": geocode_b.get("lng"),
            "lat": geocode_b.get("lat"),
        },
        "distance_meters": _extract_distance_meters(distance_result),
        "mcp_distance_raw": distance_result,
    }
    return json.dumps(context, ensure_ascii=False, indent=2)


def _extract_reply_content(response_data: dict) -> str:
    choices = response_data.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content")
    return content.strip() if isinstance(content, str) else ""


async def compose_reply_from_mcp(
    transcript: str,
    addresses: ExtractedAddresses,
    geocode_a: dict,
    geocode_b: dict,
    distance_result: dict | None,
    file_stem: str,
) -> tuple[str, dict, str]:
    if not settings.deepseek_api_key:
        raise ValueError("未配置 DEEPSEEK_API_KEY，请在 backend/.env 中设置")

    clear_proxy_env()

    context_text = _build_compose_context(
        transcript, addresses, geocode_a, geocode_b, distance_result
    )
    payload = {
        "model": settings.deepseek_model,
        "messages": [
            {"role": "system", "content": COMPOSE_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"请根据以下信息生成见面推荐回复：\n{context_text}",
            },
        ],
        "temperature": 0.7,
        "stream": False,
        "thinking": {"type": "disabled"},
    }
    headers = {
        "Authorization": f"Bearer {settings.deepseek_api_key}",
        "Content-Type": "application/json",
    }

    logger.info("【DeepSeek】开始整合 MCP 结果生成回复")

    async with httpx.AsyncClient(timeout=60.0, trust_env=False) as client:
        response = await client.post(
            settings.deepseek_chat_completions_url,
            headers=headers,
            json=payload,
        )

    response_data = response.json() if response.content else {}
    archive: dict[str, Any] = {
        "stage": "compose",
        "request": {
            "url": settings.deepseek_chat_completions_url,
            "model": settings.deepseek_model,
            "context": json.loads(context_text),
        },
        "response_status": response.status_code,
        "response": response_data,
    }

    if response.status_code != 200:
        filename = save_storage_json(file_stem, "deepseek_compose", archive)
        raise ValueError(
            f"DeepSeek 整合回复失败 ({response.status_code}): {response.text}"
        )

    reply_text = _extract_reply_content(response_data)
    if not reply_text:
        archive["parse_error"] = "模型返回空内容"
        filename = save_storage_json(file_stem, "deepseek_compose", archive)
        raise ValueError("DeepSeek 整合回复为空")

    archive["reply_text"] = reply_text
    filename = save_storage_json(file_stem, "deepseek_compose", archive)
    logger.info("【DeepSeek】整合完成 → %s", reply_text[:80])
    return reply_text, response_data, filename
