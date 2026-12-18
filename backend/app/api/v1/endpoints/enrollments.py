from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, Field

from app.api.v1.auth_common import DB, Identity, Payload
from app.api.v1.course_types import Page, Params, Record
from app.core.csrf import browser_guard
from app.services import enrollments as service

router = APIRouter(tags=["enrollments"], dependencies=[Depends(browser_guard)])


class NewCode(Payload):
    expires_at: AwareDatetime
    max_uses: int = Field(gt=0, le=2147483647, strict=True)


class Close(Payload):
    is_active: Literal[False]


class Code(Record):
    course_id: UUID
    expires_at: datetime
    created_at: datetime
    max_uses: int
    uses_count: int
    is_active: bool


class Issued(Code):
    code: str = Field(repr=False)


class Join(Payload):
    code: str = Field(min_length=1, max_length=128, repr=False)


class Access(Record):
    student_id: UUID
    course_id: UUID
    course_title: str
    course_status: Literal["active", "suspended", "archived"]
    self_left: bool
    status: Literal["active", "revoked"]
    completed_at: datetime | None
    joined_at: datetime
    revoked_at: datetime | None
    rejoin_allowed_at: datetime | None


class Student(Access):
    first_name: str
    last_name: str
    email: str


class Decision(Payload):
    status: Literal["revoked", "rejoin_allowed"]


def issued(row, value):
    return Issued(**Code.model_validate(row).model_dump(), code=value)


@router.post("/courses/{courseId}/invitation-codes", status_code=201)
def create_code(db: DB, identity: Identity, courseId: UUID, data: NewCode) -> Issued:
    return issued(*service.issue(db, identity[0], courseId, data))


@router.get("/courses/{courseId}/invitation-codes", response_model=Page[Code])
def list_codes(db: DB, identity: Identity, courseId: UUID, params: Params):
    return service.codes(db, identity[0], courseId, params)


@router.patch("/courses/{courseId}/invitation-codes/{codeId}", response_model=Code)
def close_code(db: DB, identity: Identity, courseId: UUID, codeId: UUID, data: Close):
    return service.deactivate(db, identity[0], courseId, codeId)


@router.post(
    "/courses/{courseId}/invitation-codes/{codeId}/regenerate", status_code=201
)
def regenerate(
    db: DB, identity: Identity, courseId: UUID, codeId: UUID, data: NewCode
) -> Issued:
    return issued(*service.issue(db, identity[0], courseId, data, codeId))


@router.post("/enrollments/join", response_model=Access)
def join_course(db: DB, identity: Identity, data: Join):
    return service.join(db, identity[0], data.code)


@router.get("/enrollments", response_model=Page[Access])
def enrollments(db: DB, identity: Identity, params: Params):
    return service.own(db, identity[0], params)


@router.get("/enrollments/{enrollmentId}", response_model=Access)
def enrollment(db: DB, identity: Identity, enrollmentId: UUID):
    return service.own(db, identity[0], eid=enrollmentId)


@router.delete("/enrollments/{enrollmentId}", status_code=204)
def leave_course(db: DB, identity: Identity, enrollmentId: UUID):
    service.leave(db, identity[0], enrollmentId)


@router.get("/courses/{courseId}/students", response_model=Page[Student])
def students(db: DB, identity: Identity, courseId: UUID, params: Params):
    return service.roster(db, identity[0], courseId, params)


@router.get("/courses/{courseId}/students/{studentId}", response_model=Student)
def student(db: DB, identity: Identity, courseId: UUID, studentId: UUID):
    return service.roster(db, identity[0], courseId, student_id=studentId)


@router.patch("/courses/{courseId}/students/{studentId}/status", response_model=Student)
def change_access(
    db: DB, identity: Identity, courseId: UUID, studentId: UUID, data: Decision
):
    return service.manage(db, identity[0], courseId, studentId, data.status)


@router.delete("/courses/{courseId}/students/{studentId}", status_code=204)
def revoke_access(db: DB, identity: Identity, courseId: UUID, studentId: UUID):
    service.manage(db, identity[0], courseId, studentId, "revoked")
