from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.logging_setup import get_logger, setup_logging
from app.routers.meeting import router as meeting_router
from app.utils.secrets import is_placeholder_key, mask_secret

setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    if is_placeholder_key(settings.dashscope_api_key):
        logger.warning(
            "【配置】DASHSCOPE_API_KEY 仍为占位符，ASR 将无法调用，请填入百炼真实 Key"
        )
    else:
        logger.info("【配置】百炼 Key 已加载 %s", mask_secret(settings.dashscope_api_key))
    logger.info("【启动】Audio Helper 后端已就绪，Storage=%s", settings.storage_path)
    yield


app = FastAPI(title="Audio Helper API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(meeting_router)


@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}
