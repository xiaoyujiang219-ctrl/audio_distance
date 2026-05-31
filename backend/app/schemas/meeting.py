from pydantic import BaseModel, Field


class GeocodeResult(BaseModel):
    lng: float | None = None
    lat: float | None = None
    formatted_address: str | None = None
    via_mcp: bool | None = None


class MeetingVoiceResponse(BaseModel):
    transcript: str | None = None
    reply_text: str | None = None
    address_a: str | None = None
    address_b: str | None = None
    geocode_a: GeocodeResult | None = None
    geocode_b: GeocodeResult | None = None
    audio_base64: str | None = None
    audio_url: str | None = None
    audio_mime_type: str | None = None
    saved_file: str | None = Field(default=None, description="已保存的音频文件名")
    saved_asr_file: str | None = Field(default=None, description="已保存的 ASR 结果文件名")
    saved_deepseek_file: str | None = Field(default=None, description="DeepSeek 地址提取留档")
    saved_deepseek_compose_file: str | None = Field(default=None, description="DeepSeek 整合回复留档")
    saved_mcp_files: list[str] = Field(
        default_factory=list,
        description="MCP 通信留档，命名 {stem}_MCP01.json、MCP02.json ...",
    )
    saved_tts_file: str | None = Field(default=None, description="TTS API 响应留档")
    saved_tts_audio_file: str | None = Field(default=None, description="TTS 合成音频文件")
