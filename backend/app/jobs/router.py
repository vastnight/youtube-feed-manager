from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.jobs import runner
from app.jobs.models import Job
from app.state import get_state

router = APIRouter(prefix="/api", tags=["jobs"])


class JobOut(BaseModel):
    id: int
    kind: str
    status: str
    progress: int
    total: int
    message: str
    error: str | None
    payload: Any
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class SyncStatus(BaseModel):
    running: bool
    last_sync_at: str | None
    job: JobOut | None


def _out(j: Job) -> JobOut:
    return JobOut.model_validate(j, from_attributes=True)


@router.post("/sync")
def start_sync() -> JobOut:
    try:
        job_id = runner.start("sync", {"manual": True})
    except runner.JobBusy as e:
        raise HTTPException(409, str(e)) from e
    from app.db import session_factory

    with session_factory()() as db:
        job = db.get(Job, job_id)
        assert job is not None
        return _out(job)


@router.get("/sync/status")
def sync_status(db: Session = Depends(get_db)) -> SyncStatus:
    jobs = [j for j in runner.recent(db, 10) if j.kind == "sync"]
    return SyncStatus(
        running=runner.is_running("sync"),
        last_sync_at=get_state(db, "last_sync_at"),
        job=_out(jobs[0]) if jobs else None,
    )


@router.get("/jobs")
def list_jobs(db: Session = Depends(get_db)) -> list[JobOut]:
    return [_out(j) for j in runner.recent(db)]


@router.get("/jobs/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db)) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return _out(job)
