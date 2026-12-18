from fastapi import HTTPException
from sqlalchemy import delete, func, select

from app.models import Prerequisite, Topic
from app.models.common import utc_now
from app.repositories import courses as repo
from app.services.courses import apply_patch, audit, bump, find, require


def get(db, user, tid, write=False):
    if write:
        require(user, "teacher")
    cid = db.scalar(select(Topic.course_id).where(Topic.id == tid))
    if not cid:
        raise HTTPException(404)
    course = find(db, user, cid, write=write, structure=write)
    topic = db.get(Topic, tid, populate_existing=True)
    if (topic.archived_at or not topic.is_active) and (write or user.role != "teacher"):
        raise HTTPException(404)
    return course, topic


def listing(db, user, cid, params):
    find(db, user, cid)
    return repo.paginate(db, repo.topics(cid), params)


def create(db, user, cid, data):
    course = find(db, user, cid, write=True, structure=True)
    position = (
        db.scalar(
            select(func.max(Topic.position)).where(
                Topic.course_id == cid, Topic.archived_at.is_(None)
            )
        )
        or 0
    )
    topic = Topic(course_id=cid, position=position + 1, **data.model_dump())
    db.add(topic)
    bump(course)
    db.flush()
    audit(
        db,
        user,
        topic,
        "topic.create",
        new=data.model_dump() | {"course_id": cid, "position": topic.position},
    )
    return topic


def edit(db, user, tid, data):
    course, topic = get(db, user, tid, True)
    if apply_patch(db, user, topic, data, "topic.update"):
        bump(course)
        db.flush()
    return topic


def reorder(db, user, cid, ids):
    course = find(db, user, cid, write=True, structure=True)
    items = {t.id: t for t in db.scalars(repo.topics(cid))}
    if set(items) != set(ids) or len(items) != len(ids):
        raise HTTPException(409, "Передайте все текущие темы без повторов.")
    if list(items) == ids:
        return
    # Stage above the current maximum so the partial unique index holds on swaps.
    offset = max(t.position for t in items.values())
    for i, tid in enumerate(ids, 1):
        items[tid].position = offset + i
    db.flush()
    for i, tid in enumerate(ids, 1):
        items[tid].position = i
    bump(course)
    audit(
        db,
        user,
        course,
        "topic.reorder",
        {"topic_ids": list(items)},
        {"topic_ids": ids},
    )


def prerequisites(db, user, tid):
    _, topic = get(db, user, tid)
    return {
        "topic_ids": sorted(
            db.scalars(
                select(Prerequisite.prerequisite_topic_id).where(
                    Prerequisite.topic_id == topic.id
                )
            )
        )
    }


def reaches(graph, roots, target):
    stack = list(roots)
    seen = set()
    while stack:
        node = stack.pop()
        if node == target:
            return True
        if node not in seen:
            seen.add(node)
            stack.extend(graph.get(node, ()))
    return False


def replace(db, user, tid, ids):
    course, topic = get(db, user, tid, True)
    desired = set(ids)
    if not desired.issubset(
        set(db.scalars(repo.topics(course.id).with_only_columns(Topic.id)))
    ):
        raise HTTPException(404)
    graph = repo.graph(db, course.id)
    if reaches(graph, desired, tid):
        raise HTTPException(409, "Зависимость создаёт цикл.")
    old = graph.get(tid, set())
    if old != desired:
        db.execute(delete(Prerequisite).where(Prerequisite.topic_id == tid))
        db.add_all(
            Prerequisite(topic_id=tid, course_id=course.id, prerequisite_topic_id=p)
            for p in desired
        )
        bump(course)
        audit(
            db,
            user,
            topic,
            "topic.prerequisites",
            {"topic_ids": sorted(old)},
            {"topic_ids": sorted(desired)},
        )
    return {"topic_ids": sorted(desired)}


def archive(db, user, tid):
    course, topic = get(db, user, tid, True)
    if db.scalar(
        select(Prerequisite.topic_id)
        .where(Prerequisite.prerequisite_topic_id == tid)
        .limit(1)
    ):
        raise HTTPException(409, "Сначала уберите эту тему из зависимостей других тем.")
    old = prerequisites_for_archive(db, tid)
    topic.archived_at = utc_now()
    topic.is_active = False
    bump(course)
    audit(
        db,
        user,
        topic,
        "topic.archive",
        {"topic_ids": old},
        {"archived_at": topic.archived_at, "topic_ids": []},
    )
    db.flush()
    return topic


def prerequisites_for_archive(db, tid):
    return list(
        db.scalars(
            delete(Prerequisite)
            .where(Prerequisite.topic_id == tid)
            .returning(Prerequisite.prerequisite_topic_id)
        )
    )
