from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user_id
from app.database import get_db
from app.models import Account, Chat
from app.schemas import (
    AccountOut,
    BotAccountCreate,
    UserbotLoginResult,
    UserbotStartLoginRequest,
    UserbotStartLoginResponse,
    UserbotVerifyCodeRequest,
    UserbotVerifyPasswordRequest,
)
from app.security import encrypt_secret
from app.services.bot_sender import bot_sender
from app.services.userbot_manager import userbot_manager

router = APIRouter(prefix="/api/accounts", tags=["accounts"], dependencies=[Depends(get_current_user_id)])


@router.get("", response_model=list[AccountOut])
async def list_accounts(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Account).order_by(Account.created_at.desc()))
    return list(result.scalars().all())


@router.post("/bot", response_model=AccountOut)
async def add_bot_account(payload: BotAccountCreate, db: AsyncSession = Depends(get_db)):
    try:
        info = await bot_sender.validate_token(payload.token)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Неверный токен бота: {exc}")

    account = Account(
        account_type="bot",
        label=payload.label or info["label"],
        telegram_id=info["telegram_id"],
        username=info["username"],
        encrypted_credentials=encrypt_secret(payload.token.strip()),
        is_active=True,
    )
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return account


@router.post("/userbot/start-login", response_model=UserbotStartLoginResponse)
async def userbot_start_login(payload: UserbotStartLoginRequest):
    try:
        login_token, delivery_hint = await userbot_manager.start_login(payload.phone.strip())
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return UserbotStartLoginResponse(
        login_token=login_token,
        message=delivery_hint,
    )


@router.post("/userbot/verify-code", response_model=UserbotLoginResult)
async def userbot_verify_code(payload: UserbotVerifyCodeRequest, db: AsyncSession = Depends(get_db)):
    try:
        status_str, data = await userbot_manager.verify_code(payload.login_token, payload.code)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if status_str == "password_required":
        return UserbotLoginResult(
            status="password_required",
            message="На аккаунте включена двухфакторная аутентификация (2FA). Введите облачный пароль.",
        )

    assert data is not None
    account = Account(
        account_type="userbot",
        label=data["label"],
        telegram_id=data["telegram_id"],
        username=data["username"],
        phone=data["phone"],
        encrypted_credentials=data["encrypted_credentials"],
        is_active=True,
    )
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return UserbotLoginResult(status="authorized", account=AccountOut.model_validate(account), message="Аккаунт подключён!")


@router.post("/userbot/verify-password", response_model=UserbotLoginResult)
async def userbot_verify_password(payload: UserbotVerifyPasswordRequest, db: AsyncSession = Depends(get_db)):
    try:
        data = await userbot_manager.verify_password(payload.login_token, payload.password)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    account = Account(
        account_type="userbot",
        label=data["label"],
        telegram_id=data["telegram_id"],
        username=data["username"],
        phone=data["phone"],
        encrypted_credentials=data["encrypted_credentials"],
        is_active=True,
    )
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return UserbotLoginResult(status="authorized", account=AccountOut.model_validate(account), message="Аккаунт подключён!")


@router.post("/{account_id}/sync-chats")
async def sync_account_chats(account_id: int, db: AsyncSession = Depends(get_db)):
    account = await db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Аккаунт не найден")

    if account.account_type != "userbot":
        raise HTTPException(
            status_code=400,
            detail="Автосинхронизация чатов доступна для Userbot-аккаунтов. Для ботов добавляйте каналы вручную по @username или ID.",
        )

    try:
        dialogs = await userbot_manager.fetch_dialogs(account)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Ошибка синхронизации чатов: {exc}")

    existing_res = await db.execute(select(Chat).where(Chat.account_id == account.id))
    existing_map = {c.tg_chat_id: c for c in existing_res.scalars().all()}

    added = 0
    updated = 0
    for d in dialogs:
        chat = existing_map.get(d["tg_chat_id"])
        if chat:
            chat.title = d["title"]
            chat.username = d["username"]
            chat.chat_type = d["chat_type"]
            chat.access_hash = d["access_hash"]
            updated += 1
        else:
            db.add(
                Chat(
                    account_id=account.id,
                    tg_chat_id=d["tg_chat_id"],
                    access_hash=d["access_hash"],
                    title=d["title"],
                    username=d["username"],
                    chat_type=d["chat_type"],
                    status="active",
                )
            )
            added += 1

    await db.commit()
    return {"synced": len(dialogs), "added": added, "updated": updated}


@router.patch("/{account_id}/toggle", response_model=AccountOut)
async def toggle_account(account_id: int, db: AsyncSession = Depends(get_db)):
    account = await db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Аккаунт не найден")
    account.is_active = not account.is_active
    await db.commit()
    await db.refresh(account)
    return account


@router.delete("/{account_id}")
async def delete_account(account_id: int, db: AsyncSession = Depends(get_db)):
    account = await db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Аккаунт не найден")
    if account.account_type == "userbot":
        await userbot_manager.disconnect_account(account.id)
    await db.delete(account)
    await db.commit()
    return {"ok": True}
