from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends

from app.api.v1.auth_common import DB, Account, Admin, Payload, Person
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


class RoleChange(Payload):
    role: Literal["admin", "teacher", "student"]


@router.patch("/{userId}/role")
def change_role(userId: UUID, data: RoleChange, actor: Admin, db: DB) -> Account:
    return Account.of(administration.change(db, actor, userId, role=data.role))


@router.post("/{userId}/block")
def block(userId: UUID, actor: Admin, db: DB) -> Account:
    return Account.of(administration.change(db, actor, userId, status="blocked"))


@router.post("/{userId}/unblock")
def unblock(userId: UUID, actor: Admin, db: DB) -> Account:
    return Account.of(administration.change(db, actor, userId, status="active"))
