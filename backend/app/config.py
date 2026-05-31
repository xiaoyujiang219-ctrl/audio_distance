from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from pydantic import field_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from app.utils.secrets import strip_secret

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = "0.0.0.0"
    port: int = 8007
    storage_dir: str = "Storage"
    cors_origins: str = "http://localhost:5175,http://127.0.0.1:5175"
    max_upload_size: int = 10 * 1024 * 1024

    dashscope_api_key: str = ""
    dashscope_chat_completions_url: str = (
        "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
    )
    dashscope_asr_model: str = "qwen3-asr-flash"
    dashscope_asr_language: str = ""
    dashscope_asr_enable_itn: bool = False

    dashscope_tts_url: str = (
        "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
    )
    dashscope_tts_model: str = "qwen3-tts-flash"
    dashscope_tts_voice: str = "Cherry"
    dashscope_tts_language_type: str = "Chinese"

    deepseek_api_key: str = ""
    deepseek_chat_completions_url: str = "https://api.deepseek.com/chat/completions"
    deepseek_model: str = "deepseek-v4-flash"
    deepseek_default_city: str = "北京"

    amap_mcp_enabled: bool = True
    amap_mcp_url: str = ""
    amap_maps_api_key: str = ""
    amap_web_service_key: str = ""
    amap_mcp_distance_type: str = "0"
    amap_http_geocode_fallback: bool = True
    amap_geocode_default_city: str = "北京"

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (dotenv_settings, init_settings)

    @field_validator("dashscope_asr_enable_itn", mode="before")
    @classmethod
    def parse_enable_itn(cls, value: Any) -> bool:
        return _parse_bool(value)

    @field_validator("amap_mcp_enabled", "amap_http_geocode_fallback", mode="before")
    @classmethod
    def parse_bool_fields(cls, value: Any) -> bool:
        return _parse_bool(value)

    @field_validator(
        "dashscope_api_key",
        "deepseek_api_key",
        "amap_maps_api_key",
        "amap_web_service_key",
        mode="before",
    )
    @classmethod
    def strip_api_keys(cls, value: Any) -> str:
        return strip_secret(value)

    @property
    def storage_path(self) -> Path:
        path = Path(self.storage_dir)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def resolved_amap_mcp_url(self) -> str:
        if self.amap_mcp_url.strip():
            return self.amap_mcp_url.strip()
        key = self.amap_maps_api_key.strip()
        if key:
            return f"https://mcp.amap.com/mcp?key={key}"
        return ""

    @property
    def amap_mcp_url_host(self) -> str:
        url = self.resolved_amap_mcp_url
        if not url:
            return ""
        parsed = urlparse(url)
        host = parsed.netloc or parsed.path.split("/")[0]
        return host

    @property
    def amap_rest_geocode_key(self) -> str:
        return self.amap_web_service_key.strip() or self.amap_maps_api_key.strip()


settings = Settings()
