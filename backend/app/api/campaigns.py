from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user_id
from app.database import get_db
from app.models import Campaign, CampaignPost, Chat, ChatFolder, Post
from app.schemas import CampaignCreate, CampaignOut, CampaignUpdate
from app.services.scheduler import campaign_scheduler

router = APIRouter(prefix="/api/campaigns", tags=["campaigns"], dependencies=[Depends(get_current_user_id)])


def _campaign_to_out(c: Campaign) -> CampaignOut:
    return CampaignOut(
        id=c.id,
        name=c.name,
        is_active=c.is_active,
        interval_minutes=c.interval_minutes,
        jitter_minutes=c.jitter_minutes,
        delay_min_sec=c.delay_min_sec,
        delay_max_sec=c.delay_max_sec,
        rotation_mode=c.rotation_mode,
        add_promo_footer=c.add_promo_footer,
        last_post_index=c.last_post_index,
        next_run_at=c.next_run_at,
        last_run_at=c.last_run_at,
        post_ids=[cp.post_id for cp in sorted(c.campaign_posts, key=lambda x: x.position)],
        chat_ids=[ch.id for ch in c.chats],
        folder_ids=[f.id for f in c.folders],
        created_at=c.created_at,
    )


async def _load_campaign(db: AsyncSession, campaign_id: int) -> Campaign | None:
    stmt = (
        select(Campaign)
        .where(Campaign.id == campaign_id)
        .options(
            selectinload(Campaign.campaign_posts),
            selectinload(Campaign.chats),
            selectinload(Campaign.folders),
        )
    )
    return (await db.execute(stmt)).scalar_one_or_none()


@router.get("", response_model=list[CampaignOut])
async def list_campaigns(db: AsyncSession = Depends(get_db)):
    stmt = (
        select(Campaign)
        .options(
            selectinload(Campaign.campaign_posts),
            selectinload(Campaign.chats),
            selectinload(Campaign.folders),
        )
        .order_by(Campaign.created_at.desc())
    )
    campaigns = (await db.execute(stmt)).scalars().all()
    return [_campaign_to_out(c) for c in campaigns]


@router.post("", response_model=CampaignOut)
async def create_campaign(payload: CampaignCreate, db: AsyncSession = Depends(get_db)):
    chats = list((await db.execute(select(Chat).where(Chat.id.in_(payload.chat_ids)))).scalars().all()) if payload.chat_ids else []
    folders = list((await db.execute(select(ChatFolder).where(ChatFolder.id.in_(payload.folder_ids)))).scalars().all()) if payload.folder_ids else []

    campaign = Campaign(
        name=payload.name.strip(),
        is_active=payload.is_active,
        interval_minutes=payload.interval_minutes,
        jitter_minutes=payload.jitter_minutes,
        delay_min_sec=payload.delay_min_sec,
        delay_max_sec=max(payload.delay_min_sec, payload.delay_max_sec),
        rotation_mode=payload.rotation_mode,
        add_promo_footer=payload.add_promo_footer,
        next_run_at=datetime.now(timezone.utc) if payload.is_active else None,
        chats=chats,
        folders=folders,
    )
    db.add(campaign)
    await db.flush()

    if payload.post_ids:
        existing_posts = set((await db.execute(select(Post.id).where(Post.id.in_(payload.post_ids)))).scalars().all())
        for idx, pid in enumerate(payload.post_ids):
            if pid in existing_posts:
                db.add(CampaignPost(campaign_id=campaign.id, post_id=pid, position=idx))

    await db.commit()
    loaded = await _load_campaign(db, campaign.id)
    assert loaded is not None
    return _campaign_to_out(loaded)


@router.patch("/{campaign_id}", response_model=CampaignOut)
async def update_campaign(campaign_id: int, payload: CampaignUpdate, db: AsyncSession = Depends(get_db)):
    campaign = await _load_campaign(db, campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="Кампания не найдена")

    if payload.name is not None:
        campaign.name = payload.name.strip()
    if payload.interval_minutes is not None:
        campaign.interval_minutes = payload.interval_minutes
    if payload.jitter_minutes is not None:
        campaign.jitter_minutes = payload.jitter_minutes
    if payload.delay_min_sec is not None:
        campaign.delay_min_sec = payload.delay_min_sec
    if payload.delay_max_sec is not None:
        campaign.delay_max_sec = max(campaign.delay_min_sec, payload.delay_max_sec)
    if payload.rotation_mode is not None:
        campaign.rotation_mode = payload.rotation_mode
    if payload.add_promo_footer is not None:
        campaign.add_promo_footer = payload.add_promo_footer
    if payload.is_active is not None:
        was_active = campaign.is_active
        campaign.is_active = payload.is_active
        if payload.is_active and not was_active and campaign.next_run_at is None:
            campaign.next_run_at = datetime.now(timezone.utc)

    if payload.chat_ids is not None:
        campaign.chats = (
            list((await db.execute(select(Chat).where(Chat.id.in_(payload.chat_ids)))).scalars().all())
            if payload.chat_ids
            else []
        )
    if payload.folder_ids is not None:
        campaign.folders = (
            list((await db.execute(select(ChatFolder).where(ChatFolder.id.in_(payload.folder_ids)))).scalars().all())
            if payload.folder_ids
            else []
        )
    if payload.post_ids is not None:
        campaign.campaign_posts.clear()
        await db.flush()
        if payload.post_ids:
            existing_posts = set((await db.execute(select(Post.id).where(Post.id.in_(payload.post_ids)))).scalars().all())
            for idx, pid in enumerate(payload.post_ids):
                if pid in existing_posts:
                    campaign.campaign_posts.append(CampaignPost(campaign_id=campaign.id, post_id=pid, position=idx))

    await db.commit()
    loaded = await _load_campaign(db, campaign.id)
    assert loaded is not None
    return _campaign_to_out(loaded)


@router.post("/{campaign_id}/toggle", response_model=CampaignOut)
async def toggle_campaign(campaign_id: int, db: AsyncSession = Depends(get_db)):
    campaign = await _load_campaign(db, campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="Кампания не найдена")
    campaign.is_active = not campaign.is_active
    if campaign.is_active:
        campaign.next_run_at = datetime.now(timezone.utc)
    await db.commit()
    loaded = await _load_campaign(db, campaign.id)
    assert loaded is not None
    return _campaign_to_out(loaded)


@router.post("/{campaign_id}/run-now")
async def run_campaign_now(campaign_id: int, db: AsyncSession = Depends(get_db)):
    campaign = await _load_campaign(db, campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="Кампания не найдена")
    try:
        stats = await campaign_scheduler.trigger_now(campaign_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"ok": True, "stats": stats}


@router.delete("/{campaign_id}")
async def delete_campaign(campaign_id: int, db: AsyncSession = Depends(get_db)):
    campaign = await db.get(Campaign, campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="Кампания не найдена")
    await db.delete(campaign)
    await db.commit()
    return {"ok": True}
