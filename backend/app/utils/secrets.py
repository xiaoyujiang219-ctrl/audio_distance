import re

_PLACEHOLDER_KEYS = frozenset({"", "sk-xxx", "your-api-key", "xxx"})


def strip_secret(value: object) -> str:
    if not isinstance(value, str):
        return str(value) if value is not None else ""
    return value.strip()


def is_placeholder_key(key: str) -> bool:
    normalized = key.strip().lower()
    if normalized in _PLACEHOLDER_KEYS:
        return True
    if normalized.startswith("sk-xxx"):
        return True
    if normalized in {"sk-your", "sk-your-key"}:
        return True
    return False


def mask_secret(key: str, visible: int = 4) -> str:
    key = key.strip()
    if not key:
        return "(未配置)"
    if len(key) <= visible * 2:
        return "***"
    return f"{key[:visible]}...{key[-visible:]}"


def validate_dashscope_key(key: str) -> None:
    if not key:
        raise ValueError(
            "未配置 DASHSCOPE_API_KEY，请在 backend/.env 中填入百炼控制台的真实 Key"
        )
    if is_placeholder_key(key):
        raise ValueError(
            "DASHSCOPE_API_KEY 仍为占位符 sk-xxx，请替换为百炼控制台获取的真实 Key："
            "https://help.aliyun.com/zh/model-studio/get-api-key"
        )
    if not re.match(r"^sk-[a-zA-Z0-9]+$", key):
        raise ValueError(
            "DASHSCOPE_API_KEY 格式异常，应以 sk- 开头且不含空格。"
            f"当前 Key 摘要：{mask_secret(key)}"
        )
