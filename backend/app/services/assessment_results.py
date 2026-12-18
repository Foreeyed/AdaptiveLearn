"""One terminal transition under enrollment, then attempt locks."""

from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import func, select

from app.core.database import get_session_factory
from app.models import (
    Answer,
    Attempt,
    Course,
    Enrollment,
    Snapshot,
    Submission,
    TopicResult,
)
from app.models.common import utc_now
from app.services.learning import after_attempt
from app.services.scoring import grade, is_overdue


def questions(db, a):
    return db.execute(
        select(Snapshot, Answer)
        .outerjoin(Answer)
        .where(Snapshot.attempt_id == a.id)
        .order_by(Snapshot.position)
    ).all()


def finish(db, a, now, reason=None):
    if a.status != "in_progress":
        return
    overdue = is_overdue(now, a.deadline_at)
    if reason and not overdue:
        a.status = "cancelled"
        a.finished_at = now
        a.cancel_reason = reason
        db.flush()
        return
    groups = defaultdict(list)
    pairs = []
    for q, answer in questions(db, a):
        pair = (
            answer.selected_option_ids if answer else [],
            q.question_snapshot["correct_option_ids"],
        )
        if answer:
            answer.is_correct = bool(grade([pair]).correct_count)
        groups[q.topic_id].append(pair)
        pairs.append(pair)
    # Persist answer grades before the terminal state seals them in PostgreSQL.
    db.flush()
    score = grade(pairs)
    a.status = "expired" if overdue else "submitted"
    a.finished_at = now
    a.submitted_at = None if overdue else now
    a.correct_count = score.correct_count
    a.incorrect_count = score.incorrect_count
    a.score_percent = score.percent
    for tid, answers in groups.items():
        part = grade(answers)
        db.add(
            TopicResult(
                attempt_id=a.id,
                enrollment_id=a.enrollment_id,
                course_id=a.course_id,
                topic_id=tid,
                total_questions=part.total_questions,
                correct_count=part.correct_count,
                score_percent=part.percent,
            )
        )
    if a.task_id and any(selected for selected, _ in pairs):
        last = db.scalar(
            select(func.max(Submission.submission_number)).filter_by(
                enrollment_id=a.enrollment_id, task_id=a.task_id
            )
        )
        db.add(
            Submission(
                enrollment_id=a.enrollment_id,
                course_id=a.course_id,
                task_id=a.task_id,
                task_type="auto_test",
                submission_number=(last or 0) + 1,
                test_attempt_id=a.id,
                status="completed",
                submitted_at=now,
                completed_at=now,
                updated_at=now,
            )
        )
    db.flush()
    after_attempt(db, a)


def open_attempts(db, eid, reason=None):
    rows = db.scalars(
        select(Attempt)
        .filter_by(enrollment_id=eid, status="in_progress")
        .order_by(Attempt.id)
        .with_for_update()
    ).all()
    now = utc_now()
    for a in rows:
        if is_overdue(now, a.deadline_at):
            finish(db, a, now)
    active = [a for a in rows if a.status == "in_progress"]
    if reason == "student_left" and any(a.test_type == "diagnostic" for a in active):
        raise HTTPException(409, "Сначала завершите диагностику.")
    if reason:
        for a in active:
            finish(db, a, now, reason)
    return active


def restrict_access(db, reason, **scope):
    for eid in db.scalars(
        select(Enrollment.id)
        .filter_by(**scope)
        .order_by(Enrollment.id)
        .with_for_update()
    ):
        open_attempts(db, eid, reason)


def sweep():
    factory = get_session_factory()
    with factory() as db:
        candidates = db.execute(
            select(Attempt.course_id, Attempt.enrollment_id, Attempt.id)
            .where(Attempt.status == "in_progress", Attempt.deadline_at < utc_now())
            .order_by(Attempt.deadline_at)
        ).all()
    for cid, eid, aid in candidates:
        with factory.begin() as db:
            if not db.get(
                Course, cid, with_for_update={"read": True, "skip_locked": True}
            ):
                continue
            if not db.get(Enrollment, eid, with_for_update={"skip_locked": True}):
                continue
            a = db.get(Attempt, aid, with_for_update={"skip_locked": True})
            now = utc_now()
            if a and a.status == "in_progress" and is_overdue(now, a.deadline_at):
                finish(db, a, now)
