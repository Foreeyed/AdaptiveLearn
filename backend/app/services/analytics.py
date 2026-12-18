"""Read-only projections, including assessments made before plans existed."""

from collections import defaultdict
from fractions import Fraction

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import aliased

from app.models import Attempt, Enrollment, Topic, TopicResult, User
from app.services.learning import level, percentage


def members(course):
    return (
        select(Enrollment.id, User.id, User.first_name, User.last_name)
        .join(User, User.id == Enrollment.student_id)
        .where(
            Enrollment.course_id == course.id,
            Enrollment.status == "active",
            User.is_demo == course.is_demo,
        )
        .order_by(User.last_name, User.first_name, User.id)
    )


def scores(db, enrollment_ids, topic_ids=None):
    """Match sync_plan's diagnostic boundary and replay order using PostgreSQL DISTINCT ON."""
    diagnostic = aliased(Attempt)
    graded = ("submitted", "expired")
    result = TopicResult
    query = (
        select(
            result.enrollment_id,
            result.topic_id,
            result.correct_count,
            result.total_questions,
            Attempt.config_snapshot["mastery_threshold"].as_string(),
        )
        .join(Attempt, Attempt.id == result.attempt_id)
        .join(diagnostic, diagnostic.enrollment_id == result.enrollment_id)
        .join(Topic, Topic.id == result.topic_id)
        .where(
            result.enrollment_id.in_(enrollment_ids),
            Topic.is_active,
            Topic.archived_at.is_(None),
            diagnostic.test_type == "diagnostic",
            diagnostic.status.in_(graded),
            Attempt.status.in_(graded),
            (Attempt.id == diagnostic.id)
            | (
                (Attempt.test_type == "intermediate")
                & (Attempt.started_at >= diagnostic.finished_at)
            ),
        )
        .ext(distinct_on(result.enrollment_id, result.topic_id))
        .order_by(
            result.enrollment_id,
            result.topic_id,
            Attempt.finished_at.desc(),
            Attempt.test_type.desc(),
            Attempt.id.desc(),
        )
    )
    if topic_ids is not None:
        query = query.where(result.topic_id.in_(topic_ids))
    values = defaultdict(dict)
    for eid, tid, correct, total, threshold in db.execute(query):
        values[eid][tid] = (Fraction(correct, total), level(correct, total, threshold))
    return values


def average(values):
    return percentage(sum(values) / len(values)) if values else None


def metrics(topics, values):
    required = [t.id for t in topics if t.is_required]
    mastered = sum(tid in values and values[tid][1] == "high" for tid in required)
    return {
        "required": len(required),
        "mastered": mastered,
        "progress_percent": percentage(Fraction(mastered, len(required)))
        if required
        else None,
        "average_score": average([score for score, _ in values.values()]),
    }


def by_student(rows, topics, values):
    return [
        dict(student_id=sid, name=f"{first} {last}", **metrics(topics, values[eid]))
        for eid, sid, first, last in rows
    ]


def by_topic(topics, values):
    groups = defaultdict(list)
    for results in values.values():
        for tid, pair in results.items():
            groups[tid].append(pair)
    return [
        {
            "topic_id": t.id,
            "title": t.title,
            "assessed": len(groups[t.id]),
            "mastered": sum(rank == "high" for _, rank in groups[t.id]),
            "average_score": average([ratio for ratio, _ in groups[t.id]]),
        }
        for t in topics
    ]


def overview(db, rows):
    topics = defaultdict(list)
    for topic in db.scalars(
        select(Topic).where(
            Topic.course_id.in_([cid for cid, _, _ in rows]),
            Topic.is_active,
            Topic.archived_at.is_(None),
        )
    ):
        topics[topic.course_id].append(topic)
    values = scores(db, [eid for _, _, eid in rows])
    return [
        dict(course_id=cid, title=title, **metrics(topics[cid], values[eid]))
        for cid, title, eid in rows
    ]
