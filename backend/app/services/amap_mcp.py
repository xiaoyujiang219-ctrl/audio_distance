import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.config import settings
from app.services.deepseek_extract import ExtractedAddresses
from app.utils.proxy import clear_proxy_env
from app.utils.storage import save_mcp_json

logger = logging.getLogger(__name__)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _mask_mcp_url(url: str) -> str:
    parsed = urlparse(url)
    query = parse_qs(parsed.query, keep_blank_values=True)
    if "key" in query:
        query["key"] = ["***"]
    masked_query = urlencode(query, doseq=True)
    return urlunparse(parsed._replace(query=masked_query))


def _to_jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, dict):
        return {str(k): _to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_jsonable(item) for item in value]
    return str(value)


class McpArchiveWriter:
    """每次 MCP 通信单独落盘为 {stem}_MCP01.json、MCP02.json ..."""

    def __init__(self, file_stem: str, request_id: str, mcp_url_masked: str) -> None:
        self.file_stem = file_stem
        self.request_id = request_id
        self.mcp_url_masked = mcp_url_masked
        self._index = 0
        self.saved_files: list[str] = []

    def save_step(
        self,
        step_name: str,
        *,
        request: Any = None,
        response: Any = None,
        success: bool = True,
        error: str | None = None,
        extra: dict | None = None,
    ) -> str:
        self._index += 1
        payload: dict[str, Any] = {
            "request_id": self.request_id,
            "step_index": self._index,
            "step_name": step_name,
            "mcp_url_masked": self.mcp_url_masked,
            "timestamp": _utc_now(),
            "success": success,
            "error": error,
            "request": _to_jsonable(request),
            "response": _to_jsonable(response),
        }
        if extra:
            payload["extra"] = _to_jsonable(extra)

        filename = save_mcp_json(self.file_stem, self._index, payload)
        self.saved_files.append(filename)
        logger.info("【高德MCP】留档 %s → step=%s success=%s", filename, step_name, success)
        return filename


def _serialize_tool_result(result: Any) -> dict:
    content_items = []
    for item in result.content or []:
        if hasattr(item, "text"):
            content_items.append({"type": getattr(item, "type", "text"), "text": item.text})
        else:
            content_items.append(str(item))
    return {
        "isError": getattr(result, "isError", False),
        "content": content_items,
    }


def _parse_location_string(location: str) -> tuple[float, float] | None:
    if not location or "," not in location:
        return None
    parts = location.split(",", 1)
    try:
        return float(parts[0].strip()), float(parts[1].strip())
    except ValueError:
        return None


def _normalize_geo_payload(data: dict, via_mcp: bool, fallback_reason: str | None = None) -> dict | None:
    if "results" in data:
        results = data.get("results") or []
        if results:
            item = results[0]
            coords = _parse_location_string(str(item.get("location", "")))
            if coords:
                return {
                    "lng": coords[0],
                    "lat": coords[1],
                    "formatted_address": item.get("formatted_address") or item.get("address", ""),
                    "level": item.get("level", ""),
                    "via_mcp": via_mcp,
                    "fallback_reason": fallback_reason,
                    "raw": data,
                }

    if data.get("status") == "1":
        geocodes = data.get("geocodes") or []
        if geocodes:
            item = geocodes[0]
            coords = _parse_location_string(str(item.get("location", "")))
            if coords:
                return {
                    "lng": coords[0],
                    "lat": coords[1],
                    "formatted_address": item.get("formatted_address", ""),
                    "level": item.get("level", ""),
                    "via_mcp": via_mcp,
                    "fallback_reason": fallback_reason,
                    "raw": data,
                }

    return None


def _extract_json_from_tool_result(result: Any) -> dict:
    serialized = _serialize_tool_result(result)
    for item in serialized.get("content", []):
        if isinstance(item, dict) and item.get("text"):
            try:
                parsed = json.loads(item["text"])
                return parsed if isinstance(parsed, dict) else {"parsed": parsed}
            except json.JSONDecodeError:
                continue
    return {"_serialized": serialized}


async def _geocode_http_fallback(
    archive: McpArchiveWriter,
    address: str,
    city: str,
    label: str,
) -> dict:
    key = settings.amap_rest_geocode_key
    if not key:
        raise ValueError("MCP 地理编码失败且未配置 REST 回退 Key")

    clear_proxy_env()
    params = {"address": address, "city": city}
    async with httpx.AsyncClient(timeout=30.0, trust_env=False) as client:
        response = await client.get(
            "https://restapi.amap.com/v3/geocode/geo",
            params={**params, "key": key},
        )
    data = response.json()
    archive.save_step(
        f"rest_geocode_{label}",
        request={"url": "https://restapi.amap.com/v3/geocode/geo", "params": params},
        response=data,
        success=response.status_code == 200,
        extra={"via_mcp": False, "label": label},
    )
    normalized = _normalize_geo_payload(data, via_mcp=False, fallback_reason="mcp_call_failed")
    if not normalized:
        raise ValueError(f"REST 地理编码解析失败，顶层键={list(data.keys())}")
    return normalized


async def _geocode_address(
    session: ClientSession,
    archive: McpArchiveWriter,
    address: str,
    city: str,
    label: str,
) -> dict:
    arguments = {"address": address, "city": city}

    try:
        result = await session.call_tool("maps_geo", arguments=arguments)
        raw_data = _extract_json_from_tool_result(result)
        serialized = _serialize_tool_result(result)
        archive.save_step(
            f"call_tool_maps_geo_{label}",
            request={"tool": "maps_geo", "arguments": arguments},
            response={"parsed": raw_data, "raw_mcp": serialized},
            success=True,
        )
        normalized = _normalize_geo_payload(raw_data, via_mcp=True)
        if normalized:
            logger.info(
                "【高德MCP】地理编码成功 [%s] %s → %s",
                label,
                address,
                normalized["formatted_address"],
            )
            return normalized
        error = f"解析失败，顶层键={list(raw_data.keys()) if isinstance(raw_data, dict) else 'unknown'}"
        archive.save_step(
            f"call_tool_maps_geo_{label}_parse_error",
            request={"tool": "maps_geo", "arguments": arguments},
            response=raw_data,
            success=False,
            error=error,
        )
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        archive.save_step(
            f"call_tool_maps_geo_{label}",
            request={"tool": "maps_geo", "arguments": arguments},
            response=None,
            success=False,
            error=error,
        )

    if settings.amap_http_geocode_fallback:
        logger.warning("【高德MCP】[%s] MCP 失败，尝试 REST 回退", label)
        return await _geocode_http_fallback(archive, address, city, label)

    raise ValueError(f"地理编码失败 [{label}] {address}: {error}")


async def _calculate_distance(
    session: ClientSession,
    archive: McpArchiveWriter,
    origin: str,
    destination: str,
) -> dict | None:
    arguments = {
        "origins": origin,
        "destination": destination,
        "type": settings.amap_mcp_distance_type,
    }

    try:
        result = await session.call_tool("maps_distance", arguments=arguments)
        raw_data = _extract_json_from_tool_result(result)
        serialized = _serialize_tool_result(result)
        archive.save_step(
            "call_tool_maps_distance",
            request={"tool": "maps_distance", "arguments": arguments},
            response={"parsed": raw_data, "raw_mcp": serialized},
            success=True,
        )
        logger.info("【高德MCP】距离计算完成 origins=%s destination=%s", origin, destination)
        return raw_data
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        archive.save_step(
            "call_tool_maps_distance",
            request={"tool": "maps_distance", "arguments": arguments},
            response=None,
            success=False,
            error=error,
        )
        logger.warning("【高德MCP】距离计算失败: %s", exc)
        return None


async def resolve_addresses_via_mcp(
    addresses: ExtractedAddresses,
    file_stem: str,
) -> tuple[dict, dict, dict | None, list[str]]:
    if not settings.amap_mcp_enabled:
        raise ValueError("高德 MCP 未启用，请在 .env 中设置 AMAP_MCP_ENABLED=true")

    mcp_url = settings.resolved_amap_mcp_url
    if not mcp_url:
        raise ValueError("未配置 AMAP_MCP_URL 或 AMAP_MAPS_API_KEY")

    city = addresses.city or settings.amap_geocode_default_city
    request_id = uuid.uuid4().hex
    mcp_url_masked = _mask_mcp_url(mcp_url)
    archive = McpArchiveWriter(file_stem, request_id, mcp_url_masked)

    clear_proxy_env()
    logger.info(
        "【高德MCP】连接远端 Server host=%s，地址A=%s，地址B=%s",
        settings.amap_mcp_url_host,
        addresses.address_a,
        addresses.address_b,
    )

    geocode_a: dict | None = None
    geocode_b: dict | None = None
    distance_result: dict | None = None

    try:
        async with streamable_http_client(mcp_url) as streams:
            read_stream, write_stream, *_ = streams
            archive.save_step(
                "connect",
                request={"mcp_url_host": settings.amap_mcp_url_host},
                response={"status": "stream_opened"},
                success=True,
            )

            async with ClientSession(read_stream, write_stream) as session:
                try:
                    init_result = await session.initialize()
                    archive.save_step(
                        "initialize",
                        request={"method": "initialize"},
                        response=init_result,
                        success=True,
                    )
                    logger.info("【高德MCP】initialize 成功")
                except Exception as exc:
                    archive.save_step(
                        "initialize",
                        request={"method": "initialize"},
                        response=None,
                        success=False,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                    raise

                try:
                    tools_response = await session.list_tools()
                    tool_names = [tool.name for tool in tools_response.tools]
                    archive.save_step(
                        "list_tools",
                        request={"method": "tools/list"},
                        response={
                            "tools": [
                                {"name": t.name, "description": t.description}
                                for t in tools_response.tools
                            ]
                        },
                        success=True,
                        extra={"tool_names": tool_names},
                    )
                    logger.info("【高德MCP】list_tools 成功，工具=%s", tool_names)
                except Exception as exc:
                    archive.save_step(
                        "list_tools",
                        request={"method": "tools/list"},
                        response=None,
                        success=False,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                    raise

                if "maps_geo" not in tool_names:
                    raise ValueError(f"远端 MCP 未提供 maps_geo，可用工具={tool_names}")

                geocode_a = await _geocode_address(
                    session, archive, addresses.address_a, city, "address_a"
                )
                geocode_b = await _geocode_address(
                    session, archive, addresses.address_b, city, "address_b"
                )

                if geocode_a and geocode_b and "maps_distance" in tool_names:
                    origin = f"{geocode_a['lng']},{geocode_a['lat']}"
                    destination = f"{geocode_b['lng']},{geocode_b['lat']}"
                    distance_result = await _calculate_distance(
                        session, archive, origin, destination
                    )

    except Exception as exc:
        archive.save_step(
            "pipeline_error",
            request={"addresses": _to_jsonable(addresses)},
            response=None,
            success=False,
            error=f"{type(exc).__name__}: {exc}",
        )
        logger.error("【高德MCP】调用失败: %s", exc)
        raise ValueError(f"高德 MCP 调用失败: {exc}") from exc

    archive.save_step(
        "pipeline_summary",
        request={
            "address_a": addresses.address_a,
            "address_b": addresses.address_b,
            "city": city,
        },
        response={
            "geocode_a": geocode_a,
            "geocode_b": geocode_b,
            "distance_result": distance_result,
        },
        success=True,
        extra={"saved_mcp_files": archive.saved_files},
    )
    logger.info("【高德MCP】全流程完成，MCP 留档=%s", archive.saved_files)

    return geocode_a or {}, geocode_b or {}, distance_result, archive.saved_files
