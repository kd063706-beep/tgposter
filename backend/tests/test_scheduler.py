from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.models import Account, Campaign, CampaignPost, Chat, Post, SendLog
from app.services.scheduler import run_campaign_once, select_posts_for_cycle


class SlowModeWaitError(Exception):
    def __init__(self, seconds: int):
        self.seconds = seconds
        super().__init__(f"SlowModeWait {seconds} seconds")


class ChatWriteForbiddenError(Exception):
    pass


@pytest.mark.asyncio
async def test_smart_skip_temporary_and_permanent_errors():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)

    alerts: list[str] = []

    async def fake_notifier(msg: str):
        alerts.append(msg)

    async def no_sleep(_sec: float):
        return None

    async with Session() as session:
        acc = Account(
            account_type="userbot",
            label="Test User",
            encrypted_credentials="dummy",
            is_active=True,
        )
        session.add(acc)
        await session.flush()

        c_ok = Chat(account_id=acc.id, tg_chat_id=-1001, title="OK Chat", status="active")
        c_slow = Chat(account_id=acc.id, tg_chat_id=-1002, title="Slow Chat", status="active")
        c_ban = Chat(account_id=acc.id, tg_chat_id=-1003, title="Banned Chat", status="active")
        session.add_all([c_ok, c_slow, c_ban])

        p1 = Post(title="Post 1", text="Hello 1")
        p2 = Post(title="Post 2", text="Hello 2")
        session.add_all([p1, p2])
        await session.flush()

        camp = Campaign(
            name="Test Campaign",
            is_active=True,
            interval_minutes=30,
            jitter_minutes=0,
            delay_min_sec=0,
            delay_max_sec=0,
            rotation_mode="round_robin",
            chats=[c_ok, c_slow, c_ban],
        )
        session.add(camp)
        await session.flush()
        session.add_all([
            CampaignPost(campaign_id=camp.id, post_id=p1.id, position=0),
            CampaignPost(campaign_id=camp.id, post_id=p2.id, position=1),
        ])
        await session.commit()

        sent_pairs: list[tuple[int, int]] = []

        async def fake_sender(_account, chat, post):
            if chat.tg_chat_id == -1002:
                raise SlowModeWaitError(60)
            if chat.tg_chat_id == -1003:
                raise ChatWriteForbiddenError("Forbidden")
            sent_pairs.append((chat.tg_chat_id, post.id))

        # Cycle 1: Post 1 -> OK succeeds, Slow gets cooldown, Banned gets problem + alert
        stats1 = await run_campaign_once(
            session,
            camp.id,
            notifier=fake_notifier,
            sender_fn=fake_sender,
            sleep_fn=no_sleep,
        )
        assert stats1 == {"sent": 1, "skipped_temp": 1, "failed_perm": 1}
        assert sent_pairs == [(-1001, p1.id)]
        assert len(alerts) == 1
        assert "Banned Chat" in alerts[0]

        await session.refresh(c_slow)
        await session.refresh(c_ban)
        assert c_slow.status == "cooldown"
        assert c_slow.cooldown_until is not None
        assert c_ban.status == "problem"

        # Cycle 2 (immediately): Post 2 -> OK succeeds, Slow skipped without calling sender, Banned skipped without alert
        called_chats_cycle2: list[int] = []

        async def fake_sender_2(_account, chat, post):
            called_chats_cycle2.append(chat.tg_chat_id)
            sent_pairs.append((chat.tg_chat_id, post.id))

        stats2 = await run_campaign_once(
            session,
            camp.id,
            notifier=fake_notifier,
            sender_fn=fake_sender_2,
            sleep_fn=no_sleep,
        )
        assert stats2 == {"sent": 1, "skipped_temp": 1, "failed_perm": 1}
        assert called_chats_cycle2 == [-1001]
        assert sent_pairs[-1] == (-1001, p2.id)
        assert len(alerts) == 1  # No duplicate alert for already-problem chat

        # Expire Slow Chat cooldown -> Cycle 3 should automatically retry & succeed
        c_slow.cooldown_until = datetime.now(timezone.utc) - timedelta(seconds=5)
        await session.commit()

        stats3 = await run_campaign_once(
            session,
            camp.id,
            notifier=fake_notifier,
            sender_fn=fake_sender_2,
            sleep_fn=no_sleep,
        )
        assert stats3 == {"sent": 2, "skipped_temp": 0, "failed_perm": 1}
        await session.refresh(c_slow)
        assert c_slow.status == "active"

        logs = (await session.execute(select(SendLog))).scalars().all()
        assert len(logs) == 9

    await engine.dispose()


def test_post_rotation_modes():
    posts = [Post(id=1, title="A"), Post(id=2, title="B"), Post(id=3, title="C")]

    chosen1, idx1 = select_posts_for_cycle(posts, "round_robin", -1)
    assert [p.id for p in chosen1] == [1]
    assert idx1 == 0

    chosen2, idx2 = select_posts_for_cycle(posts, "round_robin", idx1)
    assert [p.id for p in chosen2] == [2]
    assert idx2 == 1

    chosen_all, _ = select_posts_for_cycle(posts, "all", idx2)
    assert [p.id for p in chosen_all] == [1, 2, 3]
