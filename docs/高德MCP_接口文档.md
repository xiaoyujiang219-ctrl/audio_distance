# 高德 MCP 服务接口文档

> 参考：[高德 MCP Server 概述](https://lbs.amap.com/api/mcp-server) · [快速接入](https://lbs.amap.com/api/mcp-server/gettingstarted)

## 1. 概述

本项目通过 **本地 MCP Client** 连接 **远端 Streamable HTTP MCP Server**（高德官方），完成地址地理编码与距离计算。

```
后端 FastAPI
    ↓
MCP Client (Python mcp SDK)
    ↓ Streamable HTTP
远端 MCP Server: https://mcp.amap.com/mcp?key=<KEY>
    ↓
maps_geo / maps_distance 等工具
```

## 2. 连接规范

### 2.1 MCP Server URL

| 方式 | URL |
|------|-----|
| 完整 URL（优先） | `AMAP_MCP_URL=https://mcp.amap.com/mcp?key=xxx` |
| Key 拼接 | `https://mcp.amap.com/mcp?key={AMAP_MAPS_API_KEY}` |

### 2.2 Python Client 写法

```python
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

async with streamable_http_client(url) as streams:
    read_stream, write_stream, *_ = streams  # 必须用 *_ 解包
    async with ClientSession(read_stream, write_stream) as session:
        await session.initialize()
        tools = await session.list_tools()
        result = await session.call_tool(
            "maps_geo",
            arguments={"address": "国贸", "city": "北京"},
        )
```

**强制流程**：`initialize()` → `list_tools()` → `call_tool()`，不可跳过 `list_tools()` 假设工具存在。

## 3. 本项目使用的工具

| 工具名 | 用途 | 本项目参数 |
|--------|------|------------|
| `maps_geo` | 地址 → 经纬度 | `address`, `city` |
| `maps_distance` | 两点距离 | `origins`, `destination`, `type` |

`maps_distance.type` 取值：

| 值 | 含义 |
|----|------|
| `0` | 直线距离（默认） |
| `1` | 驾车距离 |
| `3` | 步行距离 |

> 实际可用工具以 `list_tools()` 返回为准。

### 3.1 maps_geo

```json
{
  "address": "国贸",
  "city": "北京"
}
```

**返回体兼容两种形态**：

- MCP 形态：顶层 `results[]`，元素含 `location`（`"lng,lat"`）
- REST 形态：`status` + `geocodes[]`

### 3.2 maps_distance

```json
{
  "origins": "116.46,39.91",
  "destination": "116.48,39.99",
  "type": "0"
}
```

## 4. REST 回退（可选）

MCP 失败且 `AMAP_HTTP_GEOCODE_FALLBACK=true` 时，回退 Web 服务：

```http
GET https://restapi.amap.com/v3/geocode/geo?key=<AMAP_WEB_SERVICE_KEY>&address=<address>&city=<city>
```

回退结果必须标记 `via_mcp: false` 和 `fallback_reason`。

## 5. 后端配置（`.env`）

```env
AMAP_MCP_ENABLED=true
AMAP_MCP_URL=
AMAP_MAPS_API_KEY=your-amap-key
AMAP_WEB_SERVICE_KEY=your-web-service-key
AMAP_MCP_DISTANCE_TYPE=0
AMAP_HTTP_GEOCODE_FALLBACK=true
AMAP_GEOCODE_DEFAULT_CITY=北京
```

| 变量 | 说明 |
|------|------|
| `AMAP_MCP_ENABLED` | 是否启用 MCP |
| `AMAP_MCP_URL` | 完整 MCP URL，优先于 Key 拼接 |
| `AMAP_MAPS_API_KEY` | 用于拼接 MCP URL |
| `AMAP_WEB_SERVICE_KEY` | REST 回退 Key |
| `AMAP_GEOCODE_DEFAULT_CITY` | 短地名默认城市 |

## 6. MCP 调用链留档（Storage）

每次 MCP 通信单独落盘，命名规则：

```
Storage/{stem}_MCP01.json   # 建连
Storage/{stem}_MCP02.json   # initialize
Storage/{stem}_MCP03.json   # list_tools
Storage/{stem}_MCP04.json   # call_tool maps_geo (address_a)
Storage/{stem}_MCP05.json   # call_tool maps_geo (address_b)
Storage/{stem}_MCP06.json   # call_tool maps_distance
Storage/{stem}_MCPxx.json   # pipeline_summary（汇总）
```

文件名含 `MCP` + 两位序号，便于在 Storage 中快速识别 MCP 通信 JSON。

单文件结构示例：

```json
{
  "request_id": "uuid",
  "step_index": 4,
  "step_name": "call_tool_maps_geo_address_a",
  "mcp_url_masked": "https://mcp.amap.com/mcp?key=***",
  "timestamp": "2026-05-31T12:00:00+00:00",
  "success": true,
  "error": null,
  "request": {"tool": "maps_geo", "arguments": {"address": "国贸", "city": "北京"}},
  "response": {"parsed": {}, "raw_mcp": {}}
}
```

**要求**：

- 从 `list_tools()` 开始记录
- 每次 `call_tool` 记录工具名、参数、成功状态、返回摘要
- 日志和留档中 **禁止** 写入完整 Key（仅 host 或脱敏）

## 7. 完整业务链路

```
前端上传音频
  → ASR 识别 (百炼)
  → DeepSeek 提取 address_a / address_b
  → MCP initialize + list_tools
  → maps_geo(address_a) + maps_geo(address_b)
  → maps_distance(两点坐标)
  → 留档 Storage + 返回 reply_text
```

## 8. 参考链接

- [高德 MCP Server](https://lbs.amap.com/api/mcp-server)
- [Web 地理编码 API](https://lbs.amap.com/api/webservice/guide/api/georegeo)
- [Python MCP SDK](https://github.com/modelcontextprotocol/python-sdk)
