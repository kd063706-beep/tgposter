from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user_id
from app.database import get_db
from app.models import Account, Chat, ChatFolder
from app.schemas import ChatOut, FolderCreate, FolderOut, FolderUpdate, ManualChatCreate
from app.services.bot_sender import bot_sender
from app.services.userbot_manager import userbot_manager

router = APIRouter(prefix="/api", tags=["chats"], dependencies=[Depends(get_current_user_id)])


def _chat_to_out(chat: Chat) -> ChatOut:
    return ChatOut(
        id=chat.id,
        account_id=chat.account_id,
        tg_chat_id=chat.tg_chat_id,
        title=chat.title,
        username=chat.username,
        chat_type=chat.chat_type,
        status=chat.status,
        cooldown_until=chat.cooldown_until,
        last_error=chat.last_error,
        updated_at=chat.updated_at,
        folder_ids=[f.id for f in chat.folders],
    )


@router.get("/chats", response_model=list[ChatOut])
async def list_chats(account_id: int | None = None, db: AsyncSession = Depends(get_db)):
    stmt = select(Chat).options(selectinload(Chat.folders)).order_by(Chat.title.asc())
    if account_id is not None:
        stmt = stmt.where(Chat.account_id == account_id)
    chats = (await db.execute(stmt)).scalars().all()
    return [_chat_to_out(c) for c in chats]


@router.post("/chats/manual", response_model=ChatOut)
async def add_chat_manual(payload: ManualChatCreate, db: AsyncSession = Depends(get_db)):
    account = await db.get(Account, payload.account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Аккаунт не найден")

    ref = payload.chat_ref.strip()
    try:
        if account.account_type == "bot":
            info = await bot_sender.resolve_chat(account, ref)
        else:
            info = await userbot_manager.resolve_chat(account, ref)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Не удалось найти чат '{ref}': {exc}")

    existing_stmt = (
        select(Chat)
        .options(selectinload(Chat.folders))
        .where(Chat.account_id == account.id, Chat.tg_chat_id == info["tg_chat_id"])
    )
    chat = (await db.execute(existing_stmt)).scalar_one_or_none()
    if chat:
        chat.title = info["title"]
        chat.username = info["username"]
        chat.chat_type = info["chat_type"]
        chat.status = "active"
        chat.cooldown_until = None
        chat.last_error = None
    else:
        chat = Chat(
            account_id=account.id,
            tg_chat_id=info["tg_chat_id"],
            access_hash=info["access_hash"],
            title=info["title"],
            username=info["username"],
            chat_type=info["chat_type"],
            status="active",
        )
        db.add(chat)
    await db.commit()

    refreshed = (
        await db.execute(
            select(Chat).options(selectinload(Chat.folders)).where(Chat.id == chat.id)
        )
    ).scalar_one()
    return _chat_to_out(refreshed)


@router.post("/chats/reset-all-statuses")
async def reset_all_chat_statuses(db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        update(Chat)
        .where(Chat.status != "active")
        .values(status="active", cooldown_until=None, last_error=None)
    )
    await db.commit()
    return {"ok": True, "reset": res.rowcount or 0}


@router.post("/chats/{chat_id}/reset-status", response_model=ChatOut)
async def reset_chat_status(chat_id: int, db: AsyncSession = Depends(get_db)):
    chat = (
        await db.execute(select(Chat).options(selectinload(Chat.folders)).where(Chat.id == chat_id))
    ).scalar_one_or_none()
    if not chat:
        raise HTTPException(status_code=404, detail="Чат не найден")
    chat.status = "active"
    chat.cooldown_until = None
    chat.last_error = None
    await db.commit()
    await db.refresh(chat)
    return _chat_to_out(chat)


class BulkDeleteChatsRequest(BaseModel):
    chat_ids: list[int] = Field(..., min_length=1)


@router.post("/chats/bulk-delete")
async def bulk_delete_chats(payload: BulkDeleteChatsRequest, db: AsyncSession = Depends(get_db)):
    res = await db.execute(delete(Chat).where(Chat.id.in_(payload.chat_ids)))
    await db.commit()
    return {"ok": True, "deleted": res.rowcount or 0}


@router.delete("/chats/{chat_id}")
async def delete_chat(chat_id: int, db: AsyncSession = Depends(get_db)):
    chat = await db.get(Chat, chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Чат не найден")
    await db.delete(chat)
    await db.commit()
    return {"ok": True}


# === Folders (Presets) ===

@router.get("/folders", response_model=list[FolderOut])
async def list_folders(db: AsyncSession = Depends(get_db)):
    folders = (
        await db.execute(select(ChatFolder).options(selectinload(ChatFolder.chats)).order_by(ChatFolder.name.asc()))
    ).scalars().all()
    return [
        FolderOut(
            id=f.id,
            name=f.name,
            chat_ids=[c.id for c in f.chats],
            created_at=f.created_at,
        )
        for f in folders
    ]


@router.post("/folders", response_model=FolderOut)
async def create_folder(payload: FolderCreate, db: AsyncSession = Depends(get_db)):
    existing = (await db.execute(select(ChatFolder).where(ChatFolder.name == payload.name.strip()))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="Папка с таким названием уже существует")

    chats: list[Chat] = []
    if payload.chat_ids:
        chats = list((await db.execute(select(Chat).where(Chat.id.in_(payload.chat_ids)))).scalars().all())

    folder = ChatFolder(name=payload.name.strip(), chats=chats)
    db.add(folder)
    await db.commit()
    await db.refresh(folder)
    return FolderOut(
        id=folder.id,
        name=folder.name,
        chat_ids=[c.id for c in chats],
        created_at=folder.created_at,
    )


@router.patch("/folders/{folder_id}", response_model=FolderOut)
async def update_folder(folder_id: int, payload: FolderUpdate, db: AsyncSession = Depends(get_db)):
    folder = (
        await db.execute(select(ChatFolder).options(selectinload(ChatFolder.chats)).where(ChatFolder.id == folder_id))
    ).scalar_one_or_none()
    if not folder:
        raise HTTPException(status_code=404, detail="Папка не найдена")

    if payload.name is not None:
        folder.name = payload.name.strip()
    if payload.chat_ids is not None:
        chats = list((await db.execute(select(Chat).where(Chat.id.in_(payload.chat_ids)))).scalars().all()) if payload.chat_ids else []
        folder.chats = chats

    await db.commit()
    await db.refresh(folder)
    return FolderOut(
        id=folder.id,
        name=folder.name,
        chat_ids=[c.id for c in folder.chats],
        created_at=folder.created_at,
    )


@router.delete("/folders/{folder_id}")
async def delete_folder(folder_id: int, db: AsyncSession = Depends(get_db)):
    folder = await db.get(ChatFolder, folder_id)
    if not folder:
        raise HTTPException(status_code=404, detail="Папка не найдена")
    await db.delete(folder)
    await db.commit()
    return {"ok": True}
