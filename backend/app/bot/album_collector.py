import asyncio
from collections import defaultdict
from collections.abc import Awaitable, Callable

from aiogram.types import Message


class AlbumCollector:
    """
    Collects Telegram messages belonging to the same media_group_id
    within a short debounce window and delivers them as a single ordered list.
    """

    def __init__(self, delay_seconds: float = 0.8) -> None:
        self.delay_seconds = delay_seconds
        self._buckets: dict[str, list[Message]] = defaultdict(list)
        self._tasks: dict[str, asyncio.Task] = {}

    async def add(
        self,
        message: Message,
        handler: Callable[[list[Message]], Awaitable[None]],
    ) -> None:
        mgid = message.media_group_id
        if not mgid:
            await handler([message])
            return

        self._buckets[mgid].append(message)
        existing = self._tasks.get(mgid)
        if existing and not existing.done():
            existing.cancel()

        async def _flush() -> None:
            await asyncio.sleep(self.delay_seconds)
            messages = self._buckets.pop(mgid, [])
            self._tasks.pop(mgid, None)
            if messages:
                messages.sort(key=lambda m: m.message_id)
                await handler(messages)

        self._tasks[mgid] = asyncio.create_task(_flush())
