import logging
from pathlib import Path

from aiogram import Bot
from aiogram.types import (
    FSInputFile,
    InputMediaDocument,
    InputMediaPhoto,
    InputMediaVideo,
)

from app.models import Account, Chat, Post
from app.security import decrypt_secret
from app.services.media_storage import ensure_media_file
from app.services.post_formatter import append_promo_footer

logger = logging.getLogger(__name__)


class BotSenderService:
    """
    Sends posts via connected Telegram Bots (Bot API) and validates/resolves bot chats.
    """

    def _build_bot(self, token: str) -> Bot:
        return Bot(token=token)

    async def validate_token(self, token: str) -> dict:
        bot = self._build_bot(token.strip())
        try:
            me = await bot.get_me()
            return {
                "telegram_id": me.id,
                "username": me.username,
                "label": me.full_name or (f"@{me.username}" if me.username else f"Bot {me.id}"),
            }
        finally:
            await bot.session.close()

    async def resolve_chat(self, account: Account, chat_ref: str) -> dict:
        token = decrypt_secret(account.encrypted_credentials)
        bot = self._build_bot(token)
        try:
            ref: int | str = int(chat_ref) if chat_ref.lstrip("-").isdigit() else chat_ref
            tg_chat = await bot.get_chat(ref)
            return {
                "tg_chat_id": tg_chat.id,
                "access_hash": None,
                "title": tg_chat.title or tg_chat.full_name or str(tg_chat.id),
                "username": tg_chat.username,
                "chat_type": tg_chat.type,
            }
        finally:
            await bot.session.close()

    async def send_post(self, account: Account, chat: Chat, post: Post, include_promo: bool = True) -> None:
        token = decrypt_secret(account.encrypted_credentials)
        bot = self._build_bot(token)
        try:
            if post.publish_mode == "forward":
                source_ref = post.source_chat_username or post.source_chat_id
                if not source_ref or not post.source_message_id:
                    raise ValueError(
                        "Режим Forward невозможен: у поста нет оригинального источника."
                    )
                await bot.forward_message(
                    chat_id=chat.tg_chat_id,
                    from_chat_id=source_ref,
                    message_id=post.source_message_id,
                )
                return

            parse_mode = "HTML" if post.parse_mode == "HTML" else None
            raw_text = post.text or ""
            final_text = append_promo_footer(raw_text, post.parse_mode) if include_promo else raw_text
            media_items: list[tuple] = []
            for m in sorted(post.media, key=lambda x: x.position):
                restored = await ensure_media_file(m)
                if restored and restored.exists():
                    media_items.append((m, str(restored)))

            if not media_items:
                if not final_text.strip():
                    raise ValueError("Пост пуст: нет ни текста, ни медиа.")
                await bot.send_message(
                    chat_id=chat.tg_chat_id,
                    text=final_text,
                    parse_mode=parse_mode,
                )
            elif len(media_items) == 1:
                m, path_str = media_items[0]
                file = FSInputFile(path_str, filename=m.file_name)
                caption = final_text or None
                if m.media_type == "photo":
                    await bot.send_photo(chat.tg_chat_id, photo=file, caption=caption, parse_mode=parse_mode)
                elif m.media_type == "video":
                    await bot.send_video(chat.tg_chat_id, video=file, caption=caption, parse_mode=parse_mode)
                elif m.media_type == "animation":
                    await bot.send_animation(chat.tg_chat_id, animation=file, caption=caption, parse_mode=parse_mode)
                else:
                    await bot.send_document(chat.tg_chat_id, document=file, caption=caption, parse_mode=parse_mode)
            else:
                group = []
                for idx, (m, path_str) in enumerate(media_items):
                    file = FSInputFile(path_str, filename=m.file_name)
                    cap = (final_text or None) if idx == 0 else None
                    pm = parse_mode if idx == 0 else None
                    if m.media_type == "photo":
                        group.append(InputMediaPhoto(media=file, caption=cap, parse_mode=pm))
                    elif m.media_type == "video":
                        group.append(InputMediaVideo(media=file, caption=cap, parse_mode=pm))
                    else:
                        group.append(InputMediaDocument(media=file, caption=cap, parse_mode=pm))
                await bot.send_media_group(chat_id=chat.tg_chat_id, media=group)
        finally:
            await bot.session.close()


bot_sender = BotSenderService()
