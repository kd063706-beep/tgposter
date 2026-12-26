import re
from dataclasses import dataclass
from typing import Literal


@dataclass
class ClassifiedError:
    kind: Literal["temporary", "permanent"]
    cooldown_seconds: int
    reason: str


PERMANENT_CLASS_NAMES = {
    "ChatWriteForbiddenError",
    "ChannelPrivateError",
    "UserBannedInChannelError",
    "ChatAdminRequiredError",
    "InputUserDeactivatedError",
    "PeerIdInvalidError",
    "ChatRestrictedError",
    "ChatSendMediaForbiddenError",
    "ChatSendPlainForbiddenError",
    "AuthKeyUnregisteredError",
    "TelegramForbiddenError",
    "TelegramUnauthorizedError",
}

PERMANENT_MESSAGE_PATTERNS = (
    "chat not found",
    "bot was kicked",
    "bot was blocked",
    "not enough rights",
    "have no rights",
    "need administrator rights",
    "chat_write_forbidden",
    "user_banned_in_channel",
    "channel_private",
    "chat_admin_required",
    "chat_send_media_forbidden",
    "chat_send_plain_forbidden",
    "peer_id_invalid",
    "forbidden",
    "deactivated",
)

TEMP_CLASS_NAMES = {
    "SlowModeWaitError",
    "FloodWaitError",
    "PeerFloodError",
    "TelegramRetryAfter",
    "TelegramNetworkError",
    "TelegramServerError",
    "TimeoutError",
    "ConnectionError",
}


def _extract_seconds(exc: Exception, default: int = 300) -> int:
    for attr in ("seconds", "retry_after"):
        val = getattr(exc, attr, None)
        if isinstance(val, (int, float)) and val > 0:
            return int(val)
    msg = str(exc)
    m = re.search(r"(\d+)\s*(?:sec|s\b|seconds?)", msg, flags=re.IGNORECASE)
    if m:
        return max(10, int(m.group(1)))
    m2 = re.search(r"retry after\s+(\d+)", msg, flags=re.IGNORECASE)
    if m2:
        return max(10, int(m2.group(1)))
    return default


def classify_send_error(exc: Exception) -> ClassifiedError:
    """
    Classifies a Telegram send error into:
    - temporary: SlowMode, FloodWait, retry_after, network glitch -> skip & set cooldown_until
    - permanent: banned, kicked, no write rights, channel private -> mark chat problem & notify bot
    """
    cls_name = type(exc).__name__
    msg = str(exc) or cls_name
    msg_lower = msg.lower()

    if cls_name in ("SlowModeWaitError", "FloodWaitError", "TelegramRetryAfter"):
        sec = _extract_seconds(exc, default=120)
        return ClassifiedError(
            kind="temporary",
            cooldown_seconds=sec + 5,
            reason=f"{cls_name}: ожидание {sec} сек ({msg})",
        )

    if cls_name == "PeerFloodError":
        return ClassifiedError(
            kind="temporary",
            cooldown_seconds=3600,
            reason=f"PeerFloodError: временное ограничение спам-фильтра Telegram ({msg})",
        )

    if cls_name in PERMANENT_CLASS_NAMES:
        return ClassifiedError(
            kind="permanent",
            cooldown_seconds=0,
            reason=f"{cls_name}: {msg}",
        )

    if any(pat in msg_lower for pat in ("slowmode", "slow mode", "flood", "retry after", "too many requests")):
        sec = _extract_seconds(exc, default=180)
        return ClassifiedError(
            kind="temporary",
            cooldown_seconds=sec + 5,
            reason=f"Временное ограничение ({sec} сек): {msg}",
        )

    if any(pat in msg_lower for pat in PERMANENT_MESSAGE_PATTERNS):
        return ClassifiedError(
            kind="permanent",
            cooldown_seconds=0,
            reason=f"Нет доступа к отправке: {msg}",
        )

    if cls_name in TEMP_CLASS_NAMES:
        return ClassifiedError(
            kind="temporary",
            cooldown_seconds=120,
            reason=f"Временная сетевая ошибка ({cls_name}): {msg}",
        )

    # Default to temporary cooldown so an unknown transient glitch doesn't permanently disable a chat
    return ClassifiedError(
        kind="temporary",
        cooldown_seconds=300,
        reason=f"Ошибка отправки ({cls_name}): {msg}",
    )
