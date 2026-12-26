import logging
from pathlib import Path

from app.config import settings
from app.database import async_session_factory
from app.models import PostMedia

logger = logging.getLogger(__name__)

MAX_DB_MEDIA_BYTES = 20 * 1024 * 1024  # 20 MB cap for storing in PostgreSQL


async def ensure_media_file(media: PostMedia) -> Path | None:
    """
    Ensures the PostMedia file exists on local disk:
    1. If already on disk, returns its Path.
    2. If binary data is stored in DB (media.file_data), restores it to disk.
    3. If media.tg_file_id is present and panel_bot is running, re-downloads from Telegram
       and caches bytes into DB so future redeploys keep it permanently.
    """
    dest = Path(media.file_path)
    if dest.exists() and dest.stat().st_size > 0:
        return dest

    # Ensure directory exists (handle path changes between local and Docker)
    if not dest.parent.exists():
        dest = settings.media_path / dest.name
        dest.parent.mkdir(parents=True, exist_ok=True)

    # 1. Restore from DB bytes
    if media.file_data:
        dest.write_bytes(media.file_data)
        return dest

    # 2. Fallback: re-download from Telegram using saved tg_file_id
    if media.tg_file_id:
        try:
            from app.bot.panel_bot import panel_bot

            if panel_bot.bot is not None:
                await panel_bot.bot.download(media.tg_file_id, destination=dest)
                if dest.exists() and dest.stat().st_size > 0:
                    data = dest.read_bytes()
                    if len(data) <= MAX_DB_MEDIA_BYTES:
                        async with async_session_factory() as session:
                            db_media = await session.get(PostMedia, media.id)
                            if db_media:
                                db_media.file_data = data
                                db_media.file_path = str(dest)
                                await session.commit()
                    return dest
        except Exception as exc:
            logger.warning("Failed to restore media #%s from Telegram file_id: %s", media.id, exc)

    return None
