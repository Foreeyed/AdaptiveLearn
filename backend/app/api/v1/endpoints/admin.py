from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends

from app.api.v1.auth_common import DB, Account, Admin, Person
from app.core.csrf import browser_guard
from app.services import administration

router = APIRouter(
    prefix="/admin/users", tags=["admin"], dependencies=[Depends(browser_guard)]
)


class CreateTeacher(Person):
    role: Literal["teacher"]


@router.post("", status_code=201)
def invite(
    data: CreateTeacher, actor: Admin, db: DB, tasks: BackgroundTasks
) -> Account:
    return Account.of(administration.invite(db, actor, data, tasks))


@router.post("/{userId}/resend-invitation", status_code=204)
def resend(userId: UUID, actor: Admin, db: DB, tasks: BackgroundTasks):
    administration.resend(db, actor, userId, tasks)
