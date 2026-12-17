from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.api.v1.auth_common import DB, Account, Identity
from app.core.csrf import browser_guard
from app.services import sessions

router = APIRouter(
    prefix="/users/me", tags=["users"], dependencies=[Depends(browser_guard)]
)


class SessionInfo(BaseModel):
    id: UUID
    created_at: datetime
    expires_at: datetime
    user_agent: str | None
    is_current: bool


class Pagination(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class SessionPage(BaseModel):
    data: list[SessionInfo]
    pagination: Pagination


@router.get("")
def me(identity: Identity) -> Account:
    return Account.of(identity[0])


@router.get("/sessions")
def listing(
    db: DB,
    identity: Identity,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> SessionPage:
    user, sid = identity
    total, rows = sessions.page_for(db, user, page, page_size)
    return SessionPage(
        data=[
            SessionInfo(
                id=r.family_id,
                created_at=start,
                expires_at=r.expires_at,
                user_agent=r.user_agent,
                is_current=r.family_id == sid,
            )
            for r, start in rows
        ],
        pagination=Pagination(
            page=page,
            page_size=page_size,
            total=total,
            total_pages=(total + page_size - 1) // page_size,
        ),
    )


@router.delete("/sessions/{sessionId}", status_code=204)
def delete(sessionId: UUID, db: DB, identity: Identity):
    if not sessions.revoke(db, identity[0].id, sessionId):
        raise HTTPException(404)
