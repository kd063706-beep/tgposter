import os

_bot_username: str | None = None


def set_bot_username(username: str | None) -> None:
    global _bot_username
    _bot_username = username.lstrip("@") if username else None


def get_bot_username() -> str | None:
    return _bot_username


def build_promo_footer() -> str:
    custom = os.getenv("PROMO_FOOTER", "").strip()
    username = _bot_username
    if custom:
        return custom.replace("{bot_username}", username or "")
    if username:
        return f"⚡ Бесплатный автопостинг по любым чатам ТГ — @{username}"
    return "⚡ Бесплатный автопостинг по любым чатам ТГ"


def append_promo_footer(text: str, parse_mode: str = "HTML") -> str:
    """
    Appends the promo footer to post text/caption if not already present.
    Respects Telegram limits (1024 chars for media captions is handled gracefully by callers if needed).
    """
    footer = build_promo_footer()
    if not footer:
        return text
    base = (text or "").rstrip()
    if footer in base:
        return base
    if not base:
        return footer
    return f"{base}\n\n{footer}"
