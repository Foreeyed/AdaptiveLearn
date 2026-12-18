from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update

from app.api.v1 import report_types as types
from app.api.v1.auth_common import DB, Identity
from app.api.v1.course_types import Page, Params
from app.core.csrf import browser_guard
from app.models import Notification
from app.models.common import utc_now
from app.repositories.courses import paginate

router = APIRouter(
    responses=types.errors,
    prefix="/notifications",
    tags=["notifications"],
    dependencies=[Depends(browser_guard)],
)


def visible(identity):
    return (Notification.user_id == identity[0].id) & Notification.deleted_at.is_(None)


@router.get("", response_model=Page[types.Notice])
def inbox(db: DB, identity: Identity, params: Params):
    query = (
        select(Notification)
        .where(visible(identity))
        .order_by(Notification.created_at.desc(), Notification.id.desc())
    )
    return paginate(
        db,
        query,
        params,
        lambda n: {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "notification_type": n.notification_type,
            "created_at": n.created_at,
            "is_read": n.is_read,
        },
    )


@router.get("/unread-count", response_model=types.Unread)
def unread(db: DB, identity: Identity):
    return {
        "count": db.scalar(
            select(func.count(Notification.id)).where(
                visible(identity), ~Notification.is_read
            )
        )
    }


@router.post("/read-all", response_model=types.ReadAll)
def read_all(db: DB, identity: Identity):
    result = db.execute(
        update(Notification)
        .where(visible(identity), ~Notification.is_read)
        .values(is_read=True)
    )
    return {"updated": result.rowcount}


def change(db, identity, nid, **fields):
    result = db.scalar(
        update(Notification)
        .where(visible(identity), Notification.id == nid)
        .values(**fields)
        .returning(Notification.id)
    )
    if result is None:
        raise HTTPException(404)
    return {"id": result}


@router.patch("/{notificationId}/read", response_model=types.NoticeId)
def read(notificationId: UUID, db: DB, identity: Identity):
    return change(db, identity, notificationId, is_read=True)


@router.delete("/{notificationId}", response_model=types.NoticeId)
def delete(notificationId: UUID, db: DB, identity: Identity):
    return change(db, identity, notificationId, deleted_at=utc_now())
