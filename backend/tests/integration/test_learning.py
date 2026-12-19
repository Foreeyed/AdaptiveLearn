from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import (
    Course,
    Enrollment,
    Material,
    Notification,
    Plan,
    PlanLog,
    Prerequisite,
    Question,
    QuestionOption,
    Task,
    Topic,
)
from app.models import TestConfig as Config
from app.models import TestTopicConfig as Quota
from app.models.common import utc_now
from app.services import assessment_results, attempts


def seed(db, teacher, student):
    course = Course(title="Алгебра", teacher_id=teacher.id, status="active")
    db.add(course)
    db.flush()
    topics = [
        Topic(course_id=course.id, title=name, is_required=i != 1, position=i)
        for i, name in enumerate(["Числа", "Дроби", "Уравнения"], 1)
    ]
    db.add_all([*topics, Enrollment(course_id=course.id, student_id=student.id)])
    db.flush()
    a, b, c = topics
    for parent, child in [(a, b), (b, c)]:
        db.add(
            Prerequisite(
                course_id=course.id, topic_id=child.id, prerequisite_topic_id=parent.id
            )
        )
    for kind in ["diagnostic", "intermediate", "final"]:
        config = Config(
            course_id=course.id, test_type=kind, is_active=True, time_limit_minutes=5
        )
        db.add(config)
        db.flush()
        for topic in topics[:2] if kind == "diagnostic" else topics:
            db.add(
                Quota(
                    course_id=course.id,
                    test_type=kind,
                    test_config_id=config.id,
                    topic_id=topic.id,
                    single_choice_count=2,
                    multiple_choice_count=0,
                )
            )
    for topic in topics:
        for i in [1, 2]:
            q = Question(
                topic_id=topic.id,
                question_text=f"{topic.title} · {i} + 1",
                question_type="single_choice",
            )
            db.add(q)
            db.flush()
            db.add_all(
                QuestionOption(
                    question_id=q.id,
                    position=j,
                    option_text=str(i + j),
                    is_correct=j == 1,
                )
                for j in [1, 2]
            )
    for i, tier in enumerate(["basic", "core", "extended"], 1):
        db.add(
            Material(
                topic_id=a.id,
                course_id=course.id,
                tier=tier,
                position=i,
                title="Теория " + tier,
                content="Разбор",
            )
        )
    for i, tier in enumerate(["practice", "extended"], 1):
        db.add(
            Task(
                topic_id=a.id,
                course_id=course.id,
                tier=tier,
                position=i,
                title="Задача " + tier,
                description="Выполните",
                task_type="self_assessment",
            )
        )
    db.flush()
    return course, topics


@pytest.fixture
def lesson(db, teacher, browser, make_user, authorize):
    student = make_user("student")
    course, topics = seed(db, teacher, student)
    authorize(student)
    return browser[0], course, topics, student


def plan(c, course, student=None):
    url = f"courses/{course.id}/learning-plan"
    if student:
        url += f"?student_id={student.id}"
    res = c.get(url)
    assert res.status_code == 200, res.text
    return res.json()


def take(c, course, topic=None, correct=0, send=True):
    data = {"course_id": str(course.id), "test_type": "diagnostic"}
    if topic:
        data.update(topic_id=str(topic.id), test_type="intermediate")
    res = c.post("tests/start", json=data)
    assert res.status_code == 201, res.text
    path = "tests/attempts/" + res.json()["id"]
    for q in res.json()["questions"]:
        if q["question_text"].startswith("Дроби") or correct:
            if correct and not q["question_text"].startswith("Дроби"):
                correct -= 1
            assert (
                c.put(
                    path + "/answers/" + q["id"],
                    json={"selected_option_ids": [q["options"][0]["id"]]},
                ).status_code
                == 200
            )
    if send:
        response = c.post(path + "/submit")
        assert response.status_code == 200, response.text
    return path


def test_path(lesson, db):
    c, course, (a, _b, last), _ = lesson
    assert plan(c, course)["diagnostic_required"]
    path = take(c, course)
    result = plan(c, course)
    assert result["progress_percent"] == result["average_score"] == 50
    first, middle, end = result["items"]
    assert first["prerequisite_ids"] == []
    assert middle["prerequisite_ids"] == [str(a.id)]
    assert end["prerequisite_ids"] == [middle["topic_id"]]
    assert (
        first["failure_streak"] == 0
        and first["assignments"][0]["title"] == "Теория basic"
    )
    assert (
        middle["mastery_status"] == "mastered"
        and middle["availability_status"] == "locked"
    )
    assert end["mastery_status"] == "not_assessed" and end["blocked_by"] == [str(a.id)]
    assert c.get(f"topics/{last.id}/materials").status_code == 403
    assert c.post(f"learning/topics/{last.id}/start").status_code == 403
    assert c.post(path + "/submit").status_code == 200
    assert plan(c, course) == result
    take(c, course, a, 2)
    assert c.get(f"topics/{last.id}/materials").status_code == 200
    assert (
        c.post(f"learning/topics/{last.id}/start").json()["mastery_status"]
        == "in_progress"
    )
    stamp = plan(c, course)["items"][0]["mastered_at"]
    for n in [1, 2, 3]:
        take(c, course, a, 1)
        item = plan(c, course)["items"][0]
        assert (
            item["mastery_status"] == "requires_review" and item["failure_streak"] == n
        )
        assert item["priority"] == "medium"
        assert len(item["assignments"]) == min(n, 2)
        assert c.get(f"topics/{last.id}/tasks").status_code == 403
    assert db.scalar(
        select(Notification).filter_by(
            user_id=course.teacher_id, notification_type="repeated_failure"
        )
    )
    take(c, course, a, 2)
    item = plan(c, course)["items"][0]
    assert (
        item["mastered_at"] == stamp
        and item["failure_streak"] == 0
        and not item["assignments"]
    )


def test_manual(lesson, db, authorize, teacher, make_user):
    c, course, (a, _b, _last), student = lesson
    take(c, course)
    first, second, _ = plan(c, course)["items"]
    url = "learning/plan-items/" + first["id"]
    change = {"reason": "Проверка", "priority": "low"}
    assert c.patch(url, json=change).status_code == 403
    authorize(make_user("teacher"))
    assert c.patch(url, json=change).status_code == 404
    authorize(teacher)
    assert c.patch(url, json=change | {"mastery_status": "mastered"}).status_code == 422
    assert c.patch(url, json=change).json()["priority"] == "low"
    assert (
        c.patch("learning/plan-items/" + second["id"], json=change).status_code == 409
    )
    assert c.post(url + "/review", json={"reason": "Повторите"}).status_code == 200
    key = db.scalar(select(Material.id).filter_by(topic_id=a.id, tier="core"))
    data = {"reason": "Разбор", "assignment_type": "material", "target_id": str(key)}
    assert c.post(url + "/assignments", json=data).status_code == 201
    assert c.post(url + "/assignments", json=data).status_code == 409
    authorize(student)
    take(c, course, a, 2)
    manual = plan(c, course)["items"][0]["assignments"]
    assert len(manual) == 1 and manual[0]["source"] == "teacher"
    assert (
        c.put(f"materials/{key}/progress", json={"is_completed": True}).status_code
        == 200
    )
    assert not plan(c, course)["items"][0]["assignments"]
    authorize(teacher)
    assert c.patch(url, json={"reason": "Порядок", "position": 3}).status_code == 200
    assert plan(c, course, student)["items"][-1]["id"] == first["id"]
    assert (
        c.get(f"learning/history?course_id={course.id}&student_id={student.id}").json()[
            "pagination"
        ]["total"]
        > 5
    )


def test_rebuild(lesson, db, monkeypatch):
    c, course, _, _ = lesson
    with monkeypatch.context() as patch:
        patch.setattr(assessment_results, "after_attempt", lambda *_: None)
        take(c, course, correct=1)
    assert not db.scalar(select(Plan).filter_by(course_id=course.id))
    course.mastery_threshold = 50
    db.flush()
    result = plan(c, course)
    assert result["items"][0]["knowledge_level"] == "medium"
    db.add(Topic(course_id=course.id, position=4, title="Новая", is_required=True))
    course.curriculum_version += 1
    db.flush()
    new = plan(c, course)
    assert new["items"][-1]["mastery_status"] == "not_assessed"
    assert len(new["items"]) == 4
    count = len(db.scalars(select(PlanLog).filter_by(learning_plan_id=new["id"])).all())
    assert plan(c, course) == new
    assert (
        len(db.scalars(select(PlanLog).filter_by(learning_plan_id=new["id"])).all())
        == count
    )


def test_expiry(lesson, monkeypatch):
    c, course, _, _ = lesson
    path = take(c, course, send=False)
    monkeypatch.setattr(attempts, "utc_now", lambda: utc_now() + timedelta(minutes=6))
    assert c.post(path + "/submit").status_code == 409
    assert plan(c, course)["items"][1]["mastery_status"] == "mastered"


def test_sync_and_manual_replacement(lesson, db, authorize, teacher):
    c, course, (a, _, last), student = lesson
    basic = db.scalar(select(Material).filter_by(topic_id=a.id, tier="basic"))
    basic.archived_at = utc_now()
    basic.is_active = False
    db.flush()
    take(c, course)
    item = plan(c, course)["items"][0]
    assert item["assignments"][0]["title"] == "Теория core"
    assert db.scalar(
        select(Notification).filter_by(
            user_id=teacher.id, notification_type="content_missing"
        )
    )
    authorize(teacher)
    resource = db.scalar(select(Task).filter_by(topic_id=a.id, tier="practice"))
    data = {
        "assignment_type": "task",
        "target_id": str(resource.id),
        "reason": "Практика",
    }
    path = "learning/plan-items/" + item["id"] + "/assignments"
    saved = c.post(path, json=data).json()["assignments"][-1]
    url = "learning/assignments/" + saved["id"]
    assert c.patch(url, json=data | {"target_id": str(basic.id)}).status_code == 404
    assert len(plan(c, course, student)["items"][0]["assignments"]) == 2
    core = item["assignments"][0]["target_id"]
    response = c.patch(
        url, json={"assignment_type": "material", "target_id": core, "reason": "Теория"}
    )
    assert response.status_code == 200
    manual = response.json()["assignments"]
    assert len(manual) == 1 and manual[0]["source"] == "teacher"
    last.archived_at = utc_now()
    last.is_active = False
    course.curriculum_version += 1
    db.flush()
    synced = plan(c, course, student)
    assert len(synced["items"]) == 2 and synced["progress_percent"] == 100
    assert synced["items"][0]["assignments"] == manual
    assert (
        c.post(
            "learning/assignments/" + manual[0]["id"] + "/cancel",
            json={"reason": "Отмена"},
        ).status_code
        == 200
    )
    authorize(student)
    assert not plan(c, course)["items"][0]["assignments"]


def test_concurrent_bootstrap(db_engine):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from uuid import uuid4

    from sqlalchemy.orm import Session

    from app.models import User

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
        course, _ = seed(db, teacher, student)
        aid = attempts.start(db, student, "diagnostic", course.id)["id"]
    barrier = Barrier(2, timeout=10)

    def submit():
        with Session(db_engine, autoflush=False) as db, db.begin():
            barrier.wait()
            return attempts.operate(db, student, aid, "submit")["status"]

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(submit) for _ in range(2)]
        assert [f.result() for f in futures] == ["submitted", "submitted"]
    with Session(db_engine) as db:
        plan_id = db.scalars(select(Plan.id).filter_by(course_id=course.id)).one()
        assert (
            len(
                db.scalars(
                    select(PlanLog).filter_by(
                        learning_plan_id=plan_id, change_type="assessment"
                    )
                ).all()
            )
            == 2
        )


def test_auto_credit_does_not_change_mastery(lesson, db):
    from app.models import TaskConfig

    c, course, (topic, _, _), _ = lesson
    task = Task(
        topic_id=topic.id,
        course_id=course.id,
        tier="practice",
        position=3,
        title="Автотест",
        description="Ответьте",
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
    take(c, course, correct=1)
    before = plan(c, course)
    current = before["items"][0]
    assert len(current["assignments"]) == 2
    new = c.post(f"tasks/{task.id}/auto-attempts/start").json()
    path = "tests/attempts/" + new["id"]
    q = new["questions"][0]
    assert (
        c.put(
            path + "/answers/" + q["id"],
            json={"selected_option_ids": [q["options"][1]["id"]]},
        ).status_code
        == 200
    )
    assert c.post(path + "/submit").json()["task_completed"]
    after = plan(c, course)
    assert before["average_score"] == after["average_score"]
    overview = c.get("analytics/student/overview").json()["data"][0]
    assert overview["average_score"] == before["average_score"]
    assert current["latest_result_id"] == after["items"][0]["latest_result_id"]
    assert [a["title"] for a in after["items"][0]["assignments"]] == ["Задача practice"]


def test_recommendations_and_immutable_log(lesson, db, authorize, teacher, make_user):
    from sqlalchemy import delete
    from sqlalchemy.exc import DBAPIError

    c, course, (a, _, _), student = lesson
    take(c, course, correct=2)
    item = plan(c, course)["items"][0]
    url = f"learning/topics/{a.id}"
    assert c.post(url + "/review").json()["mastery_status"] == "mastered"
    authorize(teacher)
    assert (
        c.post(
            "learning/plan-items/" + item["id"] + "/review",
            json={"reason": "Закрепление"},
        ).status_code
        == 200
    )
    authorize(student)
    assert c.get(url + "/status").json()["review_request"] == "Закрепление"
    rec = c.get(f"learning/recommendations?course_id={course.id}&page_size=1").json()
    assert rec["pagination"]["total"] == 2
    assert rec["data"][0]["mastery_status"] == "not_assessed"
    take(c, course, a, 2)
    assert c.get(url + "/status").json()["review_request"] is None
    other = make_user("student")
    assert (
        c.get(f"courses/{course.id}/learning-plan?student_id={other.id}").status_code
        == 404
    )
    with pytest.raises(DBAPIError, match="Immutable plan history"), db.begin_nested():
        db.execute(delete(PlanLog).where(PlanLog.plan_item_id == item["id"]))
