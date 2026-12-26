from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user_id
from app.database import get_db
from app.models import SendLog
from app.schemas import SendLogOut

router = APIRouter(prefix="/api/logs", tags=["logs"], dependencies=[Depends(get_current_user_id)])


@router.get("", response_model=list[SendLogOut])
async def list_logs(
    status: str | None = None,
    campaign_id: int | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(SendLog).order_by(SendLog.created_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(SendLog.status == status)
    if campaign_id is not None:
        stmt = stmt.where(SendLog.campaign_id == campaign_id)
    logs = (await db.execute(stmt)).scalars().all()
    return list(logs)


@router.get("/stats")
async def logs_stats(db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(select(SendLog.status, func.count(SendLog.id)).group_by(SendLog.status))
    ).all()
    counts = {status_name: count for status_name, count in rows}
    return {
        "sent": counts.get("sent", 0),
        "skipped_temp": counts.get("skipped_temp", 0),
        "failed_perm": counts.get("failed_perm", 0),
    }
