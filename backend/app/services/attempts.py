"""Student assessment operations. Lock order: identity, course, enrollment, attempt."""

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import (
    Answer,
    Attempt,
    Completion,
    Course,
    Enrollment,
    Question,
    Snapshot,
    Task,
    TaskConfig,
    TestConfig,
    TestTopicConfig,
    TopicResult,
)
from app.models.common import utc_now
from app.repositories.courses import paginate, topics
from app.services import content, courses, exams, learning, question_bank
from app.services.assessment_results import finish, open_attempts, questions
from app.services.scoring import is_overdue
from app.services.sessions import RecordedRefusal


def quotas(db, cfg):
    return db.scalars(
        select(TestTopicConfig)
        .filter_by(test_config_id=cfg.id)
        .order_by(TestTopicConfig.topic_id)
    ).all()


def allocation(row, tid):
    return {
        "topic_id": str(tid),
        "single_choice_count": row.single_choice_count,
        "multiple_choice_count": row.multiple_choice_count,
    }


def draw(db, plan):
    rows = []
    for section in plan:
        for kind in ("single_choice", "multiple_choice"):
            count = section[kind + "_count"]
            if not count:
                continue
            pool = select(Question).filter_by(
                topic_id=section["topic_id"],
                question_type=kind,
                is_active=True,
                archived_at=None,
            )
            batch = db.scalars(pool.order_by(func.random()).limit(count)).all()
            if len(batch) != count:
                raise RecordedRefusal(409, "Недостаточно вопросов.")
            rows.extend(batch)
    snapshots = []
    for row in question_bank.expand(db, rows):
        options = row["options"]
        correct = [str(o.id) for o in options if o.is_correct]
        kind = row["question_type"]
        if len(options) < 2 or (
            len(correct) != 1 if kind == "single_choice" else len(correct) < 2
        ):
            raise RecordedRefusal(409, "Проверьте варианты вопроса.")
        snapshots.append(
            Snapshot(
                topic_id=row["topic_id"],
                question_id=row["id"],
                position=len(snapshots) + 1,
                question_snapshot={
                    "v": 1,
                    "question_text": row["question_text"],
                    "question_type": kind,
                    "explanation": row["explanation"],
                    "options": [
                        {
                            "id": str(o.id),
                            "option_text": o.option_text,
                            "position": o.position,
                            "is_correct": o.is_correct,
                        }
                        for o in options
                    ],
                    "correct_option_ids": correct,
                },
            )
        )
    return snapshots


def start(db, user, kind, cid=None, tid=None, task_id=None):
    courses.require(user, "student")
    if task_id:
        course, task = content.item(db, user, Task, task_id)
        cid = course.id
    else:
        course = courses.find(db, user, cid)
        if tid and content.scope(db, user, tid)[0].id != cid:
            raise HTTPException(404)
    member = content.enrollment(db, cid, user.id)
    active = open_attempts(db, member.id)
    context = {
        "enrollment_id": member.id,
        "test_type": kind,
        "task_id": task_id,
        "topic_id": tid,
    }
    exclusive = {"diagnostic", "final"}
    if any(
        kind in exclusive
        or a.test_type in exclusive
        or (kind, tid, task_id) == (a.test_type, a.topic_id, a.task_id)
        for a in active
    ):
        raise RecordedRefusal(409, "Сначала завершите открытую попытку.")
    extra = {}
    if kind == "final":
        current = learning.sync_plan(db, course, member)
        admission, reason, _ = exams.readiness(current)
        if not admission:
            raise RecordedRefusal(409, reason)
        extra = {
            "admission": admission,
            "topic_titles": {str(t.id): t.title for t in current.topics.values()},
        }
    if kind == "diagnostic" and db.scalar(
        select(Attempt.id)
        .filter_by(**context)
        .where(Attempt.status.in_(["submitted", "expired"]))
    ):
        raise RecordedRefusal(409, "Диагностика уже пройдена.")
    if task_id:
        cfg = db.scalar(select(TaskConfig).filter_by(task_id=task_id))
        plan = [allocation(cfg, task.topic_id)] if cfg else []
    else:
        cfg = db.scalar(
            select(TestConfig).filter_by(course_id=cid, test_type=kind, is_active=True)
        )
        live = {t.id for t in db.scalars(topics(cid))}
        plan = (
            [
                allocation(q, q.topic_id)
                for q in quotas(db, cfg)
                if q.topic_id in live and (not tid or tid == q.topic_id)
            ]
            if cfg
            else []
        )
    if not plan:
        raise RecordedRefusal(409, "Тест не настроен.")
    snapshots = draw(db, plan)
    purpose = kind
    if kind == "intermediate":
        trajectory = learning.sync_plan(db, course, member)
        if trajectory:
            item = trajectory.items[tid]
            if item.mastered_at:
                purpose = "review"
            trajectory.begin(item, user.id)
    last = db.scalar(select(func.max(Attempt.attempt_number)).filter_by(**context))
    now = utc_now()
    limit = cfg.time_limit_minutes
    a = Attempt(
        **context,
        course_id=cid,
        attempt_number=(last or 0) + 1,
        started_at=now,
        deadline_at=now + timedelta(minutes=limit) if limit else None,
        test_config_id=None if task_id else cfg.id,
        task_test_config_id=cfg.id if task_id else None,
        total_questions=len(snapshots),
        config_snapshot={
            **extra,
            "v": 1,
            "test_type": kind,
            "purpose": purpose,
            "topics": plan,
            "time_limit_minutes": limit,
            "mastery_threshold": str(course.mastery_threshold),
            "exam_threshold": str(course.exam_threshold),
            "curriculum_version": course.curriculum_version,
        },
    )
    db.add(a)
    db.flush()
    for q in snapshots:
        q.course_id = cid
        q.attempt_id = a.id
    db.add_all(snapshots)
    db.flush()
    return detail(db, a)


def summary(a):
    return {
        key: getattr(a, key)
        for key in (
            "id",
            "course_id",
            "enrollment_id",
            "test_type",
            "topic_id",
            "task_id",
            "attempt_number",
            "status",
            "started_at",
            "deadline_at",
            "finished_at",
            "cancel_reason",
            "total_questions",
        )
    }


def detail(db, a, result=False):
    data = summary(a)
    items = []
    for q, answer in questions(db, a):
        snap = q.question_snapshot
        item = {
            "id": q.id,
            "position": q.position,
            "question_text": snap["question_text"],
            "question_type": snap["question_type"],
            "options": [
                {"id": o["id"], "option_text": o["option_text"]}
                for o in snap["options"]
            ],
            "selected_option_ids": answer.selected_option_ids if answer else [],
        }
        if result:
            item.update(
                correct_option_ids=snap["correct_option_ids"],
                explanation=snap["explanation"],
                is_correct=bool(answer and answer.is_correct),
            )
        items.append(item)
    data["questions"] = items
    if result:
        parts = db.scalars(
            select(TopicResult)
            .filter_by(attempt_id=a.id)
            .order_by(TopicResult.topic_id)
        )
        data.update(
            correct_count=a.correct_count,
            incorrect_count=a.incorrect_count,
            score_percent=a.score_percent,
            topics=[
                {
                    "topic_id": p.topic_id,
                    "total_questions": p.total_questions,
                    "correct_count": p.correct_count,
                    "score_percent": p.score_percent,
                }
                for p in parts
            ],
        )
        if a.test_type == "final":
            data["exam_threshold"] = a.config_snapshot["exam_threshold"]
            data["passed"] = (
                db.scalar(select(Completion.id).filter_by(final_exam_attempt_id=a.id))
                is not None
            )
            for part in data["topics"]:
                part["title"] = a.config_snapshot["topic_titles"][str(part["topic_id"])]
        if a.task_id:
            data["task_completed"] = any(q["selected_option_ids"] for q in items)
    return data


def owned(user):
    courses.require(user, "student")
    return (
        select(Attempt)
        .join(Enrollment, Enrollment.id == Attempt.enrollment_id)
        .join(Course, Course.id == Attempt.course_id)
        .where(
            Enrollment.student_id == user.id,
            Enrollment.status == "active",
            Course.status == "active",
            Course.is_demo == user.is_demo,
        )
    )


def listing(db, user, params, **filters):
    query = owned(user).filter(
        *(getattr(Attempt, k) == v for k, v in filters.items() if v is not None)
    )
    due = owned(user).where(
        Attempt.status == "in_progress", Attempt.deadline_at < utc_now()
    )
    for cid, eid in db.execute(
        due.with_only_columns(Attempt.course_id, Attempt.enrollment_id)
        .distinct()
        .order_by(Attempt.course_id, Attempt.enrollment_id)
    ):
        db.get(Course, cid, with_for_update={"read": True})
        db.get(Enrollment, eid, with_for_update=True)
        open_attempts(db, eid)
    return paginate(
        db, query.order_by(Attempt.started_at.desc(), Attempt.id), params, summary
    )


def operate(db, user, aid, action, question=None, selection=None):
    cid = db.scalar(
        owned(user).where(Attempt.id == aid).with_only_columns(Attempt.course_id)
    )
    if not cid:
        raise HTTPException(404)
    courses.find(db, user, cid)
    member = content.enrollment(db, cid, user.id)
    a = db.scalar(
        select(Attempt).filter_by(id=aid, enrollment_id=member.id).with_for_update()
    )
    now = utc_now()
    if a.status == "in_progress" and is_overdue(now, a.deadline_at):
        finish(db, a, now)
    if action == "status":
        return summary(a) | {"server_time": now}
    if action == "get":
        return detail(db, a)
    if action == "result" or (action == "submit" and a.status == "submitted"):
        if a.status not in {"submitted", "expired"}:
            raise RecordedRefusal(409)
        return detail(db, a, True)
    if a.status != "in_progress":
        raise RecordedRefusal(409, "Попытка уже завершена.")
    if action == "resume":
        return detail(db, a)
    if action == "cancel":
        if a.test_type == "diagnostic":
            raise HTTPException(409, "Диагностику нельзя отменить.")
        finish(db, a, now, "student_cancelled")
        return summary(a)
    if action == "submit":
        finish(db, a, now)
        return detail(db, a, True)
    q = db.scalar(select(Snapshot).filter_by(attempt_id=aid, id=question))
    if not q:
        raise HTTPException(404)
    snap = q.question_snapshot
    ids = list(map(str, selection))
    if (
        len(set(ids)) != len(ids)
        or set(ids) - {o["id"] for o in snap["options"]}
        or (snap["question_type"] == "single_choice" and len(ids) > 1)
    ):
        raise HTTPException(422, "Недопустимый выбор.")
    answer = db.scalar(select(Answer).filter_by(attempt_question_id=q.id)) or Answer(
        attempt_question_id=q.id
    )
    answer.selected_option_ids = ids
    answer.answered_at = now
    db.add(answer)
    return {"selected_option_ids": ids}
