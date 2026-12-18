"""Admission is evaluated under course and enrollment locks, never at grading."""

from sqlalchemy import select

from app.models import Attempt, Completion, TestConfig, TestTopicConfig, User
from app.services.publication import available_questions


def bank_ready(db, current):
    rows = db.scalars(
        select(TestTopicConfig)
        .join(TestConfig, TestConfig.id == TestTopicConfig.test_config_id)
        .where(
            TestConfig.course_id == current.course.id,
            TestConfig.test_type == "final",
            TestConfig.is_active,
            TestTopicConfig.topic_id.in_(current.topics.keys()),
        )
    ).all()
    counts = available_questions(db, [r.topic_id for r in rows])
    return bool(rows) and all(
        r.single_choice_count <= counts[r.topic_id, "single_choice"]
        and r.multiple_choice_count <= counts[r.topic_id, "multiple_choice"]
        for r in rows
    )


def admission(current):
    required = {t.id for t in current.topics.values() if t.is_required}
    ancestors = set()
    pending = list(required)
    while pending:
        for parent in current.graph.get(pending.pop(), ()):
            if parent not in ancestors:
                ancestors.add(parent)
                pending.append(parent)
    mastered = {
        k
        for k in required | ancestors
        if k in current.items and current.items[k].mastery_status == "mastered"
    }
    missing = (required | ancestors) - mastered
    if missing:
        titles = [t.title for t in current.topics.values() if t.id in missing]
        return (
            None,
            "Сначала освойте обязательные темы и их предпосылки — " + ", ".join(titles),
        )
    if not required or not bank_ready(current.db, current):
        return None, "Преподавателю нужно проверить настройки экзамена и банк вопросов."
    return {
        "required_topic_ids": sorted(map(str, required)),
        "ancestor_topic_ids": sorted(map(str, ancestors)),
        "mastered_topic_ids": sorted(map(str, mastered)),
    }, None


def readiness(current):
    if current is None:
        return None, "Сначала пройдите диагностику.", None
    db = current.db
    member = current.member
    done = db.scalar(select(Completion).filter_by(enrollment_id=member.id))
    if done:
        return (
            None,
            "Дисциплина завершена.",
            {
                "final_exam_attempt_id": done.final_exam_attempt_id,
                "completed_at": done.completed_at,
                "final_score": done.final_score,
            },
        )
    if db.get(User, member.student_id).status != "active":
        return None, "Доступ к обучению приостановлен.", None
    if db.scalar(
        select(Attempt.id).filter_by(enrollment_id=member.id, status="in_progress")
    ):
        return (
            None,
            "Сначала завершите открытую попытку в разделе «Тестирование».",
            None,
        )
    snapshot, reason = admission(current)
    return snapshot, reason, None
