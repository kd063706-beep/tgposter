import secrets
from pathlib import Path

import aiofiles
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user_id
from app.config import settings
from app.database import get_db
from app.models import Post, PostMedia
from app.schemas import PostCreate, PostMediaOut, PostOut, PostUpdate

router = APIRouter(prefix="/api/posts", tags=["posts"], dependencies=[Depends(get_current_user_id)])


def _post_to_out(post: Post) -> PostOut:
    media_out = [
        PostMediaOut(
            id=m.id,
            media_type=m.media_type,
            file_name=m.file_name,
            mime_type=m.mime_type,
            position=m.position,
            url=f"/media-file/{m.id}",
        )
        for m in sorted(post.media, key=lambda x: x.position)
    ]
    can_forward = bool((post.source_chat_id or post.source_chat_username) and post.source_message_id)
    return PostOut(
        id=post.id,
        title=post.title,
        text=post.text,
        parse_mode=post.parse_mode,
        publish_mode=post.publish_mode,
        source_chat_id=post.source_chat_id,
        source_chat_username=post.source_chat_username,
        source_message_id=post.source_message_id,
        can_forward=can_forward,
        media=media_out,
        created_at=post.created_at,
        updated_at=post.updated_at,
    )


def _guess_media_type(content_type: str | None, filename: str) -> str:
    ct = (content_type or "").lower()
    ext = Path(filename).suffix.lower()
    if ct == "image/gif" or ext == ".gif":
        return "animation"
    if ct.startswith("image/") or ext in {".jpg", ".jpeg", ".png", ".webp"}:
        return "photo"
    if ct.startswith("video/") or ext in {".mp4", ".mov", ".mkv", ".webm"}:
        return "video"
    return "document"


@router.get("", response_model=list[PostOut])
async def list_posts(db: AsyncSession = Depends(get_db)):
    posts = (
        await db.execute(select(Post).options(selectinload(Post.media)).order_by(Post.updated_at.desc()))
    ).scalars().all()
    return [_post_to_out(p) for p in posts]


@router.get("/{post_id}", response_model=PostOut)
async def get_post(post_id: int, db: AsyncSession = Depends(get_db)):
    post = (
        await db.execute(select(Post).options(selectinload(Post.media)).where(Post.id == post_id))
    ).scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=404, detail="Пост не найден")
    return _post_to_out(post)


@router.post("", response_model=PostOut)
async def create_post(
    payload: PostCreate,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    post = Post(
        title=payload.title.strip() or "Новый пост",
        text=payload.text,
        parse_mode=payload.parse_mode,
        publish_mode="copy",  # Manually created posts always start in copy mode
        created_by_tg_id=user_id,
    )
    db.add(post)
    await db.commit()
    refreshed = (
        await db.execute(select(Post).options(selectinload(Post.media)).where(Post.id == post.id))
    ).scalar_one()
    return _post_to_out(refreshed)


@router.patch("/{post_id}", response_model=PostOut)
async def update_post(post_id: int, payload: PostUpdate, db: AsyncSession = Depends(get_db)):
    post = (
        await db.execute(select(Post).options(selectinload(Post.media)).where(Post.id == post_id))
    ).scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=404, detail="Пост не найден")

    if payload.title is not None:
        post.title = payload.title.strip() or post.title
    if payload.text is not None:
        post.text = payload.text
    if payload.parse_mode is not None:
        post.parse_mode = payload.parse_mode
    if payload.publish_mode is not None:
        if payload.publish_mode == "forward" and not (
            (post.source_chat_id or post.source_chat_username) and post.source_message_id
        ):
            raise HTTPException(
                status_code=400,
                detail="Режим Forward доступен только для пересланных в бота постов с известным источником.",
            )
        post.publish_mode = payload.publish_mode

    await db.commit()
    refreshed = (
        await db.execute(select(Post).options(selectinload(Post.media)).where(Post.id == post.id))
    ).scalar_one()
    return _post_to_out(refreshed)


@router.post("/{post_id}/media", response_model=PostOut)
async def upload_post_media(
    post_id: int,
    files: list[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db),
):
    post = (
        await db.execute(select(Post).options(selectinload(Post.media)).where(Post.id == post_id))
    ).scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=404, detail="Пост не найден")

    next_pos = max((m.position for m in post.media), default=-1) + 1
    media_dir = settings.media_path

    for upload in files:
        orig_name = upload.filename or "file"
        ext = Path(orig_name).suffix[:16]
        saved_name = f"post{post.id}_{secrets.token_hex(8)}{ext}"
        dest = media_dir / saved_name

        content = await upload.read()
        async with aiofiles.open(dest, "wb") as f:
            await f.write(content)

        media_type = _guess_media_type(upload.content_type, orig_name)
        db.add(
            PostMedia(
                post_id=post.id,
                media_type=media_type,
                file_path=str(dest),
                file_name=orig_name,
                mime_type=upload.content_type,
                file_data=content if len(content) <= 20 * 1024 * 1024 else None,
                position=next_pos,
            )
        )
        next_pos += 1

    # Editing media switches post to copy mode so edits take effect
    post.publish_mode = "copy"
    await db.commit()

    refreshed = (
        await db.execute(select(Post).options(selectinload(Post.media)).where(Post.id == post.id))
    ).scalar_one()
    return _post_to_out(refreshed)


@router.delete("/{post_id}/media/{media_id}", response_model=PostOut)
async def delete_post_media(post_id: int, media_id: int, db: AsyncSession = Depends(get_db)):
    media = (
        await db.execute(select(PostMedia).where(PostMedia.id == media_id, PostMedia.post_id == post_id))
    ).scalar_one_or_none()
    if not media:
        raise HTTPException(status_code=404, detail="Медиафайл не найден")

    file_path = Path(media.file_path)
    if file_path.exists():
        try:
            file_path.unlink()
        except OSError:
            pass

    await db.delete(media)
    await db.commit()

    refreshed = (
        await db.execute(select(Post).options(selectinload(Post.media)).where(Post.id == post_id))
    ).scalar_one()
    return _post_to_out(refreshed)


@router.delete("/{post_id}")
async def delete_post(post_id: int, db: AsyncSession = Depends(get_db)):
    post = (
        await db.execute(select(Post).options(selectinload(Post.media)).where(Post.id == post_id))
    ).scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=404, detail="Пост не найден")

    for m in post.media:
        p = Path(m.file_path)
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass

    await db.delete(post)
    await db.commit()
    return {"ok": True}
