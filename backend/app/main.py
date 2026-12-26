import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import accounts, campaigns, chats, logs, posts
from app.bot.panel_bot import panel_bot
from app.config import settings
from app.database import async_session_factory, init_db
from app.models import PostMedia
from app.services.media_storage import ensure_media_file
from app.services.scheduler import campaign_scheduler
from app.services.userbot_manager import userbot_manager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await init_db()
    await panel_bot.start()
    campaign_scheduler.set_notifier(panel_bot.notify_admins)
    campaign_scheduler.start()
    try:
        yield
    finally:
        await campaign_scheduler.stop()
        await panel_bot.stop()
        await userbot_manager.shutdown()


app = FastAPI(
    title="TG Poster API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(accounts.router)
app.include_router(chats.router)
app.include_router(posts.router)
app.include_router(campaigns.router)
app.include_router(logs.router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/media-file/{media_id}")
async def serve_media_file(media_id: int):
    async with async_session_factory() as session:
        media = await session.get(PostMedia, media_id)
    if not media:
        raise HTTPException(status_code=404, detail="Медиа не найдено")
    path = await ensure_media_file(media)
    if not path or not path.exists():
        raise HTTPException(status_code=404, detail="Файл медиа недоступен")
    return FileResponse(path, media_type=media.mime_type or None, filename=media.file_name)


# Serve uploaded/downloaded post media
app.mount("/media", StaticFiles(directory=str(settings.media_path)), name="media")

# Serve built Telegram Mini App frontend if present
_here = Path(__file__).resolve()
_candidates = [
    _here.parents[1] / "frontend_dist",  # Docker: /app/frontend_dist
]
if len(_here.parents) > 2:
    _candidates.append(_here.parents[2] / "frontend" / "dist")  # Local: d:\tgposter\frontend\dist

FRONTEND_DIST = next((p for p in _candidates if p.exists() and (p / "index.html").exists()), None)

if FRONTEND_DIST is not None:
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
