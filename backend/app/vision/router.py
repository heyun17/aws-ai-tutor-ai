"""Authenticated Vision endpoints, sharing the team's existing SQLAlchemy session."""
import asyncio
import logging
from contextlib import suppress
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth.security import AuthError, Principal, require_roles
from app.database.session import get_db, SessionLocal
from .service import VisionService, effective, color, utc

router = APIRouter(prefix="/api/v1", tags=["vision"])
log = logging.getLogger(__name__)


class VisionPacket(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    exam_session_id: UUID
    state: Literal["present", "away", "camera_error", "inference_error"]
    model_version: str = Field(min_length=1, max_length=100)
    fps: float = Field(ge=0, le=1000, strict=True)
    last_inference_at: AwareDatetime | None
    sent_at: AwareDatetime
    confidence: float | None = Field(default=None, ge=0, le=1, strict=True)

    @field_validator("model_version")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("model_version must not be blank")
        return value


def service(db: Session):
    # Psycopg 3 driver connection from the authenticated request transaction.
    # The service's transaction block is a savepoint; only the caller commits.
    return VisionService(db.connection().connection.driver_connection)


def receive(db, exam_id, user_id, payload=None):
    try:
        result = service(db).receive(exam_id, user_id, payload)
        db.commit()
        return result
    except PermissionError:
        db.rollback()
        raise AuthError(403, "VISION_EXAM_FORBIDDEN", "시험 세션에 접근할 수 없습니다.")
    except ValueError as exc:
        db.rollback()
        if str(exc) == "exam closed or not started":
            raise AuthError(409, "VISION_EXAM_CLOSED", "진행 중인 시험이 아닙니다.")
        raise AuthError(422, "VISION_INVALID_PACKET", "유효하지 않은 비전 상태 데이터입니다.")
    except Exception:
        db.rollback()
        raise


@router.post("/vision/events")
@router.post("/vision/heartbeat")
def report(packet: VisionPacket, response: Response,
           principal: Principal = Depends(require_roles("student")),
           db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return receive(db, packet.exam_session_id, principal.user.id, packet.model_dump())


def record_screen_heartbeat(db: Session, exam_id: UUID, user_id: UUID):
    """Optional helper for the exam owner: only updates screen_received_at.
    Commits this request transaction. No new public exam endpoint is registered."""
    return receive(db, exam_id, user_id)


STATUS_SQL = """
SELECT e.id AS exam_session_id, e.user_id, u.display_name, e.course_id,
       c.title AS course_title, e.started_at,
       v.state, v.screen_received_at, v.vision_received_at,
       v.model_version, v.fps, v.last_inference_at, v.sent_at, v.confidence
FROM exam_sessions e
JOIN users u ON u.id=e.user_id
JOIN courses c ON c.id=e.course_id
LEFT JOIN vision_status v ON v.exam_session_id=e.id
WHERE e.started_at IS NOT NULL AND e.ended_at IS NULL
AND (e.expires_at IS NULL OR e.expires_at>now())
"""


def status_items(db: Session, exam_id=None):
    sql = STATUS_SQL
    args = {}
    if exam_id is not None:
        sql += " AND e.id=:exam_id"
        args["exam_id"] = exam_id
    rows = db.execute(text(sql + " ORDER BY e.started_at,e.id"), args).mappings()
    now = utc()
    result = []
    for row in rows:
        item = dict(row)
        state = effective(item, now)
        item.update(state=state, color=color(state), ready=state == "present")
        result.append(item)
    return result


@router.get("/admin/vision/status")
def admin_status(response: Response,
                 principal: Principal = Depends(require_roles("admin")),
                 db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    items = status_items(db)
    return {"items": items, "total": len(items), "server_time": utc()}


def sweep_once():
    with SessionLocal() as db:
        try:
            service(db).sweep()
            db.commit()
        except Exception:
            db.rollback()
            raise


# Each worker may run this; the service locks exam rows with SKIP LOCKED
# and records only transitions, so overlapping sweeps do not duplicate events.
_sweep_task = None


async def sweep_loop():
    while True:
        try:
            await asyncio.to_thread(sweep_once)
        except Exception:
            log.exception("Vision status sweep failed")
        await asyncio.sleep(5)


@router.on_event("startup")
async def start_sweep():
    global _sweep_task
    _sweep_task = asyncio.create_task(sweep_loop())


@router.on_event("shutdown")
async def stop_sweep():
    global _sweep_task
    if _sweep_task is not None:
        _sweep_task.cancel()
        with suppress(asyncio.CancelledError):
            await _sweep_task
        _sweep_task = None
