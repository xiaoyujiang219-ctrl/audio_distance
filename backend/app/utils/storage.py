import json
from pathlib import Path

from app.config import settings


def save_mcp_json(stem: str, index: int, data: dict) -> str:
    filename = f"{stem}_MCP{index:02d}.json"
    destination = settings.storage_path / filename
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return filename


def save_storage_json(stem: str, suffix: str, data: dict) -> str:
    filename = f"{stem}_{suffix}.json"
    destination = settings.storage_path / filename
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return filename


def save_storage_bytes(stem: str, suffix: str, data: bytes, extension: str) -> str:
    filename = f"{stem}_{suffix}.{extension.lstrip('.')}"
    destination = settings.storage_path / filename
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)
    return filename


def file_stem(filename: str) -> str:
    return Path(filename).stem
