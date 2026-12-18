from uuid import UUID

from fastapi import APIRouter, Depends, Response, UploadFile

from app.api.v1 import assessment_types as t
from app.api.v1.auth_common import DB, Identity, Payload, Token
from app.api.v1.course_types import Page, Params
from app.core.csrf import browser_guard
from app.services import question_bank, question_csv

router = APIRouter(tags=["questions"], dependencies=[Depends(browser_guard)])


@router.get("/topics/{topicId}/questions", response_model=Page[t.QuestionView])
def list_questions(db: DB, identity: Identity, topicId: UUID, params: Params):
    return question_bank.listing(db, identity[0], topicId, params)


@router.post(
    "/topics/{topicId}/questions", response_model=t.QuestionView, status_code=201
)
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


bank = "/courses/{courseId}/questions"


class Confirmation(Payload):
    preview_token: Token


@router.post(bank + "/import/preview", status_code=201)
def preview_csv(db: DB, identity: Identity, courseId: UUID, file: UploadFile):
    return question_csv.preview(db, identity[0], courseId, file.file)


@router.post(bank + "/import/confirm", status_code=201)
def confirm_csv(db: DB, identity: Identity, courseId: UUID, data: Confirmation):
    return question_csv.confirm(db, identity[0], courseId, data.preview_token)


@router.get(bank + "/export")
def export_csv(db: DB, identity: Identity, courseId: UUID):
    return Response(
        question_csv.export(db, identity[0], courseId),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="questions.csv"'},
    )
