from datetime import timedelta
from uuid import UUID

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError
from test_learning import plan, seed, take

from app.models import (
    Attempt,
    Completion,
    Prerequisite,
    Question,
    QuestionOption,
    Topic,
)
from app.models import TestConfig as Config
from app.models import TestTopicConfig as Quota
from app.models.common import utc_now
from app.services import attempts


def test_optional_ancestor(db, teacher, browser, make_user, authorize):
    student = make_user("student")
    course, (a, b, last) = seed(db, teacher, student)
    last.is_required = False
    db.flush()
    authorize(student)
    c = browser[0]
    take(c, course)
    state = plan(c, course)
    assert state["progress_percent"] == 100 and not state["exam_available"]
    assert a.title in state["exam_reason"]
    data = {"course_id": str(course.id), "test_type": "final"}
    assert c.post("tests/start", json=data).status_code == 409
    take(c, course, a, 2)
    assert plan(c, course)["exam_available"]
    take(c, course, a, 1)
    assert not plan(c, course)["exam_available"]
    take(c, course, a, 2)
    db.execute(
        update(Question).where(Question.topic_id == b.id).values(is_active=False)
    )
    assert not plan(c, course)["exam_available"]
    assert c.post("tests/start", json=data).status_code == 409


def ten_topics(db, teacher, student):
    course, topics = seed(db, teacher, student)
    topics[0].is_required = True
    for pos in range(4, 11):
        topic = Topic(
            course_id=course.id, title=f"Тема {pos}", position=pos, is_required=True
        )
        topics.append(topic)
        db.add(topic)
        db.flush()
        q = Question(
            topic_id=topic.id, question_text="Вопрос", question_type="single_choice"
        )
        db.add(q)
        db.flush()
        db.add_all(
            QuestionOption(
                question_id=q.id, position=i, option_text=str(i), is_correct=i == 1
            )
            for i in [1, 2]
        )
    for cfg in db.scalars(
        select(Config).where(
            Config.course_id == course.id, Config.test_type != "intermediate"
        )
    ):
        db.execute(delete(Quota).filter_by(test_config_id=cfg.id))
        for t in topics:
            db.add(
                Quota(
                    test_config_id=cfg.id,
                    course_id=course.id,
                    topic_id=t.id,
                    test_type=cfg.test_type,
                    single_choice_count=1,
                    multiple_choice_count=0,
                )
            )
    db.flush()
    return course, topics


@pytest.mark.parametrize("expire", [True, False])
def test_snapshot(db, teacher, browser, make_user, authorize, monkeypatch, expire):
    student = make_user("student")
    course, topics = ten_topics(db, teacher, student)
    authorize(student)
    c = browser[0]
    take(c, course, correct=10)
    before = plan(c, course)
    assert before["exam_available"]
    data = {"course_id": str(course.id), "test_type": "final"}
    test = c.post("tests/start", json=data).json()
    path = "tests/attempts/" + test["id"]
    for q in test["questions"][:9]:
        assert (
            c.put(
                path + "/answers/" + q["id"],
                json={"selected_option_ids": [q["options"][0]["id"]]},
            ).status_code
            == 200
        )
    aid = UUID(test["id"])
    snapshot = db.get(Attempt, aid).config_snapshot
    admission = snapshot["admission"]
    assert (
        len(admission["required_topic_ids"])
        == len(admission["mastered_topic_ids"])
        == 10
    )
    assert set(admission["ancestor_topic_ids"]) == {str(t.id) for t in topics[:2]}
    course.exam_threshold = 95
    course.curriculum_version += 1
    new = Topic(course_id=course.id, title="Новая", position=11, is_required=True)
    db.add(new)
    db.flush()
    db.add(
        Prerequisite(
            course_id=course.id, topic_id=topics[0].id, prerequisite_topic_id=new.id
        )
    )
    db.flush()
    if expire:
        monkeypatch.setattr(
            attempts, "utc_now", lambda: utc_now() + timedelta(minutes=6)
        )
        assert c.get(path + "/status").json()["status"] == "expired"
    else:
        assert c.post(path + "/submit").status_code == 200
    result = c.get(path + "/result").json()
    assert result["passed"] and float(result["score_percent"]) == 90
    state = plan(c, course)
    assert state["completion"]["final_exam_attempt_id"] == test["id"]
    assert state["average_score"] == 100 and state["progress_percent"] == 90.91
    assert not state["exam_available"]
    assert db.get(Attempt, aid).config_snapshot == snapshot
    for command in [delete(Completion), update(Completion).values(final_score=99)]:
        with pytest.raises(DBAPIError), db.begin_nested():
            db.execute(command.where(Completion.final_exam_attempt_id == aid))


def test_concurrent_final(db_engine):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from uuid import uuid4

    from fastapi import HTTPException
    from sqlalchemy.orm import Session

    from app.models import Notification, Task, TaskConfig, User

    with Session(db_engine, expire_on_commit=False) as db, db.begin():
        teacher, student = [
            User(
                email=f"{uuid4()}@example.com",
                role=role,
                first_name="A",
                last_name="B",
                password_hash="test",
                email_verified_at=utc_now(),
            )
            for role in ["teacher", "student"]
        ]
        db.add_all([teacher, student])
        db.flush()
        course, topics = seed(db, teacher, student)
        task = Task(
            topic_id=topics[0].id,
            course_id=course.id,
            tier="practice",
            position=3,
            title="Авто",
            description="Тест",
            task_type="auto_test",
        )
        db.add(task)
        db.flush()
        db.add(
            TaskConfig(
                task_id=task.id,
                course_id=course.id,
                single_choice_count=1,
                multiple_choice_count=0,
            )
        )
        db.flush()
        for kind, tid in [("diagnostic", None), ("intermediate", topics[-1].id)]:
            row = attempts.start(db, student, kind, course.id, tid)
            for q in row["questions"]:
                attempts.operate(
                    db, student, row["id"], "answer", q["id"], [q["options"][0]["id"]]
                )
            attempts.operate(db, student, row["id"], "submit")

    def race(*actions):
        barrier = Barrier(2, timeout=10)

        def run(action):
            with Session(db_engine, autoflush=False) as db, db.begin():
                barrier.wait()
                try:
                    if action == "submit":
                        return attempts.operate(db, student, aid, "submit")["passed"]
                    return attempts.start(
                        db,
                        student,
                        action,
                        course.id,
                        topics[0].id if action == "intermediate" else None,
                        task.id if action == "auto_test" else None,
                    )["id"]
                except HTTPException as error:
                    assert error.status_code == 409
                    return None

        with ThreadPoolExecutor(2) as pool:
            return list(pool.map(run, actions))

    for kind in ["auto_test", "intermediate", "final"]:
        starts = race("final", kind)
        assert starts.count(None) == 1
        with Session(db_engine) as db, db.begin():
            attempts.operate(db, student, next(filter(None, starts)), "cancel")
    with Session(db_engine) as db, db.begin():
        row = attempts.start(db, student, "final", course.id)
        aid = row["id"]
        for q in row["questions"]:
            attempts.operate(
                db, student, aid, "answer", q["id"], [q["options"][0]["id"]]
            )
    assert race("submit", "submit") == [True, True]
    with Session(db_engine) as db:
        assert db.scalars(select(Completion).filter_by(final_exam_attempt_id=aid)).one()
        assert db.scalars(
            select(Notification).filter_by(
                user_id=student.id, notification_type="course_completed"
            )
        ).one()


@pytest.mark.parametrize("overdue", [True, False])
def test_revoke_during_exam(
    db, teacher, browser, make_user, authorize, monkeypatch, overdue
):
    from app.services import assessment_results

    student = make_user("student")
    course, topics = seed(db, teacher, student)
    c = browser[0]
    authorize(student)
    take(c, course, correct=2)
    take(c, course, topics[-1], correct=2)
    test = c.post(
        "tests/start", json={"course_id": str(course.id), "test_type": "final"}
    ).json()
    path = "tests/attempts/" + test["id"]
    for q in test["questions"]:
        assert (
            c.put(
                path + "/answers/" + q["id"],
                json={"selected_option_ids": [q["options"][0]["id"]]},
            ).status_code
            == 200
        )
    if overdue:
        monkeypatch.setattr(
            assessment_results, "utc_now", lambda: utc_now() + timedelta(minutes=6)
        )
    authorize(teacher)
    assert c.delete(f"courses/{course.id}/students/{student.id}").status_code == 204
    aid = UUID(test["id"])
    row = db.get(Attempt, aid)
    assert row.status == ("expired" if overdue else "cancelled")
    assert (
        bool(db.scalar(select(Completion).filter_by(final_exam_attempt_id=aid)))
        == overdue
    )
    authorize(student)
    assert c.post(path + "/submit").status_code == 404
