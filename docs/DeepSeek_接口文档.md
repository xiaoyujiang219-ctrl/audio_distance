# DeepSeek API 开发规范

> 参考文档：[对话补全 API](https://api-docs.deepseek.com/zh-cn/api/create-chat-completion)

## 1. 概述

DeepSeek API 采用 **OpenAI 兼容格式**，本项目通过 **HTTP REST** 直接调用（不使用 SDK），用于从 ASR 识别文本中提取两个地址。

| 项目 | 说明 |
|------|------|
| Base URL | `https://api.deepseek.com` |
| 接口路径 | `POST /chat/completions` |
| 完整 URL | `https://api.deepseek.com/chat/completions` |
| 鉴权 | `Authorization: Bearer <DEEPSEEK_API_KEY>` |

## 2. 本项目使用的模型

| 模型 ID | 说明 |
|---------|------|
| `deepseek-v4-flash` | 快速响应，适合结构化提取（推荐） |
| `deepseek-v4-pro` | 更强推理能力 |
| `deepseek-chat` | 旧版兼容名称 |

模型 ID 通过 `DEEPSEEK_MODEL` 配置。

## 3. 地址提取接口

### 3.1 请求

```http
POST https://api.deepseek.com/chat/completions
Authorization: Bearer <DEEPSEEK_API_KEY>
Content-Type: application/json
```

**请求体（JSON 模式）**

```json
{
  "model": "deepseek-v4-flash",
  "messages": [
    {
      "role": "system",
      "content": "你是地址提取助手。从用户语音转写文本中提取两个地点地址..."
    },
    {
      "role": "user",
      "content": "我在国贸，朋友在望京 SOHO"
    }
  ],
  "response_format": { "type": "json_object" },
  "temperature": 0.1,
  "stream": false,
  "thinking": { "type": "disabled" }
}
```

**关键参数**

| 参数 | 说明 |
|------|------|
| `response_format.type` | 设为 `json_object` 保证输出合法 JSON |
| `thinking.type` | 设为 `disabled` 关闭思考模式，加快结构化提取 |
| `temperature` | 建议 `0.0~0.2`，降低随机性 |

> 使用 JSON 模式时，必须在 system 或 user 消息中明确要求输出 JSON，否则可能生成空白字符。

### 3.2 期望输出 JSON 结构

```json
{
  "address_a": "国贸",
  "address_b": "望京 SOHO",
  "city": "北京"
}
```

| 字段 | 说明 |
|------|------|
| `address_a` | 用户（说话者）所在位置 |
| `address_b` | 朋友/对方所在位置 |
| `city` | 可选，推断出的城市，用于高德地理编码 |

### 3.3 成功响应

```json
{
  "id": "chatcmpl-xxx",
  "object": "chat.completion",
  "model": "deepseek-v4-flash",
  "choices": [
    {
      "index": 0,
      "finish_reason": "stop",
      "message": {
        "role": "assistant",
        "content": "{\"address_a\":\"国贸\",\"address_b\":\"望京 SOHO\",\"city\":\"北京\"}"
      }
    }
  ],
  "usage": {
    "prompt_tokens": 120,
    "completion_tokens": 30,
    "total_tokens": 150
  }
}
```

从 `choices[0].message.content` 解析 JSON 得到地址结构。

## 4. 本项目后端配置（`.env`）

```env
DEEPSEEK_API_KEY=sk-xxx
DEEPSEEK_CHAT_COMPLETIONS_URL=https://api.deepseek.com/chat/completions
DEEPSEEK_MODEL=deepseek-v4-flash
DEEPSEEK_DEFAULT_CITY=北京
```

所有配置仅从 `backend/.env` 读取，不读取系统环境变量。

## 5. 调用流程

```
ASR 识别文本 (transcript)
    ↓
DeepSeek JSON 模式提取 address_a / address_b / city  →  Storage/{stem}_deepseek.json
    ↓
高德 MCP 地理编码 + 距离  →  Storage/{stem}_MCP01.json … _MCPxx.json
    ↓
DeepSeek 整合 MCP 结果生成口语化 reply_text  →  Storage/{stem}_deepseek_compose.json
    ↓
百炼 Qwen-TTS 合成语音  →  Storage/{stem}_tts.json + {stem}_tts.wav
```

### 5.1 整合回复（Compose）

第二次调用 DeepSeek，传入 MCP 归一化结果（坐标、标准地址、距离），生成 80~150 字中文口语回复，供 TTS 播报。

## 6. 开发注意事项

1. **HTTP 直连**：使用 `httpx`，`trust_env=False`，调用前清除代理环境变量。
2. **JSON 解析**：对 `message.content` 做 `json.loads`，失败时记录原始内容到 Storage。
3. **留档**：保存完整 API 请求体（脱敏 Key）与响应体，便于排查提取错误。
4. **finish_reason**：若为 `length` 表示输出被截断，需检查 `max_tokens`。

## 7. 参考链接

- [DeepSeek API 对话补全](https://api-docs.deepseek.com/zh-cn/api/create-chat-completion)
- [DeepSeek 快速开始](https://api-docs.deepseek.com/)
