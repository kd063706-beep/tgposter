import asyncio
import logging
import secrets
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    MessageOriginChannel,
    WebAppInfo,
)

from app.bot.album_collector import AlbumCollector
from app.config import settings
from app.database import async_session_factory
from app.models import Post, PostMedia
from app.security import is_user_allowed

logger = logging.getLogger(__name__)


def _make_open_app_keyboard(label: str = "🚀 Открыть Mini App") -> InlineKeyboardMarkup | None:
    if not settings.webapp_url or not settings.webapp_url.startswith("https://"):
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=label, web_app=WebAppInfo(url=settings.webapp_url))]
        ]
    )


async def _download_message_media(bot: Bot, message: Message, post_id: int, position: int) -> PostMedia | None:
    file_id: str | None = None
    media_type: str | None = None
    file_name = "file"
    mime_type: str | None = None
    ext = ""

    if message.photo:
        photo = message.photo[-1]
        file_id = photo.file_id
        media_type = "photo"
        ext = ".jpg"
        file_name = f"photo_{position}.jpg"
        mime_type = "image/jpeg"
    elif message.video:
        file_id = message.video.file_id
        media_type = "video"
        file_name = message.video.file_name or f"video_{position}.mp4"
        ext = Path(file_name).suffix or ".mp4"
        mime_type = message.video.mime_type or "video/mp4"
    elif message.animation:
        file_id = message.animation.file_id
        media_type = "animation"
        file_name = message.animation.file_name or f"anim_{position}.mp4"
        ext = Path(file_name).suffix or ".mp4"
        mime_type = message.animation.mime_type or "video/mp4"
    elif message.document:
        file_id = message.document.file_id
        media_type = "document"
        file_name = message.document.file_name or f"doc_{position}"
        ext = Path(file_name).suffix
        mime_type = message.document.mime_type

    if not file_id or not media_type:
        return None

    saved_name = f"post{post_id}_{secrets.token_hex(6)}{ext}"
    dest = settings.media_path / saved_name
    await bot.download(file_id, destination=dest)

    return PostMedia(
        post_id=post_id,
        media_type=media_type,
        file_path=str(dest),
        file_name=file_name,
        mime_type=mime_type,
        tg_file_id=file_id,
        position=position,
    )


class PanelBotService:
    def __init__(self) -> None:
        self.bot: Bot | None = None
        self.dp: Dispatcher | None = None
        self._task: asyncio.Task | None = None
        self._album_collector = AlbumCollector(delay_seconds=0.8)

    async def start(self) -> None:
        if not settings.panel_bot_token or settings.panel_bot_token.startswith("123456789:ABCDEF"):
            logger.warning("PANEL_BOT_TOKEN not configured; Telegram panel bot will not start.")
            return

        self.bot = Bot(
            token=settings.panel_bot_token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
        self.dp = Dispatcher()
        router = Router()

        @router.message(CommandStart())
        async def cmd_start(message: Message) -> None:
            if not message.from_user or not is_user_allowed(message.from_user.id):
                await message.answer("⛔ Доступ запрещён. Ваш Telegram ID не в списке разрешённых.")
                return

            text = (
                "👋 <b>TG Poster — сервис автопостинга</b>\n\n"
                "• <b>Перешлите сюда готовый пост</b> или просто отправьте текст/фото/видео/альбом — "
                "он автоматически сохранится в библиотеку постов.\n"
                "• Откройте <b>Mini App</b>, чтобы отредактировать пост, подключить аккаунты/ботов, "
                "выбрать чаты или папки и запустить периодическую рассылку."
            )
            kb = _make_open_app_keyboard()
            if not kb:
                text += f"\n\n<i>Для кнопки Mini App задайте HTTPS-адрес в WEBAPP_URL (сейчас: {settings.webapp_url})</i>"
            await message.answer(text, reply_markup=kb)

        @router.message(F.chat.type == "private")
        async def handle_incoming_post(message: Message) -> None:
            if not message.from_user or not is_user_allowed(message.from_user.id):
                return
            if message.text and message.text.startswith("/"):
                return
            await self._album_collector.add(message, self._save_messages_as_post)

        self.dp.include_router(router)
        self._task = asyncio.create_task(self._poll(), name="panel-bot-polling")
        logger.info("Panel Telegram bot started.")

    async def _poll(self) -> None:
        assert self.dp is not None and self.bot is not None
        try:
            await self.dp.start_polling(self.bot, handle_signals=False)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.exception("Panel bot polling crashed: %s", exc)

    async def _save_messages_as_post(self, messages: list[Message]) -> None:
        assert self.bot is not None
        first = messages[0]

        # Extract HTML text from whichever message in the album has text/caption
        html_text = ""
        plain_preview = ""
        for msg in messages:
            if msg.text or msg.caption:
                html_text = msg.html_text
                plain_preview = (msg.text or msg.caption or "").strip()
                break

        first_line = plain_preview.splitlines()[0][:60] if plain_preview else "Пост с медиа"
        title = first_line or "Новый пост"

        source_chat_id: int | None = None
        source_chat_username: str | None = None
        source_message_id: int | None = None

        origin = first.forward_origin
        if isinstance(origin, MessageOriginChannel):
            source_chat_id = origin.chat.id
            source_chat_username = origin.chat.username
            source_message_id = origin.message_id
        elif first.chat:
            # Fallback to bot-chat message id (works for bot-api forward if same bot)
            source_chat_id = first.chat.id
            source_message_id = first.message_id

        async with async_session_factory() as session:
            post = Post(
                title=title,
                text=html_text,
                parse_mode="HTML",
                publish_mode="copy",
                source_chat_id=source_chat_id,
                source_chat_username=source_chat_username,
                source_message_id=source_message_id,
                created_by_tg_id=first.from_user.id if first.from_user else None,
            )
            session.add(post)
            await session.flush()

            media_count = 0
            for idx, msg in enumerate(messages):
                pm = await _download_message_media(self.bot, msg, post.id, idx)
                if pm:
                    session.add(pm)
                    media_count += 1

            await session.commit()
            post_id = post.id

        fwd_note = ""
        if isinstance(origin, MessageOriginChannel):
            fwd_note = "\n🔁 Доступен режим <b>Репост (Forward)</b> или редактирование копии."

        await first.reply(
            f"✅ <b>Пост #{post_id} сохранён!</b>\n"
            f"Заголовок: {title}\n"
            f"Медиафайлов: {media_count}{fwd_note}\n\n"
            f"Откройте Mini App, чтобы отредактировать его и добавить в кампанию.",
            reply_markup=_make_open_app_keyboard("✏️ Открыть в Mini App"),
        )

    async def notify_admins(self, text: str) -> None:
        if not self.bot:
            return
        for uid in settings.allowed_ids_set:
            try:
                await self.bot.send_message(uid, text)
            except Exception as exc:
                logger.warning("Failed to notify admin %s: %s", uid, exc)

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self.bot:
            await self.bot.session.close()
            self.bot = None


panel_bot = PanelBotService()
