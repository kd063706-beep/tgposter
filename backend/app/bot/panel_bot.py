import asyncio
import html
import logging
import secrets
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    MenuButtonWebApp,
    Message,
    MessageOriginChannel,
    ReplyKeyboardMarkup,
    WebAppInfo,
)
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.bot.album_collector import AlbumCollector
from app.config import settings
from app.database import async_session_factory
from app.models import Campaign, ChatFolder, Post, PostMedia, SendLog
from app.security import is_user_allowed
from app.services.post_formatter import set_bot_username
from app.services.scheduler import campaign_scheduler

logger = logging.getLogger(__name__)


def _make_open_app_keyboard(label: str = "🚀 Открыть Mini App") -> InlineKeyboardMarkup | None:
    if not settings.webapp_url or not settings.webapp_url.startswith("https://"):
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=label, web_app=WebAppInfo(url=settings.webapp_url))]
        ]
    )


def _make_main_reply_keyboard() -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = []
    if settings.webapp_url and settings.webapp_url.startswith("https://"):
        rows.append([KeyboardButton(text="🚀 Открыть панель", web_app=WebAppInfo(url=settings.webapp_url))])
    rows.extend(
        [
            [KeyboardButton(text="📝 Посты"), KeyboardButton(text="📣 Кампании")],
            [KeyboardButton(text="📁 Папки"), KeyboardButton(text="📊 Статистика")],
            [KeyboardButton(text="❓ Команды")],
        ]
    )
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, is_persistent=True)


COMMANDS_HELP_TEXT = (
    "🤖 <b>Команды управления TG Poster:</b>\n\n"
    "• /start — главное меню и кнопки внизу чата\n"
    "• /app — открыть панель Mini App\n"
    "• /posts — компактный список постов и быстрое удаление\n"
    "• /folders — папки и все чаты внутри со статусами\n"
    "• /campaigns — запуск, пауза и мгновенная отправка кампаний\n"
    "• /stats — статистика отправок и пропусков\n"
    "• /help — показать эту памятку команд\n\n"
    "💡 <i>Чтобы добавить новый пост, просто перешлите любое сообщение, фото, видео или альбом прямо в этот чат.</i>"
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

    file_bytes: bytes | None = None
    if dest.exists() and dest.stat().st_size <= 20 * 1024 * 1024:
        file_bytes = dest.read_bytes()

    return PostMedia(
        post_id=post_id,
        media_type=media_type,
        file_path=str(dest),
        file_name=file_name,
        mime_type=mime_type,
        tg_file_id=file_id,
        file_data=file_bytes,
        position=position,
    )


async def _render_posts_message() -> tuple[str, InlineKeyboardMarkup | None]:
    async with async_session_factory() as session:
        posts = (
            await session.execute(
                select(Post).options(selectinload(Post.media)).order_by(Post.updated_at.desc()).limit(15)
            )
        ).scalars().all()

    if not posts:
        return (
            "📝 <b>Постов пока нет.</b>\n\nПерешлите готовый пост прямо сюда или создайте его в Mini App.",
            _make_open_app_keyboard("🚀 Открыть Mini App"),
        )

    lines = [f"📝 <b>Посты ({len(posts)})</b>\n"]
    buttons: list[list[InlineKeyboardButton]] = []
    del_row: list[InlineKeyboardButton] = []

    for p in posts:
        mode_icon = "🔁" if p.publish_mode == "forward" else "📄"
        media_txt = f" • 📎{len(p.media)}" if p.media else ""
        safe_title = html.escape(p.title[:40])
        lines.append(f"{mode_icon} <b>#{p.id}</b> {safe_title}{media_txt}")
        del_row.append(InlineKeyboardButton(text=f"🗑 #{p.id}", callback_data=f"del_post:{p.id}"))
        if len(del_row) == 4:
            buttons.append(del_row)
            del_row = []

    if del_row:
        buttons.append(del_row)

    if settings.webapp_url and settings.webapp_url.startswith("https://"):
        buttons.append(
            [InlineKeyboardButton(text="✏️ Редактировать в Mini App", web_app=WebAppInfo(url=settings.webapp_url))]
        )

    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=buttons)


async def _render_campaigns_message() -> tuple[str, InlineKeyboardMarkup | None]:
    async with async_session_factory() as session:
        campaigns = (
            await session.execute(
                select(Campaign)
                .options(
                    selectinload(Campaign.campaign_posts),
                    selectinload(Campaign.chats),
                    selectinload(Campaign.folders),
                )
                .order_by(Campaign.created_at.desc())
                .limit(10)
            )
        ).scalars().all()

    if not campaigns:
        return (
            "📣 <b>Кампаний пока нет.</b>\nСоздайте первую кампанию автопостинга в Mini App.",
            _make_open_app_keyboard("🚀 Открыть Mini App"),
        )

    lines = [f"📣 <b>Кампании ({len(campaigns)})</b>\n"]
    buttons: list[list[InlineKeyboardButton]] = []
    for c in campaigns:
        status_icon = "🟢" if c.is_active else "⏸"
        safe_name = html.escape(c.name[:35])
        lines.append(
            f"{status_icon} <b>#{c.id} {safe_name}</b> — каждые {c.interval_minutes} мин "
            f"(постов: {len(c.campaign_posts)}, папок: {len(c.folders)}, чатов: {len(c.chats)})"
        )
        buttons.append(
            [
                InlineKeyboardButton(
                    text=f"{'⏸ Пауза' if c.is_active else '▶️ Старт'} #{c.id}",
                    callback_data=f"toggle_camp:{c.id}",
                ),
                InlineKeyboardButton(
                    text=f"🚀 Сейчас #{c.id}",
                    callback_data=f"run_camp:{c.id}",
                ),
            ]
        )

    if settings.webapp_url and settings.webapp_url.startswith("https://"):
        buttons.append(
            [InlineKeyboardButton(text="⚙️ Настроить в Mini App", web_app=WebAppInfo(url=settings.webapp_url))]
        )

    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=buttons)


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
                "👋 <b>TG Poster — автопостинг в Telegram</b>\n\n"
                + COMMANDS_HELP_TEXT
            )
            await message.answer(text, reply_markup=_make_main_reply_keyboard())
            kb = _make_open_app_keyboard("🚀 Открыть Mini App")
            if kb:
                await message.answer("Или откройте панель прямо по кнопке ниже:", reply_markup=kb)

        @router.message(Command("help"))
        @router.message(F.text == "❓ Команды")
        async def cmd_help(message: Message) -> None:
            if not message.from_user or not is_user_allowed(message.from_user.id):
                return
            await message.answer(COMMANDS_HELP_TEXT, reply_markup=_make_main_reply_keyboard())

        @router.message(Command("app"))
        async def cmd_app(message: Message) -> None:
            if not message.from_user or not is_user_allowed(message.from_user.id):
                return
            kb = _make_open_app_keyboard("🚀 Открыть панель TG Poster")
            await message.answer("Нажмите кнопку ниже, чтобы открыть панель управления:", reply_markup=kb)

        @router.message(Command("posts"))
        @router.message(F.text == "📝 Посты")
        async def cmd_posts(message: Message) -> None:
            if not message.from_user or not is_user_allowed(message.from_user.id):
                return
            text, kb = await _render_posts_message()
            await message.answer(text, reply_markup=kb)

        @router.message(Command("folders"))
        @router.message(F.text == "📁 Папки")
        async def cmd_folders(message: Message) -> None:
            if not message.from_user or not is_user_allowed(message.from_user.id):
                return
            async with async_session_factory() as session:
                folders = (
                    await session.execute(
                        select(ChatFolder).options(selectinload(ChatFolder.chats)).order_by(ChatFolder.name.asc())
                    )
                ).scalars().all()

            if not folders:
                await message.answer(
                    "📁 <b>Папок пока нет.</b>\nОткройте Mini App → «Чаты», чтобы импортировать готовые папки из Telegram или создать свои.",
                    reply_markup=_make_open_app_keyboard("📁 Открыть папки в Mini App"),
                )
                return

            lines = [f"📁 <b>Папки чатов ({len(folders)})</b>\n"]
            for f in folders:
                safe_name = html.escape(f.name)
                lines.append(f"<b>📁 {safe_name}</b> ({len(f.chats)})")
                for ch in f.chats[:12]:
                    dot = "🟢" if ch.status == "active" else ("🟡" if ch.status == "cooldown" else "🔴")
                    lines.append(f"  {dot} {html.escape(ch.title[:45])}")
                if len(f.chats) > 12:
                    lines.append(f"  <i>...и ещё {len(f.chats) - 12}</i>")
                lines.append("")

            await message.answer("\n".join(lines).strip(), reply_markup=_make_open_app_keyboard("📁 Управлять в Mini App"))

        @router.message(Command("campaigns"))
        @router.message(F.text == "📣 Кампании")
        async def cmd_campaigns(message: Message) -> None:
            if not message.from_user or not is_user_allowed(message.from_user.id):
                return
            text, kb = await _render_campaigns_message()
            await message.answer(text, reply_markup=kb)

        @router.message(Command("stats"))
        @router.message(F.text == "📊 Статистика")
        async def cmd_stats(message: Message) -> None:
            if not message.from_user or not is_user_allowed(message.from_user.id):
                return
            async with async_session_factory() as session:
                rows = (
                    await session.execute(select(SendLog.status, func.count(SendLog.id)).group_by(SendLog.status))
                ).all()
            counts = {k: v for k, v in rows}
            await message.answer(
                "📊 <b>Статистика отправок</b>\n\n"
                f"🟢 Отправлено: <b>{counts.get('sent', 0)}</b>\n"
                f"🟡 Временно пропущено: <b>{counts.get('skipped_temp', 0)}</b>\n"
                f"🔴 Проблемные чаты: <b>{counts.get('failed_perm', 0)}</b>",
                reply_markup=_make_open_app_keyboard("📊 Подробные логи"),
            )

        @router.callback_query(F.data.startswith("del_post:"))
        async def cb_delete_post(callback: CallbackQuery) -> None:
            if not callback.from_user or not is_user_allowed(callback.from_user.id):
                await callback.answer("Нет доступа", show_alert=True)
                return
            post_id = int(callback.data.split(":", 1)[1])
            async with async_session_factory() as session:
                post = (
                    await session.execute(select(Post).options(selectinload(Post.media)).where(Post.id == post_id))
                ).scalar_one_or_none()
                if post:
                    for m in post.media:
                        p = Path(m.file_path)
                        if p.exists():
                            try:
                                p.unlink()
                            except OSError:
                                pass
                    await session.delete(post)
                    await session.commit()
            await callback.answer(f"Пост #{post_id} удалён")
            text, kb = await _render_posts_message()
            if callback.message:
                await callback.message.edit_text(text, reply_markup=kb)

        @router.callback_query(F.data.startswith("toggle_camp:"))
        async def cb_toggle_campaign(callback: CallbackQuery) -> None:
            if not callback.from_user or not is_user_allowed(callback.from_user.id):
                await callback.answer("Нет доступа", show_alert=True)
                return
            camp_id = int(callback.data.split(":", 1)[1])
            async with async_session_factory() as session:
                camp = await session.get(Campaign, camp_id)
                if camp:
                    camp.is_active = not camp.is_active
                    await session.commit()
            await callback.answer("Статус кампании обновлён")
            text, kb = await _render_campaigns_message()
            if callback.message:
                await callback.message.edit_text(text, reply_markup=kb)

        @router.callback_query(F.data.startswith("run_camp:"))
        async def cb_run_campaign(callback: CallbackQuery) -> None:
            if not callback.from_user or not is_user_allowed(callback.from_user.id):
                await callback.answer("Нет доступа", show_alert=True)
                return
            camp_id = int(callback.data.split(":", 1)[1])
            await callback.answer("Запускаю цикл рассылки...")
            try:
                stats = await campaign_scheduler.trigger_now(camp_id)
                if callback.message:
                    await callback.message.answer(
                        f"✅ Кампания #{camp_id}: отправлено <b>{stats['sent']}</b>, "
                        f"пропущено временно <b>{stats['skipped_temp']}</b>, "
                        f"проблемных <b>{stats['failed_perm']}</b>."
                    )
            except Exception as exc:
                if callback.message:
                    await callback.message.answer(f"⚠️ Не удалось запустить кампанию #{camp_id}: {exc}")

        @router.message(F.chat.type == "private")
        async def handle_incoming_post(message: Message) -> None:
            if not message.from_user or not is_user_allowed(message.from_user.id):
                return
            if message.text and message.text.startswith("/"):
                return
            await self._album_collector.add(message, self._save_messages_as_post)

        self.dp.include_router(router)

        # Register bot commands menu & native WebApp menu button
        try:
            me = await self.bot.get_me()
            set_bot_username(me.username)
            await self.bot.set_my_commands(
                [
                    BotCommand(command="start", description="Главное меню и кнопки"),
                    BotCommand(command="app", description="Открыть панель Mini App"),
                    BotCommand(command="posts", description="Список постов и удаление"),
                    BotCommand(command="folders", description="Папки и группы чатов"),
                    BotCommand(command="campaigns", description="Кампании автопостинга"),
                    BotCommand(command="stats", description="Статистика отправок"),
                    BotCommand(command="help", description="Все команды бота"),
                ]
            )
            if settings.webapp_url and settings.webapp_url.startswith("https://"):
                await self.bot.set_chat_menu_button(
                    menu_button=MenuButtonWebApp(
                        text="Панель",
                        web_app=WebAppInfo(url=settings.webapp_url),
                    )
                )
        except Exception as exc:
            logger.warning("Could not set bot commands / menu button: %s", exc)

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
            f"Заголовок: {html.escape(title)}\n"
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
