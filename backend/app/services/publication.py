"""C11 publication checks, evaluated under the course write lock."""

from collections import Counter

from fastapi import HTTPException
from sqlalchemy import func, select, update

from app.models import (
    Enrollment,
    Invitation,
    Notification,
    Question,
    QuestionOption,
    Task,
    TaskConfig,
    TestConfig,
    TestTopicConfig,
)
from app.models.common import utc_now
from app.repositories.courses import topics
from app.services.assessment_results import restrict_access
from app.services.courses import audit, find

LABELS = {
    "diagnostic": "Диагностика",
    "intermediate": "Промежуточный тест",
    "final": "Итоговый экзамен",
}
TRANSITIONS = {
    "draft": {"active", "archived"},
    "active": {"suspended", "archived"},
    "suspended": {"active", "archived"},
}


def available_questions(db, ids):
    correct = func.count().filter(QuestionOption.is_correct)
    query = (
        select(Question.topic_id, Question.question_type)
        .join(QuestionOption)
        .where(
            Question.topic_id.in_(ids),
            Question.is_active,
            Question.archived_at.is_(None),
            QuestionOption.archived_at.is_(None),
        )
        .group_by(Question.id)
        .having(
            func.count() >= 2,
            ((Question.question_type == "single_choice") & (correct == 1))
            | ((Question.question_type == "multiple_choice") & (correct >= 2)),
        )
    )
    return Counter((tid, kind) for tid, kind in db.execute(query))


def problems(db, cid):
    program = {t.id: t for t in db.scalars(topics(cid))}
    issues = []
    if not any(t.is_required for t in program.values()):
        issues.append("Добавьте обязательную тему.")
    counts = available_questions(db, list(program))
    tests = (
        select(Task, TaskConfig)
        .outerjoin(TaskConfig, TaskConfig.task_id == Task.id)
        .where(
            Task.topic_id.in_(program.keys()),
            Task.task_type == "auto_test",
            Task.is_active,
            Task.archived_at.is_(None),
        )
    )
    for task, config in db.execute(tests):
        if (
            not config
            or config.single_choice_count > counts[task.topic_id, "single_choice"]
            or config.multiple_choice_count > counts[task.topic_id, "multiple_choice"]
        ):
            issues.append(
                f"Автотест «{task.title}» — проверьте настройки и количество вопросов."
            )
    configs = set(
        db.scalars(
            select(TestConfig.test_type).where(
                TestConfig.course_id == cid, TestConfig.is_active
            )
        )
    )
    quotas = db.scalars(
        select(TestTopicConfig).where(
            TestTopicConfig.course_id == cid,
            TestTopicConfig.topic_id.in_(program.keys()),
        )
    )
    coverage = {key: set() for key in LABELS}
    for quota in quotas:
        test = quota.test_type
        if test not in configs:
            continue
        tid = quota.topic_id
        coverage[test].add(tid)
        for kind, n, label in [
            ("single_choice", quota.single_choice_count, "один ответ"),
            ("multiple_choice", quota.multiple_choice_count, "несколько ответов"),
        ]:
            available = counts[tid, kind]
            if n > available:
                issues.append(
                    f"{LABELS[test]} · {program[tid].title} · {label}. Нужно {n}, доступно {available}."
                )
    for test, label in LABELS.items():
        if test not in configs:
            issues.append(f"{label} — настройте и включите тест.")
        elif not coverage[test]:
            issues.append(f"{label} — выберите вопросы по темам.")
        elif test == "intermediate":
            for tid, t in program.items():
                if tid not in coverage[test]:
                    issues.append(f"{label} — добавьте вопросы по теме «{t.title}».")
    return issues


def close_codes(db, cid):
    db.execute(
        update(Invitation)
        .where(Invitation.course_id == cid, Invitation.is_active)
        .values(is_active=False)
    )


def transition(db, user, cid, status):
    course = find(db, user, cid, write=True)
    if status not in TRANSITIONS[course.status]:
        raise HTTPException(409, "Переход между этими статусами недоступен.")
    if status == "active":
        issues = problems(db, cid)
        if issues:
            raise HTTPException(
                409,
                [
                    {"field": "activation", "type": "not_ready", "message": msg}
                    for msg in issues
                ],
            )
    if status in {"archived", "suspended"}:
        restrict_access(db, "course_" + status, course_id=cid)
    if status == "archived":
        course.archived_at = utc_now()
        close_codes(db, cid)
    audit(
        db, user, course, "course.status", {"status": course.status}, {"status": status}
    )
    if course.status != "draft":
        message = {
            "active": "Обучение возобновлено.",
            "suspended": "Обучение приостановлено.",
            "archived": "Дисциплина в архиве.",
        }[status]
        students = select(Enrollment.student_id).filter_by(
            course_id=cid, status="active"
        )
        db.add_all(
            Notification(
                user_id=sid,
                notification_type="access_changed",
                title=course.title,
                message=message,
            )
            for sid in db.scalars(students)
        )
    course.status = status
    db.flush()
    return course
