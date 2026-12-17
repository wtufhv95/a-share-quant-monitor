from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth import require_auth
from app.database import get_db
from app.models import PushLog, RunLog
from app.schemas import PushLogOut, RunLogOut

router = APIRouter(prefix="/api/logs", tags=["logs"], dependencies=[Depends(require_auth)])


@router.get("/runs", response_model=list[RunLogOut])
def list_run_logs(
    limit: int = Query(default=100, ge=1, le=500),
    job_type: str | None = Query(default=None),
    level: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[RunLog]:
    q = db.query(RunLog)
    if job_type:
        q = q.filter(RunLog.job_type == job_type)
    if level:
        q = q.filter(RunLog.level == level)
    return q.order_by(RunLog.id.desc()).limit(limit).all()


@router.get("/pushes", response_model=list[PushLogOut])
def list_push_logs(
    limit: int = Query(default=100, ge=1, le=500),
    channel_key: str | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[PushLog]:
    q = db.query(PushLog)
    if channel_key:
        q = q.filter(PushLog.channel_key == channel_key)
    if status:
        q = q.filter(PushLog.status == status)
    return q.order_by(PushLog.id.desc()).limit(limit).all()
