from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.v1 import content_types as t
from app.api.v1.auth_common import DB, Identity
from app.api.v1.course_types import Page, Params
from app.core.csrf import browser_guard
from app.models import Material, Task
from app.services import content, practice

router = APIRouter(tags=["content"], dependencies=[Depends(browser_guard)])


@router.get(
    "/topics/{topicId}/materials", status_code=200, response_model=Page[t.MaterialView]
)
def list_materials(db: DB, identity: Identity, topicId: UUID, params: Params):
    return content.listing(db, identity[0], topicId, Material, params)


@router.post(
    "/topics/{topicId}/materials", status_code=201, response_model=t.MaterialView
)
def create_material(db: DB, identity: Identity, topicId: UUID, data: t.NewMaterial):
    return content.create(db, identity[0], topicId, Material, data)


@router.get("/materials/{materialId}", status_code=200, response_model=t.MaterialView)
def get_material(db: DB, identity: Identity, materialId: UUID):
    return content.detail(db, identity[0], Material, materialId)


@router.patch("/materials/{materialId}", status_code=200, response_model=t.MaterialView)
def edit_material(db: DB, identity: Identity, materialId: UUID, data: t.MaterialEdit):
    return content.edit(db, identity[0], Material, materialId, data)


@router.post(
    "/materials/{materialId}/archive", status_code=200, response_model=t.MaterialView
)
def archive_material(db: DB, identity: Identity, materialId: UUID):
    return content.archive(db, identity[0], Material, materialId)


@router.get("/topics/{topicId}/tasks", status_code=200, response_model=Page[t.TaskView])
def list_tasks(db: DB, identity: Identity, topicId: UUID, params: Params):
    return content.listing(db, identity[0], topicId, Task, params)


@router.post("/topics/{topicId}/tasks", status_code=201, response_model=t.TaskView)
def create_task(db: DB, identity: Identity, topicId: UUID, data: t.NewTask):
    return content.create(db, identity[0], topicId, Task, data)


@router.get("/tasks/{taskId}", status_code=200, response_model=t.TaskView)
def get_task(db: DB, identity: Identity, taskId: UUID):
    return content.detail(db, identity[0], Task, taskId)


@router.patch("/tasks/{taskId}", status_code=200, response_model=t.TaskView)
def edit_task(db: DB, identity: Identity, taskId: UUID, data: t.TaskEdit):
    return content.edit(db, identity[0], Task, taskId, data)


@router.post("/tasks/{taskId}/archive", status_code=200, response_model=t.TaskView)
def archive_task(db: DB, identity: Identity, taskId: UUID):
    return content.archive(db, identity[0], Task, taskId)


@router.patch("/topics/{topicId}/materials/reorder", status_code=204)
def reorder_materials(db: DB, identity: Identity, topicId: UUID, data: t.Order):
    return content.reorder(db, identity[0], topicId, data.material_ids)


@router.post(
    "/materials/{materialId}/links", status_code=201, response_model=t.LinkView
)
def add_link(db: DB, identity: Identity, materialId: UUID, data: t.LinkInput):
    return content.add_link(db, identity[0], materialId, data)


@router.delete("/materials/{materialId}/links/{linkId}", status_code=204)
def remove_link(db: DB, identity: Identity, materialId: UUID, linkId: UUID):
    return content.remove_link(db, identity[0], materialId, linkId)


@router.get(
    "/materials/{materialId}/progress", status_code=200, response_model=t.ReadView
)
def get_progress(db: DB, identity: Identity, materialId: UUID):
    return content.progress(db, identity[0], materialId)


@router.put(
    "/materials/{materialId}/progress", status_code=200, response_model=t.ReadView
)
def update_progress(db: DB, identity: Identity, materialId: UUID, data: t.Progress):
    return content.progress(db, identity[0], materialId, data.is_completed)


@router.post("/tasks/{taskId}/submissions", status_code=201, response_model=t.Version)
def submit(
    db: DB, identity: Identity, taskId: UUID, data: t.TextSubmission | t.SelfSubmission
):
    return practice.submit(db, identity[0], data, tid=taskId)


@router.get(
    "/tasks/{taskId}/submissions/me", status_code=200, response_model=Page[t.Version]
)
def my_versions(db: DB, identity: Identity, taskId: UUID, params: Params):
    return practice.listing(db, identity[0], params, tid=taskId)


@router.get(
    "/courses/{courseId}/submissions", status_code=200, response_model=Page[t.Version]
)
def course_versions(
    db: DB,
    identity: Identity,
    courseId: UUID,
    params: Params,
    status: t.Status | None = None,
):
    return practice.listing(db, identity[0], params, cid=courseId, status=status)


@router.post(
    "/submissions/{submissionId}/review", status_code=200, response_model=t.Version
)
def review(db: DB, identity: Identity, submissionId: UUID, data: t.Decision):
    return practice.review(db, identity[0], submissionId, data)


@router.post(
    "/submissions/{submissionId}/resubmit", status_code=201, response_model=t.Version
)
def resubmit(db: DB, identity: Identity, submissionId: UUID, data: t.TextSubmission):
    return practice.submit(db, identity[0], data, previous=submissionId)


@router.get("/submissions/{submissionId}", response_model=t.Version)
def get_submission(db: DB, identity: Identity, submissionId: UUID):
    return practice.detail(db, identity[0], submissionId)
