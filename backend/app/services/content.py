"""Course lock protects edits and publication. Enrollment lock serializes student writes."""

from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import (
    Enrollment,
    Link,
    Material,
    Reading,
    Task,
    TaskConfig,
)
from app.models.common import utc_now
from app.repositories.courses import graph, paginate
from app.services import curriculum, learning
from app.services.assessment_results import open_attempts
from app.services.courses import audit, bump, require
from app.services.sessions import RecordedRefusal


def scope(db, user, tid, write=False):
    course, topic = curriculum.get(db, user, tid, write)
    if user.role == "student":
        member = enrollment(db, course.id, user.id)
        open_attempts(db, member.id)
        trajectory = learning.sync_plan(db, course, member)
        if trajectory:
            locked = trajectory.blocked(tid)
        else:
            locked = learning.blockers(graph(db, course.id), {}, tid)
        if locked:
            raise RecordedRefusal(403, "Сначала освойте предыдущие темы.")
    return course, topic


def item(db, user, model, uid, write=False, history=False):
    tid = db.scalar(select(model.topic_id).where(model.id == uid))
    if not tid:
        raise HTTPException(404)
    course, _ = scope(db, user, tid, write)
    row = db.get(model, uid, populate_existing=True)
    if (row.archived_at or not row.is_active) and (
        write or (user.role != "teacher" and not history)
    ):
        raise HTTPException(404)
    return course, row


def enrollment(db, cid, student_id):
    member = db.scalar(
        select(Enrollment)
        .filter_by(course_id=cid, student_id=student_id, status="active")
        .with_for_update()
    )
    if not member:
        raise HTTPException(404)
    return member


def live(model, tid):
    return (
        select(model)
        .where(model.topic_id == tid, model.is_active, model.archived_at.is_(None))
        .order_by(model.position, model.id)
    )


def columns(row):
    return {col.key: getattr(row, col.key) for col in row.__table__.columns}


def expand(db, rows):
    if not rows:
        return []
    ids = [r.id for r in rows]
    if isinstance(rows[0], Material):
        links = defaultdict(list)
        for link in db.scalars(
            select(Link)
            .where(Link.content_block_id.in_(ids), Link.archived_at.is_(None))
            .order_by(Link.position)
        ):
            links[link.content_block_id].append(link)
        return [columns(r) | {"links": links[r.id]} for r in rows]
    configs = {
        c.task_id: c
        for c in db.scalars(select(TaskConfig).where(TaskConfig.task_id.in_(ids)))
    }
    return [columns(r) | {"config": configs.get(r.id)} for r in rows]


def listing(db, user, tid, model, params):
    scope(db, user, tid)
    page = paginate(db, live(model, tid), params)
    page["data"] = expand(db, page["data"])
    return page


def detail(db, user, model, uid):
    return expand(db, [item(db, user, model, uid)[1]])[0]


def save(db, user, course, row, action, changes):
    bump(course)
    db.flush()
    audit(db, user, row, action, new=changes)


def configure(db, row, config):
    current = db.scalar(select(TaskConfig).filter_by(task_id=row.id))
    if row.task_type != "auto_test":
        if config is not None:
            raise HTTPException(422, "Настройки допустимы только для автотеста.")
        return
    if not current:
        if not config:
            raise HTTPException(422, "Задайте параметры автотеста.")
        db.add(TaskConfig(task_id=row.id, course_id=row.course_id, **config))
    elif config:
        for key, value in config.items():
            setattr(current, key, value)


def create(db, user, tid, model, data):
    course, _ = scope(db, user, tid, True)
    fields = data.model_dump()
    config = fields.pop("config", None)
    last = db.scalar(select(func.max(model.position)).filter_by(topic_id=tid)) or 0
    row = model(topic_id=tid, course_id=course.id, position=last + 1, **fields)
    db.add(row)
    db.flush()
    if model is Task:
        configure(db, row, config)
    save(db, user, course, row, model.__tablename__ + ".create", data.model_dump())
    return expand(db, [row])[0]


def edit(db, user, model, uid, data):
    from app.models import Submission

    course, row = item(db, user, model, uid, True)
    fields = data.model_dump(exclude_unset=True)
    if "description" in fields and fields["description"] is None:
        raise HTTPException(422)
    if (
        "task_type" in fields
        and fields["task_type"] != row.task_type
        and (
            row.task_type == "auto_test"
            or db.scalar(select(Submission.id).filter_by(task_id=uid).limit(1))
        )
    ):
        raise HTTPException(
            409, "Нельзя менять тип задания с настройками или ответами."
        )
    fields.pop("config", None)
    for key, value in fields.items():
        setattr(row, key, value)
    if model is Task:
        configure(db, row, data.config.model_dump() if data.config else None)
    save(
        db,
        user,
        course,
        row,
        model.__tablename__ + ".update",
        data.model_dump(exclude_unset=True),
    )
    return expand(db, [row])[0]


def archive(db, user, model, uid):
    course, row = item(db, user, model, uid, True)
    row.archived_at = utc_now()
    row.is_active = False
    save(db, user, course, row, model.__tablename__ + ".archive", {"is_active": False})
    return expand(db, [row])[0]


def reorder(db, user, tid, ids):
    course, topic = scope(db, user, tid, True)
    rows = {r.id: r for r in db.scalars(live(Material, tid))}
    if set(ids) != rows.keys() or len(ids) != len(rows):
        raise HTTPException(422, "Укажите каждый материал темы ровно один раз.")
    for i, uid in enumerate(ids, 1):
        rows[uid].position = i
    save(db, user, course, topic, "materials.reorder", {"ids": ids})


def add_link(db, user, uid, data):
    course, _ = item(db, user, Material, uid, True)
    last = (
        db.scalar(select(func.max(Link.position)).filter_by(content_block_id=uid)) or 0
    )
    link = Link(content_block_id=uid, position=last + 1, **data.model_dump())
    db.add(link)
    save(db, user, course, link, "link.create", {"material_id": uid})
    return link


def remove_link(db, user, uid, lid):
    course, _ = item(db, user, Material, uid, True)
    link = db.scalar(
        select(Link).filter_by(content_block_id=uid, id=lid, archived_at=None)
    )
    if not link:
        raise HTTPException(404)
    link.archived_at = utc_now()
    save(db, user, course, link, "link.archive", {"material_id": uid})


def progress(db, user, uid, completed=None):
    require(user, "student")
    course, _ = item(db, user, Material, uid)
    member = enrollment(db, course.id, user.id)
    row = db.scalar(
        select(Reading).filter_by(content_block_id=uid, enrollment_id=member.id)
    )
    if completed is None:
        return row or {"is_completed": False, "completed_at": None}
    if not row:
        row = Reading(
            content_block_id=uid, enrollment_id=member.id, course_id=course.id
        )
        db.add(row)
    if row.is_completed != completed:
        row.is_completed = completed
        row.completed_at = utc_now() if completed else None
        db.flush()
    if completed:
        learning.complete(db, member, "material", uid)
    return row
