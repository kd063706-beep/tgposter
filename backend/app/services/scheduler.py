import asyncio
import logging
import random
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import async_session_factory
from app.models import Account, Campaign, CampaignPost, Chat, ChatFolder, Post, SendLog
from app.services.bot_sender import bot_sender
from app.services.error_classifier import classify_send_error
from app.services.userbot_manager import userbot_manager

logger = logging.getLogger(__name__)

NotifierFn = Callable[[str], Awaitable[None]]
SenderFn = Callable[[Account, Chat, Post], Awaitable[None]]
SleepFn = Callable[[float], Awaitable[None]]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def select_posts_for_cycle(
    posts: list[Post],
    rotation_mode: str,
    last_post_index: int,
) -> tuple[list[Post], int]:
    if not posts:
        return [], last_post_index

    if rotation_mode == "all":
        return list(posts), last_post_index

    if rotation_mode == "random":
        chosen = random.choice(posts)
        return [chosen], last_post_index

    # Default: round_robin
    next_idx = (last_post_index + 1) % len(posts)
    return [posts[next_idx]], next_idx


def compute_next_run(
    now: datetime,
    interval_minutes: int,
    jitter_minutes: int = 0,
) -> datetime:
    delta_min = interval_minutes
    if jitter_minutes > 0:
        delta_min += random.randint(-jitter_minutes, jitter_minutes)
    delta_min = max(1, delta_min)
    return now + timedelta(minutes=delta_min)


async def default_sender(account: Account, chat: Chat, post: Post, include_promo: bool = True) -> None:
    if account.account_type == "userbot":
        await userbot_manager.send_post(account, chat, post, include_promo=include_promo)
    elif account.account_type == "bot":
        await bot_sender.send_post(account, chat, post, include_promo=include_promo)
    else:
        raise ValueError(f"Неизвестный тип аккаунта: {account.account_type}")


async def run_campaign_once(
    session: AsyncSession,
    campaign_id: int,
    notifier: NotifierFn | None = None,
    sender_fn: SenderFn = default_sender,
    sleep_fn: SleepFn = asyncio.sleep,
) -> dict:
    stmt = (
        select(Campaign)
        .where(Campaign.id == campaign_id)
        .options(
            selectinload(Campaign.campaign_posts)
            .selectinload(CampaignPost.post)
            .selectinload(Post.media),
            selectinload(Campaign.chats).selectinload(Chat.account),
            selectinload(Campaign.folders)
            .selectinload(ChatFolder.chats)
            .selectinload(Chat.account),
        )
    )
    campaign = (await session.execute(stmt)).scalar_one_or_none()
    if not campaign:
        return {"sent": 0, "skipped_temp": 0, "failed_perm": 0}

    now = utcnow()
    ordered_posts = [
        cp.post for cp in sorted(campaign.campaign_posts, key=lambda x: x.position) if cp.post
    ]
    selected_posts, new_index = select_posts_for_cycle(
        ordered_posts,
        campaign.rotation_mode,
        campaign.last_post_index,
    )
    campaign.last_post_index = new_index
    campaign.last_run_at = now
    campaign.next_run_at = compute_next_run(now, campaign.interval_minutes, campaign.jitter_minutes)

    # Deduplicate target chats across direct chats and folders
    target_chats_map: dict[int, Chat] = {}
    for ch in campaign.chats:
        target_chats_map[ch.id] = ch
    for folder in campaign.folders:
        for ch in folder.chats:
            target_chats_map[ch.id] = ch
    target_chats = list(target_chats_map.values())

    stats = {"sent": 0, "skipped_temp": 0, "failed_perm": 0}

    if not selected_posts or not target_chats:
        await session.commit()
        return stats

    delay_min = max(0, campaign.delay_min_sec)
    delay_max = max(delay_min, campaign.delay_max_sec)

    for idx, chat in enumerate(target_chats):
        current_time = utcnow()
        cooldown_until = _as_utc(chat.cooldown_until)

        # Skip permanently problematic chats until user manually resets them
        if chat.status == "problem":
            stats["failed_perm"] += 1
            session.add(
                SendLog(
                    campaign_id=campaign.id,
                    post_id=selected_posts[0].id,
                    account_id=chat.account_id,
                    chat_id=chat.id,
                    chat_title=chat.title,
                    status="failed_perm",
                    error_message=f"Чат помечен проблемным (пропущен): {chat.last_error or 'нет прав'}",
                )
            )
            continue

        # Smart cooldown check
        if chat.status == "cooldown" and cooldown_until and cooldown_until > current_time:
            remaining = int((cooldown_until - current_time).total_seconds())
            stats["skipped_temp"] += 1
            session.add(
                SendLog(
                    campaign_id=campaign.id,
                    post_id=selected_posts[0].id,
                    account_id=chat.account_id,
                    chat_id=chat.id,
                    chat_title=chat.title,
                    status="skipped_temp",
                    error_message=f"Пропущен (временный лимит, осталось ~{remaining} сек)",
                )
            )
            continue

        # Cooldown expired -> automatically re-enable
        if chat.status == "cooldown":
            chat.status = "active"
            chat.cooldown_until = None

        account = chat.account
        if not account or not account.is_active:
            stats["skipped_temp"] += 1
            session.add(
                SendLog(
                    campaign_id=campaign.id,
                    post_id=selected_posts[0].id,
                    account_id=chat.account_id,
                    chat_id=chat.id,
                    chat_title=chat.title,
                    status="skipped_temp",
                    error_message="Отправитель (аккаунт/бот) отключён",
                )
            )
            continue

        for post in selected_posts:
            try:
                if sender_fn is default_sender:
                    await default_sender(account, chat, post, include_promo=campaign.add_promo_footer)
                else:
                    await sender_fn(account, chat, post)
                chat.status = "active"
                chat.cooldown_until = None
                chat.last_error = None
                stats["sent"] += 1
                session.add(
                    SendLog(
                        campaign_id=campaign.id,
                        post_id=post.id,
                        account_id=account.id,
                        chat_id=chat.id,
                        chat_title=chat.title,
                        status="sent",
                    )
                )
            except Exception as exc:
                classified = classify_send_error(exc)
                chat.last_error = classified.reason
                if classified.kind == "temporary":
                    chat.status = "cooldown"
                    chat.cooldown_until = utcnow() + timedelta(seconds=classified.cooldown_seconds)
                    stats["skipped_temp"] += 1
                    session.add(
                        SendLog(
                            campaign_id=campaign.id,
                            post_id=post.id,
                            account_id=account.id,
                            chat_id=chat.id,
                            chat_title=chat.title,
                            status="skipped_temp",
                            error_message=classified.reason,
                        )
                    )
                else:
                    chat.status = "problem"
                    chat.cooldown_until = None
                    stats["failed_perm"] += 1
                    session.add(
                        SendLog(
                            campaign_id=campaign.id,
                            post_id=post.id,
                            account_id=account.id,
                            chat_id=chat.id,
                            chat_title=chat.title,
                            status="failed_perm",
                            error_message=classified.reason,
                        )
                    )
                    if notifier:
                        alert = (
                            f"⚠️ <b>Проблема с отправкой в чат</b>\n"
                            f"Кампания: <b>{campaign.name}</b>\n"
                            f"Чат: <b>{chat.title}</b> (<code>{chat.tg_chat_id}</code>)\n"
                            f"Причина: {classified.reason}\n\n"
                            f"Чат помечен проблемным и будет пропускаться, пока вы не сбросите его статус в Mini App."
                        )
                        try:
                            await notifier(alert)
                        except Exception as notify_err:
                            logger.warning("Failed to send bot alert: %s", notify_err)
                # Stop sending further posts to this chat in the current cycle
                break

        await session.commit()

        # Anti-ban random delay between different chats
        if idx < len(target_chats) - 1 and delay_max > 0:
            pause = random.uniform(delay_min, delay_max)
            await sleep_fn(pause)

    await session.commit()
    return stats


class CampaignScheduler:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._running_campaigns: set[int] = set()
        self._notifier: NotifierFn | None = None
        self._stop_event = asyncio.Event()

    def set_notifier(self, notifier: NotifierFn) -> None:
        self._notifier = notifier

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._loop(), name="campaign-scheduler")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def trigger_now(self, campaign_id: int) -> dict:
        if campaign_id in self._running_campaigns:
            raise RuntimeError("Кампания уже выполняется прямо сейчас.")
        self._running_campaigns.add(campaign_id)
        try:
            async with async_session_factory() as session:
                return await run_campaign_once(session, campaign_id, notifier=self._notifier)
        finally:
            self._running_campaigns.discard(campaign_id)

    async def _loop(self) -> None:
        logger.info("Campaign scheduler started (poll=%ss)", settings.scheduler_poll_seconds)
        while not self._stop_event.is_set():
            try:
                await self._tick()
            except Exception as exc:
                logger.exception("Scheduler tick error: %s", exc)
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=settings.scheduler_poll_seconds,
                )
            except asyncio.TimeoutError:
                pass

    async def _tick(self) -> None:
        now = utcnow()
        async with async_session_factory() as session:
            result = await session.execute(
                select(Campaign.id, Campaign.next_run_at).where(Campaign.is_active.is_(True))
            )
            due_ids = [
                cid
                for cid, next_run in result.all()
                if (next_run is None or _as_utc(next_run) <= now)
                and cid not in self._running_campaigns
            ]

        for cid in due_ids:
            asyncio.create_task(self._run_safe(cid))

    async def _run_safe(self, campaign_id: int) -> None:
        self._running_campaigns.add(campaign_id)
        try:
            async with async_session_factory() as session:
                stats = await run_campaign_once(session, campaign_id, notifier=self._notifier)
                logger.info("Campaign %s cycle finished: %s", campaign_id, stats)
        except Exception as exc:
            logger.exception("Campaign %s run failed: %s", campaign_id, exc)
        finally:
            self._running_campaigns.discard(campaign_id)


campaign_scheduler = CampaignScheduler()
