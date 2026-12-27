import asyncio
import logging
import secrets
from dataclasses import dataclass
from pathlib import Path

from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError
from telethon.sessions import StringSession
from telethon.tl.functions.messages import GetDialogFiltersRequest
from telethon.tl.types import (
    Channel,
    Chat as TgChat,
    DialogFilter,
    DialogFilterChatlist,
    InputPeerChannel,
    InputPeerChat,
    User,
)

from app.config import settings
from app.models import Account, Chat, Post
from app.security import decrypt_secret, encrypt_secret
from app.services.media_storage import ensure_media_file
from app.services.post_formatter import append_promo_footer

logger = logging.getLogger(__name__)


@dataclass
class PendingLogin:
    client: TelegramClient
    phone: str
    phone_code_hash: str


class UserbotManager:
    """
    Manages Telethon userbot clients:
    - Interactive 3-step login (phone -> code -> optional 2FA password)
    - Active client pool keyed by Account.id
    - Dialog synchronization
    - Post sending (copy text/media/album or forward)
    """

    def __init__(self) -> None:
        self._clients: dict[int, TelegramClient] = {}
        self._pending_logins: dict[str, PendingLogin] = {}
        self._lock = asyncio.Lock()

    def _ensure_api_creds(self) -> None:
        if not settings.telegram_api_id or not settings.telegram_api_hash:
            raise RuntimeError(
                "TELEGRAM_API_ID и TELEGRAM_API_HASH не заданы в .env (получите на my.telegram.org)"
            )

    async def start_login(self, phone: str) -> tuple[str, str]:
        self._ensure_api_creds()
        clean_phone = "".join(ch for ch in phone.strip() if ch.isdigit() or ch == "+")
        if not clean_phone.startswith("+"):
            clean_phone = "+" + clean_phone

        client = TelegramClient(
            StringSession(),
            settings.telegram_api_id,
            settings.telegram_api_hash,
            device_model="Desktop",
            system_version="Windows 11",
            app_version="5.9.0",
            lang_code="ru",
            system_lang_code="ru-RU",
        )
        await client.connect()
        sent = await client.send_code_request(clean_phone)
        delivery_type = type(sent.type).__name__
        logger.info("Telegram send_code_request for %s -> %s", clean_phone, delivery_type)

        type_hints = {
            "SentCodeTypeApp": "Код отправлен в приложение Telegram (чат «Telegram» на телефоне/ПК — проверьте также Архив).",
            "SentCodeTypeSms": "Код отправлен по SMS на указанный номер.",
            "SentCodeTypeCall": "Telegram совершит звонок на указанный номер.",
            "SentCodeTypeFragmentSms": "Код отправлен через Fragment.",
        }
        hint = type_hints.get(delivery_type, f"Код отправлен (способ: {delivery_type}).")

        token = secrets.token_urlsafe(24)
        self._pending_logins[token] = PendingLogin(
            client=client,
            phone=clean_phone,
            phone_code_hash=sent.phone_code_hash,
        )
        return token, hint

    async def verify_code(self, login_token: str, code: str) -> tuple[str, dict | None]:
        pending = self._pending_logins.get(login_token)
        if not pending:
            raise ValueError("Сессия входа истекла или не найдена. Начните вход заново.")
        try:
            await pending.client.sign_in(
                phone=pending.phone,
                code=code.strip(),
                phone_code_hash=pending.phone_code_hash,
            )
        except SessionPasswordNeededError:
            return "password_required", None

        return "authorized", await self._finalize_login(login_token)

    async def verify_password(self, login_token: str, password: str) -> dict:
        pending = self._pending_logins.get(login_token)
        if not pending:
            raise ValueError("Сессия входа истекла или не найдена. Начните вход заново.")
        await pending.client.sign_in(password=password)
        return await self._finalize_login(login_token)

    async def _finalize_login(self, login_token: str) -> dict:
        pending = self._pending_logins.pop(login_token)
        me = await pending.client.get_me()
        session_str = pending.client.session.save()
        await pending.client.disconnect()

        full_name = " ".join(filter(None, [getattr(me, "first_name", ""), getattr(me, "last_name", "")])).strip()
        label = full_name or (f"@{me.username}" if getattr(me, "username", None) else pending.phone)

        return {
            "telegram_id": me.id,
            "username": getattr(me, "username", None),
            "phone": pending.phone,
            "label": label,
            "encrypted_credentials": encrypt_secret(session_str),
        }

    async def get_client(self, account: Account) -> TelegramClient:
        self._ensure_api_creds()
        async with self._lock:
            client = self._clients.get(account.id)
            if client and client.is_connected():
                return client

            session_str = decrypt_secret(account.encrypted_credentials)
            client = TelegramClient(
                StringSession(session_str),
                settings.telegram_api_id,
                settings.telegram_api_hash,
            )
            await client.connect()
            if not await client.is_user_authorized():
                await client.disconnect()
                raise RuntimeError(f"Сессия аккаунта '{account.label}' не авторизована. Переподключите аккаунт.")
            self._clients[account.id] = client
            return client

    async def disconnect_account(self, account_id: int) -> None:
        async with self._lock:
            client = self._clients.pop(account_id, None)
            if client:
                await client.disconnect()

    async def shutdown(self) -> None:
        async with self._lock:
            for client in self._clients.values():
                try:
                    await client.disconnect()
                except Exception:
                    pass
            self._clients.clear()
            for pending in self._pending_logins.values():
                try:
                    await pending.client.disconnect()
                except Exception:
                    pass
            self._pending_logins.clear()

    async def fetch_dialogs(self, account: Account) -> list[dict]:
        client = await self.get_client(account)
        dialogs = await client.get_dialogs(limit=500)
        result: list[dict] = []
        for dialog in dialogs:
            entity = dialog.entity
            if isinstance(entity, Channel):
                chat_type = "supergroup" if getattr(entity, "megagroup", False) else "channel"
                tg_chat_id = int(f"-100{entity.id}")
                access_hash = getattr(entity, "access_hash", None)
                username = getattr(entity, "username", None)
            elif isinstance(entity, TgChat):
                chat_type = "group"
                tg_chat_id = -int(entity.id)
                access_hash = None
                username = None
            elif isinstance(entity, User):
                # Skip bots/private users by default unless Saved Messages? Actually include groups/channels only
                continue
            else:
                continue

            result.append(
                {
                    "tg_chat_id": tg_chat_id,
                    "access_hash": access_hash,
                    "title": dialog.name or f"Chat {tg_chat_id}",
                    "username": username,
                    "chat_type": chat_type,
                }
            )
        return result

    async def fetch_telegram_folders(self, account: Account) -> list[dict]:
        """
        Fetches native Telegram folders (DialogFilter / DialogFilterChatlist) from the account
        and resolves every group/channel inside each folder's include_peers.
        """
        client = await self.get_client(account)
        # Warm entity cache with dialogs so peer resolution is fast and reliable
        dialogs = await client.get_dialogs(limit=500)
        entity_by_tg_id: dict[int, dict] = {}
        for d in dialogs:
            ent = d.entity
            if isinstance(ent, Channel):
                tid = int(f"-100{ent.id}")
                entity_by_tg_id[tid] = {
                    "tg_chat_id": tid,
                    "access_hash": getattr(ent, "access_hash", None),
                    "title": d.name or f"Chat {tid}",
                    "username": getattr(ent, "username", None),
                    "chat_type": "supergroup" if getattr(ent, "megagroup", False) else "channel",
                }
            elif isinstance(ent, TgChat):
                tid = -int(ent.id)
                entity_by_tg_id[tid] = {
                    "tg_chat_id": tid,
                    "access_hash": None,
                    "title": d.name or f"Chat {tid}",
                    "username": None,
                    "chat_type": "group",
                }

        raw_filters = await client(GetDialogFiltersRequest())
        filters_list = getattr(raw_filters, "filters", raw_filters)

        folders: list[dict] = []
        for flt in filters_list:
            if not isinstance(flt, (DialogFilter, DialogFilterChatlist)):
                continue

            # Title can be str or TextWithEntities (in newer TL layers)
            raw_title = getattr(flt, "title", "")
            title = getattr(raw_title, "text", raw_title)
            title = str(title).strip()
            if not title:
                continue

            chats_in_folder: list[dict] = []
            seen_ids: set[int] = set()

            for peer in getattr(flt, "include_peers", []) or []:
                tid: int | None = None
                if isinstance(peer, InputPeerChannel):
                    tid = int(f"-100{peer.channel_id}")
                elif isinstance(peer, InputPeerChat):
                    tid = -int(peer.chat_id)
                else:
                    continue

                if tid in seen_ids:
                    continue
                seen_ids.add(tid)

                if tid in entity_by_tg_id:
                    chats_in_folder.append(entity_by_tg_id[tid])
                else:
                    try:
                        ent = await client.get_entity(peer)
                        if isinstance(ent, Channel):
                            chats_in_folder.append(
                                {
                                    "tg_chat_id": tid,
                                    "access_hash": getattr(ent, "access_hash", None),
                                    "title": getattr(ent, "title", f"Chat {tid}"),
                                    "username": getattr(ent, "username", None),
                                    "chat_type": "supergroup" if getattr(ent, "megagroup", False) else "channel",
                                }
                            )
                        elif isinstance(ent, TgChat):
                            chats_in_folder.append(
                                {
                                    "tg_chat_id": tid,
                                    "access_hash": None,
                                    "title": getattr(ent, "title", f"Chat {tid}"),
                                    "username": None,
                                    "chat_type": "group",
                                }
                            )
                    except Exception as exc:
                        logger.warning("Could not resolve peer %s in folder %s: %s", tid, title, exc)

            if chats_in_folder:
                folders.append({"name": title, "chats": chats_in_folder})

        return folders

    async def resolve_chat(self, account: Account, chat_ref: str) -> dict:
        client = await self.get_client(account)
        ref: int | str = int(chat_ref) if chat_ref.lstrip("-").isdigit() else chat_ref
        entity = await client.get_entity(ref)
        if isinstance(entity, Channel):
            chat_type = "supergroup" if getattr(entity, "megagroup", False) else "channel"
            tg_chat_id = int(f"-100{entity.id}")
            title = getattr(entity, "title", str(tg_chat_id))
            access_hash = getattr(entity, "access_hash", None)
            username = getattr(entity, "username", None)
        elif isinstance(entity, TgChat):
            chat_type = "group"
            tg_chat_id = -int(entity.id)
            title = getattr(entity, "title", str(tg_chat_id))
            access_hash = None
            username = None
        else:
            tg_chat_id = int(entity.id)
            title = getattr(entity, "first_name", str(tg_chat_id))
            chat_type = "private"
            access_hash = getattr(entity, "access_hash", None)
            username = getattr(entity, "username", None)

        return {
            "tg_chat_id": tg_chat_id,
            "access_hash": access_hash,
            "title": title,
            "username": username,
            "chat_type": chat_type,
        }

    async def send_post(self, account: Account, chat: Chat, post: Post, include_promo: bool = True) -> None:
        client = await self.get_client(account)
        target = chat.username if chat.username else chat.tg_chat_id
        try:
            entity = await client.get_input_entity(chat.tg_chat_id)
        except Exception:
            entity = await client.get_input_entity(target)

        if post.publish_mode == "forward":
            source_ref = post.source_chat_username or post.source_chat_id
            if not source_ref or not post.source_message_id:
                raise ValueError(
                    "Режим Forward невозможен: у поста нет оригинального источника (перешлите пост из публичного канала/чата)."
                )
            from_entity = await client.get_input_entity(source_ref)
            await client.forward_messages(entity, post.source_message_id, from_entity)
            return

        # Copy mode: text, single media, or album
        parse_mode = "html" if post.parse_mode == "HTML" else None
        raw_text = post.text or ""
        final_text = append_promo_footer(raw_text, post.parse_mode) if include_promo else raw_text
        media_paths: list[str] = []
        for m in sorted(post.media, key=lambda x: x.position):
            restored = await ensure_media_file(m)
            if restored and restored.exists():
                media_paths.append(str(restored))

        if not media_paths:
            if not final_text.strip():
                raise ValueError("Пост пуст: нет ни текста, ни медиа.")
            await client.send_message(entity, final_text, parse_mode=parse_mode)
        elif len(media_paths) == 1:
            await client.send_file(
                entity,
                file=media_paths[0],
                caption=final_text or None,
                parse_mode=parse_mode,
            )
        else:
            # Telethon natively sends a list of files as a media group (album)
            await client.send_file(
                entity,
                file=media_paths,
                caption=final_text or None,
                parse_mode=parse_mode,
            )


userbot_manager = UserbotManager()
