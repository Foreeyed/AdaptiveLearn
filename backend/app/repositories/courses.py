from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Course, Enrollment, Prerequisite, Topic


def visible(user):
    query = select(Course).where(Course.is_demo == user.is_demo)
    if user.role == "teacher":
        return query.where(Course.teacher_id == user.id)
    if user.role == "student":
        return query.join(Enrollment).where(
            Enrollment.student_id == user.id,
            Enrollment.status == "active",
            Course.status == "active",
        )
    return query


def topics(cid):
    return (
        select(Topic)
        .where(Topic.course_id == cid, Topic.archived_at.is_(None), Topic.is_active)
        .order_by(Topic.position)
    )


def graph(db, cid):
    edges = {}
    for source, target in db.execute(
        select(Prerequisite.topic_id, Prerequisite.prerequisite_topic_id).where(
            Prerequisite.course_id == cid
        )
    ):
        edges.setdefault(source, set()).add(target)
    return edges


def paginate(db: Session, query, params, transform=None):
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    size = params.page_size
    start = (params.page - 1) * size
    data = []
    if start < total:
        rows = db.execute(query.offset(start).limit(size))
        data = [transform(*r) for r in rows] if transform else list(rows.scalars())
    return {
        "data": data,
        "pagination": {
            "page": params.page,
            "page_size": size,
            "total": total,
            "total_pages": (total + size - 1) // size,
        },
    }
