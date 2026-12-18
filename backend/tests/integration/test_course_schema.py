from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Course, Enrollment, Prerequisite, Topic, User
from app.models.common import utc_now


def person(db, role):
    row = User(
        email=f"{uuid4()}@example.com",
        first_name="Иван",
        last_name="Смирнов",
        role=role,
        password_hash="test",
        email_verified_at=utc_now(),
    )
    db.add(row)
    db.flush()
    return row


def test_course_constraints(db):
    teacher = person(db, "teacher")

    def add(row):
        db.add(row)
        db.flush()
        return row

    a, b = [add(Course(teacher_id=teacher.id, title=t)) for t in ("A", "B")]
    assert a.status == "draft" and a.mastery_threshold == 80 and a.exam_threshold == 70
    one, two = [
        add(Topic(course_id=c.id, title="T", position=1, is_required=True))
        for c in (a, b)
    ]
    for invalid in (
        Course(teacher_id=teacher.id, title="X", mastery_threshold=49),
        Course(teacher_id=teacher.id, title="Y", status="archived"),
        Enrollment(course_id=a.id, student_id=teacher.id, status="revoked"),
        Topic(course_id=a.id, title="T2", position=1, is_required=False),
        Prerequisite(topic_id=one.id, course_id=a.id, prerequisite_topic_id=two.id),
        Prerequisite(topic_id=one.id, course_id=a.id, prerequisite_topic_id=one.id),
    ):
        with pytest.raises(IntegrityError), db.begin_nested():
            add(invalid)
