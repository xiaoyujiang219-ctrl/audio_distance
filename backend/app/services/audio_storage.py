import mimetypes
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import UploadFile

from app.config import settings

CONTENT_TYPE_EXTENSION: dict[str, str] = {
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
}


def _resolve_extension(upload: UploadFile) -> str:
    content_type = (upload.content_type or "").split(";")[0].strip().lower()
    if content_type in CONTENT_TYPE_EXTENSION:
        return CONTENT_TYPE_EXTENSION[content_type]

    if upload.filename:
        suffix = Path(upload.filename).suffix.lower()
        if suffix:
            return suffix

    if content_type:
        guessed = mimetypes.guess_extension(content_type)
        if guessed:
            return guessed

    return ".webm"


async def save_audio_file(upload: UploadFile) -> dict[str, str]:
    storage_dir = settings.storage_path
    storage_dir.mkdir(parents=True, exist_ok=True)

    extension = _resolve_extension(upload)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"{timestamp}_{uuid.uuid4().hex}{extension}"
    destination = storage_dir / filename

    total_size = 0
    with destination.open("wb") as buffer:
        while True:
            chunk = await upload.read(1024 * 1024)
            if not chunk:
                break
            total_size += len(chunk)
            if total_size > settings.max_upload_size:
                buffer.close()
                destination.unlink(missing_ok=True)
                raise ValueError(
                    f"音频文件过大，最大允许 {settings.max_upload_size} 字节"
                )
            buffer.write(chunk)

    if total_size == 0:
        destination.unlink(missing_ok=True)
        raise ValueError("上传的音频文件为空")

    return {
        "filename": filename,
        "path": str(destination.relative_to(settings.storage_path.parent)),
        "size_bytes": str(total_size),
        "content_type": upload.content_type or "application/octet-stream",
    }
