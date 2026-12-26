from fastapi import Header, HTTPException, status

from app.config import settings
from app.security import is_user_allowed, verify_telegram_init_data


async def get_current_user_id(
    x_telegram_init_data: str | None = Header(default=None, alias="X-Telegram-Init-Data"),
) -> int:
    if settings.dev_mode and not x_telegram_init_data:
        return settings.dev_user_id or next(iter(settings.allowed_ids_set), 1)

    if not x_telegram_init_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Отсутствуют данные авторизации Telegram Mini App (X-Telegram-Init-Data).",
        )

    user = verify_telegram_init_data(x_telegram_init_data, settings.panel_bot_token)
    if not user or "id" not in user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Недействительная подпись Telegram WebApp.",
        )

    user_id = int(user["id"])
    if not is_user_allowed(user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Доступ запрещён. Ваш Telegram ID не в списке разрешённых.",
        )

    return user_id
