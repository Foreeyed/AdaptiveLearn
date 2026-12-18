from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.v1 import assessment_types as t
from app.api.v1.auth_common import DB, Identity
from app.api.v1.course_types import Page, Params
from app.core.csrf import browser_guard
from app.services import question_bank

router = APIRouter(tags=["questions"], dependencies=[Depends(browser_guard)])


@router.get("/topics/{topicId}/questions", response_model=Page[t.QuestionView])
def list_questions(db: DB, identity: Identity, topicId: UUID, params: Params):
    return question_bank.listing(db, identity[0], topicId, params)


@router.post("/topics/{topicId}/questions", response_model=t.QuestionView, status_code=201)
def create_question(db: DB, identity: Identity, topicId: UUID, data: t.NewQuestion):
    return question_bank.create(db, identity[0], topicId, data)


@router.get("/questions/{questionId}", response_model=t.QuestionView)
def get_question(db: DB, identity: Identity, questionId: UUID):
    return question_bank.detail(db, identity[0], questionId)


@router.patch("/questions/{questionId}", response_model=t.QuestionView)
def edit_question(db: DB, identity: Identity, questionId: UUID, data: t.QuestionEdit):
    return question_bank.edit(db, identity[0], questionId, data)


@router.post("/questions/{questionId}/archive", response_model=t.QuestionView)
def archive_question(db: DB, identity: Identity, questionId: UUID):
    return question_bank.archive(db, identity[0], questionId)
